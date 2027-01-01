#!/usr/bin/env python3
"""نسخة عامة من طابور المراجعة تتقرأ من جيت هب من غير D1.

الطابور الكامل (بالنص والملاحظات) بيفضل في data/review.json المستبعد من المستودع.
الملف ده فيه الحقول اللي مسموح تظهر في المستودع العام بس: العنوان، المصدر، اللينك،
الحالة، الوقت، القسم، والدرجة لو موجودة. أي نص خبر أو ملاحظة تحريرية أو تقييم أو
سبب اختيار بيتشال قبل الكتابة.
"""
import json
import os
import sys

QUEUE = os.environ.get('MIRSAD_REVIEW_QUEUE', 'data/review.json')
OUT = os.environ.get('MIRSAD_PUBLIC_QUEUE', 'data/review_public.json')
ALLOW = ('id', 't', 'src', 'srcUrl', 'url', 'st', 'at', 'cat', 'score', 'grade', 'sev', 'conf')
LIMIT = 1000


def main():
    try:
        with open(QUEUE, encoding='utf-8') as f:
            q = json.load(f)
    except Exception as e:
        print('مفيش طابور للقراءة: ' + str(e))
        return 0
    items = q.get('items') if isinstance(q, dict) else q
    if not isinstance(items, list):
        items = []
    pub = []
    for it in items:
        if not isinstance(it, dict) or it.get('id') is None:
            continue
        row = {}
        for k in ALLOW:
            v = it.get(k)
            if v is None or v == '':
                continue
            row[k] = v
        pub.append(row)

    def at_of(r):
        try:
            return float(r.get('at') or 0)
        except Exception:
            return 0

    pub.sort(key=at_of, reverse=True)
    pub = pub[:LIMIT]
    out = {'version': 1, 'count': len(pub), 'items': pub}
    folder = os.path.dirname(OUT)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = OUT + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, OUT)
    print('public queue: %d من %d' % (len(pub), len(items)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
