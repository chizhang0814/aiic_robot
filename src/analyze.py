"""回复分析：基础统计 + 可选语义分析（Claude 或 本地大模型，可切换）。

通过 LLM_PROVIDER 切换后端：
  - claude：Anthropic API（指令放在带 prompt caching 的 system 里）
  - local ：OpenAI 兼容接口（Ollama / vLLM / llama.cpp），标准库调用、零依赖
两者输出同一种结构：JSON 数组，每项 index / sentiment / need_followup / summary。
"""
from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.request
from collections import Counter

from .config import Config
from .storage import Storage

log = logging.getLogger("analyze")

# 共享的分析指令（claude 时作为可缓存 system，local 时作为 system 角色）
INSTRUCTION = (
    "你是企业内部通知的回复分析助手。对收到的每条员工回复，判断："
    "情感(积极/中性/消极)、是否需要跟进(true/false)、一句话要点。"
    "只输出一个 JSON 数组，每项含字段 index(从1开始)、sentiment、need_followup、summary，"
    "不要输出任何额外解释或 markdown 代码块。"
)


def basic_report(storage: Storage, campaign_id: int) -> str:
    """生成一份 markdown 汇总，可直接推回给管理员。"""
    s = storage.campaign_stats(campaign_id)
    replies = storage.replies_for_campaign(campaign_id)

    words: Counter[str] = Counter()
    for r in replies:
        for tok in _rough_tokens((r["content"] or "").strip()):
            if len(tok) >= 2:
                words[tok] += 1
    top = "、".join(f"{w}({c})" for w, c in words.most_common(10)) or "（无文本回复）"

    lat = s["avg_latency_sec"]
    lat_str = f"{lat/60:.1f} 分钟" if lat else "—"
    return (
        f"# 活动回复汇总（campaign {campaign_id}）\n\n"
        f"- 推送成功：**{s['sent']}** 人\n"
        f"- 已回复：**{s['replied_users']}** 人（共 {s['reply_count']} 条）\n"
        f"- 回复率：**{s['reply_rate']*100:.0f}%**\n"
        f"- 平均首条回复时延：{lat_str}\n"
        f"- 高频词：{top}\n"
    )


def _rough_tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[\s,，。.!！?？;；:：、]+", text) if t]


# ---------- 语义分析（可切换后端） ----------
def classify_replies(config: Config, replies_text: list[str]) -> list[dict] | None:
    """按 provider 分派到 Claude 或本地模型。未启用/失败返回 None。"""
    if not config.llm_enabled or not replies_text:
        return None
    if config.llm_provider == "claude":
        return _claude_classify(config, replies_text)
    return _local_classify(config, replies_text)


def _user_payload(replies_text: list[str]) -> str:
    return "\n".join(f"{i + 1}. {t}" for i, t in enumerate(replies_text))


def _claude_classify(config: Config, replies_text: list[str]) -> list[dict] | None:
    if not config.anthropic_api_key:
        log.warning("provider=claude 但未配置 ANTHROPIC_API_KEY，跳过分析")
        return None
    try:
        import anthropic
    except ImportError:
        log.warning("未安装 anthropic（pip install anthropic），跳过分析")
        return None
    try:
        client = anthropic.Anthropic(api_key=config.anthropic_api_key)
        msg = client.messages.create(
            model=config.claude_model,
            max_tokens=2000,
            # 指令放 system 并开启 prompt caching：多次活动复用同一指令可省成本
            system=[{"type": "text", "text": INSTRUCTION,
                     "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": _user_payload(replies_text)}],
        )
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        return _extract_json_array(text)
    except Exception as e:  # noqa: BLE001  (anthropic.APIError 等)
        log.warning("Claude 分析失败：%s", e)
        return None


def _local_classify(config: Config, replies_text: list[str]) -> list[dict] | None:
    payload = {
        "model": config.llm_model,
        "messages": [
            {"role": "system", "content": INSTRUCTION},
            {"role": "user", "content": _user_payload(replies_text)},
        ],
        "temperature": 0,
        "stream": False,
    }
    url = config.llm_base_url.rstrip("/") + "/chat/completions"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {config.llm_api_key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        return _extract_json_array(body["choices"][0]["message"]["content"])
    except (urllib.error.URLError, KeyError, TimeoutError) as e:
        log.warning("本地大模型调用失败(%s)，base_url=%s model=%s",
                    e, config.llm_base_url, config.llm_model)
        return None


def llm_complete(config: Config, system: str, user: str, provider: str | None = None,
                 model: str | None = None, json_mode: bool = False) -> str:
    """通用大模型补全：任意 system+user → 返回文本。
    provider 缺省按 LLM_PROVIDER；claude 走 Anthropic，其余(deepseek/openai/local)走 OpenAI 兼容接口。
    model 可覆盖默认模型；json_mode 对 OpenAI 兼容接口开启 response_format=json_object（提升结构化可靠性）。"""
    provider = (provider or config.llm_provider).strip().lower()
    if provider == "claude":
        if not config.anthropic_api_key:
            raise RuntimeError("provider=claude 但未配置 ANTHROPIC_API_KEY")
        import anthropic
        client = anthropic.Anthropic(api_key=config.anthropic_api_key)
        msg = client.messages.create(
            model=model or config.claude_model, max_tokens=4000,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": user}],
        )
        return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    # OpenAI 兼容（DeepSeek / OpenAI / Ollama / vLLM …）
    payload = {
        "model": model or config.llm_model,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "temperature": 0, "stream": False,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    req = urllib.request.Request(
        config.llm_base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {config.llm_api_key}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    return body["choices"][0]["message"]["content"]


def _extract_json_array(text: str) -> list[dict] | None:
    """从模型输出里抽取 JSON 数组（容忍 ```json 代码块或前后噪声）。"""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.+?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    start, end = text.find("["), text.rfind("]")
    if start != -1 and end != -1 and end > start:
        text = text[start:end + 1]
    try:
        data = json.loads(text)
        return data if isinstance(data, list) else None
    except json.JSONDecodeError:
        log.warning("语义分析返回无法解析为 JSON：%s", text[:300])
        return None


def full_report(storage: Storage, campaign_id: int, config: Config) -> str:
    """基础统计 +（若启用）语义分析，合并为一份报告。"""
    report = basic_report(storage, campaign_id)
    replies = storage.replies_for_campaign(campaign_id)
    texts = [r["content"] for r in replies if r["content"]]
    analysis = classify_replies(config, texts)
    if not analysis:
        return report

    need = [a for a in analysis if a.get("need_followup") in (True, "true", "是")]
    lines = [f"\n## 语义分析（{config.llm_provider}）", f"- 需跟进：**{len(need)}** 条"]
    for a in analysis:
        flag = "⚠️需跟进 " if a in need else ""
        lines.append(f"  - [{a.get('sentiment', '?')}] {flag}#{a.get('index', '?')} "
                     f"{a.get('summary', '')}")
    return report + "\n".join(lines) + "\n"
