"""发送任务(campaign)：把一条消息按节流逐一推送给联系人名单，并落库。

实测教训（errcode 846607）：除了文档写明的"单会话 30 条/分钟"，机器人整体的
主动推送还有更严的瞬时频控。因此：
- 串行发送 + 每条间隔 SEND_GAP 秒（全局节奏，不再并发突发）；
- 命中 846607 的人进入重试队列，等 RETRY_WAIT 秒后重发（最多 MAX_RETRY 轮）；
- 发送在后台任务中进行，run_campaign 立即返回 campaign_id（送达状态查 sends 表）。
"""
from __future__ import annotations

import asyncio
import csv
import logging
from typing import Iterable, Optional

from .storage import Storage
from .throttle import ChatRateLimiter
from .wecom_client import WecomBotClient

log = logging.getLogger("campaign")

SEND_GAP = 1.5          # 相邻两条主动推送的最小间隔（秒）
RETRY_WAIT = 65         # 命中机器人级限频后的等待
MAX_RETRY = 3
RETRY_ERRCODES = {846607}


def load_contacts(csv_path: str) -> list[dict]:
    """读取 contacts.csv（列：userid,name）。"""
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        return [row for row in csv.DictReader(f) if row.get("userid")]


async def _send_paced(message: str, userids: list[str], client: WecomBotClient,
                      storage: Storage, limiter: ChatRateLimiter,
                      campaign_id: Optional[int]) -> None:
    pending = [(u, 0) for u in userids]
    while pending:
        retry: list[tuple[str, int]] = []
        for uid, att in pending:
            await limiter.acquire(uid)
            try:
                ack = await client.send_markdown(uid, message)
                code = ack.get("errcode", 0)
                if code == 0:
                    storage.record_send(uid, message, campaign_id)
                elif code in RETRY_ERRCODES and att + 1 < MAX_RETRY:
                    retry.append((uid, att + 1))
                    log.info("限频(846607) %s，稍后第 %d 次重试", uid, att + 1)
                else:
                    storage.record_send(uid, message, campaign_id,
                                        status="failed", error=str(ack))
                    log.warning("发给 %s 失败：%s", uid, ack)
            except Exception as e:  # noqa: BLE001
                if att + 1 < MAX_RETRY:
                    retry.append((uid, att + 1))
                else:
                    storage.record_send(uid, message, campaign_id,
                                        status="failed", error=str(e))
                    log.warning("发给 %s 异常：%s", uid, e)
            await asyncio.sleep(SEND_GAP)
        pending = retry
        if pending:
            log.info("%d 人待重试，等待 %ds 让机器人限频窗口恢复", len(pending), RETRY_WAIT)
            await asyncio.sleep(RETRY_WAIT)
    log.info("活动 %s 发送流程结束", campaign_id)


async def run_campaign(
    name: str,
    message: str,
    contacts: Iterable[dict],
    client: WecomBotClient,
    storage: Storage,
    limiter: ChatRateLimiter,
    campaign_id: Optional[int] = None,
) -> int:
    """发起一次群发：立即返回 campaign_id，发送（含限频重试）在后台进行。
    送达状态见 sends 表 / 活动详情页。"""
    cid = campaign_id if campaign_id is not None else storage.create_campaign(name, message)
    userids = [c["userid"] for c in contacts if c.get("userid")]
    log.info("活动[%s]#%s 开始后台发送，目标 %d 人", name, cid, len(userids))
    asyncio.create_task(_send_paced(message, userids, client, storage, limiter, cid))
    return cid
