"""查询 Agent：对自然语言问题，多步调用 Ontology 工具查图谱，再综合作答。

provider 无关：不用各家原生 tool-calling，而是让模型每步只输出 JSON
（{"action","args"} 调工具，或 {"final"} 给答案），我方执行工具、回喂观测，循环。
DeepSeek/Claude/本地模型都能用（json_mode 提升可靠性）。
"""
from __future__ import annotations

import json
import logging
import re
import time

from ..analyze import llm_complete
from ..config import Config
from ..knowledge.skill import load_skill_file
from .service import OntologyService

log = logging.getLogger("query-agent")

MAX_STEPS = 6


def _system_prompt() -> str:
    """提示词放在 skill 文件里（可改可迭代，不写死代码）；每次调用时读取，改完即生效。"""
    return load_skill_file("work-tracking", "query.md")


def _parse(text: str) -> dict:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.+?)```", text, re.DOTALL)
    if m:
        text = m.group(1).strip()
    s, e = text.find("{"), text.rfind("}")
    if s != -1 and e != -1:
        text = text[s:e + 1]
    return json.loads(text)


def _compact_obj(o: dict) -> dict:
    return {"id": o["id"], "type": o["type"], "title": o.get("title"), "props": o["props"]}


def _allowed_ids(onto: OntologyService, viewer_userid: str) -> set:
    """普通员工可见对象 id 集合：本人 Person + 其 Activity/Leave + 这些活动牵连的 Project/Task/Blocker。"""
    person = onto.find_object("Person", viewer_userid)
    if not person:
        return set()
    allowed = {person["id"]}
    # 本人活动（activity_by 指向 person，故从 person 看是入边）
    acts = onto.traverse(person["id"], "activity_by", "in", 1)
    for r in acts:
        aid = r["object"]["id"]
        allowed.add(aid)
        for link in ("activity_about", "activity_of_task", "activity_raises"):
            for r2 in onto.traverse(aid, link, "out", 1):
                allowed.add(r2["object"]["id"])
    # 本人请假（leave_of 指向 person，入边）
    for r in onto.traverse(person["id"], "leave_of", "in", 1):
        allowed.add(r["object"]["id"])
    return allowed


def _filter_obs(observation, allowed: set):
    """按白名单过滤一次工具观测。allowed=None → 不过滤（管理员）。
    - list[dict(id=...)]：剔除 id 不在白名单的项
    - dict(id=...)：不在白名单 → None；在则同时过滤其 out/in 邻居列表
    - 其它（None/标量/无 id 的 dict）：原样返回
    """
    if allowed is None or observation is None:
        return observation
    if isinstance(observation, list):
        return [x for x in observation if not (isinstance(x, dict) and "id" in x)
                or x["id"] in allowed]
    if isinstance(observation, dict) and "ambiguous" in observation:
        kept = [c for c in observation["ambiguous"]
                if isinstance(c, dict) and c.get("id") in allowed]
        return {"ambiguous": kept} if kept else None
    if isinstance(observation, dict) and "id" in observation:
        if observation["id"] not in allowed:
            return None
        out = dict(observation)
        for key in ("out", "in"):
            if isinstance(out.get(key), list):
                out[key] = [n for n in out[key]
                            if not (isinstance(n, dict) and "id" in n) or n["id"] in allowed]
        return out
    return observation


def _exec_tool(onto: OntologyService, action: str, args: dict):
    if action == "query_objects":
        objs = onto.query_objects(type=args.get("type"), q=args.get("q"))
        return [{"id": o["id"], "title": o.get("title"),
                 "props": o["props"]} for o in objs[:30]]
    if action == "find_object":
        ref = args.get("ref", "")
        o = onto.find_object(args.get("type"), ref)
        if o:
            return _compact_obj(o)
        # 精确没中 → 模糊回退（仅 agent 工具层；抽取仍用精确匹配防误归并）
        cands = onto.query_objects(type=args.get("type"), q=ref)
        if len(cands) == 1:
            return _compact_obj(cands[0])
        if cands:
            return {"ambiguous": [{"id": c["id"], "title": c["title"]} for c in cands[:10]]}
        return None
    if action == "get_object":
        o = onto.get_object(args["id"])
        if not o:
            return None
        nb = onto.neighbors(args["id"])
        return {**_compact_obj(o),
                "out": [{"link": n["link"], "id": n["object"]["id"],
                         "title": n["object"]["title"]} for n in nb["out"] if n["object"]],
                "in": [{"link": n["link"], "id": n["object"]["id"],
                        "title": n["object"]["title"]} for n in nb["in"] if n["object"]]}
    if action == "traverse":
        rows = onto.traverse(args["id"], args.get("link_type"),
                             args.get("direction", "out"), min(int(args.get("depth", 1)), 4))
        return [{"via": r["via"], "id": r["object"]["id"],
                 "title": r["object"]["title"], "type": r["object"]["type"]} for r in rows[:40]]
    return {"error": f"未知工具 {action}"}


def _overview(onto: OntologyService) -> str:
    """动态列出所有已注册类型中非空的对象计数（agent 能看到 R&D 域有没有数据）。"""
    counts = {}
    for t in onto.types()["objects"]:
        n = onto.count_objects(t["name"])   # SQL COUNT，不拉数据
        if n:
            counts[t["name"]] = n
    return "图谱概览（对象数）：" + ", ".join(f"{k}={v}" for k, v in counts.items())


def answer_question(config: Config, onto: OntologyService, question: str,
                    viewer_userid: str | None = None, restricted: bool = False,
                    today: str | None = None) -> dict:
    """返回 {answer, steps}。steps 为工具调用轨迹（可存/可展示）。
    restricted=True 时只允许看到与 viewer_userid 可达的对象（工具层硬过滤）。
    today（YYYY-MM-DD，缺省取当天本地日期）注入提示词，供"今天/本周"等相对时间作答。"""
    if restricted:
        allowed = _allowed_ids(onto, viewer_userid) if viewer_userid else set()
    else:
        allowed = None
    today = today or time.strftime("%Y-%m-%d", time.localtime())
    transcript = []
    for step in range(MAX_STEPS):
        user = (f"今天日期：{today}\n{_overview(onto)}\n\n问题：{question}\n\n"
                f"已有工具观测：\n{json.dumps(transcript, ensure_ascii=False)[:6000]}\n\n"
                "请输出下一步 JSON（调用工具或给 final）。")
        try:
            raw = llm_complete(config, _system_prompt(), user, json_mode=True)
            obj = _parse(raw)
        except Exception as e:  # noqa: BLE001
            return {"answer": f"（agent 出错：{e}）", "steps": transcript}
        if "final" in obj:
            return {"answer": obj["final"], "steps": transcript}
        action, args = obj.get("action"), obj.get("args", {})
        try:
            result = _filter_obs(_exec_tool(onto, action, args or {}), allowed)
        except Exception as e:  # noqa: BLE001
            result = {"error": str(e)}
        transcript.append({"action": action, "args": args, "observation": result})
        log.info("query-agent step%d: %s(%s)", step + 1, action, args)
    # 步数用尽 → 让模型基于已有观测强制收尾
    user = (f"今天日期：{today}\n问题：{question}\n\n"
            f"工具观测：\n{json.dumps(transcript, ensure_ascii=False)[:6000]}\n\n"
            "基于以上观测，直接用中文回答问题（不要再调用工具）。")
    try:
        ans = llm_complete(config, "你是知识图谱问答助手，基于给定观测作答。", user)
    except Exception as e:  # noqa: BLE001
        ans = f"（收尾出错：{e}）"
    return {"answer": ans, "steps": transcript}
