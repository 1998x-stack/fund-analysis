# fund-analysis

> **English TL;DR:** A Python package for **mutual-fund data analysis & visualization** — collects fund data via pluggable adapters (mobile / openapi / nav / JSONP), parses into structured form, persists to SQLite / JSON, and exports a GitHub Pages dashboard. Adapter + registry pattern for extensibility; a built-in scheduler (`fund-scheduler`) handles NAV / holdings / profile update cadences (daily → weekly, trading-day-aware).

> 公募基金数据分析与可视化（导出 GitHub Pages 看板）的 Python 包。

## 📖 项目简介

面向公募基金的数据采集、解析、注册、存储与可视化导出工具。采用适配器（adapter）模式对接多数据源，将基金数据固化为结构化存储，并导出到 GitHub Pages（`ghpages/`）生成可视化看板。

## 🧩 功能模块

| 模块 | 作用 |
|------|------|
| `src/crawler.py` | 数据抓取（并发/超时/重试） |
| `src/adapters/` | 多数据源适配器：`mobile` / `openapi` / `nav` |
| `src/parsers/` | 各源解析器：`jsonp` / `mobile` / `nav` / `openapi` |
| `src/storage/` | 存储：`sqlite` + `json_writer` |
| `src/registry.py` | 解析/适配器注册表 |
| `src/export_ghpages.py` | 导出 GitHub Pages 可视化（`ghpages/`） |
| `src/scheduler.py` | 调度入口（`fund-scheduler`） |

**调度节奏**（`config.yaml`）：fund-master 每日、NAV 交易日 20:00（次日 08:00 追补）、持仓/档案每周，SQLite 落库 `data/fund_data.db`。

## 🚀 快速开始

```bash
pip install -e .          # 安装（含依赖 httpx/beautifulsoup4/lxml/pyyaml）
fund-scheduler            # 运行调度（入口 src.scheduler:main）
# 或
python -m src.crawler
```

配置见 `config.yaml`。

## 📘 测试

```bash
python -m pytest tests/
```

## 🗂️ 技术栈

- Python ≥ 3.10
- `httpx`（异步 HTTP）、`beautifulsoup4` + `lxml`（解析）、`pyyaml`（配置）
- GitHub Pages（`ghpages/`）可视化看板

## 📌 特性

- 适配器模式：数据源可插拔、易扩展
- 注册表驱动的解析与适配
- 一键导出静态可视化，可部署到 GitHub Pages
- 内置调度入口，支持定时更新