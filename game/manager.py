"""
游戏约战管理器

处理游戏登记、召集、查询等逻辑。
"""
import astrbot.api.message_components as Comp
from astrbot.api import logger

from ..data.database import GuildHubDB


class GameManager:
    """游戏约战功能管理"""

    def __init__(self, db: GuildHubDB):
        self.db = db

    async def register(
        self, group_id: str, user_id: str, user_name: str, game_name: str
    ) -> str:
        """登记游戏"""
        if not game_name or not game_name.strip():
            return "请指定游戏名称，例如：/约游戏 王者荣耀"

        game_name = game_name.strip()
        success = await self.db.register_game(
            group_id, user_id, user_name, game_name
        )
        if success:
            players = await self.db.get_game_players(group_id, game_name)
            return (
                f"✅ 已登记「{game_name}」\n"
                f"当前共 {len(players)} 人登记了此游戏"
            )
        else:
            return f"你已经登记过「{game_name}」了"

    async def unregister(
        self, group_id: str, user_id: str, game_name: str
    ) -> str:
        """取消游戏登记"""
        if not game_name or not game_name.strip():
            return "请指定要取消的游戏名称，例如：/取消约 王者荣耀"

        game_name = game_name.strip()
        success = await self.db.unregister_game(group_id, user_id, game_name)
        if success:
            return f"已取消「{game_name}」的登记"
        else:
            return f"你没有登记过「{game_name}」"

    async def gather(
        self, group_id: str, caller_id: str, game_name: str
    ) -> tuple[str, list]:
        """
        召集游戏玩家。
        返回 (提示文本, At组件列表)
        """
        if not game_name or not game_name.strip():
            return "请指定游戏名称，例如：/喊人 王者荣耀", []

        game_name = game_name.strip()
        players = await self.db.get_game_players(group_id, game_name)

        if not players:
            return f"目前没有人登记「{game_name}」", []

        # 过滤掉召集者自己
        others = [p for p in players if p["user_id"] != caller_id]
        if not others:
            return f"「{game_name}」目前只有你一个人登记", []

        # 构建消息链：文本 + @所有登记的人
        chain = [Comp.Plain(f"📢 {game_name} 集合！\n")]
        for player in others:
            chain.append(Comp.At(qq=int(player["user_id"])))
            chain.append(Comp.Plain(" "))

        return None, chain

    async def list_games(self, group_id: str) -> str:
        """列出群内所有登记的游戏"""
        games = await self.db.get_group_games(group_id)
        if not games:
            return "本群暂无游戏登记"

        lines = ["📋 本群游戏登记列表\n"]
        for i, g in enumerate(games, 1):
            lines.append(f"  {i}. {g['game_name']}（{g['player_count']}人）")

        lines.append(f"\n共 {len(games)} 个游戏")
        return "\n".join(lines)

    async def my_games(self, group_id: str, user_id: str) -> str:
        """查看自己登记的游戏"""
        games = await self.db.get_user_games(group_id, user_id)
        if not games:
            return "你还没有登记任何游戏\n使用 /约游戏 <游戏名> 来登记"

        lines = ["🎮 你登记的游戏\n"]
        for i, name in enumerate(games, 1):
            lines.append(f"  {i}. {name}")

        return "\n".join(lines)
