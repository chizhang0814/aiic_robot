"""手动演示：每条消息 入库(ingest) → 自动回复(maybe_reply)，打印机器人回复。

和生产顺序一致：先抽取入临时本体，再据结果生成回复（事实托底；提问走权限内图谱问答）。
真打 DeepSeek；写临时 SQLite，不碰生产 Postgres。回复用假客户端截获，不真正发出去。

运行：python -m tests.demo_reply
"""
from __future__ import annotations

import asyncio
import os
import tempfile
import time

from src.config import load_config
from src.knowledge.ingest import ingest_message
from src.knowledge.reply import maybe_reply
from src.ontology.service import OntologyService
from src.storage import Storage

# 基准“收到时间”= 真实今天 10:00，使抽取的相对日期与问答 Agent 自动算的“今天”对齐
_TODAY = time.strftime("%Y-%m-%d", time.localtime())
BASE_TS = time.mktime(time.strptime(_TODAY + " 10:00", "%Y-%m-%d %H:%M"))

MESSAGES = [
    "MJKY 今天做了二期机场移动地图数据库整合",
    "上午开了DTP周会，下午报了销，还在调推理服务，卡在显存不够",
    "上午做了MJKY联调，下午请假",
    "我明天请一天假",
    "昨天在做MJKY的测试",
    "你好，你收到我今天的日报了吗？",
]


class FakeClient:
    """截获回复，不真正发企业微信。"""
    def __init__(self):
        self.last = None

    async def send_markdown(self, userid, content):
        self.last = (userid, content)
        return {"errcode": 0}


def _body(text: str, i: int) -> dict:
    return {"msgid": f"demo-{i}", "msgtype": "text",
            "from": {"userid": "zhangsan"}, "chattype": "single",
            "text": {"content": text}}


async def _one(cfg, st, onto, client, text, i):
    res = await ingest_message(cfg, st, onto, _body(text, i), BASE_TS + i)
    client.last = None
    if res:
        await maybe_reply(cfg, onto, client, res, _body(text, i))
    return res


def run() -> None:
    cfg = load_config()
    db = os.path.join(tempfile.mkdtemp(), "demo.db")
    st = Storage(db)
    onto = OntologyService(st.db)
    onto.register_packs()
    client = FakeClient()

    print(f"抽取/回复后端: {cfg.extract_provider} / {cfg.llm_provider}", flush=True)
    print(f"admin_userid={cfg.admin_userid!r}  发送者=zhangsan"
          f"（{'管理员' if cfg.admin_userid == 'zhangsan' else '普通员工→提问仅限本人数据'}）\n", flush=True)

    for i, text in enumerate(MESSAGES):
        res = asyncio.run(_one(cfg, st, onto, client, text, i))
        print("-" * 60, flush=True)
        print(f"员工: {text}", flush=True)
        if res:
            print(f"  [intent={res['intent']}]", flush=True)
        if client.last:
            print(f"🤖 机器人: {client.last[1]}", flush=True)
        else:
            print("🤖 机器人: （无回复——空消息或回复生成失败，见日志）", flush=True)
    st.close()


if __name__ == "__main__":
    run()
