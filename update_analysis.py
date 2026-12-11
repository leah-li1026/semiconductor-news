#!/usr/bin/env python3
"""
半导体情报站 - LLM智能分析生成
功能：读取价格历史数据 -> 调用LLM生成分析 -> 输出 _analysis_data.json
覆盖：今日五大要点、股票映射、产业机会、涨价预警

环境变量：
  LLM_API_KEY   - API密钥（必需）
  LLM_BASE_URL  - API端点（可选，默认 https://api.openai.com/v1）
  LLM_MODEL     - 模型名（可选，默认 gpt-4o-mini）
"""

import json
import re
import sys
import io
import os
from datetime import datetime, timedelta
from pathlib import Path

if __name__ == '__main__':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

SCRIPT_DIR = Path(__file__).parent
STORAGE_FILE = SCRIPT_DIR / '_storage_history.json'
PASSIVE_FILE = SCRIPT_DIR / 'passive_history.json'
OUTPUT_FILE = SCRIPT_DIR / '_analysis_data.json'
METRICS_FILE = SCRIPT_DIR / 'metrics.json'


def unify_with_metrics(result):
    """用 metrics.json 校正输出的数字（亮点/映射价格行），保证全站同一口径"""
    metrics = load_json(METRICS_FILE) or {}
    items = metrics.get('items', [])
    if not items:
        return result

    # 1. 五大要点直接采用指标层生成的（数字+窗口标签一致）
    result['highlights'] = [
        {'num': i + 1, 'title': h['title'], 'desc': h['desc'], 'tag': h['tag']}
        for i, h in enumerate(metrics.get('highlights', []))
    ]

    # 2. stock_mapping 缺失时按统一指标 + 固定标的表生成（数字永远一致）
    mapping_generated = False
    if not result.get('stock_mapping'):
        result['stock_mapping'] = generate_mapping_from_metrics(metrics)
        mapping_generated = True

    # 3. LLM 生成的 stock_mapping 的 price_line 替换为统一口径（自产卡跳过，防止误匹配覆盖）
    if mapping_generated:
        return result

    def match_item(text):
        """按固定标的表标题的 token 重合度匹配品类（避免 'DDR5' 之类关键词碰撞）"""
        t = (text or '').lower()
        best, best_score = None, 0
        for g, cfg in STATIC_STOCK_MAP.items():
            toks = [x.lower() for x in re.findall(r'[A-Za-z]+|[一-龥]{2,}', cfg['title']) if len(x) >= 2]
            score = sum(1 for x in toks if x in t)
            if score > best_score:
                cand = [x for x in items if x['group'] == g and not x.get('trust_note')]
                if cand:
                    best = max(cand, key=lambda x: abs(x['windows']['d30']['pct'] or 0))
                    best_score = score
        return best

    for card in result.get('stock_mapping', []):
        it = match_item(f"{card.get('title', '')} {card.get('category', '')}")
        if not it:
            continue
        w = it['windows']['d30']
        pct = w['pct']
        if pct is None:
            txt = f"{it['currency']}{it['price']} · 基线重建中"
        else:
            txt = f"{it['currency']}{it['price']} · 30天{pct:+.1f}%"
            if not w.get('exact', True):
                txt += f"（跨度{w['span_days']}天）"
        card['price_line'] = txt
    return result


# 品类 → 关联上市公司（固定标的表，走势/标签由统一指标驱动）
STATIC_STOCK_MAP = {
    'nand_wafer':     {'cat': '存储芯片', 'title': 'NAND Wafer 现货', 'stocks': ['兆易创新', '东芯股份', '三星电子', 'SK海力士', '美光科技']},
    'dram':           {'cat': '存储芯片', 'title': 'DRAM 颗粒现货', 'stocks': ['兆易创新', '北京君正', '澜起科技', '普冉股份']},
    'rdimm':          {'cat': '服务器', 'title': 'DDR5 RDIMM 合约价', 'stocks': ['澜起科技', '工业富联', '沪电股份']},
    'enterprise_ssd': {'cat': '存储芯片', 'title': '企业级SSD', 'stocks': ['佰维存储', '江波龙', '德明利']},
    'consumer_ssd':   {'cat': '存储芯片', 'title': '消费级SSD', 'stocks': ['江波龙', '佰维存储', '德明利']},
    'lpddr':          {'cat': '存储芯片', 'title': 'LPDDR5X 移动端', 'stocks': ['兆易创新', '北京君正', '三星电子']},
    'MLCC':           {'cat': '被动元件', 'title': 'MLCC 贴片电容', 'stocks': ['三环集团', '风华高科', '村田', '三星电机']},
    '电阻':           {'cat': '被动元件', 'title': '贴片电阻', 'stocks': ['风华高科', '天二科技', '厚声']},
    '电感':           {'cat': '被动元件', 'title': '贴片电感/功率电感', 'stocks': ['顺络电子', '麦捷科技', '奇力新']},
    'PCB':            {'cat': 'PCB/覆铜板', 'title': 'PCB 板材/覆铜板', 'stocks': ['沪电股份', '深南电路', '生益科技']},
}


def generate_mapping_from_metrics(metrics):
    """由统一指标生成股票映射卡（无 LLM 时也保持数字一致）"""
    cards = []
    sig_map = {
        '风险': ('🔴 利空承压', 'red'), '收紧': ('🟡 高位回落', 'yellow'),
        '预付机会': ('🔴 涨价紧缺', 'red'), '应收机会': ('🔥 涨价放量', 'red'),
        '观望': ('➡️ 横盘整理', 'gray'),
    }
    for it in metrics.get('items', []):
        cfg = STATIC_STOCK_MAP.get(it['group'])
        if not cfg:
            continue
        # 每组取一个代表品种（优先无 trust_note、涨跌绝对值最大）
        same_group = [x for x in metrics['items'] if x['group'] == it['group'] and not x.get('trust_note')] or [it]
        if it is not max(same_group, key=lambda x: abs(x['windows']['d30']['pct'] or 0)):
            continue
        w = it['windows']['d30']
        pct = w['pct']
        if pct is None:
            price_line = f"{it['currency']}{it['price']} · 基线重建中"
        else:
            price_line = f"{it['currency']}{it['price']} · 30天{pct:+.1f}%"
            if not w.get('exact', True):
                price_line += f"（跨度{w['span_days']}天）"
        sig_txt, sig_color = sig_map.get(it['factoring']['label'], ('➡️ 横盘整理', 'gray'))
        cards.append({
            'category': cfg['cat'],
            'signal': sig_txt,
            'signal_color': sig_color,
            'title': cfg['title'],
            'price_line': price_line,
            'stocks': [{'name': s, 'tag': '🟢 受益' if pct and pct > 3 else ('🔴 承压' if pct and pct < -3 else '🟡 观望')} for s in cfg['stocks']],
            'note': f"💡 {it['factoring']['text']}",
        })
    return cards


def load_json(path):
    if path.exists():
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}


def compute_storage_changes(storage_data):
    """计算存储价格的周/月变化"""
    dates = sorted(storage_data.keys())
    if len(dates) < 2:
        return {}

    latest = storage_data[dates[-1]]
    prev = storage_data[dates[-2]] if len(dates) >= 2 else {}
    month_ago = storage_data[dates[-5]] if len(dates) >= 5 else storage_data[dates[0]]

    changes = {}
    for category in ['dram', 'rdimm', 'lpddr', 'enterprise_ssd', 'consumer_ssd', 'nand_wafer']:
        if category not in latest:
            continue
        changes[category] = {}
        for product, price in latest[category].items():
            prev_price = prev.get(category, {}).get(product)
            month_price = month_ago.get(category, {}).get(product)
            entry = {'price': price, 'date': dates[-1]}
            if prev_price and prev_price > 0:
                entry['week_pct'] = round((price - prev_price) / prev_price * 100, 1)
            if month_price and month_price > 0:
                entry['month_pct'] = round((price - month_price) / month_price * 100, 1)
            changes[category][product] = entry

    return {'dates': dates, 'changes': changes}


def compute_passive_changes(passive_data):
    """计算阻容感价格变化"""
    categories = passive_data.get('categories', {})
    changes = {}
    for cat_name, cat_data in categories.items():
        changes[cat_name] = {}
        for item_name, item_data in cat_data.get('items', {}).items():
            changes[cat_name][item_name] = {}
            for brand_name, brand_data in item_data.get('brands', {}).items():
                hist = brand_data.get('history', [])
                if len(hist) < 2:
                    continue
                latest = hist[-1]
                prev = hist[-2]
                month = hist[-5] if len(hist) >= 5 else hist[0]
                entry = {
                    'price': latest['price'],
                    'date': latest['date'],
                    'trend': latest.get('trend', ''),
                }
                if prev['price'] > 0:
                    entry['week_pct'] = round((latest['price'] - prev['price']) / prev['price'] * 100, 1)
                if month['price'] > 0:
                    entry['month_pct'] = round((latest['price'] - month['price']) / month['price'] * 100, 1)
                changes[cat_name][item_name][brand_name] = entry

    return changes


def build_prompt(storage_changes, passive_changes):
    """构建LLM提示词（数字全部来自 metrics.json 统一口径，禁止编造）"""
    today = datetime.now().strftime('%Y-%m-%d')

    metrics = load_json(METRICS_FILE) or {}
    lines = []
    for it in metrics.get('items', []):
        w = it['windows']['d30']
        pct = w['pct']
        pct_txt = f"月{pct:+.1f}%" if pct is not None else "月—(基线重建中)"
        if pct is not None and not w.get('exact', True):
            pct_txt += f"(实际跨度{w['span_days']}天)"
        brand = f"/{it['brand']}" if it.get('brand') else ''
        lines.append(
            f"  {it['group_label']}/{it['name']}{brand}: "
            f"{it['currency']}{it['price']} ({pct_txt}, 保理含义:{it['factoring']['label']})")
    data_text = '\n'.join(lines) or '  （暂无数据）'

    prompt = f"""你是半导体行业分析师。基于以下全站统一口径价格数据，生成今日情报站的分析内容。
日期：{today}

## 统一价格数据（唯一口径，引用数字必须逐字来自这里）
{data_text}

请严格按照以下JSON格式输出，不要添加任何其他文字：

{{
  "highlights": [
    {{"num": 1, "title": "简短标题（15字内）", "desc": "50-80字详细描述，包含具体数据", "tag": "暴涨|涨价|待传导|降价|企稳|紧缺|放量"}},
    ...共5条
  ],
  "stock_mapping": [
    {{
      "category": "存储芯片|服务器|AI基础设施|被动元件",
      "signal": "emoji+信号文字",
      "signal_color": "red|yellow|gray",
      "title": "产品名",
      "price_line": "仅使用统一数据中的价格与月度涨跌，带窗口标注",
      "stocks": [
        {{"name": "公司名", "tag": "🟢利好描述|🟡承压描述|🔴利空描述"}},
        ...
      ],
      "note": "💡 一句话分析"
    }},
    ...共6-8条
  ],
  "opportunities": {{
    "alerts": [
      {{"name": "emoji 产品名", "tag": "tag-buy|tag-watch|tag-strong", "text": "简短描述"}},
      ...共6-8条
    ],
    "supply_advice": [
      {{"name": "产品名", "url": "数据来源URL", "tag": "tag-buy|tag-watch|tag-strong", "text": "emoji 建议"}},
      ...共6-8条
    ]
  }}
}}

分析要求：
1. highlights优先选择涨幅/跌幅最大的产品
2. stock_mapping中每个产品关联2-4家上市公司
3. 涨幅>10%标🔴暴涨，5-10%标🔥涨价，<5%标➡️企稳
4. 所有价格与涨跌数字必须逐字来自统一数据（含窗口标注），禁止编造任何数字
"""

    return prompt


def call_llm(prompt):
    """调用LLM API"""
    api_key = os.environ.get('LLM_API_KEY', '')
    base_url = os.environ.get('LLM_BASE_URL', 'https://api.openai.com/v1').rstrip('/')
    model = os.environ.get('LLM_MODEL', 'gpt-4o-mini')

    if not api_key:
        print("  ⚠️ LLM_API_KEY 未设置，跳过LLM分析")
        return None

    try:
        import requests
    except ImportError:
        print("  ⚠️ requests 未安装")
        return None

    url = f"{base_url}/chat/completions"
    headers = {
        'Authorization': f'Bearer {api_key}',
        'Content-Type': 'application/json'
    }
    payload = {
        'model': model,
        'messages': [
            {'role': 'system', 'content': '你是半导体行业分析师，擅长基于价格数据生成简洁的情报分析。只输出JSON，不要其他文字。'},
            {'role': 'user', 'content': prompt}
        ],
        'temperature': 0.3,
        'max_tokens': 3000,
    }

    try:
        print(f"  📡 调用LLM API ({model})...")
        resp = requests.post(url, json=payload, headers=headers, timeout=60)
        resp.raise_for_status()
        content = resp.json()['choices'][0]['message']['content']
        if '```json' in content:
            content = content.split('```json')[1].split('```')[0]
        elif '```' in content:
            content = content.split('```')[1].split('```')[0]
        return json.loads(content.strip())
    except Exception as e:
        print(f"  ❌ LLM调用失败: {e}")
        return None


def generate_template_fallback(storage_changes, passive_changes):
    """无LLM时的模板回退"""
    today = datetime.now().strftime('%Y-%m-%d')
    highlights = []
    num = 1

    all_changes = []
    for cat, products in storage_changes.get('changes', {}).items():
        for prod, info in products.items():
            week_pct = info.get('week_pct', 0)
            month_pct = info.get('month_pct', 0)
            all_changes.append((cat, prod, info['price'], week_pct, month_pct))

    all_changes.sort(key=lambda x: abs(x[4]), reverse=True)

    for cat, prod, price, week_pct, month_pct in all_changes[:3]:
        if abs(month_pct) >= 10:
            tag = '暴涨' if month_pct > 0 else '降价'
        elif abs(month_pct) >= 5:
            tag = '涨价' if month_pct > 0 else '降价'
        else:
            tag = '企稳'

        pct_str = f"+{month_pct:.1f}%" if month_pct > 0 else f"{month_pct:.1f}%"
        highlights.append({
            'num': num,
            'title': f'{prod} 月涨{pct_str}' if month_pct > 0 else f'{prod} 月跌{pct_str}',
            'desc': f'{prod}最新报价${price}，月度变化{pct_str}。',
            'tag': tag,
        })
        num += 1

    for cat, items in passive_changes.items():
        if num > 5:
            break
        for item, brands in items.items():
            if num > 5:
                break
            for brand, info in brands.items():
                if num > 5:
                    break
                month_pct = info.get('month_pct', 0)
                if abs(month_pct) >= 5:
                    pct_str = f"+{month_pct:.1f}%" if month_pct > 0 else f"{month_pct:.1f}%"
                    highlights.append({
                        'num': num,
                        'title': f'{item} {brand} {pct_str}',
                        'desc': f'{cat}{item}({brand})最新¥{info["price"]}，月度变化{pct_str}。',
                        'tag': '涨价' if month_pct > 0 else '降价',
                    })
                    num += 1

    while len(highlights) < 5:
        highlights.append({
            'num': len(highlights) + 1,
            'title': '市场整体趋稳',
            'desc': '本周半导体主要品类价格波动收窄，市场进入消化期。',
            'tag': '企稳',
        })

    return {
        'date': today,
        'generated_by': 'template',
        'highlights': highlights[:5],
        'stock_mapping': [],
        'opportunities': {'alerts': [], 'supply_advice': []},
    }


def main():
    today = datetime.now().strftime('%Y-%m-%d')
    print("=" * 50)
    print("🧠 半导体情报站 - LLM智能分析")
    print(f"📅 日期: {today}")
    print("=" * 50)

    print("\n📊 加载价格数据...")
    storage = load_json(STORAGE_FILE)
    passive = load_json(PASSIVE_FILE)

    storage_changes = compute_storage_changes(storage)
    passive_changes = compute_passive_changes(passive)
    print(f"  存储: {sum(len(v) for v in storage_changes.get('changes', {}).values())} 条产品")
    print(f"  阻容感: {sum(sum(len(b) for b in v.values()) for v in passive_changes.values())} 条品牌数据")

    prompt = build_prompt(storage_changes, passive_changes)
    result = call_llm(prompt)

    if result is None:
        print("\n⚠️ 使用模板回退生成分析...")
        result = generate_template_fallback(storage_changes, passive_changes)

    result['date'] = today
    result['generated_by'] = result.get('generated_by', 'llm')
    result = unify_with_metrics(result)  # 全站数字口径统一

    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"\n✅ 分析数据已保存: {OUTPUT_FILE}")

    highlights = result.get('highlights', [])
    if highlights:
        print(f"\n⭐ 今日五大要点:")
        for h in highlights:
            print(f"  {h.get('num', '?')}. [{h.get('tag', '')}] {h.get('title', '')}")

    print(f"\n🎉 分析完成！")


if __name__ == '__main__':
    main()
