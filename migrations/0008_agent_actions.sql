-- P11：管理员助手 agent 的审批队列
CREATE TABLE IF NOT EXISTS agent_actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT, action TEXT NOT NULL, params TEXT NOT NULL,
    summary TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
    created_at REAL NOT NULL, decided_at REAL, decided_by TEXT, result TEXT);
