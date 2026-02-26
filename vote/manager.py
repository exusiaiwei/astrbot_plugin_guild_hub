"""
轻量级投票模块

提供群内提案投票功能。不与 QQAdmin 的投票禁言重叠，
仅做通用提案投票。
"""
from ..data.database import GuildHubDB
from ..utils.helpers import format_duration


class VoteManager:
    """群投票管理"""

    def __init__(self, db: GuildHubDB):
        self.db = db

    async def create(
        self,
        group_id: str,
        initiator_id: str,
        initiator_name: str,
        content: str,
        duration_minutes: int = 30,
    ) -> str:
        """发起投票"""
        if not content or not content.strip():
            return "请输入提案内容，例如：/发起投票 明天组织线下聚会 30"

        # 检查是否有进行中的投票
        active = await self.db.get_active_proposal(group_id)
        if active:
            return (
                f"当前有进行中的投票：\n"
                f"「{active['content']}」\n"
                f"赞成 {active['agree']} / 反对 {active['disagree']}\n"
                f"请等待当前投票结束"
            )

        proposal_id = await self.db.create_proposal(
            group_id=group_id,
            content=content.strip(),
            initiator_id=initiator_id,
            initiator_name=initiator_name,
            duration_minutes=duration_minutes,
        )

        return (
            f"📋 投票 #{proposal_id} 已发起\n"
            f"提案：{content.strip()}\n"
            f"发起人：{initiator_name}\n"
            f"有效期：{format_duration(duration_minutes * 60)}\n"
            f"\n发送 /赞成 或 /反对 进行投票"
        )

    async def vote(
        self, group_id: str, user_id: str, choice: str
    ) -> str:
        """投票（赞成/反对）"""
        active = await self.db.get_active_proposal(group_id)
        if not active:
            return "当前没有进行中的投票"

        success = await self.db.cast_vote(active["id"], user_id, choice)
        if not success:
            return "你已经投过票了"

        # 获取更新后的结果
        updated = await self.db.get_active_proposal(group_id)
        choice_text = "赞成" if choice == "agree" else "反对"
        return (
            f"✅ 已投「{choice_text}」\n"
            f"当前：赞成 {updated['agree']} / 反对 {updated['disagree']}"
        )

    async def status(self, group_id: str) -> str:
        """查看当前投票状态"""
        active = await self.db.get_active_proposal(group_id)
        if not active:
            return "当前没有进行中的投票"

        import time
        remaining = active["end_time"] - int(time.time())
        remaining_str = format_duration(max(0, remaining))

        return (
            f"📋 投票 #{active['id']}\n"
            f"提案：{active['content']}\n"
            f"发起人：{active['initiator_name']}\n"
            f"赞成：{active['agree']} / 反对：{active['disagree']}\n"
            f"剩余时间：{remaining_str}"
        )
