"""工具上下文：携带工具执行所需的依赖。"""
from __future__ import annotations

from dataclasses import dataclass

from ..config import Config
from ..ontology.service import OntologyService
from ..storage import Storage


@dataclass
class AgentCtx:
    config: Config
    storage: Storage
    onto: OntologyService
    client: object        # WecomBotClient 或测试 FakeClient（有 async send_markdown）
    limiter: object       # ChatRateLimiter 或测试 FakeLimiter（有 async acquire）
    today: str
