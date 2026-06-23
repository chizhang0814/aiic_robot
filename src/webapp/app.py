"""FastAPI 管理后台 JSON API。create_app(bridge) 返回挂好路由的 app。"""
from __future__ import annotations

import hmac
import json
import os
import time

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ..admin_agent.ctx import AgentCtx
from ..admin_agent.execute import execute_action
from ..admin_agent.loop import run_admin_turn
from ..ontology.service import OntologyService
from .auth import check_login, make_token, verify_token
from .service import Bridge, execute_job, send_campaign, start_analysis, sync_job

_SPA_DIR = os.path.join(os.path.dirname(__file__), "static")


# ---------- 请求体模型 ----------
class LoginIn(BaseModel):
    username: str
    password: str


class ContactIn(BaseModel):
    userid: str
    name: str | None = None
    dept: str | None = None
    enabled: bool = True


class SendNowIn(BaseModel):
    message: str
    recipients: str | list[str] = "ALL"


class JobIn(BaseModel):
    name: str
    trigger_kind: str            # cron / date
    message: str = ""            # send/reminder 的消息文案；analysis 可空
    recipients: str | list[str] = "ALL"
    cron_expr: str | None = None
    run_at: float | None = None
    enabled: bool = True
    kind: str = "send"           # send / reminder / analysis
    analysis_prompt: str | None = None
    analysis_scope: dict | None = None


class TemplateIn(BaseModel):
    name: str
    scope_type: str
    prompt: str


class AnalysisIn(BaseModel):
    name: str | None = None
    scope: dict
    prompt: str | None = None
    template_id: int | None = None


class ActionIn(BaseModel):
    action: str
    params: dict
    propose: bool = False
    reason: str | None = None


class DecideIn(BaseModel):
    approve: bool


class AssistantIn(BaseModel):
    message: str
    history: list = []


def _demo_ok(configured: str, presented: str | None) -> bool:
    """配置了非空 token 且请求头与之常量时间相等 → 放行只读 demo。"""
    return bool(configured) and presented is not None and hmac.compare_digest(presented, configured)


def create_app(bridge: Bridge) -> FastAPI:
    app = FastAPI(title="aiic_robot 管理后台")
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                       allow_headers=["*"])
    st = bridge.storage
    onto = OntologyService(st.db)
    onto.register_packs()   # 幂等注册领域包（对象/关系类型登记）

    def require_user(authorization: str = Header(None)) -> str:
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(401, "未登录")
        u = verify_token(bridge.config, authorization[7:])
        if not u:
            raise HTTPException(401, "token 无效或已过期")
        return u

    auth = Depends(require_user)

    def require_user_or_demo(authorization: str = Header(None),
                             x_demo_token: str = Header(None)) -> str:
        if _demo_ok(bridge.config.keynote_demo_token, x_demo_token):
            return "demo"
        return require_user(authorization)

    auth_demo = Depends(require_user_or_demo)

    # ---------- 管理员助手 agent ----------
    def _agent_ctx() -> AgentCtx:
        import time as _t
        return AgentCtx(config=bridge.config, storage=st, onto=onto,
                        client=bridge.client, limiter=bridge.limiter,
                        today=_t.strftime("%Y-%m-%d", _t.localtime()))

    @app.post("/api/assistant")
    async def assistant(body: AssistantIn, user: str = auth):
        import asyncio as _a
        return await _a.to_thread(run_admin_turn, _agent_ctx(), body.message, body.history)

    @app.post("/api/assistant/actions/{action_id}/decide")
    async def assistant_decide(action_id: int, body: DecideIn, user: str = auth):
        return await execute_action(_agent_ctx(), action_id, body.approve, user)

    @app.get("/api/assistant/pending")
    def assistant_pending(user: str = auth):
        return st.list_pending_actions(within_seconds=1800)

    # ---------- 登录 ----------
    @app.post("/api/login")
    def login(body: LoginIn):
        if not check_login(bridge.config, body.username, body.password):
            raise HTTPException(401, "用户名或密码错误（或未设置 WEB_ADMIN_PASSWORD）")
        return {"token": make_token(bridge.config, body.username)}

    @app.get("/api/me")
    def me(user: str = auth):
        return {"user": user, "provider": bridge.config.llm_provider}

    # ---------- 仪表盘 ----------
    @app.get("/api/dashboard")
    def dashboard(user: str = auth_demo):
        n = lambda q: st.db.one(q)["c"]  # noqa: E731
        return {
            "contacts": n("SELECT COUNT(*) c FROM contacts"),
            "campaigns": n("SELECT COUNT(*) c FROM campaigns"),
            "replies": n("SELECT COUNT(*) c FROM replies"),
            "media": n("SELECT COUNT(*) c FROM media"),
            "analyses": n("SELECT COUNT(*) c FROM analyses"),
            "jobs": n("SELECT COUNT(*) c FROM jobs WHERE enabled=1"),
            "objects": n("SELECT COUNT(*) c FROM objects"),
            "links": n("SELECT COUNT(*) c FROM links"),
            "activities": n("SELECT COUNT(*) c FROM objects WHERE type='Activity'"),
            "online": bridge.client._connected.is_set(),
            "downtime": st.downtime_windows()[-5:],
        }

    # ---------- 联系人 ----------
    @app.get("/api/contacts")
    def contacts(user: str = auth):
        return st.list_contacts()

    @app.post("/api/contacts")
    def upsert_contact(body: ContactIn, user: str = auth):
        st.upsert_contact(body.userid, body.name, body.dept, body.enabled)
        return {"ok": True}

    @app.delete("/api/contacts/{userid}")
    def del_contact(userid: str, user: str = auth):
        st.delete_contact(userid)
        return {"ok": True}

    # ---------- 活动 / 回复 ----------
    @app.get("/api/campaigns")
    def campaigns(user: str = auth):
        return st.db.query("SELECT * FROM campaigns ORDER BY id DESC LIMIT 200")

    @app.get("/api/campaigns/{cid}")
    def campaign_detail(cid: int, user: str = auth):
        return {"stats": st.campaign_stats(cid),
                "replies": [dict(r) for r in st.replies_for_campaign(cid)],
                "sends": st.sends_for_campaign(cid),
                "failed": st.failed_userids(cid)}

    @app.post("/api/campaigns/{cid}/resend-failed")
    async def resend_failed(cid: int, user: str = auth):
        """对该活动未送达的人重发（沿用原活动，送达状态记回同一活动）。"""
        camp = st.db.one("SELECT * FROM campaigns WHERE id=?", (cid,))
        if not camp:
            raise HTTPException(404, "活动不存在")
        failed = st.failed_userids(cid)
        if not failed:
            return {"resent": 0}
        from ..campaign import run_campaign
        await run_campaign(camp["name"], camp["message"],
                           [{"userid": u} for u in failed],
                           bridge.client, st, bridge.limiter, campaign_id=cid)
        return {"resent": len(failed)}

    @app.post("/api/send-now")
    async def send_now(body: SendNowIn, user: str = auth):
        cid = await send_campaign(bridge, "即时群发", body.message, body.recipients)
        return {"campaign_id": cid}

    # ---------- 工作日历 ----------
    @app.get("/api/calendar")
    def calendar(month: str | None = None, user: str = auth):
        import re as _re
        if not month:
            month = time.strftime("%Y-%m", time.localtime())
        if not _re.fullmatch(r"\d{4}-\d{2}", month):
            raise HTTPException(400, "month 需为 YYYY-MM")
        from ..workcal import month_calendar
        return {"month": month, "days": month_calendar(st, onto, month)}

    # ---------- 收件箱（员工发来的消息） ----------
    @app.get("/api/messages")
    def messages(limit: int = 100, user: str = auth):
        msgs = st.list_recent_messages(min(limit, 500))
        ingested = {o["props"].get("source_msgid") for o in onto.query_objects()
                    if o["props"].get("source_msgid")}
        for m in msgs:
            m["ingested"] = m["msgid"] in ingested
        return msgs

    @app.post("/api/messages/{msgid}/reingest")
    async def reingest_message(msgid: str, user: str = auth):
        raw = st.get_reply_raw(msgid)
        if not raw:
            raise HTTPException(404, "消息不存在")
        if any(o["props"].get("source_msgid") == msgid for o in onto.query_objects()):
            return {"ok": False, "already": True}
        from ..knowledge.ingest import ingest_message
        body = json.loads(raw)
        res = await ingest_message(bridge.config, st, onto, body, time.time())
        return {"ok": True, "result": res}

    # ---------- 调度任务 ----------
    @app.get("/api/jobs")
    def jobs(user: str = auth):
        return st.list_jobs()

    @app.post("/api/jobs")
    def create_job(body: JobIn, user: str = auth):
        jid = st.create_job(body.name, body.trigger_kind, body.message, body.recipients,
                            body.cron_expr, body.run_at, body.enabled, kind=body.kind,
                            analysis_prompt=body.analysis_prompt,
                            analysis_scope=body.analysis_scope)
        sync_job(bridge, st.get_job(jid))
        return {"id": jid}

    @app.put("/api/jobs/{jid}")
    def update_job(jid: int, body: JobIn, user: str = auth):
        if not st.get_job(jid):
            raise HTTPException(404, "任务不存在")
        st.update_job(jid, name=body.name, trigger_kind=body.trigger_kind,
                      message=body.message, recipients=body.recipients,
                      cron_expr=body.cron_expr, run_at=body.run_at, enabled=body.enabled,
                      kind=body.kind, analysis_prompt=body.analysis_prompt,
                      analysis_scope=body.analysis_scope)
        sync_job(bridge, st.get_job(jid))
        return {"ok": True}

    @app.delete("/api/jobs/{jid}")
    def delete_job(jid: int, user: str = auth):
        st.update_job(jid, enabled=False)
        sync_job(bridge, st.get_job(jid))   # 从调度器移除
        st.delete_job(jid)
        return {"ok": True}

    @app.post("/api/jobs/{jid}/run-now")
    async def run_job_now(jid: int, user: str = auth):
        job = st.get_job(jid)
        if not job:
            raise HTTPException(404, "任务不存在")
        await execute_job(bridge, jid)   # 按任务类型执行（send/reminder/analysis）
        return {"ok": True}

    # ---------- 分析模板 ----------
    @app.get("/api/analysis-templates")
    def templates(user: str = auth):
        return st.list_templates()

    @app.post("/api/analysis-templates")
    def create_template(body: TemplateIn, user: str = auth):
        return {"id": st.create_template(body.name, body.scope_type, body.prompt)}

    @app.delete("/api/analysis-templates/{tid}")
    def delete_template(tid: int, user: str = auth):
        st.delete_template(tid)
        return {"ok": True}

    # ---------- 分析 ----------
    @app.post("/api/messages/preview")
    def preview(scope: dict, user: str = auth):
        try:
            msgs = st.select_messages(scope)
        except ValueError as e:
            raise HTTPException(400, str(e))
        texts = [m for m in msgs if m.get("content")]
        return {"total": len(msgs), "with_text": len(texts), "sample": texts[:10]}

    @app.post("/api/analyses")
    async def create_analysis(body: AnalysisIn, user: str = auth):
        prompt = body.prompt
        if body.template_id and not prompt:
            tpl = st.get_template(body.template_id)
            if not tpl:
                raise HTTPException(404, "模板不存在")
            prompt = tpl["prompt"]
        if not prompt:
            raise HTTPException(400, "缺少 prompt 或 template_id")
        aid = start_analysis(bridge, body.name or "即时分析", body.scope, prompt,
                             body.template_id)
        return {"id": aid}

    @app.get("/api/analyses")
    def analyses(user: str = auth):
        return st.list_analyses()

    @app.get("/api/analyses/{aid}")
    def analysis_detail(aid: int, user: str = auth):
        a = st.get_analysis(aid)
        if not a:
            raise HTTPException(404, "分析不存在")
        return a

    # ---------- 通讯录同步（手动触发；每日自动同步在 main 里调度） ----------
    @app.post("/api/directory/sync")
    async def directory_sync(user: str = auth):
        if not bridge.config.contacts_secret:
            raise HTTPException(400, "未配置 WECOM_CONTACTS_SECRET（见 .env）")
        import asyncio as _aio

        from ..directory import sync_directory
        try:
            return await _aio.to_thread(sync_directory, bridge.config, st, onto)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(500, f"同步失败：{e}")

    # ----------（旧知识库端点已于 P8 下线，数据统一走 /api/ontology/*）----------

    # ---------- Ontology 语义层 ----------
    @app.get("/api/ontology/types")
    def onto_types(user: str = auth):
        return onto.types()

    @app.get("/api/ontology/objects")
    def onto_objects(type: str | None = None, q: str | None = None, user: str = auth):
        return onto.query_objects(type=type, q=q)

    @app.get("/api/ontology/objects/{oid}")
    def onto_object(oid: int, user: str = auth_demo):
        obj = onto.get_object(oid)
        if not obj:
            raise HTTPException(404, "对象不存在")
        return {"object": obj, "neighbors": onto.neighbors(oid)}

    @app.get("/api/ontology/objects/{oid}/traverse")
    def onto_traverse(oid: int, link_type: str | None = None, direction: str = "out",
                      depth: int = 1, user: str = auth):
        return onto.traverse(oid, link_type, direction, min(depth, 4))

    @app.get("/api/ontology/tree")
    def onto_tree(root: str = "project", user: str = auth_demo):
        try:
            return onto.tree_roots(root)
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.get("/api/ontology/objects/{oid}/children")
    def onto_children(oid: int, cap: int = 5, group: str | None = None,
                      direction: str = "in", offset: int = 0, limit: int = 20,
                      user: str = auth_demo):
        try:
            if group:
                return onto.child_page(oid, group, direction, offset, limit)
            return onto.child_groups(oid, cap)
        except ValueError as e:
            raise HTTPException(404, str(e))

    @app.post("/api/ontology/actions")
    def onto_action(body: ActionIn, user: str = auth):
        try:
            if body.propose:
                return {"proposal_id": onto.propose_action(body.action, body.params,
                                                           body.reason, actor=user)}
            res = onto.apply_action(body.action, body.params, actor=user, reason=body.reason)
            # 人员/部门改名 → 立即投影到联系人表（不必等通讯录同步）
            if body.action == "update_object":
                obj = onto.get_object(body.params.get("id"))
                if obj and obj["type"] in ("Person", "Department"):
                    from ..directory import propagate_rename
                    propagate_rename(st, onto, obj)
            return res
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.get("/api/ontology/proposals")
    def onto_proposals(user: str = auth):
        return onto.list_proposals()

    @app.post("/api/ontology/proposals/{pid}/decide")
    def onto_decide(pid: int, body: DecideIn, user: str = auth):
        try:
            return onto.decide_proposal(pid, body.approve, decided_by=user)
        except ValueError as e:
            raise HTTPException(400, str(e))

    @app.get("/api/ontology/audit")
    def onto_audit(user: str = auth):
        return onto.audit()

    # ---------- SPA 静态资源（构建后挂载） ----------
    if os.path.isdir(_SPA_DIR):
        app.mount("/", StaticFiles(directory=_SPA_DIR, html=True), name="spa")

    return app
