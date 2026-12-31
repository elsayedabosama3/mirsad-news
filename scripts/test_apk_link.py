#!/usr/bin/env python3
"""رابط تحميل التطبيق لازم يطابق الإصدار الموجود في android/app/build.gradle.

العيب اللي بيمنعه: الموقع فضل شهور بيوزّع build 17 (2.2.0) والتطبيق بقى 3.0.0 (21)،
فأي حد بينزّل من الموقع بياخد نسخة قديمة وهو مش عارف.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GRADLE = ROOT / 'android' / 'app' / 'build.gradle'
REPO = 'elsayedabosama3/mirsad-news'

fails = []


def check(name, cond, detail=''):
    print(('PASS  ' if cond else 'FAIL  ') + name + (('  <- ' + str(detail)) if not cond and detail else ''))
    if not cond:
        fails.append(name)


def main():
    g = GRADLE.read_text(encoding='utf-8')
    vc = re.search(r"versionCode\s+(\d+)", g)
    vn = re.search(r"versionName\s+'([^']+)'", g)
    if not vc or not vn:
        print('FAIL  مقدرتش أقرا versionCode/versionName من build.gradle')
        return 1
    code, name = vc.group(1), vn.group(1)
    tag = 'mirsad-v%s-build%s' % (name, code)
    asset = 'mirsad-%s-%s.apk' % (name, code)
    expected = 'https://github.com/%s/releases/download/%s/%s' % (REPO, tag, asset)

    for page in ('index.html', 'app.html'):
        text = (ROOT / page).read_text(encoding='utf-8')
        urls = set(re.findall(r'https://github\.com/%s/releases/download/[^\s"\'`]+' % re.escape(REPO), text))
        check('%s: مفيش رابط تحميل قديم' % page,
              all(u == expected for u in urls) and bool(urls),
              sorted(urls)[:3])
        if page == 'app.html':
            check('app.html: الإصدار المكتوب مطابق',
                  ('%s — build %s' % (name, code)) in text, name + ' / ' + code)
        else:
            check('index.html: APK_VER مطابق',
                  ("const APK_VER='%s (%s)'" % (name, code)) in text, name + ' / ' + code)
    print()
    print('كل الاختبارات نجحت (%d)' % 0 if not fails else 'فشل %d اختبار' % len(fails))
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
