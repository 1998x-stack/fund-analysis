# 新浪基金页面爬虫策略分析

目标页面：

```text
https://fund.sina.cn/fund/?code=000001
```

其中 `code` 是六位基金代码，例如：

```text
000001  华夏成长混合A
510300  华泰柏瑞沪深300ETF
```

## 一、核心判断

**不建议直接解析 `fund.sina.cn/fund/` 的 HTML 作为主要方案。**

该页面更像一个移动端聚合入口：

1. 服务端 HTML 只返回基金名称、代码、风险类型、栏目骨架等少量信息；
2. 历史净值、业绩、持仓、资产配置等数据很可能由前端继续请求不同接口；
3. 搜索引擎抓到的页面正文里，基金规模甚至统一显示成明显异常的 `0.01亿`，底部还有“加载中”“暂无数据”，说明静态 HTML 并不是完整数据源。([新浪财经][1])

因此推荐的顺序是：

```text
发现网络接口
    ↓
直接请求 JSON/JSONP 接口
    ↓
HTML 解析作为兜底
    ↓
Playwright 浏览器渲染作为最后兜底
```

---

# 二、页面数据层次

## 1. 静态 HTML 可取得的数据

直接请求：

```http
GET https://fund.sina.cn/fund/?code=000001
```

目前可稳定看到的字段包括：

```json
{
  "fund_code": "000001",
  "fund_name": "华夏成长混合A",
  "risk_level": "中高风险",
  "fund_type": "混合型"
}
```

新浪返回的页面还包含以下栏目入口：

* 行情
* 档案
* 持仓
* 规则
* 历史业绩
* 历史净值
* 基金概况
* 行业配置
* 公告
* 分红

但大量具体数值没有完整写入初始 HTML。([新浪财经][1])

### 静态 HTML 适合做什么

适合：

* 验证基金代码是否存在；
* 获取基金名称；
* 获取基金类型；
* 获取风险等级；
* 建立基础基金代码表；
* 检测页面是否下架。

不适合：

* 完整历史净值；
* 前十大持仓；
* 季度资产配置；
* 阶段收益率；
* 基金规模；
* 基金经理履历；
* 费率结构。

---

## 2. 历史净值移动页面

新浪还有独立的历史净值页面：

```text
https://stocks.sina.cn/fund/his?code=000001&vt=4
```

搜索结果已经能够直接读取该页面中的净值日期、单位净值、累计净值；货币基金则会显示万份收益和七日年化收益率。([新浪财经][2])

这条路径比基金首页更适合抓历史净值，但需要进一步验证：

* 是否只有最近若干条；
* 是否支持翻页；
* 是否通过下拉加载；
* 是否存在内部 JSON 接口；
* 普通基金与货币基金字段是否不同。

### 数据模型需要区分两类

普通净值型基金：

```json
{
  "date": "2026-07-16",
  "unit_nav": 1.523,
  "accumulated_nav": 1.443
}
```

货币基金：

```json
{
  "date": "2026-07-16",
  "income_per_10000": 0.249,
  "seven_day_annualized": 0.902
}
```

不要把两个结构强行塞进完全相同的非空字段中。

---

## 3. 新浪旧版 OpenAPI

新浪历史上存在一组基金数据接口：

```text
https://stock.finance.sina.com.cn/fundInfo/api/openapi.php/
```

公开项目和历史代码中能找到这些接口名称：

```text
FundPageInfoService.tabjjgk
FundPageInfoService.tabfh
FundPageInfoService.tabcwzb
FundPageInfoService.tablrb
FundPageInfoService.tabfzb
CaihuiFundInfoService.getNav
CaihuiFundInfoService.getNavcur
```

相关公开代码显示：

* `tabjjgk`：基金概况；
* `tabfh`：基金分红；
* `tabcwzb`：财务指标；
* `tablrb`：利润表；
* `tabfzb`：资产负债相关信息；
* `CaihuiFundInfoService.getNav`：历史净值分页。([ichihedge][3])

候选请求形式：

```text
https://stock.finance.sina.com.cn/fundInfo/api/openapi.php/FundPageInfoService.tabjjgk?symbol=000001&format=json
```

```text
https://stock.finance.sina.com.cn/fundInfo/api/openapi.php/FundPageInfoService.tabfh?symbol=000001&format=json
```

```text
https://stock.finance.sina.com.cn/fundInfo/api/openapi.php/CaihuiFundInfoService.getNav?symbol=000001&page=1
```

## 重要风险

这些是**历史接口线索**，不能直接假定现在仍然全部稳定：

* 接口可能停用；
* 返回结构可能变化；
* HTTP 可能跳转 HTTPS；
* 可能返回 JSONP 而不是 JSON；
* 某些接口只适用于场内基金；
* 可能按基金类型返回不同字段；
* 可能需要 `Referer` 或浏览器请求头。

所以正确做法不是直接把旧 URL 写死，而是先用浏览器网络面板重新确认当前页面实际调用的接口。

---

# 三、最可靠的接口发现方法

## 使用 Playwright 监听 XHR 和 Fetch

下面这段代码用于发现页面实际请求了哪些接口，而不是直接抓最终数据。

```python
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from playwright.async_api import (
    Browser,
    BrowserContext,
    Page,
    Request,
    Response,
    async_playwright,
)


async def discover_fund_apis(
    fund_code: str,
    output_path: Path,
) -> list[dict[str, Any]]:
    """监听新浪基金页面产生的接口请求。

    Args:
        fund_code: 六位基金代码。
        output_path: 请求记录保存路径。

    Returns:
        捕获到的接口请求记录。
    """
    if not fund_code.isdigit() or len(fund_code) != 6:
        raise ValueError("fund_code 必须是六位数字")

    records: list[dict[str, Any]] = []

    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(
            headless=True,
        )

        context: BrowserContext = await browser.new_context(
            locale="zh-CN",
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/150.0.0.0 Safari/537.36"
            ),
        )

        page: Page = await context.new_page()

        async def handle_response(response: Response) -> None:
            request: Request = response.request

            if request.resource_type not in {"xhr", "fetch"}:
                return

            content_type = response.headers.get("content-type", "")

            record: dict[str, Any] = {
                "url": response.url,
                "method": request.method,
                "status": response.status,
                "resource_type": request.resource_type,
                "content_type": content_type,
                "post_data": request.post_data,
            }

            try:
                if (
                    "json" in content_type
                    or "javascript" in content_type
                    or "text/plain" in content_type
                ):
                    body = await response.text()
                    record["body_preview"] = body[:2000]
            except Exception as exc:
                record["body_error"] = str(exc)

            records.append(record)

        page.on("response", handle_response)

        url = f"https://fund.sina.cn/fund/?code={fund_code}"

        await page.goto(
            url,
            wait_until="domcontentloaded",
            timeout=30_000,
        )

        # 等待首屏接口完成。
        await page.wait_for_timeout(5_000)

        # 尝试点击主要栏目，以触发延迟接口。
        tab_texts = [
            "行情",
            "档案",
            "持仓",
            "规则",
            "历史业绩",
            "历史净值",
        ]

        for tab_text in tab_texts:
            locator = page.get_by_text(tab_text, exact=True)

            try:
                if await locator.count() > 0:
                    await locator.first.click(timeout=3_000)
                    await page.wait_for_timeout(2_000)
            except Exception:
                # 某些元素可能被遮挡、重复或不是可点击节点。
                continue

        await browser.close()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(records, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return records


async def main() -> None:
    records = await discover_fund_apis(
        fund_code="000001",
        output_path=Path("data/network/000001.json"),
    )

    for record in records:
        print(
            record["status"],
            record["method"],
            record["url"],
        )


if __name__ == "__main__":
    asyncio.run(main())
```

安装：

```bash
pip install playwright
playwright install chromium
```

运行：

```bash
python discover_sina_fund_api.py
```

重点搜索输出 URL 中的关键词：

```text
fund
nav
history
holding
portfolio
asset
manager
performance
openapi
api
json
```

---

# 四、接口确认后的抓取方案

接口确认后，不要继续使用 Playwright 批量跑全部基金。

应改成：

```text
Playwright：只负责侦察接口
HTTPX：负责批量采集
```

## 通用异步请求器

```python
from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass
from typing import Any

import httpx


@dataclass(frozen=True)
class CrawlerConfig:
    """爬虫请求配置。"""

    concurrency: int = 4
    timeout_seconds: float = 20.0
    max_retries: int = 4
    min_interval_seconds: float = 0.5
    max_interval_seconds: float = 1.5


class SinaFundClient:
    """新浪基金数据请求客户端。"""

    def __init__(self, config: CrawlerConfig) -> None:
        self._config = config
        self._semaphore = asyncio.Semaphore(config.concurrency)
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(config.timeout_seconds),
            follow_redirects=True,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/150.0.0.0 Safari/537.36"
                ),
                "Accept": (
                    "application/json,text/plain,*/*"
                ),
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Referer": "https://fund.sina.cn/",
            },
        )

    async def __aenter__(self) -> "SinaFundClient":
        return self

    async def __aexit__(
        self,
        exc_type: Any,
        exc_value: Any,
        traceback: Any,
    ) -> None:
        await self._client.aclose()

    async def get_text(
        self,
        url: str,
        params: dict[str, Any] | None = None,
    ) -> str:
        """请求文本内容，包含限速和指数退避重试。"""
        async with self._semaphore:
            for attempt in range(self._config.max_retries):
                await asyncio.sleep(
                    random.uniform(
                        self._config.min_interval_seconds,
                        self._config.max_interval_seconds,
                    )
                )

                try:
                    response = await self._client.get(
                        url,
                        params=params,
                    )

                    if response.status_code == 429:
                        raise httpx.HTTPStatusError(
                            "触发频率限制",
                            request=response.request,
                            response=response,
                        )

                    if response.status_code >= 500:
                        raise httpx.HTTPStatusError(
                            "新浪服务端错误",
                            request=response.request,
                            response=response,
                        )

                    response.raise_for_status()
                    return response.text

                except (
                    httpx.TimeoutException,
                    httpx.NetworkError,
                    httpx.HTTPStatusError,
                ):
                    if attempt + 1 >= self._config.max_retries:
                        raise

                    delay = min(2 ** attempt, 30)
                    delay += random.uniform(0.0, 1.0)
                    await asyncio.sleep(delay)

        raise RuntimeError("不可达的请求状态")
```

---

# 五、JSONP 处理

新浪旧接口经常返回：

```javascript
callback_name({
  "result": {
    "status": {
      "code": 0
    },
    "data": {}
  }
});
```

不能直接调用：

```python
response.json()
```

需要先去掉 callback 包装：

```python
from __future__ import annotations

import json
import re
from typing import Any


JSONP_PATTERN = re.compile(
    r"^[^(]*\(\s*(.*)\s*\)\s*;?\s*$",
    flags=re.DOTALL,
)


def parse_json_or_jsonp(text: str) -> Any:
    """解析 JSON 或 JSONP 响应。"""
    stripped = text.strip()

    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass

    match = JSONP_PATTERN.match(stripped)

    if not match:
        raise ValueError("响应既不是合法 JSON，也不是合法 JSONP")

    return json.loads(match.group(1))
```

不要使用简单的：

```python
text[text.find("(") + 1 : text.rfind(")")]
```

因为异常响应、嵌套文本和错误页面会造成误解析。

---

# 六、HTML 兜底解析

当接口失效时，可以先从基金首页提取基础信息。

```python
from __future__ import annotations

import re
from dataclasses import dataclass

from bs4 import BeautifulSoup


@dataclass(frozen=True)
class FundBasicInfo:
    """基金基础信息。"""

    fund_code: str
    fund_name: str | None
    fund_type: str | None
    risk_level: str | None


FUND_TITLE_PATTERN = re.compile(
    r"(?P<name>.+?)\s+(?P<code>\d{6})"
)


def parse_fund_basic_info(
    html: str,
    expected_code: str,
) -> FundBasicInfo:
    """从新浪基金移动页解析基金基础信息。"""
    soup = BeautifulSoup(html, "lxml")
    text = soup.get_text(" ", strip=True)

    fund_name: str | None = None
    fund_type: str | None = None
    risk_level: str | None = None

    title_match = FUND_TITLE_PATTERN.search(text)

    if title_match and title_match.group("code") == expected_code:
        fund_name = title_match.group("name").strip()

    known_types = [
        "股票型",
        "混合型",
        "债券型",
        "货币型",
        "指数型",
        "QDII",
        "FOF",
        "REITs",
    ]

    for candidate in known_types:
        if candidate in text:
            fund_type = candidate
            break

    known_risks = [
        "低风险",
        "中低风险",
        "中风险",
        "中高风险",
        "高风险",
    ]

    for candidate in known_risks:
        if candidate in text:
            risk_level = candidate
            break

    return FundBasicInfo(
        fund_code=expected_code,
        fund_name=fund_name,
        fund_type=fund_type,
        risk_level=risk_level,
    )
```

这里不要依赖 CSS class 名作为唯一依据，因为移动端页面发布后，经过构建工具生成的 class 可能经常变化。优先使用：

1. 结构；
2. 可见文本；
3. `data-*` 属性；
4. URL；
5. 最后才是 class。

---

# 七、基金代码池怎么获得

`fund.sina.cn/fund/?code=xxx` 本身是单基金详情页，不适合用来枚举全部基金。

基金代码池应独立建设。

## 可选路径

### 路径 A：新浪基金数据中心

新浪基金数据中心提供基金净值、估值、回报、分红和持仓等入口。([新浪财经][4])

适合发现：

* ETF；
* LOF；
* 封闭式基金；
* 开放式基金列表；
* 基金名称和行情。

AKShare 也保留了基于新浪基金中心的 ETF、LOF、封闭式基金接口说明，可以作为接口结构参考，但不能代替自行核验当前返回。([AKShare][5])

### 路径 B：其他基金列表源建立代码池

可从权威或稳定列表源获取：

```json
{
  "fund_code": "000001",
  "fund_name": "华夏成长混合A",
  "source": "fund_registry",
  "status": "active"
}
```

然后新浪只作为详情补充源。

### 路径 C：新浪搜索接口

页面顶部存在“代码／拼音／首字母等”搜索入口，可能对应独立搜索接口。([新浪财经][1])

可以通过 Playwright 输入：

```text
华夏
000001
huaxia
hx
```

监听搜索联想请求，由此发现搜索 API。

但搜索联想通常：

* 返回条数有限；
* 不适合全量枚举；
* 可能缺少已清盘基金；
* 可能混入股票、指数等证券。

所以只能做代码查询和补全，不适合充当基金主表。

---

# 八、推荐数据表设计

## 1. 基金主表

```sql
CREATE TABLE fund_master (
    fund_code VARCHAR(6) PRIMARY KEY,
    fund_name VARCHAR(200),
    fund_type VARCHAR(50),
    risk_level VARCHAR(50),
    share_class VARCHAR(20),
    status VARCHAR(30),
    source VARCHAR(50),
    first_seen_at TIMESTAMP,
    last_seen_at TIMESTAMP,
    raw_hash VARCHAR(64)
);
```

## 2. 历史净值

```sql
CREATE TABLE fund_nav (
    fund_code VARCHAR(6) NOT NULL,
    nav_date DATE NOT NULL,
    unit_nav DECIMAL(18, 8),
    accumulated_nav DECIMAL(18, 8),
    daily_growth_rate DECIMAL(12, 6),
    income_per_10000 DECIMAL(18, 8),
    seven_day_annualized DECIMAL(12, 6),
    source VARCHAR(50),
    fetched_at TIMESTAMP,
    PRIMARY KEY (fund_code, nav_date)
);
```

## 3. 基金持仓

```sql
CREATE TABLE fund_holding (
    fund_code VARCHAR(6) NOT NULL,
    report_date DATE NOT NULL,
    asset_code VARCHAR(30) NOT NULL,
    asset_name VARCHAR(200),
    asset_type VARCHAR(30),
    holding_value DECIMAL(24, 4),
    holding_ratio DECIMAL(12, 6),
    holding_quantity DECIMAL(24, 4),
    rank_no INTEGER,
    source VARCHAR(50),
    fetched_at TIMESTAMP,
    PRIMARY KEY (
        fund_code,
        report_date,
        asset_code,
        asset_type
    )
);
```

## 4. 原始响应表

建议保留原始响应：

```sql
CREATE TABLE crawler_raw_response (
    request_key VARCHAR(300) PRIMARY KEY,
    fund_code VARCHAR(6),
    endpoint_name VARCHAR(100),
    request_url TEXT,
    http_status INTEGER,
    content_type VARCHAR(100),
    response_body TEXT,
    response_hash VARCHAR(64),
    fetched_at TIMESTAMP
);
```

原始层十分重要，因为新浪接口字段一旦调整，可以重新解析，不必重新爬全部历史数据。

---

# 九、调度策略

## 基金主表

```text
每天一次
```

检查：

* 新成立基金；
* 基金更名；
* A/C 类新增；
* 基金终止；
* 基金类型变化。

## 净值数据

开放式基金：

```text
交易日 20:00 后抓一次
次日 08:00 补抓一次
```

原因是不同基金公司的净值披露时间不同，不应把当天未更新直接判断为数据缺失。

场内 ETF：

```text
需要日线行情时，收盘后抓取
需要盘中行情时，使用证券行情接口，不使用基金净值接口
```

## 持仓和资产配置

```text
每周检查一次接口
季度报告期增加检查频率
```

基金持仓本身不是每天变化的公开完整数据，频繁抓取价值有限。

## 基金经理和概况

```text
每周或每月一次
```

---

# 十、限速和反爬控制

建议初始配置：

```yaml
concurrency: 3
requests_per_second: 1
retry_count: 4
timeout_seconds: 20
jitter_seconds:
  min: 0.3
  max: 1.2
```

批量抓取时应做到：

* 同域名独立限速；
* 指数退避；
* 尊重 `429`；
* 遇到连续 `403` 暂停任务；
* 不并发轰炸同一接口；
* 使用条件更新和增量抓取；
* 缓存已经取得的数据；
* 不绕过验证码、登录或访问控制；
* 核验站点 robots、服务条款和数据使用授权。

不建议依赖以下做法：

```text
不停更换代理
伪造大量浏览器指纹
绕过验证码
高并发随机请求
频繁切换 Cookie
```

这些并不能提升数据工程质量，反而会使任务不稳定，并带来合规风险。

---

# 十一、数据质量校验

至少设置以下规则。

## 基础字段

```python
assert len(fund_code) == 6
assert fund_code.isdigit()
assert fund_name
```

## 净值字段

```python
assert unit_nav is None or unit_nav >= 0
assert accumulated_nav is None or accumulated_nav >= 0
assert -100 <= daily_growth_rate <= 100
```

## 时间连续性

需要检测：

* 同一天重复；
* 日期倒序；
* 净值日期突然回退；
* 超过多个交易日没有更新；
* 最新数据比旧数据更少；
* 累计净值和单位净值字段互换。

## 跨源校验

对抽样基金同时检查：

```text
新浪
基金公司公告
交易所或官方披露
另一家基金数据平台
```

新浪页面自身声明提供净值、回报、分红和持仓等基金数据，但工程上仍应区分“数据展示平台”和“最终权威披露源”。([新浪财经][4])

---

# 十二、推荐的最终架构

```text
┌──────────────────────────────┐
│ Fund Registry                │
│ 基金代码、名称、类型、状态     │
└──────────────┬───────────────┘
               │
               ▼
┌──────────────────────────────┐
│ Scheduler                    │
│ 日净值 / 周持仓 / 月概况       │
└──────────────┬───────────────┘
               │
               ▼
┌──────────────────────────────┐
│ Endpoint Adapter             │
│ Sina Mobile / OpenAPI / HTML │
└──────────────┬───────────────┘
               │
       ┌───────┴────────┐
       ▼                ▼
┌─────────────┐  ┌─────────────┐
│ Raw Storage │  │ Error Queue │
│ 原始响应     │  │ 重试与审计   │
└──────┬──────┘  └─────────────┘
       │
       ▼
┌──────────────────────────────┐
│ Parser Versioning            │
│ JSON / JSONP / HTML 解析       │
└──────────────┬───────────────┘
               │
               ▼
┌──────────────────────────────┐
│ Validation & Reconciliation  │
│ 去重、校验、跨源比对           │
└──────────────┬───────────────┘
               │
               ▼
┌──────────────────────────────┐
│ PostgreSQL / Parquet         │
│ 主表、净值、持仓、经理、费率    │
└──────────────────────────────┘
```

## 最终建议

针对这个页面，最佳方案不是“写一个 BeautifulSoup 抓页面”的单体脚本，而是：

1. **先用 Playwright 抓一次完整网络日志；**
2. **确定当前真实的 JSON/JSONP 接口；**
3. **按概况、净值、持仓、业绩、费率分别建立 Adapter；**
4. **使用 HTTPX 异步低并发采集；**
5. **保存原始响应并做解析版本化；**
6. **静态 HTML 只负责基础信息和接口失效兜底；**
7. **基金代码池从列表源独立维护，不遍历猜测 `000000—999999`。**

其中最优先调查的三条线路是：

```text
fund.sina.cn/fund/?code=基金代码
stocks.sina.cn/fund/his?code=基金代码&vt=4
stock.finance.sina.com.cn/fundInfo/api/openapi.php/*
```

第一条拿页面和基础信息，第二条调查历史净值，第三条核验是否仍可直接获取结构化概况、分红和净值数据。

[1]: https://fund.sina.cn/fund/?code=000001 "华夏成长混合A(000001)_基金行情_新浪财经_新浪网"
[2]: https://stocks.sina.cn/fund/his?code=519999&vt=4&utm_source=chatgpt.com "历史净值-新浪财经"
[3]: https://ichihedge.wordpress.com/2016/11/19/sina-finance-scraper-extracting-market-data/?utm_source=chatgpt.com "Sina Finance Scraper: Extracting Market Data – ichihedge"
[4]: https://money.finance.sina.com.cn/fund_center/?utm_source=chatgpt.com "基金净值查询|基金数据中心_新浪财经_新浪网"
[5]: https://akshare.akfamily.xyz/data/fund/fund_public.html?utm_source=chatgpt.com "AKShare 公募基金数据"

