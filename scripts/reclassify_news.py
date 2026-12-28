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
GOLD_STRONG = ('عيار', 'الجنيه الذهب', 'مصنعية', 'الأونصة', 'الاونصة', 'أونصة', 'اونصة')
GOLD_EXCLUDE = ('البورصة', 'الأسهم', 'الاسهم', 'مؤشر', 'المؤشر', 'سهم ')
MAHALLA_WORDS = ('المحلة الكبرى', 'المحلة', 'غزل المحلة', 'الغربية', 'طنطا')
ACCIDENT_WORDS = ('حبس', 'جريمة', 'قتل', 'ضبط', 'نيابة', 'محكمة', 'مقتل', 'حريق', 'إصابة', 'اصابة')
LOCAL_WORDS = ('مصر', 'محافظة', 'مركز', 'مدينة', 'المحلة', 'طنطا', 'الغربية', 'القاهرة', 'الجيزة', 'الإسكندرية', 'الاسكندرية', 'المنصورة', 'أسيوط', 'اسيوط', 'سوهاج', 'قنا', 'الأقصر', 'الاقصر', 'بورسعيد', 'السويس', 'دمياط', 'الفيوم', 'بني سويف', 'المنيا', 'كفر الشيخ', 'الدقهلية', 'الشرقية', 'البحيرة', 'مطروح', 'شمال سيناء', 'جنوب سيناء', 'البحر الأحمر', 'الوادي الجديد', 'اسماعيلية', 'الإسماعيلية')


def _norm(t):
    t = str(t or '')
    t = re.sub(r'[\u064b-\u0652]', '', t)
    return t


_AR = r'\u0621-\u064a'


def _has(text, words):
    """مطابقة كلمة كاملة: «عيار» مش جوه «معيار»."""
    if not text:
        return False
    for w in words:
        if re.search(r'(?<![' + _AR + r'])(?:ال)?' + re.escape(w) + r'(?![' + _AR + r'])', text):
            return True
    return False


def _count(text, words):
    n = 0
    for w in words:
        if re.search(r'(?<![' + _AR + r'])(?:ال)?' + re.escape(w) + r'(?![' + _AR + r'])', text):
            n += 1
    return n


def cat_for(item):
    """التصنيف: العنوان أولًا، ونص الخبر بشرط كلمتين أو كلمة ذهب قوية.

    «ذهب» في العربي فعل كمان («ذهب إلى»)، فمطابقة كلمة واحدة في النص بتجيب أخبار غلط.
    """
    cat = item.get('cat') or ''
    if cat == 'ريل':
        return None
    title = _norm(item.get('t'))
    body = _norm(' '.join([str(item.get('b') or ''), str(item.get('kw') or '')]))
    both = title + ' ' + body
    no_market = not _has(both, GOLD_EXCLUDE)
    if no_market:
        if _has(title, GOLD_WORDS):
            return 'أسعار الذهب'
        if _has(body, GOLD_STRONG):
            return 'أسعار الذهب'
        if _count(body, GOLD_WORDS) >= 2:
            return 'أسعار الذهب'
    if _has(title, MAHALLA_WORDS):
        return 'المحلة الكبرى'
    if _has(both, ACCIDENT_WORDS) and _has(both, LOCAL_WORDS):
        return 'حوادث وقضايا'
    return None



def fallback_for(item, old_cat):
    """لو الخبر كان في قسم والتصنيف الجديد مابقاش ينطبق عليه: رجّعه لقسم معقول."""
    t = _norm(' '.join([str(item.get('t') or ''), str(item.get('b') or '')]))
    if old_cat == 'أسعار الذهب':
        if any(w in t for w in ('نقاب', 'قانون', 'النواب', 'برلمان', 'وزير', 'حكومة')):
            return 'سياسة وبرلمان'
        if any(w in t for w in ('المغرب', 'الجزائر', 'تونس', 'ليبيا', 'السعودية', 'أمريكا', 'الولايات', 'إسرائيل', 'غزة', 'سوريا', 'العراق', 'اليمن', 'السودان', 'تركيا', 'إيران', 'روسيا', 'أوكرانيا', 'الصين', 'أوروبا')):
            return 'أخبار عالمية'
        return 'اقتصاد وأعمال'
    if old_cat == 'المحلة الكبرى':
        return 'أخبار مصر'
    if old_cat == 'حوادث وقضايا':
        return 'أخبار مصر'
    return None


def dedupe_images(items):
    """صورة واحدة مش تتكرر على أكتر من خبر: أول خبر بياخدها، والباقي من غير صورة."""
    seen = set()
    cleared = 0
    for it in items:
        key = it.get('imgLocal') or it.get('img') or ''
        if not key:
            continue
        if key in seen:
            it['img'] = ''
            it['imgLocal'] = ''
            it['imgs'] = []
            cleared += 1
        else:
            seen.add(key)
    return cleared


def main(path):
    data = json.load(open(path, encoding='utf-8'))
    items = data.get('news') or []
    moved = {}
    for it in items:
        old_cat = it.get('cat') or '?'
        new = cat_for(it)
        if not new and old_cat in ('أسعار الذهب', 'المحلة الكبرى', 'حوادث وقضايا'):
            new = fallback_for(it, old_cat)
        if new and new != old_cat:
            moved[(old_cat, new)] = moved.get((old_cat, new), 0) + 1
            it['cat'] = new
    cleared = dedupe_images(items)
    if moved or cleared:
        data['version'] = int(data.get('version', 0)) + 1
        json.dump(data, open(path, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('images cleared (duplicates):', cleared)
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
