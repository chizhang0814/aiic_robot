催办漏报的人：
1. 用 missing_report 拿到今天（或指定日）漏报名单（people:[{userid,name}]）。
2. 若名单为空 → final 告知"今天无人漏报，无需催办"。
3. 否则调用 send_message，recipients 填这些 userid 列表，message 写一句礼貌催办，例如：
   "今天还没收到你的日报，方便的话回复一下今天的工作或请假，谢谢～"
4. send_message 会进审批队列。final 里说明"已拟好催办给 N 人（列名字），待你审批发送"。
不要把催办发给名单外的人；不要重复发。
