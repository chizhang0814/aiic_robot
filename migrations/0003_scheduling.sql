-- P6-a/P6-e：日报应报追踪表 + jobs 支持多种任务类型（发消息/提醒/跑分析）

-- 每人每天"该不该报/报没报"：驱动提醒、漏报识别、晚回复回填
CREATE TABLE IF NOT EXISTS expected_logs (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    person_userid TEXT NOT NULL,
    log_date      TEXT NOT NULL,              -- YYYY-MM-DD
    status        TEXT NOT NULL DEFAULT 'pending',  -- pending / reported / leave
    reminded_at   DOUBLE PRECISION,
    filled_by_msgid TEXT,
    created_at    DOUBLE PRECISION NOT NULL,
    updated_at    DOUBLE PRECISION,
    UNIQUE(person_userid, log_date)
);
CREATE INDEX IF NOT EXISTS idx_expected_status ON expected_logs(person_userid, status);

-- jobs 任务类型扩展：send(发消息) / reminder(日报提醒) / analysis(跑分析)
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS kind TEXT NOT NULL DEFAULT 'send';
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS analysis_prompt TEXT;
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS analysis_scope TEXT;
