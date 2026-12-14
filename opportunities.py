# -*- coding: utf-8 -*-
"""
半导体情报站 - 供应商机会池
===========================

- 六分池：存储模组 / MLCC代理 / 连接器 / PCB / 电源IC / 液冷散热
- 观察名单：全球/中国头部电子元器件分销商与模组厂（按营收排名）
- 新闻自动入库：命中「进入XX供应链 / 通过认证 / 扩产 / 投产 / 合作签约 / 备货囤货」
- 任何提及池内企业的新闻都挂到企业卡（看有无合作、囤货等新动向）
- 评分卡：扩产 / 新进供应链 / 账期拉长 / 订单爆发小资本 / 合作签约 / 备货囤货
  （命中 ≥2 标「优先跟进」）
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
    r'合作|签约|战略合作|框架协议|携手|备货|囤货|锁货|加单|急单|增加订单|'
    r'volume production|mass production|supply chain|certif|qualified|'
    r'design[- ]?win|ramp(?:ing)? up|capacity expansion|new (?:fab|plant)|'
    r'partnership|cooperation|agreement|MOU|stockpil|build.{0,8}inventor|'
    r'order surge|rush order', re.I)

# 信号模式
SIG_PATTERNS = {
    '扩产': re.compile(r'扩产|投产|量产|新建|ramp|expansion|new (?:fab|plant|line)', re.I),
    '新进供应链': re.compile(r'进入.{0,15}供应链|通过.{0,15}(认证|验证|导入)|supply chain|certif|design[- ]?win|qualified', re.I),
    '合作签约': re.compile(r'合作|签约|战略合作|框架协议|携手|partnership|cooperation|agreement|MOU', re.I),
    '备货囤货': re.compile(r'备货|囤货|锁货|加单|急单|增加订单|stockpil|build.{0,8}inventor|order surge|rush order', re.I),
}

# 品类分池关键词
POOL_KEYWORDS = [
    ('存储模组', re.compile(r'存储|模组|SSD|内存|DRAM|NAND|闪存|DDR', re.I)),
    ('MLCC代理', re.compile(r'MLCC|电容|被动元件|电阻|电感', re.I)),
    ('连接器', re.compile(r'连接器|接插件|端子|线束', re.I)),
    ('PCB', re.compile(r'PCB|覆铜板|线路板|HDI', re.I)),
    ('电源IC', re.compile(r'电源|PMIC|DrMOS|DC-DC|快充|充电IC', re.I)),
    ('液冷散热', re.compile(r'液冷|散热|热管理|导热|风冷', re.I)),
]

# 已知公司观察名单：名字 → (默认分池, 英文别名)
# 按行业地位/营收排名选取的头部电子元器件分销商与模组厂
WATCH_COMPANIES = {
    # ---- 全球头部分销（营收排名前列）----
    '大联大控股': ('存储模组', ['WPG Holdings', 'WPG']),
    '文晔科技': ('存储模组', ['WT Microelectronics', 'WT Micro']),
    '艾睿电子': ('连接器', ['Arrow Electronics', 'Arrow']),
    '安富利': ('连接器', ['Avnet']),
    '富昌电子': ('存储模组', ['Future Electronics']),
    '贸泽电子': ('MLCC代理', ['Mouser Electronics', 'Mouser']),
    'Digi-Key': ('MLCC代理', ['DigiKey', 'Digi Key']),
    '世平集团': ('电源IC', ['WPI']),
    # ---- 国内头部分销 ----
    '中电港': ('存储模组', ['CEC Port']),
    '深圳华强': ('MLCC代理', ['SZHQ', 'Huaqiang']),
    '力源信息': ('电源IC', ['Power2E', 'Litong']),
    '英唐智控': ('存储模组', ['Yitoa']),
    '香农芯创': ('存储模组', ['Shannon Semi']),
    '泰科源': ('MLCC代理', ['Teksource']),
    '好上好': ('连接器', ['Hoperun']),
    '雅创电子': ('电源IC', ['Yachuang']),
    # ---- 模组/制造 ----
    '江波龙': ('存储模组', ['Longsys']),
    '佰维存储': ('存储模组', ['BIWIN']),
    '德明利': ('存储模组', ['DMGL', 'Demingli']),
    '朗科科技': ('存储模组', ['Netac']),
    '兆易创新': ('存储模组', ['GigaDevice']),
    '澜起科技': ('存储模组', ['Montage']),
    # ---- MLCC / 被动 ----
    '三环集团': ('MLCC代理', ['CCTC']),
    '风华高科': ('MLCC代理', ['Fenghua']),
    '洁美科技': ('MLCC代理', ['Jiemei']),
    '微容科技': ('MLCC代理', ['WeiRong']),
    '村田': ('MLCC代理', ['Murata']),
    '三星电机': ('MLCC代理', ['Samsung Electro-Mechanics', 'SEMCO']),
    '国巨': ('MLCC代理', ['Yageo']),
    '太阳诱电': ('MLCC代理', ['Taiyo Yuden']),
    # ---- 连接器 ----
    '立讯精密': ('连接器', ['Luxshare']),
    '中航光电': ('连接器', ['JONHON']),
    '意华股份': ('连接器', ['Yihua']),
    '电连技术': ('连接器', ['Deren']),
    '瑞可达': ('连接器', ['Recodeal']),
    # ---- PCB ----
    '沪电股份': ('PCB', ['WUS Printed Circuit']),
    '深南电路': ('PCB', ['SCC']),
    '生益科技': ('PCB', ['Shengyi']),
    '景旺电子': ('PCB', ['Kinwong']),
    '胜宏科技': ('PCB', ['Victory Giant']),
    '鹏鼎控股': ('PCB', ['ZDT']),
    # ---- 电源IC ----
    '杰华特': ('电源IC', ['Joulwatt']),
    '芯朋微': ('电源IC', ['Chipown']),
    '南芯科技': ('电源IC', ['Southchip']),
    '晶丰明源': ('电源IC', ['Bright Power']),
    # ---- 液冷散热 ----
    '英维克': ('液冷散热', ['Envicool']),
    '高澜股份': ('液冷散热', ['Gaolan']),
    '申菱环境': ('液冷散热', ['Shenling']),
    '飞荣达': ('液冷散热', ['FRD']),
    '双鸿科技': ('液冷散热', ['Auras']),
    '奇鋐科技': ('液冷散热', ['AVC']),
    # ---- 产业链龙头（动向观察：合作/囤货/价格信号源）----
    'SK海力士': ('存储模组', ['SK hynix', 'Hynix']),
    '三星电子': ('存储模组', ['Samsung Electronics']),
    '美光科技': ('存储模组', ['Micron']),
    '台积电': ('PCB', ['TSMC']),
    '英伟达': ('存储模组', ['Nvidia', 'NVDA']),
    '英特尔': ('电源IC', ['Intel']),
    '超威半导体': ('电源IC', ['AMD']),
    '高通': ('连接器', ['Qualcomm']),
    '联发科': ('连接器', ['MediaTek']),
    '意法半导体': ('电源IC', ['STMicroelectronics', 'STMicro']),
    '英飞凌': ('电源IC', ['Infineon']),
    '德州仪器': ('电源IC', ['Texas Instruments', 'TI']),
    '恩智浦': ('连接器', ['NXP']),
    '安世半导体': ('连接器', ['Nexperia']),
    '索尼半导体': ('存储模组', ['Sony Semiconductor']),
    '铠侠': ('存储模组', ['Kioxia']),
    '西部数据': ('存储模组', ['Western Digital', 'WD']),
    '闪迪': ('存储模组', ['SanDisk']),
    '苹果': ('MLCC代理', ['Apple']),
    '华为': ('MLCC代理', ['Huawei']),
    '小米集团': ('MLCC代理', ['Xiaomi']),
}

# 种子画像（营收区间/适配场景为业务经验判断，可手动维护修正）
SEED_PROFILES = {
    '大联大控股': {'主营': '全球第一大元器件分销（综合线）', '营收区间': '年营收2000亿新台币级', '适配场景': '应收保理·跨境结算'},
    '文晔科技': {'主营': '全球前四元器件分销（综合线）', '营收区间': '年营收2000亿新台币级', '适配场景': '应收保理'},
    '艾睿电子': {'主营': '全球前二元器件分销（综合线）', '营收区间': '年营收$250亿+', '适配场景': '跨境应收'},
    '安富利': {'主营': '全球前三元器件分销（综合线）', '营收区间': '年营收$200亿+', '适配场景': '跨境应收'},
    '富昌电子': {'主营': '全球前五元器件分销（综合线）', '营收区间': '年营收百亿加元级', '适配场景': '应收保理'},
    '中电港': {'主营': '国内最大本土元器件分销平台', '营收区间': '年营收百亿人民币级', '适配场景': '应收保理·库存融资'},
    '深圳华强': {'主营': '国内头部元器件分销+电子市场', '营收区间': '年营收百亿人民币级', '适配场景': '应收保理'},
    '香农芯创': {'主营': '存储芯片分销（SK海力士核心代理）', '营收区间': '年营收百亿人民币级', '适配场景': '预付款+库存融资'},
    '英唐智控': {'主营': '电子元器件分销+半导体设计', '营收区间': '年营收50亿级', '适配场景': '应收保理'},
    '力源信息': {'主营': '电子元器件代理（电源/信号链）', '营收区间': '年营收50亿级', '适配场景': '应收保理'},
    '泰科源': {'主营': '被动元件/连接器代理', '营收区间': '年营收十亿级', '适配场景': '应收保理'},
    '好上好': {'主营': '电子元器件分销（连接器/被动）', '营收区间': '年营收十亿级', '适配场景': '应收保理'},
    '雅创电子': {'主营': '车规/工业元器件代理', '营收区间': '年营收十亿级', '适配场景': '应收保理'},
    '江波龙': {'主营': '存储模组品牌（FORELEXAR）', '营收区间': '年营收百亿人民币级', '适配场景': '库存融资·应收保理'},
    '佰维存储': {'主营': '存储模组/嵌入式存储', '营收区间': '年营收50亿级', '适配场景': '库存融资'},
    '德明利': {'主营': '存储主控+模组', '营收区间': '年营收30亿级', '适配场景': '库存融资'},
    # 产业链龙头：观察合作/囤货/价格动向（非直接保理对象）
    'SK海力士': {'主营': 'DRAM/NAND/HBM 原厂', '适配场景': '观察：原厂价格与产能动向'},
    '三星电子': {'主营': '存储/终端 原厂', '适配场景': '观察：原厂价格与产能动向'},
    '美光科技': {'主营': 'DRAM/NAND 原厂', '适配场景': '观察：原厂价格与产能动向'},
    '台积电': {'主营': '晶圆代工龙头', '适配场景': '观察：产能与需求风向'},
    '英伟达': {'主营': 'AI GPU 龙头', '适配场景': '观察：AI 需求与供应链动向'},
    '铠侠': {'主营': 'NAND 原厂', '适配场景': '观察：原厂价格与产能动向'},
    '西部数据': {'主营': 'HDD/存储原厂', '适配场景': '观察：原厂价格与产能动向'},
    '华为': {'主营': '终端/ICT 龙头', '适配场景': '观察：终端需求与国产供应链'},
    '小米集团': {'主营': '终端龙头', '适配场景': '观察：终端需求与备货信号'},
}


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


SIGNAL_KEYS = ['扩产', '新进供应链', '合作签约', '备货囤货', '账期拉长', '订单爆发小资本']


def score(company):
    sig = company.get('signals', {})
    n = sum(1 for k in SIGNAL_KEYS if sig.get(k))
    company['score'] = n
    company['priority'] = n >= 2
    hits = company.get('news_hits', [])
    company['last_news'] = max((h.get('date', '') for h in hits), default='')
    return company


def guess_pool(text):
    for pool, pat in POOL_KEYWORDS:
        if pat.search(text):
            return pool
    return None


def extract_company(title, title_zh='', full_text=''):
    """名单优先（全称/英文别名，标题+正文全文匹配）；兜底正则只看标题且收紧"""
    text = f"{title} {title_zh} {full_text}"
    for name, (_, aliases) in WATCH_COMPANIES.items():
        if name in text:
            return name
        for a in aliases:
            if re.search(r'\b' + re.escape(a) + r'\b', text, re.I):
                return name
    # 兜底：只从标题提取形如「XX科技/电子/半导体/集团…」的公司名（非贪婪、后缀收紧）
    m = re.search(r'([一-龥]{2,6}?(?:科技|电子|半导体|集团|股份|实业|精密|材料|光学|通信))',
                  title_zh or title)
    return m.group(1) if m else None


def ensure_entry(data, by_name, name, hint_text=''):
    entry = by_name.get(name)
    if entry is not None:
        return entry
    pool = WATCH_COMPANIES.get(name, (guess_pool(hint_text) or guess_pool(name) or '存储模组', []))[0]
    profile = dict(SEED_PROFILES.get(name, {'主营': '', '下游': '', '营收区间': '', '账期': '', '适配场景': ''}))
    entry = {
        'id': name, 'name': name, 'pool': pool,
        'profile': profile,
        'signals': {k: False for k in SIGNAL_KEYS},
        'news_hits': [], 'notes': '',
        'source': 'seed' if name in SEED_PROFILES else ('watchlist' if name in WATCH_COMPANIES else 'news'),
    }
    score(entry)
    data['companies'].append(entry)
    by_name[name] = entry
    return entry


def build_digest(entry):
    """企业动态摘要：近几条新闻标题+要点串成一段，附信号结论"""
    hits = entry.get('news_hits', [])[:3]
    if not hits:
        return ''
    parts = []
    for h in hits:
        seg = f"{h.get('date', '')} {h.get('title', '')}"
        desc = (h.get('desc') or '').strip()
        if desc:
            seg += f"——{desc[:60]}"
        parts.append(seg)
    sigs = [k for k, v in (entry.get('signals') or {}).items() if v]
    sig_txt = f"。综合信号：{'、'.join(sigs)}" if sigs else ''
    return '近期动态：' + '；'.join(parts) + sig_txt


def intake_news():
    """扫描新闻归档：模式命中入库 + 任何提及企业新闻挂卡 + 信号标记"""
    data = load()
    by_name = {c['name']: c for c in data.get('companies', [])}

    # 名单企业预入池（带画像）
    for name in list(WATCH_COMPANIES.keys()) + list(SEED_PROFILES.keys()):
        ensure_entry(data, by_name, name)

    news = {}
    try:
        with open(NEWS_FILE, 'r', encoding='utf-8') as f:
            news = json.load(f)
    except Exception:
        pass

    added = 0
    for it in news.get('items', []):
        title = it.get('title', '')
        title_zh = it.get('title_zh', '')
        text = f"{title} {title_zh} {it.get('desc', '')}"
        hit_pattern = bool(INTAKE_PATTERNS.search(text))
        name = extract_company(title, title_zh, full_text=text)
        if not name:
            continue
        known = name in WATCH_COMPANIES or name in SEED_PROFILES
        if not known:
            # 名单外企业：必须同时命中入库模式 + 元器件品类关键词，防止无关企业混入
            if not hit_pattern or not guess_pool(text):
                continue
        if not hit_pattern and name not in by_name:
            continue  # 非模式新闻只为已入池企业挂动态

        entry = ensure_entry(data, by_name, name, hint_text=text)
        if entry['source'] == 'news' and hit_pattern and not entry.get('_sealed'):
            added += 1
            entry['_sealed'] = True  # 只计一次新增

        for key, pat in SIG_PATTERNS.items():
            if pat.search(text):
                entry['signals'][key] = True

        if not any(h.get('link') == it.get('link') for h in entry['news_hits']):
            entry['news_hits'].append({
                'date': (it.get('fetched_at') or '')[:10],
                'title': title_zh or title[:80],
                'desc': (it.get('desc_zh') or it.get('desc') or '')[:100],
                'link': it.get('link', ''),
                'source': it.get('source', ''),
            })
            entry['news_hits'].sort(key=lambda h: h.get('date', ''), reverse=True)
            entry['news_hits'] = entry['news_hits'][:5]
        score(entry)

    for c in data['companies']:
        c.pop('_sealed', None)
        score(c)
        c['news_digest'] = build_digest(c)
    # 排序：优先跟进置顶 → 最近有新闻在前 → 评分高在前
    data['companies'].sort(key=lambda c: (c.get('last_news') or '', c.get('score', 0)), reverse=True)
    data['companies'].sort(key=lambda c: not c.get('priority'))
    save(data)
    return added, len(data['companies'])


def main():
    print('🎯 供应商机会池')
    added, total = intake_news()
    print(f'  ✅ 池内共 {total} 家（本次新增 {added} 家）')
    for c in load()['companies'][:8]:
        star = '⭐' if c.get('priority') else '  '
        news_line = c['news_hits'][0]['title'][:28] if c.get('news_hits') else '—'
        print(f"  {star} {c['name']}（{c['pool']}，{c.get('score', 0)} 信号）最新动态: {news_line}")


if __name__ == '__main__':
    main()
