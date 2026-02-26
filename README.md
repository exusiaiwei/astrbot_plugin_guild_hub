# Guild Hub · 群生态

<p align="center">
  <em>基于社会网络分析 (SNA) 的群生态洞察工具</em>
</p>

<p align="center">
  <a href="https://github.com/AstrBotDevs/AstrBot">AstrBot</a> 插件 · 仅支持 aiocqhttp (NapCat / OneBot v11)
</p>

---

## 简介

**Guild Hub** 是一个 [AstrBot](https://github.com/AstrBotDevs/AstrBot) 插件，将社会网络分析方法引入 QQ 群聊，为群主和群友提供**研究级的群生态洞察**。

插件静默采集群内的互动数据（@、回复、发言），构建社交网络图谱，计算中心性、聚类系数、小世界效应等学术指标，并以可视化图表呈现。同时附带游戏约战和轻量投票等实用的群互动功能。

**与群管插件的区别**：本插件**不做管理**（禁言、踢人等），专注于**观察和分析**群的社交结构。如需群管功能，推荐配合 [astrbot_plugin_QQAdmin](https://github.com/Zhalslar/astrbot_plugin_QQAdmin) 使用。

## 功能概览

### 📊 群生态分析

群生态分析是本插件的核心。通过持续采集群聊互动数据，构建社交网络并进行结构性分析。

#### 社交网络图谱

使用群友的 QQ 头像作为节点，生成正式的社交网络关系图：

- **节点大小** ∝ PageRank（综合影响力）
- **边的粗细** ∝ 互动频次（@ + 回复）
- **箭头方向** 表示互动发起方
- 自动使用 Kamada-Kawai / Spring 布局算法

#### 网络结构分析

计算以下社会网络分析指标，输出完整的分析报告：

| 指标 | 学术名称 | 含义 |
|------|---------|------|
| 网络密度 | Density | 实际连接数占所有可能连接数的比例 |
| 聚类系数 | Clustering Coefficient | 局部群体的紧密程度 |
| 平均路径长度 | Average Path Length | 成员间的平均"社交距离" |
| 小世界商 | Small-World Quotient (σ) | σ > 1 表示网络具有小世界特征 |
| 互惠性 | Reciprocity | 双向互动占比 |
| 度中心性 | Degree Centrality | 直接连接数量 |
| 介数中心性 | Betweenness Centrality | 作为不同圈子间"桥梁"的程度 |
| PageRank | PageRank | 综合影响力（考虑连接的质量） |

#### 活跃时段热力图

生成 7×24（星期 × 小时）的活跃度热力图，直观展示群聊的活跃规律。

#### 成员行为画像

为单个群成员生成行为画像，包括：
- 活跃时段分布
- 峰值时间和日期
- 时段偏好（上午/下午/晚间/深夜）

### 🎮 游戏约战

群友可以登记自己想玩的游戏，需要组队时一键召集所有登记者：

| 指令 | 说明 | 示例 |
|------|------|------|
| `/约游戏 <游戏名>` | 登记游戏 | `/约游戏 王者荣耀` |
| `/取消约 <游戏名>` | 取消登记 | `/取消约 王者荣耀` |
| `/喊人 <游戏名>` | @所有登记者 | `/喊人 王者荣耀` |
| `/游戏列表` | 查看本群游戏 | |
| `/我的游戏` | 查看自己的登记 | |

### 🗳️ 群投票

轻量级的通用提案投票，不涉及管理操作：

| 指令 | 说明 |
|------|------|
| `/发起投票 <内容> [分钟]` | 发起提案（默认 30 分钟） |
| `/赞成` / `/反对` | 投票 |
| `/投票状态` | 查看当前投票进度 |

## 指令速查

| 指令 | 说明 | 可选参数 |
|------|------|---------|
| `/群网络图` | 社交网络关系图谱 | `[天数]` 默认 30 |
| `/网络分析` | 网络结构分析报告 | `[天数]` 默认 30 |
| `/中心性分析` | 中心性排名图表 | `[指标] [天数]` |
| `/群热力图` | 活跃时段热力图 | `[天数]` 默认 7 |
| `/群报告` | 群活跃度报告 | `[天数]` 默认 1 |
| `/活跃排行` | 发言量排行 | `[天数]` 默认 7 |
| `/成员画像` | 行为画像 | `[@某人] [天数]` |
| `/约游戏` | 登记游戏 | `<游戏名>` |
| `/取消约` | 取消登记 | `<游戏名>` |
| `/喊人` | 召集玩家 | `<游戏名>` |
| `/游戏列表` | 查看游戏列表 | |
| `/我的游戏` | 查看自己的登记 | |
| `/发起投票` | 发起投票 | `<内容> [分钟]` |
| `/赞成` / `/反对` | 投票 | |
| `/投票状态` | 查看投票 | |
| `/hub帮助` | 查看帮助 | |

中心性分析可选指标：`pagerank`、`in_degree`、`betweenness`

## 安装

### 通过 AstrBot 插件市场

在 AstrBot WebUI 的插件市场搜索 `astrbot_plugin_guild_hub`，点击安装。

### 手动安装

```bash
cd AstrBot/data/plugins
git clone https://github.com/exusiai/astrbot_plugin_guild_hub
```

安装后重启 AstrBot 或在 WebUI 中重载插件。

## 工作原理

### 数据采集

插件通过监听群消息事件，静默采集以下数据：

```
消息 → 记录 (群号, 发送者, 时间戳, 消息长度)
  @ → 记录 (群号, 发起者 → 目标, 时间戳)
回复 → 记录 (群号, 回复者 → 被回复者, 时间戳)
```

- 采集过程**不产生任何回复**，不会干扰正常聊天
- 数据默认保留 **30 天**，过期自动清理
- 数据存储在 `data/astrbot_plugin_guild_hub/` 目录下（SQLite）

### 网络构建

```
互动数据 → 有向加权图 G(V, E)
  V = 群成员（节点）
  E = 互动关系（边），权重 = 互动次数
```

### 分析流程

```
有向图 G → networkx 分析
  ├── 全局指标：密度、聚类系数、路径长度、小世界商
  ├── 节点指标：度中心性、介数中心性、PageRank
  └── 可视化：头像网络图、热力图、排名图
```

## 技术栈

| 依赖 | 用途 |
|------|------|
| [aiosqlite](https://github.com/omnilib/aiosqlite) | 异步 SQLite 数据持久化 |
| [networkx](https://networkx.org/) | 社交网络构建与分析 |
| [matplotlib](https://matplotlib.org/) | 图表绘制 |
| [Pillow](https://pillow.readthedocs.io/) | 头像图像处理（圆形裁剪） |
| [aiohttp](https://docs.aiohttp.org/) | 异步获取 QQ 头像 |

## 注意事项

- **仅支持 aiocqhttp 平台**（NapCat、go-cqhttp 等 OneBot v11 实现）
- 生态分析需要一定的**数据积累时间**，刚安装时数据不足，分析结果可能不具代表性
- 网络图生成涉及头像下载和图表渲染，首次执行可能需要数秒
- 建议至少积累 **3-7 天**数据后再使用分析功能
- 本插件**不会**对群进行任何管理操作（不踢人、不禁言、不改设置）

## 项目结构

```
astrbot_plugin_guild_hub/
├── main.py              # 插件入口，注册指令与消息监听
├── metadata.yaml        # AstrBot 插件元数据
├── requirements.txt     # Python 依赖
├── data/
│   └── database.py      # 数据库层 (aiosqlite)
├── ecology/
│   ├── collector.py     # 静默消息采集器
│   ├── network.py       # 社交网络分析引擎
│   ├── activity.py      # 活跃度分析
│   └── visualizer.py    # 可视化（网络图、热力图）
├── game/
│   └── manager.py       # 游戏约战
├── vote/
│   └── manager.py       # 群投票
└── utils/
    └── helpers.py       # 工具函数
```

## License

MIT

## 致谢

- [AstrBot](https://github.com/AstrBotDevs/AstrBot) — 跨平台智能助手框架
- [astrbot_plugin_QQAdmin](https://github.com/Zhalslar/astrbot_plugin_QQAdmin) — 群管插件参考
