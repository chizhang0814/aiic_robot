"""后台 API 集成测试（FastAPI TestClient，无需真实 bot 连接）。
运行：python -m tests.test_webapi
"""
from __future__ import annotations

import os
import tempfile

from fastapi.testclient import TestClient

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from src.config import Config
from src.storage import Storage
from src.throttle import ChatRateLimiter
from src.wecom_client import WecomBotClient
from src.webapp.app import create_app
from src.webapp.service import Bridge


def build():
    db = os.path.join(tempfile.mkdtemp(), "web.db")
    st = Storage(db)
    cid = st.create_campaign("种子活动", "请回复")
    st.record_send("u1", "请回复", cid)
    st.record_reply("m1", "u1", "text", "我觉得这个方案不错，但时间有点紧")
    # 用含中文的密码，回归 compare_digest 非 ASCII 的坑
    cfg = Config(bot_id="b", bot_secret="s", corpid="", admin_userid="",
                 db_path=db, web_admin_password="密码pw123", web_secret="testsecret")
    client = WecomBotClient(cfg.ws_url, cfg.bot_id, cfg.bot_secret)
    bridge = Bridge(cfg, st, client, ChatRateLimiter(), AsyncIOScheduler())
    return TestClient(create_app(bridge)), cid


def run() -> None:
    c, cid = build()

    # 未登录被拒
    assert c.get("/api/contacts").status_code == 401
    # 错误密码
    assert c.post("/api/login", json={"username": "admin", "password": "x"}).status_code == 401
    # 正确登录
    tok = c.post("/api/login", json={"username": "admin", "password": "密码pw123"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert c.get("/api/me", headers=h).json()["user"] == "admin"

    # 联系人增/查
    assert c.post("/api/contacts", json={"userid": "u1", "name": "张三"}, headers=h).json()["ok"]
    assert any(x["userid"] == "u1" for x in c.get("/api/contacts", headers=h).json())

    # 定时任务增/查（加载进调度器）
    jid = c.post("/api/jobs", headers=h, json={
        "name": "每日提醒", "trigger_kind": "cron", "cron_expr": "30 9 * * 1-5",
        "message": "填日报", "recipients": "ALL"}).json()["id"]
    assert any(j["id"] == jid for j in c.get("/api/jobs", headers=h).json())

    # 分析模板
    tid = c.post("/api/analysis-templates", headers=h, json={
        "name": "情感汇总", "scope_type": "campaign",
        "prompt": "统计这些回复的情感分布并给出要点"}).json()["id"]
    assert tid > 0

    # 消息预览（按活动）
    pv = c.post("/api/messages/preview", headers=h, json={"type": "campaign",
                "campaign_id": cid}).json()
    assert pv["total"] == 1 and pv["with_text"] == 1, pv

    # 即时分析（创建即返回 id，后台异步跑；不依赖真实模型）
    aid = c.post("/api/analyses", headers=h, json={
        "name": "测试分析", "scope": {"type": "campaign", "campaign_id": cid},
        "prompt": "请概括这些回复"}).json()["id"]
    assert aid > 0
    assert any(a["id"] == aid for a in c.get("/api/analyses", headers=h).json())

    # SQL 注入防护
    bad = c.post("/api/messages/preview", headers=h,
                 json={"type": "sql", "sql": "DELETE FROM replies"})
    assert bad.status_code == 400, bad.text

    # 仪表盘
    d = c.get("/api/dashboard", headers=h).json()
    assert set(["contacts", "campaigns", "replies", "analyses", "jobs", "online"]) <= set(d)

    print("[OK] 登录/鉴权、联系人、任务+调度、模板、预览、分析、SQL防护、仪表盘 全部通过")


if __name__ == "__main__":
    run()
    print("\n后台 API 测试通过 [PASS]")
