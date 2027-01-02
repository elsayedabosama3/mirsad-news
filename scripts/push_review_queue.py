#!/usr/bin/env python3
"""يدفع طابور المراجعة لمخزن D1 عبر العامل، لو السيكريت متظبط.

لو MIRSAD_QUEUE_URL أو MIRSAD_QUEUE_TOKEN مش موجودين، بيخرج بنجاح من غير ما
يفشّل الاستيراد: الطابور بيفضل في كاش الـActions والأرتيفاكت زي ما هو.
ونفس السلوك لو العامل رفض أو الشبكة وقعت: تحذير بس، والاستيراد بيكمل.

الدفع بيتم على دفعات: العامل بيقبل ٥٠٠ عنصر كحد أقصى في الطلب الواحد، وبيرفض
أو بيهنج لو الطلب أكبر من كده. الطابور بقى آلاف العناصر، فطلب واحد كان بيطلع
timeout أو 400 ومفيش حاجة بتوصل. كل دفعة بتعيد المحاولة مرتين لو الشبكة وقعت،
والدفع كله ليه سقف زمني عشان الاستيراد ما يعلقش.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

QUEUE = os.environ.get('MIRSAD_REVIEW_QUEUE', 'data/review.json')
ENDPOINT = '/api/review-queue'
BATCH = 500            # الحد الأقصى اللي العامل بيخزنه في الطلب الواحد
TIMEOUT = 60           # ثانية للطلب الواحد
RETRIES = 2            # محاولات إضافية بعد الأولى
BUDGET_SECONDS = 1500  # سقف زمن الدفع كله، عشان الاستيراد ما يعلقش (الطابور بقى ~7 آلاف عنصر = 14 دفعة)


def _post(url, token, items):
    """يبعت دفعة واحدة. بيرجع (نجح, عدد المتخزن, كود الخطأ)."""
    body = json.dumps({'items': items}, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(
        url + ENDPOINT, data=body, method='POST',
        # Cloudflare بيحجب User-Agent بتاع urllib الافتراضي (خطأ 1010) قبل ما الطلب يوصل
        # للعامل، فبنبعت UA واضح بدل الافتراضي. من غيره الدفع بيرجع 403 من الحافة.
        headers={'content-type': 'application/json', 'x-import-token': token,
                 'user-agent': 'MirsadImportBot/1.0 (+https://elsayedabosama3.github.io)'},
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            payload = json.loads(r.read().decode('utf-8') or '{}')
        return True, int(payload.get('stored') or 0), ''
    except urllib.error.HTTPError as e:
        code = ''
        try:
            code = str((json.loads(e.read().decode('utf-8') or '{}') or {}).get('code') or '')
        except Exception:
            code = ''
        return False, 0, 'HTTP %s%s' % (e.code, (' ' + code) if code else '')
    except Exception as e:
        return False, 0, str(e)


def main():
    url = os.environ.get('MIRSAD_QUEUE_URL', '').rstrip('/')
    token = os.environ.get('MIRSAD_QUEUE_TOKEN', '')
    if not url or not token:
        print('مفيش MIRSAD_QUEUE_URL/TOKEN: الطابور بيفضل في الكاش والأرتيفاكت')
        return 0
    if not os.path.exists(QUEUE):
        print('مفيش ملف طابور في التشغيل ده')
        return 0
    try:
        with open(QUEUE, encoding='utf-8') as f:
            items = json.load(f).get('items') or []
    except Exception as e:
        print('تعذّر قراءة الطابور: ' + str(e))
        return 0
    if not items:
        print('الطابور فاضي')
        return 0

    started = time.time()
    stored = 0
    batches = 0
    failed = []
    for i in range(0, len(items), BATCH):
        if time.time() - started > BUDGET_SECONDS:
            print('وقفت عند سقف الوقت (%d ثانية) بعد %d من %d' % (BUDGET_SECONDS, i, len(items)))
            break
        chunk = items[i:i + BATCH]
        ok = False
        why = ''
        for attempt in range(RETRIES + 1):
            ok, n, why = _post(url, token, chunk)
            if ok:
                stored += n
                break
            # حصة D1 مقفولة: مفيش فايدة من إعادة المحاولة، الدفعات اللي بعدها هتفشل برضه
            if 'd1_read_limit' in why or 'd1_unavailable' in why:
                break
            if attempt < RETRIES:
                time.sleep(5 * (attempt + 1))
        batches += 1
        if not ok:
            failed.append({'at': i, 'why': why})
            if 'd1_read_limit' in why or 'd1_unavailable' in why:
                # D1 بقى مخزن تاني مش حرج: الطابور محفوظ في المستودع، فمفيش داعي لتحذير
                print('الطابور محفوظ في المستودع — D1 مش متاح دلوقتي، الدفع هيتخطى')
                return 0

    if stored:
        print('اتدفع للـD1: %d من %d (دفعات: %d)' % (stored, len(items), batches))
    else:
        print('الطابور محفوظ في المستودع — الدفع لـD1 مش متاح دلوقتي')
    for f in failed[:3]:
        print('  فشل عند العنصر %s: %s' % (f['at'], f['why']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
