"""
打断心流 — 随机禁言模块

针对指定的目标用户，在其发送随机条数消息后，
禁言一个不大不小、刚好足以打断心流的时长。
"""

import random
from typing import Optional

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent

from ..data.database import GuildHubDB

MSG_THRESHOLD_RANGE = (5, 20)
MUTE_DURATION_RANGE = (60, 300)


class FlowBreaker:
    """打断心流管理器"""

    def __init__(self, db: GuildHubDB):
        self.db = db
        self._counters: dict[tuple[str, str], dict] = {}

    def _new_threshold(self) -> int:
        return random.randint(*MSG_THRESHOLD_RANGE)

    def _new_duration(self) -> int:
        return random.randint(*MUTE_DURATION_RANGE)

    def _get_counter(self, group_id: str, user_id: str) -> dict:
        key = (group_id, user_id)
        if key not in self._counters:
            self._counters[key] = {
                "count": 0,
                "threshold": self._new_threshold(),
            }
        return self._counters[key]

    async def add_target(
        self, group_id: str, user_id: str, added_by: str
    ) -> bool:
        success = await self.db.add_mute_target(group_id, user_id, added_by)
        if success:
            self._get_counter(group_id, user_id)
        return success

    async def remove_target(self, group_id: str, user_id: str) -> bool:
        success = await self.db.remove_mute_target(group_id, user_id)
        if success:
            self._counters.pop((group_id, user_id), None)
        return success

    async def get_targets(self, group_id: str) -> list[dict]:
        return await self.db.get_mute_targets(group_id)

    async def on_message(self, event: AstrMessageEvent) -> Optional[int]:
        """
        处理群消息，检查是否为盯梢目标并决定是否触发禁言。
        返回禁言秒数（触发时），否则返回 None。
        """
        group_id = event.get_group_id()
        user_id = str(event.get_sender_id())
        if not group_id or not user_id:
            return None

        if not await self.db.is_mute_target(group_id, user_id):
            return None

        counter = self._get_counter(group_id, user_id)
        counter["count"] += 1

        if counter["count"] < counter["threshold"]:
            return None

        duration = self._new_duration()
        counter["count"] = 0
        counter["threshold"] = self._new_threshold()

        success = await self._mute_user(event, group_id, user_id, duration)
        if success:
            logger.info(
                f"打断心流: 群{group_id} 用户{user_id} "
                f"被禁言 {duration} 秒"
            )
            return duration
        return None

    async def _mute_user(
        self,
        event: AstrMessageEvent,
        group_id: str,
        user_id: str,
        duration: int,
    ) -> bool:
        try:
            from astrbot.core.platform.sources.aiocqhttp.aiocqhttp_message_event import (
                AiocqhttpMessageEvent,
            )

            if not isinstance(event, AiocqhttpMessageEvent):
                return False

            client = event.bot
            await client.api.call_action(
                "set_group_ban",
                group_id=int(group_id),
                user_id=int(user_id),
                duration=duration,
            )
            return True
        except Exception as e:
            logger.error(f"打断心流禁言失败: {e}")
            return False
