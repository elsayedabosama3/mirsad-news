"""قياس الطلب الحقيقي على البحث من مصادر عامة، ومقارنته بتغطيتنا.

مصدران، كلاهما عام وبلا مفتاح:
- اقتراحات جوجل (complete/search): الاستعلامات الفعلية اللي الناس بتكتبها.
- ترندات جوجل اليومية لمصر (trending/rss): اللي بيترند النهارده.

الطريقة: لكل بذرة موضوع بنجمع الاقتراحات، وبنقيس كام استعلام مختلف بيطلع، وكام واحد
منهم فيه نية عملية (اليوم/الآن/سعر/موعد/شروط). التغطية عندنا = عدد المواد المنشورة
اللي بتطابق البذرة. الفرصة = طلب عالي × تغطية ضعيفة.
"""
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from . import arabic, config, store

UA = "Mozilla/5.0 (compatible; MirsadEditorial/1.0; +https://elsayedabosama3.github.io/mirsad-news/)"
INTENT = ("اليوم", "الان", "سعر", "موعد", "شروط", "مصاريف", "رسوم", "اخر", "قرار", "زياده", "تخفيض", "جدول")
TRENDS_NS = "{https://trends.google.com/trending/rss}"


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


VARIANTS = ("", " اليوم", " مصر", " 2026")


def google_suggest(seed, hl="ar", gl="eg"):
    """نجمع اقتراحات فعلية على صيغ مختلفة للبذرة، عشان الرقم يعكس اتساع الطلب مش سقف ١٠."""
    seen, errors = [], []
    for v in VARIANTS:
        url = ("https://suggestqueries.google.com/complete/search?client=firefox"
               f"&hl={hl}&gl={gl}&q={urllib.parse.quote(seed + v)}")
        try:
            data = json.loads(_get(url))
        except Exception as exc:  # الشبكة وقعت: نسجّل الفشل ولا نختلق أرقامًا
            errors.append(str(exc)[:80])
            continue
        for s in data[1]:
            if isinstance(s, str) and s.strip() and s.strip() not in seen:
                seen.append(s.strip())
    return {"ok": not errors or bool(seen), "error": "; ".join(errors), "suggestions": seen}


def google_trends(geo="EG"):
    try:
        xml = _get(f"https://trends.google.com/trending/rss?geo={geo}")
        root = ET.fromstring(xml)
    except Exception as exc:
        return {"ok": False, "error": str(exc), "terms": []}
    terms = []
    for it in root.findall(".//item"):
        terms.append({
            "term": it.findtext("title") or "",
            "traffic": it.findtext(TRENDS_NS + "approx_traffic") or "",
            "news": [n.findtext(TRENDS_NS + "news_item_title") or ""
                     for n in it.findall(TRENDS_NS + "news_item")][:3],
        })
    return {"ok": True, "terms": terms}


def _intent_score(suggestions):
    hits = 0
    for s in suggestions:
        n = arabic.normalize(s)
        hits += sum(1 for m in INTENT if m in n)
    return hits


def coverage(items, seed):
    """كام مادة منشورة عندنا بتتكلم عن نفس البذرة."""
    st = arabic.token_set(seed)
    out = []
    for it in items:
        if len(st & arabic.token_set(it["title"] + " " + it.get("body", ""))) >= max(1, len(st) - 1):
            out.append(it)
    return out


def build(offline=False):
    index = store.read_json(config.INDEX_FILE)
    if not index:
        raise SystemExit("شغّل `index` الأول.")
    items = index["items"]
    rows = []
    for seed in config.SEEDS:
        sug = {"ok": False, "suggestions": []} if offline else google_suggest(seed)
        uniq = sorted({s.strip() for s in sug["suggestions"] if s.strip()})
        cov = coverage(items, seed)
        demand_score = len(uniq) + 2 * _intent_score(uniq)
        coverage_ratio = min(1.0, len(cov) / 12.0)
        rows.append({
            "seed": seed,
            "suggestions": uniq[:12],
            "suggestion_count": len(uniq),
            "intent_hits": _intent_score(uniq),
            "demand_score": demand_score,
            "coverage_items": len(cov),
            "coverage_ratio": round(coverage_ratio, 3),
            "opportunity": round(demand_score * (1.0 + 1.5 * (1.0 - coverage_ratio)), 2),
            "source": "google_suggest" if sug["ok"] else f"unavailable: {sug.get('error', '')[:80]}",
            "coverage_sample": [c["title"][:90] for c in cov[:3]],
        })
    trends = {"ok": False, "terms": []} if offline else google_trends("EG")
    doc = {
        "built_at": store.now_ms(),
        "geo": "EG",
        "offline": offline,
        "topics": sorted(rows, key=lambda r: r["opportunity"], reverse=True),
        "trends_today": trends.get("terms", []),
        "trends_ok": trends.get("ok", False),
        "trends_error": trends.get("error", ""),
    }
    store.write_json(config.DEMAND_FILE, doc)

    lines = [
        "# الطلب على البحث مقابل تغطيتنا",
        "",
        "المصدر: اقتراحات جوجل الحقيقية (ar/eg) + ترندات جوجل اليومية لمصر. "
        "الفرصة = قوة الطلب × ضعف التغطية عندنا.",
        "",
        "| الموضوع | استعلامات | نية عملية | مواد عندنا | الفرصة |",
        "|---|---|---|---|---|",
    ]
    for r in doc["topics"]:
        lines.append(f"| {r['seed']} | {r['suggestion_count']} | {r['intent_hits']} | "
                     f"{r['coverage_items']} | {r['opportunity']} |")
    if doc["trends_ok"]:
        lines += ["", "## ترندات مصر النهارده", ""]
        for t in doc["trends_today"]:
            lines.append(f"- {t['term']} ({t['traffic']})" + (f" — {t['news'][0][:80]}" if t["news"] else ""))
    else:
        lines += ["", f"ترندات جوجل مش متاحة دلوقتي: {doc['trends_error'][:120]}"]
    store.write_text(config.OUT_DIR + "/demand-report.md", "\n".join(lines) + "\n")
    return doc


if __name__ == "__main__":
    print(len(build()["topics"]))
