"""
活跃度分析模块

提供基于时间维度的群活跃度分析：
- 热力图数据（星期 × 小时）
- 日报/周报统计
- 活跃度排行
- 个人画像
"""
import time
from datetime import datetime, timezone, timedelta
from typing import Optional

from ..data.database import GuildHubDB

# 中国标准时间
CST = timezone(timedelta(hours=8))


class ActivityAnalyzer:
    """活跃度分析器"""

    def __init__(self, db: GuildHubDB):
        self.db = db

    async def get_heatmap_data(
        self, group_id: str, days: int = 7
    ) -> Optional[list[list[int]]]:
        """
        生成 7×24 的热力图矩阵 (weekday × hour)。

        返回：matrix[weekday][hour] = message_count
              weekday: 0=周一, 6=周日
              hour: 0-23
        """
        records = await self.db.get_message_counts_by_hour(group_id, days)
        if not records:
            return None

        matrix = [[0] * 24 for _ in range(7)]
        for record in records:
            dt = datetime.fromtimestamp(record["timestamp"], tz=CST)
            weekday = dt.weekday()  # 0=Monday
            hour = dt.hour
            matrix[weekday][hour] += 1

        return matrix

    async def get_daily_report(
        self, group_id: str, days: int = 1
    ) -> str:
        """生成群日报文本"""
        stats = await self.db.get_daily_stats(group_id, days)
        top_users = await self.db.get_active_users(group_id, days, limit=10)

        period = "今日" if days == 1 else f"近 {days} 天"

        lines = [
            f"═══ 群活跃度报告（{period}）═══",
            "",
            "── 基本统计 ──",
            f"  消息总量：{stats['total_messages']}",
            f"  活跃成员：{stats['active_users']} 人",
            f"  互动次数：{stats['total_interactions']}（@ 和回复）",
        ]

        if stats["active_users"] > 0:
            avg_msg = stats["total_messages"] / stats["active_users"]
            lines.append(f"  人均发言：{avg_msg:.1f} 条")

        if top_users:
            lines.extend(["", "── 发言量排行 ──"])
            for i, user in enumerate(top_users[:10], 1):
                name = user["user_name"] or user["user_id"]
                lines.append(
                    f"  {i}. {name}：{user['msg_count']} 条"
                    f"（{user['total_chars']} 字）"
                )

        return "\n".join(lines)

    async def get_user_profile(
        self, group_id: str, user_id: str, days: int = 30
    ) -> Optional[str]:
        """生成个人群聊画像"""
        user_name = await self.db.get_user_name(group_id, user_id)
        timestamps = await self.db.get_user_message_timestamps(
            group_id, user_id, days
        )

        if not timestamps:
            return f"{user_name} 在近 {days} 天内没有发言记录"

        # 统计活跃时段分布
        hour_dist = [0] * 24
        weekday_dist = [0] * 7
        for ts in timestamps:
            dt = datetime.fromtimestamp(ts, tz=CST)
            hour_dist[dt.hour] += 1
            weekday_dist[dt.weekday()] += 1

        # 找出最活跃的时段
        peak_hour = hour_dist.index(max(hour_dist))
        peak_weekday = weekday_dist.index(max(weekday_dist))
        weekday_names = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

        # 活跃时段分类
        morning = sum(hour_dist[6:12])
        afternoon = sum(hour_dist[12:18])
        evening = sum(hour_dist[18:24])
        night = sum(hour_dist[0:6])
        total = len(timestamps)

        time_categories = [
            ("上午 (6-12)", morning),
            ("下午 (12-18)", afternoon),
            ("晚间 (18-24)", evening),
            ("深夜 (0-6)", night),
        ]
        time_categories.sort(key=lambda x: x[1], reverse=True)

        lines = [
            f"═══ 成员画像：{user_name} ═══",
            f"分析周期：近 {days} 天",
            "",
            "── 基本统计 ──",
            f"  总发言数：{total} 条",
            f"  日均发言：{total / days:.1f} 条",
            "",
            "── 活跃规律 ──",
            f"  峰值时段：{peak_hour}:00-{peak_hour + 1}:00",
            f"  峰值星期：{weekday_names[peak_weekday]}",
            "",
            "── 时段偏好 ──",
        ]

        for category, count in time_categories:
            pct = count / total * 100 if total > 0 else 0
            bar = "█" * int(pct / 5) + "░" * (20 - int(pct / 5))
            lines.append(f"  {category} {bar} {pct:.0f}%")

        return "\n".join(lines)
