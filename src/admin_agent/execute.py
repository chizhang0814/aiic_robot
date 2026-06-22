"""审批后执行：approve → 调对应 gated 工具的 fn（可能 async）；reject/过期不执行。"""
from __future__ import annotations

import inspect
import json
import logging
import time

from .ctx import AgentCtx
from .tools import TOOLS

log = logging.getLogger("admin-agent")
ACTION_TTL = 1800   # 待批动作 30 分钟过期


async def execute_action(ctx: AgentCtx, action_id: int, approve: bool, by: str) -> dict:
    a = ctx.storage.get_action(action_id)
    if not a:
        return {"status": "not_found"}
    if a["status"] != "pending":
        return {"status": a["status"], "note": "已处理过"}
    if time.time() - a["created_at"] > ACTION_TTL:
        ctx.storage.decide_action(action_id, False, by, status="expired")
        return {"status": "expired"}
    if not approve:
        ctx.storage.decide_action(action_id, False, by, status="rejected")
        return {"status": "rejected"}
    tool = TOOLS.get(a["action"])
    if not tool:
        ctx.storage.decide_action(action_id, False, by, status="error", result="未知工具")
        return {"status": "error", "note": "未知工具"}
    # 原子认领，防并发双执行（双击批准 / webhook 重投）
    if not ctx.storage.claim_action(action_id):
        cur = ctx.storage.get_action(action_id)
        return {"status": cur["status"] if cur else "not_found", "note": "已被处理"}
    try:
        ret = tool.fn(ctx, a["params"])
        if inspect.isawaitable(ret):
            ret = await ret
        ctx.storage.decide_action(action_id, True, by, status="executed",
                                  result=json.dumps(ret, ensure_ascii=False))
        log.info("admin-agent 执行 %s by=%s → %s", a["action"], by, ret)
        return {"status": "executed", "result": ret}
    except Exception as e:  # noqa: BLE001
        ctx.storage.decide_action(action_id, True, by, status="failed",
                                  result=f"执行出错：{e}")
        log.warning("admin-agent 执行 %s 出错：%s", a["action"], e)
        return {"status": "failed", "error": str(e)}
