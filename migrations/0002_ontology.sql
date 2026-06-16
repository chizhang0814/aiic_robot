-- P1 Ontology 核心：类型登记 + 通用对象/关系 + Action 审计（含提案队列）。
-- props/JSON 字段用 TEXT 存（双后端可移植；规模上来再在 PG 切 JSONB + GIN，service API 不变）。

CREATE TABLE IF NOT EXISTS object_types (
    name        TEXT PRIMARY KEY,
    label       TEXT,
    domain      TEXT,
    prop_schema TEXT,            -- JSON：属性名列表
    icon        TEXT,
    created_at  DOUBLE PRECISION
);

CREATE TABLE IF NOT EXISTS link_types (
    name        TEXT PRIMARY KEY,
    label       TEXT,
    from_type   TEXT,
    to_type     TEXT,
    cardinality TEXT,
    prop_schema TEXT,
    created_at  DOUBLE PRECISION
);

CREATE TABLE IF NOT EXISTS objects (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    type       TEXT NOT NULL,
    title      TEXT,
    props      TEXT NOT NULL DEFAULT '{}',
    status     TEXT,
    confidence DOUBLE PRECISION,
    source     TEXT,
    created_by TEXT,
    created_at DOUBLE PRECISION NOT NULL,
    updated_at DOUBLE PRECISION
);
CREATE INDEX IF NOT EXISTS idx_obj_type ON objects(type);

CREATE TABLE IF NOT EXISTS links (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    type       TEXT NOT NULL,
    from_id    BIGINT NOT NULL,
    to_id      BIGINT NOT NULL,
    props      TEXT DEFAULT '{}',
    confidence DOUBLE PRECISION,
    source     TEXT,
    created_by TEXT,
    created_at DOUBLE PRECISION NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_link_from ON links(from_id, type);
CREATE INDEX IF NOT EXISTS idx_link_to ON links(to_id, type);
CREATE INDEX IF NOT EXISTS idx_link_type ON links(type);

-- 一切写回的审计 + 提案队列（status=proposed 即"待确认"）
CREATE TABLE IF NOT EXISTS action_log (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    action      TEXT NOT NULL,
    actor       TEXT,
    actor_kind  TEXT,            -- user / agent
    params      TEXT,            -- JSON
    target_ids  TEXT,            -- JSON 数组
    before_json TEXT,
    after_json  TEXT,
    status      TEXT NOT NULL,   -- proposed / applied / rejected
    reason      TEXT,
    created_at  DOUBLE PRECISION NOT NULL,
    decided_at  DOUBLE PRECISION,
    decided_by  TEXT
);
CREATE INDEX IF NOT EXISTS idx_action_status ON action_log(status);
