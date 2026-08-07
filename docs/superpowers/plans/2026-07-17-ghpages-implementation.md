# GitHub Pages 基金分析看板 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and deploy a professional Chinese-language GitHub Pages fund analysis dashboard with data export, interactive charts, and CI/CD.

**Architecture:** GitHub Actions runs `export_ghpages.py` to extract SQLite data into static JSON files, then deploys to Pages. Frontend is a vanilla JS single-page app (hash-routed) with 4 views (Dashboard, Browse, Detail, Compare), ECharts for charts.

**Tech Stack:** Python 3.11+ (data export), ECharts CDN (charts), vanilla HTML/CSS/JS (frontend), peaceiris/actions-gh-pages (deploy), GitHub Pages (hosting).

## Global Constraints

- All UI text in Chinese (专业金融分析风格)
- Only export funds with `status='active'`
- NAV data sorted by `nav_date` ascending
- Skip funds with zero NAV records
- No build tooling / bundlers — pure static files
- ECharts loaded from CDN (`https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js`)
- Color palette: primary `#1a237e`, accent `#c9a84c`, positive `#22c55e`, negative `#ef4444`, bg `#f5f6fa`
- All JSON files use `utf-8` encoding, `ensure_ascii=False`, `indent=2`

---

### Task 1: Data Export Script — `export_ghpages.py`

**Files:**
- Create: `src/export_ghpages.py`

**Interfaces:**
- Consumes: `data/fund_data.db` (SQLite), `config.yaml` (sqlite_path)
- Produces: `ghpages/data/stats.json`, `ghpages/data/funds.json`, `ghpages/data/fund_categories.json`, `ghpages/data/nav/{code}.json`, `ghpages/data/returns/{code}.json`

- [ ] **Step 1: Create export_ghpages.py**

This script reads SQLite and writes static JSON files to `ghpages/data/`.

```python
"""Export SQLite data to static JSON files for GitHub Pages deployment."""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent.parent
DEFAULT_CFG = HERE / "config.yaml"
DB_PATH = HERE / "data" / "fund_data.db"
OUTPUT_DIR = HERE / "ghpages" / "data"


def load_config(path: Path = DEFAULT_CFG) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_conn() -> sqlite3.Connection:
    cfg = load_config()
    db_path = Path(cfg["storage"]["sqlite_path"])
    if not db_path.is_absolute():
        db_path = (HERE / db_path).resolve()
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def export_stats(conn: sqlite3.Connection) -> dict:
    total = conn.execute("SELECT COUNT(*) FROM fund_basic WHERE status='active'").fetchone()[0]
    with_nav = conn.execute(
        "SELECT COUNT(DISTINCT fund_code) FROM fund_nav"
    ).fetchone()[0]
    cat_rows = conn.execute(
        "SELECT COALESCE(category, 'unknown') AS cat, COUNT(*) AS cnt "
        "FROM fund_basic WHERE status='active' GROUP BY cat"
    ).fetchall()
    type_rows = conn.execute(
        "SELECT COALESCE(fund_type, '未知') AS ft, COUNT(*) AS cnt "
        "FROM fund_basic WHERE status='active' GROUP BY ft"
    ).fetchall()
    nav_range = conn.execute(
        "SELECT MIN(nav_date) AS d1, MAX(nav_date) AS d2 FROM fund_nav"
    ).fetchone()
    ret_range = conn.execute(
        "SELECT MIN(nav_date) AS d1, MAX(nav_date) AS d2 FROM fund_daily_return"
    ).fetchone()
    total_ret = conn.execute("SELECT COUNT(*) FROM fund_daily_return").fetchone()[0]

    return {
        "total_funds": total,
        "funds_with_nav": with_nav,
        "total_nav_records": conn.execute("SELECT COUNT(*) FROM fund_nav").fetchone()[0],
        "total_return_records": total_ret,
        "nav_date_range": {"min": nav_range["d1"], "max": nav_range["d2"]},
        "return_date_range": {"min": ret_range["d1"], "max": ret_range["d2"]},
        "by_category": {r["cat"]: r["cnt"] for r in cat_rows},
        "by_type": {r["ft"]: r["cnt"] for r in type_rows},
    }


def export_funds(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT fund_code, fund_name, fund_type, risk_level, "
        "mgmt_company, nav_type, category, sub_category, is_valid, status "
        "FROM fund_basic WHERE status='active' "
        "ORDER BY fund_code"
    ).fetchall()
    return [dict(r) for r in rows]


def export_fund_categories(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT COALESCE(category, 'unknown') AS cat, "
        "COALESCE(fund_type, '未知') AS ft, "
        "COUNT(*) AS cnt "
        "FROM fund_basic WHERE status='active' "
        "GROUP BY cat, ft ORDER BY cnt DESC"
    ).fetchall()
    return [dict(r) for r in rows]


def export_nav(conn: sqlite3.Connection, out_dir: Path) -> int:
    codes = [
        r["fund_code"]
        for r in conn.execute(
            "SELECT DISTINCT fund_code FROM fund_nav ORDER BY fund_code"
        ).fetchall()
    ]
    nav_dir = out_dir / "nav"
    nav_dir.mkdir(parents=True, exist_ok=True)
    for code in codes:
        rows = conn.execute(
            "SELECT nav_date, nav_type, unit_nav, accumulated_nav, "
            "income_per_10k, annualized_7d "
            "FROM fund_nav WHERE fund_code=? ORDER BY nav_date ASC",
            (code,),
        ).fetchall()
        payload = {"fund_code": code, "records": [dict(r) for r in rows]}
        (nav_dir / f"{code}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return len(codes)


def export_returns(conn: sqlite3.Connection, out_dir: Path) -> int:
    codes = [
        r["fund_code"]
        for r in conn.execute(
            "SELECT DISTINCT fund_code FROM fund_daily_return ORDER BY fund_code"
        ).fetchall()
    ]
    ret_dir = out_dir / "returns"
    ret_dir.mkdir(parents=True, exist_ok=True)
    for code in codes:
        rows = conn.execute(
            "SELECT nav_date, return_pct, source "
            "FROM fund_daily_return WHERE fund_code=? ORDER BY nav_date ASC",
            (code,),
        ).fetchall()
        payload = {"fund_code": code, "records": [dict(r) for r in rows]}
        (ret_dir / f"{code}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return len(codes)


def main() -> None:
    out_dir = OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    conn = get_conn()
    try:
        # Stats
        stats = export_stats(conn)
        (out_dir / "stats.json").write_text(
            json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"stats.json — {json.dumps(stats, ensure_ascii=False)}")

        # Funds index
        funds = export_funds(conn)
        (out_dir / "funds.json").write_text(
            json.dumps(funds, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"funds.json — {len(funds)} funds")

        # Categories
        cats = export_fund_categories(conn)
        (out_dir / "fund_categories.json").write_text(
            json.dumps(cats, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"fund_categories.json — {len(cats)} categories")

        # NAV per fund
        nav_count = export_nav(conn, out_dir)
        print(f"nav/ — {nav_count} funds")

        # Returns per fund
        ret_count = export_returns(conn, out_dir)
        print(f"returns/ — {ret_count} funds")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Run the export script to verify output**

```bash
cd /workspace/data/xieming/other-codes/fund-analysis
python -m src.export_ghpages
```

Expected output:
```
stats.json — {"total_funds": 461, "funds_with_nav": 447, ...}
funds.json — 461 funds
fund_categories.json — N categories
nav/ — 447 funds
returns/ — 419 funds
```

- [ ] **Step 3: Verify output files exist and are valid JSON**

```bash
cd /workspace/data/xieming/other-codes/fund-analysis
python -c "
import json
from pathlib import Path
d = Path('ghpages/data')
for f in ['stats.json','funds.json','fund_categories.json']:
    data = json.loads((d/f).read_text())
    print(f'{f}: valid ({type(data).__name__})')
nav_files = list((d/'nav').glob('*.json'))
ret_files = list((d/'returns').glob('*.json'))
print(f'nav/: {len(nav_files)} files')
print(f'returns/: {len(ret_files)} files')
print('First nav file:', json.loads(nav_files[0].read_text())['fund_code'])
"
```

Expected: All files valid JSON, with correct counts.

- [ ] **Step 4: Commit**

```bash
cd /workspace/data/xieming/other-codes/fund-analysis
git add src/export_ghpages.py ghpages/
git commit -m "feat: add GH Pages data export script"
```

---

### Task 2: GitHub Actions Workflow — Deploy to Pages

**Files:**
- Create: `.github/workflows/deploy-pages.yml`

- [ ] **Step 1: Create the workflow file**

```yaml
name: Deploy to GitHub Pages

on:
  push:
    branches: [main]
  workflow_dispatch:

permissions:
  contents: read
  pages: write
  id-token: write

concurrency:
  group: pages
  cancel-in-progress: true

jobs:
  build-and-deploy:
    runs-on: ubuntu-latest
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Install dependencies
        run: pip install -e .

      - name: Export data for GitHub Pages
        run: python -m src.export_ghpages

      - name: Setup Pages
        uses: actions/configure-pages@v4

      - name: Upload artifact
        uses: actions/upload-pages-artifact@v3
        with:
          path: ./ghpages

      - name: Deploy to GitHub Pages
        id: deployment
        uses: actions/deploy-pages@v4
```

Note: Using `actions/upload-pages-artifact` + `actions/deploy-pages` instead of peaceiris/actions-gh-pages, because the newer Pages API requires the official GitHub Actions. The peaceiris action is for legacy Pages.

- [ ] **Step 2: Commit**

```bash
cd /workspace/data/xieming/other-codes/fund-analysis
git add .github/
git commit -m "ci: add GitHub Pages deploy workflow"
```

---

### Task 3: Frontend HTML + CSS — Shell and Styles

**Files:**
- Create: `ghpages/index.html`
- Create: `ghpages/styles.css`

- [ ] **Step 1: Create styles.css**

Professional Chinese financial UI with the spec's color palette.

```css
/* ================================================================
   Fund Analysis Dashboard — Styles
   Professional financial UI, Chinese-first
   ================================================================ */

:root {
  --primary: #1a237e;
  --primary-light: #283593;
  --primary-dark: #0d1442;
  --accent: #c9a84c;
  --accent-light: #e8d48b;
  --bg: #f5f6fa;
  --card-bg: #ffffff;
  --text: #1f2937;
  --text-secondary: #6b7280;
  --text-light: #9ca3af;
  --border: #e5e7eb;
  --positive: #22c55e;
  --negative: #ef4444;
  --warning: #f59e0b;
  --radius: 12px;
  --shadow: 0 1px 3px rgba(0,0,0,0.08), 0 1px 2px rgba(0,0,0,0.06);
  --shadow-lg: 0 10px 15px -3px rgba(0,0,0,0.1), 0 4px 6px -4px rgba(0,0,0,0.1);
  --transition: 0.2s ease;
}

*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

html { font-size: 15px; }

body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC",
               "Hiragino Sans GB", "Microsoft YaHei", "Helvetica Neue",
               Helvetica, Arial, sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.6;
  min-height: 100vh;
}

/* ── Layout ─────────────────────────────────────────────────── */

.app-header {
  background: linear-gradient(135deg, var(--primary), var(--primary-light));
  color: #fff;
  padding: 0 2rem;
  height: 60px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  position: sticky;
  top: 0;
  z-index: 100;
  box-shadow: 0 2px 8px rgba(0,0,0,0.15);
}

.app-header .logo {
  font-size: 1.25rem;
  font-weight: 700;
  letter-spacing: 1px;
  display: flex;
  align-items: center;
  gap: 10px;
}

.app-header .logo svg {
  width: 28px;
  height: 28px;
}

.app-nav {
  display: flex;
  gap: 4px;
}

.app-nav a {
  color: rgba(255,255,255,0.8);
  text-decoration: none;
  padding: 8px 16px;
  border-radius: 8px;
  font-size: 0.9rem;
  transition: var(--transition);
  cursor: pointer;
}

.app-nav a:hover,
.app-nav a.active {
  background: rgba(255,255,255,0.15);
  color: #fff;
}

.app-nav a.active {
  background: rgba(255,255,255,0.2);
  font-weight: 600;
}

.main-content {
  max-width: 1280px;
  margin: 0 auto;
  padding: 1.5rem 2rem;
}

/* ── Cards ──────────────────────────────────────────────────── */

.card {
  background: var(--card-bg);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  padding: 1.5rem;
  margin-bottom: 1.25rem;
}

.card-title {
  font-size: 1rem;
  font-weight: 600;
  color: var(--text);
  margin-bottom: 1rem;
  display: flex;
  align-items: center;
  gap: 8px;
}

.card-title .badge {
  font-size: 0.75rem;
  font-weight: 500;
  padding: 2px 8px;
  border-radius: 10px;
  background: var(--accent);
  color: #fff;
}

/* ── KPI Cards ──────────────────────────────────────────────── */

.kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 1rem;
  margin-bottom: 1.5rem;
}

.kpi-card {
  background: var(--card-bg);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  padding: 1.25rem 1.5rem;
  text-align: center;
  transition: var(--transition);
  border-top: 3px solid var(--primary);
}

.kpi-card:hover {
  box-shadow: var(--shadow-lg);
  transform: translateY(-2px);
}

.kpi-card .kpi-value {
  font-size: 1.75rem;
  font-weight: 700;
  color: var(--primary);
  line-height: 1.2;
}

.kpi-card .kpi-label {
  font-size: 0.85rem;
  color: var(--text-secondary);
  margin-top: 4px;
}

/* ── Chart Containers ────────────────────────────────────── */

.chart-container {
  width: 100%;
  height: 400px;
}

.chart-container-sm {
  height: 320px;
}

.chart-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 1.25rem;
  margin-bottom: 1.25rem;
}

@media (max-width: 768px) {
  .chart-grid { grid-template-columns: 1fr; }
}

/* ── Table ──────────────────────────────────────────────────── */

.data-table-wrapper {
  overflow-x: auto;
}

.data-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.9rem;
}

.data-table th {
  background: var(--primary);
  color: #fff;
  padding: 10px 14px;
  text-align: left;
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
  user-select: none;
  position: relative;
}

.data-table th:hover {
  background: var(--primary-light);
}

.data-table th .sort-icon {
  margin-left: 4px;
  opacity: 0.6;
}

.data-table th.sorted .sort-icon {
  opacity: 1;
}

.data-table td {
  padding: 10px 14px;
  border-bottom: 1px solid var(--border);
  vertical-align: middle;
}

.data-table tr:hover td {
  background: #f8f9ff;
}

.data-table .fund-code {
  font-family: "SF Mono", "Fira Code", monospace;
  font-size: 0.85rem;
  color: var(--primary);
  font-weight: 500;
}

.data-table .fund-name {
  color: var(--text);
  font-weight: 500;
}

.data-table .tag {
  display: inline-block;
  padding: 2px 10px;
  border-radius: 10px;
  font-size: 0.8rem;
  font-weight: 500;
  white-space: nowrap;
}

.tag-equity { background: #dbeafe; color: #1d4ed8; }
.tag-mixed { background: #fef3c7; color: #b45309; }
.tag-bond { background: #d1fae5; color: #047857; }
.tag-money_market { background: #e0e7ff; color: #4338ca; }
.tag-unknown { background: #f3f4f6; color: #6b7280; }

.return-positive { color: var(--positive); font-weight: 600; }
.return-negative { color: var(--negative); font-weight: 600; }

/* ── Table Controls ─────────────────────────────────────────── */

.table-controls {
  display: flex;
  gap: 0.75rem;
  margin-bottom: 1rem;
  flex-wrap: wrap;
  align-items: center;
}

.search-input {
  flex: 1;
  min-width: 200px;
  padding: 9px 14px;
  border: 1px solid var(--border);
  border-radius: 8px;
  font-size: 0.9rem;
  outline: none;
  transition: var(--transition);
}

.search-input:focus {
  border-color: var(--primary);
  box-shadow: 0 0 0 3px rgba(26, 35, 126, 0.1);
}

.filter-select {
  padding: 9px 14px;
  border: 1px solid var(--border);
  border-radius: 8px;
  font-size: 0.9rem;
  background: #fff;
  outline: none;
  cursor: pointer;
}

.pagination {
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 8px;
  margin-top: 1rem;
}

.pagination button {
  padding: 6px 14px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: #fff;
  cursor: pointer;
  font-size: 0.85rem;
  transition: var(--transition);
}

.pagination button:hover:not(:disabled) {
  background: var(--primary);
  color: #fff;
  border-color: var(--primary);
}

.pagination button:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.pagination .page-info {
  font-size: 0.85rem;
  color: var(--text-secondary);
}

/* ── Detail View ────────────────────────────────────────────── */

.detail-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  flex-wrap: wrap;
  gap: 1rem;
}

.detail-header .fund-title {
  font-size: 1.4rem;
  font-weight: 700;
  color: var(--primary);
}

.detail-header .fund-subtitle {
  font-size: 0.9rem;
  color: var(--text-secondary);
  margin-top: 4px;
}

.detail-meta {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 0.75rem;
  margin-bottom: 1.25rem;
}

.detail-meta-item {
  text-align: center;
  padding: 0.75rem;
  background: var(--bg);
  border-radius: 8px;
}

.detail-meta-item .meta-label {
  font-size: 0.8rem;
  color: var(--text-secondary);
}

.detail-meta-item .meta-value {
  font-size: 1rem;
  font-weight: 600;
  margin-top: 2px;
}

.btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 18px;
  border: none;
  border-radius: 8px;
  font-size: 0.9rem;
  font-weight: 500;
  cursor: pointer;
  transition: var(--transition);
}

.btn-primary {
  background: var(--primary);
  color: #fff;
}

.btn-primary:hover {
  background: var(--primary-light);
}

.btn-accent {
  background: var(--accent);
  color: #fff;
}

.btn-accent:hover {
  background: var(--accent-light);
}

.btn-outline {
  background: transparent;
  border: 1px solid var(--border);
  color: var(--text);
}

.btn-outline:hover {
  border-color: var(--primary);
  color: var(--primary);
}

.btn-sm {
  padding: 5px 12px;
  font-size: 0.8rem;
}

.btn-danger {
  background: var(--negative);
  color: #fff;
}

.btn-danger:hover {
  background: #dc2626;
}

/* ── Compare View ──────────────────────────────────────────── */

.compare-selector {
  display: flex;
  gap: 0.75rem;
  flex-wrap: wrap;
  align-items: center;
  margin-bottom: 1rem;
}

.compare-tags {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 1rem;
}

.compare-tag {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 12px;
  border-radius: 16px;
  background: var(--primary);
  color: #fff;
  font-size: 0.85rem;
}

.compare-tag .remove-btn {
  cursor: pointer;
  opacity: 0.7;
  font-size: 1rem;
  line-height: 1;
}

.compare-tag .remove-btn:hover { opacity: 1; }

.compare-table th, .compare-table td {
  text-align: center;
  padding: 8px 12px;
}

.compare-table th:first-child {
  text-align: left;
  background: var(--bg);
  color: var(--text);
  font-weight: 600;
}

/* ── Loading & Error ────────────────────────────────────────── */

.loading {
  display: flex;
  justify-content: center;
  align-items: center;
  padding: 3rem;
  color: var(--text-secondary);
  font-size: 0.95rem;
}

.loading::after {
  content: '';
  width: 24px;
  height: 24px;
  margin-left: 10px;
  border: 3px solid var(--border);
  border-top-color: var(--primary);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin { to { transform: rotate(360deg); } }

.error-message {
  text-align: center;
  padding: 2rem;
  color: var(--negative);
  font-size: 0.95rem;
}

/* ── View containers ────────────────────────────────────────── */

.view { display: none; }
.view.active { display: block; }

/* ── Responsive ─────────────────────────────────────────────── */

@media (max-width: 640px) {
  .app-header { padding: 0 1rem; }
  .main-content { padding: 1rem; }
  .app-nav a { padding: 6px 10px; font-size: 0.8rem; }
  .kpi-card .kpi-value { font-size: 1.3rem; }
  .chart-container { height: 280px; }
}
```

- [ ] **Step 2: Create index.html**

Single-page app shell with 4 views:

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>基金分析看板</title>
<link rel="stylesheet" href="styles.css">
<script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>
</head>
<body>

<header class="app-header">
  <div class="logo">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
      <path d="M3 3v18h18"/>
      <path d="M7 16l4-8 4 4 4-6"/>
    </svg>
    基金分析看板
  </div>
  <nav class="app-nav">
    <a class="active" data-view="dashboard">看板</a>
    <a data-view="browse">基金列表</a>
    <a data-view="detail" id="nav-detail" style="display:none">基金详情</a>
    <a data-view="compare">对比分析</a>
  </nav>
</header>

<main class="main-content">

  <!-- ═══════════ Dashboard ═══════════ -->
  <section id="view-dashboard" class="view active">
    <div class="kpi-grid" id="kpi-grid">
      <div class="kpi-card"><div class="kpi-value" id="kpi-total">—</div><div class="kpi-label">基金总数</div></div>
      <div class="kpi-card"><div class="kpi-value" id="kpi-with-nav">—</div><div class="kpi-label">有净值数据</div></div>
      <div class="kpi-card"><div class="kpi-value" id="kpi-nav-records">—</div><div class="kpi-label">净值记录数</div></div>
      <div class="kpi-card"><div class="kpi-value" id="kpi-return-records">—</div><div class="kpi-label">收益率记录</div></div>
    </div>

    <div class="chart-grid">
      <div class="card">
        <div class="card-title">基金类型分布</div>
        <div id="chart-type-dist" class="chart-container chart-container-sm"></div>
      </div>
      <div class="card">
        <div class="card-title">基金分类分布</div>
        <div id="chart-cat-dist" class="chart-container chart-container-sm"></div>
      </div>
    </div>

    <div class="card">
      <div class="card-title">数据概览</div>
      <div id="dashboard-info" style="font-size:0.9rem;color:var(--text-secondary);"></div>
    </div>
  </section>

  <!-- ═══════════ Browse ═══════════ -->
  <section id="view-browse" class="view">
    <div class="card">
      <div class="card-title">基金列表 <span class="badge" id="browse-count">0</span></div>
      <div class="table-controls">
        <input class="search-input" id="browse-search" placeholder="搜索基金代码或名称..." />
        <select class="filter-select" id="browse-filter-cat">
          <option value="">全部分类</option>
        </select>
        <select class="filter-select" id="browse-filter-type">
          <option value="">全部类型</option>
        </select>
      </div>
      <div class="data-table-wrapper">
        <table class="data-table" id="browse-table">
          <thead>
            <tr>
              <th data-sort="fund_code" class="sorted">基金代码 <span class="sort-icon">▲</span></th>
              <th data-sort="fund_name">基金名称 <span class="sort-icon">⇅</span></th>
              <th data-sort="fund_type">类型 <span class="sort-icon">⇅</span></th>
              <th data-sort="category">分类 <span class="sort-icon">⇅</span></th>
              <th data-sort="risk_level">风险等级 <span class="sort-icon">⇅</span></th>
              <th data-sort="mgmt_company">管理公司 <span class="sort-icon">⇅</span></th>
            </tr>
          </thead>
          <tbody id="browse-tbody"></tbody>
        </table>
      </div>
      <div class="pagination" id="browse-pagination"></div>
    </div>
  </section>

  <!-- ═══════════ Detail ═══════════ -->
  <section id="view-detail" class="view">
    <div class="card">
      <div class="detail-header">
        <div>
          <div class="fund-title" id="detail-title">—</div>
          <div class="fund-subtitle" id="detail-subtitle">—</div>
        </div>
        <button class="btn btn-accent btn-sm" id="detail-compare-btn">+ 加入对比</button>
      </div>
      <div class="detail-meta" id="detail-meta"></div>
    </div>

    <div class="card">
      <div class="card-title">净值走势</div>
      <div id="chart-nav" class="chart-container"></div>
    </div>

    <div class="card">
      <div class="card-title">日收益率</div>
      <div id="chart-returns" class="chart-container"></div>
    </div>
  </section>

  <!-- ═══════════ Compare ═══════════ -->
  <section id="view-compare" class="view">
    <div class="card">
      <div class="card-title">选择对比基金</div>
      <div class="compare-selector">
        <input class="search-input" id="compare-search" placeholder="搜索基金名称或代码添加对比..." />
        <div id="compare-suggestions" style="width:100%"></div>
      </div>
      <div class="compare-tags" id="compare-tags"></div>
      <div id="compare-empty" style="text-align:center;padding:2rem;color:var(--text-secondary);">
        请搜索并添加 2-5 只基金进行对比
      </div>
    </div>

    <div class="card" id="compare-chart-card" style="display:none">
      <div class="card-title">净值对比</div>
      <div id="chart-compare" class="chart-container"></div>
    </div>

    <div class="card" id="compare-table-card" style="display:none">
      <div class="card-title">对比明细</div>
      <div class="data-table-wrapper">
        <table class="data-table compare-table" id="compare-table"></table>
      </div>
    </div>
  </section>

</main>

<script src="app.js"></script>
</body>
</html>
```

- [ ] **Step 3: Commit**

```bash
cd /workspace/data/xieming/other-codes/fund-analysis
git add ghpages/index.html ghpages/styles.css
git commit -m "feat: add GH Pages frontend shell and styles"
```

---

### Task 4: Frontend JS — App Logic, Routing, Charts

**Files:**
- Create: `ghpages/app.js`

This is the largest file. It handles:
- Hash-based routing
- Data loading from static JSON
- Dashboard: KPI cards, pie/bar charts (ECharts)
- Browse: searchable/sortable/paginated table
- Detail: NAV and return charts with metadata
- Compare: multi-fund selection and overlay charts

- [ ] **Step 1: Create app.js**

```javascript
/* ================================================================
   Fund Analysis Dashboard — Application Logic
   ================================================================ */

const DATA_BASE = 'data';
const CATEGORY_LABELS = {
  equity: '股票型', mixed: '混合型', bond: '债券型',
  money_market: '货币型', unknown: '未知'
};
const TYPE_LABELS = {
  '股票型': '股票型', '混合型': '混合型', '债券型': '债券型',
  '货币型': '货币型'
};

// ── State ──────────────────────────────────────────────────────

let allFunds = [];
let allFundsMap = {};
let stats = null;
let compareList = [];  // [{fund_code, fund_name}]
let currentDetailCode = null;

// Cache for nav/returns data
const navCache = {};
const returnCache = {};

// ── Helpers ───────────────────────────────────────────────────

function $(id) { return document.getElementById(id); }

function getHashView() {
  const hash = location.hash.slice(1) || 'dashboard';
  if (hash.startsWith('detail/')) return 'detail';
  return hash.split('/')[0];
}

function getHashParam() {
  const hash = location.hash.slice(1);
  if (hash.startsWith('detail/')) return hash.split('/')[1];
  return null;
}

function formatNum(n, decimals) {
  if (n == null) return '—';
  return Number(n).toFixed(decimals ?? 2);
}

function typeTagClass(type) {
  const map = { '股票型': 'tag-equity', '混合型': 'tag-mixed', '债券型': 'tag-bond', '货币型': 'tag-money_market' };
  return map[type] || 'tag-unknown';
}

function fmtDate(d) { return d ? d : '—'; }

async function fetchJSON(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status}: ${url}`);
  return res.json();
}

// ── Router ─────────────────────────────────────────────────────

function navigate(view) {
  if (view === 'dashboard') location.hash = '#dashboard';
  else if (view === 'browse') location.hash = '#browse';
  else if (view === 'compare') location.hash = '#compare';
  else if (view.startsWith('detail/')) location.hash = '#' + view;
}

function showView(viewId) {
  document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
  const el = $('view-' + viewId);
  if (el) el.classList.add('active');

  document.querySelectorAll('.app-nav a').forEach(a => a.classList.remove('active'));
  const navLink = document.querySelector(`.app-nav a[data-view="${viewId}"]`);
  if (navLink) navLink.classList.add('active');
}

function handleRoute() {
  const view = getHashView();
  const param = getHashParam();

  showView(view);

  if (view === 'detail' && param) {
    loadDetail(param);
    $('nav-detail').style.display = 'inline';
  } else {
    $('nav-detail').style.display = 'none';
  }
}

window.addEventListener('hashchange', handleRoute);

// ── ═══════════ DASHBOARD ═══════════ ──────────────────────────

async function loadDashboard() {
  try {
    stats = await fetchJSON(`${DATA_BASE}/stats.json`);
  } catch (e) {
    $('kpi-grid').innerHTML = `<div class="error-message">加载数据失败: ${e.message}</div>`;
    return;
  }

  $('kpi-total').textContent = stats.total_funds;
  $('kpi-with-nav').textContent = stats.funds_with_nav;
  $('kpi-nav-records').textContent = stats.total_nav_records?.toLocaleString();
  $('kpi-return-records').textContent = stats.total_return_records?.toLocaleString();

  // Type distribution pie
  const typeChart = echarts.init($('chart-type-dist'));
  const typeData = Object.entries(stats.by_type || {}).map(([name, value]) => ({
    name, value
  }));
  typeChart.setOption({
    tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
    legend: { bottom: 0, textStyle: { fontSize: 12 } },
    series: [{
      type: 'pie', radius: ['40%', '65%'], avoidLabelOverlap: true,
      label: { show: true, formatter: '{b}\n{d}%', fontSize: 12 },
      emphasis: { label: { show: true, fontSize: 14, fontWeight: 'bold' } },
      data: typeData,
      color: ['#3b82f6', '#f59e0b', '#22c55e', '#8b5cf6', '#6b7280']
    }]
  });
  window.addEventListener('resize', () => typeChart.resize());

  // Category distribution bar
  const catChart = echarts.init($('chart-cat-dist'));
  const catMap = stats.by_category || {};
  const catKeys = Object.keys(catMap).sort();
  catChart.setOption({
    tooltip: { trigger: 'axis' },
    grid: { left: 60, right: 20, top: 20, bottom: 40 },
    xAxis: { type: 'category', data: catKeys.map(k => CATEGORY_LABELS[k] || k), axisLabel: { rotate: 30 } },
    yAxis: { type: 'value' },
    series: [{
      type: 'bar', data: catKeys.map(k => catMap[k]),
      itemStyle: { color: '#283593', borderRadius: [4, 4, 0, 0] },
      barWidth: '50%'
    }]
  });
  window.addEventListener('resize', () => catChart.resize());

  // Info section
  const info = $('dashboard-info');
  info.innerHTML = `
    <p>净值数据范围：${fmtDate(stats.nav_date_range?.min)} 至 ${fmtDate(stats.nav_date_range?.max)}</p>
    <p>收益率数据范围：${fmtDate(stats.return_date_range?.min)} 至 ${fmtDate(stats.return_date_range?.max)}</p>
    <p style="margin-top:8px;color:var(--text-light);font-size:0.85rem;">
      数据来源：新浪财经 | 更新时间：${new Date().toLocaleDateString('zh-CN')}
    </p>
  `;
}

// ── ═══════════ BROWSE ═══════════ ────────────────────────────

let browseState = {
  data: [],
  sortKey: 'fund_code',
  sortAsc: true,
  search: '',
  filterCat: '',
  filterType: '',
  page: 1,
  perPage: 20
};

async function loadBrowse() {
  try {
    if (allFunds.length === 0) {
      allFunds = await fetchJSON(`${DATA_BASE}/funds.json`);
      allFundsMap = {};
      allFunds.forEach(f => { allFundsMap[f.fund_code] = f; });
    }
  } catch (e) {
    $('browse-tbody').innerHTML = `<tr><td colspan="6" class="error-message">加载失败: ${e.message}</td></tr>`;
    return;
  }

  // Populate filter dropdowns
  const cats = [...new Set(allFunds.map(f => f.category).filter(Boolean))].sort();
  const types = [...new Set(allFunds.map(f => f.fund_type).filter(Boolean))].sort();
  const catSelect = $('browse-filter-cat');
  const typeSelect = $('browse-filter-type');
  // Clear existing options (preserve first placeholder)
  while (catSelect.options.length > 1) catSelect.remove(1);
  while (typeSelect.options.length > 1) typeSelect.remove(1);
  cats.forEach(c => { const o = document.createElement('option'); o.value = c; o.textContent = CATEGORY_LABELS[c] || c; catSelect.appendChild(o); });
  types.forEach(t => { const o = document.createElement('option'); o.value = t; o.textContent = t; typeSelect.appendChild(o); });

  browseState.data = allFunds;
  renderBrowse();
}

function applyBrowseFilters() {
  let filtered = [...allFunds];

  if (browseState.search) {
    const q = browseState.search.toLowerCase();
    filtered = filtered.filter(f =>
      f.fund_code.toLowerCase().includes(q) ||
      (f.fund_name || '').toLowerCase().includes(q)
    );
  }
  if (browseState.filterCat) {
    filtered = filtered.filter(f => f.category === browseState.filterCat);
  }
  if (browseState.filterType) {
    filtered = filtered.filter(f => f.fund_type === browseState.filterType);
  }

  // Sort
  const { sortKey, sortAsc } = browseState;
  filtered.sort((a, b) => {
    const va = a[sortKey] || '', vb = b[sortKey] || '';
    const cmp = typeof va === 'number' ? va - vb : String(va).localeCompare(String(vb), 'zh-CN');
    return sortAsc ? cmp : -cmp;
  });

  browseState.data = filtered;
  browseState.page = 1;
  renderBrowse();
}

function renderBrowse() {
  const { data, page, perPage, sortKey, sortAsc } = browseState;
  const total = data.length;
  const totalPages = Math.ceil(total / perPage) || 1;
  const start = (page - 1) * perPage;
  const end = Math.min(start + perPage, total);
  const pageData = data.slice(start, end);

  $('browse-count').textContent = total;

  // Update sort indicators
  document.querySelectorAll('#browse-table th').forEach(th => {
    const sk = th.dataset.sort;
    th.classList.toggle('sorted', sk === sortKey);
    if (sk === sortKey) {
      th.querySelector('.sort-icon').textContent = sortAsc ? '▲' : '▼';
    } else {
      th.querySelector('.sort-icon').textContent = '⇅';
    }
  });

  // Render rows
  const tbody = $('browse-tbody');
  if (pageData.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;padding:2rem;color:var(--text-secondary);">无匹配结果</td></tr>`;
  } else {
    tbody.innerHTML = pageData.map(f => `
      <tr style="cursor:pointer" data-code="${f.fund_code}">
        <td class="fund-code">${f.fund_code}</td>
        <td class="fund-name">${f.fund_name || '—'}</td>
        <td><span class="tag ${typeTagClass(f.fund_type)}">${f.fund_type || '未知'}</span></td>
        <td>${CATEGORY_LABELS[f.category] || f.category || '—'}</td>
        <td>${f.risk_level || '—'}</td>
        <td>${f.mgmt_company || '—'}</td>
      </tr>
    `).join('');
  }

  // Click row → detail
  tbody.querySelectorAll('tr[data-code]').forEach(tr => {
    tr.addEventListener('click', () => navigate('detail/' + tr.dataset.code));
  });

  // Pagination
  const pag = $('browse-pagination');
  pag.innerHTML = `
    <button ${page <= 1 ? 'disabled' : ''} data-page="${page - 1}">上一页</button>
    <span class="page-info">第 ${page}/${totalPages} 页 (共 ${total} 条)</span>
    <button ${page >= totalPages ? 'disabled' : ''} data-page="${page + 1}">下一页</button>
  `;
  pag.querySelectorAll('button:not(:disabled)').forEach(btn => {
    btn.addEventListener('click', () => { browseState.page = parseInt(btn.dataset.page); renderBrowse(); });
  });
}

// ── Events: Browse ─────────────────────────────────────────

$('browse-search').addEventListener('input', e => {
  browseState.search = e.target.value;
  applyBrowseFilters();
});

$('browse-filter-cat').addEventListener('change', e => {
  browseState.filterCat = e.target.value;
  applyBrowseFilters();
});

$('browse-filter-type').addEventListener('change', e => {
  browseState.filterType = e.target.value;
  applyBrowseFilters();
});

document.querySelector('#browse-table thead').addEventListener('click', e => {
  const th = e.target.closest('th');
  if (!th || !th.dataset.sort) return;
  const key = th.dataset.sort;
  if (browseState.sortKey === key) {
    browseState.sortAsc = !browseState.sortAsc;
  } else {
    browseState.sortKey = key;
    browseState.sortAsc = true;
  }
  applyBrowseFilters();
});

// ── ═══════════ DETAIL ═══════════ ────────────────────────────

async function loadDetail(code) {
  currentDetailCode = code;
  const fund = allFundsMap[code];
  if (!fund) {
    $('detail-title').textContent = `基金 ${code}`;
    $('detail-subtitle').textContent = '未找到该基金信息';
    return;
  }

  $('detail-title').textContent = `${fund.fund_name || code} (${code})`;
  $('detail-subtitle').textContent = `${fund.fund_type || ''} · ${CATEGORY_LABELS[fund.category] || ''}`.replace(/^ · /, '').replace(/· $/, '') || '—';

  $('detail-meta').innerHTML = `
    <div class="detail-meta-item"><div class="meta-label">基金类型</div><div class="meta-value">${fund.fund_type || '—'}</div></div>
    <div class="detail-meta-item"><div class="meta-label">风险等级</div><div class="meta-value">${fund.risk_level || '—'}</div></div>
    <div class="detail-meta-item"><div class="meta-label">净值类型</div><div class="meta-value">${fund.nav_type === 'money_market' ? '万份收益' : '单位净值'}</div></div>
    <div class="detail-meta-item"><div class="meta-label">管理公司</div><div class="meta-value">${fund.mgmt_company || '—'}</div></div>
    <div class="detail-meta-item"><div class="meta-label">分类</div><div class="meta-value">${CATEGORY_LABELS[fund.category] || fund.category || '—'}</div></div>
    <div class="detail-meta-item"><div class="meta-label">状态</div><div class="meta-value" style="color:var(--positive)">${fund.status === 'active' ? '正常' : fund.status || '—'}</div></div>
  `;

  // Compare button
  $('detail-compare-btn').onclick = () => {
    if (!compareList.find(c => c.fund_code === code)) {
      compareList.push({ fund_code: code, fund_name: fund.fund_name || code });
      $('detail-compare-btn').textContent = '✓ 已加入对比';
    } else {
      compareList = compareList.filter(c => c.fund_code !== code);
      $('detail-compare-btn').textContent = '+ 加入对比';
    }
  };
  if (compareList.find(c => c.fund_code === code)) {
    $('detail-compare-btn').textContent = '✓ 已加入对比';
  } else {
    $('detail-compare-btn').textContent = '+ 加入对比';
  }

  // Load charts
  loadNavChart(code);
  loadReturnsChart(code);
}

async function loadNavChart(code) {
  const chart = echarts.init($('chart-nav'));
  chart.showLoading();

  try {
    if (!navCache[code]) navCache[code] = await fetchJSON(`${DATA_BASE}/nav/${code}.json`);
    const data = navCache[code];
    const records = data.records || [];

    if (records.length === 0) {
      chart.hideLoading();
      chart.setOption({ title: { text: '暂无净值数据', left: 'center', top: 'center' } });
      return;
    }

    const isMoneyMarket = records.some(r => r.nav_type === 'money_market');
    const dates = records.map(r => r.nav_date);

    if (isMoneyMarket) {
      chart.setOption({
        tooltip: { trigger: 'axis' },
        legend: { data: ['万份收益', '七日年化(%)'], bottom: 0 },
        grid: { left: 60, right: 20, top: 20, bottom: 50 },
        xAxis: { type: 'category', data: dates, axisLabel: { rotate: 45, fontSize: 11 } },
        yAxis: [
          { type: 'value', name: '万份收益' },
          { type: 'value', name: '年化(%)', splitLine: { show: false } }
        ],
        series: [
          {
            name: '万份收益', type: 'bar', data: records.map(r => r.income_per_10k),
            itemStyle: { color: '#283593', borderRadius: [2,2,0,0] }
          },
          {
            name: '七日年化(%)', type: 'line', yAxisIndex: 1,
            data: records.map(r => r.annualized_7d),
            lineStyle: { color: '#f59e0b', width: 2 },
            itemStyle: { color: '#f59e0b' },
            smooth: true
          }
        ]
      });
    } else {
      chart.setOption({
        tooltip: {
          trigger: 'axis',
          valueFormatter: (v) => v != null ? v.toFixed(4) : '—'
        },
        legend: { data: ['单位净值', '累计净值'], bottom: 0 },
        grid: { left: 60, right: 20, top: 20, bottom: 50 },
        xAxis: { type: 'category', data: dates, axisLabel: { rotate: 45, fontSize: 11 } },
        yAxis: { type: 'value', scale: true },
        dataZoom: [{ type: 'inside', start: 0, end: 100 }],
        series: [
          {
            name: '单位净值', type: 'line', data: records.map(r => r.unit_nav),
            lineStyle: { color: '#283593', width: 2 },
            itemStyle: { color: '#283593' },
            smooth: true,
            areaStyle: { color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: 'rgba(40,53,147,0.2)' }, { offset: 1, color: 'rgba(40,53,147,0.02)' }] } }
          },
          {
            name: '累计净值', type: 'line', data: records.map(r => r.accumulated_nav),
            lineStyle: { color: '#c9a84c', width: 2 },
            itemStyle: { color: '#c9a84c' },
            smooth: true
          }
        ]
      });
    }
  } catch (e) {
    chart.hideLoading();
    chart.setOption({ title: { text: `加载失败: ${e.message}`, left: 'center', top: 'center' } });
  }
  chart.hideLoading();
  window.addEventListener('resize', () => chart.resize());
}

async function loadReturnsChart(code) {
  const chart = echarts.init($('chart-returns'));
  chart.showLoading();

  try {
    if (!returnCache[code]) returnCache[code] = await fetchJSON(`${DATA_BASE}/returns/${code}.json`);
    const data = returnCache[code];
    const records = data.records || [];

    if (records.length === 0) {
      chart.hideLoading();
      chart.setOption({ title: { text: '暂无收益率数据', left: 'center', top: 'center' } });
      return;
    }

    const dates = records.map(r => r.nav_date);
    const vals = records.map(r => r.return_pct);

    chart.setOption({
      tooltip: {
        trigger: 'axis',
        valueFormatter: (v) => v != null ? v.toFixed(4) + '%' : '—'
      },
      grid: { left: 60, right: 20, top: 20, bottom: 50 },
      xAxis: { type: 'category', data: dates, axisLabel: { rotate: 45, fontSize: 11 } },
      yAxis: { type: 'value', axisLabel: { formatter: '{value}%' } },
      dataZoom: [{ type: 'inside', start: 0, end: 100 }],
      series: [{
        type: 'bar', data: vals.map(v => ({
          value: v,
          itemStyle: { color: v >= 0 ? '#22c55e' : '#ef4444', borderRadius: [2,2,0,0] }
        })),
        barWidth: '60%'
      }]
    });
  } catch (e) {
    chart.hideLoading();
    chart.setOption({ title: { text: `加载失败: ${e.message}`, left: 'center', top: 'center' } });
  }
  chart.hideLoading();
  window.addEventListener('resize', () => chart.resize());
}

// ── ═══════════ COMPARE ═══════════ ────────────────────────────

let compareSuggestions = [];
let compareSuggestionSelected = false;

$('compare-search').addEventListener('input', function() {
  const q = this.value.trim().toLowerCase();
  const container = $('compare-suggestions');

  if (!q || compareList.length >= 5) {
    container.innerHTML = '';
    return;
  }

  compareSuggestions = allFunds.filter(f =>
    !compareList.find(c => c.fund_code === f.fund_code) &&
    (f.fund_code.toLowerCase().includes(q) || (f.fund_name || '').toLowerCase().includes(q))
  ).slice(0, 8);

  if (compareSuggestions.length === 0) {
    container.innerHTML = '';
    return;
  }

  container.innerHTML = compareSuggestions.map(f => `
    <div class="compare-suggestion-item" data-code="${f.fund_code}" data-name="${f.fund_name || f.fund_code}"
         style="padding:8px 14px;cursor:pointer;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;font-size:0.9rem;">
      <span>${f.fund_name || f.fund_code}</span>
      <span style="color:var(--text-light);font-size:0.85rem;">${f.fund_code}</span>
    </div>
  `).join('');

  container.querySelectorAll('.compare-suggestion-item').forEach(el => {
    el.addEventListener('click', function() {
      const code = this.dataset.code;
      const name = this.dataset.name;
      if (!compareList.find(c => c.fund_code === code)) {
        compareList.push({ fund_code: code, fund_name: name });
        renderCompare();
      }
      $('compare-search').value = '';
      container.innerHTML = '';
    });
  });
});

function renderCompare() {
  const tags = $('compare-tags');
  const empty = $('compare-empty');
  const chartCard = $('compare-chart-card');
  const tableCard = $('compare-table-card');

  tags.innerHTML = compareList.map(c => `
    <span class="compare-tag">
      ${c.fund_name} (${c.fund_code})
      <span class="remove-btn" data-code="${c.fund_code}">✕</span>
    </span>
  `).join('');

  tags.querySelectorAll('.remove-btn').forEach(btn => {
    btn.addEventListener('click', function() {
      compareList = compareList.filter(c => c.fund_code !== this.dataset.code);
      // Also reset detail compare button if viewing the removed fund
      if (currentDetailCode === this.dataset.code) {
        $('detail-compare-btn').textContent = '+ 加入对比';
      }
      renderCompare();
    });
  });

  if (compareList.length < 2) {
    empty.style.display = 'block';
    chartCard.style.display = 'none';
    tableCard.style.display = 'none';
    return;
  }

  empty.style.display = 'none';
  chartCard.style.display = 'block';
  tableCard.style.display = 'block';
  loadCompareChart();
  loadCompareTable();
}

async function loadCompareChart() {
  const chart = echarts.init($('chart-compare'));
  chart.showLoading();

  try {
    const codes = compareList.map(c => c.fund_code);
    const allNavData = await Promise.all(codes.map(async code => {
      if (!navCache[code]) navCache[code] = await fetchJSON(`${DATA_BASE}/nav/${code}.json`);
      return { code, data: navCache[code] };
    }));

    // Find common date range
    const allDates = [...new Set(allNavData.flatMap(d => (d.data.records || []).map(r => r.nav_date)))].sort();
    if (allDates.length === 0) {
      chart.hideLoading();
      chart.setOption({ title: { text: '暂无对比数据', left: 'center', top: 'center' } });
      return;
    }

    // Build series using unit_nav (normalize to first value)
    const colors = ['#283593', '#c9a84c', '#22c55e', '#ef4444', '#8b5cf6'];
    const series = compareList.map((c, i) => {
      const recMap = {};
      (navCache[c.fund_code]?.records || []).forEach(r => { recMap[r.nav_date] = r.unit_nav; });
      const data = allDates.map(d => recMap[d] ?? null);
      return {
        name: `${c.fund_name} (${c.fund_code})`,
        type: 'line', data,
        smooth: true,
        lineStyle: { color: colors[i % colors.length], width: 2 },
        itemStyle: { color: colors[i % colors.length] },
        connectNulls: false
      };
    });

    chart.setOption({
      tooltip: {
        trigger: 'axis',
        valueFormatter: (v) => v != null ? v.toFixed(4) : '—'
      },
      legend: { bottom: 0, textStyle: { fontSize: 11 } },
      grid: { left: 60, right: 20, top: 20, bottom: 60 },
      xAxis: { type: 'category', data: allDates, axisLabel: { rotate: 45, fontSize: 11 } },
      yAxis: { type: 'value', scale: true },
      dataZoom: [{ type: 'inside', start: 0, end: 100 }],
      series
    });
  } catch (e) {
    chart.hideLoading();
    chart.setOption({ title: { text: `加载失败: ${e.message}`, left: 'center', top: 'center' } });
  }
  chart.hideLoading();
  window.addEventListener('resize', () => chart.resize());
}

async function loadCompareTable() {
  const table = $('compare-table');
  const codes = compareList.map(c => c.fund_code);

  try {
    const allData = await Promise.all(codes.map(async code => {
      if (!navCache[code]) navCache[code] = await fetchJSON(`${DATA_BASE}/nav/${code}.json`);
      if (!returnCache[code]) returnCache[code] = await fetchJSON(`${DATA_BASE}/returns/${code}.json`);
      const nav = navCache[code].records || [];
      const ret = returnCache[code].records || [];
      return { code, nav, ret };
    }));

    // Compute metrics
    const headers = ['指标', ...compareList.map(c => `${c.fund_name} (${c.fund_code})`)];
    const rows = [];

    // Latest NAV
    rows.push(['最新净值', ...allData.map(d => {
      const last = d.nav[d.nav.length - 1];
      return last?.unit_nav != null ? last.unit_nav.toFixed(4) : '—';
    })]);

    // Latest accumulated NAV
    rows.push(['最新累计净值', ...allData.map(d => {
      const last = d.nav[d.nav.length - 1];
      return last?.accumulated_nav != null ? last.accumulated_nav.toFixed(4) : '—';
    })]);

    // NAV records count
    rows.push(['净值记录数', ...allData.map(d => String(d.nav.length))]);

    // Latest return
    rows.push(['最新日收益率', ...allData.map(d => {
      const last = d.ret[d.ret.length - 1];
      return last ? `${last.return_pct.toFixed(4)}%` : '—';
    })]);

    // Average return
    rows.push(['平均日收益率', ...allData.map(d => {
      if (d.ret.length === 0) return '—';
      const avg = d.ret.reduce((s, r) => s + r.return_pct, 0) / d.ret.length;
      return `${avg.toFixed(4)}%`;
    })]);

    // Max return
    rows.push(['最高日收益率', ...allData.map(d => {
      if (d.ret.length === 0) return '—';
      const max = Math.max(...d.ret.map(r => r.return_pct));
      return `${max.toFixed(4)}%`;
    })]);

    // Min return
    rows.push(['最低日收益率', ...allData.map(d => {
      if (d.ret.length === 0) return '—';
      const min = Math.min(...d.ret.map(r => r.return_pct));
      return `${min.toFixed(4)}%`;
    })]);

    // Volatility (std dev of returns)
    rows.push(['收益率波动率', ...allData.map(d => {
      if (d.ret.length < 2) return '—';
      const vals = d.ret.map(r => r.return_pct);
      const mean = vals.reduce((s, v) => s + v, 0) / vals.length;
      const variance = vals.reduce((s, v) => s + (v - mean) ** 2, 0) / vals.length;
      return `${Math.sqrt(variance).toFixed(4)}%`;
    })]);

    table.innerHTML = `
      <thead><tr>${headers.map(h => `<th>${h}</th>`).join('')}</tr></thead>
      <tbody>${rows.map(row => `<tr>${row.map(c => `<td>${c}</td>`).join('')}</tr>`).join('')}</tbody>
    `;
  } catch (e) {
    table.innerHTML = `<tr><td colspan="${codes.length + 1}" class="error-message">加载失败: ${e.message}</td></tr>`;
  }
}

// ── ═══════════ INIT ═══════════ ──────────────────────────────

async function init() {
  await loadBrowse();
  await loadDashboard();
  handleRoute();
}

document.addEventListener('DOMContentLoaded', init);
```

- [ ] **Step 2: Commit**

```bash
cd /workspace/data/xieming/other-codes/fund-analysis
git add ghpages/app.js
git commit -m "feat: add frontend JS with routing, charts, and compare"
```

---

### Task 5: GitHub Repo Setup, Push & Enable Pages

**Files:** None (GitHub operations)

- [ ] **Step 1: Create GitHub repository**

```bash
cd /workspace/data/xieming/other-codes/fund-analysis
gh repo create fund-analysis --public --source=. --remote=origin --push
```

Expected: Creates `1998x-stack/fund-analysis` on GitHub, pushes all commits.

- [ ] **Step 2: Enable GitHub Pages on the repo**

```bash
gh api repos/1998x-stack/fund-analysis/pages -X POST \
  -f "source.branch=gh-pages" \
  -f "source.path=/" \
  --silent
```

Note: If the repo name is different (based on GitHub username detection), adjust the URL. Use `gh api` with the correct owner.

- [ ] **Step 3: Verify Pages is configured**

```bash
gh api repos/1998x-stack/fund-analysis/pages --jq '.html_url'
```

Expected: Returns the GitHub Pages URL (e.g., `https://1998x-stack.github.io/fund-analysis/`)

- [ ] **Step 4: Verify initial CI run**

Go to the repo's Actions tab and confirm the deploy workflow runs successfully. The workflow will:
1. Check out code
2. Install Python deps
3. Run export_ghpages.py
4. Deploy to Pages

Expected: Green checkmark on the workflow run.

---

### Task 6: Verification — Confirm site is live

- [ ] **Step 1: Check Pages deployment status**

```bash
gh api repos/1998x-stack/fund-analysis/pages/deployments --jq '.[0].status'
```

Expected: `"deployed"` or `"success"`

- [ ] **Step 2: Verify site loads**

```bash
curl -s -o /dev/null -w "%{http_code}" "https://1998x-stack.github.io/fund-analysis/"
```

Expected: `200`

- [ ] **Step 3: Verify data files are served**

```bash
curl -s "https://1998x-stack.github.io/fund-analysis/data/stats.json" | python3 -c "import sys,json; d=json.load(sys.stdin); print(f'OK: {d[\"total_funds\"]} funds')"
```

Expected: `OK: 461 funds`
