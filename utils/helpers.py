"""
工具函数模块
"""
import time
from typing import Optional

# QQ 头像 URL 模板
QQ_AVATAR_URL = "https://q1.qlogo.cn/g?b=qq&nk={qq}&s=640"
QQ_AVATAR_SMALL_URL = "https://q1.qlogo.cn/g?b=qq&nk={qq}&s=100"

# 星期映射
WEEKDAY_NAMES = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def get_avatar_url(qq: str, size: int = 640) -> str:
    """获取 QQ 头像 URL"""
    template = QQ_AVATAR_URL if size >= 640 else QQ_AVATAR_SMALL_URL
    return template.format(qq=qq)


def timestamp_now() -> int:
    """返回当前 Unix 时间戳"""
    return int(time.time())


def format_duration(seconds: int) -> str:
    """将秒数格式化为可读的时间字符串"""
    if seconds < 60:
        return f"{seconds}秒"
    elif seconds < 3600:
        return f"{seconds // 60}分钟"
    elif seconds < 86400:
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        return f"{hours}小时{minutes}分钟" if minutes else f"{hours}小时"
    else:
        days = seconds // 86400
        return f"{days}天"


def truncate_name(name: str, max_len: int = 8) -> str:
    """截断过长的昵称"""
    if len(name) <= max_len:
        return name
    return name[:max_len - 1] + "…"


def parse_at_targets(message_chain: list) -> list[str]:
    """从消息链中提取所有 @ 的目标用户 ID"""
    targets = []
    for comp in message_chain:
        if hasattr(comp, "type") and comp.type == "At":
            if hasattr(comp, "qq"):
                targets.append(str(comp.qq))
        elif isinstance(comp, dict) and comp.get("type") == "at":
            targets.append(str(comp.get("data", {}).get("qq", "")))
    return [t for t in targets if t]
