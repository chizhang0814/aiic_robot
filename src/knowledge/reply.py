"""对话式自动回复：抽取入库后，按意图组织一条事实托底的回复发回员工。

事实来自真实入库结果(ingest_result.facts)与图谱问答(answer_question)；大模型只负责组织语气。
"""
from __future__ import annotations

import asyncio
import logging

from ..analyze import llm_complete
from ..config import Config
from ..ontology.agent import answer_question
from ..ontology.service import OntologyService
from ..wecom_client import extract_text
from .skill import load_skill_file

log = logging.getLogger("reply")

# 抽取失败(重试后仍失败)时的固定兜底回执——确保员工不会"已读不回"
FALLBACK_ACK = "收到你的消息了～系统刚才有点忙，没能马上整理，我已记下，稍后会处理。"


async def send_fallback_ack(client, body: dict) -> None:
    """抽取失败时给员工发一句固定回执（不调大模型）。失败静默跳过。"""
    try:
        await client.send_markdown(body.get("from", {}).get("userid", ""), FALLBACK_ACK)
    except Exception as e:  # noqa: BLE001
        log.warning("兜底回执发送失败 msgid=%s: %s", body.get("msgid"), e)


def compose_reply(config: Config, original: str, facts: str, answer: str | None) -> str:
    """调大模型把(原消息 + 已记录事实 + 问答结果)组织成自然语言回复。"""
    system = load_skill_file("work-tracking", "reply.md")
    parts = [f"员工原话：{original}"]
    parts.append(f"已记录事实：{facts}" if facts else "已记录事实：（无）")
    parts.append(f"问答结果：{answer}" if answer else "问答结果：（无）")
    user = "\n".join(parts) + "\n\n请据此写一句回复。"
    return llm_complete(config, system, user)


async def maybe_reply(config: Config, onto: OntologyService, client,
                      ingest_result: dict, body: dict) -> None:
    """据抽取结果生成并发送回复。失败/空回复则静默跳过。"""
    try:
        intent = ingest_result.get("intent") or []
        facts = ingest_result.get("facts") or ""
        question = ingest_result.get("question_text")
        answer = None
        if "question" in intent and question:
            viewer = ingest_result.get("person_userid")
            restricted = bool(viewer) and viewer != config.admin_userid
            res = await asyncio.to_thread(answer_question, config, onto, question,
                                          viewer, restricted)
            answer = res.get("answer")
        original = extract_text(body) or ""
        text = await asyncio.to_thread(compose_reply, config, original, facts, answer)
        if not text or not text.strip():
            return
        await client.send_markdown(body.get("from", {}).get("userid", ""), text.strip())
    except Exception as e:  # noqa: BLE001
        log.warning("自动回复失败 msgid=%s: %s", body.get("msgid"), e)
