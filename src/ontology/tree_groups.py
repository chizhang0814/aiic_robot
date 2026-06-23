# src/ontology/tree_groups.py
"""树视图的关系分组配置：判断在配置、机械遍历在代码。

TREE_GROUPS[对象类型] = 有序分组列表，每组 (label, link_type, direction[, opts])。
  direction="in"：link.to_id 是本节点（子=from_id）；"out"：link.from_id 是本节点（子=to_id）。
  opts 可含 {"exclude_if_has": (link_type, direction)}：排除「在该方向已有此 link」的子对象。

ROOT_MODES[根名] = 顶层节点类型 + 收起态概要计数 badges + 可选 top_only（只取无此出边的对象）。
"""
from __future__ import annotations

TREE_GROUPS = {
    "Project": [
        ("任务", "task_part_of", "in"),
        ("参与人", "works_on", "in"),
        ("直接活动", "activity_about", "in",
         {"exclude_if_has": ("activity_of_task", "out")}),
    ],
    "Task": [
        ("活动", "activity_of_task", "in"),
        ("卡点", "blocker_on", "in"),
        ("所属项目", "task_part_of", "out"),
    ],
    "Activity": [
        ("卡点", "activity_raises", "out"),
    ],
    "Department": [
        ("子部门", "dept_part_of", "in"),
        ("成员", "member_of", "in"),
    ],
    "Person": [
        ("参与项目", "works_on", "out"),
        ("活动", "activity_by", "in"),
        ("请假", "leave_of", "in"),
        ("出差", "trip_of", "in"),
    ],
}

ROOT_MODES = {
    "project": {
        "type": "Project",
        "badges": [("任务", "task_part_of", "in"),
                   ("活动", "activity_about", "in"),
                   ("人", "works_on", "in")],
    },
    "dept": {
        "type": "Department",
        "top_only": ("dept_part_of", "out"),   # 无上级部门的才是根
        "badges": [("成员", "member_of", "in"),
                   ("子部门", "dept_part_of", "in")],
    },
    "task": {
        "type": "Task",
        "badges": [("活动", "activity_of_task", "in"),
                   ("卡点", "blocker_on", "in")],
    },
}
