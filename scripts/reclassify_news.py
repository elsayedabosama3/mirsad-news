#!/usr/bin/env python3
"""يعيد تصنيف الأخبار الموجودة بقواعد الكلمات (الذهب/المحلة/الحوادث) قبل أي تصنيف تاني.

الاستخدام: python3 scripts/reclassify_news.py [data/news.json]
بيرفع version ويعيد كتابة الملف. مفيش أي تغيير على النص أو الصور.
"""
import json
import os
import re
import sys

GOLD_WORDS = ('ذهب', 'عيار', 'جرام', 'جرامات', 'الجنيه الذهب', 'مصنعية', 'الأونصة', 'الاونصة', 'أونصة', 'اونصة')
GOLD_EXCLUDE = ('البورصة', 'الأسهم', 'الاسهم', 'مؤشر', 'المؤشر', 'سهم ')
MAHALLA_WORDS = ('المحلة الكبرى', 'المحلة', 'غزل المحلة', 'الغربية', 'طنطا')
ACCIDENT_WORDS = ('حبس', 'جريمة', 'قتل', 'ضبط', 'نيابة', 'محكمة', 'مقتل', 'حريق', 'إصابة', 'اصابة')
LOCAL_WORDS = ('مصر', 'محافظة', 'مركز', 'مدينة', 'المحلة', 'طنطا', 'الغربية', 'القاهرة', 'الجيزة', 'الإسكندرية', 'الاسكندرية', 'المنصورة', 'أسيوط', 'اسيوط', 'سوهاج', 'قنا', 'الأقصر', 'الاقصر', 'بورسعيد', 'السويس', 'دمياط', 'الفيوم', 'بني سويف', 'المنيا', 'كفر الشيخ', 'الدقهلية', 'الشرقية', 'البحيرة', 'مطروح', 'شمال سيناء', 'جنوب سيناء', 'البحر الأحمر', 'الوادي الجديد', 'اسماعيلية', 'الإسماعيلية')


def _norm(t):
    t = str(t or '')
    t = re.sub(r'[\u064b-\u0652]', '', t)
    return t


def cat_for(item):
    """يرجّع التصنيف الصح حسب النص، أو None لو مفيش قاعدة تنطبق."""
    cat = item.get('cat') or ''
    if cat == 'ريل':
        return None
    text = _norm(' '.join([str(item.get('t') or ''), str(item.get('b') or ''), str(item.get('kw') or '')]))
    low = text
    has_gold = any(w in low for w in GOLD_WORDS)
    if has_gold and not any(w in low for w in GOLD_EXCLUDE):
        return 'أسعار الذهب'
    if any(w in low for w in MAHALLA_WORDS):
        return 'المحلة الكبرى'
    if any(w in low for w in ACCIDENT_WORDS) and any(w in low for w in LOCAL_WORDS):
        return 'حوادث وقضايا'
    return None


def main(path):
    data = json.load(open(path, encoding='utf-8'))
    items = data.get('news') or []
    moved = {}
    for it in items:
        new = cat_for(it)
        if new and new != it.get('cat'):
            moved[(it.get('cat') or '?', new)] = moved.get((it.get('cat') or '?', new), 0) + 1
            it['cat'] = new
    if moved:
        data['version'] = int(data.get('version', 0)) + 1
        json.dump(data, open(path, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    counts = {}
    for it in items:
        c = it.get('cat') or '?'
        counts[c] = counts.get(c, 0) + 1
    print('moved:', moved)
    print('version:', data.get('version'))
    for c, n in sorted(counts.items(), key=lambda x: -x[1]):
        print(f'{n}\t{c}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else 'data/news.json'))
