"""فحص الجودة وSEO واللينكات: كل بند له نتيجة pass/warn/fail مع السبب."""
import json
import re
import urllib.error
import urllib.request

from . import arabic, article as art_mod, config, dedupe, store

UA = "Mozilla/5.0 (compatible; MirsadEditorial/1.0)"


def _check(name, ok, detail, level="fail"):
    return {"name": name, "status": "pass" if ok else level, "detail": detail}


def internal_link_suggestions(index, article, limit=5):
    """لينكات داخلية حقيقية: أقرب المواد المنشورة، بلا تكرار اللي متحطوط أصلًا."""
    have = {l["url"] for l in article.get("internal_links", [])}
    want = arabic.token_set(article["title"] + " " + " ".join(article.get("keywords", [])))
    scored = []
    for it in index["items"]:
        if it["url"] in have:
            continue
        s = arabic.jaccard(want, arabic.token_set(it["title"]))
        if s >= 0.12:
            scored.append((round(s, 3), it))
    scored.sort(key=lambda x: -x[0])
    return [{"anchor": it["title"][:70], "url": it["url"], "similarity": s}
            for s, it in scored[:limit]]


def verify_links(urls, timeout=15):
    """يفتح كل لينك فعليًا: 200 يعني شغال، غير كده فشل."""
    out = {}
    for u in urls:
        try:
            req = urllib.request.Request(u, headers={"User-Agent": UA}, method="GET")
            with urllib.request.urlopen(req, timeout=timeout) as r:
                out[u] = {"status": r.status, "ok": 200 <= r.status < 400}
        except urllib.error.HTTPError as exc:
            out[u] = {"status": exc.code, "ok": False}
        except Exception as exc:
            out[u] = {"status": None, "ok": False, "error": str(exc)[:120]}
    return out


def check(article, index=None, verify=False):
    index = index or store.read_json(config.INDEX_FILE)
    errs = art_mod.validate(article)
    checks = []
    title = article.get("title", "")
    desc = article.get("meta_description", "")
    words = art_mod.body_words(article)
    first = art_mod.first_paragraph(article)
    kws = article.get("keywords") or []

    # أطول من الحد = فشل (بيتقص في نتائج البحث)، أقصر منه = تحذير
    t_level = "fail" if len(title) > config.TITLE_MAX else "warn"
    m_level = "fail" if len(desc) > config.META_MAX else "warn"
    checks.append(_check("العنوان طوله مناسب", config.TITLE_MIN <= len(title) <= config.TITLE_MAX,
                         f"{len(title)} حرف (المسموح {config.TITLE_MIN}-{config.TITLE_MAX})", t_level))
    checks.append(_check("وصف الميتا طوله مناسب", config.META_MIN <= len(desc) <= config.META_MAX,
                         f"{len(desc)} حرف (المسموح {config.META_MIN}-{config.META_MAX})", m_level))
    kw_ok = bool(kws) and arabic.normalize(kws[0]) in arabic.normalize(title)
    checks.append(_check("الكلمة المفتاحية في العنوان", kw_ok, kws[0] if kws else "مفيش كلمات مفتاحية", "warn"))
    kw_first = bool(kws) and arabic.normalize(kws[0]) in arabic.normalize(first[:400])
    checks.append(_check("الكلمة المفتاحية في أول فقرة", kw_first, "أول ٤٠٠ حرف", "warn"))
    checks.append(_check("طول المقال", words >= config.MIN_WORDS, f"{words} كلمة (الحد {config.MIN_WORDS})"))
    checks.append(_check("عناوين فرعية", len(art_mod.headings(article)) >= 2,
                         f"{len(art_mod.headings(article))} عنوان فرعي", "warn"))
    srcs = article.get("sources") or []
    domains = {re.sub(r"^https?://(www\.)?", "", s.get("url", "")).split("/")[0] for s in srcs}
    checks.append(_check("عدد المصادر", len(srcs) >= config.MIN_SOURCES, f"{len(srcs)} مصدر"))
    checks.append(_check("المصادر من نطاقات مختلفة", len(domains) >= 2, "، ".join(sorted(domains))))
    raw_urls = re.findall(r"https?://\S+", art_mod.body_text(article))
    checks.append(_check("مفيش روابط خام في نص المقال", not raw_urls,
                         f"{len(raw_urls)} رابط في النص" if raw_urls else "نضيف", "warn"))

    links = article.get("internal_links") or []
    site_links = [l for l in links if str(l.get("url", "")).startswith(config.SITE)]
    checks.append(_check("عدد اللينكات الداخلية", config.MIN_INTERNAL_LINKS <= len(links) <= config.MAX_INTERNAL_LINKS,
                         f"{len(links)} لينك ({len(site_links)} على الموقع)"))
    img = article.get("image") or {}
    checks.append(_check("صورة بنص بديل", bool(img.get("path")) and bool(img.get("alt")),
                         img.get("path", "مفيش صورة")))

    if index:
        corpus = dedupe.Corpus(index["items"])
        score, item = corpus.best(article["title"] + " " + " ".join(article.get("keywords", [])),
                                  title=article["title"])
        checks.append(_check("مش مكرر لمحتوى منشور", score < config.DUP_BLOCK,
                             f"أقرب مادة: {(item or {}).get('title', '')[:70]} (تشابه {score:.2f})"))

    if verify:
        urls = [s["url"] for s in srcs] + [l["url"] for l in links]
        res = verify_links(urls)
        bad = [u for u, r in res.items() if not r["ok"]]
        checks.append(_check("كل اللينكات بتفتح", not bad,
                             f"{len(urls) - len(bad)}/{len(urls)} شغال" + (f" | فاشل: {bad[:3]}" if bad else "")))
        article["_link_status"] = res

    article["checks"] = {"at": store.now_ms(), "structural_errors": errs, "items": checks,
                         "failures": [c for c in checks if c["status"] == "fail"],
                         "warnings": [c for c in checks if c["status"] == "warn"],
                         "passed": not errs and not [c for c in checks if c["status"] == "fail"]}
    return article["checks"]


def json_ld(article, url):
    img = (article.get("image") or {}).get("path") or ""
    if img and not img.startswith("http"):
        img = config.SITE + img.lstrip("/")
    return {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": article["title"],
        "description": article.get("meta_description", ""),
        "inLanguage": "ar",
        "datePublished": None,
        "author": {"@type": "Organization", "name": config.ARTICLE_SOURCE},
        "publisher": {"@type": "Organization", "name": "مِرصد",
                      "logo": {"@type": "ImageObject", "url": config.SITE + "icon-512.png"}},
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "image": [img] if img else [],
        "keywords": "، ".join(article.get("keywords") or []),
        "citation": [{"@type": "CreativeWork", "name": s["name"], "url": s["url"]}
                     for s in article.get("sources", [])],
    }


def report_markdown(article):
    c = article.get("checks", {})
    lines = [f"## فحص: {article['slug']}", ""]
    if c.get("structural_errors"):
        lines += ["**أخطاء بنيوية:** " + "، ".join(c["structural_errors"]), ""]
    lines += ["| البند | النتيجة | التفصيل |", "|---|---|---|"]
    for it in c.get("items", []):
        lines.append(f"| {it['name']} | {it['status']} | {it['detail']} |")
    lines += ["", f"**النتيجة:** {'ناجح' if c.get('passed') else 'فيه فشل'}"]
    return "\n".join(lines) + "\n"
