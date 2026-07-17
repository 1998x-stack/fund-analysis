# GitHub Pages 基金分析看板 — 设计文档

## 概述

为已有的基金数据爬虫项目搭建 GitHub Pages 展示站点，包含数据看板、基金浏览、详情图表、对比分析四个功能模块，全部中文化，以专业投资分析风格呈现。

## 架构

```
┌─────────────────────────────────────────────────────────┐
│  GitHub Actions (deploy-pages.yml)                      │
│  1. checkout + setup Python                              │
│  2. pip install -e . (依赖安装)                          │
│  3. 运行 export_ghpages.py 导出静态 JSON                  │
│  4. peaceiris/actions-gh-pages 部署到 Pages              │
└──────────────────────┬──────────────────────────────────┘
                       ↓
┌──────────────────────┴──────────────────────────────────┐
│  ghpages/ (构建产物，部署到 GitHub Pages)                 │
│                                                         │
│  data/                                                   │
│   ├── stats.json       — 全局统计                        │
│   ├── funds.json       — 所有基金索引(461条)              │
│   ├── fund_categories.json — 分类元信息                   │
│   ├── nav/{code}.json  — 单基金净值历史                   │
│   └── returns/{code}.json — 单基金日收益率                │
│                                                         │
│  index.html           — 单页应用入口                     │
│  app.js               — 路由 + 视图逻辑                  │
│  styles.css           — 样式                              │
└──────────────────────┬──────────────────────────────────┘
                       ↓
┌─────────────────────────────────────────────────────────┐
│  Browser (GitHub Pages 静态托管)                          │
│                                                         │
│  hash 路由:                                              │
│   #dashboard     — 看板                                  │
│   #browse        — 基金列表                              │
│   #detail/<code> — 基金详情                              │
│   #compare       — 对比分析                              │
└─────────────────────────────────────────────────────────┘
```

## 数据导出脚本 (export_ghpages.py)

路径：`src/export_ghpages.py`

从 SQLite 读取数据，输出到 `ghpages/data/`：

| 输出文件 | 来源表 | 内容 |
|---------|--------|------|
| `stats.json` | fund_basic, fund_nav, fund_daily_return | 总数、分类统计、日期范围 |
| `funds.json` | fund_basic | 所有基金列表（检索用），含 fund_code, fund_name, fund_type, risk_level, category, mgmt_company |
| `fund_categories.json` | fund_basic | 分类/类型聚合信息 |
| `nav/{code}.json` | fund_nav | 单基金净值历史，含 unit_nav, accumulated_nav, income_per_10k |
| `returns/{code}.json` | fund_daily_return | 单基金日收益率，含 nav_date, return_pct |

约束：
- 只导出 `status='active'` 的基金
- NAV 数据按 `nav_date` 升序排列
- 跳过无 NAV 数据的基金

## 前端设计

### 技术选型

- **纯静态**：无构建工具、无框架依赖，单 HTML + CSS + JS
- **图表**：ECharts（CDN 加载），交互式折线图/柱状图
- **路由**：hash-based 前端路由，无服务器端依赖
- **数据加载**：fetch 静态 JSON 文件，Promise.all 并行加载

### 页面模块

#### 1. 看板 (#dashboard)

专业投资数据看板风格，顶部为 KPI 卡片行：
- 基金总数、分类数、有净值数据数、NAV 日期范围

中间为分布图表区域：
- **基金类型分布** — 饼图/环形图（股票型、债券型、混合型、货币型）
- **基金分类分布** — 柱状图（equity, bond, mixed, money_market）

底部为快速入口：最新净值更新时间、数据概览表格等。

#### 2. 基金列表 (#browse)

全功能数据表格：
- 列：基金代码、基金名称、基金类型、风险等级、管理公司、分类
- 搜索框：按基金名称/代码模糊搜索
- 分类筛选：下拉选择分类
- 类型筛选：单选按钮/标签
- 排序：点击表头排序
- 分页：每页20条
- 点击行跳转详情页

#### 3. 基金详情 (#detail/<code>)

顶部信息卡：基金代码、名称、类型、风险等级、净值类型、状态

净值走势图（ECharts）：
- 双轴折线图：单位净值 + 累计净值
- X 轴为日期，可缩放
- 悬停显示具体数值
- 货币型基金展示万元收益和七日年化

日收益率图（ECharts）：
- 柱状图，绿色为正收益，红色为负收益
- X 轴为日期，Y 轴为百分比

对比按钮：可添加当前基金到对比列表。

#### 4. 对比分析 (#compare)

选择 2-5 只基金进行对比：
- 对比选择器：搜索添加基金（从基金列表选择）
- 净值对比图：多条折线叠加，统一时间轴
- 对比表格：同期收益率、波动率、最大回撤等
- 移除对比项按钮

### 视觉风格

- **主色**：深蓝 `#1a237e` / 藏青 `#283593` — 专业金融感
- **辅助色**：金色 `#c9a84c` — 强调高亮
- **背景**：浅灰 `#f5f6fa` — 减少视觉疲劳
- **卡片**：白色圆角阴影卡片
- **正收益**：绿色 `#22c55e`
- **负收益**：红色 `#ef4444`
- **字体**：系统字体栈，支持中文
- **图表**：ECharts 暗色/浅色混合主题，干净数据墨水比

### 实现文件

- `ghpages/index.html` — 应用入口，含所有 HTML 结构
- `ghpages/styles.css` — 全部样式
- `ghpages/app.js` — 路由、数据加载、视图渲染、图表

## 部署

`.github/workflows/deploy-pages.yml`：

```yaml
name: Deploy to GitHub Pages
on:
  push:
    branches: [main]
  workflow_dispatch:

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.11'
      - name: Install dependencies
        run: pip install -e .
      - name: Export data for GitHub Pages
        run: python -m src.export_ghpages
      - name: Deploy to GitHub Pages
        uses: peaceiris/actions-gh-pages@v4
        with:
          github_token: ${{ secrets.GITHUB_TOKEN }}
          publish_dir: ./ghpages
```

## 后续优化（本期不实现）

- 数据按定时任务更新（GitHub Actions cron）
- 基金持仓展示
- 基金筛选器（风险等级、管理公司）
- 移动端适配优化
