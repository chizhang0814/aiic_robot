"""领域包：对象类型 + 关系类型的声明式定义。启动时注册进类型登记表。

- work-tracking：现在用（日报→项目/任务/人/卡点/请假）。
- rnd：型号研制/飞机设计骨架（现在定义，后续填充）。两包通过 Task→delivers→Requirement、
  Program→contains→Project 等衔接。加领域 = 往这里加一个 PACK，不改引擎。
"""
from __future__ import annotations

WORK_TRACKING = {
    "domain": "work-tracking",
    "objects": [
        {"name": "Person", "label": "人员", "props": ["userid", "name", "active"]},
        {"name": "Department", "label": "部门", "props": ["wecom_id", "parent_id", "status"]},
        {"name": "Project", "label": "项目", "props": ["code", "aliases", "description"]},
        {"name": "Activity", "label": "工作活动",
         "props": ["work_date", "category", "status", "text", "blocker_text",
                   "attribution", "source_msgid"]},
        {"name": "Task", "label": "任务", "props": ["title", "started_on", "last_on", "status"]},
        {"name": "Blocker", "label": "卡点", "props": ["text", "status"]},
        {"name": "Leave", "label": "请假", "props": ["start_date", "end_date", "period"]},
        {"name": "Trip", "label": "出差",
         "props": ["start_date", "end_date", "location", "purpose"]},
    ],
    "links": [
        {"name": "activity_by", "label": "由谁做", "from": "Activity", "to": "Person"},
        {"name": "activity_about", "label": "关于项目", "from": "Activity", "to": "Project"},
        {"name": "activity_of_task", "label": "属于任务", "from": "Activity", "to": "Task"},
        {"name": "task_part_of", "label": "属于项目", "from": "Task", "to": "Project"},
        {"name": "works_on", "label": "参与", "from": "Person", "to": "Project"},
        {"name": "activity_raises", "label": "引出卡点", "from": "Activity", "to": "Blocker"},
        {"name": "blocker_on", "label": "卡在", "from": "Blocker", "to": "Task"},
        {"name": "leave_of", "label": "请假人", "from": "Leave", "to": "Person"},
        {"name": "trip_of", "label": "出差人", "from": "Trip", "to": "Person"},
        {"name": "member_of", "label": "属于部门", "from": "Person", "to": "Department"},
        {"name": "dept_part_of", "label": "上级部门", "from": "Department", "to": "Department"},
    ],
}

RND = {
    "domain": "rnd",
    "objects": [
        {"name": "Program", "label": "型号/项目群", "props": ["code", "name", "phase"]},
        {"name": "Requirement", "label": "需求", "props": ["ref", "level", "text", "status"]},
        {"name": "Component", "label": "部件/系统", "props": ["pn", "name", "kind"]},
        {"name": "Document", "label": "文档", "props": ["title", "doc_no", "version"]},
        {"name": "Test", "label": "试验/验证", "props": ["name", "kind", "result"]},
        {"name": "ChangeRequest", "label": "变更", "props": ["ref", "title", "status"]},
        {"name": "Milestone", "label": "里程碑", "props": ["name", "due"]},
        {"name": "Risk", "label": "风险", "props": ["title", "level", "status"]},
    ],
    "links": [
        {"name": "program_contains", "label": "包含项目", "from": "Program", "to": "Project"},
        {"name": "req_satisfied_by", "label": "由谁满足", "from": "Requirement", "to": "Component"},
        {"name": "component_part_of", "label": "装配于", "from": "Component", "to": "Component"},
        {"name": "test_verifies", "label": "验证需求", "from": "Test", "to": "Requirement"},
        {"name": "change_affects", "label": "影响", "from": "ChangeRequest", "to": "Component"},
        {"name": "task_delivers", "label": "交付", "from": "Task", "to": "Requirement"},
        {"name": "responsible_for", "label": "负责", "from": "Person", "to": "Component"},
        {"name": "milestone_of", "label": "属于型号", "from": "Milestone", "to": "Program"},
        {"name": "risk_on", "label": "风险针对", "from": "Risk", "to": "Component"},
    ],
}

ALL_PACKS = [WORK_TRACKING, RND]
