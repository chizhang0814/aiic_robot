"""中国节假日：从 holiday-cn 抓取并按年缓存，判断每天类型。

类型：workday(工作日) / weekend(周末) / holiday(法定节假日) / makeup(调休补班)。
数据源 holiday-cn 只列“特殊日”(放假/补班)，普通日按周一~五=工作日推断。
抓取失败时退化为纯工作日规则（不因一次网络失败而崩）。
"""
from __future__ import annotations

import json
import logging
import time
import urllib.request
from datetime import date

log = logging.getLogger("holidays")

SOURCE = "https://raw.githubusercontent.com/NateScarlet/holiday-cn/master/{year}.json"
CACHE_TTL = 30 * 86400  # 缓存 30 天后重抓


def _fetch_year(year: int) -> dict:
    with urllib.request.urlopen(SOURCE.format(year=year), timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


def special_days(storage, year: int) -> dict:
    """{date_str: {"name","isOffDay"}}，带 DB 缓存；抓取失败退化为空(纯工作日规则)。"""
    row = storage.db.one("SELECT data, fetched_at FROM holiday_cache WHERE year=?", (year,))
    if row and (time.time() - row["fetched_at"] < CACHE_TTL):
        data = json.loads(row["data"])
    else:
        try:
            data = _fetch_year(year)
            storage.db.execute(
                "INSERT INTO holiday_cache(year,data,fetched_at) VALUES(?,?,?) "
                "ON CONFLICT(year) DO UPDATE SET data=excluded.data, "
                "fetched_at=excluded.fetched_at",
                (year, json.dumps(data, ensure_ascii=False), time.time()))
        except Exception as e:  # noqa: BLE001
            log.warning("抓取 %s 节假日失败，退化为工作日规则：%s", year, e)
            data = json.loads(row["data"]) if row else {"days": []}
    return {d["date"]: d for d in data.get("days", [])}


def classify(date_str: str, special: dict) -> dict:
    """返回 {type, name}。special 为 special_days() 的结果。"""
    s = special.get(date_str)
    if s is not None:
        if s.get("isOffDay"):
            return {"type": "holiday", "name": s.get("name")}
        return {"type": "makeup", "name": s.get("name")}  # 调休补班（周末上班）
    wd = date.fromisoformat(date_str).weekday()
    return {"type": "weekend" if wd >= 5 else "workday", "name": None}
