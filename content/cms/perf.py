"""متابعة الأداء: مفيش تخمين. لو مفيش بيانات تحليلات، النظام بيقول insufficient_data.

المصدر المتوقع: تصدير CSV من التحليلات (GA4 أو Cloudflare Web Analytics) بأعمدة
url و sessions و engagement، بيتحط في content/data/analytics.csv.
لو الملف مش موجود، أي رقم بيتقال عنه إنه غير متاح — مفيش تقديرات.
"""
import csv
import os
import re

from . import article as art_mod, config, store

CSV_PATH = os.path.join(config.DATA_DIR, "analytics.csv")


def load_analytics():
    if not os.path.exists(CSV_PATH):
        return None
    rows = []
    with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            clean = {(k or "").strip().lower(): (v or "").strip() for k, v in r.items()}
            url = clean.get("url") or clean.get("page") or clean.get("landing page") or ""
            if not url:
                continue
            def num(*names):
                for n in names:
                    if clean.get(n):
                        try:
                            return float(clean[n].replace(",", ""))
                        except ValueError:
                            pass
                return None
            rows.append({"url": url,
                         "sessions": num("sessions", "visits", "views"),
                         "engagement": num("engagement rate", "engaged sessions")})
    return rows


def _norm_url(u):
    u = re.sub(r"^https?://(www\.)?", "", u.strip()).rstrip("/")
    return u.split("#")[0]


def build(days_old=90):
    analytics = load_analytics()
    articles = art_mod.list_all()
    published = [a for a in articles if a.get("status") == "approved" and a.get("exported")]
    out = {"built_at": store.now_ms(), "analytics_available": analytics is not None,
           "articles": [], "refresh_candidates": [],
           "missing": [] if analytics else [
               "تصدير تحليلات (GA4 أو Cloudflare Web Analytics) بصيغة CSV فيه url وsessions",
               "أو وصول لـSearch Console لمعرفة الاستعلامات والظهور"]}

    by_url = {}
    if analytics:
        for r in analytics:
            by_url[_norm_url(r["url"])] = r

    now = store.now_ms()
    for a in articles:
        url = config.SITE + "n/" + art_mod.body_hash(a)[:0]  # placeholder, real url comes from news id
        item_url = config.SITE + "n/" + __import__("hashlib").sha1(a["slug"].encode()).hexdigest()[:13] + ".html"
        m = by_url.get(_norm_url(item_url))
        age_days = int((now - int(a.get("created_at") or now)) / 86400_000)
        row = {"slug": a["slug"], "title": a["title"], "url": item_url, "age_days": age_days,
               "sessions": (m or {}).get("sessions"), "engagement": (m or {}).get("engagement")}
        out["articles"].append(row)
        stale = age_days >= days_old
        thin = m is not None and (m.get("sessions") or 0) < 30
        if stale or thin:
            reasons = []
            if stale:
                reasons.append(f"عمره {age_days} يوم — الأرقام والمعايير بتتغير")
            if thin:
                reasons.append(f"زيارات {int(m.get('sessions') or 0)} — المحتوى محتاج تقوية")
            out["refresh_candidates"].append({"slug": a["slug"], "title": a["title"], "reasons": reasons,
                                              "action": "تحديث الأرقام + إضافة قسم «ما الجديد» + مراجعة العنوان"})
    store.write_json(config.PERF_FILE, out)

    lines = ["# متابعة الأداء", ""]
    if not analytics:
        lines += ["**insufficient_data**: مفيش ملف تحليلات في `content/data/analytics.csv`.",
                  "المطلوب:", ""]
        lines += [f"- {m}" for m in out["missing"]]
        lines += ["", "من غير المصدر ده أي رقم أداء هيكون تخمين، فالنظام مش بيطلعه."]
    else:
        lines += ["| المقال | الزيارات | التفاعل |", "|---|---|---|"]
        for r in out["articles"]:
            lines.append(f"| {r['title'][:50]} | {r['sessions']} | {r['engagement']} |")
        lines += ["", "## مقترحات تحديث", ""]
        for c in out["refresh_candidates"]:
            lines.append(f"- {c['title'][:60]}: " + "؛ ".join(c["reasons"]))
    store.write_text(config.OUT_DIR + "/performance.md", "\n".join(lines) + "\n")
    return out
