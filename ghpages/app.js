/* ══════════════════════════════════════════════════════════════
   基金分析看板 — Complete JavaScript Application Logic
   ══════════════════════════════════════════════════════════════ */

/* ─── State ─────────────────────────────────────────────────── */
const allFunds = [];
const allFundsMap = {};   // code -> fund object
const navCache = {};      // code -> nav records array
const returnCache = {};   // code -> return records array

const compareList = [];   // fund_code strings, max 5
let currentCode = null;
let currentPage = 1;
const PAGE_SIZE = 20;
let sortField = null;
let sortAsc = true;

/* ─── ECharts instances ─────────────────────────────────────── */
let chartTypeDist = null;
let chartCatDist = null;
let chartNav = null;
let chartReturns = null;
let chartCompare = null;

/* ─── DOM refs ───────────────────────────────────────────────── */
const $ = (id) => document.getElementById(id);
const $$ = (sel) => document.querySelectorAll(sel);

/* ─── Helpers ─────────────────────────────────────────────────- */
function numberFormat(n) {
  if (n == null || isNaN(n)) return '—';
  return Number(n).toLocaleString('zh-CN');
}

function pct(v) {
  if (v == null || isNaN(v)) return '—';
  const sign = v >= 0 ? '+' : '';
  return sign + Number(v).toFixed(2) + '%';
}

function categoryLabel(cat) {
  const map = { equity: '股票型', mixed: '混合型', bond: '债券型', money_market: '货币型', unknown: '未知' };
  return map[cat] || cat || '未知';
}

function categoryClass(cat) {
  const valid = ['equity', 'mixed', 'bond', 'money_market'];
  return valid.includes(cat) ? 'tag tag-' + cat : 'tag tag-unknown';
}

// ─── Fetch JSON helper ──────────────────────────────────────────
async function loadJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`HTTP ${r.status}: ${url}`);
  return r.json();
}

/* ══════════════════════════════════════════════════════════════
   ROUTER
   ══════════════════════════════════════════════════════════════ */
function getRoute() {
  const hash = location.hash.replace(/^#/, '') || 'dashboard';
  const parts = hash.split('/');
  return { view: parts[0], param: parts.slice(1).join('/') };
}

function navigate(hash) {
  history.pushState(null, '', '#' + hash);
  handleRoute();
}

function handleRoute() {
  const { view, param } = getRoute();

  // Hide all views
  $$('.view').forEach(v => v.classList.remove('active'));

  // Show target view
  const viewEl = $('view-' + view);
  if (viewEl) viewEl.classList.add('active');

  // Nav active state
  $$('.nav-link[data-view]').forEach(link => link.classList.remove('active'));
  const navLink = document.querySelector(`.nav-link[data-view="${view}"]`);
  if (navLink) navLink.classList.add('active');

  // Detail nav link visibility
  const detailNav = $('nav-detail');
  if (view === 'detail') {
    detailNav.style.display = '';
    detailNav.classList.add('active');
  } else {
    detailNav.style.display = 'none';
  }

  // Route actions
  switch (view) {
    case 'dashboard':
      renderDashboard();
      break;
    case 'browse':
      renderBrowse();
      break;
    case 'detail':
      renderDetail(param);
      break;
    case 'compare':
      renderCompare();
      break;
    default:
      navigate('dashboard');
      break;
  }
}

window.addEventListener('hashchange', handleRoute);
window.addEventListener('popstate', handleRoute);

/* ══════════════════════════════════════════════════════════════
   DASHBOARD
   ══════════════════════════════════════════════════════════════ */
let dashboardRendered = false;

async function renderDashboard() {
  if (dashboardRendered) return;
  dashboardRendered = true;

  try {
    const stats = await loadJSON('data/stats.json');

    // KPI cards
    $('view-dashboard').querySelectorAll('[data-key]').forEach(el => {
      const key = el.dataset.key;
      const val = stats[key];
      if (val != null) el.textContent = numberFormat(val);
    });

    // Date range info
    ['nav', 'return'].forEach(prefix => {
      const keyStart = prefix + '_date_range';
      const range = stats[keyStart];
      if (range) {
        const el = document.querySelector(`[data-key-start="${keyStart}.min"]`);
        if (el) el.textContent = (range.min || '—') + ' 至 ' + (range.max || '—');
      }
    });

    // Pie chart: fund type distribution
    const typeData = Object.entries(stats.by_type || {}).map(([name, value]) => ({ name, value }));
    chartTypeDist = echarts.init($('chart-type'));
    chartTypeDist.setOption({
      tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
      color: ['#3b82f6', '#f59e0b', '#22c55e', '#8b5cf6', '#6b7280'],
      series: [{
        type: 'pie',
        radius: ['40%', '65%'],
        label: { formatter: '{b}\n{d}%' },
        data: typeData
      }]
    });

    // Bar chart: fund category distribution
    const catMap = stats.by_category || {};
    const catNames = ['equity', 'mixed', 'bond', 'money_market', 'unknown'];
    const catLabels = catNames.map(categoryLabel);
    const catValues = catNames.map(c => catMap[c] || 0);

    chartCatDist = echarts.init($('chart-category'));
    chartCatDist.setOption({
      tooltip: { trigger: 'axis' },
      grid: { left: 60, right: 20, top: 20, bottom: 40 },
      xAxis: { type: 'category', data: catLabels, axisLabel: { rotate: 0 } },
      yAxis: { type: 'value', minInterval: 1 },
      color: ['#3b82f6'],
      series: [{
        type: 'bar',
        barWidth: '50%',
        data: catValues,
        itemStyle: {
          color: function (p) {
            const colors = { equity: '#3b82f6', mixed: '#f59e0b', bond: '#22c55e', money_market: '#8b5cf6', unknown: '#6b7280' };
            return colors[catNames[p.dataIndex]] || '#6b7280';
          },
          borderRadius: [4, 4, 0, 0]
        }
      }]
    });

  } catch (e) {
    $('view-dashboard').querySelector('.page-title').insertAdjacentHTML('afterend',
      '<div class="error-message">加载统计数据失败: ' + e.message + '</div>');
  }
}

/* ══════════════════════════════════════════════════════════════
   BROWSE
   ══════════════════════════════════════════════════════════════ */
let browseLoaded = false;
let browseSearchTerm = '';
let browseFilterCat = '';
let browseFilterType = '';

async function loadBrowseData() {
  if (browseLoaded) return;
  browseLoaded = true;
  const data = await loadJSON('data/funds.json');
  data.forEach(f => {
    allFunds.push(f);
    allFundsMap[f.fund_code] = f;
  });

  // Populate filter dropdowns
  const cats = new Set();
  const types = new Set();
  data.forEach(f => {
    if (f.category) cats.add(f.category);
    if (f.fund_type) types.add(f.fund_type);
  });

  const catSelect = $('filter-category');
  cats.forEach(c => {
    if (!catSelect.querySelector(`[value="${c}"]`)) {
      const opt = document.createElement('option');
      opt.value = c;
      opt.textContent = categoryLabel(c);
      catSelect.appendChild(opt);
    }
  });

  const typeSelect = $('filter-type');
  types.forEach(t => {
    if (!typeSelect.querySelector(`[value="${t}"]`)) {
      const opt = document.createElement('option');
      opt.value = t;
      opt.textContent = t;
      typeSelect.appendChild(opt);
    }
  });
}

function getFilteredFunds() {
  let list = allFunds;
  if (browseSearchTerm) {
    const q = browseSearchTerm.toLowerCase();
    list = list.filter(f =>
      f.fund_code.toLowerCase().includes(q) ||
      (f.fund_name && f.fund_name.toLowerCase().includes(q))
    );
  }
  if (browseFilterCat) {
    list = list.filter(f => f.category === browseFilterCat);
  }
  if (browseFilterType) {
    list = list.filter(f => f.fund_type === browseFilterType);
  }
  return list;
}

function getSortedFunds(list) {
  if (!sortField) return list;
  const sorted = [...list];
  sorted.sort((a, b) => {
    let va = a[sortField] || '';
    let vb = b[sortField] || '';
    if (sortField === 'fund_code') {
      // Code as string comparison
      return sortAsc ? va.localeCompare(vb) : vb.localeCompare(va);
    }
    // String comparison for text fields
    const cmp = String(va).localeCompare(String(vb), 'zh-CN');
    return sortAsc ? cmp : -cmp;
  });
  return sorted;
}

function renderBrowseTable(funds) {
  const tbody = $('fund-tbody');
  const totalPages = Math.max(1, Math.ceil(funds.length / PAGE_SIZE));
  if (currentPage > totalPages) currentPage = totalPages;

  const start = (currentPage - 1) * PAGE_SIZE;
  const page = funds.slice(start, start + PAGE_SIZE);

  if (page.length === 0) {
    tbody.innerHTML = '<tr><td colspan="6" class="loading-cell">没有找到匹配的基金</td></tr>';
  } else {
    tbody.innerHTML = page.map(f => {
      const catClass = categoryClass(f.category);
      return `<tr class="fund-row" data-code="${f.fund_code}">
        <td><span class="fund-code">${f.fund_code}</span></td>
        <td><span class="fund-name" title="${escHtml(f.fund_name || '')}">${escHtml(f.fund_name || '—')}</span></td>
        <td>${escHtml(f.fund_type || '—')}</td>
        <td><span class="${catClass}">${categoryLabel(f.category)}</span></td>
        <td>${escHtml(f.risk_level || '—')}</td>
        <td>${escHtml(f.mgmt_company || '—')}</td>
      </tr>`;
    }).join('');
  }

  // Clickable rows
  tbody.querySelectorAll('.fund-row').forEach(row => {
    row.addEventListener('click', () => {
      navigate('detail/' + row.dataset.code);
    });
  });

  // Pagination
  $('page-info').textContent = `第 ${currentPage} / ${totalPages} 页`;
  $('page-prev').disabled = currentPage <= 1;
  $('page-next').disabled = currentPage >= totalPages;

  const countEl = $('browse-count');
  if (countEl) countEl.textContent = `共 ${funds.length} 只基金`;
}

function handleSortClick(e) {
  const th = e.currentTarget;
  const field = th.dataset.sort;
  if (!field) return;

  // Remove sort classes from other headers
  $$('.sortable').forEach(h => {
    if (h !== th) { h.classList.remove('asc', 'desc'); }
  });

  if (sortField === field) {
    sortAsc = !sortAsc;
  } else {
    sortField = field;
    sortAsc = true;
  }
  th.classList.remove('asc', 'desc');
  th.classList.add(sortAsc ? 'asc' : 'desc');
  currentPage = 1;
  const filtered = getFilteredFunds();
  const sorted = getSortedFunds(filtered);
  renderBrowseTable(sorted);
}

function renderBrowse() {
  const filtered = getFilteredFunds();
  const sorted = getSortedFunds(filtered);
  renderBrowseTable(sorted);
}

async function initBrowse() {
  await loadBrowseData();

  // Search input
  $('fund-search').addEventListener('input', () => {
    browseSearchTerm = $('fund-search').value;
    currentPage = 1;
    const filtered = getFilteredFunds();
    const sorted = getSortedFunds(filtered);
    renderBrowseTable(sorted);
  });

  // Category filter
  $('filter-category').addEventListener('change', () => {
    browseFilterCat = $('filter-category').value;
    currentPage = 1;
    const filtered = getFilteredFunds();
    const sorted = getSortedFunds(filtered);
    renderBrowseTable(sorted);
  });

  // Type filter
  $('filter-type').addEventListener('change', () => {
    browseFilterType = $('filter-type').value;
    currentPage = 1;
    const filtered = getFilteredFunds();
    const sorted = getSortedFunds(filtered);
    renderBrowseTable(sorted);
  });

  // Sortable headers
  $$('.sortable').forEach(th => {
    th.addEventListener('click', handleSortClick);
  });

  // Pagination buttons
  $('page-prev').addEventListener('click', () => {
    if (currentPage > 1) { currentPage--; renderBrowse(); }
  });
  $('page-next').addEventListener('click', () => {
    const filtered = getFilteredFunds();
    const totalPages = Math.ceil(filtered.length / PAGE_SIZE);
    if (currentPage < totalPages) { currentPage++; renderBrowse(); }
  });
}

function escHtml(s) {
  if (s == null) return '';
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

/* ══════════════════════════════════════════════════════════════
   DETAIL
   ══════════════════════════════════════════════════════════════ */
async function renderDetail(code) {
  if (!code) { navigate('browse'); return; }
  currentCode = code;
  const fund = allFundsMap[code];
  if (!fund) {
    $('detail-title').textContent = '未找到基金: ' + code;
    return;
  }

  // Header
  $('detail-title').textContent = fund.fund_name || '—';
  $('detail-code').textContent = fund.fund_code;

  // Compare button
  const btn = $('btn-compare-add');
  const isInCompare = compareList.includes(code);
  btn.textContent = isInCompare ? '✓ 已加入对比' : '+ 加入对比';
  btn.classList.toggle('btn-accent', !isInCompare);
  btn.classList.toggle('btn-primary', isInCompare);
  btn.onclick = () => {
    if (compareList.includes(code)) {
      const idx = compareList.indexOf(code);
      compareList.splice(idx, 1);
      btn.textContent = '+ 加入对比';
      btn.classList.remove('btn-primary');
      btn.classList.add('btn-accent');
    } else {
      if (compareList.length >= 5) {
        alert('最多对比5只基金');
        return;
      }
      compareList.push(code);
      btn.textContent = '✓ 已加入对比';
      btn.classList.remove('btn-accent');
      btn.classList.add('btn-primary');
    }
  };

  // Meta grid
  const fields = ['fund_type', 'risk_level', 'nav_type', 'mgmt_company', 'category', 'status'];
  fields.forEach(f => {
    const el = $('detail-meta').querySelector(`[data-field="${f}"]`);
    if (el) {
      let val = fund[f];
      if (f === 'category') val = categoryLabel(val);
      else if (f === 'nav_type') {
        const map = { unit: '单位净值', money_market: '万份收益', bond: '债券' };
        val = map[val] || val || '—';
      }
      el.textContent = val || '—';
    }
  });

  // NAV chart
  renderNavChart(code);

  // Returns chart
  renderReturnChart(code);
}

async function renderNavChart(code) {
  const dom = $('chart-nav');
  if (!chartNav) {
    chartNav = echarts.init(dom);
  }

  try {
    let records;
    if (navCache[code]) {
      records = navCache[code];
    } else {
      const data = await loadJSON('data/nav/' + code + '.json');
      records = data.records;
      navCache[code] = records;
    }

    if (!records || records.length === 0) {
      dom.innerHTML = '<div class="empty-state">暂无净值数据</div>';
      chartNav.clear();
      return;
    }
    // Remove empty-state if previously set
    dom.querySelector('.empty-state')?.remove();

    const dates = records.map(r => r.nav_date);

    if (records[0].nav_type === 'money_market') {
      // Bar + line dual Y axis for money market
      chartNav.setOption({
        tooltip: { trigger: 'axis' },
        legend: { data: ['每万份收益 (元)', '七日年化收益率 (%)'] },
        grid: { left: 60, right: 60, top: 40, bottom: 40 },
        xAxis: { type: 'category', data: dates, axisLabel: { rotate: 30, fontSize: 11 } },
        yAxis: [
          { type: 'value', name: '每万份收益 (元)', minInterval: 0.01 },
          { type: 'value', name: '七日年化 (%)', minInterval: 0.01 }
        ],
        series: [
          {
            name: '每万份收益 (元)',
            type: 'bar',
            data: records.map(r => r.income_per_10k),
            itemStyle: { color: '#3b82f6', borderRadius: [2, 2, 0, 0] }
          },
          {
            name: '七日年化收益率 (%)',
            type: 'line',
            yAxisIndex: 1,
            data: records.map(r => r.annualized_7d),
            smooth: true,
            lineStyle: { width: 2, color: '#f59e0b' },
            itemStyle: { color: '#f59e0b' }
          }
        ]
      });
    } else {
      // Dual line chart: unit_nav + accumulated_nav
      chartNav.setOption({
        tooltip: {
          trigger: 'axis',
          valueFormatter: (v) => v != null ? v.toFixed(4) : '—'
        },
        legend: { data: ['单位净值', '累计净值'] },
        grid: { left: 60, right: 20, top: 40, bottom: 50 },
        xAxis: { type: 'category', data: dates, axisLabel: { rotate: 30, fontSize: 11 } },
        yAxis: { type: 'value', min: 'dataMin', scale: true },
        dataZoom: [{ type: 'inside', start: 0, end: 100 }, { type: 'slider', start: 0, end: 100 }],
        color: ['#3b82f6', '#f59e0b'],
        series: [
          {
            name: '单位净值',
            type: 'line',
            data: records.map(r => r.unit_nav),
            smooth: true,
            symbol: 'none',
            areaStyle: { color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: 'rgba(59,130,246,0.3)' }, { offset: 1, color: 'rgba(59,130,246,0.02)' }] } }
          },
          {
            name: '累计净值',
            type: 'line',
            data: records.map(r => r.accumulated_nav),
            smooth: true,
            symbol: 'none'
          }
        ]
      });
    }
  } catch (e) {
    dom.innerHTML = '<div class="error-message">加载净值数据失败: ' + e.message + '</div>';
  }
}

async function renderReturnChart(code) {
  const dom = $('chart-returns');
  if (!chartReturns) {
    chartReturns = echarts.init(dom);
  }

  try {
    let records;
    if (returnCache[code]) {
      records = returnCache[code];
    } else {
      const data = await loadJSON('data/returns/' + code + '.json');
      records = data.records;
      returnCache[code] = records;
    }

    if (!records || records.length === 0) {
      dom.innerHTML = '<div class="empty-state">暂无收益率数据</div>';
      chartReturns.clear();
      return;
    }
    dom.querySelector('.empty-state')?.remove();

    const dates = records.map(r => r.nav_date);
    const values = records.map(r => r.return_pct);

    chartReturns.setOption({
      tooltip: {
        trigger: 'axis',
        valueFormatter: (v) => v != null ? v.toFixed(2) + '%' : '—'
      },
      grid: { left: 60, right: 20, top: 20, bottom: 50 },
      xAxis: { type: 'category', data: dates, axisLabel: { rotate: 30, fontSize: 11 } },
      yAxis: { type: 'value', axisLabel: { formatter: '{value}%' } },
      dataZoom: [{ type: 'inside', start: 0, end: 100 }, { type: 'slider', start: 0, end: 100 }],
      series: [{
        type: 'bar',
        data: values.map(v => ({
          value: v,
          itemStyle: { color: v >= 0 ? '#22c55e' : '#ef4444', borderRadius: [2, 2, 0, 0] }
        })),
        barWidth: '60%'
      }]
    });
  } catch (e) {
    dom.innerHTML = '<div class="error-message">加载收益率数据失败: ' + e.message + '</div>';
  }
}

/* ══════════════════════════════════════════════════════════════
   COMPARE
   ══════════════════════════════════════════════════════════════ */
let compareSearchTimeout = null;

function renderCompare() {
  renderCompareTags();

  if (compareList.length < 2) {
    $('compare-empty').style.display = '';
    $('chart-compare').style.display = 'none';
    const tableContainer = $('compare-table');
    tableContainer.innerHTML = '<div class="empty-state">请添加两只或以上基金进行对比</div>';
  } else {
    $('compare-empty').style.display = 'none';
    $('chart-compare').style.display = '';
    renderCompareChart();
    renderCompareTable();
  }
}

function renderCompareTags() {
  const container = $('compare-tags');
  if (compareList.length === 0) {
    container.innerHTML = '<span class="empty-tags">点击上方搜索添加基金进行对比</span>';
    return;
  }
  container.innerHTML = compareList.map(code => {
    const f = allFundsMap[code];
    const name = f ? f.fund_name : code;
    return `<span class="compare-tag">${escHtml(name)} (${code})
      <button class="compare-tag-remove" data-code="${code}">&times;</button>
    </span>`;
  }).join('');

  container.querySelectorAll('.compare-tag-remove').forEach(btn => {
    btn.addEventListener('click', () => {
      const code = btn.dataset.code;
      const idx = compareList.indexOf(code);
      if (idx > -1) compareList.splice(idx, 1);
      renderCompare();
    });
  });
}

async function renderCompareChart() {
  const dom = $('chart-compare');
  dom.style.display = '';

  if (!chartCompare) {
    chartCompare = echarts.init(dom);
  }

  const compareColors = ['#3b82f6', '#ef4444', '#22c55e', '#f59e0b', '#8b5cf6'];
  const series = [];
  const allDates = new Set();

  // Collect dates
  const fundNavData = [];
  for (const code of compareList) {
    const f = allFundsMap[code];
    let records;
    if (returnCache[code]) {
      records = returnCache[code];
    } else {
      try {
        const data = await loadJSON('data/returns/' + code + '.json');
        records = data.records;
        returnCache[code] = records;
      } catch {
        records = [];
      }
    }
    const map = {};
    (records || []).forEach(r => {
      map[r.nav_date] = r.return_pct;
      allDates.add(r.nav_date);
    });
    fundNavData.push({ code, name: f ? f.fund_name : code, map });
  }

  const sortedDates = Array.from(allDates).sort();
  const idxMap = {};
  sortedDates.forEach((d, i) => { idxMap[d] = i; });

  fundNavData.forEach((fnd, idx) => {
    const values = sortedDates.map(d => {
      const v = fnd.map[d];
      return v != null ? v : null;
    });
    series.push({
      name: fnd.name,
      type: 'line',
      data: values,
      smooth: true,
      symbol: 'none',
      lineStyle: { width: 2, color: compareColors[idx % compareColors.length] },
      itemStyle: { color: compareColors[idx % compareColors.length] }
    });
  });

  chartCompare.setOption({
    tooltip: {
      trigger: 'axis',
      valueFormatter: (v) => v != null ? v.toFixed(2) + '%' : '—'
    },
    legend: { data: fundNavData.map(d => d.name), top: 0 },
    grid: { left: 60, right: 20, top: 40, bottom: 40 },
    xAxis: { type: 'category', data: sortedDates, axisLabel: { rotate: 30, fontSize: 11 } },
    yAxis: { type: 'value', axisLabel: { formatter: '{value}%' } },
    color: compareColors,
    series: series
  });
}

async function renderCompareTable() {
  const container = $('compare-table');

  const metrics = [
    { key: 'latest_nav', label: '最新净值' },
    { key: 'latest_acc_nav', label: '最新累计净值' },
    { key: 'nav_count', label: '净值记录数' },
    { key: 'latest_return', label: '最新日收益率' },
    { key: 'avg_return', label: '平均日收益率' },
    { key: 'max_return', label: '最高日收益率' },
    { key: 'min_return', label: '最低日收益率' },
    { key: 'volatility', label: '收益率波动率' }
  ];

  const fundData = [];
  for (const code of compareList) {
    const f = allFundsMap[code];

    // NAV data
    let navRecords;
    if (navCache[code]) {
      navRecords = navCache[code];
    } else {
      try {
        const d = await loadJSON('data/nav/' + code + '.json');
        navRecords = d.records;
        navCache[code] = navRecords;
      } catch { navRecords = []; }
    }

    // Return data
    let retRecords;
    if (returnCache[code]) {
      retRecords = returnCache[code];
    } else {
      try {
        const d = await loadJSON('data/returns/' + code + '.json');
        retRecords = d.records;
        returnCache[code] = retRecords;
      } catch { retRecords = []; }
    }

    // Latest NAV values (last record with unit_nav)
    let latestNav = null, latestAccNav = null, navCount = 0;
    if (navRecords && navRecords.length > 0) {
      navCount = navRecords.length;
      const last = navRecords[navRecords.length - 1];
      if (last.nav_type !== 'money_market') {
        latestNav = last.unit_nav;
        latestAccNav = last.accumulated_nav;
      } else {
        latestNav = last.income_per_10k;
      }
    }

    // Return stats
    let latestRet = null, avgRet = null, maxRet = null, minRet = null, volatility = null;
    if (retRecords && retRecords.length > 0) {
      const vals = retRecords.map(r => r.return_pct).filter(v => v != null);
      if (vals.length > 0) {
        latestRet = vals[vals.length - 1];
        avgRet = vals.reduce((a, b) => a + b, 0) / vals.length;
        maxRet = Math.max(...vals);
        minRet = Math.min(...vals);
        const mean = avgRet;
        const variance = vals.reduce((sum, v) => sum + (v - mean) ** 2, 0) / vals.length;
        volatility = Math.sqrt(variance);
      }
    }

    fundData.push({
      code,
      name: f ? f.fund_name : code,
      metrics: {
        latest_nav: latestNav,
        latest_acc_nav: latestAccNav,
        nav_count: navCount,
        latest_return: latestRet,
        avg_return: avgRet,
        max_return: maxRet,
        min_return: minRet,
        volatility: volatility
      }
    });
  }

  let html = '<table><thead><tr><th>指标</th>';
  fundData.forEach(fd => {
    html += `<th>${escHtml(fd.name)}<br><span style="font-weight:400;font-size:0.78rem">${fd.code}</span></th>`;
  });
  html += '</tr></thead><tbody>';

  metrics.forEach(m => {
    html += `<tr><td>${m.label}</td>`;
    fundData.forEach(fd => {
      const v = fd.metrics[m.key];
      let display;
      let cls = '';
      if (v == null) {
        display = '—';
      } else if (m.key === 'latest_nav' || m.key === 'latest_acc_nav') {
        display = Number(v).toFixed(4);
      } else if (m.key === 'nav_count') {
        display = numberFormat(v);
      } else if (m.key === 'latest_return' || m.key === 'avg_return') {
        display = pct(v);
        cls = v >= 0 ? 'text-positive' : 'text-negative';
      } else if (m.key === 'max_return') {
        display = pct(v);
        cls = 'text-positive';
      } else if (m.key === 'min_return') {
        display = pct(v);
        cls = 'text-negative';
      } else if (m.key === 'volatility') {
        display = pct(v);
      } else {
        display = v;
      }
      html += `<td class="${cls}">${display}</td>`;
    });
    html += '</tr>';
  });

  html += '</tbody></table>';
  container.innerHTML = html;
}

// ─── Compare search ─────────────────────────────────────────────
function initCompareSearch() {
  const input = $('compare-search');
  const suggestions = $('compare-suggestions');

  input.addEventListener('input', () => {
    clearTimeout(compareSearchTimeout);
    const q = input.value.trim().toLowerCase();
    if (!q) {
      suggestions.classList.remove('active');
      suggestions.innerHTML = '';
      return;
    }

    compareSearchTimeout = setTimeout(() => {
      const results = allFunds
        .filter(f =>
          !compareList.includes(f.fund_code) &&
          (f.fund_code.toLowerCase().includes(q) ||
            (f.fund_name && f.fund_name.toLowerCase().includes(q)))
        )
        .slice(0, 8);

      if (results.length === 0) {
        suggestions.classList.remove('active');
        suggestions.innerHTML = '';
        return;
      }

      suggestions.innerHTML = results.map(f =>
        `<div class="suggestion-item" data-code="${f.fund_code}">
          <span class="sug-code">${f.fund_code}</span>
          <span class="sug-name">${escHtml(f.fund_name || '')}</span>
        </div>`
      ).join('');
      suggestions.classList.add('active');

      suggestions.querySelectorAll('.suggestion-item').forEach(item => {
        item.addEventListener('click', () => {
          const code = item.dataset.code;
          if (compareList.length >= 5) {
            alert('最多对比5只基金');
            return;
          }
          if (!compareList.includes(code)) {
            compareList.push(code);
          }
          suggestions.classList.remove('active');
          suggestions.innerHTML = '';
          input.value = '';
          renderCompare();
        });
      });
    }, 200);
  });

  // Close suggestions on outside click
  document.addEventListener('click', (e) => {
    if (!e.target.closest('.compare-search-wrap')) {
      suggestions.classList.remove('active');
    }
  });
}

/* ══════════════════════════════════════════════════════════════
   RESIZE HANDLER
   ══════════════════════════════════════════════════════════════ */
let resizeTimer;
window.addEventListener('resize', () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => {
    [chartTypeDist, chartCatDist, chartNav, chartReturns, chartCompare].forEach(c => {
      if (c) c.resize();
    });
  }, 200);
});

/* ══════════════════════════════════════════════════════════════
   INIT
   ══════════════════════════════════════════════════════════════ */
async function init() {
  // Load browse data first (populates allFunds/allFundsMap and filters)
  await initBrowse();

  // Init compare search
  initCompareSearch();

  // Handle initial route
  handleRoute();
}

document.addEventListener('DOMContentLoaded', init);
