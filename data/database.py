"""
数据持久化层 — 基于 aiosqlite 的异步 SQLite 数据库管理

按 AstrBot 开发规范，数据存储在 data/ 目录下，不存放于插件自身目录。
"""
import os
import time
import aiosqlite
from typing import Optional

from astrbot.api import logger

# 数据目录：遵循 AstrBot 规范，存储于 data/ 下
DATA_DIR = os.path.join("data", "astrbot_plugin_guild_hub")
DB_PATH = os.path.join(DATA_DIR, "guild_hub.db")

# 默认数据保留天数
DEFAULT_RETENTION_DAYS = 30


class GuildHubDB:
    """Guild Hub 数据库管理器"""

    def __init__(self, retention_days: int = DEFAULT_RETENTION_DAYS):
        self.retention_days = retention_days
        self.db: Optional[aiosqlite.Connection] = None

    async def init(self):
        """初始化数据库连接和表结构"""
        os.makedirs(DATA_DIR, exist_ok=True)
        self.db = await aiosqlite.connect(DB_PATH)
        self.db.row_factory = aiosqlite.Row
        await self._create_tables()
        await self._cleanup_old_data()
        logger.info(f"GuildHubDB 初始化完成，数据目录: {DATA_DIR}")

    async def _create_tables(self):
        """创建所有表"""
        await self.db.executescript("""
            -- 消息记录：用于活跃度分析
            CREATE TABLE IF NOT EXISTS message_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                user_name TEXT DEFAULT '',
                timestamp INTEGER NOT NULL,
                msg_length INTEGER DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS idx_msg_group_time
                ON message_log(group_id, timestamp);
            CREATE INDEX IF NOT EXISTS idx_msg_user
                ON message_log(group_id, user_id);

            -- 互动边：用于社交网络分析
            -- interaction_type: 'at' (主动@) 或 'reply' (回复)
            CREATE TABLE IF NOT EXISTS interaction_edges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id TEXT NOT NULL,
                from_user TEXT NOT NULL,
                to_user TEXT NOT NULL,
                interaction_type TEXT NOT NULL,
                timestamp INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_edge_group_time
                ON interaction_edges(group_id, timestamp);

            -- 游戏登记
            CREATE TABLE IF NOT EXISTS game_registrations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                user_name TEXT DEFAULT '',
                game_name TEXT NOT NULL,
                registered_at INTEGER NOT NULL,
                UNIQUE(group_id, user_id, game_name)
            );

            -- 投票/提案
            CREATE TABLE IF NOT EXISTS proposals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id TEXT NOT NULL,
                content TEXT NOT NULL,
                initiator_id TEXT NOT NULL,
                initiator_name TEXT DEFAULT '',
                start_time INTEGER NOT NULL,
                end_time INTEGER NOT NULL,
                status TEXT DEFAULT 'active'
            );

            -- 投票记录
            CREATE TABLE IF NOT EXISTS ballot_records (
                proposal_id INTEGER NOT NULL,
                user_id TEXT NOT NULL,
                choice TEXT NOT NULL,
                UNIQUE(proposal_id, user_id),
                FOREIGN KEY (proposal_id) REFERENCES proposals(id)
            );

            -- 用户名缓存（用于可视化时显示昵称）
            CREATE TABLE IF NOT EXISTS user_cache (
                group_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                user_name TEXT DEFAULT '',
                updated_at INTEGER NOT NULL,
                PRIMARY KEY (group_id, user_id)
            );

            -- 打断心流：盯梢目标
            CREATE TABLE IF NOT EXISTS mute_targets (
                group_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                added_by TEXT NOT NULL,
                added_at INTEGER NOT NULL,
                PRIMARY KEY (group_id, user_id)
            );
        """)
        await self.db.commit()

    async def _cleanup_old_data(self):
        """清理超过保留期的旧数据"""
        cutoff = int(time.time()) - self.retention_days * 86400
        await self.db.execute(
            "DELETE FROM message_log WHERE timestamp < ?", (cutoff,)
        )
        await self.db.execute(
            "DELETE FROM interaction_edges WHERE timestamp < ?", (cutoff,)
        )
        await self.db.commit()
        logger.info(f"已清理 {self.retention_days} 天前的旧数据")

    # ──────── 消息记录 ────────

    async def log_message(
        self, group_id: str, user_id: str, user_name: str, msg_length: int
    ):
        """记录一条消息"""
        now = int(time.time())
        await self.db.execute(
            "INSERT INTO message_log (group_id, user_id, user_name, timestamp, msg_length) "
            "VALUES (?, ?, ?, ?, ?)",
            (group_id, user_id, user_name, now, msg_length),
        )
        # 同时更新用户名缓存
        await self.db.execute(
            "INSERT OR REPLACE INTO user_cache (group_id, user_id, user_name, updated_at) "
            "VALUES (?, ?, ?, ?)",
            (group_id, user_id, user_name, now),
        )
        await self.db.commit()

    async def log_interaction(
        self,
        group_id: str,
        from_user: str,
        to_user: str,
        interaction_type: str,
    ):
        """记录一次互动（@ 或 回复）"""
        now = int(time.time())
        await self.db.execute(
            "INSERT INTO interaction_edges "
            "(group_id, from_user, to_user, interaction_type, timestamp) "
            "VALUES (?, ?, ?, ?, ?)",
            (group_id, from_user, to_user, interaction_type, now),
        )
        await self.db.commit()

    # ──────── 活跃度查询 ────────

    async def get_message_counts_by_hour(
        self, group_id: str, days: int = 7
    ) -> list[dict]:
        """获取按星期×小时分组的消息计数，用于热力图"""
        cutoff = int(time.time()) - days * 86400
        cursor = await self.db.execute(
            """
            SELECT timestamp FROM message_log
            WHERE group_id = ? AND timestamp >= ?
            """,
            (group_id, cutoff),
        )
        rows = await cursor.fetchall()
        return [{"timestamp": row[0]} for row in rows]

    async def get_active_users(
        self, group_id: str, days: int = 7, limit: int = 20
    ) -> list[dict]:
        """获取活跃用户排行"""
        cutoff = int(time.time()) - days * 86400
        cursor = await self.db.execute(
            """
            SELECT user_id, user_name, COUNT(*) as msg_count,
                   SUM(msg_length) as total_chars
            FROM message_log
            WHERE group_id = ? AND timestamp >= ?
            GROUP BY user_id
            ORDER BY msg_count DESC
            LIMIT ?
            """,
            (group_id, cutoff, limit),
        )
        rows = await cursor.fetchall()
        return [
            {
                "user_id": row[0],
                "user_name": row[1],
                "msg_count": row[2],
                "total_chars": row[3],
            }
            for row in rows
        ]

    async def get_daily_stats(self, group_id: str, days: int = 1) -> dict:
        """获取日报统计数据"""
        cutoff = int(time.time()) - days * 86400
        # 总消息数
        cursor = await self.db.execute(
            "SELECT COUNT(*) FROM message_log WHERE group_id = ? AND timestamp >= ?",
            (group_id, cutoff),
        )
        total_msgs = (await cursor.fetchone())[0]
        # 活跃人数
        cursor = await self.db.execute(
            "SELECT COUNT(DISTINCT user_id) FROM message_log "
            "WHERE group_id = ? AND timestamp >= ?",
            (group_id, cutoff),
        )
        active_users = (await cursor.fetchone())[0]
        # 总互动数
        cursor = await self.db.execute(
            "SELECT COUNT(*) FROM interaction_edges "
            "WHERE group_id = ? AND timestamp >= ?",
            (group_id, cutoff),
        )
        total_interactions = (await cursor.fetchone())[0]
        return {
            "total_messages": total_msgs,
            "active_users": active_users,
            "total_interactions": total_interactions,
        }

    # ──────── 社交网络查询 ────────

    async def get_interaction_edges(
        self, group_id: str, days: int = 30
    ) -> list[dict]:
        """获取互动边数据，用于构建社交网络图"""
        cutoff = int(time.time()) - days * 86400
        cursor = await self.db.execute(
            """
            SELECT from_user, to_user, interaction_type, COUNT(*) as weight
            FROM interaction_edges
            WHERE group_id = ? AND timestamp >= ?
            GROUP BY from_user, to_user
            ORDER BY weight DESC
            """,
            (group_id, cutoff),
        )
        rows = await cursor.fetchall()
        return [
            {
                "from_user": row[0],
                "to_user": row[1],
                "interaction_type": row[2],
                "weight": row[3],
            }
            for row in rows
        ]

    async def get_all_active_members(
        self, group_id: str, days: int = 30
    ) -> list[dict]:
        """获取所有活跃成员（在网络图中出现过的）"""
        cutoff = int(time.time()) - days * 86400
        cursor = await self.db.execute(
            """
            SELECT DISTINCT user_id, user_name FROM (
                SELECT user_id, user_name FROM user_cache
                WHERE group_id = ?
                AND user_id IN (
                    SELECT DISTINCT user_id FROM message_log
                    WHERE group_id = ? AND timestamp >= ?
                )
            )
            """,
            (group_id, group_id, cutoff),
        )
        rows = await cursor.fetchall()
        return [{"user_id": row[0], "user_name": row[1]} for row in rows]

    async def get_user_name(self, group_id: str, user_id: str) -> str:
        """从缓存获取用户昵称"""
        cursor = await self.db.execute(
            "SELECT user_name FROM user_cache WHERE group_id = ? AND user_id = ?",
            (group_id, user_id),
        )
        row = await cursor.fetchone()
        return row[0] if row else user_id

    async def get_user_message_timestamps(
        self, group_id: str, user_id: str, days: int = 30
    ) -> list[int]:
        """获取某用户的所有消息时间戳"""
        cutoff = int(time.time()) - days * 86400
        cursor = await self.db.execute(
            "SELECT timestamp FROM message_log "
            "WHERE group_id = ? AND user_id = ? AND timestamp >= ?",
            (group_id, user_id, cutoff),
        )
        rows = await cursor.fetchall()
        return [row[0] for row in rows]

    # ──────── 游戏约战 ────────

    async def register_game(
        self, group_id: str, user_id: str, user_name: str, game_name: str
    ) -> bool:
        """登记游戏，返回是否成功（重复登记返回 False）"""
        try:
            now = int(time.time())
            await self.db.execute(
                "INSERT INTO game_registrations "
                "(group_id, user_id, user_name, game_name, registered_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (group_id, user_id, user_name, game_name, now),
            )
            await self.db.commit()
            return True
        except aiosqlite.IntegrityError:
            return False

    async def unregister_game(
        self, group_id: str, user_id: str, game_name: str
    ) -> bool:
        """取消游戏登记，返回是否成功"""
        cursor = await self.db.execute(
            "DELETE FROM game_registrations "
            "WHERE group_id = ? AND user_id = ? AND game_name = ?",
            (group_id, user_id, game_name),
        )
        await self.db.commit()
        return cursor.rowcount > 0

    async def get_game_players(
        self, group_id: str, game_name: str
    ) -> list[dict]:
        """获取某游戏的所有登记玩家"""
        cursor = await self.db.execute(
            "SELECT user_id, user_name FROM game_registrations "
            "WHERE group_id = ? AND game_name = ?",
            (group_id, game_name),
        )
        rows = await cursor.fetchall()
        return [{"user_id": row[0], "user_name": row[1]} for row in rows]

    async def get_group_games(self, group_id: str) -> list[dict]:
        """获取群内所有登记的游戏及人数"""
        cursor = await self.db.execute(
            "SELECT game_name, COUNT(*) as player_count "
            "FROM game_registrations WHERE group_id = ? "
            "GROUP BY game_name ORDER BY player_count DESC",
            (group_id,),
        )
        rows = await cursor.fetchall()
        return [{"game_name": row[0], "player_count": row[1]} for row in rows]

    async def get_user_games(
        self, group_id: str, user_id: str
    ) -> list[str]:
        """获取某用户登记的所有游戏"""
        cursor = await self.db.execute(
            "SELECT game_name FROM game_registrations "
            "WHERE group_id = ? AND user_id = ?",
            (group_id, user_id),
        )
        rows = await cursor.fetchall()
        return [row[0] for row in rows]

    # ──────── 打断心流（盯梢） ────────

    async def add_mute_target(
        self, group_id: str, user_id: str, added_by: str
    ) -> bool:
        try:
            now = int(time.time())
            await self.db.execute(
                "INSERT INTO mute_targets (group_id, user_id, added_by, added_at) "
                "VALUES (?, ?, ?, ?)",
                (group_id, user_id, added_by, now),
            )
            await self.db.commit()
            return True
        except aiosqlite.IntegrityError:
            return False

    async def remove_mute_target(
        self, group_id: str, user_id: str
    ) -> bool:
        cursor = await self.db.execute(
            "DELETE FROM mute_targets WHERE group_id = ? AND user_id = ?",
            (group_id, user_id),
        )
        await self.db.commit()
        return cursor.rowcount > 0

    async def get_mute_targets(self, group_id: str) -> list[dict]:
        cursor = await self.db.execute(
            "SELECT user_id, added_by, added_at FROM mute_targets WHERE group_id = ?",
            (group_id,),
        )
        rows = await cursor.fetchall()
        return [
            {"user_id": row[0], "added_by": row[1], "added_at": row[2]}
            for row in rows
        ]

    async def is_mute_target(self, group_id: str, user_id: str) -> bool:
        cursor = await self.db.execute(
            "SELECT 1 FROM mute_targets WHERE group_id = ? AND user_id = ?",
            (group_id, user_id),
        )
        return await cursor.fetchone() is not None

    # ──────── 投票 ────────

    async def create_proposal(
        self,
        group_id: str,
        content: str,
        initiator_id: str,
        initiator_name: str,
        duration_minutes: int,
    ) -> int:
        """创建投票提案，返回提案 ID"""
        now = int(time.time())
        end_time = now + duration_minutes * 60
        cursor = await self.db.execute(
            "INSERT INTO proposals "
            "(group_id, content, initiator_id, initiator_name, start_time, end_time) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (group_id, content, initiator_id, initiator_name, now, end_time),
        )
        await self.db.commit()
        return cursor.lastrowid

    async def cast_vote(
        self, proposal_id: int, user_id: str, choice: str
    ) -> bool:
        """投票，返回是否成功（重复投票返回 False）"""
        try:
            await self.db.execute(
                "INSERT INTO ballot_records (proposal_id, user_id, choice) "
                "VALUES (?, ?, ?)",
                (proposal_id, user_id, choice),
            )
            await self.db.commit()
            return True
        except aiosqlite.IntegrityError:
            return False

    async def get_active_proposal(self, group_id: str) -> Optional[dict]:
        """获取群内当前活跃的投票"""
        now = int(time.time())
        cursor = await self.db.execute(
            "SELECT id, content, initiator_name, start_time, end_time "
            "FROM proposals WHERE group_id = ? AND status = 'active' AND end_time > ? "
            "ORDER BY start_time DESC LIMIT 1",
            (group_id, now),
        )
        row = await cursor.fetchone()
        if not row:
            return None
        # 获取投票结果
        pid = row[0]
        agree_cursor = await self.db.execute(
            "SELECT COUNT(*) FROM ballot_records WHERE proposal_id = ? AND choice = 'agree'",
            (pid,),
        )
        disagree_cursor = await self.db.execute(
            "SELECT COUNT(*) FROM ballot_records WHERE proposal_id = ? AND choice = 'disagree'",
            (pid,),
        )
        agree_count = (await agree_cursor.fetchone())[0]
        disagree_count = (await disagree_cursor.fetchone())[0]
        return {
            "id": row[0],
            "content": row[1],
            "initiator_name": row[2],
            "start_time": row[3],
            "end_time": row[4],
            "agree": agree_count,
            "disagree": disagree_count,
        }

    # ──────── 生命周期 ────────

    async def close(self):
        """关闭数据库连接"""
        if self.db:
            await self.db.close()
            logger.info("GuildHubDB 已关闭")
