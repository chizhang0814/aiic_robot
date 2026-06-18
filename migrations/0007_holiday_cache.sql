-- P10：工作日历——节假日缓存（按年存 holiday-cn 原始 JSON）
CREATE TABLE IF NOT EXISTS holiday_cache (
    year INTEGER PRIMARY KEY, data TEXT NOT NULL, fetched_at REAL NOT NULL);
