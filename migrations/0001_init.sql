-- P0 初始 schema（运营表 + 知识库表）的 Postgres 版本。
-- 与 SQLite 版语义一致：自增主键用 IDENTITY，时间戳用 double precision（沿用 time.time()）。

CREATE TABLE IF NOT EXISTS campaigns (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        TEXT NOT NULL,
    message     TEXT NOT NULL,
    created_at  DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS sends (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    campaign_id  BIGINT,
    userid       TEXT NOT NULL,
    content      TEXT NOT NULL,
    sent_at      DOUBLE PRECISION NOT NULL,
    status       TEXT NOT NULL DEFAULT 'sent',
    error        TEXT
);
CREATE INDEX IF NOT EXISTS idx_sends_userid ON sends(userid);

CREATE TABLE IF NOT EXISTS replies (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    msgid         TEXT UNIQUE,
    from_userid   TEXT NOT NULL,
    msgtype       TEXT NOT NULL,
    content       TEXT,
    chatid        TEXT,
    chattype      TEXT,
    raw           TEXT,
    received_at   DOUBLE PRECISION NOT NULL,
    send_id       BIGINT,
    campaign_id   BIGINT
);
CREATE INDEX IF NOT EXISTS idx_replies_campaign ON replies(campaign_id);

CREATE TABLE IF NOT EXISTS inbound_raw (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cmd          TEXT,
    msgid        TEXT UNIQUE,
    from_userid  TEXT,
    chatid       TEXT,
    chattype     TEXT,
    msgtype      TEXT,
    received_at  DOUBLE PRECISION NOT NULL,
    raw          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_inbound_from ON inbound_raw(from_userid);
CREATE INDEX IF NOT EXISTS idx_inbound_cmd ON inbound_raw(cmd);

CREATE TABLE IF NOT EXISTS connection_log (
    id      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event   TEXT NOT NULL,
    at      DOUBLE PRECISION NOT NULL,
    detail  TEXT
);

CREATE TABLE IF NOT EXISTS media (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    msgid         TEXT UNIQUE,
    from_userid   TEXT,
    msgtype       TEXT,
    status        TEXT NOT NULL,
    path          TEXT,
    ext           TEXT,
    byte_size     INTEGER,
    sha256        TEXT,
    error         TEXT,
    url           TEXT,
    downloaded_at DOUBLE PRECISION
);

CREATE TABLE IF NOT EXISTS contacts (
    userid     TEXT PRIMARY KEY,
    name       TEXT,
    dept       TEXT,
    enabled    INTEGER NOT NULL DEFAULT 1,
    created_at DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name         TEXT NOT NULL,
    trigger_kind TEXT NOT NULL,
    cron_expr    TEXT,
    run_at       DOUBLE PRECISION,
    message      TEXT NOT NULL,
    recipients   TEXT NOT NULL,
    enabled      INTEGER NOT NULL DEFAULT 1,
    created_at   DOUBLE PRECISION NOT NULL,
    last_run_at  DOUBLE PRECISION
);

CREATE TABLE IF NOT EXISTS analysis_templates (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name       TEXT NOT NULL,
    scope_type TEXT NOT NULL,
    prompt     TEXT NOT NULL,
    created_at DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS analyses (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        TEXT,
    template_id BIGINT,
    scope_json  TEXT NOT NULL,
    prompt      TEXT NOT NULL,
    provider    TEXT,
    model       TEXT,
    status      TEXT NOT NULL,
    msg_count   INTEGER,
    result      TEXT,
    error       TEXT,
    created_at  DOUBLE PRECISION NOT NULL,
    finished_at DOUBLE PRECISION
);

-- 知识库
CREATE TABLE IF NOT EXISTS projects (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    canonical_name TEXT NOT NULL,
    aliases        TEXT NOT NULL DEFAULT '[]',
    description    TEXT,
    status         TEXT DEFAULT 'active',
    confirmed      INTEGER NOT NULL DEFAULT 0,
    first_seen     DOUBLE PRECISION,
    last_seen      DOUBLE PRECISION
);

CREATE TABLE IF NOT EXISTS work_entries (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    person_userid TEXT NOT NULL,
    work_date     TEXT NOT NULL,
    project_id    BIGINT,
    project_ref   TEXT,
    task_text     TEXT NOT NULL,
    category      TEXT,
    status        TEXT,
    blocker_text  TEXT,
    source_msgid  TEXT,
    msg_received_at DOUBLE PRECISION,
    confidence    DOUBLE PRECISION,
    attribution   TEXT,
    raw_excerpt   TEXT,
    created_at    DOUBLE PRECISION NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_we_person ON work_entries(person_userid);
CREATE INDEX IF NOT EXISTS idx_we_date ON work_entries(work_date);
CREATE INDEX IF NOT EXISTS idx_we_project ON work_entries(project_id);

CREATE TABLE IF NOT EXISTS leaves (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    person_userid TEXT NOT NULL,
    start_date    TEXT NOT NULL,
    end_date      TEXT NOT NULL,
    source_msgid  TEXT,
    note          TEXT,
    created_at    DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS review_queue (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    kind        TEXT NOT NULL,
    ref_table   TEXT,
    ref_id      BIGINT,
    payload     TEXT,
    status      TEXT NOT NULL DEFAULT 'pending',
    created_at  DOUBLE PRECISION NOT NULL,
    resolved_at DOUBLE PRECISION
);
CREATE INDEX IF NOT EXISTS idx_review_status ON review_queue(status);
