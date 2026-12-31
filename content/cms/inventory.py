"""جرد المحتوى المنشور: إيه اللي موجود، إيه المتكرر، وإيه الأنسب للكتابة فوقه."""
import collections
import datetime
import re

from . import arabic, config, dedupe, store


def _day(ms):
    return datetime.datetime.utcfromtimestamp(ms / 1000).strftime("%Y-%m-%d")


def load_news():
    doc = store.read_json(config.NEWS)
    if not doc:
        raise SystemExit(f"مفيش {config.NEWS} — شغّل الأمر من جذر المستودع.")
    items = doc["news"] if isinstance(doc, dict) else doc
    out = []
    for n in items:
        if n.get("st") not in ("published", "scheduled"):
            continue
        out.append({
            "id": str(n.get("id")),
            "title": str(n.get("t") or ""),
            "body": str(n.get("b") or ""),
            "cat": str(n.get("cat") or ""),
            "src": str(n.get("src") or ""),
            "url": config.SITE + "n/" + re.sub(r"[^A-Za-z0-9_-]", "", str(n.get("id"))) + ".html",
            "at": int(n.get("at") or 0),
            "origin": str(n.get("origin") or ""),
            "has_image": bool(n.get("img") or n.get("imgs")),
        })
    return out, doc


def build():
    items, doc = load_news()
    corpus = dedupe.Corpus(items)

    cats = collections.Counter(i["cat"] for i in items)
    sources = collections.Counter(i["src"] for i in items)
    by_day = collections.Counter(_day(i["at"]) for i in items if i["at"])

    # اتساع التغطية: كام مصدر مستقل كتب نفس الموضوع (مؤشر زخم تحريري)
    topic_sources = collections.defaultdict(set)
    for i in items:
        for bg in arabic.bigrams(i["title"]):
            topic_sources[bg].add(i["src"])

    clusters = corpus.clusters()
    recent_cut = max((i["at"] for i in items), default=0) - 14 * 86400_000
    recent = [i for i in items if i["at"] >= recent_cut]

    index = {
        "built_at": store.now_ms(),
        "site": config.SITE,
        "total": len(items),
        "categories": dict(cats.most_common()),
        "sources": dict(sources.most_common(30)),
        "days": dict(sorted(by_day.items())),
        "recent_14d": len(recent),
        "with_image_pct": round(100 * sum(1 for i in items if i["has_image"]) / max(len(items), 1), 1),
        "duplicate_clusters": [
            {"size": len(g), "titles": [x["title"][:110] for x in g], "ids": [x["id"] for x in g]}
            for g in sorted(clusters, key=len, reverse=True)[:15]
        ],
        "duplicate_cluster_count": len(clusters),
        "duplicate_item_count": sum(len(g) for g in clusters),
        "hot_topics": [
            {"topic": bg, "sources": len(srcs), "items": sum(
                1 for i in items if bg in arabic.bigrams(i["title"]))}
            for bg, srcs in sorted(topic_sources.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:25]
        ],
        "categories_in_nav": (doc.get("home", {}) or {}).get("cats", []) if isinstance(doc, dict) else [],
        "items": [
            {k: i[k] for k in ("id", "title", "cat", "src", "url", "at", "origin")}
            for i in items
        ],
    }
    store.write_json(config.INDEX_FILE, index)

    # تقرير مقروء للبشر
    lines = [
        "# جرد المحتوى المنشور — مِرصد",
        "",
        f"- إجمالي المواد المنشورة: **{index['total']}** (آخر ١٤ يوم: {index['recent_14d']})",
        f"- فيها صورة: {index['with_image_pct']}%",
        f"- مجموعات تكرار شبه متطابقة: **{index['duplicate_cluster_count']}** "
        f"({index['duplicate_item_count']} مادة داخل مجموعات)",
        "",
        "## التوزيع على الأقسام",
        "",
        "| القسم | عدد المواد |",
        "|---|---|",
    ]
    for c, n in cats.most_common():
        lines.append(f"| {c} | {n} |")
    empty = [c for c in index["categories_in_nav"] if c not in cats]
    if empty:
        lines += ["", "أقسام موجودة في تنقّل الموقع وفاضية تمامًا: " + "، ".join(empty)]
    lines += ["", "## أكثر المصادر", "", "| المصدر | عدد المواد |", "|---|---|"]
    for s, n in sources.most_common(15):
        lines.append(f"| {s or '(بدون مصدر)'} | {n} |")
    if index["duplicate_clusters"]:
        lines += ["", "## عيّنة من التكرار القائم", ""]
        for c in index["duplicate_clusters"][:8]:
            lines.append(f"- ({c['size']} مواد) " + " / ".join(c["titles"][:3]))
    if index["hot_topics"]:
        lines += ["", "## موضوعات متكررة عبر أكثر من مصدر (زخم تحريري)", ""]
        for t in index["hot_topics"][:12]:
            lines.append(f"- {t['topic']} — {t['items']} مادة، {t['sources']} مصدر")
    store.write_text(config.OUT_DIR + "/inventory-report.md", "\n".join(lines) + "\n")
    return index


if __name__ == "__main__":
    print(build()["total"])
