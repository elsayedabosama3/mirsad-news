"""المقال: بنيته، تحققه، وتحويله لنص عادي/ماركداون للمراجعة."""
import hashlib
import json
import os
import re

from . import config, store

REQUIRED = ("slug", "title", "meta_description", "body", "sources", "category")


def body_text(article):
    """النص العادي: فقرات بس، من غير عناوين ولا لينكات خام."""
    parts = []
    for block in article.get("body", []):
        if "p" in block:
            parts.append(block["p"].strip())
    return "\n\n".join(parts)


def body_words(article):
    return len(re.findall(r"\S+", body_text(article)))


def body_hash(article):
    payload = json.dumps({"t": article.get("title"), "b": article.get("body")},
                         ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def headings(article):
    return [b["h"].strip() for b in article.get("body", []) if "h" in b]


def first_paragraph(article):
    for b in article.get("body", []):
        if "p" in b:
            return b["p"].strip()
    return ""


def path_for(slug):
    return os.path.join(config.ARTICLES_DIR, f"{slug}.json")


def save(article):
    article["updated_at"] = store.now_ms()
    article.setdefault("created_at", article["updated_at"])
    store.write_json(path_for(article["slug"]), article)
    return article


def load(slug):
    art = store.read_json(path_for(slug))
    if not art:
        raise SystemExit(f"مفيش مقال بالاسم ده: {slug}")
    return art


def list_all():
    if not os.path.isdir(config.ARTICLES_DIR):
        return []
    out = []
    for f in sorted(os.listdir(config.ARTICLES_DIR)):
        if f.endswith(".json"):
            out.append(store.read_json(os.path.join(config.ARTICLES_DIR, f)))
    return [a for a in out if a]


def validate(article):
    """أخطاء بنيوية: ترجع قائمة رسائل، فاضية يعني سليم."""
    errs = []
    for k in REQUIRED:
        if not article.get(k):
            errs.append(f"ناقص: {k}")
    if not isinstance(article.get("body"), list) or not article.get("body"):
        errs.append("body لازم يكون قائمة فقرات/عناوين")
    for i, b in enumerate(article.get("body") or []):
        if not isinstance(b, dict) or not ({"p", "h"} & set(b)):
            errs.append(f"بلوك {i} مش فقرة ولا عنوان")
    for i, s in enumerate(article.get("sources") or []):
        if not str(s.get("url", "")).startswith("http"):
            errs.append(f"مصدر {i} بدون رابط http")
        if not s.get("name"):
            errs.append(f"مصدر {i} بدون اسم")
    return errs


def to_markdown(article):
    lines = [f"# {article['title']}", ""]
    if article.get("dek"):
        lines += [f"> {article['dek']}", ""]
    meta = [f"- النوع: {article.get('type', '')}", f"- القسم: {article.get('category', '')}"]
    if article.get("keywords"):
        meta.append("- كلمات مفتاحية: " + "، ".join(article["keywords"]))
    meta.append(f"- عدد الكلمات: {body_words(article)}")
    meta.append(f"- الحالة: {article.get('status', 'draft')}")
    lines += meta + [""]
    for b in article.get("body", []):
        if "h" in b:
            lines += [f"## {b['h']}", ""]
        else:
            lines += [b["p"].strip(), ""]
    if article.get("internal_links"):
        lines += ["## لينكات داخلية", ""]
        for l in article["internal_links"]:
            lines.append(f"- [{l['anchor']}]({l['url']})")
        lines.append("")
    if article.get("sources"):
        lines += ["## المصادر", ""]
        for s in article["sources"]:
            lines.append(f"- {s['name']} — {s['url']}" + (f" ({s.get('supports')})" if s.get("supports") else ""))
        lines.append("")
    if article.get("image"):
        lines += ["## الصورة", "", f"- المسار: {article['image'].get('path', '')}",
                  f"- النص البديل: {article['image'].get('alt', '')}",
                  f"- الحقوق: {article['image'].get('credit', '')}", ""]
    if article.get("seo"):
        lines += ["## SEO", "", f"- عنوان SEO: {article['seo'].get('title', '')}",
                  f"- الوصف: {article['seo'].get('description', '')}",
                  f"- Slug: {article['seo'].get('slug', '')}", ""]
    return "\n".join(lines)
