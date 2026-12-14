# -*- coding: utf-8 -*-
"""
半导体情报站 - 国际金融要点数据
================================

抓取宏观行情写入 macro.json，供新闻页顶部数据条展示：
- 美元指数 / 美元兑离岸人民币 / 费城半导体指数 / 道指 / 纳指 / 标普500（东方财富）
- USD/CNY 参考汇率（open.er-api）
- 美国 10 年期国债收益率（FRED DGS10）
"""
import json
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

SCRIPT_DIR = Path(__file__).parent
OUTPUT = SCRIPT_DIR / 'macro.json'
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}


def fetch_json(url, timeout=15):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8', 'replace'))


def fetch_text(url, timeout=15):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode('utf-8', 'replace')


def get_eastmoney():
    """东方财富全球行情：f2=最新价 f3=涨跌%"""
    secids = '100.UDI,133.USDCNH,251.SOX,100.DJIA,100.NDX,100.SPX'
    url = (f'https://push2.eastmoney.com/api/qt/ulist.np/get?fltt=2&secids={secids}'
           f'&fields=f2,f3,f12,f14')
    d = fetch_json(url)
    out = {}
    for it in (d.get('data') or {}).get('diff') or []:
        out[it['f12']] = {'name': it['f14'], 'value': it['f2'], 'change_pct': it['f3']}
    return out


def get_cny_ref():
    d = fetch_json('https://open.er-api.com/v6/latest/USD')
    return d.get('rates', {}).get('CNY')


def get_us10y():
    txt = ''
    for _ in range(2):
        try:
            txt = fetch_text('https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10', timeout=25)
            break
        except Exception:
            continue
    lines = [l for l in txt.strip().splitlines()[1:] if l and not l.endswith(',.')]
    if not lines:
        return None, None
    last = lines[-1].split(',')
    prev = lines[-2].split(',') if len(lines) >= 2 else last
    val = float(last[1])
    prev_val = float(prev[1])
    return val, round(val - prev_val, 2)  # 收益率用基点变化更直观


def main():
    print('🌍 国际金融要点数据')
    items = []
    try:
        em = get_eastmoney()
        order = [('UDI', '美元指数', ''), ('USDCNH', '美元/人民币(离岸)', ''),
                 ('SOX', '费城半导体', ''), ('DJIA', '道琼斯', ''),
                 ('NDX', '纳斯达克', ''), ('SPX', '标普500', '')]
        for code, label, unit in order:
            q = em.get(code)
            if q:
                items.append({'key': code, 'name': label, 'value': q['value'],
                              'change_pct': q['change_pct'], 'unit': unit})
        print(f'  ✅ 东货行情 {sum(1 for i in items)} 项')
    except Exception as e:
        print(f'  ❌ 东货行情失败: {e}')

    try:
        cny = get_cny_ref()
        if cny:
            items.append({'key': 'USDCNY_REF', 'name': 'USD/CNY 中间价', 'value': round(cny, 4),
                          'change_pct': None, 'unit': ''})
            print('  ✅ USD/CNY 参考汇率')
    except Exception as e:
        print(f'  ❌ 汇率失败: {e}')

    try:
        val, chg = get_us10y()
        if val is not None:
            items.append({'key': 'US10Y', 'name': '美债10Y收益率', 'value': val,
                          'change_pct': None, 'chg_abs': chg, 'unit': '%'})
            print(f'  ✅ 美债10Y {val}%（日变动 {chg:+.2f}）')
    except Exception as e:
        print(f'  ❌ 美债失败: {e}')

    data = {'updated_at': datetime.now().strftime('%Y-%m-%d %H:%M'), 'items': items}
    with open(OUTPUT, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f'  ✅ macro.json 已保存（{len(items)} 项）')


if __name__ == '__main__':
    main()
