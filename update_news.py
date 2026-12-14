# -*- coding: utf-8 -*-
"""
半导体情报站 - 新闻抓取归档
===========================

从 RSS 源抓取新闻，按「国内产业 / 国际产业 / 国内金融 / 国际金融」四象限分类，
归档到 news_history.json（按链接去重，保留 90 天），并生成每日 AI 要点摘要。

用法：
  python update_news.py                # 抓取 + 归档 + 生成摘要
  python update_news.py --show         # 查看当前归档统计

环境变量（可选，用于 AI 每日要点）：
  LLM_API_KEY   - API 密钥
  LLM_BASE_URL  - API 端点（默认 https://api.openai.com/v1）
  LLM_MODEL     - 模型名（默认 gpt-4o-mini）
"""
import hashlib
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path

import requests

# Windows 控制台默认 GBK，输出 emoji 会崩
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

SCRIPT_DIR = Path(__file__).parent
HISTORY_FILE = SCRIPT_DIR / 'news_history.json'
KEEP_DAYS = 90

USER_AGENT = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')

# ============================================================
# 新闻源配置
# region: domestic(国内) / international(国际)
# domain: industry(产业) / finance(金融)
# ============================================================
SOURCES = [
    # ---- 国内产业 ----
    {'name': '36氪快讯', 'url': 'https://rsshub.rssforever.com/36kr/newsflashes',
     'region': 'domestic', 'domain': 'industry', 'icon': '🚀',
     'mirror': 'https://hub.slarker.me/36kr/newsflashes'},
    {'name': 'IT之家', 'url': 'https://www.ithome.com/rss/',
     'region': 'domestic', 'domain': 'industry', 'icon': '📡'},
    # ---- 国际产业 ----
    {'name': 'Semiconductor Engineering', 'url': 'https://semiengineering.com/feed/',
     'region': 'international', 'domain': 'industry', 'icon': '⚙️'},
    {'name': "Tom's Hardware", 'url': 'https://www.tomshardware.com/feeds/all',
     'region': 'international', 'domain': 'industry', 'icon': '🔧'},
    # ---- 国内金融 ----
    {'name': '财新', 'url': 'https://rsshub.rssforever.com/caixin/latest',
     'region': 'domestic', 'domain': 'finance', 'icon': '💰'},
    {'name': '金十数据', 'url': 'https://rsshub.rssforever.com/jin10',
     'region': 'domestic', 'domain': 'finance', 'icon': '⚡'},
    # ---- 国际金融 ----
    {'name': '美联储', 'url': 'https://www.federalreserve.gov/feeds/press_all.xml',
     'region': 'international', 'domain': 'finance', 'icon': '🏛️'},
]

# 金融关键词（命中则 domain 强制为 finance）
FINANCE_KEYWORDS = re.compile(
    r'美联储|加息|降息|利率|汇率|央行|国债|收益率|GDP|CPI|PPI|通胀|通缩|'
    r'货币政策|财政政策|美元|人民币|欧元|日元|股市|美股|A股|港股|'
    r'纳斯达克|标普|道琼斯|费城半导体|债券|融资|IPO|市值|财报|营收指引|'
    r'Fed|FOMC|rate hike|rate cut|inflation|CPI|GDP|Wall Street|S&P|Nasdaq',
    re.I)

# 半导体/电子产业关键词（泛科技源过滤无关内容用）
SEMI_KEYWORDS = re.compile(
    r'半导体|芯片|存储|DRAM|NAND|SSD|HBM|MLCC|电阻|电感|PCB|晶圆|'
    r'台积电|三星|海力士|SK Hynix|美光|Micron|英伟达|Nvidia|AMD|Intel|高通|'
    r'ASML|光刻|制程|封装|DDR\d|LPDDR|内存|闪存|GPU|CPU|AI芯片|'
    r'服务器|数据中心|消费电子|汽车电子|面板|被动元件|连接器|功率器件|'
    r'半导体|semiconductor|chip|memory|wafer|foundry|lithography', re.I)

# 泛科技源：产业类条目须命中上面的关键词才保留（金融类不受限）
GENERAL_SOURCES = {'IT之家', "Tom's Hardware", '36氪快讯'}

# 国内性关键词（用于金十这类混合源拆分国内/国际）
DOMESTIC_KEYWORDS = re.compile(
    r'中国|国内|央行|国务院|工信部|发改委|人民币|A股|沪深|港股通|内地|'
    r'上海|北京|深圳|江苏|广东|国产|华为|中芯|长鑫|长江存储|兆易', re.I)
INTERNATIONAL_KEYWORDS = re.compile(
    r'美国|美联储|欧洲|欧央行|日本|日央行|韩国|英国|德国|全球|海外|'
    r'美股|纳斯达克|标普|道琼斯|白宫|特朗普|关税|Fed|ECB|BOJ', re.I)

TAG_RULES = [
    ('涨价', re.compile(r'涨价|提价|涨|调涨|价格上调', re.I)),
    ('缺货', re.compile(r'缺货|紧缺|供不应求|短缺|交期', re.I)),
    ('降价', re.compile(r'降价|跌价|价格下调|下滑', re.I)),
    ('AI', re.compile(r'\bAI\b|人工智能|大模型|算力|HBM|GPU', re.I)),
    ('存储', re.compile(r'DRAM|NAND|SSD|存储|内存|闪存|HBM|DDR', re.I)),
    ('政策', re.compile(r'政策|补贴|管制|制裁|出口管制|法案', re.I)),
    ('美联储', re.compile(r'美联储|Fed|FOMC|加息|降息', re.I)),
    ('扩产', re.compile(r'扩产|产能|建厂|投产|资本开支', re.I)),
    ('财报', re.compile(r'财报|营收|净利|毛利|业绩|指引', re.I)),
]


def load_history():
    if HISTORY_FILE.exists():
        try:
            with open(HISTORY_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return {'last_update': '', 'items': [], 'daily_summary': {}, 'sources_health': {}}


def save_history(data):
    with open(HISTORY_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"  [OK] 已保存 {HISTORY_FILE.name}（{len(data.get('items', []))} 条归档）")


def item_id(link, title):
    raw = (link or '') + '|' + (title or '')
    return hashlib.md5(raw.encode('utf-8')).hexdigest()[:12]


def norm_title(t):
    return re.sub(r'[^\w一-龥]', '', (t or '').lower())


def title_sim(a, b):
    """标题二元字组相似度（事件级去重：同一事件多源转载只留一条）"""
    a, b = norm_title(a), norm_title(b)
    if not a or not b:
        return 0.0
    ga = {a[i:i + 2] for i in range(len(a) - 1)} or {a}
    gb = {b[i:i + 2] for i in range(len(b) - 1)} or {b}
    return len(ga & gb) / len(ga | gb)


def parse_feed(xml_text):
    """兼容 RSS 2.0 / Atom，返回 [{title, link, desc, pub_date}]"""
    items = []
    # 去掉 BOM 与首部空白（美联储等源带 UTF-8 BOM，直接解析会挂）
    xml_text = (xml_text or '').lstrip('﻿').strip()
    if not xml_text:
        return items
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return items

    ns = {'atom': 'http://www.w3.org/2005/Atom'}

    # RSS 2.0
    for it in root.iter('item'):
        title = (it.findtext('title') or '').strip()
        link = (it.findtext('link') or '').strip()
        desc = (it.findtext('description') or '').strip()
        pub = (it.findtext('pubDate') or '').strip()
        if title:
            items.append({'title': title, 'link': link, 'desc': desc, 'pub_date': pub})

    # Atom
    if not items:
        for it in root.findall('atom:entry', ns):
            title = (it.findtext('atom:title', '', ns) or '').strip()
            link_el = it.find('atom:link', ns)
            link = link_el.get('href', '') if link_el is not None else ''
            desc = (it.findtext('atom:summary', '', ns) or
                    it.findtext('atom:content', '', ns) or '').strip()
            pub = (it.findtext('atom:updated', '', ns) or
                   it.findtext('atom:published', '', ns) or '').strip()
            if title:
                items.append({'title': title, 'link': link, 'desc': desc, 'pub_date': pub})
    return items


def fetch_source(src):
    urls = [src['url']] + ([src['mirror']] if src.get('mirror') else [])
    for url in urls:
        try:
            r = requests.get(url, headers={'User-Agent': USER_AGENT}, timeout=20)
            if r.status_code == 200 and r.content:
                raw = r.content
                if raw.startswith(b'\xef\xbb\xbf'):
                    raw = raw[3:]
                text = raw.decode('utf-8', errors='replace')
                items = parse_feed(text)
                if items:
                    return items, 'ok'
        except Exception as e:
            last_err = str(e)[:80]
            continue
    return [], locals().get('last_err', 'fetch_failed')


def classify(src, title, desc):
    """返回 (region, domain, tags)"""
    text = f"{title} {desc}"
    domain = 'finance' if FINANCE_KEYWORDS.search(text) else src['domain']

    region = src['region']
    if src['domain'] == 'finance' and src['name'] == '金十数据':
        # 混合源：按关键词拆国内/国际
        if INTERNATIONAL_KEYWORDS.search(text) and not DOMESTIC_KEYWORDS.search(text):
            region = 'international'
        elif DOMESTIC_KEYWORDS.search(text):
            region = 'domestic'

    tags = [name for name, pat in TAG_RULES if pat.search(title)]
    return region, domain, tags[:3]


def clean_desc(html_text, limit=160):
    text = re.sub(r'<[^>]*>', ' ', html_text or '')
    text = re.sub(r'\s+', ' ', text).strip()
    return text[:limit]


CJK_RE = re.compile(r'[一-龥]')


def has_cjk(text):
    return bool(CJK_RE.search(text or ''))


def translate_text(text):
    """英译中（谷歌翻译接口，失败返回原文）。"""
    if not text or has_cjk(text):
        return text
    try:
        import urllib.parse
        q = urllib.parse.quote(text[:500])
        url = ('https://translate.googleapis.com/translate_a/single'
               f'?client=gtx&sl=auto&tl=zh-CN&dt=t&q={q}')
        r = requests.get(url, headers={'User-Agent': USER_AGENT}, timeout=15)
        data = r.json()
        out = ''.join(seg[0] for seg in data[0] if seg and seg[0])
        return out or text
    except Exception:
        return text


def scrape_all():
    """抓取所有源，返回新条目列表与源健康状态"""
    hist = load_history().get('items', [])
    existing_ids = {it.get('id') for it in hist}
    # 近 14 天的标题池，用于事件级去重（同一事件多源转载只留一条）
    cutoff14 = (datetime.now() - timedelta(days=14)).strftime('%Y-%m-%d')
    recent_titles = [it.get('title', '') for it in hist if (it.get('fetched_at') or '')[:10] >= cutoff14]
    new_items = []
    health = {}
    for src in SOURCES:
        print(f"  📡 {src['name']} ...", end=' ', flush=True)
        items, status = fetch_source(src)
        health[src['name']] = status if not items else 'ok'
        count = 0
        for it in items[:20]:
            iid = item_id(it['link'], it['title'])
            if iid in existing_ids:
                continue
            region, domain, tags = classify(src, it['title'], it['desc'])
            # 泛科技源的产业条目：不相关的直接丢（金融类不受限）
            if (src['name'] in GENERAL_SOURCES and domain == 'industry'
                    and not SEMI_KEYWORDS.search(f"{it['title']} {it['desc']}")):
                continue
            # 金融源里的社会/杂讯：既非金融也非半导体的丢弃
            if (src['domain'] == 'finance' and domain == 'industry'
                    and not SEMI_KEYWORDS.search(f"{it['title']} {it['desc']}")):
                continue
            # 事件级去重：与近期任一条标题相似度 >0.55 视为同一事件转载
            if any(title_sim(it['title'], t) > 0.55 for t in recent_titles):
                continue
            new_items.append({
                'id': iid,
                'title': it['title'][:120],
                'desc': clean_desc(it['desc']),
                'link': it['link'] or '#',
                'source': src['name'],
                'icon': src['icon'],
                'region': region,
                'domain': domain,
                'tags': tags,
                'pub_date': it['pub_date'],
                'fetched_at': datetime.now().strftime('%Y-%m-%d %H:%M'),
            })
            existing_ids.add(iid)
            recent_titles.append(it['title'])
            # 英文条目翻成中文（展示用，原文保留）
            title_zh = translate_text(it['title'])
            desc_zh = translate_text(clean_desc(it['desc'])) if title_zh != it['title'] else clean_desc(it['desc'])
            new_items[-1]['title_zh'] = title_zh
            new_items[-1]['desc_zh'] = desc_zh
            count += 1
        print(f"{'✅' if items else '❌'} 新增 {count} 条")
    return new_items, health


def backfill_translations(data, limit=30):
    """补译近期未翻译的历史条目（每次限量，逐步自愈）"""
    done = 0
    for it in data.get('items', []):
        if done >= limit:
            break
        if it.get('title_zh') or has_cjk(it.get('title', '')):
            continue
        it['title_zh'] = translate_text(it['title'])
        it['desc_zh'] = translate_text(it.get('desc', '')) if it.get('desc') else ''
        done += 1
    return done


def merge_history(new_items, health):
    data = load_history()
    today = (datetime.now() - timedelta(days=KEEP_DAYS)).strftime('%Y-%m-%d')
    kept = [it for it in data.get('items', []) if it.get('fetched_at', '9999') >= today]
    # 新条目在前，整体按发布时间倒序（无时间的排后面）
    def sort_key(it):
        return it.get('pub_date') or ''
    all_items = new_items + kept
    all_items.sort(key=sort_key, reverse=True)
    data['items'] = all_items
    data['last_update'] = datetime.now().strftime('%Y-%m-%d')
    data['sources_health'] = health
    return data


# ============================================================
# AI 每日要点（无 LLM 时规则化回退）
# ============================================================
def call_llm(prompt):
    api_key = os.environ.get('LLM_API_KEY', '')
    base_url = os.environ.get('LLM_BASE_URL', 'https://api.openai.com/v1').rstrip('/')
    model = os.environ.get('LLM_MODEL', 'gpt-4o-mini')
    if not api_key:
        return None
    try:
        url = f"{base_url}/chat/completions"
        headers = {'Content-Type': 'application/json', 'Authorization': f'Bearer {api_key}'}
        payload = {
            'model': model,
            'messages': [
                {'role': 'system', 'content': '你是半导体与金融产业分析师，输出简洁的中文要点。'},
                {'role': 'user', 'content': prompt},
            ],
            'temperature': 0.3,
            'max_tokens': 800,
        }
        r = requests.post(url, json=payload, headers=headers, timeout=60)
        r.raise_for_status()
        return r.json()['choices'][0]['message']['content']
    except Exception as e:
        print(f"  ⚠️ LLM 调用失败: {e}")
        return None


def rule_summary(items, region, domain, limit=5):
    """规则化提取要点：带热点标签的优先，其次时间新的"""
    subset = [it for it in items if it.get('region') == region and it.get('domain') == domain]
    hot = {'涨价', '缺货', '降价', '美联储', '政策'}
    subset.sort(key=lambda it: (bool(hot & set(it.get('tags', []))), it.get('fetched_at', '')), reverse=True)
    return [f"{it.get('title_zh') or it['title']}（{it['source']}）" for it in subset[:limit]]


def build_summary(data):
    items = data.get('items', [])
    if not items:
        return {}
    quadrants = {
        'domestic_industry': ('domestic', 'industry', '国内产业要点'),
        'international_industry': ('international', 'industry', '国际产业要点'),
        'domestic_finance': ('domestic', 'finance', '国内金融要点'),
        'international_finance': ('international', 'finance', '国际金融要点'),
    }

    # 尝试 LLM
    sample = []
    for it in items[:40]:
        sample.append(f"[{it.get('region')}/{it.get('domain')}] {it.get('title_zh') or it['title']} — {it.get('source')}")
    prompt = (
        '以下是今日抓取的半导体产业与金融新闻（格式 [地区/领域] 标题 — 来源）。'
        '请分别输出四组要点，每组最多5条、每条一句话：\n'
        '1.国内产业要点 2.国际产业要点 3.国内金融要点 4.国际金融要点\n'
        '输出 JSON，键为 domestic_industry / international_industry / '
        'domestic_finance / international_finance，值为字符串数组。\n\n' + '\n'.join(sample)
    )
    llm_out = call_llm(prompt)
    if llm_out:
        try:
            m = re.search(r'\{[\s\S]*\}', llm_out)
            if m:
                parsed = json.loads(m.group(0))
                if isinstance(parsed, dict):
                    parsed['generated_by'] = 'llm'
                    parsed['date'] = datetime.now().strftime('%Y-%m-%d')
                    return parsed
        except Exception:
            pass

    summary = {'generated_by': 'rules', 'date': datetime.now().strftime('%Y-%m-%d')}
    for key, (region, domain, _) in quadrants.items():
        summary[key] = rule_summary(items, region, domain)
    return summary


# ============================================================
def main():
    if '--show' in sys.argv:
        data = load_history()
        items = data.get('items', [])
        print(f"归档总数: {len(items)}  最后更新: {data.get('last_update')}")
        for key in ('domestic_industry', 'international_industry',
                    'domestic_finance', 'international_finance'):
            n = len([it for it in items
                     if f"{it.get('region')}_{it.get('domain')}" == key])
            print(f"  {key}: {n} 条")
        return

    print("📰 半导体情报站 - 新闻抓取归档")
    print(f"  时间: {datetime.now():%Y-%m-%d %H:%M:%S}")
    new_items, health = scrape_all()
    data = merge_history(new_items, health)
    bf = backfill_translations(data)
    if bf:
        print(f"  🈶 补译历史条目 {bf} 条")
    print("🧠 生成每日要点 ...")
    data['daily_summary'] = build_summary(data)
    save_history(data)
    # 机会池：新闻命中「进供应链/通过认证/扩产/投产」自动入库
    try:
        from opportunities import intake_news
        added, total = intake_news()
        print(f"🎯 机会池新闻命中入库 {added} 家（池内共 {total} 家）")
    except Exception as e:
        print(f"  ⚠️ 机会池入库失败: {e}")
    print(f"✅ 完成，新增 {len(new_items)} 条")


if __name__ == '__main__':
    main()
