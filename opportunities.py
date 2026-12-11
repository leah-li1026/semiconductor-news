# -*- coding: utf-8 -*-
"""
半导体情报站 - 供应商机会池
===========================

- 六分池：存储模组 / MLCC代理 / 连接器 / PCB / 电源IC / 液冷散热
- 新闻自动入库：命中「进入XX供应链 / 通过认证 / 扩产 / 投产」模式的条目
- 评分卡：扩产 / 新进供应链 / 账期拉长 / 订单爆发但注册资本小，命中 ≥2 标「优先跟进」
- 画像字段（主营/下游/营收/账期/适配场景）支持手动维护，新闻只增不覆盖

输出 opportunities.json。
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

SCRIPT_DIR = Path(__file__).parent
OPP_FILE = SCRIPT_DIR / 'opportunities.json'
NEWS_FILE = SCRIPT_DIR / 'news_history.json'

POOLS = ['存储模组', 'MLCC代理', '连接器', 'PCB', '电源IC', '液冷散热']

# 新闻入库触发模式（中英双语）
INTAKE_PATTERNS = re.compile(
    r'进入.{0,15}供应链|通过.{0,15}(认证|验证|导入)|导入.{0,10}(平台|供应链|体系)|'
    r'扩产|投产|量产|新建.{0,10}(厂|产线|基地)|获得.{0,10}订单|中标|'
    r'volume production|mass production|supply chain|certif|qualified|'
    r'design[- ]?win|ramp(?:ing)? up|capacity expansion|new (?:fab|plant)', re.I)

# 品类分池关键词
POOL_KEYWORDS = [
    ('存储模组', re.compile(r'存储|模组|SSD|内存|DRAM|NAND|闪存|DDR', re.I)),
    ('MLCC代理', re.compile(r'MLCC|电容|被动元件|电阻|电感', re.I)),
    ('连接器', re.compile(r'连接器|接插件|端子|线束', re.I)),
    ('PCB', re.compile(r'PCB|覆铜板|线路板|HDI', re.I)),
    ('电源IC', re.compile(r'电源|PMIC|DrMOS|DC-DC|快充|充电IC', re.I)),
    ('液冷散热', re.compile(r'液冷|散热|热管理|导热|风冷', re.I)),
]

# 已知公司观察名单（名字 → 默认分池），新闻命中即入库
WATCH_COMPANIES = {
    '江波龙': '存储模组', '佰维存储': '存储模组', '德明利': '存储模组', '朗科科技': '存储模组',
    '兆易创新': '存储模组', '澜起科技': '存储模组', '聚辰股份': '存储模组', '香农芯创': '存储模组',
    '三环集团': 'MLCC代理', '风华高科': 'MLCC代理', '洁美科技': 'MLCC代理', '微容科技': 'MLCC代理',
    '宇阳科技': 'MLCC代理', '达利凯普': 'MLCC代理',
    '立讯精密': '连接器', '中航光电': '连接器', '意华股份': '连接器', '电连技术': '连接器',
    '瑞可达': '连接器', '鼎通科技': '连接器',
    '沪电股份': 'PCB', '深南电路': 'PCB', '生益科技': 'PCB', '景旺电子': 'PCB',
    '胜宏科技': 'PCB', '鹏鼎控股': 'PCB', '建滔积层板': 'PCB',
    '杰华特': '电源IC', '芯朋微': '电源IC', '必易微': '电源IC', '南芯科技': '电源IC',
    '晶丰明源': '电源IC', '力芯微': '电源IC',
    '英维克': '液冷散热', '高澜股份': '液冷散热', '申菱环境': '液冷散热',
    '飞荣达': '液冷散热', '中石科技': '液冷散热', '双鸿科技': '液冷散热',
}

# 需要重点跟踪的代理/供应链企业（种子，画像手动维护）
SEED_COMPANIES = [
    {'name': '深圳天午', 'pool': 'MLCC代理', 'profile': {'主营': '被动元器件代理', '适配场景': '应收保理'}},
    {'name': '香港振华', 'pool': '存储模组', 'profile': {'主营': '芯片代理', '适配场景': '跨境应收'}},
    {'name': '思诺信', 'pool': '存储模组', 'profile': {'主营': '存储/元器件分销', '适配场景': '预付款+库存融资'}},
    {'name': '天河星', 'pool': '存储模组', 'profile': {'主营': '存储/连接器代理', '适配场景': '应收保理'}},
    {'name': '威健实业', 'pool': '连接器', 'profile': {'主营': '元器件代理', '适配场景': '跨境结算+应收融资'}},
]

# 公司名通用模式（标题中）
COMPANY_RE = re.compile(
    r'([一-龥A-Za-z]{2,12}(?:科技|电子|半导体|微|精密|实业|股份|集团|材料|光学|通信|智能))')


def load():
    if OPP_FILE.exists():
        try:
            with open(OPP_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return {'updated_at': '', 'companies': []}


def save(data):
    data['updated_at'] = datetime.now().strftime('%Y-%m-%d %H:%M')
    with open(OPP_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def score(company):
    sig = company.get('signals', {})
    n = sum(1 for v in sig.values() if v)
    company['score'] = n
    company['priority'] = n >= 2
    return company


def guess_pool(text):
    for pool, pat in POOL_KEYWORDS:
        if pat.search(text):
            return pool
    return None


def extract_company(title):
    for name in WATCH_COMPANIES:
        if name in title:
            return name
    m = COMPANY_RE.search(title)
    return m.group(1) if m else None


def intake_news():
    """扫描新闻归档，命中模式的条目自动入库/更新评分信号"""
    data = load()
    by_name = {c['name']: c for c in data.get('companies', [])}

    # 种子企业先入池
    for seed in SEED_COMPANIES:
        if seed['name'] not in by_name:
            entry = {
                'id': seed['name'],
                'name': seed['name'],
                'pool': seed['pool'],
                'profile': seed['profile'],
                'signals': {'扩产': False, '新进供应链': False, '账期拉长': False, '订单爆发小资本': False},
                'news_hits': [],
                'notes': '',
                'source': 'seed',
            }
            score(entry)
            data['companies'].append(entry)
            by_name[seed['name']] = entry

    news = {}
    try:
        with open(NEWS_FILE, 'r', encoding='utf-8') as f:
            news = json.load(f)
    except Exception:
        pass

    added = 0
    for it in news.get('items', []):
        title = it.get('title', '')
        if not INTAKE_PATTERNS.search(title):
            continue
        name = extract_company(title)
        if not name:
            continue
        pool = WATCH_COMPANIES.get(name) or guess_pool(title) or guess_pool(it.get('desc', ''))
        if not pool:
            continue

        entry = by_name.get(name)
        if entry is None:
            entry = {
                'id': name, 'name': name, 'pool': pool,
                'profile': {'主营': '', '下游': '', '营收区间': '', '账期': '', '适配场景': ''},
                'signals': {'扩产': False, '新进供应链': False, '账期拉长': False, '订单爆发小资本': False},
                'news_hits': [], 'notes': '', 'source': 'news',
            }
            data['companies'].append(entry)
            by_name[name] = entry
            added += 1

        if re.search(r'扩产|投产|量产|新建|ramp|expansion|new (?:fab|plant|line)', title, re.I):
            entry['signals']['扩产'] = True
        if re.search(r'进入.{0,15}供应链|通过.{0,15}(认证|验证|导入)|supply chain|certif|design[- ]?win|qualified', title, re.I):
            entry['signals']['新进供应链'] = True

        # 新闻命中去重（按链接）
        if not any(h.get('link') == it.get('link') for h in entry['news_hits']):
            entry['news_hits'].append({
                'date': (it.get('fetched_at') or '')[:10],
                'title': title[:80],
                'link': it.get('link', ''),
                'source': it.get('source', ''),
            })
            entry['news_hits'] = entry['news_hits'][-8:]
        score(entry)

    data['companies'].sort(key=lambda c: (not c.get('priority'), -c.get('score', 0), c['name']))
    save(data)
    return added, len(data['companies'])


def main():
    print('🎯 供应商机会池')
    added, total = intake_news()
    print(f'  ✅ 新闻命中入库 {added} 家，池内共 {total} 家')
    for c in load()['companies']:
        if c.get('priority'):
            print(f"  ⭐ 优先跟进: {c['name']}（{c['pool']}，{c['score']} 项信号）")


if __name__ == '__main__':
    main()
