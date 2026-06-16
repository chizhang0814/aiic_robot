"""企业微信智能机器人 —— 长连接(WebSocket)客户端。

协议要点（来自官方文档 https://developer.work.weixin.qq.com/document/path/101463）：
  - 地址：wss://openws.work.weixin.qq.com ，每个机器人同一时间仅允许一条有效长连接
  - 订阅：{"cmd":"aibot_subscribe","headers":{"req_id":..},"body":{"bot_id":..,"secret":..}}
  - 心跳：{"cmd":"ping","headers":{"req_id":..}}  建议 30s 一次，服务端回 errcode:0
  - 主动推送：{"cmd":"aibot_send_msg","headers":{"req_id":..},
              "body":{"chatid":<单聊填userid>,"chat_type":1,"msgtype":"markdown","markdown":{"content":..}}}
  - 接收回调：cmd == "aibot_msg_callback"，body 含 msgid / msgtype / from.userid / chattype
  - 长连接模式消息本身无需加解密（多媒体下载件才需用 aeskey 解密）

⚠️ 开放点（实施第一步必须用真机验证，见 plan 第五节 #1）：
  aibot_send_msg 能否推送给「尚未与机器人开过会话」的成员。若受限，则需先用
  自建应用 message/send 做首次触达，或引导成员先点一下机器人。
"""
from __future__ import annotations

import asyncio
import json
import logging
import uuid
from typing import Awaitable, Callable, Optional

import websockets

log = logging.getLogger("wecom")

ReplyHandler = Callable[[dict], Awaitable[None]]
StatusHandler = Callable[[str, Optional[str]], Awaitable[None]]


class WecomBotClient:
    def __init__(
        self,
        ws_url: str,
        bot_id: str,
        secret: str,
        heartbeat_seconds: int = 30,
        on_reply: Optional[ReplyHandler] = None,
        on_raw: Optional[ReplyHandler] = None,
        on_status: Optional[StatusHandler] = None,
    ):
        self.ws_url = ws_url
        self.bot_id = bot_id
        self.secret = secret
        self.heartbeat_seconds = heartbeat_seconds
        self.on_reply = on_reply
        # on_raw：每条服务端推送(带 cmd)都会触发，传入完整原始 msg，用于全量归档
        self.on_raw = on_raw
        # on_status：连接 up/down 时触发，(event, detail)，用于记录离线窗口
        self.on_status = on_status
        self._ws: Optional[websockets.WebSocketClientProtocol] = None
        self._pending: dict[str, asyncio.Future] = {}
        self._connected = asyncio.Event()

    @staticmethod
    def _req_id() -> str:
        return uuid.uuid4().hex

    async def _send_raw(self, payload: dict) -> None:
        assert self._ws is not None, "WebSocket 未连接"
        await self._ws.send(json.dumps(payload, ensure_ascii=False))

    async def _request(self, payload: dict, timeout: float = 10.0) -> dict:
        """发送一条带 req_id 的请求并等待对应 ack。"""
        req_id = payload["headers"]["req_id"]
        fut: asyncio.Future = asyncio.get_event_loop().create_future()
        self._pending[req_id] = fut
        try:
            await self._send_raw(payload)
            return await asyncio.wait_for(fut, timeout)
        finally:
            self._pending.pop(req_id, None)

    def _fail_pending(self) -> None:
        """断线时拒绝所有未完成请求，避免 _request 干等到超时。"""
        for fut in self._pending.values():
            if not fut.done():
                fut.set_exception(ConnectionError("连接已断开"))
        self._pending.clear()

    # ---------- 公开 API ----------
    async def send_markdown(self, userid: str, content: str) -> dict:
        """向单个成员(单聊)主动推送一条 markdown 消息。返回服务端 ack。"""
        await self._connected.wait()
        payload = {
            "cmd": "aibot_send_msg",
            "headers": {"req_id": self._req_id()},
            "body": {
                "chatid": userid,      # 单聊：chatid 填 userid
                "chat_type": 1,        # 1=单聊
                "msgtype": "markdown",
                "markdown": {"content": content},
            },
        }
        return await self._request(payload)

    # ---------- 连接生命周期 ----------
    async def run_forever(self) -> None:
        """带自动重连的主循环。断线后退避重连。"""
        backoff = 1
        while True:
            was_up = False
            reason: Optional[str] = None
            try:
                # ping_interval=None：关闭 websockets 自带的 WS 协议层 ping，
                # 否则会与腾讯 openws 的应用层心跳({"cmd":"ping"})冲突，约 20s 后
                # 触发 1002 invalid opcode 断连。心跳改由 _heartbeat_loop 应用层发送。
                async with websockets.connect(
                    self.ws_url, max_size=8 * 1024 * 1024, ping_interval=None
                ) as ws:
                    self._ws = ws
                    # 关键：必须先启动 recv loop，再订阅。否则订阅回执无人读取，
                    # _request 会一直等不到 ack 而超时（死锁）。
                    recv_task = asyncio.create_task(self._recv_loop())
                    try:
                        await self._subscribe()
                        self._connected.set()
                        backoff = 1
                        was_up = True
                        log.info("长连接已建立并订阅成功")
                        await self._emit_status("up", None)
                        hb = asyncio.create_task(self._heartbeat_loop())
                        try:
                            await recv_task  # 阻塞直到断线
                        finally:
                            hb.cancel()
                    finally:
                        recv_task.cancel()
            except Exception as e:  # noqa: BLE001
                reason = str(e) or type(e).__name__
                log.warning("长连接断开：%s，%ss 后重连", e, backoff)
            finally:
                self._connected.clear()
                self._ws = None
                self._fail_pending()
                if was_up:
                    await self._emit_status("down", reason)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 60)

    async def _emit_status(self, event: str, detail: Optional[str]) -> None:
        if self.on_status:
            try:
                await self.on_status(event, detail)
            except Exception:  # noqa: BLE001
                log.exception("记录连接状态出错")

    async def _subscribe(self) -> None:
        payload = {
            "cmd": "aibot_subscribe",
            "headers": {"req_id": self._req_id()},
            "body": {"bot_id": self.bot_id, "secret": self.secret},
        }
        ack = await self._request(payload)
        if ack.get("errcode", 0) != 0:
            raise RuntimeError(f"订阅失败: {ack}")

    async def _heartbeat_loop(self) -> None:
        while True:
            await asyncio.sleep(self.heartbeat_seconds)
            try:
                await self._request(
                    {"cmd": "ping", "headers": {"req_id": self._req_id()}}, timeout=10
                )
            except Exception as e:  # noqa: BLE001
                log.warning("心跳失败：%s", e)
                if self._ws is not None:
                    await self._ws.close()
                return

    async def _recv_loop(self) -> None:
        assert self._ws is not None
        async for raw in self._ws:
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                log.warning("收到非 JSON 消息：%r", raw)
                continue
            await self._dispatch(msg)

    async def _dispatch(self, msg: dict) -> None:
        # 1) 是某个请求的 ack？按 req_id 唤醒等待者
        req_id = msg.get("headers", {}).get("req_id")
        if req_id and req_id in self._pending:
            fut = self._pending[req_id]
            if not fut.done():
                fut.set_result(msg)
            return
        cmd = msg.get("cmd")
        # 2) 全量归档：所有服务端推送(消息回调/事件回调)先原样存底
        if cmd and self.on_raw:
            try:
                await self.on_raw(msg)
            except Exception:  # noqa: BLE001
                log.exception("归档原始消息出错")
        # 3) 用户消息回调（结构化处理）
        if cmd == "aibot_msg_callback":
            if self.on_reply:
                try:
                    await self.on_reply(msg.get("body", {}))
                except Exception:  # noqa: BLE001
                    log.exception("处理回复回调出错")
            return
        # 4) 其他事件回调（进入会话、模板卡片点击、用户反馈等）——已由 on_raw 存底
        log.debug("事件/未处理消息：%s", cmd)


def extract_text(body: dict) -> Optional[str]:
    """从回调 body 中尽力取出文本内容。
    text → text.content；voice → voice.content（企业微信已自动转写的文字）。
    其它类型返回 None。"""
    mt = body.get("msgtype")
    if mt == "text":
        return body.get("text", {}).get("content")
    if mt == "voice":  # 语音已被企业微信转写为文字，直接当文本用
        return body.get("voice", {}).get("content")
    return None
