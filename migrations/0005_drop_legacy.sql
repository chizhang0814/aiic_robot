-- P8：下线 P2 之前的旧知识库表（已无人写入；动手前核实全部 0 行）。
-- 知识数据现统一在 ontology(objects/links/action_log)。
DROP TABLE IF EXISTS work_entries;
DROP TABLE IF EXISTS projects;
DROP TABLE IF EXISTS leaves;
DROP TABLE IF EXISTS review_queue;
