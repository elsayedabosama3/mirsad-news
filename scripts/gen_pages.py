#!/usr/bin/env python3
"""يولّد صفحة ثابتة لكل خبر منشور (n/<id>.html) فيها Open Graph (معاينة فيسبوك/واتساب)
وبتحوّل القارئ للتطبيق (#n=<id>)، ويحدّث sitemap.xml."""
import json, os, html, time, re, glob
WEB = os.environ.get('WEB', 'https://elsayedabosama3.github.io/mirsad-news/')
d = json.load(open('data/news.json', encoding='utf-8'))
now = int(time.time() * 1000)
# كل خبر منشور ليه صفحة، حتى لو ميعاد ظهوره لسه مجاش (الترتيب والظهور في الموقع بيتحكم فيه at)
pub = [n for n in d.get('news', []) if n.get('st') in ('published', 'scheduled')]
os.makedirs('n', exist_ok=True)
keep = set()
E = lambda s: html.escape(str(s or ''), quote=True)
def img_of(n):
    for p in ([n.get('img')] + list(n.get('imgs') or [])):
        if p and not str(p).startswith('data:'):
            return p if str(p).startswith('http') else WEB + str(p).lstrip('/')
    return WEB + 'icon-512.png'
for n in pub:
    i = re.sub(r'[^A-Za-z0-9_-]', '', str(n['id']))
    if not i: continue
    keep.add(i + '.html')
    t = n.get('t', '')
    desc = re.sub(r'\s+', ' ', n.get('b', '')).strip()[:200]
    url = f'{WEB}n/{i}.html'
    ts = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(int(n.get('at') or now) / 1000))
    # جسم الخبر: فقرات، وممنوع أي لينك خام يتطبع في النص
    body_raw = re.sub(r'https?://\S+', '', str(n.get('b') or ''))
    paras = [p.strip() for p in re.split(r'\n+', body_raw) if p.strip()]
    body_html = ''.join(f'<p>{E(p)}</p>' for p in paras)
    img_src = str(n.get('imgSrc') or '').strip()
    refs = str(n.get('refs') or '').strip()
    img_line = ''
    refs_block = f'<div class="refs"><b>المصادر</b><p>{E(refs)}</p></div>' if (refs and str(n.get('origin') or '') != 'own') else ''
    # دعوة يوتيوب في آخر كل خبر: زرار مشاهدة + اشتراك في القناة
    yt_block = ('<div class="yt"><b>شوف على يوتيوب</b>'
                '<p>تابع فيديوهات وتحليلات مرصد الاقتصادية على القناة، واشترك عشان يوصلك كل جديد.</p>'
                '<a class="b" href="https://www.youtube.com/@mirsad.economy/videos" target="_blank" rel="noopener">▶ شوف على يوتيوب</a> '
                '<a class="b yts" href="https://www.youtube.com/@mirsad.economy?sub_confirmation=1" target="_blank" rel="noopener">اشترك في القناة</a></div>')
    page = f'''<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(t)} | مِرصد</title>
<meta name="description" content="{E(desc)}">
<link rel="canonical" href="{E(url)}">
<meta property="og:type" content="article"><meta property="og:site_name" content="مِرصد">
<meta property="og:title" content="{E(t)}"><meta property="og:description" content="{E(desc)}">
<meta property="og:image" content="{E(img_of(n))}"><meta property="og:url" content="{E(url)}"><meta property="og:locale" content="ar_AR">
<meta property="article:published_time" content="{ts}">
<meta name="twitter:card" content="summary_large_image">
<style>body{{font-family:system-ui,Tahoma,sans-serif;background:#eaf1fb;color:#14213d;margin:0;padding:24px;line-height:1.9}}main{{max-width:720px;margin:auto}}img{{max-width:100%;border-radius:12px}}p{{margin:0 0 14px}}.credit{{font-size:.82rem;color:#5b6b85}}a.b{{display:inline-block;background:#c8102e;color:#fff;padding:10px 18px;border-radius:10px;text-decoration:none;margin-top:12px}}.refs{{margin-top:18px;padding-top:12px;border-top:1px solid #cfdcef}}.imgwrap{{position:relative;display:block}}.arch{{position:absolute;top:8px;right:8px;background:#000000b3;color:#fff;font:700 .72rem/1 system-ui,Tahoma,sans-serif;padding:5px 9px;border-radius:8px}}.refs b{{display:block;margin-bottom:4px}}.refs p{{font-size:.86rem;color:#3f5271}}.yt{{margin-top:18px;padding:14px;border:1px solid #d8e1ef;border-radius:14px;background:#f2f6fc}}.yt b{{display:block;font-size:1rem;margin-bottom:4px}}.yt p{{font-size:.86rem;color:#5d6a85;margin:0 0 10px}}.yt a.b{{margin-top:0}}.yt a.yts{{background:#fff;color:#14213d;border:1px solid #80868f}}</style>
<script>location.replace("{WEB}#n={i}")</script></head>
<body><main><h1>{E(t)}</h1><div class="imgwrap"><img src="{E(img_of(n))}" alt="">{('<span class="arch">أرشيفية</span>') if str(n.get('origin') or '')=='own' else ''}</div>{img_line}{body_html}{refs_block}{yt_block}<a class="b" href="{WEB}#n={i}">افتح في مِرصد</a></main></body></html>'''
    open(f'n/{i}.html', 'w', encoding='utf-8').write(page)
# انقل روابط الصفحات القديمة المحفوظة إلى العنوان الجديد مع الحفاظ على ملفاتها.
LEGACY_WEB = 'https://elsayedabosama3.github.io/mirsad/'
for article_file in glob.glob('n/*.html'):
    if os.path.basename(article_file) in keep:
        continue  # اتكتبت فوق دلوقتي بالعنوان الجديد
    try:
        old_page = open(article_file, encoding='utf-8').read()
        migrated_page = old_page.replace(LEGACY_WEB, WEB)
        if migrated_page != old_page:
            open(article_file, 'w', encoding='utf-8').write(migrated_page)
    except OSError as exc:
        raise RuntimeError(f'Could not migrate legacy article page: {article_file}') from exc

# مفيش مسح لصفحات الأخبار اللي خرجت من news.json: أي لينك قديم اتشارك (فيسبوك/واتساب)
# لازم يفضل فاتح على الخبر بدل 404. الصفحات ثابتة ومش بتتغير، والـsitemap بيتولد من الموجود.
urls = [WEB] + [f'{WEB}n/{os.path.basename(f)}' for f in sorted(glob.glob('n/*.html'))]
open('sitemap.xml', 'w', encoding='utf-8').write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + ''.join(f'<url><loc>{u}</loc></url>\n' for u in urls) + '</urlset>\n')
r = open('robots.txt', encoding='utf-8').read()
lines = [line for line in r.splitlines() if not line.strip().lower().startswith('sitemap:')]
open('robots.txt', 'w', encoding='utf-8').write('\n'.join(lines).rstrip() + f'\nSitemap: {WEB}sitemap.xml\n')
print('pages:', len(keep))
