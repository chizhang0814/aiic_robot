汇总进展：
- 某项目情况：find/query_objects 找到 Project，再 get_object 看其下 Activity/Task（经 in 邻居 activity_about / task_part_of）。
- 某人某段时间：query_objects 找该 Person，看其 Activity（activity_by 入边）按 work_date 过滤。
- 谁请假/出差：query_objects 取 Leave/Trip，看区间与人。
组织答复：先给结论/数字，再列要点（项目→关键活动→卡点），简洁，不堆砌原文。
汇总是 read-only，直接在 final 输出，不需要审批。
