-- P7：ontology props 升级 JSONB + 索引（查询从 Python 全扫下推到 SQL）
-- 注意：必须先 DROP DEFAULT，TEXT 默认值不能自动 cast 到 JSONB
ALTER TABLE objects ALTER COLUMN props DROP DEFAULT;
ALTER TABLE objects ALTER COLUMN props TYPE JSONB USING props::jsonb;
ALTER TABLE objects ALTER COLUMN props SET DEFAULT '{}'::jsonb;
ALTER TABLE links ALTER COLUMN props DROP DEFAULT;
ALTER TABLE links ALTER COLUMN props TYPE JSONB USING props::jsonb;
ALTER TABLE links ALTER COLUMN props SET DEFAULT '{}'::jsonb;
CREATE INDEX IF NOT EXISTS idx_obj_props_gin ON objects USING gin (props jsonb_path_ops);
CREATE INDEX IF NOT EXISTS idx_obj_type_title ON objects (type, lower(title));
