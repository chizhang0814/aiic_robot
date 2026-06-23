"""配置加载：从环境变量 / .env 读取，集中管理。"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv 未安装时退化为纯环境变量
    pass


@dataclass(frozen=True)
class Config:
    bot_id: str
    bot_secret: str
    corpid: str
    admin_userid: str
    db_path: str
    admin_userids: frozenset[str] = field(default_factory=frozenset)   # 可触发 admin agent 的全部 userid（含 admin_userid）
    keynote_demo_token: str = ""                            # keynote 只读旁路 token（空=旁路关闭）
    database_url: str = ""   # 设了就用 Postgres（postgres://…），否则用 db_path 的 SQLite
    # 通讯录同步（管理后台「通讯录同步」的 Secret 或带通讯录权限的自建应用 Secret）
    contacts_secret: str = ""
    ws_url: str = "wss://openws.work.weixin.qq.com"
    # 官方限频：单会话 30 条/分钟、1000 条/小时
    rate_per_minute: int = 30
    rate_per_hour: int = 1000
    heartbeat_seconds: int = 30
    # 可选：大模型。provider = claude | deepseek | openai | local（后三者均走 OpenAI 兼容接口）
    llm_enabled: bool = False
    llm_provider: str = "claude"
    # --- provider=claude（Anthropic 原生 API）---
    anthropic_api_key: str | None = None
    claude_model: str = "claude-sonnet-4-6"
    # --- 其它 provider：OpenAI 兼容接口（DeepSeek / OpenAI / Ollama / vLLM / llama.cpp）---
    llm_base_url: str = "http://localhost:11434/v1"
    llm_model: str = "qwen2.5:7b"
    llm_api_key: str = "not-needed"
    # --- 抽取(知识库)可独立配置 provider/model；缺省跟随 llm_provider/对应默认模型 ---
    extract_provider: str = "claude"
    extract_model: str | None = None
    # --- 对话式自动回复（收到单聊消息后，按解析结果回复员工）---
    auto_reply_enabled: bool = True
    # --- Web 管理后台 ---
    web_enabled: bool = False
    web_host: str = "127.0.0.1"
    web_port: int = 8787
    web_admin_user: str = "admin"
    web_admin_password: str = ""        # 必填才能登录
    web_secret: str = "change-me-please"  # 登录 token 签名密钥


# 各 provider 的 OpenAI 兼容默认 base_url（未显式设 LLM_BASE_URL 时用）
_DEFAULT_BASE = {
    "deepseek": "https://api.deepseek.com",
    "openai": "https://api.openai.com/v1",
}


def load_config() -> Config:
    missing = [k for k in ("WECOM_BOT_ID", "WECOM_BOT_SECRET") if not os.getenv(k)]
    if missing:
        raise RuntimeError(
            f"缺少必要环境变量: {', '.join(missing)}。请复制 .env.example 为 .env 并填写。"
        )
    _provider = os.getenv("LLM_PROVIDER", "claude").strip().lower()
    return Config(
        bot_id=os.environ["WECOM_BOT_ID"],
        bot_secret=os.environ["WECOM_BOT_SECRET"],
        corpid=os.getenv("WECOM_CORPID", ""),
        admin_userid=os.getenv("ADMIN_USERID", ""),
        admin_userids=frozenset(u.strip() for u in os.getenv(
            "ADMIN_USERIDS", os.getenv("ADMIN_USERID", "")).split(",") if u.strip()),
        keynote_demo_token=os.getenv("KEYNOTE_DEMO_TOKEN", ""),
        database_url=os.getenv("DATABASE_URL", ""),
        contacts_secret=os.getenv("WECOM_CONTACTS_SECRET", ""),
        db_path=os.getenv("DB_PATH", "data/robot.db"),
        llm_enabled=os.getenv("LLM_ENABLED", "").strip().lower() in ("1", "true", "yes"),
        llm_provider=_provider,
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY"),
        claude_model=os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6"),
        # 按 provider 给 OpenAI 兼容接口选默认 base_url（可被 LLM_BASE_URL 覆盖）
        llm_base_url=os.getenv("LLM_BASE_URL", _DEFAULT_BASE.get(_provider, "http://localhost:11434/v1")),
        llm_model=os.getenv("LLM_MODEL", "qwen2.5:7b"),
        llm_api_key=os.getenv("LLM_API_KEY", "not-needed"),
        extract_provider=os.getenv("EXTRACT_PROVIDER", _provider).strip().lower(),
        extract_model=os.getenv("EXTRACT_MODEL") or None,
        auto_reply_enabled=os.getenv("AUTO_REPLY_ENABLED", "true").strip().lower()
        in ("1", "true", "yes"),
        web_enabled=os.getenv("WEB_ENABLED", "").strip().lower() in ("1", "true", "yes"),
        web_host=os.getenv("WEB_HOST", "127.0.0.1"),
        web_port=int(os.getenv("WEB_PORT", "8787")),
        web_admin_user=os.getenv("WEB_ADMIN_USER", "admin"),
        web_admin_password=os.getenv("WEB_ADMIN_PASSWORD", ""),
        web_secret=os.getenv("WEB_SECRET", "change-me-please"),
    )
