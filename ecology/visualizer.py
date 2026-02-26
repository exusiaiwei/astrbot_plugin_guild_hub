"""
可视化模块

生成研究论文级别的可视化图表：
1. 社交网络图（节点使用群友圆形头像，边表示互动关系）
2. 活跃时段热力图（7×24 矩阵）
3. 个人活跃趋势图

设计原则：
- 学术美感，不走娱乐化风格
- 清晰的标注和图例
- 适合群聊分享的尺寸和分辨率
"""
import io
import os
import asyncio
from typing import Optional

import aiohttp
import matplotlib

matplotlib.use("Agg")  # 非交互式后端

import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
import networkx as nx
import numpy as np
from PIL import Image, ImageDraw
from matplotlib.offsetbox import OffsetImage, AnnotationBbox

from astrbot.api import logger
from ..data.database import GuildHubDB, DATA_DIR
from ..utils.helpers import get_avatar_url, truncate_name

# ── 字体配置 ──
# 字体缓存目录和路径
FONT_DIR = os.path.join(DATA_DIR, "fonts")
FONT_PATH = os.path.join(FONT_DIR, "NotoSansSC-Regular.ttf")

# Noto Sans SC 下载地址（按优先级尝试多个源）
_FONT_URLS = [
    # Google Fonts 官方 GitHub（最权威）
    "https://raw.githubusercontent.com/notofonts/noto-cjk/main/Sans/SubsetOTF/SC/NotoSansSC-Regular.otf",
    # jsDelivr CDN 加速
    "https://cdn.jsdelivr.net/gh/notofonts/noto-cjk@main/Sans/SubsetOTF/SC/NotoSansSC-Regular.otf",
    # 备用：思源黑体 GitHub release
    "https://github.com/adobe-fonts/source-han-sans/raw/release/SubsetOTF/SC/SourceHanSansSC-Regular.otf",
]

# 字体初始化状态
_font_ready = False

# 学术风格配色
COLORS = {
    "bg": "#FAFBFC",
    "title": "#1A1A2E",
    "subtitle": "#555770",
    "edge_light": "#B8C4D0",
    "edge_heavy": "#2E4057",
    "node_border": "#FFFFFF",
    "grid": "#E8ECF0",
    "heatmap_cmap": "YlOrRd",
    "accent": "#4A90D9",
}

# 图片输出目录
OUTPUT_DIR = os.path.join(DATA_DIR, "output")


def _try_system_fonts() -> bool:
    """尝试使用系统已有的中文字体，成功返回 True"""
    candidates = [
        "WenQuanYi Micro Hei",
        "Noto Sans CJK SC",
        "Source Han Sans SC",
        "SimHei",
        "Microsoft YaHei",
        "PingFang SC",
    ]
    available = {f.name for f in fm.fontManager.ttflist}
    for name in candidates:
        if name in available:
            matplotlib.rcParams["font.family"] = [name, "sans-serif"]
            matplotlib.rcParams["axes.unicode_minus"] = False
            logger.info(f"使用系统中文字体: {name}")
            return True
    return False


def _register_local_font() -> bool:
    """注册已下载的本地字体文件，成功返回 True"""
    # 检查多种可能的文件名
    for ext in (".ttf", ".otf"):
        path = os.path.join(FONT_DIR, f"NotoSansSC-Regular{ext}")
        if os.path.exists(path) and os.path.getsize(path) > 10000:
            try:
                fm.fontManager.addfont(path)
                font_name = fm.FontProperties(fname=path).get_name()
                matplotlib.rcParams["font.family"] = [font_name, "sans-serif"]
                matplotlib.rcParams["axes.unicode_minus"] = False
                logger.info(f"使用下载的中文字体: {font_name} ({path})")
                return True
            except Exception as e:
                logger.warning(f"注册字体文件失败 {path}: {e}")
    return False


async def _download_font() -> bool:
    """从多个源尝试下载中文字体，成功返回 True"""
    os.makedirs(FONT_DIR, exist_ok=True)

    for url in _FONT_URLS:
        try:
            logger.info(f"正在下载中文字体: {url}")
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    url, timeout=aiohttp.ClientTimeout(total=60)
                ) as resp:
                    if resp.status == 200:
                        data = await resp.read()
                        if len(data) < 10000:
                            logger.warning(f"字体文件过小 ({len(data)} bytes)，跳过")
                            continue

                        # 根据实际内容类型决定扩展名
                        ext = ".otf" if url.endswith(".otf") else ".ttf"
                        save_path = os.path.join(
                            FONT_DIR, f"NotoSansSC-Regular{ext}"
                        )
                        with open(save_path, "wb") as f:
                            f.write(data)
                        logger.info(
                            f"字体下载完成: {save_path} "
                            f"({len(data) / 1024 / 1024:.1f} MB)"
                        )
                        return True
                    else:
                        logger.warning(f"字体下载失败 HTTP {resp.status}: {url}")
        except Exception as e:
            logger.warning(f"字体下载异常 {url}: {e}")

    logger.error("所有字体下载源均失败")
    return False


async def ensure_chinese_font():
    """
    确保中文字体可用，按以下优先级：
    1. 系统已安装的中文字体
    2. 之前下载并缓存在 data 目录的字体
    3. 从网络下载字体并缓存
    4. 回退到 sans-serif（中文会显示方块）
    """
    global _font_ready
    if _font_ready:
        return

    # 1. 尝试系统字体
    if _try_system_fonts():
        _font_ready = True
        return

    # 2. 尝试已缓存的字体
    if _register_local_font():
        _font_ready = True
        return

    # 3. 下载字体
    if await _download_font():
        if _register_local_font():
            _font_ready = True
            return

    # 4. 回退
    logger.warning(
        "未能加载中文字体，图表中的中文可能显示为方块。"
        "可手动将中文 .ttf 或 .otf 字体放入: " + FONT_DIR
    )
    matplotlib.rcParams["font.family"] = ["sans-serif"]
    matplotlib.rcParams["axes.unicode_minus"] = False
    _font_ready = True


class Visualizer:
    """可视化图表生成器"""

    def __init__(self, db: GuildHubDB):
        self.db = db
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        self._font_initialized = False

    async def _ensure_font(self):
        """确保字体已初始化（懒加载，只执行一次）"""
        if not self._font_initialized:
            await ensure_chinese_font()
            self._font_initialized = True

    # ═══════════════════════════════════════════
    # 社交网络图
    # ═══════════════════════════════════════════

    async def generate_network_graph(
        self,
        group_id: str,
        graph: nx.DiGraph,
        analysis: dict,
        days: int = 30,
    ) -> Optional[str]:
        """
        生成带有群友头像的社交网络关系图。

        Args:
            group_id: 群号
            graph: networkx 有向图
            analysis: 网络分析结果
            days: 分析天数

        Returns:
            生成的图片路径，失败返回 None
        """
        if graph.number_of_nodes() < 2:
            return None

        await self._ensure_font()

        try:
            # 1. 获取所有节点的头像
            avatars = await self._fetch_avatars(list(graph.nodes()))
            name_map = analysis.get("name_map", {})
            pagerank = analysis.get("pagerank", {})

            # 2. 计算布局
            if graph.number_of_nodes() <= 20:
                pos = nx.kamada_kawai_layout(graph)
            else:
                pos = nx.spring_layout(
                    graph, k=2.0 / (graph.number_of_nodes() ** 0.5),
                    iterations=50, seed=42
                )

            # 3. 绘制
            fig, ax = plt.subplots(1, 1, figsize=(14, 14), dpi=150)
            fig.patch.set_facecolor(COLORS["bg"])
            ax.set_facecolor(COLORS["bg"])

            # 3.1 绘制边
            self._draw_edges(ax, graph, pos)

            # 3.2 绘制头像节点
            self._draw_avatar_nodes(ax, graph, pos, avatars, name_map, pagerank)

            # 3.3 标题和注释
            ax.set_title(
                f"群社交网络图谱",
                fontsize=20,
                fontweight="bold",
                color=COLORS["title"],
                pad=20,
            )
            ax.text(
                0.5, -0.02,
                f"节点大小 ∝ PageRank · 边粗细 ∝ 互动频次 · 分析周期：近 {days} 天",
                transform=ax.transAxes,
                ha="center",
                fontsize=10,
                color=COLORS["subtitle"],
            )

            # 添加网络摘要信息
            info_text = (
                f"节点: {analysis['n_nodes']}  "
                f"边: {analysis['n_edges']}  "
                f"密度: {analysis['density']:.3f}  "
                f"聚类系数: {analysis['avg_clustering']:.3f}"
            )
            ax.text(
                0.5, -0.05,
                info_text,
                transform=ax.transAxes,
                ha="center",
                fontsize=9,
                color=COLORS["subtitle"],
                style="italic",
            )

            ax.set_xlim(-1.3, 1.3)
            ax.set_ylim(-1.3, 1.3)
            ax.axis("off")
            plt.tight_layout()

            # 4. 保存
            output_path = os.path.join(
                OUTPUT_DIR, f"network_{group_id}.png"
            )
            fig.savefig(
                output_path,
                bbox_inches="tight",
                facecolor=COLORS["bg"],
                edgecolor="none",
            )
            plt.close(fig)

            logger.info(f"社交网络图已保存: {output_path}")
            return output_path

        except Exception as e:
            logger.error(f"生成社交网络图失败: {e}")
            plt.close("all")
            return None

    def _draw_edges(self, ax, graph: nx.DiGraph, pos: dict):
        """绘制网络边（带箭头，粗细表示权重）"""
        if not graph.edges():
            return

        weights = [graph[u][v]["weight"] for u, v in graph.edges()]
        max_w = max(weights) if weights else 1
        min_w = min(weights) if weights else 1

        for (u, v), w in zip(graph.edges(), weights):
            x_start, y_start = pos[u]
            x_end, y_end = pos[v]

            # 权重映射到线宽和透明度
            if max_w > min_w:
                norm_w = (w - min_w) / (max_w - min_w)
            else:
                norm_w = 0.5

            linewidth = 0.5 + norm_w * 3.0
            alpha = 0.15 + norm_w * 0.6

            ax.annotate(
                "",
                xy=(x_end, y_end),
                xytext=(x_start, y_start),
                arrowprops=dict(
                    arrowstyle="-|>",
                    color=COLORS["edge_heavy"],
                    alpha=alpha,
                    lw=linewidth,
                    connectionstyle="arc3,rad=0.1",
                    shrinkA=25,
                    shrinkB=25,
                ),
            )

    def _draw_avatar_nodes(
        self,
        ax,
        graph: nx.DiGraph,
        pos: dict,
        avatars: dict,
        name_map: dict,
        pagerank: dict,
    ):
        """绘制头像节点"""
        pr_values = list(pagerank.values()) if pagerank else [1]
        max_pr = max(pr_values) if pr_values else 1
        min_pr = min(pr_values) if pr_values else 0

        for node in graph.nodes():
            x, y = pos[node]
            pr = pagerank.get(node, 0)

            # PageRank 映射到节点大小 (zoom factor)
            if max_pr > min_pr:
                norm_pr = (pr - min_pr) / (max_pr - min_pr)
            else:
                norm_pr = 0.5
            zoom = 0.06 + norm_pr * 0.08  # 头像缩放

            # 获取头像图片
            avatar_img = avatars.get(node)
            if avatar_img is not None:
                # 裁剪为圆形
                circle_img = self._make_circular_avatar(avatar_img, size=128)
                imagebox = OffsetImage(
                    np.array(circle_img), zoom=zoom
                )
                ab = AnnotationBbox(
                    imagebox, (x, y),
                    frameon=False,
                    pad=0,
                )
                ax.add_artist(ab)
            else:
                # 无头像时画一个纯色圆
                circle = plt.Circle(
                    (x, y), 0.04 + norm_pr * 0.03,
                    color=COLORS["accent"],
                    ec="white", lw=2,
                    zorder=5,
                )
                ax.add_patch(circle)

            # 昵称标注
            name = truncate_name(name_map.get(node, node), max_len=6)
            txt = ax.text(
                x, y - 0.08 - norm_pr * 0.04,
                name,
                ha="center",
                va="top",
                fontsize=7 + norm_pr * 3,
                color=COLORS["title"],
                fontweight="medium",
            )
            txt.set_path_effects([
                pe.withStroke(linewidth=2, foreground="white"),
            ])

    @staticmethod
    def _make_circular_avatar(
        img: Image.Image, size: int = 128
    ) -> Image.Image:
        """将方形头像裁剪为带白色边框的圆形"""
        img = img.resize((size, size), Image.LANCZOS)

        # 创建圆形蒙版
        mask = Image.new("L", (size, size), 0)
        draw = ImageDraw.Draw(mask)
        draw.ellipse((0, 0, size - 1, size - 1), fill=255)

        # 应用蒙版
        result = Image.new("RGBA", (size + 8, size + 8), (255, 255, 255, 0))

        # 白色边框
        border_draw = ImageDraw.Draw(result)
        border_draw.ellipse(
            (0, 0, size + 7, size + 7),
            fill=(255, 255, 255, 255),
        )

        # 放置裁剪后的头像
        img_rgba = img.convert("RGBA")
        circular = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        circular.paste(img_rgba, mask=mask)
        result.paste(circular, (4, 4), circular)

        return result

    async def _fetch_avatars(
        self, user_ids: list[str]
    ) -> dict[str, Optional[Image.Image]]:
        """批量异步获取 QQ 头像"""
        avatars = {}

        async def fetch_one(uid: str):
            url = get_avatar_url(uid, size=100)
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as resp:
                        if resp.status == 200:
                            data = await resp.read()
                            img = Image.open(io.BytesIO(data))
                            avatars[uid] = img
                        else:
                            avatars[uid] = None
            except Exception:
                avatars[uid] = None

        # 并发获取，限制并发数
        semaphore = asyncio.Semaphore(10)

        async def fetch_with_sem(uid):
            async with semaphore:
                await fetch_one(uid)

        await asyncio.gather(*[fetch_with_sem(uid) for uid in user_ids])
        return avatars

    # ═══════════════════════════════════════════
    # 活跃时段热力图
    # ═══════════════════════════════════════════

    async def generate_heatmap(
        self,
        group_id: str,
        matrix: list[list[int]],
        days: int = 7,
    ) -> Optional[str]:
        """
        生成 7×24 活跃时段热力图。

        Args:
            group_id: 群号
            matrix: 7×24 的消息计数矩阵
            days: 分析天数

        Returns:
            生成的图片路径
        """
        await self._ensure_font()

        try:
            data = np.array(matrix)

            fig, ax = plt.subplots(1, 1, figsize=(16, 6), dpi=150)
            fig.patch.set_facecolor(COLORS["bg"])
            ax.set_facecolor(COLORS["bg"])

            # 绘制热力图
            im = ax.imshow(
                data,
                cmap=COLORS["heatmap_cmap"],
                aspect="auto",
                interpolation="nearest",
            )

            # 坐标轴
            weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
            hours = [f"{h:02d}" for h in range(24)]

            ax.set_yticks(range(7))
            ax.set_yticklabels(weekdays, fontsize=11)
            ax.set_xticks(range(24))
            ax.set_xticklabels(hours, fontsize=9)

            ax.set_xlabel("时段（小时）", fontsize=12, color=COLORS["subtitle"])
            ax.set_ylabel("星期", fontsize=12, color=COLORS["subtitle"])

            # 在每个格子里标注数值（如果不是0）
            for i in range(7):
                for j in range(24):
                    val = data[i, j]
                    if val > 0:
                        # 根据背景深浅选择文字颜色
                        text_color = (
                            "white"
                            if val > data.max() * 0.6
                            else COLORS["title"]
                        )
                        ax.text(
                            j, i, str(val),
                            ha="center", va="center",
                            fontsize=7,
                            color=text_color,
                            fontweight="medium",
                        )

            # 色标
            cbar = fig.colorbar(im, ax=ax, shrink=0.8, pad=0.02)
            cbar.set_label("消息数量", fontsize=11, color=COLORS["subtitle"])

            # 标题
            ax.set_title(
                f"群活跃时段热力图",
                fontsize=18,
                fontweight="bold",
                color=COLORS["title"],
                pad=15,
            )
            ax.text(
                0.5, -0.12,
                f"统计周期：近 {days} 天 · 时区：UTC+8",
                transform=ax.transAxes,
                ha="center",
                fontsize=9,
                color=COLORS["subtitle"],
                style="italic",
            )

            plt.tight_layout()

            # 保存
            output_path = os.path.join(
                OUTPUT_DIR, f"heatmap_{group_id}.png"
            )
            fig.savefig(
                output_path,
                bbox_inches="tight",
                facecolor=COLORS["bg"],
                edgecolor="none",
            )
            plt.close(fig)

            logger.info(f"热力图已保存: {output_path}")
            return output_path

        except Exception as e:
            logger.error(f"生成热力图失败: {e}")
            plt.close("all")
            return None

    # ═══════════════════════════════════════════
    # 中心性排名可视化
    # ═══════════════════════════════════════════

    async def generate_centrality_chart(
        self,
        group_id: str,
        analysis: dict,
        metric: str = "pagerank",
        top_n: int = 10,
    ) -> Optional[str]:
        """
        生成中心性排名的水平条形图。

        Args:
            group_id: 群号
            analysis: 网络分析结果
            metric: 指标名 (pagerank, in_degree, betweenness)
            top_n: 显示前 N 名
        """
        await self._ensure_font()

        try:
            name_map = analysis.get("name_map", {})
            metric_data = analysis.get(metric, {})

            if not metric_data:
                return None

            # 排序取 Top N
            sorted_items = sorted(
                metric_data.items(), key=lambda x: x[1], reverse=True
            )[:top_n]

            if not sorted_items:
                return None

            # 获取头像
            user_ids = [uid for uid, _ in sorted_items]
            avatars = await self._fetch_avatars(user_ids)

            names = [
                truncate_name(name_map.get(uid, uid), 8)
                for uid, _ in sorted_items
            ]
            values = [v for _, v in sorted_items]

            # 反转以使最高排名在上方
            names.reverse()
            values.reverse()
            user_ids.reverse()

            metric_labels = {
                "pagerank": "PageRank（综合影响力）",
                "in_degree": "入度中心性（被互动频次）",
                "betweenness": "介数中心性（桥梁角色）",
            }

            fig, ax = plt.subplots(
                1, 1, figsize=(12, max(4, len(names) * 0.6)), dpi=150
            )
            fig.patch.set_facecolor(COLORS["bg"])
            ax.set_facecolor(COLORS["bg"])

            # 水平条形图
            bars = ax.barh(
                range(len(names)),
                values,
                color=COLORS["accent"],
                alpha=0.8,
                edgecolor="white",
                linewidth=0.5,
                height=0.6,
            )

            # 在条形右侧标注数值
            for i, (bar, val) in enumerate(zip(bars, values)):
                ax.text(
                    bar.get_width() + max(values) * 0.02,
                    bar.get_y() + bar.get_height() / 2,
                    f"{val:.4f}",
                    ha="left",
                    va="center",
                    fontsize=9,
                    color=COLORS["subtitle"],
                )

            # 尝试在 Y 轴标签位置放置小头像
            for i, uid in enumerate(user_ids):
                avatar_img = avatars.get(uid)
                if avatar_img is not None:
                    circle_img = self._make_circular_avatar(avatar_img, size=48)
                    imagebox = OffsetImage(np.array(circle_img), zoom=0.5)
                    ab = AnnotationBbox(
                        imagebox,
                        (0, i),
                        xybox=(-50, 0),
                        xycoords="data",
                        boxcoords="offset points",
                        frameon=False,
                        pad=0,
                    )
                    ax.add_artist(ab)

            ax.set_yticks(range(len(names)))
            ax.set_yticklabels(names, fontsize=10)
            ax.set_xlabel("指标值", fontsize=11, color=COLORS["subtitle"])
            ax.set_title(
                metric_labels.get(metric, metric),
                fontsize=16,
                fontweight="bold",
                color=COLORS["title"],
                pad=15,
            )

            # 移除上和右边框
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.spines["left"].set_color(COLORS["grid"])
            ax.spines["bottom"].set_color(COLORS["grid"])

            plt.tight_layout()

            output_path = os.path.join(
                OUTPUT_DIR, f"centrality_{metric}_{group_id}.png"
            )
            fig.savefig(
                output_path,
                bbox_inches="tight",
                facecolor=COLORS["bg"],
                edgecolor="none",
            )
            plt.close(fig)

            logger.info(f"中心性图表已保存: {output_path}")
            return output_path

        except Exception as e:
            logger.error(f"生成中心性图表失败: {e}")
            plt.close("all")
            return None
