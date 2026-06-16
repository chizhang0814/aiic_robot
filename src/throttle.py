"""限频器：按会话(chat)维度的滑动窗口限速。

官方红线：单会话 30 条/分钟、1000 条/小时。这里对每个 chatid 各自计数，
超限时 acquire() 会异步等待到可发送为止，从而保护不触顶。
"""
from __future__ import annotations

import asyncio
import time
from collections import defaultdict, deque


class ChatRateLimiter:
    def __init__(self, per_minute: int = 30, per_hour: int = 1000):
        self.per_minute = per_minute
        self.per_hour = per_hour
        self._minute: dict[str, deque[float]] = defaultdict(deque)
        self._hour: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    def _trim(self, dq: deque[float], window: float, now: float) -> None:
        while dq and now - dq[0] >= window:
            dq.popleft()

    async def acquire(self, chatid: str) -> None:
        while True:
            async with self._lock:
                now = time.time()
                m, h = self._minute[chatid], self._hour[chatid]
                self._trim(m, 60.0, now)
                self._trim(h, 3600.0, now)
                if len(m) < self.per_minute and len(h) < self.per_hour:
                    m.append(now)
                    h.append(now)
                    return
                # 计算需要等待的时间：取最近窗口里最早一条到期的时刻
                waits = []
                if len(m) >= self.per_minute:
                    waits.append(60.0 - (now - m[0]))
                if len(h) >= self.per_hour:
                    waits.append(3600.0 - (now - h[0]))
                wait = max(0.05, min(waits))
            await asyncio.sleep(wait)
