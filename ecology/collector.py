"""
数据采集器 — 静默监听群消息

在不干扰正常聊天的情况下，记录：
1. 每条消息的基本信息（谁、什么时候、多长）
2. @关系（谁@了谁）
3. 回复关系（谁回复了谁）

这些数据是后续所有社交网络分析和活跃度分析的基础。
"""
from astrbot.api import logger


class MessageCollector:
    """静默消息数据采集器"""

    def __init__(self, db):
        self.db = db

    async def collect(self, event) -> None:
        """
        从消息事件中采集数据。

        Args:
            event: AiocqhttpMessageEvent 对象
        """
        try:
            group_id = event.get_group_id()
            if not group_id:
                return  # 不处理私聊消息

            user_id = str(event.get_sender_id())
            user_name = event.get_sender_name() or user_id
            msg_str = event.message_str or ""

            # 1. 记录消息
            await self.db.log_message(
                group_id=group_id,
                user_id=user_id,
                user_name=user_name,
                msg_length=len(msg_str),
            )

            # 2. 提取 @关系
            await self._extract_at_relations(event, group_id, user_id)

            # 3. 提取回复关系
            await self._extract_reply_relations(event, group_id, user_id)

        except Exception as e:
            # 采集失败不应影响正常消息处理流程
            logger.debug(f"消息采集异常: {e}")

    async def _extract_at_relations(
        self, event, group_id: str, from_user: str
    ) -> None:
        """从消息链中提取 @ 关系"""
        try:
            messages = event.get_messages()
            for comp in messages:
                # 检查是否为 At 类型的消息段
                comp_type = getattr(comp, "type", None)
                if comp_type and str(comp_type).lower() in ("at",):
                    qq = getattr(comp, "qq", None)
                    if qq and str(qq) != from_user:
                        await self.db.log_interaction(
                            group_id=group_id,
                            from_user=from_user,
                            to_user=str(qq),
                            interaction_type="at",
                        )
        except Exception as e:
            logger.debug(f"提取 @ 关系异常: {e}")

    async def _extract_reply_relations(
        self, event, group_id: str, from_user: str
    ) -> None:
        """从消息中提取回复关系"""
        try:
            # OneBot v11 协议中，回复消息会在消息链中包含 Reply 类型
            messages = event.get_messages()
            for comp in messages:
                comp_type = getattr(comp, "type", None)
                if comp_type and str(comp_type).lower() in ("reply",):
                    # Reply 消息段通常包含原消息的 user_id
                    # 不同实现可能用不同的属性名
                    reply_user = None

                    # 尝试从 Reply 组件获取原消息发送者
                    if hasattr(comp, "sender_id"):
                        reply_user = str(comp.sender_id)
                    elif hasattr(comp, "data") and isinstance(comp.data, dict):
                        reply_user = str(comp.data.get("sender_id", ""))

                    # 如果直接获取不到发送者，尝试从 raw_message 获取
                    if not reply_user:
                        raw = getattr(event, "message_obj", None)
                        if raw and hasattr(raw, "raw_message"):
                            raw_msg = raw.raw_message
                            if isinstance(raw_msg, dict):
                                # OneBot v11 raw event 格式
                                reply_user = self._extract_reply_user_from_raw(
                                    raw_msg
                                )

                    if reply_user and reply_user != from_user:
                        await self.db.log_interaction(
                            group_id=group_id,
                            from_user=from_user,
                            to_user=reply_user,
                            interaction_type="reply",
                        )
                    break  # 一条消息只能回复一个人

        except Exception as e:
            logger.debug(f"提取回复关系异常: {e}")

    @staticmethod
    def _extract_reply_user_from_raw(raw_msg) -> str | None:
        """从 OneBot v11 原始消息中提取被回复者的 user_id"""
        try:
            if isinstance(raw_msg, list):
                for seg in raw_msg:
                    if seg.get("type") == "reply":
                        return str(seg.get("data", {}).get("sender_id", ""))
            elif isinstance(raw_msg, dict):
                message = raw_msg.get("message", [])
                if isinstance(message, list):
                    for seg in message:
                        if seg.get("type") == "reply":
                            return str(
                                seg.get("data", {}).get("sender_id", "")
                            )
        except Exception:
            pass
        return None
