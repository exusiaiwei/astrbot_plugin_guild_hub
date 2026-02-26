"""
Guild Hub · 群生态 — AstrBot 插件主入口

一个基于社会网络分析 (SNA) 的群生态洞察工具，
兼具游戏约战等群互动功能。

仅支持 aiocqhttp (NapCat / OneBot v11) 平台。
"""
import asyncio

from astrbot.api.event import filter, AstrMessageEvent
from astrbot.api.star import Context, Star, register
from astrbot.api import logger
from astrbot.core.star.filter.event_message_type import EventMessageType

from .data.database import GuildHubDB
from .game.manager import GameManager
from .ecology.collector import MessageCollector
from .ecology.network import NetworkAnalyzer
from .ecology.activity import ActivityAnalyzer
from .ecology.visualizer import Visualizer
from .vote.manager import VoteManager


@register(
    "astrbot_plugin_guild_hub",
    "exusiai",
    "群社交网络分析与互动中心",
    "0.1.1",
    "https://github.com/exusiai/astrbot_plugin_guild_hub",
)
class GuildHubPlugin(Star):
    """Guild Hub 插件主类"""

    def __init__(self, context: Context):
        super().__init__(context)
        self.context = context
        self.db = GuildHubDB(retention_days=30)
        self.game = GameManager(self.db)
        self.collector = MessageCollector(self.db)
        self.network = NetworkAnalyzer(self.db)
        self.activity = ActivityAnalyzer(self.db)
        self.visualizer = Visualizer(self.db)
        self.vote_mgr = VoteManager(self.db)

    async def initialize(self):
        """插件初始化"""
        await self.db.init()
        logger.info("Guild Hub 插件已初始化")

    # ═══════════════════════════════════════════
    # 静默数据采集（监听所有群消息）
    # ═══════════════════════════════════════════

    @filter.platform_adapter_type(filter.PlatformAdapterType.AIOCQHTTP)
    @filter.event_message_type(EventMessageType.GROUP_MESSAGE)
    async def on_group_message(self, event: AstrMessageEvent):
        """静默采集群消息数据，不产生任何回复"""
        await self.collector.collect(event)
        # 不 yield 任何内容，不干扰消息传播

    # ═══════════════════════════════════════════
    # 🎮 游戏约战指令
    # ═══════════════════════════════════════════

    @filter.command("约游戏", desc="登记想玩的游戏")
    async def cmd_register_game(
        self, event: AstrMessageEvent, game_name: str = ""
    ):
        """约游戏 <游戏名> — 登记你想玩的游戏"""
        group_id = event.get_group_id()
        if not group_id:
            yield event.plain_result("此命令仅在群聊中可用")
            return
        result = await self.game.register(
            group_id,
            str(event.get_sender_id()),
            event.get_sender_name(),
            game_name,
        )
        yield event.plain_result(result)

    @filter.command("取消约", desc="取消游戏登记")
    async def cmd_unregister_game(
        self, event: AstrMessageEvent, game_name: str = ""
    ):
        """取消约 <游戏名> — 取消某个游戏的登记"""
        group_id = event.get_group_id()
        if not group_id:
            yield event.plain_result("此命令仅在群聊中可用")
            return
        result = await self.game.unregister(
            group_id, str(event.get_sender_id()), game_name
        )
        yield event.plain_result(result)

    @filter.command("喊人", desc="召集游戏玩家")
    async def cmd_gather(
        self, event: AstrMessageEvent, game_name: str = ""
    ):
        """喊人 <游戏名> — @所有登记了该游戏的群友"""
        group_id = event.get_group_id()
        if not group_id:
            yield event.plain_result("此命令仅在群聊中可用")
            return
        text, chain = await self.game.gather(
            group_id, str(event.get_sender_id()), game_name
        )
        if text:
            yield event.plain_result(text)
        else:
            yield event.chain_result(chain)

    @filter.command("游戏列表", desc="查看群内游戏登记")
    async def cmd_list_games(self, event: AstrMessageEvent):
        """查看本群所有登记的游戏"""
        group_id = event.get_group_id()
        if not group_id:
            yield event.plain_result("此命令仅在群聊中可用")
            return
        result = await self.game.list_games(group_id)
        yield event.plain_result(result)

    @filter.command("我的游戏", desc="查看自己登记的游戏")
    async def cmd_my_games(self, event: AstrMessageEvent):
        """查看自己登记了哪些游戏"""
        group_id = event.get_group_id()
        if not group_id:
            yield event.plain_result("此命令仅在群聊中可用")
            return
        result = await self.game.my_games(
            group_id, str(event.get_sender_id())
        )
        yield event.plain_result(result)

    # ═══════════════════════════════════════════
    # 📊 群生态分析指令
    # ═══════════════════════════════════════════

    @filter.command("群网络图", alias={"社交网络图"}, desc="生成群社交关系网络图")
    async def cmd_network_graph(
        self, event: AstrMessageEvent, days: int = 30
    ):
        """群网络图 [天数] — 生成带头像的社交网络关系图谱"""
        group_id = event.get_group_id()
        if not group_id:
            yield event.plain_result("此命令仅在群聊中可用")
            return

        yield event.plain_result("正在生成社交网络图谱，请稍候...")

        analysis = await self.network.analyze_network(group_id, days)
        if not analysis:
            yield event.plain_result(
                "数据不足，需要至少 3 个有互动关系的成员。\n"
                "请等待插件采集到足够的 @ 和回复数据。"
            )
            return

        graph = analysis["graph"]
        img_path = await self.visualizer.generate_network_graph(
            group_id, graph, analysis, days
        )

        if img_path:
            yield event.image_result(img_path)
        else:
            yield event.plain_result("图表生成失败，请查看日志")

    @filter.command("网络分析", alias={"群分析"}, desc="社交网络结构分析报告")
    async def cmd_network_analysis(
        self, event: AstrMessageEvent, days: int = 30
    ):
        """网络分析 [天数] — 输出网络密度、聚类系数、小世界商等指标"""
        group_id = event.get_group_id()
        if not group_id:
            yield event.plain_result("此命令仅在群聊中可用")
            return

        report = await self.network.format_analysis_report(group_id, days)
        if report:
            # 文本较长，使用 text_to_image 渲染
            try:
                url = await self.text_to_image(report)
                yield event.image_result(url)
            except Exception:
                yield event.plain_result(report)
        else:
            yield event.plain_result("分析失败，数据可能不足")

    @filter.command("中心性分析", alias={"中心性"}, desc="中心性指标排名")
    async def cmd_centrality(
        self,
        event: AstrMessageEvent,
        metric: str = "pagerank",
        days: int = 30,
    ):
        """中心性分析 [指标] [天数] — 可选指标: pagerank, in_degree, betweenness"""
        group_id = event.get_group_id()
        if not group_id:
            yield event.plain_result("此命令仅在群聊中可用")
            return

        valid_metrics = {"pagerank", "in_degree", "betweenness"}
        if metric not in valid_metrics:
            yield event.plain_result(
                f"可选指标：{', '.join(valid_metrics)}\n"
                f"示例：/中心性分析 pagerank 30"
            )
            return

        yield event.plain_result("正在计算中心性指标...")

        analysis = await self.network.analyze_network(group_id, days)
        if not analysis:
            yield event.plain_result("数据不足，无法计算中心性指标")
            return

        img_path = await self.visualizer.generate_centrality_chart(
            group_id, analysis, metric
        )
        if img_path:
            yield event.image_result(img_path)
        else:
            yield event.plain_result("图表生成失败")

    @filter.command("群热力图", alias={"热力图"}, desc="群活跃时段热力图")
    async def cmd_heatmap(
        self, event: AstrMessageEvent, days: int = 7
    ):
        """群热力图 [天数] — 生成 7×24 活跃时段热力图"""
        group_id = event.get_group_id()
        if not group_id:
            yield event.plain_result("此命令仅在群聊中可用")
            return

        yield event.plain_result("正在生成活跃时段热力图...")

        matrix = await self.activity.get_heatmap_data(group_id, days)
        if not matrix:
            yield event.plain_result("暂无足够的消息数据，请等待数据采集。")
            return

        img_path = await self.visualizer.generate_heatmap(
            group_id, matrix, days
        )
        if img_path:
            yield event.image_result(img_path)
        else:
            yield event.plain_result("热力图生成失败")

    @filter.command("群报告", alias={"群日报"}, desc="群活跃度报告")
    async def cmd_daily_report(
        self, event: AstrMessageEvent, days: int = 1
    ):
        """群报告 [天数] — 群活跃度统计报告"""
        group_id = event.get_group_id()
        if not group_id:
            yield event.plain_result("此命令仅在群聊中可用")
            return

        report = await self.activity.get_daily_report(group_id, days)
        yield event.plain_result(report)

    @filter.command("活跃排行", desc="群成员活跃度排行")
    async def cmd_active_ranking(
        self, event: AstrMessageEvent, days: int = 7
    ):
        """活跃排行 [天数] — 按发言数排名"""
        group_id = event.get_group_id()
        if not group_id:
            yield event.plain_result("此命令仅在群聊中可用")
            return

        report = await self.activity.get_daily_report(group_id, days)
        yield event.plain_result(report)

    @filter.command("成员画像", desc="个人群聊行为画像")
    async def cmd_user_profile(
        self, event: AstrMessageEvent, days: int = 30
    ):
        """成员画像 [天数] — 查看自己或被@者的群聊行为画像"""
        group_id = event.get_group_id()
        if not group_id:
            yield event.plain_result("此命令仅在群聊中可用")
            return

        # 检查是否@了某人，如果是则查看被@者的画像
        target_id = str(event.get_sender_id())
        messages = event.get_messages()
        for comp in messages:
            comp_type = getattr(comp, "type", None)
            if comp_type and str(comp_type).lower() == "at":
                qq = getattr(comp, "qq", None)
                if qq:
                    target_id = str(qq)
                    break

        profile = await self.activity.get_user_profile(
            group_id, target_id, days
        )
        if profile:
            yield event.plain_result(profile)
        else:
            yield event.plain_result("暂无足够的数据")

    # ═══════════════════════════════════════════
    # 🗳️ 投票指令
    # ═══════════════════════════════════════════

    @filter.command("发起投票", desc="发起一个群投票")
    async def cmd_start_vote(
        self,
        event: AstrMessageEvent,
        content: str = "",
        duration: int = 30,
    ):
        """发起投票 <提案内容> [时长分钟] — 默认 30 分钟"""
        group_id = event.get_group_id()
        if not group_id:
            yield event.plain_result("此命令仅在群聊中可用")
            return

        result = await self.vote_mgr.create(
            group_id,
            str(event.get_sender_id()),
            event.get_sender_name(),
            content,
            duration,
        )
        yield event.plain_result(result)

    @filter.command("赞成", desc="投赞成票")
    async def cmd_vote_agree(self, event: AstrMessageEvent):
        """赞成 — 对当前投票投赞成票"""
        group_id = event.get_group_id()
        if not group_id:
            yield event.plain_result("此命令仅在群聊中可用")
            return
        result = await self.vote_mgr.vote(
            group_id, str(event.get_sender_id()), "agree"
        )
        yield event.plain_result(result)

    @filter.command("反对", desc="投反对票")
    async def cmd_vote_disagree(self, event: AstrMessageEvent):
        """反对 — 对当前投票投反对票"""
        group_id = event.get_group_id()
        if not group_id:
            yield event.plain_result("此命令仅在群聊中可用")
            return
        result = await self.vote_mgr.vote(
            group_id, str(event.get_sender_id()), "disagree"
        )
        yield event.plain_result(result)

    @filter.command("投票状态", desc="查看当前投票")
    async def cmd_vote_status(self, event: AstrMessageEvent):
        """查看当前进行中的投票状态"""
        group_id = event.get_group_id()
        if not group_id:
            yield event.plain_result("此命令仅在群聊中可用")
            return
        result = await self.vote_mgr.status(group_id)
        yield event.plain_result(result)

    # ═══════════════════════════════════════════
    # 📖 帮助
    # ═══════════════════════════════════════════

    @filter.command("hub帮助", alias={"guildhub", "群生态帮助"}, desc="查看 Guild Hub 帮助")
    async def cmd_help(self, event: AstrMessageEvent):
        """查看 Guild Hub 所有可用指令"""
        help_text = """═══ Guild Hub · 群生态 ═══

🎮 游戏约战
  /约游戏 <游戏名>    登记想玩的游戏
  /取消约 <游戏名>    取消登记
  /喊人 <游戏名>      召集所有登记者
  /游戏列表           查看本群游戏列表
  /我的游戏           查看自己的游戏

📊 群生态分析
  /群网络图 [天数]     社交网络关系图谱
  /网络分析 [天数]     网络结构分析报告
  /中心性分析 [指标]   中心性排名图表
  /群热力图 [天数]     活跃时段热力图
  /群报告 [天数]       群活跃度报告
  /活跃排行 [天数]     发言量排行
  /成员画像 [@]        个人行为画像

🗳️ 群投票
  /发起投票 <内容> [分钟]
  /赞成 | /反对
  /投票状态

中心性指标: pagerank, in_degree, betweenness
插件会静默采集群聊互动数据用于分析。"""
        try:
            url = await self.text_to_image(help_text)
            yield event.image_result(url)
        except Exception:
            yield event.plain_result(help_text)

    # ═══════════════════════════════════════════
    # 生命周期
    # ═══════════════════════════════════════════

    async def terminate(self):
        """插件卸载时清理资源"""
        await self.db.close()
        logger.info("Guild Hub 插件已停止")
