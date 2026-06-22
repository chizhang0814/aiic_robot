"""带审批的工具循环：从 ontology.agent.answer_question 泛化而来。

read/write_safe 工具立即执行回喂；gated 工具不执行，而是落审批队列(pending)，
把『已登记待批』作为观测回喂。返回 {reply, pending_actions:[{id,summary}]}。
"""
from __future__ import annotations

import json
import logging
import re

from ..analyze import llm_complete
from ..knowledge.skill import load_skill_file
from .ctx import AgentCtx
from .tools import TOOLS, tool_catalog

log = logging.getLogger("admin-agent")
MAX_STEPS = 8


def _parse(text: str) -> dict:
    text = (text or "").strip()
    m = re.search(r"```(?:json)?\s*(.+?)```", text, re.DOTALL)
    if m:
        text = m.group(1).strip()
    s, e = text.find("{"), text.rfind("}")
    if s != -1 and e != -1:
        text = text[s:e + 1]
    return json.loads(text)


def _system() -> str:
    return load_skill_file("admin-assistant", "SKILL.md")


def run_admin_turn(ctx: AgentCtx, message: str, history: list | None = None) -> dict:
    history = history or []
    transcript: list = []
    pending: list = []
    sys = _system() + "\n\n可用工具：\n" + tool_catalog()
    hist_txt = "\n".join(f"{h.get('role')}: {h.get('text')}" for h in history[-6:])
    for step in range(MAX_STEPS):
        user = (f"今天日期：{ctx.today}\n对话历史：\n{hist_txt}\n\n"
                f"管理员指令：{message}\n\n已有工具观测：\n"
                f"{json.dumps(transcript, ensure_ascii=False)[:6000]}\n\n"
                "请输出下一步 JSON：调用工具 {\"action\":..,\"args\":..} 或给最终答复 {\"final\":..}。")
        try:
            obj = _parse(llm_complete(ctx.config, sys, user, json_mode=True))
        except Exception as e:  # noqa: BLE001
            log.warning("admin-agent LLM/解析失败：%s", e)
            return {"reply": "助手暂时不可用，请稍后再试。", "pending_actions": pending}
        if "final" in obj:
            return {"reply": obj["final"], "pending_actions": pending}
        name, args = obj.get("action"), obj.get("args", {}) or {}
        tool = TOOLS.get(name)
        if not tool:
            obs = {"error": f"未知工具 {name}"}
        elif tool.tier == "gated":
            summary = tool.summarize(ctx, args) if tool.summarize else name
            aid = ctx.storage.enqueue_action(name, args, summary)
            pending.append({"id": aid, "summary": summary})
            obs = {"queued_for_approval": aid, "summary": summary}
        else:  # read / write_safe → 立即执行
            try:
                obs = tool.fn(ctx, args)
            except Exception as e:  # noqa: BLE001
                obs = {"error": str(e)}
        transcript.append({"action": name, "args": args, "observation": obs})
        log.info("admin-agent step%d: %s", step + 1, name)
    return {"reply": "（已达步数上限，请把指令说得更具体）", "pending_actions": pending}
