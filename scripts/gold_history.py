#!/usr/bin/env python3
"""تاريخ أسعار الذهب: بياخد آخر قراءة من data/gold.json ويضيف عيّنة كل ساعة
في data/gold-history.json (بحد أقصى ٣٠ يوم) — عشان الرسم البياني يبقى على بيانات حقيقية
مش على تقديرات. مفيش أي رقم بيتقدّر هنا: لو عيار ٢٤ مش موجود، مفيش عيّنة."""
import json, os, sys, time

PATH = 'data/gold-history.json'
SRC = 'data/gold.json'
MAX_DAYS = 30
HOUR_MS = 3600 * 1000


def num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f > 0 else None


def main():
    now = int(time.time() * 1000)
    try:
        g = json.load(open(SRC, encoding='utf-8'))
    except Exception as exc:  # noqa: BLE001
        print('مفيش gold.json صالح:', exc)
        return 0
    details = g.get('details') or {}
    sell = lambda k: num((details.get(k) or {}).get('sell'))
    sample = {
        'at': now,
        'gold24': sell('24') or num(g.get('gold24')),
        'gold21': sell('21') or num(g.get('gold21')),
        'gold18': sell('18') or num(g.get('gold18')),
        'goldPound': num((g.get('pound') or {}).get('sell')) or num(g.get('goldPound')),
        'ounceUsd': num(g.get('ounceUsd')),
        'usd': num(g.get('usdGoldDollar')),
        'confirmed': bool(g.get('confirmed')),
        'check': str(g.get('check') or ''),
        'src': str(g.get('price_source') or ''),
    }
    if not sample['gold24']:
        print('عيار ٢٤ مش مقروء — مفيش عيّنة جديدة')
        return 0

    hist = {'schema': 1, 'sample': 'hourly', 'max_days': MAX_DAYS, 'updated': now, 'points': []}
    if os.path.exists(PATH):
        try:
            old = json.load(open(PATH, encoding='utf-8'))
            if isinstance(old.get('points'), list):
                hist['points'] = old['points']
        except Exception as exc:  # noqa: BLE001
            print('تاريخ قديم مش مقروء — هنبدأ من جديد:', exc)

    pts = [p for p in hist['points'] if isinstance(p, dict) and isinstance(p.get('at'), (int, float))]
    last = pts[-1] if pts else None
    if last and now - last['at'] < HOUR_MS * 0.9:
        print('آخر عيّنة فاضل عليها %.0f دقيقة — مفيش إضافة' % ((now - last['at']) / 60000))
    else:
        pts.append(sample)
    cut = now - MAX_DAYS * 24 * HOUR_MS
    pts = sorted([p for p in pts if p['at'] >= cut], key=lambda p: p['at'])
    hist['points'] = pts
    hist['updated'] = now
    json.dump(hist, open(PATH, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('عيّنات محفوظة:', len(pts))
    return 0


if __name__ == '__main__':
    sys.exit(main())
