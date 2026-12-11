# -*- coding: utf-8 -*-
"""
半导体情报站 - 飞书 Webhook 推送
================================

推送内容：跌价预警 + 五大要点 + 四象限新闻要点
格式：【预警等级】品类 + 涨跌 + 建议动作

环境变量：
  FEISHU_WEBHOOK_URL  - 飞书机器人 webhook（未配置则跳过）
"""
import json
import os
import sys
import urllib.request
from pathlib import Path

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

SCRIPT_DIR = Path(__file__).parent


def load(name, default=None):
    p = SCRIPT_DIR / name
    if p.exists():
        try:
            with open(p, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return default or {}


def main():
    webhook = os.environ.get('FEISHU_WEBHOOK_URL', '').strip()
    if not webhook:
        print('🔕 未配置 FEISHU_WEBHOOK_URL，跳过推送')
        return 0

    metrics = load('metrics.json')
    news = load('news_history.json').get('daily_summary', {})
    lines = ['📊 半导体情报站 · 每日推送', '']

    # 跌价预警（不含客户数据）
    alerts = metrics.get('alerts', [])
    if alerts:
        lines.append('【跌价预警】')
        for a in alerts:
            level = '🔴 红色' if a['level'] == 'red' else '🟡 黄色'
            lines.append(f"{level}【{a['group_label']}】月{a['chg30']:+.1f}%｜{a['action']}")
    else:
        lines.append('【跌价预警】无品类触发（阈值：30 天 -15% 黄 / -25% 红）')

    # 五大要点（统一口径）
    hs = metrics.get('highlights', [])
    if hs:
        lines.append('')
        lines.append('【今日要点】')
        for i, h in enumerate(hs[:5], 1):
            lines.append(f"{i}. {h['title']}")

    # 四象限新闻要点
    quad_names = {
        'domestic_industry': '🇨🇳 国内产业',
        'international_industry': '🌍 国际产业',
        'domestic_finance': '💰 国内金融',
        'international_finance': '🏛️ 国际金融',
    }
    for key, label in quad_names.items():
        items = news.get(key, [])[:2]
        if items:
            lines.append('')
            lines.append(f'【{label}】')
            for t in items:
                lines.append(f'· {t}')

    lines.append('')
    lines.append('👉 查看看板：https://leah-li1026.github.io/semiconductor-news/index.html')

    payload = json.dumps({'msg_type': 'text', 'content': {'text': '\n'.join(lines)}}).encode('utf-8')
    req = urllib.request.Request(webhook, data=payload,
                                 headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            print(f'✅ 飞书推送完成（{r.status}）')
    except Exception as e:
        print(f'❌ 飞书推送失败: {e}')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
