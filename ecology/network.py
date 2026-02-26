"""
社交网络分析模块

基于社会网络分析 (Social Network Analysis, SNA) 方法，
对群聊互动数据进行结构性分析。

主要指标：
- 度中心性 (Degree Centrality)：节点的直接连接数量
- 介数中心性 (Betweenness Centrality)：节点作为"桥梁"的重要程度
- PageRank：节点在网络中的全局重要性
- 聚类系数 (Clustering Coefficient)：局部聚集程度
- 平均路径长度：网络的"小世界"程度
"""
import networkx as nx
from typing import Optional

from astrbot.api import logger
from ..data.database import GuildHubDB


class NetworkAnalyzer:
    """群社交网络分析器"""

    def __init__(self, db: GuildHubDB):
        self.db = db

    async def build_graph(
        self, group_id: str, days: int = 30
    ) -> nx.DiGraph:
        """
        从互动数据构建有向加权社交网络图。

        节点 = 群成员
        边 = 互动关系 (@ 或 回复)
        边权重 = 互动次数
        """
        edges = await self.db.get_interaction_edges(group_id, days)
        G = nx.DiGraph()

        for edge in edges:
            from_u = edge["from_user"]
            to_u = edge["to_user"]

            if G.has_edge(from_u, to_u):
                G[from_u][to_u]["weight"] += edge["weight"]
            else:
                G.add_edge(from_u, to_u, weight=edge["weight"])

        logger.info(
            f"构建社交网络图：{G.number_of_nodes()} 个节点，"
            f"{G.number_of_edges()} 条边"
        )
        return G

    async def analyze_network(
        self, group_id: str, days: int = 30
    ) -> Optional[dict]:
        """
        执行完整的网络结构分析。

        返回包含各项指标的字典。
        """
        G = await self.build_graph(group_id, days)

        if G.number_of_nodes() < 3:
            return None  # 节点太少，无法进行有意义的分析

        # 转换为无向图以计算某些指标
        G_undirected = G.to_undirected()

        # ── 基本统计 ──
        n_nodes = G.number_of_nodes()
        n_edges = G.number_of_edges()
        density = nx.density(G)

        # ── 度中心性 ──
        in_degree = nx.in_degree_centrality(G)
        out_degree = nx.out_degree_centrality(G)

        # ── 介数中心性 ──
        betweenness = nx.betweenness_centrality(
            G, weight="weight", normalized=True
        )

        # ── PageRank ──
        try:
            pagerank = nx.pagerank(G, weight="weight")
        except Exception:
            pagerank = {n: 1.0 / n_nodes for n in G.nodes()}

        # ── 聚类系数 ──
        clustering = nx.clustering(G_undirected)
        avg_clustering = nx.average_clustering(G_undirected)

        # ── 连通性与路径 ──
        if nx.is_connected(G_undirected):
            avg_path_length = nx.average_shortest_path_length(G_undirected)
        else:
            # 取最大连通子图的平均路径长度
            largest_cc = max(nx.connected_components(G_undirected), key=len)
            subgraph = G_undirected.subgraph(largest_cc)
            if len(largest_cc) >= 2:
                avg_path_length = nx.average_shortest_path_length(subgraph)
            else:
                avg_path_length = 0
        n_components = nx.number_connected_components(G_undirected)

        # ── 小世界商 (Small-World Quotient) ──
        # σ = (C / C_rand) / (L / L_rand)
        # C_rand ≈ k/n, L_rand ≈ ln(n)/ln(k) (对于ER随机图)
        small_world_sigma = self._compute_small_world_quotient(
            n_nodes, n_edges, avg_clustering, avg_path_length
        )

        # ── 互惠性 (Reciprocity) ──
        reciprocity = nx.reciprocity(G) if n_edges > 0 else 0

        # ── 获取用户名映射 ──
        name_map = {}
        for node in G.nodes():
            name_map[node] = await self.db.get_user_name(group_id, node)

        # ── 排名 ──
        top_pagerank = sorted(
            pagerank.items(), key=lambda x: x[1], reverse=True
        )[:10]
        top_betweenness = sorted(
            betweenness.items(), key=lambda x: x[1], reverse=True
        )[:10]
        top_in_degree = sorted(
            in_degree.items(), key=lambda x: x[1], reverse=True
        )[:10]

        return {
            # 全局指标
            "n_nodes": n_nodes,
            "n_edges": n_edges,
            "density": density,
            "avg_clustering": avg_clustering,
            "avg_path_length": avg_path_length,
            "n_components": n_components,
            "small_world_sigma": small_world_sigma,
            "reciprocity": reciprocity,
            # 节点级指标
            "pagerank": pagerank,
            "in_degree": in_degree,
            "out_degree": out_degree,
            "betweenness": betweenness,
            "clustering": clustering,
            # 排名
            "top_pagerank": top_pagerank,
            "top_betweenness": top_betweenness,
            "top_in_degree": top_in_degree,
            # 元数据
            "name_map": name_map,
            "graph": G,
        }

    def _compute_small_world_quotient(
        self,
        n: int,
        m: int,
        avg_clustering: float,
        avg_path_length: float,
    ) -> Optional[float]:
        """
        计算小世界商 σ = (C/C_rand) / (L/L_rand)

        若 σ >> 1，则网络具有小世界特性。
        """
        import math

        if n < 4 or m < 1 or avg_path_length <= 0:
            return None

        # 随机图的期望值（Erdős–Rényi 模型）
        k = 2.0 * m / n  # 平均度
        if k <= 1:
            return None

        c_rand = k / n  # 随机图的期望聚类系数
        try:
            l_rand = math.log(n) / math.log(k)  # 随机图的期望路径长度
        except (ValueError, ZeroDivisionError):
            return None

        if c_rand <= 0 or l_rand <= 0:
            return None

        sigma = (avg_clustering / c_rand) / (avg_path_length / l_rand)
        return round(sigma, 3)

    async def format_analysis_report(
        self, group_id: str, days: int = 30
    ) -> Optional[str]:
        """
        将网络分析结果格式化为可读文本报告。
        """
        result = await self.analyze_network(group_id, days)
        if not result:
            return "数据不足，需要至少 3 个有互动关系的成员才能进行网络分析。"

        name_map = result["name_map"]

        lines = [
            "═══ 群社交网络分析报告 ═══",
            f"分析周期：近 {days} 天",
            "",
            "── 网络基本特征 ──",
            f"  节点数（活跃成员）：{result['n_nodes']}",
            f"  边数（互动关系）：{result['n_edges']}",
            f"  网络密度：{result['density']:.4f}",
            f"  连通分量数：{result['n_components']}",
            f"  互惠性：{result['reciprocity']:.4f}",
            "",
            "── 小世界特征 ──",
            f"  平均聚类系数：{result['avg_clustering']:.4f}",
            f"  平均路径长度：{result['avg_path_length']:.2f}",
        ]

        if result["small_world_sigma"] is not None:
            sigma = result["small_world_sigma"]
            interpretation = (
                "具有明显的小世界特征" if sigma > 1.5
                else "接近小世界网络" if sigma > 1.0
                else "不具备典型小世界特征"
            )
            lines.append(f"  小世界商 σ：{sigma} （{interpretation}）")
        else:
            lines.append("  小世界商 σ：数据不足")

        # 度中心性排名（谁被互动最多）
        lines.extend(["", "── 度中心性排名（被互动频次）──"])
        for i, (uid, score) in enumerate(result["top_in_degree"][:5], 1):
            name = name_map.get(uid, uid)
            lines.append(f"  {i}. {name}：{score:.4f}")

        # PageRank 排名（综合影响力）
        lines.extend(["", "── PageRank 排名（综合影响力）──"])
        for i, (uid, score) in enumerate(result["top_pagerank"][:5], 1):
            name = name_map.get(uid, uid)
            lines.append(f"  {i}. {name}：{score:.4f}")

        # 介数中心性排名（桥梁角色）
        lines.extend(["", "── 介数中心性排名（跨圈桥梁）──"])
        for i, (uid, score) in enumerate(result["top_betweenness"][:5], 1):
            name = name_map.get(uid, uid)
            lines.append(f"  {i}. {name}：{score:.4f}")

        lines.append("")
        lines.append("注：聚类系数高 + 路径短 = 小世界效应")
        lines.append("σ > 1 表明网络中存在紧密的局部群体，")
        lines.append("同时群体间仍保持较短的连接距离。")

        return "\n".join(lines)
