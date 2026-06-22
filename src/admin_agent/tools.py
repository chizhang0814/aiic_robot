"""工具注册表：read / write_safe / gated 三级。

read/write_safe 的 fn 同步、立即执行；gated 的 fn 是异步『真正执行』逻辑，
只有审批通过后由 execute.py 调用。gated 工具另带 summarize(ctx,args)->str 生成可读摘要。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from ..knowledge.coverage import missing_report, missing_userids
from ..workcal import month_calendar

_AGENT = dict(actor="admin-agent", actor_kind="agent")


@dataclass
class Tool:
    name: str
    tier: str          # read / write_safe / gated
    description: str
    fn: Callable
    summarize: Callable | None = None


# ---------- read ----------
def _query_objects(ctx, args):
    objs = ctx.onto.query_objects(type=args.get("type"), q=args.get("q"))
    return [{"id": o["id"], "type": o["type"], "title": o.get("title"), "props": o["props"]}
            for o in objs[:30]]


def _get_object(ctx, args):
    o = ctx.onto.get_object(args["id"])
    if not o:
        return None
    nb = ctx.onto.neighbors(args["id"])
    return {"id": o["id"], "type": o["type"], "title": o.get("title"), "props": o["props"],
            "out": [{"link": n["link"], "id": n["object"]["id"], "title": n["object"]["title"]}
                    for n in nb["out"] if n["object"]],
            "in": [{"link": n["link"], "id": n["object"]["id"], "title": n["object"]["title"]}
                   for n in nb["in"] if n["object"]]}


def _missing_report(ctx, args):
    day = args.get("date") or ctx.today
    text, count = missing_report(ctx.storage, ctx.onto, day)
    return {"date": day, "count": count, "text": text,
            "people": missing_userids(ctx.storage, ctx.onto, day)}


def _month_calendar(ctx, args):
    return month_calendar(ctx.storage, ctx.onto, args.get("month") or ctx.today[:7])


# ---------- write_safe ----------
def _create_object(ctx, args):
    oid = ctx.onto.apply_action("create_object", {
        "type": args["type"], "title": args.get("title"),
        "props": args.get("props", {})}, **_AGENT)["target_ids"][0]
    return {"id": oid, "created": True}


def _add_link(ctx, args):
    lid = ctx.onto.apply_action("add_link", {
        "type": args["type"], "from_id": args["from_id"], "to_id": args["to_id"]},
        **_AGENT)["target_ids"][0]
    return {"link_id": lid, "added": True}


def _update_field(ctx, args):
    ctx.onto.apply_action("update_object", {
        "id": args["id"], "props": args.get("props", {})}, **_AGENT)
    return {"id": args["id"], "updated": True}


# ---------- gated（真正执行逻辑；审批后才被调用） ----------
async def _send_message(ctx, args):
    uids = ctx.storage.resolve_recipients(args.get("recipients"))
    msg = args["message"]
    sent = 0
    for uid in uids:
        await ctx.limiter.acquire(uid)
        ack = await ctx.client.send_markdown(uid, msg)
        if (ack or {}).get("errcode", 0) == 0:
            ctx.storage.record_send(uid, msg, None)
            sent += 1
        else:
            ctx.storage.record_send(uid, msg, None, status="failed", error=str(ack))
    return {"sent": sent, "total": len(uids)}


def _name_of(ctx, uid):
    row = ctx.storage.db.one("SELECT name FROM contacts WHERE userid=?", (uid,))
    return (row and row["name"]) or uid


def _summ_send(ctx, args):
    uids = ctx.storage.resolve_recipients(args.get("recipients"))
    names = "、".join(_name_of(ctx, u) for u in uids[:20])
    more = f" 等 {len(uids)} 人" if len(uids) > 20 else f"（{len(uids)} 人）"
    return f"给 {names}{more} 发送：\n{args.get('message', '')}"


async def _delete_object(ctx, args):
    before = ctx.onto.get_object(args["id"])
    ctx.onto.apply_action("delete_object", {"id": args["id"]}, **_AGENT)
    return {"deleted": args["id"], "was": before and before.get("title")}


def _summ_delete(ctx, args):
    o = ctx.onto.get_object(args["id"])
    return f"删除对象 #{args['id']}：{(o and o.get('title')) or '(不存在)'}"


async def _merge_objects(ctx, args):
    ctx.onto.apply_action("merge_objects",
                          {"src_id": args["src_id"], "dst_id": args["dst_id"]}, **_AGENT)
    return {"merged": [args["src_id"], args["dst_id"]]}


def _summ_merge(ctx, args):
    s = ctx.onto.get_object(args["src_id"]); d = ctx.onto.get_object(args["dst_id"])
    return (f"合并对象：#{args['src_id']}（{s and s.get('title')}）"
            f" → #{args['dst_id']}（{d and d.get('title')}）")


async def _create_job(ctx, args):
    jid = ctx.storage.create_job(
        args["name"], args.get("trigger_kind", "cron"), args.get("message", ""),
        args.get("recipients", []), cron_expr=args.get("cron_expr"),
        enabled=True, kind=args.get("kind", "analysis"),
        analysis_prompt=args.get("analysis_prompt"), analysis_scope=args.get("analysis_scope"))
    return {"job_id": jid}


def _summ_job(ctx, args):
    return f"创建定时任务「{args.get('name')}」kind={args.get('kind', 'analysis')} cron={args.get('cron_expr')}"


TOOLS: dict[str, Tool] = {
    "query_objects": Tool("query_objects", "read", "按类型/关键词查对象", _query_objects),
    "get_object": Tool("get_object", "read", "取对象详情+邻居", _get_object),
    "missing_report": Tool("missing_report", "read", "某天漏报名单(默认今天)", _missing_report),
    "month_calendar": Tool("month_calendar", "read", "某月日历(节假日/请假/出差)", _month_calendar),
    "create_object": Tool("create_object", "write_safe", "新建对象", _create_object),
    "add_link": Tool("add_link", "write_safe", "连关系", _add_link),
    "update_field": Tool("update_field", "write_safe", "改对象字段(props 合并)", _update_field),
    "send_message": Tool("send_message", "gated", "给联系人发消息(recipients=ALL或userid列表)",
                         _send_message, _summ_send),
    "delete_object": Tool("delete_object", "gated", "删除对象", _delete_object, _summ_delete),
    "merge_objects": Tool("merge_objects", "gated", "合并两个对象", _merge_objects, _summ_merge),
    "create_job": Tool("create_job", "gated", "创建定时任务", _create_job, _summ_job),
}


def tool_catalog() -> str:
    by = {"read": [], "write_safe": [], "gated": []}
    for t in TOOLS.values():
        by[t.tier].append(f"  - {t.name}: {t.description}")
    return ("【read 直接执行】\n" + "\n".join(by["read"]) +
            "\n【write_safe 直接执行(可回滚)】\n" + "\n".join(by["write_safe"]) +
            "\n【gated 必须审批】\n" + "\n".join(by["gated"]))
