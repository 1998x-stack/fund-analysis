### Task 1: Project Scaffolding & Config

**Files:**
- Create: `pyproject.toml`
- Create: `config.yaml`
- Create: `src/__init__.py`
- Create: `tests/__init__.py`
- Create: `.gitignore`

**Interfaces:**
- Consumes: nothing
- Produces: `pyproject.toml` with all dependencies; `config.yaml` with `CrawlerConfig` defaults

- [ ] **Step 1: Write pyproject.toml**

```toml
[build-system]
requires = ["setuptools>=75"]
build-backend = "setuptools.backends._legacy:_Backend"

[project]
name = "fund-analysis"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "httpx>=0.28",
    "beautifulsoup4>=4.12",
    "lxml>=5.0",
    "pyyaml>=6.0",
]

[project.scripts]
fund-scheduler = "src.scheduler:main"

[tool.setuptools.packages.find]
where = ["."]
```

- [ ] **Step 2: Write config.yaml**

```yaml
crawler:
  concurrency: 3
  timeout_seconds: 20
  max_retries: 4
  min_interval: 0.3
  max_interval: 1.2

scheduler:
  fund_master_interval: daily
  nav_interval: "trading_day_20:00"
  nav_catchup: "next_day_08:00"
  holdings_interval: weekly
  profile_interval: weekly

storage:
  sqlite_path: "data/fund_data.db"
  json_root: "data"
```

- [ ] **Step 3: Write .gitignore**

```
__pycache__/
*.pyc
data/
.env
```

- [ ] **Step 4: Write src/__init__.py** and **tests/__init__.py** (empty files)

- [ ] **Step 5: Install dependencies and verify**

Run: `pip install -e ".[dev]"` or `uv pip install -e ".[dev]"` depending on the environment's tooling.

- [ ] **Step 6: Commit**

```bash
git init
git add -A
git commit -m "chore: scaffold project structure"
```

---

