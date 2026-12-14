/* ============================================================
 * 半导体情报站 - 交互看板 app.js
 * 页面：#/ 总览 · #/news 新闻 · #/prices 价格走势
 * ============================================================ */

// ===== 已校验的分类色板（dataviz 校验通过：暗色表面 #0f1629）=====
const SERIES_COLORS = ['#3987e5', '#d95926', '#199e70', '#c98500', '#d55181', '#008300', '#9085e9', '#e66767'];

// ===== 全局状态 =====
let storageHistoryData = null;
let passiveHistoryData = null;
let newsHistoryData = null;
let analysisData = null;
let metricsData = null;        // 统一指标层（全站数字唯一口径）
let opportunitiesData = null;  // 机会池
let chartInstances = [];
let RANGE_DAYS = 0;          // 0 = 全部
let currentNewsQuad = 'all'; // 新闻四象限筛选
let currentPricePane = 'storage';

function destroyCharts() {
    chartInstances.forEach(c => { try { c.destroy(); } catch (e) {} });
    chartInstances = [];
}

function sliceDates(dates) {
    if (!RANGE_DAYS) return dates;
    const cutoff = new Date(Date.now() - RANGE_DAYS * 86400000);
    const kept = dates.filter(d => new Date(d) >= cutoff);
    return kept.length >= 2 ? kept : dates;
}

// ===== 路由（hash）=====
function route() {
    const path = (location.hash || '#/').replace(/^#/, '') || '/';
    let page = 'home';
    if (path.startsWith('/news')) page = 'news';
    else if (path.startsWith('/prices')) page = 'prices';
    else if (path.startsWith('/pools')) page = 'pools';

    document.querySelectorAll('.page-section').forEach(s => {
        s.style.display = s.dataset.page === page ? 'block' : 'none';
    });
    document.querySelectorAll('.nav-btn').forEach(b => {
        const r = b.dataset.route || '/';
        b.classList.toggle('active', (page === 'home' && r === '/') || ('/' + page === r));
    });

    if (page === 'prices') {
        const sub = path.split('/')[2] || currentPricePane || 'storage';
        applyPricePane(sub, false);
    }
    window.scrollTo({ top: 0 });
}

function applyPricePane(pane, pushHash = true) {
    currentPricePane = pane;
    document.querySelectorAll('#priceSubnav .subnav-btn').forEach(b => {
        b.classList.toggle('active', b.dataset.pane === pane);
    });
    document.querySelectorAll('.page-section[data-page="prices"] [data-pane]:not(.subnav-btn)').forEach(el => {
        el.style.display = (el.dataset.pane === pane) ? '' : 'none';
    });
    if (pushHash) location.hash = '#/prices/' + pane;
}

// ===== 存储价格图表 =====
const STORAGE_CATS = [
    { canvas: 'dramChart', type: 'line', cat: 'dram',
      products: ['DDR5 16Gb Major', 'DDR5 24Gb Major', 'DDR4 8Gb 3200', 'DDR4 16Gb 3200', 'DDR5 16Gb eTT'] },
    { canvas: 'rdimmChart', type: 'bar', cat: 'rdimm',
      products: ['DDR5 RDIMM 32GB', 'DDR5 RDIMM 64GB', 'DDR5 RDIMM 96GB'] },
    { canvas: 'lpddrChart', type: 'line', cat: 'lpddr',
      products: ['LPDDR5X 128Gb', 'LPDDR5X 96Gb', 'LPDDR5X 64Gb'] },
    { canvas: 'essdChart', type: 'line', cat: 'enterprise_ssd',
      products: ['PCIe4.0 2TB', 'PCIe4.0 1TB', 'PCIe3.0 1TB', 'PCIe4.0 512GB', 'PCIe3.0 512GB', 'PCIe3.0 256GB'] },
    { canvas: 'cssdChart', type: 'line', cat: 'consumer_ssd',
      products: ['PCIe4.0 2TB', 'PCIe4.0 1TB', 'PCIe3.0 1TB', 'PCIe4.0 512GB', 'PCIe3.0 512GB', 'PCIe3.0 256GB'] },
    { canvas: 'nandChart', type: 'line', cat: 'nand_wafer',
      products: ['1Tb TLC', '1Tb QLC', '512Gb TLC', '256Gb TLC'] },
];

async function loadStorageHistory() {
    try {
        const resp = await fetch('_storage_history.json?' + Date.now());
        if (resp.ok) storageHistoryData = await resp.json();
    } catch (e) { console.log('storage history load failed:', e); }
}

function renderStorageCharts() {
    if (!storageHistoryData) return;
    const allDates = Object.keys(storageHistoryData).sort();
    const dates = sliceDates(allDates);
    const labels = dates.map(d => d.substring(5));
    for (const cfg of STORAGE_CATS) {
        renderStorageChart(cfg.canvas, cfg.type, dates, labels, storageHistoryData, cfg.cat, cfg.products);
    }
}

function renderStorageChart(canvasId, chartType, dates, labels, allData, category, productOrder) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;

    const allPrices = [];
    const datasets = [];
    let ci = 0;

    for (const product of productOrder) {
        const priceData = [];
        for (const date of dates) {
            const val = (allData[date] || {})[category]?.[product];
            priceData.push(val ?? null);
            if (val != null) allPrices.push(val);
        }
        if (priceData.every(v => v == null)) continue;

        const color = SERIES_COLORS[ci % SERIES_COLORS.length];
        const ds = {
            label: product,
            data: priceData,
            borderColor: color,
            tension: 0.35,
            pointRadius: 3,
            pointHoverRadius: 6,
            pointHitRadius: 24,
            borderWidth: 2
        };
        if (chartType === 'line') {
            ds.backgroundColor = color + '1a';
            ds.fill = false;
        } else {
            ds.backgroundColor = color + '99';
            ds.borderRadius = 4;
        }
        datasets.push(ds);
        ci++;
    }
    if (!datasets.length) return;

    const maxP = allPrices.length ? Math.max(...allPrices) : 100;
    const dec = maxP >= 100 ? 0 : maxP >= 10 ? 1 : 2;

    const chart = new Chart(canvas, {
        type: chartType,
        data: { labels, datasets },
        options: {
            responsive: true, maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: {
                legend: {
                    position: 'top',
                    labels: { boxWidth: 10, padding: 6, font: { size: 10 }, usePointStyle: true }
                },
                tooltip: {
                    backgroundColor: 'rgba(15,22,41,0.95)', titleColor: '#e2e8f0', bodyColor: '#94a3b8',
                    borderColor: '#334155', borderWidth: 1, padding: 10, cornerRadius: 8,
                    callbacks: {
                        label: function(ctx) {
                            const v = ctx.parsed.y;
                            if (v == null) return ctx.dataset.label + ': —';
                            let txt = ctx.dataset.label + ': $' + v.toFixed(dec);
                            const idx = ctx.dataIndex;
                            if (idx > 0) {
                                const prev = ctx.dataset.data[idx - 1];
                                if (prev != null && prev > 0) {
                                    const pct = (v - prev) / prev * 100;
                                    if (Math.abs(pct) >= 0.01) {
                                        txt += ` (${pct >= 0 ? '+' : ''}${pct.toFixed(1)}%)`;
                                    }
                                }
                            }
                            return txt;
                        }
                    }
                }
            },
            scales: {
                y: {
                    grid: { color: 'rgba(255,255,255,0.03)' },
                    ticks: { callback: function(v) { return '$' + (maxP >= 100 ? v.toFixed(0) : v.toFixed(dec)); } }
                },
                x: { grid: { display: false } }
            }
        }
    });
    chartInstances.push(chart);
}

// ===== 阻容感图表（时间范围感知）=====
function renderPassiveCharts() {
    if (!passiveHistoryData) return;
    for (const [catName, catData] of Object.entries(passiveHistoryData.categories || {})) {
        if (catName === 'PCB') continue;
        const canvas = document.getElementById('passiveChart_' + catName);
        if (!canvas) continue;
        const items = catData.items || {};
        const allDates = new Set();
        for (const item of Object.values(items)) {
            for (const brand of Object.values(item.brands || {})) {
                for (const h of (brand.history || [])) allDates.add(h.date);
            }
        }
        const dates = sliceDates([...allDates].sort());
        if (dates.length < 2) continue;
        const labels = dates.map(d => d.substring(5));
        const datasets = [];
        let ci = 0;
        for (const [itemName, itemData] of Object.entries(items)) {
            for (const [brandName, brandData] of Object.entries(itemData.brands || {})) {
                if (!(brandData.history || []).length) continue;
                const priceMap = {};
                for (const h of brandData.history) priceMap[h.date] = h.price;
                const shortItem = itemName.length > 10 ? itemName.substring(0, 10) + '…' : itemName;
                const borderColor = SERIES_COLORS[ci % SERIES_COLORS.length];
                datasets.push({
                    label: shortItem + ' · ' + brandName,
                    data: dates.map(d => priceMap[d] ?? null),
                    borderColor,
                    backgroundColor: borderColor + '1a',
                    fill: false, tension: 0.35, pointRadius: 3, pointHoverRadius: 6,
                    pointHitRadius: 24, borderWidth: 2
                });
                ci++;
            }
        }
        if (!datasets.length) continue;
        const allPrices = datasets.flatMap(ds => ds.data.filter(v => v != null));
        const maxPrice = Math.max(...allPrices);
        const decimals = maxPrice >= 100 ? 0 : maxPrice >= 1 ? 2 : maxPrice >= 0.01 ? 4 : 6;
        const chart = new Chart(canvas, {
            type: 'line',
            data: { labels, datasets },
            options: {
                responsive: true, maintainAspectRatio: false,
                interaction: { mode: 'index', intersect: false },
                plugins: {
                    legend: { position: 'top', labels: { boxWidth: 10, padding: 6, font: { size: 10 }, usePointStyle: true } },
                    tooltip: {
                        backgroundColor: 'rgba(15,22,41,0.95)', titleColor: '#e2e8f0', bodyColor: '#94a3b8',
                        borderColor: '#334155', borderWidth: 1, padding: 10, cornerRadius: 8,
                        callbacks: {
                            label: function(ctx) {
                                const v = ctx.parsed.y;
                                if (v == null) return ctx.dataset.label + ': —';
                                return ctx.dataset.label + ': ¥' + v.toFixed(decimals);
                            }
                        }
                    }
                },
                scales: {
                    y: {
                        grid: { color: 'rgba(255,255,255,0.03)' },
                        ticks: { callback: function(v) { return '¥' + (maxPrice >= 100 ? v.toFixed(0) : v.toFixed(decimals)); } }
                    },
                    x: { grid: { display: false } }
                }
            }
        });
        chartInstances.push(chart);
    }
}

// ===== 涨跌排行 / 价格速览 =====
function collectSeries() {
    // 返回 [{name, group, dates:[{date,price}]}]  （group: 存储子类 / 阻容感类目）
    const out = [];
    if (storageHistoryData) {
        const allDates = Object.keys(storageHistoryData).sort();
        for (const cfg of STORAGE_CATS) {
            for (const product of cfg.products) {
                const pts = [];
                for (const d of allDates) {
                    const v = (storageHistoryData[d] || {})[cfg.cat]?.[product];
                    if (v != null) pts.push({ date: d, price: v });
                }
                if (pts.length >= 2) out.push({ name: product, group: cfg.cat, unit: '$', pts });
            }
        }
    }
    if (passiveHistoryData) {
        for (const [catName, catData] of Object.entries(passiveHistoryData.categories || {})) {
            for (const [itemName, itemData] of Object.entries(catData.items || {})) {
                for (const [brandName, brandData] of Object.entries(itemData.brands || {})) {
                    const hist = brandData.history || [];
                    if (hist.length >= 2) {
                        out.push({
                            name: itemName + ' · ' + brandName,
                            group: catName,
                            unit: '¥',
                            pts: hist.map(h => ({ date: h.date, price: h.price }))
                        });
                    }
                }
            }
        }
    }
    return out;
}

function seriesChange(pts) {
    // 用所选范围内的首尾两点计算涨跌幅
    const dates = pts.map(p => p.date);
    const sliced = sliceDates(dates);
    const inRange = pts.filter(p => sliced.includes(p.date));
    const use = inRange.length >= 2 ? inRange : pts;
    const first = use[0], last = use[use.length - 1];
    const pct = first.price ? (last.price - first.price) / first.price * 100 : 0;
    return { first, last, pct };
}

const GROUP_LABELS = {
    dram: 'DRAM 现货', rdimm: 'DDR5 服务器', lpddr: 'LPDDR5X',
    enterprise_ssd: '企业级SSD', consumer_ssd: '消费级SSD', nand_wafer: 'NAND Wafer',
};

function renderRank() {
    const box = document.getElementById('rankList');
    if (!box) return;
    const rows = collectSeries().map(s => {
        const ch = seriesChange(s.pts);
        return { ...s, ...ch };
    }).filter(r => r.first && r.last)
      .sort((a, b) => b.pct - a.pct);

    box.innerHTML = '';
    if (!rows.length) {
        box.innerHTML = '<div class="loading">暂无历史数据</div>';
        return;
    }
    rows.slice(0, 20).forEach((r, i) => {
        const up = r.pct > 0.5, down = r.pct < -0.5;
        const cls = up ? 'rank-up' : down ? 'rank-down' : 'rank-flat';
        const arrow = up ? '▲' : down ? '▼' : '—';
        const pctStr = (r.pct >= 0 ? '+' : '') + r.pct.toFixed(1) + '%';
        const fmtP = v => r.unit === '$' ? '$' + v.toFixed(v >= 100 ? 0 : 2) : '¥' + (v >= 100 ? v.toFixed(0) : v.toFixed(4));
        const row = document.createElement('div');
        row.className = 'rank-row';
        const idx = document.createElement('span');
        idx.className = 'rank-idx';
        idx.textContent = String(i + 1);
        const name = document.createElement('span');
        name.className = 'rank-name';
        name.textContent = r.name;
        const group = document.createElement('span');
        group.className = 'rank-group';
        group.textContent = GROUP_LABELS[r.group] || r.group;
        const change = document.createElement('span');
        change.className = 'rank-change ' + cls;
        change.textContent = arrow + ' ' + pctStr;
        const prices = document.createElement('span');
        prices.className = 'rank-prices';
        prices.textContent = fmtP(r.first.price) + ' → ' + fmtP(r.last.price);
        row.append(idx, name, group, prices, change);
        box.appendChild(row);
    });
}

function renderQuickView() {
    const box = document.getElementById('priceQuickView');
    if (!box || !storageHistoryData) return;
    // 六个代表品种：每类一个
    const picks = [
        ['dram', 'DDR5 16Gb Major', 'DRAM'],
        ['rdimm', 'DDR5 RDIMM 32GB', 'DDR5 服务器'],
        ['enterprise_ssd', 'PCIe4.0 1TB', '企业级SSD'],
        ['consumer_ssd', 'PCIe4.0 1TB', '消费级SSD'],
        ['lpddr', 'LPDDR5X 128Gb', 'LPDDR5X'],
        ['nand_wafer', '1Tb TLC', 'NAND Wafer'],
    ];
    const allDates = Object.keys(storageHistoryData).sort();
    if (allDates.length < 2) return;
    box.innerHTML = '';
    for (const [cat, product, label] of picks) {
        const pts = [];
        for (const d of allDates) {
            const v = (storageHistoryData[d] || {})[cat]?.[product];
            if (v != null) pts.push({ date: d, price: v });
        }
        if (pts.length < 2) continue;
        // 速览卡固定看近 30 天变化
        const cutoff = new Date(Date.now() - 30 * 86400000);
        const recent = pts.filter(p => new Date(p.date) >= cutoff);
        const use = recent.length >= 2 ? recent : pts;
        const ch = {
            first: use[0],
            last: use[use.length - 1],
            pct: use[0].price ? (use[use.length - 1].price - use[0].price) / use[0].price * 100 : 0
        };
        const up = ch.pct > 0.5, down = ch.pct < -0.5;
        const cls = up ? 'q-up' : down ? 'q-down' : 'q-flat';
        const card = document.createElement('a');
        card.className = 'quick-card';
        card.href = '#/prices/storage';
        const t = document.createElement('div');
        t.className = 'quick-label';
        t.textContent = label;
        const v = document.createElement('div');
        v.className = 'quick-value';
        v.textContent = (ch.last.price >= 100 ? '$' + ch.last.price.toFixed(0) : '$' + ch.last.price.toFixed(2));
        const c = document.createElement('div');
        c.className = 'quick-change ' + cls;
        c.textContent = (ch.pct >= 0 ? '▲ +' : '▼ ') + ch.pct.toFixed(1) + '%';
        const d = document.createElement('div');
        d.className = 'quick-date';
        d.textContent = ch.last.date;
        card.append(t, v, c, d);
        box.appendChild(card);
    }
}

// ===== 新闻（news_history.json）=====
function fmtTime(d) {
    if (!d) return '';
    try {
        const dt = new Date(d.replace(' ', 'T'));
        if (isNaN(dt)) return d;
        const m = Math.floor((Date.now() - dt) / 60000);
        if (m < 60) return `${Math.max(m, 0)}分钟前`;
        if (m < 1440) return `${Math.floor(m / 60)}小时前`;
        return `${Math.floor(m / 1440)}天前`;
    } catch { return d; }
}

function renderNewsSummary(summary) {
    const box = document.getElementById('newsSummary');
    if (!box) return;
    box.innerHTML = '';
    const cols = [
        ['domestic_industry', '🇨🇳 国内产业'],
        ['international_industry', '🌍 国际产业'],
        ['domestic_finance', '💰 国内金融'],
        ['international_finance', '🏛️ 国际金融'],
    ];
    for (const [key, label] of cols) {
        const col = document.createElement('div');
        col.className = 'summary-col';
        const h = document.createElement('h4');
        h.textContent = label;
        col.appendChild(h);
        const ul = document.createElement('ul');
        const items = summary[key] || [];
        if (!items.length) {
            const li = document.createElement('li');
            li.className = 'summary-empty';
            li.textContent = '暂无';
            ul.appendChild(li);
        } else {
            for (const text of items.slice(0, 5)) {
                const li = document.createElement('li');
                li.textContent = text;
                ul.appendChild(li);
            }
        }
        col.appendChild(ul);
        box.appendChild(col);
    }
}

const QUAD_LABELS = {
    domestic_industry: '国内产业',
    international_industry: '国际产业',
    domestic_finance: '国内金融',
    international_finance: '国际金融',
};

function renderNewsTimeline() {
    const c = document.getElementById('newsContainer');
    if (!c) return;
    const items = (newsHistoryData && newsHistoryData.items) || [];
    const filtered = currentNewsQuad === 'all'
        ? items
        : items.filter(it => `${it.region}_${it.domain}` === currentNewsQuad);

    const countEl = document.getElementById('newsCount');
    if (countEl) countEl.textContent = `${filtered.length} 条`;

    c.innerHTML = '';
    if (!filtered.length) {
        const empty = document.createElement('div');
        empty.className = 'loading';
        empty.textContent = '暂无新闻（等待每日自动抓取）';
        c.appendChild(empty);
        return;
    }

    const list = document.createElement('div');
    list.className = 'news-list';
    for (const n of filtered.slice(0, 120)) {
        const item = document.createElement('a');
        item.className = 'news-item';
        item.href = n.link && n.link !== '#' ? n.link : '#';
        item.target = '_blank';
        item.rel = 'noopener';

        const badge = document.createElement('span');
        badge.className = 'news-quad q-' + (n.domain === 'finance' ? 'fin' : 'ind')
            + ' ' + (n.region === 'domestic' ? 'q-dom' : 'q-intl');
        badge.textContent = QUAD_LABELS[`${n.region}_${n.domain}`] || '';

        const main = document.createElement('div');
        main.className = 'news-item-main';
        const title = document.createElement('div');
        title.className = 'news-item-title';
        title.textContent = n.title_zh || n.title || '';
        const desc = document.createElement('div');
        desc.className = 'news-item-desc';
        desc.textContent = n.desc_zh || n.desc || '';
        // 英文原文标题在中文标题下小字保留
        if (n.title_zh && n.title && n.title_zh !== n.title) {
            const orig = document.createElement('div');
            orig.className = 'news-item-desc';
            orig.style.cssText = 'font-size:10px;color:#475569;margin-top:2px;-webkit-line-clamp:1';
            orig.textContent = n.title;
            main.append(title, desc, orig);
        } else {
            main.append(title, desc);
        }
        const meta = document.createElement('div');
        meta.className = 'news-item-meta';
        const src = document.createElement('span');
        src.textContent = (n.icon || '') + ' ' + (n.source || '');
        const time = document.createElement('span');
        time.textContent = fmtTime(n.pub_date) || n.pub_date || '';
        meta.append(src, time);
        main.appendChild(meta);

        if (n.tags && n.tags.length) {
            const tags = document.createElement('div');
            tags.className = 'news-item-tags';
            for (const t of n.tags.slice(0, 3)) {
                const chip = document.createElement('span');
                chip.className = 'news-chip';
                chip.textContent = t;
                tags.appendChild(chip);
            }
            item.append(badge, main, tags);
        } else {
            item.append(badge, main);
        }
        list.appendChild(item);
    }
    c.appendChild(list);
}

async function loadNewsHistory() {
    try {
        const resp = await fetch('news_history.json?' + Date.now());
        if (resp.ok) {
            newsHistoryData = await resp.json();
            renderNewsSummary(newsHistoryData.daily_summary || {});
            renderNewsTimeline();
            return;
        }
    } catch (e) { console.log('news_history load failed:', e); }
    const c = document.getElementById('newsContainer');
    if (c) c.innerHTML = '<div class="loading">新闻数据未生成，请运行 update_news.py</div>';
}

// ===== 时间范围 / 子导航 / 新闻筛选 交互 =====
function wireControls() {
    // 时间范围
    document.querySelectorAll('#rangePills .pill').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('#rangePills .pill').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            RANGE_DAYS = parseInt(btn.dataset.days, 10) || 0;
            destroyCharts();
            renderStorageCharts();
            renderPassiveCharts();
            renderRankM();
        });
    });
    // 价格品类子导航
    document.querySelectorAll('#priceSubnav .subnav-btn').forEach(btn => {
        btn.addEventListener('click', () => applyPricePane(btn.dataset.pane));
    });
    // 新闻四象限
    document.querySelectorAll('#newsTabs .news-tab').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('#newsTabs .news-tab').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            currentNewsQuad = btn.dataset.q;
            renderNewsTimeline();
        });
    });
    // 机会池分池
    document.querySelectorAll('#poolTabs .news-tab').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('#poolTabs .news-tab').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            renderPools();
        });
    });
    // 导航链接由 hash 驱动
    window.addEventListener('hashchange', route);
}

// ===== Init =====
async function init() {
    setDate();
    Chart.defaults.color = '#64748b';
    Chart.defaults.borderColor = 'rgba(255,255,255,0.05)';
    Chart.defaults.font.family = '-apple-system, PingFang SC, Microsoft YaHei, sans-serif';

    destroyCharts();
    await loadMetrics();
    await loadOpportunities();
    await loadMacro();
    await loadStorageHistory();
    renderStorageCharts();
    await loadPassiveHistory();   // 内部会调 renderPassiveCharts / updatePassiveDates
    renderRankM();
    renderQuickViewM();
    await loadAnalysisData();
    renderHighlightsM();          // 指标层要点覆盖分析要点（数字同口径）
    await loadNewsHistory();
    renderMacroStrip();
    renderWorkbench();
    injectFactoringFooters();
    renderPools();
    makeStorageProductsClickable();
    route();
}

document.addEventListener('DOMContentLoaded', function() {
    wireControls();
    init().catch(function(e) { console.error('Init error:', e); });
});


// ===== 移植自旧版页面：产品库 / 弹窗 / 分析渲染 =====
function setDate() {
    const now = new Date();
    document.getElementById('currentDate').textContent =
        now.toLocaleDateString('zh-CN', { year: 'numeric', month: 'long', day: 'numeric', weekday: 'long' });
}

// ===== Charts =====
// 存储芯片图表颜色


async function loadAnalysisData() {
    try {
        const resp = await fetch('_analysis_data.json?' + Date.now());
        if (!resp.ok) return;
        analysisData = await resp.json();
        if (analysisData.highlights && analysisData.highlights.length) renderHighlights(analysisData.highlights);
        if (analysisData.stock_mapping && analysisData.stock_mapping.length) renderStockMapping(analysisData.stock_mapping);
        if (analysisData.opportunities) renderOpportunities(analysisData.opportunities);
        console.log('✅ 分析数据已加载 (' + (analysisData.generated_by || 'unknown') + ')');
    } catch (e) {
        console.log('分析数据加载失败，使用默认内容:', e);
    }
}


function renderHighlights(items) {
    const list = document.getElementById('highlightList');
    if (!list) return;
    const colorMap = { '暴涨': 'htag-up', '涨价': 'htag-up', '降价': 'htag-down', '待传导': 'htag-alert', '企稳': 'htag-info', '紧缺': 'htag-up', '放量': 'htag-up' };
    const numClass = ['n1', 'n2', 'n3', 'n4', 'n5'];
    list.innerHTML = items.slice(0, 5).map((h, i) => `
        <li class="highlight-item">
            <div class="highlight-num ${numClass[i] || 'n5'}">${h.num || i + 1}</div>
            <div class="highlight-text">
                <strong>${h.title || ''}</strong>
                <p>${h.desc || ''}</p>
            </div>
            <span class="highlight-tag ${colorMap[h.tag] || 'htag-info'}">${h.tag || ''}</span>
        </li>
    `).join('');
}


function renderStockMapping(items) {
    const grid = document.getElementById('mappingGrid');
    if (!grid) return;
    grid.innerHTML = items.map(m => {
        const colorStyle = m.signal_color === 'red' ? 'background:rgba(239,68,68,0.15);color:#f87171'
            : m.signal_color === 'yellow' ? 'background:rgba(245,158,11,0.15);color:#fbbf24'
            : 'background:rgba(100,116,139,0.15);color:#94a3b8';
        const stocks = (m.stocks || []).map(s => `<span class="map-stk">${s.name} ${s.tag}</span>`).join('');
        return `
            <div class="map-card">
                <div class="map-card-hd">
                    <span class="map-card-cat">${m.category || ''}</span>
                    <span class="map-card-signal" style="${colorStyle}">${m.signal || ''}</span>
                </div>
                <div class="map-card-title">${m.title || ''}</div>
                <div class="map-card-price">${m.price_line || ''}</div>
                <div class="map-card-stocks">${stocks}</div>
                <div class="map-card-note">${m.note || ''}</div>
            </div>
        `;
    }).join('');
}


function renderOpportunities(opps) {
    const alertList = document.getElementById('oppoAlertList');
    if (alertList && opps.alerts && opps.alerts.length) {
        alertList.innerHTML = opps.alerts.map(a =>
            `<li class="oppo-item"><span class="oppo-item-name">${a.name || ''}</span><span class="oppo-item-tag ${a.tag || 'tag-watch'}">${a.text || ''}</span></li>`
        ).join('');
    }
    const adviceList = document.getElementById('oppoAdviceList');
    if (adviceList && opps.supply_advice && opps.supply_advice.length) {
        adviceList.innerHTML = opps.supply_advice.map(a => {
            const nameHtml = a.url ? `<a href="${a.url}" target="_blank" style="color:#60a5fa;text-decoration:none;">${a.name || ''}</a>` : (a.name || '');
            return `<li class="oppo-item"><span class="oppo-item-name">${nameHtml}</span><span class="oppo-item-tag ${a.tag || 'tag-watch'}">${a.text || ''}</span></li>`;
        }).join('');
    }
}

// ===== Init =====

async function loadPassiveHistory() {
    try {
        const resp = await fetch('passive_history.json?' + Date.now());
        if (!resp.ok) return;
        passiveHistoryData = await resp.json();
        renderPassiveTrendSummary();
        renderPassiveCharts();
        updatePassiveDates();
    } catch (e) {
        console.log('passive_history.json 加载失败:', e);
    }
}


function updatePassiveDates() {
    if (!passiveHistoryData) return;
    const lastUpdate = passiveHistoryData.last_update;
    document.querySelectorAll('[id^="passive-date-"]').forEach(el => {
        el.textContent = '更新日期：' + lastUpdate;
    });
    const badge = document.getElementById('passive-update-badge');
    if (badge) badge.textContent = '自动追踪 · ' + lastUpdate;
}


function renderPassiveTrendSummary() {
    if (!passiveHistoryData) return;
    const container = document.getElementById('passive-trend-summary');
    if (!container) return;
    container.innerHTML = '';
    for (const [catName, catData] of Object.entries(passiveHistoryData.categories || {})) {
        let hasUp = false, hasDown = false;
        for (const item of Object.values(catData.items || {})) {
            for (const brand of Object.values(item.brands || {})) {
                const hist = brand.history || [];
                if (hist.length >= 2) {
                    const latest = hist[hist.length - 1].price;
                    const prev = hist[hist.length - 2].price;
                    if (latest > prev) hasUp = true;
                    else if (latest < prev) hasDown = true;
                }
            }
        }
        let cls = 'flat', icon = '→';
        if (hasUp) { cls = 'up'; icon = '↑'; }
        if (hasDown) { cls = 'down'; icon = '↓'; }
        container.innerHTML += `<span class="trend-tag ${cls}">${catName} ${icon}</span>`;
    }
}


function showPassiveDetail(catName) {
    if (!passiveHistoryData) { alert('历史数据加载中，请稍后重试'); return; }
    const catData = (passiveHistoryData.categories || {})[catName];
    if (!catData) { alert('暂无「' + catName + '」的历史数据'); return; }
    const items = catData.items || {};

    // 收集所有日期（跨品牌）
    const allDates = new Set();
    for (const item of Object.values(items)) {
        for (const brand of Object.values(item.brands || {})) {
            for (const h of (brand.history || [])) allDates.add(h.date);
        }
    }
    const dates = [...allDates].sort();
    if (!dates.length) { alert('暂无历史数据'); return; }

    // 构建弹窗：每个物料一个子表，行=日期，列=品牌
    let html = '';
    const COLORS = SERIES_COLORS;

    for (const [itemName, itemData] of Object.entries(items)) {
        const brands = itemData.brands || {};
        const brandNames = Object.keys(brands);
        const unit = itemData.unit || '';

        html += `<div style="margin-bottom:20px">`;
        html += `<div style="font-size:14px;font-weight:600;color:#e2e8f0;margin-bottom:8px">${itemName}</div>`;
        html += `<table class="detail-table"><thead><tr><th>日期</th>`;
        for (const b of brandNames) html += `<th>${b}</th>`;
        html += `</tr></thead><tbody>`;

        for (let di = 0; di < dates.length; di++) {
            const d = dates[di];
            html += `<tr><td class="week-col">${d}</td>`;
            for (const brandName of brandNames) {
                const hist = (brands[brandName] || {}).history || [];
                const entry = hist.find(h => h.date === d);
                if (entry) {
                    let changeHtml = '';
                    if (di > 0) {
                        const prev = hist.find(h => h.date === dates[di - 1]);
                        if (prev) {
                            const pct = (entry.price - prev.price) / prev.price * 100;
                            if (Math.abs(pct) >= 0.5) {
                                const cls = pct > 0 ? 'change-up' : 'change-down';
                                changeHtml = `<br><span class="${cls}" style="font-size:10px">${pct > 0 ? '+' : ''}${pct.toFixed(1)}%</span>`;
                            }
                        }
                    }
                    const pStr = entry.price >= 1 ? '¥' + entry.price.toFixed(2) : '¥' + entry.price;
                    html += `<td>${pStr}${changeHtml}</td>`;
                } else {
                    html += `<td style="color:#334155">—</td>`;
                }
            }
            html += `</tr>`;
        }
        html += `</tbody></table>`;

        // 每个物料的小趋势图
        if (catName !== 'PCB' && dates.length >= 2) {
            const canvasId = `detailChart_${catName}_${itemName.replace(/\s/g, '')}`;
            html += `<div class="detail-chart-area"><canvas id="${canvasId}"></canvas></div>`;
        }
        html += `</div>`;
    }

    const label = catData.label || catName;
    document.getElementById('detailModalTitle').innerHTML = label + ' · 价格走势详情（按品牌）';
    document.getElementById('detailModalBody').innerHTML = html;
    document.getElementById('detailModal').classList.add('show');

    // 渲染每个物料的趋势图（按品牌对比）
    if (catName !== 'PCB' && dates.length >= 2) {
        for (const [itemName, itemData] of Object.entries(items)) {
            const brands = itemData.brands || {};
            const canvasId = `detailChart_${catName}_${itemName.replace(/\s/g, '')}`;
            const canvas = document.getElementById(canvasId);
            if (!canvas) continue;
            const labels = dates.map(d => d.substring(5));
            const datasets = [];
            let bi = 0;
            const allPrices = [];
            for (const [brandName, brandData] of Object.entries(brands)) {
                const priceMap = {};
                for (const h of (brandData.history || [])) { priceMap[h.date] = h.price; allPrices.push(h.price); }
                datasets.push({
                    label: brandName,
                    data: dates.map(d => priceMap[d] ?? null),
                    borderColor: COLORS[bi % COLORS.length],
                    backgroundColor: COLORS[bi % COLORS.length] + '1a',
                    fill: false, tension: 0.35, pointRadius: 5, pointHoverRadius: 7, borderWidth: 2.5
                });
                bi++;
            }
            if (!datasets.length) continue;
            const maxP = Math.max(...allPrices);
            const dec = maxP >= 100 ? 0 : maxP >= 1 ? 2 : maxP >= 0.01 ? 4 : 6;
            new Chart(canvas, {
                type: 'line',
                data: { labels, datasets },
                options: {
                    responsive: true, maintainAspectRatio: false,
                    interaction: { mode: 'index', intersect: false },
                    plugins: {
                        legend: { position: 'top', labels: { boxWidth: 12, padding: 10, font: { size: 11 }, usePointStyle: true } },
                        tooltip: {
                            backgroundColor: 'rgba(15,22,41,0.95)', titleColor: '#e2e8f0', bodyColor: '#94a3b8',
                            borderColor: '#334155', borderWidth: 1, padding: 12, cornerRadius: 8,
                            callbacks: {
                                label: function(ctx) {
                                    const v = ctx.parsed.y;
                                    if (v == null) return ctx.dataset.label + ': —';
                                    let txt = ctx.dataset.label + ': ¥' + v.toFixed(dec);
                                    // 显示环比变化
                                    const idx = ctx.dataIndex;
                                    if (idx > 0) {
                                        const prev = ctx.dataset.data[idx - 1];
                                        if (prev != null && prev > 0) {
                                            const pct = (v - prev) / prev * 100;
                                            const sign = pct >= 0 ? '+' : '';
                                            txt += ` (${sign}${pct.toFixed(1)}%)`;
                                        }
                                    }
                                    return txt;
                                }
                            }
                        }
                    },
                    scales: {
                        y: {
                            grid: { color: 'rgba(255,255,255,0.03)' },
                            ticks: { callback: function(v) { return '¥' + (maxP >= 100 ? v.toFixed(0) : v.toFixed(dec)); } }
                        },
                        x: { grid: { display: false } }
                    }
                }
            });
        }
    }
}


function closePassiveDetail() {
    document.getElementById('detailModal').classList.remove('show');
}

// ===== 产品介绍弹窗 =====

const PRODUCT_INFO = {
    // DRAM
    'DDR4 16Gb 3200': { name: 'DDR4 16Gb 3200', cat: 'DRAM', icon: '💾', desc: 'DDR4 SDRAM 16Gb（2GB）容量颗粒，3200Mbps速率。用于服务器UDIMM/RDIMM内存条、高端台式机内存。', usage: '服务器内存条、台式机内存、工控设备', share: '服务器BOM成本约占3-5%，消费PC约占4-6%', tags: ['服务器','PC','工控'] },
    'DDR4 8Gb 3200': { name: 'DDR4 8Gb 3200', cat: 'DRAM', icon: '💾', desc: 'DDR4 SDRAM 8Gb（1GB）容量颗粒，3200Mbps速率。目前最主流的DDR4规格，广泛用于消费级PC和入门级服务器。', usage: '消费PC内存条、路由器/交换机、嵌入式系统', share: '消费PC内存BOM约占3-5%，路由器约占1-2%', tags: ['PC','网络设备','嵌入式'] },
    'DDR5 24Gb Major': { name: 'DDR5 24Gb Major', cat: 'DRAM', icon: '💾', desc: 'DDR5 SDRAM 24Gb（3GB）大容量颗粒，最新一代内存标准。用于AI服务器、高性能计算等对带宽要求极高的场景。', usage: 'AI服务器HBM配套、高端工作站、数据中心', share: 'AI服务器BOM中DRAM约占15-25%', tags: ['AI服务器','数据中心','HPC'] },
    'DDR5 16Gb Major': { name: 'DDR5 16Gb Major', cat: 'DRAM', icon: '💾', desc: 'DDR5 SDRAM 16Gb（2GB）主流颗粒。新一代内存标准，频率更高、功耗更低，正在快速替代DDR4。', usage: '新一代服务器RDIMM、高端笔记本、游戏PC', share: '服务器RDIMM BOM约占20-30%', tags: ['服务器','笔记本','游戏PC'] },
    'DDR5 16Gb eTT': { name: 'DDR5 16Gb eTT', cat: 'DRAM', icon: '💾', desc: 'DDR5 16Gb eTT（enhanced Tier Test）等级颗粒，经过增强测试筛选，性价比高，用于对可靠性要求稍低的场景。', usage: '消费级内存条、SSD缓存、显卡显存', share: '消费内存BOM约占3-5%', tags: ['消费电子','SSD','显卡'] },
    // RDIMM
    'DDR5 RDIMM 32GB': { name: 'DDR5 RDIMM 32GB', cat: '服务器内存', icon: '🖥️', desc: 'DDR5寄存式内存模组32GB，服务器主流配置。单条32GB可满足大多数虚拟化和数据库场景。', usage: '2路/4路服务器、云主机、虚拟化平台', share: '单台服务器配置4-12条，内存BOM约占25-35%', tags: ['服务器','云计算','虚拟化'] },
    'DDR5 RDIMM 64GB': { name: 'DDR5 RDIMM 64GB', cat: '服务器内存', icon: '🖥️', desc: 'DDR5寄存式内存模组64GB，大容量服务器内存。用于内存密集型应用如大数据分析、内存数据库。', usage: '大数据服务器、SAP HANA、内存数据库', share: '内存密集型服务器BOM约占30-40%', tags: ['大数据','内存数据库','SAP'] },
    'DDR5 RDIMM 96GB': { name: 'DDR5 RDIMM 96GB', cat: '服务器内存', icon: '🖥️', desc: 'DDR5寄存式内存模组96GB，超大容量。用于AI训练/推理服务器，配合GPU大显存需求。', usage: 'AI训练服务器、大模型推理、HPC集群', share: 'AI服务器单机内存BOM可达$5,000-15,000', tags: ['AI训练','大模型','HPC'] },
    // LPDDR5X
    'LPDDR5X 128Gb': { name: 'LPDDR5X 128Gb', cat: '移动内存', icon: '📱', desc: 'LPDDR5X 128Gb（16GB）低功耗内存颗粒，最高端手机/平板配置。支持旗舰SoC的大内存需求。', usage: '旗舰手机（16GB RAM）、高端平板、AI PC', share: '旗舰手机BOM约占8-12%', tags: ['旗舰手机','平板','AI PC'] },
    'LPDDR5X 96Gb': { name: 'LPDDR5X 96Gb', cat: '移动内存', icon: '📱', desc: 'LPDDR5X 96Gb（12GB）低功耗内存颗粒，高端手机主流配置。', usage: '高端手机（12GB RAM）、轻薄笔记本', share: '高端手机BOM约占6-10%', tags: ['手机','笔记本'] },
    'LPDDR5X 64Gb': { name: 'LPDDR5X 64Gb', cat: '移动内存', icon: '📱', desc: 'LPDDR5X 64Gb（8GB）低功耗内存颗粒，中高端手机和轻薄本常用。', usage: '中高端手机（8GB RAM）、Chromebook、IoT网关', share: '中端手机BOM约占5-8%', tags: ['手机','Chromebook','IoT'] },
    // SSD
    'PCIe3.0 256GB': { name: 'PCIe 3.0 256GB', cat: 'SSD', icon: '💿', desc: 'PCIe 3.0接口256GB固态硬盘，入门级容量。用于轻薄本出厂标配、瘦客户机、POS终端。', usage: '轻薄本标配、POS终端、瘦客户机、工控机', share: '笔记本BOM约占3-5%', tags: ['笔记本','POS','工控'] },
    'PCIe3.0 512GB': { name: 'PCIe 3.0 512GB', cat: 'SSD', icon: '💿', desc: 'PCIe 3.0接口512GB固态硬盘，消费级主流容量。性价比高，满足日常办公和娱乐需求。', usage: '主流笔记本、台式机、NAS缓存', share: '笔记本BOM约占4-6%', tags: ['笔记本','台式机','NAS'] },
    'PCIe3.0 1TB': { name: 'PCIe 3.0 1TB', cat: 'SSD', icon: '💿', desc: 'PCIe 3.0接口1TB固态硬盘，大容量消费级。适合需要大存储空间的用户。', usage: '游戏PC、内容创作者工作站、监控存储', share: '游戏PC BOM约占4-6%', tags: ['游戏PC','创作者','监控'] },
    'PCIe4.0 512GB': { name: 'PCIe 4.0 512GB', cat: 'SSD', icon: '💿', desc: 'PCIe 4.0接口512GB固态硬盘，新一代高速接口。顺序读取速度可达7000MB/s，是PCIe 3.0的两倍。', usage: '高性能笔记本、PS5扩展、视频剪辑', share: '高端笔记本BOM约占5-7%', tags: ['高性能','PS5','视频剪辑'] },
    'PCIe4.0 1TB': { name: 'PCIe 4.0 1TB', cat: 'SSD', icon: '💿', desc: 'PCIe 4.0接口1TB固态硬盘，高性能大容量。适合游戏玩家和专业创作者。', usage: '游戏PC、4K/8K视频工作站、数据库缓存', share: '高端PC BOM约占5-8%', tags: ['游戏','视频','数据库'] },
    'PCIe4.0 2TB': { name: 'PCIe 4.0 2TB', cat: 'SSD', icon: '💿', desc: 'PCIe 4.0接口2TB固态硬盘，超大容量旗舰级。适合对容量和速度都有极致要求的专业场景。', usage: '专业工作站、AI数据集存储、企业级缓存', share: '专业工作站BOM约占8-12%', tags: ['专业工作站','AI','企业'] },
    // NAND Wafer
    '1Tb QLC': { name: '1Tb QLC NAND', cat: 'NAND Flash', icon: '🧱', desc: '1Tb QLC（4bit/cell）NAND Flash晶圆，每单元存储4bit，容量密度最高、成本最低。适合大容量存储场景。', usage: '消费级SSD、U盘、SD卡、企业级大容量SSD', share: 'SSD BOM中NAND约占60-70%', tags: ['SSD','U盘','SD卡'] },
    '1Tb TLC': { name: '1Tb TLC NAND', cat: 'NAND Flash', icon: '🧱', desc: '1Tb TLC（3bit/cell）NAND Flash晶圆，每单元存储3bit，兼顾性能和成本。是当前SSD的主力颗粒。', usage: '主流SSD、企业级SSD、手机存储', share: 'SSD BOM中NAND约占60-70%', tags: ['SSD','手机','企业'] },
    '512Gb TLC': { name: '512Gb TLC NAND', cat: 'NAND Flash', icon: '🧱', desc: '512Gb TLC NAND Flash晶圆，中等容量颗粒。用于中低容量SSD和嵌入式存储。', usage: '轻薄本SSD、嵌入式eMMC/UFS、汽车存储', share: '嵌入式存储BOM约占15-25%', tags: ['嵌入式','汽车','轻薄本'] },
    '256Gb TLC': { name: '256Gb TLC NAND', cat: 'NAND Flash', icon: '🧱', desc: '256Gb TLC NAND Flash晶圆，小容量颗粒。用于入门级存储和特殊应用。', usage: '入门SSD、USB闪存盘、IoT设备存储', share: 'IoT设备BOM约占5-10%', tags: ['IoT','USB','入门SSD'] },

    // ===== 阻容感 PCB =====
    // MLCC 贴片电容
    '0402 1uF X5R 10V': { name: '0402 1uF X5R 10V', cat: 'MLCC 贴片电容', icon: '⚡', desc: '0402封装（1.0×0.5mm）1微法X5R材质MLCC，最常用的旁路/去耦电容。每部手机用量约500-800颗，每台服务器约2000-5000颗。', usage: '手机主板去耦、服务器电源滤波、IoT模块旁路', share: '手机BOM约占1-2%（$0.5-1.5），服务器BOM约占0.5-1%', tags: ['手机','服务器','IoT','去耦'] },
    '0201 100nF X5R 16V': { name: '0201 100nF X5R 16V', cat: 'MLCC 贴片电容', icon: '⚡', desc: '0201封装（0.6×0.3mm）100nF超小型MLCC，用于空间极度受限的场景。可穿戴设备和TWS耳机的核心元件。', usage: 'TWS耳机、智能手表、手机射频前端', share: 'TWS耳机BOM约占2-3%（$0.05-0.15/副）', tags: ['TWS','可穿戴','手机'] },
    '0603 10uF X5R 10V': { name: '0603 10uF X5R 10V', cat: 'MLCC 贴片电容', icon: '⚡', desc: '0603封装（1.6×0.8mm）10微法MLCC，中等容量去耦电容。用于MCU电源旁路和DC-DC输出滤波。', usage: 'MCU电源去耦、DC-DC转换器输出、LED驱动', share: 'IoT模组BOM约占1-2%，工控板约占0.5-1%', tags: ['MCU','DC-DC','LED','工控'] },
    '0805 22uF X5R 6.3V': { name: '0805 22uF X5R 6.3V', cat: 'MLCC 贴片电容', icon: '⚡', desc: '0805封装（2.0×1.25mm）22微法大容量MLCC，用于电源输出滤波和bulk去耦。AI服务器GPU供电每颗GPU需20-40颗。', usage: 'GPU/CPU供电滤波、服务器VRM、电源模块', share: 'AI服务器BOM中MLCC约占$50-200/台', tags: ['AI服务器','GPU','电源'] },

    // 贴片电阻
    '0402 10KΩ ±1%': { name: '0402 10KΩ ±1%', cat: '贴片电阻', icon: '🔌', desc: '0402封装10KΩ精密电阻（±1%），最常用的上拉/分压电阻。每部手机用量约300-500颗。', usage: '信号上拉/下拉、I2C/SPI总线、GPIO配置', share: '手机BOM约占0.3-0.5%（$0.1-0.3）', tags: ['手机','上拉','总线'] },
    '0603 100Ω ±1%': { name: '0603 100Ω ±1%', cat: '贴片电阻', icon: '🔌', desc: '0603封装100Ω电阻，用于信号阻抗匹配和限流。USB/HDMI等高速差分线终端常用。', usage: 'USB终端电阻、HDMI阻抗匹配、LED限流', share: 'PC主板BOM约占0.2-0.4%', tags: ['USB','HDMI','阻抗匹配'] },
    '0805 4.7KΩ ±1%': { name: '0805 4.7KΩ ±1%', cat: '贴片电阻', icon: '🔌', desc: '0805封装4.7KΩ电阻，I2C总线标准上拉电阻值。也是EN使能引脚的常用上拉。', usage: 'I2C上拉、EN使能、复位电路、JTAG', share: '所有PCB板通用，单板用量5-20颗', tags: ['I2C','复位','通用'] },

    // 贴片电感
    '0402 1uH ±5%': { name: '0402 1uH ±5%', cat: '贴片电感', icon: '🧲', desc: '0402封装1微亨贴片电感，用于射频匹配和小功率LC滤波。手机射频前端每台约30-60颗。', usage: '手机射频匹配、Wi-Fi天线匹配、EMI滤波', share: '手机BOM约占0.3-0.5%（$0.1-0.4）', tags: ['手机','射频','Wi-Fi'] },
    '0603 4.7uH ±5%': { name: '0603 4.7uH ±5%', cat: '贴片电感', icon: '🧲', desc: '0603封装4.7微亨电感，用于DC-DC转换器的储能电感和EMI抑制。', usage: 'DC-DC升压/降压、USB PD滤波、音频滤波', share: 'IoT模组BOM约占0.5-1%', tags: ['DC-DC','USB PD','IoT'] },
    '功率电感 10uH 3A': { name: '功率电感 10uH 3A', cat: '功率电感', icon: '🧲', desc: '大电流功率电感10μH/3A，用于DC-DC转换器主电感。服务器主板每板需4-12颗，笔记本需2-4颗。', usage: '服务器VRM供电、笔记本DC-DC、显卡供电', share: '服务器BOM中电感约占$5-15/台', tags: ['服务器','VRM','显卡'] },

    // PCB 板材
    'FR-4 双面板 (1.6mm)': { name: 'FR-4 双面板 (1.6mm)', cat: 'PCB 板材', icon: '📋', desc: 'FR-4环氧树脂玻璃布基板，1.6mm厚度双面板。最基础的PCB材料，全球用量最大。', usage: '家电控制板、LED灯板、充电器、简单工控', share: '简单电子产品BOM约占3-8%', tags: ['家电','LED','充电器'] },
    'FR-4 四层板': { name: 'FR-4 四层板', cat: 'PCB 板材', icon: '📋', desc: 'FR-4四层板，含独立电源层和地层。主流消费电子和通信设备的标准选择。', usage: '手机主板、路由器、交换机、工控主板', share: '手机BOM约占3-5%（$2-5），路由器约占5-8%', tags: ['手机','路由器','工控'] },
    'HDI板': { name: 'HDI板', cat: 'PCB 板材', icon: '📋', desc: '高密度互连板（HDI），采用微盲孔/埋孔技术。旗舰手机主板标配，层数可达10-16层。', usage: '旗舰手机主板、可穿戴设备、高端服务器', share: '旗舰手机BOM约占5-8%（$3-8）', tags: ['旗舰手机','可穿戴','高端'] },
    '高频板 (Rogers)': { name: '高频板 (Rogers)', cat: 'PCB 板材', icon: '📋', desc: 'Rogers等高频材料PCB，介电常数稳定、损耗极低。5G基站和毫米波雷达的必选材料。', usage: '5G基站天线、毫米波雷达、卫星通信、射频前端', share: '5G基站BOM中PCB约占8-15%（$200-500/站）', tags: ['5G','雷达','卫星','射频'] },
};

function showProductInfo(productKey) {
    const info = PRODUCT_INFO[productKey];
    if (!info) return;
    document.getElementById('prodInfoTitle').innerHTML = info.icon + ' ' + info.name;
    let html = '';
    html += '<div class="product-info-section"><div class="product-info-label">分类</div><div class="product-info-value">' + info.cat + '</div></div>';
    html += '<div class="product-info-section"><div class="product-info-label">简介</div><div class="product-info-value">' + info.desc + '</div></div>';
    html += '<div class="product-info-section"><div class="product-info-label">主要用途</div><div class="product-info-value">' + info.usage + '</div></div>';
    html += '<div class="product-info-section"><div class="product-info-label">终端产品BOM占比</div><div class="product-info-value">' + info.share + '</div></div>';
    if (info.tags) {
        html += '<div class="product-info-tags">' + info.tags.map(function(t) { return '<span class="product-info-tag">' + t + '</span>'; }).join('') + '</div>';
    }
    document.getElementById('prodInfoBody').innerHTML = html;
    document.getElementById('productInfoModal').classList.add('show');
}


function closeProductInfo() {
    document.getElementById('productInfoModal').classList.remove('show');
}

// 为价格表格中的产品名添加点击事件（存储+阻容感）

function makeStorageProductsClickable() {
    document.querySelectorAll('.price-table tbody tr').forEach(function(row) {
        var td = row.querySelector('td:first-child');
        if (!td) return;
        var name = td.textContent.trim();
        if (td.querySelector('.product-link')) return; // 已处理
        // 匹配产品库（精确匹配优先）
        var matchKey = null;
        // 精确匹配
        if (PRODUCT_INFO[name]) {
            matchKey = name;
        } else {
            // 模糊匹配
            var norm = name.replace(/\s+/g,'').replace('SSD(','PCIe').replace(')','').replace(/GB/i,'GB');
            matchKey = Object.keys(PRODUCT_INFO).find(function(k) {
                var kn = k.replace(/\s+/g,'');
                return name.includes(k) || k.includes(name) ||
                       norm === kn || norm.includes(kn) || kn.includes(norm);
            });
        }
        if (matchKey) {
            td.innerHTML = '<span class="product-link" onclick="showProductInfo(\'' + matchKey + '\')">' + name + '</span>';
            td.style.cursor = 'pointer';
        }
    });
}


// ============================================================
// ===== 统一指标层渲染（全站数字唯一口径 metrics.json）=====
// ============================================================
async function loadMetrics() {
    try {
        const resp = await fetch('metrics.json?' + Date.now());
        if (resp.ok) metricsData = await resp.json();
    } catch (e) { console.log('metrics load failed:', e); }
}

async function loadOpportunities() {
    try {
        const resp = await fetch('opportunities.json?' + Date.now());
        if (resp.ok) opportunitiesData = await resp.json();
    } catch (e) { console.log('opportunities load failed:', e); }
}

const FACT_ORDER = { '风险': 0, '收紧': 1, '预付机会': 2, '应收机会': 3, '观望': 4 };

function fmtPrice(it) {
    const v = it.price;
    const dec = it.currency === '$' ? (v >= 100 ? 0 : 2) : (v >= 100 ? 0 : v >= 1 ? 2 : 4);
    return it.currency + v.toFixed(dec);
}

function chgText(win, label) {
    if (!win || win.pct == null) return { txt: '基线重建中', cls: 'rank-flat', arrow: '—' };
    const arrow = win.pct > 0.5 ? '▲' : win.pct < -0.5 ? '▼' : '—';
    const cls = win.pct > 0.5 ? 'rank-up' : win.pct < -0.5 ? 'rank-down' : 'rank-flat';
    const pct = (win.pct >= 0 ? '+' : '') + win.pct.toFixed(1) + '%';
    // 数据足够新时标「较上月/较上周」；数据稀疏时直接标实际对比日期
    const txt = (win.exact ? (label || '较上月') : '对比' + (win.base || '').slice(5))
        + ' ' + arrow + ' ' + pct;
    return { txt, cls, arrow };
}

function groupFactoringLabel(group) {
    const items = (metricsData?.items || []).filter(it => it.group === group && !it.trust_note);
    if (!items.length) return null;
    let best = items[0];
    for (const it of items) {
        if ((FACT_ORDER[it.factoring.label] ?? 9) < (FACT_ORDER[best.factoring.label] ?? 9)) best = it;
    }
    return best.factoring;
}

// ---- 五大要点（来自指标层）----
function renderHighlightsM() {
    const list = document.getElementById('highlightList');
    if (!list || !metricsData) return;
    const hs = metricsData.highlights || [];
    if (!hs.length) return;
    const numClass = ['n1', 'n2', 'n3', 'n4', 'n5'];
    const colorMap = { '暴涨': 'htag-up', '涨价': 'htag-up', '降价': 'htag-down', '待传导': 'htag-alert', '企稳': 'htag-info', '紧缺': 'htag-up', '放量': 'htag-up', '风险': 'htag-down', '收紧': 'htag-alert', '预付机会': 'htag-up', '应收机会': 'htag-up', '观望': 'htag-info', '缺货': 'htag-up', '合作': 'htag-info', '囤货': 'htag-alert', '扩产': 'htag-info', '收购': 'htag-info', '政策': 'htag-alert' };
    list.innerHTML = hs.slice(0, 5).map((h, i) => {
        const isNews = h.kind === 'news';
        const chipText = (isNews ? '📰 ' : '📈 ') + (h.tag || '');
        const titleHtml = h.link
            ? `<a href="${h.link}" target="_blank" style="color:#f1f5f9;text-decoration:none">${h.title || ''}</a>`
            : (h.title || '');
        const srcLine = isNews && h.source ? `<p style="margin-top:2px;font-size:11px;color:#475569">来源：${h.source}${h.link ? ' · 点击标题看原文' : ''}</p>` : '';
        return `
        <li class="highlight-item">
            <div class="highlight-num ${numClass[i] || 'n5'}">${i + 1}</div>
            <div class="highlight-text">
                <strong>${titleHtml}</strong>
                <p>${h.desc || ''}</p>
                ${srcLine}
            </div>
            <span class="highlight-tag ${colorMap[h.tag] || 'htag-info'}">${chipText}</span>
        </li>`;
    }).join('');
}

// ---- 价格速览（来自指标层）----
function renderQuickViewM() {
    const box = document.getElementById('priceQuickView');
    if (!box || !metricsData) return;
    const picks = [
        ['dram', 'DRAM'], ['rdimm', 'DDR5 服务器'], ['enterprise_ssd', '企业级SSD'],
        ['consumer_ssd', '消费级SSD'], ['lpddr', 'LPDDR5X'], ['nand_wafer', 'NAND Wafer'],
    ];
    box.innerHTML = '';
    for (const [g, label] of picks) {
        // 与映射卡同口径：取该品类涨跌绝对值最大的代表品种
        const cands = (metricsData.items || []).filter(x => x.group === g && !x.trust_note && x.windows.d30.pct != null);
        const it = (cands.length ? cands.reduce((a, b) =>
                Math.abs(b.windows.d30.pct) > Math.abs(a.windows.d30.pct) ? b : a)
            : (metricsData.items || []).find(x => x.group === g));
        if (!it) continue;
        const w = it.windows.d30;
        const chg = chgText(w, '较上月');
        const card = document.createElement('a');
        card.className = 'quick-card';
        card.href = '#/prices/storage';
        card.onclick = (e) => { e.preventDefault(); showMetricDetail(it.id); };
        const t = document.createElement('div'); t.className = 'quick-label'; t.textContent = label;
        const v = document.createElement('div'); v.className = 'quick-value'; v.textContent = fmtPrice(it);
        const c = document.createElement('div'); c.className = 'quick-change ' + chg.cls.replace('rank-', 'q-');
        c.textContent = chg.txt;
        const d = document.createElement('div'); d.className = 'quick-date'; d.textContent = '截至 ' + it.as_of;
        const f = document.createElement('div'); f.className = 'quick-date';
        f.textContent = '保理含义：' + it.factoring.label;
        card.append(t, v, c, d, f);
        box.appendChild(card);
    }
}

// ---- 涨跌排行（周/月双窗口，来自指标层）----
function renderRankM() {
    const box = document.getElementById('rankList');
    if (!box || !metricsData) return;
    const rows = (metricsData.items || [])
        .filter(it => !it.trust_note && it.windows.d30.pct != null)
        .sort((a, b) => b.windows.d30.pct - a.windows.d30.pct);
    box.innerHTML = '';
    if (!rows.length) { box.innerHTML = '<div class="loading">暂无数据</div>'; return; }
    rows.slice(0, 20).forEach((it, i) => {
        const row = document.createElement('div');
        row.className = 'rank-row';
        row.style.cursor = 'pointer';
        row.onclick = () => showMetricDetail(it.id);
        const idx = document.createElement('span'); idx.className = 'rank-idx'; idx.textContent = String(i + 1);
        const name = document.createElement('span'); name.className = 'rank-name';
        name.textContent = it.name + (it.brand ? ' · ' + it.brand : '');
        const group = document.createElement('span'); group.className = 'rank-group';
        group.textContent = it.group_label;
        const prices = document.createElement('span'); prices.className = 'rank-prices';
        prices.textContent = fmtPrice(it) + ' · ' + chgText(it.windows.d7, '较上周').txt;
        const change = document.createElement('span'); change.className = 'rank-change ' + chgText(it.windows.d30, '较上月').cls;
        change.textContent = chgText(it.windows.d30, '较上月').txt;
        row.append(idx, name, group, prices, change);
        box.appendChild(row);
    });
}

// ---- 三栏工作台 ----
function renderWorkbench() {
    if (!metricsData) return;

    // 左：涨跌雷达
    const radar = document.getElementById('radarList');
    if (radar) {
        const rows = (metricsData.items || [])
            .filter(it => !it.trust_note && it.windows.d30.pct != null)
            .sort((a, b) => Math.abs(b.windows.d30.pct) - Math.abs(a.windows.d30.pct))
            .slice(0, 10);
        radar.innerHTML = '';
        rows.forEach(it => {
            const chg = chgText(it.windows.d30, '较上月');
            const el = document.createElement('div');
            el.className = 'radar-row';
            el.onclick = () => showMetricDetail(it.id);
            const n = document.createElement('span'); n.className = 'radar-name'; n.textContent = it.name;
            const p = document.createElement('span'); p.className = 'radar-price'; p.textContent = fmtPrice(it);
            const c = document.createElement('span'); c.className = 'radar-chg ' + chg.cls; c.textContent = chg.txt;
            el.append(n, p, c);
            radar.appendChild(el);
        });
    }

    // 左：跌价预警
    const alertPanel = document.getElementById('alertPanel');
    if (alertPanel) {
        const alerts = metricsData.alerts || [];
        alertPanel.innerHTML = '';
        if (!alerts.length) {
            alertPanel.innerHTML = '<div style="font-size:12px;color:#64748b">当前无品类触发跌价预警（阈值：30 天 -15% 黄 / -25% 红）</div>';
        }
        alerts.forEach(a => {
            const el = document.createElement('div');
            el.className = 'alert-card ' + a.level;
            const head = document.createElement('div');
            head.className = 'alert-head';
            head.textContent = (a.level === 'red' ? '🔴 ' : '🟡 ') + a.group_label + ' 较上月' + a.chg30 + '% · ' + a.example_item;
            const act = document.createElement('div');
            act.className = 'alert-action';
            act.textContent = a.reason + '｜建议：' + a.action;
            el.append(head, act);
            alertPanel.appendChild(el);
        });
    }

    // 左：周期温度计（自跟踪分位）
    const tempPanel = document.getElementById('tempPanel');
    if (tempPanel) {
        const hot = (metricsData.items || [])
            .filter(it => it.percentile != null)
            .sort((a, b) => b.percentile - a.percentile)
            .slice(0, 6);
        tempPanel.innerHTML = '';
        hot.forEach(it => {
            const lv = it.percentile >= 80 ? 'high' : it.percentile >= 50 ? 'mid' : 'low';
            const note = it.percentile >= 80 ? '周期高位慎押' : it.percentile >= 50 ? '中位' : '低位';
            const el = document.createElement('div');
            el.className = 'temp-row';
            el.style.cursor = 'pointer';
            el.onclick = () => showMetricDetail(it.id);
            const name = document.createElement('span'); name.className = 'temp-name'; name.textContent = it.name;
            const track = document.createElement('span'); track.className = 'temp-track';
            const fill = document.createElement('span'); fill.className = 'temp-fill ' + lv;
            fill.style.width = Math.min(it.percentile, 100) + '%';
            track.appendChild(fill);
            const val = document.createElement('span'); val.className = 'temp-val';
            val.textContent = it.percentile + '% · ' + note;
            el.append(name, track, val);
            tempPanel.appendChild(el);
        });
    }

    // 左：价差监控
    const spreadPanel = document.getElementById('spreadPanel');
    if (spreadPanel) {
        spreadPanel.innerHTML = '';
        (metricsData.spreads || []).slice(0, 5).forEach(s => {
            const warn = s.signal.indexOf('预警') >= 0;
            const el = document.createElement('div');
            el.className = 'spread-row';
            const name = document.createElement('span'); name.className = 'spread-name';
            name.textContent = s.name + ' (' + s.spread_pct + '%)';
            const sig = document.createElement('span'); sig.className = 'spread-sig ' + (warn ? 'warn' : 'ok');
            sig.textContent = s.signal;
            el.append(name, sig);
            spreadPanel.appendChild(el);
        });
    }

    // 中：机会池速览
    const poolPreview = document.getElementById('poolPreview');
    if (poolPreview && opportunitiesData) {
        poolPreview.innerHTML = '';
        const list = (opportunitiesData.companies || []).slice(0, 6);
        if (!list.length) {
            poolPreview.innerHTML = '<div style="font-size:12px;color:#64748b">暂无企业，新闻命中「进供应链/认证/扩产」会自动入库</div>';
        }
        list.forEach(c => {
            const el = document.createElement('div');
            el.className = 'action-row';
            el.onclick = () => showCompanyDetail(c.name);
            const sigs = Object.entries(c.signals || {}).filter(([, v]) => v).map(([k]) => k);
            const badge = document.createElement('div');
            badge.className = 'act-badge act-跟';
            badge.textContent = '🎯';
            const main = document.createElement('div');
            main.className = 'act-main';
            const t = document.createElement('div'); t.className = 'act-title';
            t.textContent = c.name + '　';
            if (c.priority) {
                const tag = document.createElement('span');
                tag.className = 'priority-tag';
                tag.textContent = '⭐ 优先跟进';
                t.appendChild(tag);
            }
            const d = document.createElement('div'); d.className = 'act-desc';
            d.textContent = c.pool + '｜信号：' + (sigs.join('、') || '待补充') + '｜' + ((c.profile && c.profile['适配场景']) || '');
            main.append(t, d);
            el.append(badge, main);
            poolPreview.appendChild(el);
        });
    }

    // 右：动作清单（盯 / 查 / 跟 / 放）
    const actionList = document.getElementById('actionList');
    if (actionList && metricsData) {
        const actions = [];
        (metricsData.alerts || []).forEach(a => {
            actions.push({ act: a.level === 'red' ? '盯' : '查', title: a.group_label + ' 较上月' + a.chg30 + '%', desc: a.action, key: 'group:' + a.group });
        });
        (metricsData.items || []).filter(it => !it.trust_note).forEach(it => {
            const f = it.factoring.label;
            if (f === '风险' || f === '收紧') {
                actions.push({ act: '查', title: it.name + ' ' + f, desc: it.factoring.text, key: it.id });
            } else if (f === '预付机会' || f === '应收机会') {
                actions.push({ act: '跟', title: it.name + '【' + f + '】', desc: it.factoring.text, key: it.id });
            }
        });
        // 「跟」按月涨跌幅取前 5，避免清单被机会刷屏
        const followIdx = actions.map((a, i) => a.act === '跟' ? i : -1).filter(i => i >= 0);
        if (followIdx.length > 5) {
            followIdx.slice(5).reverse().forEach(i => actions.splice(i, 1));
        }
        (metricsData.spreads || []).filter(s => s.signal.indexOf('预警') >= 0).forEach(s => {
            actions.push({ act: '查', title: s.name, desc: s.detail + ' — ' + s.signal, key: '' });
        });
        (metricsData.items || []).filter(it => !it.trust_note && it.factoring.label === '观望'
            && it.volatility && it.volatility.level === 'normal' && it.windows.d30.pct != null)
            .slice(0, 3).forEach(it => {
                actions.push({ act: '放', title: it.name + ' 可正常推进', desc: it.factoring.text, key: it.id });
            });

        actionList.innerHTML = '';
        actions.slice(0, 14).forEach(a => {
            const el = document.createElement('div');
            el.className = 'action-row';
            if (a.key) {
                el.style.cursor = 'pointer';
                el.onclick = () => a.key.startsWith('group:') ? (location.hash = '#/prices/rank') : showMetricDetail(a.key);
            }
            const badge = document.createElement('div');
            badge.className = 'act-badge act-' + a.act;
            badge.textContent = a.act;
            const main = document.createElement('div');
            main.className = 'act-main';
            const t = document.createElement('div'); t.className = 'act-title'; t.textContent = a.title;
            const d = document.createElement('div'); d.className = 'act-desc'; d.textContent = a.desc;
            main.append(t, d);
            el.append(badge, main);
            actionList.appendChild(el);
        });
    }
}

// ---- 保理含义标签注入（每张价格卡底部固定一行）----
const CARD_METRIC_MAP = [
    ['DRAM 现货价格', 'dram'], ['DDR5 服务器合约价', 'rdimm'], ['企业级SSD价格', 'enterprise_ssd'],
    ['消费级SSD价格', 'consumer_ssd'], ['LPDDR5X 移动端价格', 'lpddr'], ['NAND Flash Wafer 价格', 'nand_wafer'],
    ['MLCC 贴片电容', 'MLCC'], ['贴片电阻', '电阻'], ['贴片电感', '电感'], ['PCB 板材', 'PCB'],
];

function injectFactoringFooters() {
    if (!metricsData) return;
    document.querySelectorAll('.price-card').forEach(card => {
        const titleEl = card.querySelector('.price-card-title');
        if (!titleEl) return;
        const title = titleEl.textContent;
        const hit = CARD_METRIC_MAP.find(([k]) => title.indexOf(k) >= 0);
        if (!hit) return;
        const fact = groupFactoringLabel(hit[1]);
        if (!fact) return;
        if (card.querySelector('.factoring-foot')) return;
        const foot = document.createElement('div');
        foot.className = 'factoring-foot';
        const chip = document.createElement('span');
        chip.className = 'fact-chip fact-' + fact.label;
        chip.textContent = '保理含义 · ' + fact.label;
        const text = document.createElement('span');
        text.textContent = fact.text + '（点击查看明细）';
        foot.append(chip, text);
        foot.onclick = () => showMetricDetail('group:' + hit[1]);
        card.appendChild(foot);
    });
}

// ---- 行情明细弹窗 ----
function showMetricDetail(key) {
    let items = [];
    let title = '';
    if (key.startsWith('group:')) {
        const g = key.slice(6);
        items = (metricsData?.items || []).filter(it => it.group === g);
        title = (items[0] && items[0].group_label) || g;
    } else {
        items = (metricsData?.items || []).filter(it => it.id === key);
        title = items.length ? items[0].name : key;
    }
    if (!items.length) return;

    let html = '';
    for (const it of items) {
        const w = it.windows;
        const pctCls = v => v == null ? 'rank-flat' : v > 0.5 ? 'rank-up' : v < -0.5 ? 'rank-down' : 'rank-flat';
        const winRow = k => {
            const x = w[k];
            const lbl = metricsData.window_labels[k];
            const cmpTxt = x.base ? (x.exact ? lbl : '对比 ' + x.base) : '基线重建中';
            const pctTxt = x.pct == null ? '—' : (x.pct >= 0 ? '+' : '') + x.pct.toFixed(1) + '%';
            return '<tr><td>' + lbl + '</td>' +
                '<td class="' + pctCls(x.pct) + '">' + pctTxt + '</td>' +
                '<td style="color:#64748b">' + cmpTxt + '</td></tr>';
        };
        html += '<div style="margin-bottom:18px">' +
            '<div style="font-size:15px;font-weight:700;color:#e2e8f0;margin-bottom:6px">' +
            it.name + (it.brand ? ' · ' + it.brand : '') +
            ' <span class="fact-chip fact-' + it.factoring.label + '" style="margin-left:8px">' + it.factoring.label + '</span></div>' +
            '<div style="font-size:12px;color:#94a3b8;margin-bottom:8px">现价 <strong style="color:#f1f5f9;font-size:14px">' +
            fmtPrice(it) + '</strong>（截至 ' + it.as_of + '） · ' + it.group_label + '</div>' +
            '<table class="metric-table"><tr><th>对比口径</th><th>涨跌</th><th>说明</th></tr>' +
            winRow('d1') + winRow('d7') + winRow('d30') + winRow('d90') + '</table>' +
            '<div style="display:flex;gap:16px;flex-wrap:wrap;font-size:12px;color:#94a3b8;margin:8px 0">' +
            '<span>🌡️ 自跟踪分位 <strong style="color:#e2e8f0">' + (it.percentile == null ? '—' : it.percentile + '%') + '</strong>' +
            (it.percentile >= 80 ? ' · <span style="color:#f87171">周期高位慎押</span>' : '') + '</span>' +
            '<span>📊 30天振幅 <strong style="color:#e2e8f0">' + (it.amplitude_30d == null ? '—' : it.amplitude_30d + '%') + '</strong></span>' +
            '<span>' + it.volatility.text + '</span></div>' +
            '<div class="factoring-foot" style="cursor:default">' +
            '<span class="fact-chip fact-' + it.factoring.label + '">保理含义 · ' + it.factoring.label + '</span>' +
            '<span>' + it.factoring.text + '</span></div>' +
            (it.trust_note ? '<div class="metric-note">⚠️ ' + it.trust_note + '</div>' : '') +
            (it.alert.level !== 'none' ? '<div class="metric-note">🚨 ' + it.alert.reason + '｜建议：' +
                (it.alert.level === 'red' ? '只收不放、催缴保证金、重估押品货值' : '关注备货节奏、控制新增敞口') + '</div>' : '') +
            '</div>';
    }
    document.getElementById('metricModalTitle').textContent = title + ' · 行情明细（统一口径）';
    document.getElementById('metricModalBody').innerHTML = html;
    document.getElementById('metricModal').classList.add('show');
}

function closeMetricDetail() {
    document.getElementById('metricModal').classList.remove('show');
}

// ---- 机会池 ----
function renderPools() {
    const grid = document.getElementById('poolGrid');
    const countEl = document.getElementById('poolCount');
    if (!grid || !opportunitiesData) return;
    const all = opportunitiesData.companies || [];
    const active = document.querySelector('#poolTabs .news-tab.active');
    const filter = active ? active.dataset.pool : 'all';
    const list = all.filter(c => filter === 'all' ? true
        : filter === '优先跟进' ? c.priority : c.pool === filter);
    if (countEl) countEl.textContent = list.length + ' 家';
    grid.innerHTML = '';
    if (!list.length) {
        grid.innerHTML = '<div class="loading">该池暂无企业（新闻命中「进供应链/认证/扩产」自动入库）</div>';
        return;
    }
    list.forEach(c => {
        const el = document.createElement('div');
        el.className = 'company-card';
        el.onclick = () => showCompanyDetail(c.name);
        const sigs = Object.entries(c.signals || {}).map(([k, v]) =>
            '<span class="sig-chip ' + (v ? 'on' : '') + '">' + k + '</span>').join('');
        const p = c.profile || {};
        const latestNews = (c.news_hits && c.news_hits.length)
            ? '<br>最新动态：' + c.news_hits[0].title.slice(0, 26) + '（' + c.news_hits[0].date + '）' : '';
        el.innerHTML =
            '<div class="company-head">' +
            '<span class="company-name">' + c.name + '</span>' +
            '<span class="company-pool">' + c.pool + '</span>' +
            (c.priority ? '<span class="priority-tag">⭐ 优先跟进</span>' : '') +
            '</div>' +
            '<div class="company-meta">主营：' + (p['主营'] || '待补充') + '<br>' +
            '适配场景：' + (p['适配场景'] || '待评估') + '｜评分信号 ' + (c.score || 0) + ' 项' + latestNews + '</div>' +
            '<div class="company-signals">' + sigs + '</div>';
        grid.appendChild(el);
    });
}

function showCompanyDetail(name) {
    const c = (opportunitiesData?.companies || []).find(x => x.name === name);
    if (!c) return;
    const p = c.profile || {};
    const rows = [
        ['主营', p['主营']], ['下游大客户', p['下游']], ['年营收区间', p['营收区间']],
        ['典型账期', p['账期']], ['适配场景', p['适配场景']],
        ['涉诉/被执行', p['涉诉']], ['近期招聘量', p['招聘']],
    ].filter(([, v]) => v);
    let html = '<div style="margin-bottom:12px">' +
        '<span class="company-pool">' + c.pool + '</span> ' +
        (c.priority ? '<span class="priority-tag">⭐ 优先跟进</span>' : '') +
        '<div style="font-size:12px;color:#94a3b8;margin-top:8px">评分信号 ' + (c.score || 0) + ' 项（命中 ≥2 标优先跟进）</div></div>';
    // 最新新闻摘要（置顶）
    if (c.news_digest) {
        html += '<div style="font-size:12px;color:#cbd5e1;line-height:1.75;' +
            'background:rgba(59,130,246,0.06);border:1px solid rgba(59,130,246,0.18);' +
            'border-radius:10px;padding:10px 12px;margin:10px 0">📰 ' + c.news_digest + '</div>';
    }
    if (rows.length) {
        html += '<table class="metric-table"><tr><th>画像字段</th><th>内容</th></tr>' +
            rows.map(([k, v]) => '<tr><td style="color:#64748b">' + k + '</td><td>' + v + '</td></tr>').join('') + '</table>';
    }
    const sigs = Object.entries(c.signals || {}).filter(([, v]) => v).map(([k]) => k);
    html += '<div class="company-signals" style="margin:10px 0">' +
        (sigs.map(s => '<span class="sig-chip on">' + s + '</span>').join('') || '<span class="sig-chip">暂无命中信号</span>') + '</div>';
    if (c.news_hits && c.news_hits.length) {
        html += '<div class="wb-sub" style="margin-top:12px">新闻命中</div>' +
            c.news_hits.map(h => '<div style="font-size:12px;padding:6px 0;border-bottom:1px solid rgba(255,255,255,0.05)">' +
                '<a href="' + h.link + '" target="_blank" style="color:#60a5fa;text-decoration:none">' + h.title + '</a>' +
                '<div style="color:#64748b;font-size:11px;margin-top:2px">' + h.date + ' · ' + h.source + '</div></div>').join('');
    }
    if (c.notes) html += '<div class="metric-note">📝 ' + c.notes + '</div>';
    document.getElementById('companyModalTitle').textContent = c.name + ' · 企业画像';
    document.getElementById('companyModalBody').innerHTML = html;
    document.getElementById('companyModal').classList.add('show');
}

function closeCompanyDetail() {
    document.getElementById('companyModal').classList.remove('show');
}

// ===== 国际金融要点数据条（macro.json）=====
let macroData = null;

async function loadMacro() {
    try {
        const resp = await fetch('macro.json?' + Date.now());
        if (resp.ok) macroData = await resp.json();
    } catch (e) { console.log('macro load failed:', e); }
}

function renderMacroStrip() {
    const box = document.getElementById('macroStrip');
    if (!box || !macroData) return;
    box.innerHTML = '';
    for (const m of (macroData.items || [])) {
        const card = document.createElement('div');
        card.className = 'macro-card';
        const name = document.createElement('div');
        name.className = 'macro-name';
        name.textContent = m.name;
        const val = document.createElement('div');
        val.className = 'macro-value';
        val.textContent = (m.unit === '%' ? m.value + '%' : String(m.value));
        card.append(name, val);
        if (m.change_pct != null) {
            const chg = document.createElement('div');
            chg.className = 'macro-chg ' + (m.change_pct > 0.05 ? 'up' : m.change_pct < -0.05 ? 'down' : 'flat');
            chg.textContent = (m.change_pct >= 0 ? '▲ +' : '▼ ') + m.change_pct.toFixed(2) + '%';
            card.appendChild(chg);
        } else if (m.chg_abs != null) {
            const chg = document.createElement('div');
            chg.className = 'macro-chg ' + (m.chg_abs > 0 ? 'up' : m.chg_abs < 0 ? 'down' : 'flat');
            chg.textContent = '日变动 ' + (m.chg_abs >= 0 ? '+' : '') + m.chg_abs.toFixed(2);
            card.appendChild(chg);
        }
        box.appendChild(card);
    }
    const note = document.createElement('div');
    note.className = 'macro-card';
    note.style.cssText = 'display:flex;align-items:center;font-size:10px;color:#475569;line-height:1.5';
    note.textContent = '数据：东方财富 / FRED / ECB 参考汇率 · ' + (macroData.updated_at || '');
    box.appendChild(note);
}
