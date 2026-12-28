#!/usr/bin/env python3
"""تنضيف نصوص الأخبار: ممنوع لينكات خام في جسم الخبر، والوسوم مش بتتطبع كمصادر.

- سطر «صورة الخبر: جهة — رابط» بيتحوّل لحقلين: imgSrc (الجهة) وimgUrl (الرابط).
- سطر «المصادر: …» بيتحوّل لحقل refs.
- أي رابط خام فاضل في النص بيتشال.
"""
import json
import re
import sys

URL = re.compile(r'https?://\S+')
IMG_LINE = re.compile(r'^\s*صورة الخبر\s*:\s*(.+?)\s*(?:—|-{1,2})?\s*(https?://\S+)?\s*$')
SRC_LINE = re.compile(r'^\s*(?:المصادر|المصدر)\s*:\s*(.+)$')


def clean_item(it):
    body = str(it.get('b') or '')
    lines = body.split('\n')
    out = []
    changed = False
    for ln in lines:
        m = IMG_LINE.match(ln)
        if m:
            it['imgSrc'] = (m.group(1) or '').strip()
            if m.group(2):
                it['imgUrl'] = m.group(2).strip()
            changed = True
            continue
        m2 = SRC_LINE.match(ln)
        if m2:
            val = m2.group(1).strip()
            # لو السطر جاي من حقل الوسوم (كلمات مفصولة بفواصل قصيرة) مش مصادر حقيقية
            if val and not it.get('refs'):
                it['refs'] = val
            changed = True
            continue
        if URL.search(ln):
            ln = URL.sub('', ln).strip(' —-·')
            changed = True
            if not ln:
                continue
        out.append(ln)
    new_body = '\n'.join(out)
    new_body = re.sub(r'\n{3,}', '\n\n', new_body).strip()
    if new_body != body:
        it['b'] = new_body
        changed = True
    return changed


def main(path):
    doc = json.load(open(path, encoding='utf-8'))
    items = doc['news'] if isinstance(doc, dict) else doc
    n = 0
    for it in items:
        if clean_item(it):
            n += 1
    if n and isinstance(doc, dict):
        doc['version'] = int(doc.get('version', 0)) + 1
    json.dump(doc, open(path, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('cleaned items:', n)
    left = [i.get('id') for i in items if URL.search(str(i.get('b') or ''))]
    print('items still with raw URL:', left[:10], len(left))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'data/news.json')
