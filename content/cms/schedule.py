"""التصدير لمسارات النشر الموجودة في المستودع — مفيش مسار نشر جديد.

المقال المعتمد بيتحول لواحدة من صيغتين معروفتين عند الموقع:
- عنصر في data/scheduled.json (يستهلكه scripts/publish_scheduled.py)
- صف في data/news.json بنفس شكل باقي الأخبار (origin=own, cat=مقالات)

الجدولة مقفولة حاليًا في المستودع (data/scheduled.json فيه paused=true)، فالتصدير
بيوقف عند content/data/pending_schedule.json ويقول السبب بدل ما يدّعي إنه جدول.
"""
import datetime
import hashlib
import os
import re

from . import article as art_mod, config, gate, store


def plan_slot(article):
    plan = store.read_json(config.PLAN_FILE) or {}
    for s in plan.get("slots", []):
        if s.get("slug") == article.get("slug") or s.get("topic") == article.get("plan_topic"):
            return s
    return None


def publish_at_for(article):
    if article.get("publish_at"):
        return article["publish_at"]
    slot = plan_slot(article)
    if slot:
        return slot["publish_at"]
    return None


def news_item_id(slug):
    """معرّف ثابت من الـslug: نفس المقال ما ياخدش معرّفين لو اتصدّر تاني."""
    return hashlib.sha1(slug.encode("utf-8")).hexdigest()[:13]


def _iso_to_ms(iso):
    d = datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    if d.tzinfo is None:
        raise SystemExit("الموعد لازم يكون معاه منطقة زمنية: " + iso)
    return int(d.timestamp() * 1000)


# المصادر بتتحفظ كبيانات في ملف المقال (content/articles/<slug>.json) للمراجعة
# والتدقيق، ومش بتتحط في عنصر النشر: مفيش لينكات جوه نص الخبر ولا في المنشور.


def to_scheduled_item(article):
    """الشكل اللي scripts/publish_scheduled.py بيقراه."""
    at = publish_at_for(article)
    if not at:
        raise SystemExit("مفيش موعد نشر للمقال — حدّده في الخطة أو في publish_at")
    return {
        "id": news_item_id(article["slug"]),
        "at": at,
        "t": article["title"],
        "b": art_mod.body_text(article),
        "cat": article.get("category", config.ARTICLE_CATEGORY),
        "src": config.ARTICLE_SOURCE,
        "srcUrl": "",
        "img": (article.get("image") or {}).get("path", ""),
        "imgs": [(article.get("image") or {}).get("path")] if article.get("image") else [],
        "by": config.ARTICLE_BY,
        "status": "queued",
        "origin": config.ARTICLE_ORIGIN,
        "refs": "",
    }


def to_news_item(article):
    """صف كامل بشكل data/news.json، للنشر المباشر بعد الاعتماد."""
    at = publish_at_for(article)
    at_ms = _iso_to_ms(at) if at else store.now_ms()
    img = (article.get("image") or {}).get("path", "")
    if img and not img.startswith("http"):
        img = config.SITE + img.lstrip("/")
    return {
        "id": news_item_id(article["slug"]),
        "h": [],
        "t": article["title"],
        "b": art_mod.body_text(article),
        "cat": article.get("category", config.ARTICLE_CATEGORY),
        "src": config.ARTICLE_SOURCE,
        "srcUrl": "",
        "au": "",
        "gov": "",
        "kw": ",".join(article.get("keywords") or []),
        "vid": "",
        "note": "",
        "brand": "",
        "an": None,
        "img": img,
        "imgs": [img] if img else [],
        "imgLocal": (article.get("image") or {}).get("path", ""),
        "byRef": "",
        "rn": "",
        "at": at_ms,
        "atGuessed": 0,
        "later": 0,
        "fb": [],
        "origin": config.ARTICLE_ORIGIN,
        "sourceId": "own",
        "mode": "manual",
        "imported": store.now_ms(),
        "st": "published",
        "by": config.ARTICLE_BY,
        "auto": 0,
        "autoPublished": 0,
        "refs": "",
    }


def publish_now(article):
    """النشر الفوري بعد نجاح المراجعة: صف في data/news.json على طول، مش ساعة ثابتة.

    ده مسار النشر الأساسي بقرار صاحب الموقع (1 يناير 2027): «أول ما الخبر يتراجع انشره».
    الجدولة (data/scheduled.json) بقت للمقالات اللي ليها تاريخ مستقبلي مقصود بس.
    """
    ok, why = gate.can_publish(article)
    if not ok:
        return {"ok": False, "reason": why}
    if re.search(r"https?://", art_mod.body_text(article)):
        return {"ok": False, "reason": "نص الخبر فيه رابط — القاعدة: مفيش لينكات جوه نص الخبر"}
    sched = store.read_json(config.SCHEDULED) or {}
    if bool(sched.get("paused")):
        return {"ok": False, "reason": "النشر مقفول في المستودع (data/scheduled.json → paused=true)"}
    news = store.read_json(config.NEWS)
    if not news:
        return {"ok": False, "reason": "مفيش data/news.json"}
    rows = news.setdefault("news", [])
    item = to_news_item(article)
    if any(str(n.get("id")) == item["id"] for n in rows):
        return {"ok": False, "reason": "الخبر موجود بالفعل في news.json بنفس المعرّف", "id": item["id"]}
    item["at"] = store.now_ms()
    rows.insert(0, item)
    news["version"] = int(news.get("version") or 0) + 1
    store.write_json(config.NEWS, news)
    out = {"ok": True, "id": item["id"], "url": config.SITE + "n/" + item["id"] + ".html",
           "published_at": item["at"], "refs": item["refs"]}
    store.write_json(config.OUT_DIR + f"/publish-{article['slug']}.json", out)
    store.append_audit(config.AUDIT_FILE, {"act": "publish_now", "slug": article["slug"],
                                           "id": item["id"], "hash": art_mod.body_hash(article)})
    return out


def export(article, write=False):
    ok, why = gate.can_publish(article)
    if not ok:
        return {"ok": False, "reason": why}
    if re.search(r"https?://", art_mod.body_text(article)):
        return {"ok": False, "reason": "نص الخبر فيه رابط — القاعدة: مفيش لينكات جوه نص الخبر"}

    scheduled_doc = store.read_json(config.SCHEDULED) or {}
    paused = bool(scheduled_doc.get("paused"))
    item = to_scheduled_item(article)
    out = {"ok": True, "paused": paused, "item": item,
           "target": "data/scheduled.json" if not paused else "content/data/pending_schedule.json"}

    if paused:
        pending = store.read_json(config.DATA_DIR + "/pending_schedule.json", {"version": 1, "items": []})
        pending["items"] = [i for i in pending.get("items", []) if i.get("id") != item["id"]] + [item]
        pending["note"] = ("طابور جاهز للنشر. المستودع فيه data/scheduled.json paused=true، "
                           "فمفيش جدولة فعلية لحد ما الربط يتفتح.")
        store.write_json(config.DATA_DIR + "/pending_schedule.json", pending)
        out["reason"] = ("الجدولة مقفولة في المستودع (data/scheduled.json → paused=true): "
                         "العنصر اتحفظ في content/data/pending_schedule.json ومستني فتح الربط")
    elif write:
        scheduled_doc.setdefault("items", []).append(item)
        store.write_json(config.SCHEDULED, scheduled_doc)
        out["written"] = True
    else:
        out["reason"] = "الجدولة مفتوحة: استخدم --write عشان يتكتب فعلًا في data/scheduled.json"

    store.write_json(config.OUT_DIR + f"/export-{article['slug']}.json", out)
    store.append_audit(config.AUDIT_FILE, {"act": "export", "slug": article["slug"],
                                           "paused": paused, "written": bool(out.get("written"))})
    return out
