"""手动演示：真实 LLM 抽取（按 .env 的 extract_provider）→ 临时 SQLite 本体。

安全：不碰生产 DB——显式传入一个临时 SQLite Storage，ingest 只用这个 storage；
LLM 凭证仍取自 .env（这里是 DeepSeek）。生产 Postgres 完全不受影响。

运行：python -m tests.demo_extract
"""
from __future__ import annotations

import asyncio
import os
import tempfile
import time

from src.config import load_config
from src.knowledge.ingest import ingest_message
from src.ontology.service import OntologyService
from src.storage import Storage

# 固定“收到时间”=2026-06-17 10:00，本地时区，便于核对相对日期（昨天=06-16）
BASE_TS = time.mktime(time.strptime("2026-06-17 10:00", "%Y-%m-%d %H:%M"))

MESSAGES = [
    "MJKY 今天做了二期机场移动地图数据库整合",
    "上午开了DTP周会，下午报了销，还在调推理服务，卡在显存不够",
    "上午做了MJKY联调，下午请假",
    "我明天请一天假",
    "昨天在做MJKY的测试",
    "你好，你收到我今天的日报了吗？",
]


def _line(s=""):
    print(s, flush=True)


def dump_ontology(onto: OntologyService) -> None:
    _line("\n" + "=" * 60)
    _line("抽取后本体内容")
    _line("=" * 60)
    for t in ("Project", "Task", "Activity", "Leave", "Blocker", "Person"):
        objs = onto.query_objects(type=t)
        if not objs:
            continue
        _line(f"\n[{t}] {len(objs)} 个")
        for o in objs:
            p = o["props"]
            if t == "Activity":
                extra = f"work_date={p.get('work_date')} status={p.get('status')} text={p.get('text')!r}"
            elif t == "Leave":
                extra = f"{p.get('start_date')}~{p.get('end_date')} period={p.get('period')}"
            elif t == "Task":
                extra = f"{p.get('started_on')}~{p.get('last_on')} status={p.get('status')}"
            elif t == "Project":
                extra = f"aliases={p.get('aliases')} confirmed={p.get('confirmed')}"
            else:
                extra = ""
            conf = f" conf={o['confidence']}" if o.get("confidence") is not None else ""
            _line(f"  #{o['id']} {o.get('title')!r}  {extra}{conf}")

    props = onto.list_proposals()
    _line(f"\n[提案队列] {len(props)} 条（新项目/低置信待确认）")
    for pr in props:
        _line(f"  - {pr['reason']}")


def run() -> None:
    cfg = load_config()
    db = os.path.join(tempfile.mkdtemp(), "demo.db")
    st = Storage(db)                 # 临时 SQLite——不碰生产 Postgres
    onto = OntologyService(st.db)
    onto.register_packs()

    _line(f"抽取后端: provider={cfg.extract_provider} model={cfg.extract_model or cfg.llm_model}")
    _line(f"临时库: {db}\n")

    for i, text in enumerate(MESSAGES):
        ts = BASE_TS + i  # 每条略微错开
        _line("-" * 60)
        _line(f"消息: {text}")
        res = asyncio.run(ingest_message(cfg, st, onto, _body(text, i), ts))
        if res is None:
            _line("  → ingest 返回 None（空消息/抽取失败，详见日志）")
        else:
            _line(f"  → intent={res['intent']}  question_text={res['question_text']!r}")
            _line(f"  → facts={res['facts']!r}")

    dump_ontology(onto)
    st.close()


def _body(text: str, i: int) -> dict:
    return {"msgid": f"demo-{i}", "msgtype": "text",
            "from": {"userid": "zhangsan"}, "chattype": "single",
            "text": {"content": text}}


if __name__ == "__main__":
    run()
