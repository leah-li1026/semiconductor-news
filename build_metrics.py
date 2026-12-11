# -*- coding: utf-8 -*-
"""
半导体情报站 - 统一指标层 build_metrics.py
=========================================

全站数字的唯一出口（口径统一，消除各板块数字矛盾）：
- 基准品牌制：每个型号取一个基准品牌的价格序列（默认=第一个有历史数据的品牌）
- 可信数据过滤（不修改源文件）：
  * 排除 2026-07-27~08-24 的「周数据补全」推算点
  * 尾点与此前真实点中位数偏离 >±25% 视为 SKU 切换，废弃旧点（从最新重建基线）
- 涨跌窗口：日(d1)/周(d7)/月(d30)/季(d90)，跨度感知——数据不足时如实标注实际跨度
- 30 天振幅 → 波动率提示；自跟踪分位（周期温度计）
- 跌价预警：30 天累计跌幅 ≥15% 黄 / ≥25% 红（品类级，不含客户数据）
- 保理含义状态机：预付机会 / 应收机会 / 观望 / 风险 / 收紧

输出 metrics.json，前端与各脚本全部只读此文件。
"""
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

SCRIPT_DIR = Path(__file__).parent
STORAGE_FILE = SCRIPT_DIR / '_storage_history.json'
PASSIVE_FILE = SCRIPT_DIR / 'passive_history.json'
NEWS_FILE = SCRIPT_DIR / 'news_history.json'
OUTPUT_FILE = SCRIPT_DIR / 'metrics.json'

# 9-01「周数据补全」提交加入的推算点，非真实抓取
SYNTHETIC_DATES = {'2026-07-27', '2026-08-03', '2026-08-10', '2026-08-17', '2026-08-24'}
# 尾点偏离此前真实点中位数超过该比例 → 判定 SKU 切换，旧点不可比
SKU_SWITCH_TH = 0.25

WINDOW_LABELS = {'d1': '日', 'd7': '周', 'd30': '月', 'd90': '季'}
WINDOW_DAYS = {'d1': 1, 'd7': 7, 'd30': 30, 'd90': 90}

GROUPS = {
    'dram':            {'label': 'DRAM 现货',     'currency': '$', 'kw': r'DDR[45]|DRAM|内存颗粒'},
    'rdimm':           {'label': 'DDR5 服务器',   'currency': '$', 'kw': r'RDIMM|服务器内存|DDR5'},
    'lpddr':           {'label': 'LPDDR5X',       'currency': '$', 'kw': r'LPDDR|移动内存'},
    'enterprise_ssd':  {'label': '企业级SSD',     'currency': '$', 'kw': r'企业级SSD|eSSD|PCIe'},
    'consumer_ssd':    {'label': '消费级SSD',     'currency': '$', 'kw': r'消费级SSD|SSD'},
    'nand_wafer':      {'label': 'NAND Wafer',    'currency': '$', 'kw': r'NAND|Wafer|闪存|晶圆'},
    'MLCC':            {'label': 'MLCC 贴片电容', 'currency': '¥', 'kw': r'MLCC|贴片电容|电容'},
    '电阻':            {'label': '贴片电阻',      'currency': '¥', 'kw': r'电阻'},
    '电感':            {'label': '贴片电感',      'currency': '¥', 'kw': r'电感'},
    'PCB':             {'label': 'PCB 板材',      'currency': '¥', 'kw': r'PCB|覆铜板'},
}

# 保理含义阈值（业务规则，可调）
UP_TH = 3.0
DOWN_RISK_TH = -8.0
FLAT_TH = 3.0
ALERT_YELLOW = -15.0
ALERT_RED = -25.0
PCT_HIGH = 70
AMP_CAUTION = 15.0
AMP_AVOID = 25.0


def load_json(path, default):
    if path.exists():
        try:
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return default


def trust_series(raw_series):
    """raw_series: [(date, price)] → (可信序列, 说明)"""
    pts = [(d, p) for d, p in sorted(raw_series) if d not in SYNTHETIC_DATES and p]
    note = ''
    if len(pts) >= 2:
        prev = [p for d, p in pts[:-1]]
        med = sorted(prev)[len(prev) // 2]
        last = pts[-1][1]
        if med and abs(last / med - 1) > SKU_SWITCH_TH:
            pts = pts[-1:]
            note = '12-11 起口径修正（SKU 校验），历史点不可比，基线重建中'
    return pts, note


def pct_change(series, days):
    """返回 (pct, base_date, span_days)。窗口内无点则退化为与最早点比较（span 如实返回）。"""
    if len(series) < 2:
        return None, None, None
    latest_date, latest_price = series[-1]
    cutoff = (datetime.strptime(latest_date, '%Y-%m-%d') - timedelta(days=days)).strftime('%Y-%m-%d')
    base = None
    for d, p in series:
        if d <= cutoff:
            base = (d, p)
    if base is None:
        base = series[0]
    if not base[1]:
        return None, None, None
    span = (datetime.strptime(latest_date, '%Y-%m-%d') - datetime.strptime(base[0], '%Y-%m-%d')).days
    return (latest_price - base[1]) / base[1] * 100, base[0], span


def window_metrics(series):
    out = {}
    for key, days in WINDOW_DAYS.items():
        pct, base, span = pct_change(series, days)
        out[key] = {
            'pct': round(pct, 1) if pct is not None else None,
            'base': base,
            'span_days': span,
            'exact': span is not None and span <= days * 1.5,
        }
    return out


def amplitude_30d(series):
    cutoff = (datetime.strptime(series[-1][0], '%Y-%m-%d') - timedelta(days=30)).strftime('%Y-%m-%d')
    pts = [p for d, p in series if d >= cutoff and p]
    if len(pts) < 2:
        pts = [p for d, p in series if p]
    if not pts:
        return None
    lo, hi = min(pts), max(pts)
    return (hi - lo) / lo * 100 if lo else None


def percentile(series):
    pts = [p for d, p in series if p]
    if len(pts) < 2:
        return None
    cur = pts[-1]
    return round(sum(1 for p in pts if p <= cur) / len(pts) * 100, 1)


def news_signals(groups_kw):
    data = load_json(NEWS_FILE, {})
    items = data.get('items', [])
    cutoff = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')
    out = {g: {'shortage': [], 'volume': []} for g in groups_kw}
    for it in items:
        fa = (it.get('fetched_at') or '')[:10]
        if fa < cutoff:
            continue
        text = f"{it.get('title', '')} {it.get('desc', '')}"
        tags = set(it.get('tags') or [])
        for g, kw in groups_kw.items():
            if not re.search(kw, text, re.I):
                continue
            if '缺货' in tags or re.search(r'缺货|紧缺|供不应求|短缺', text):
                if len(out[g]['shortage']) < 3:
                    out[g]['shortage'].append(it.get('title', '')[:60])
            if '扩产' in tags or re.search(r'扩产|放量|产能提升|量产|投产', text):
                if len(out[g]['volume']) < 3:
                    out[g]['volume'].append(it.get('title', '')[:60])
    return out


def factoring_state(chg30, pct_rank, shortage):
    if chg30 is None:
        return ('观望', '数据积累中，暂按需推进', 'flat')
    if chg30 <= DOWN_RISK_TH:
        return ('风险', '持货方存货减值、现金流吃紧，盯存量、调降质押率', 'falling')
    if pct_rank is not None and pct_rank >= PCT_HIGH and chg30 < -FLAT_TH:
        return ('收紧', '高位回落，收紧新增、排查存量客户押品', 'high_pullback')
    if chg30 >= UP_TH:
        if shortage:
            return ('预付机会', '涨价+缺货，下游锁货意愿强，预付款/备货融资需求上升', 'up_shortage')
        return ('应收机会', '涨价+放量，上游订单旺、应收增长，保理标的充足', 'up_volume')
    if abs(chg30) < FLAT_TH:
        return ('观望', '横盘整理，按需推进，不新增敞口', 'flat')
    if pct_rank is not None and pct_rank >= PCT_HIGH:
        return ('收紧', '高位回落，收紧新增、排查存量客户押品', 'high_pullback')
    return ('观望', '小幅波动，按需推进，不新增敞口', 'flat')


def volatility_note(amp):
    if amp is None:
        return {'level': 'normal', 'text': '波动数据不足', 'ltv_cap': 100}
    if amp >= AMP_AVOID:
        return {'level': 'avoid', 'text': f'30天振幅 {amp:.0f}%，高波动，不建议做存货保理', 'ltv_cap': 0}
    if amp >= AMP_CAUTION:
        return {'level': 'caution', 'text': f'30天振幅 {amp:.0f}%，建议质押率上限 ≤60%', 'ltv_cap': 60}
    return {'level': 'normal', 'text': f'30天振幅 {amp:.0f}%，波动正常', 'ltv_cap': 100}


def alert_level(chg30):
    if chg30 is None:
        return 'none', ''
    if chg30 <= ALERT_RED:
        return 'red', f'30天累计跌幅 {chg30:.1f}%（红色预警线 {ALERT_RED}%）'
    if chg30 <= ALERT_YELLOW:
        return 'yellow', f'30天累计跌幅 {chg30:.1f}%（黄色预警线 {ALERT_YELLOW}%）'
    return 'none', ''


def make_item(item_id, name, group, brand, series, note, signals):
    price, as_of = series[-1][1], series[-1][0]
    w = window_metrics(series)
    amp = amplitude_30d(series)
    rank = percentile(series)
    chg30 = w['d30']['pct']
    shortage = bool(signals[group]['shortage'])
    label, text, state = factoring_state(chg30, rank, shortage)
    alv, alr = alert_level(chg30)
    return {
        'id': item_id,
        'name': name,
        'group': group,
        'group_label': GROUPS[group]['label'],
        'brand': brand,
        'price': price,
        'currency': GROUPS[group]['currency'],
        'as_of': as_of,
        'windows': w,
        'amplitude_30d': round(amp, 1) if amp is not None else None,
        'percentile': rank,
        'factoring': {'label': label, 'text': text, 'state': state},
        'alert': {'level': alv, 'reason': alr},
        'volatility': volatility_note(amp),
        'trust_note': note,
    }


def build():
    storage = load_json(STORAGE_FILE, {})
    passive = load_json(PASSIVE_FILE, {})
    items = []
    signals = news_signals({g: v['kw'] for g, v in GROUPS.items()})

    # 存储：单序列（真实周抓取，仅过滤推算日期以防万一）
    dates = sorted(storage.keys())
    for g in ['dram', 'rdimm', 'lpddr', 'enterprise_ssd', 'consumer_ssd', 'nand_wafer']:
        products = {}
        for d in dates:
            for name, price in (storage.get(d, {}).get(g) or {}).items():
                if d not in SYNTHETIC_DATES:
                    products.setdefault(name, []).append((d, price))
        for name, series in products.items():
            series.sort()
            if len(series) < 2:
                continue
            items.append(make_item(f'{g}:{name}', name, g, None, series, '', signals))

    # 阻容感/PCB：基准品牌制 + 可信过滤
    for g, cat in (passive.get('categories') or {}).items():
        if g not in GROUPS:
            continue
        for item_name, item in (cat.get('items') or {}).items():
            base_brand, base_series, base_note = None, None, ''
            for brand, bd in (item.get('brands') or {}).items():
                pts, note = trust_series([(h['date'], h['price']) for h in bd.get('history', [])])
                if len(pts) >= 1:
                    base_brand, base_series, base_note = brand, pts, note
                    break
            if not base_series or len(base_series) < 2:
                # 只有单点也输出（标注基线重建），否则榜单/预警会缺品种
                if base_series:
                    items.append(make_item(f'{g}:{item_name}', item_name, g, base_brand,
                                           base_series, base_note or '基线重建中（仅最新点）', signals))
                continue
            items.append(make_item(f'{g}:{item_name}', item_name, g, base_brand, base_series, base_note, signals))

    # 价差监控
    spreads = []
    by_id = {it['id']: it for it in items}
    contract = by_id.get('rdimm:DDR5 RDIMM 32GB')
    spot = by_id.get('dram:DDR5 16Gb Major')
    if contract and spot and spot['price']:
        spot_per_module = spot['price'] * 16
        spread = (contract['price'] - spot_per_module) / spot_per_module * 100
        spreads.append({
            'name': 'DDR5 32GB 合约价 vs 现货折算',
            'detail': f"合约 ${contract['price']:.0f} vs 现货折算 ${spot_per_module:.0f}（16Gb×16）",
            'spread_pct': round(spread, 1),
            'signal': '渠道抛压预警' if spread <= -10 else ('合约溢价正常' if spread >= 0 else '价差收窄，关注抛压'),
        })
    for g, cat in (passive.get('categories') or {}).items():
        if g not in GROUPS or g == 'PCB':
            continue
        for item_name, item in (cat.get('items') or {}).items():
            prices = []
            for brand, bd in (item.get('brands') or {}).items():
                pts, _ = trust_series([(h['date'], h['price']) for h in bd.get('history', [])])
                if pts:
                    prices.append(pts[-1][1])
            if len(prices) >= 2 and min(prices) > 0:
                spread = (max(prices) - min(prices)) / min(prices) * 100
                spreads.append({
                    'name': f'{item_name} 品牌价差',
                    'detail': f'各品牌 ¥{min(prices):.4g} ~ ¥{max(prices):.4g}',
                    'spread_pct': round(spread, 1),
                    'signal': '渠道抛压预警' if spread >= 30 else '价差正常',
                })

    # 跌价预警（品类级）
    group_alerts = {}
    for it in items:
        lv = it['alert']['level']
        if lv == 'none':
            continue
        g = it['group']
        cur = group_alerts.get(g)
        if cur is None or (lv == 'red' and cur['level'] == 'yellow'):
            group_alerts[g] = {
                'group': g,
                'group_label': it['group_label'],
                'level': lv,
                'chg30': it['windows']['d30']['pct'],
                'example_item': it['name'],
                'reason': it['alert']['reason'],
                'action': ('红色预警：只收不放、催缴保证金、重估押品货值'
                           if lv == 'red' else
                           '黄色预警：关注备货节奏、重估押品、控制新增敞口'),
            }
    alerts = sorted(group_alerts.values(), key=lambda a: (a['level'] != 'red', a['chg30'] or 0))

    # 今日要点（数字全部来自本表，带窗口标签）
    def usable(it):
        return it['windows']['d30']['pct'] is not None and not it.get('trust_note')
    ranked = sorted((it for it in items if usable(it)),
                    key=lambda it: abs(it['windows']['d30']['pct']), reverse=True)
    highlights = []
    for it in ranked[:5]:
        chg = it['windows']['d30']['pct']
        w = it['windows']['d30']
        span_txt = '' if w['exact'] else f"（实际跨度 {w['span_days']} 天）"
        brand_txt = f'（{it["brand"]}）' if it['brand'] else ''
        highlights.append({
            'title': f"{it['name']}{brand_txt} 月{('涨' if chg > 0 else '跌')}{abs(chg):.1f}%{span_txt}",
            'desc': (f"{it['name']} 现价 {it['currency']}{it['price']}（{it['as_of']}），"
                     f"30 天窗口 {chg:+.1f}%{span_txt}；"
                     f"{it['factoring']['label']}：{it['factoring']['text']}"),
            'tag': it['factoring']['label'] if it['factoring']['label'] != '观望' else ('涨价' if chg > 0 else '降价'),
        })

    result = {
        'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M'),
        'window_labels': WINDOW_LABELS,
        'items': items,
        'alerts': alerts,
        'highlights': highlights,
        'spreads': spreads,
        'signals': {g: {'shortage': s['shortage'], 'volume': s['volume']} for g, s in signals.items()},
    }
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return result


def main():
    print('📐 统一指标层 build_metrics.py')
    r = build()
    notes = sum(1 for it in r['items'] if it.get('trust_note'))
    print(f"  ✅ metrics.json：{len(r['items'])} 品种（{notes} 个口径重建中），"
          f"{len(r['alerts'])} 条跌价预警，{len(r['spreads'])} 条价差")
    for a in r['alerts']:
        icon = '🔴' if a['level'] == 'red' else '🟡'
        print(f"  {icon} [{a['group_label']}] 月{a['chg30']:+.1f}% — {a['action'][:14]}…")


if __name__ == '__main__':
    main()
