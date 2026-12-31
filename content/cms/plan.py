"""خطة النشر: خلطة محتوى دائم (evergreen) + موضوعات رائجة + محلي، بمواعيد فعلية.

الخطة مبنية على دليل مش على رأي: كل خانة ليها أرقام طلب من demand.json، وحارس تكرار
من المحتوى المنشور، ولينكات داخلية حقيقية من صفحات الموقع.
"""
import datetime

from . import arabic, config, dedupe, store

EVERGREEN = {"سعر الذهب", "سعر الدولار", "التضخم في مصر", "أسعار الفائدة",
             "أسعار العقارات", "الحد الأدنى للأجور", "الغاز الطبيعي", "البورصة المصرية"}
LOCAL = {"المحلة الكبرى"}
CADENCE_WEEKDAYS = (6, 1, 3)  # الأحد والثلاثاء والخميس (weekday: الاثنين=0)
PUBLISH_HOUR = 10  # بتوقيت القاهرة، نفس ميعاد النشر المجدول في المستودع


def _next_days(start, count, weekdays):
    out, d = [], start
    while len(out) < count:
        if d.weekday() in weekdays:
            out.append(d)
        d += datetime.timedelta(days=1)
    return out


def _related_links(index, topic, limit=4):
    """لينكات داخلية حقيقية: أقرب المواد المنشورة للموضوع، بترتيب التشابه."""
    want = arabic.token_set(topic)
    scored = []
    for it in index["items"]:
        s = arabic.jaccard(want, arabic.token_set(it["title"]))
        if s > 0:
            scored.append((s, it))
    scored.sort(key=lambda x: -x[0])
    return [{"anchor": it["title"][:70], "url": it["url"]} for _, it in scored[:limit]]


TREND_RELEVANT = ("دولار", "ذهب", "جنيه", "بورصه", "بورصة", "اسعار", "سعر", "بنك", "كهربا", "غاز", "تصالح",
                  "قرار", "محافظ", "ضرايب", "جمارك", "اقتصاد", "تموين", "عقار", "اجور", "معاش", "تمويل", "قرض",
                  "شركه", "مصنع", "تصدير", "استيراد", "بترول", "نفط", "ميزانيه", "موازنه", "ضريبه", "راتب")


def _trend_relevant(term):
    n = arabic.normalize(term)
    return any(k in n for k in (arabic.normalize(x) for x in TREND_RELEVANT))


def build(weeks=2, start=None, tz_offset=2):
    index = store.read_json(config.INDEX_FILE)
    demand = store.read_json(config.DEMAND_FILE)
    if not index or not demand:
        raise SystemExit("شغّل `index` و`demand` الأول.")

    corpus = dedupe.Corpus(index["items"])
    today = start or datetime.date.today()
    slots_days = _next_days(today + datetime.timedelta(days=1), weeks * len(CADENCE_WEEKDAYS), CADENCE_WEEKDAYS)

    ranked = demand["topics"]
    # كل موضوع واخد نوعه، والترتيب العام بالأولوية (الفرصة)
    queue = []
    for t in ranked:
        kind = "local" if t["seed"] in LOCAL else ("evergreen" if t["seed"] in EVERGREEN else "trending")
        queue.append((kind, t))
    # الترندات بس اللي ليها علاقة بمجال الموقع: مفيش رياضة ولا فنون في خطة الاقتصاد
    trends = [t for t in demand.get("trends_today", [])
              if t.get("term") and _trend_relevant(t["term"])]

    order = ["evergreen", "trending", "local"]
    slots, used_topics, ti = [], set(), 0
    for i, day in enumerate(slots_days):
        want = order[i % len(order)]
        pick = None
        for kind, cand in queue:            # الأولوية لنوع الخانة
            if kind == want and cand["seed"] not in used_topics:
                pick = (kind, cand)
                break
        if pick is None:                    # النوع خلص: أقوى موضوع متبقي
            for kind, cand in queue:
                if cand["seed"] not in used_topics:
                    pick = (kind, cand)
                    break
        if pick is None and trends:         # آخر حل: ترند مرتبط بالمجال
            trend = trends[ti % len(trends)]
            ti += 1
            if trend["term"] in used_topics:
                continue
            pick = ("trending", {
                "seed": trend["term"], "demand_score": len(trend.get("news", [])) * 10,
                "coverage_items": 0, "opportunity": 0.0, "intent_hits": 0,
                "suggestion_count": 0, "coverage_ratio": 0.0,
                "suggestions": [], "coverage_sample": [], "source": "google_trends"})
        if pick is None:
            continue
        kind, topic = pick
        if topic in [c for _, c in queue]:
            queue = [(k, c) for k, c in queue if c is not topic]
        used_topics.add(topic["seed"])
        dup_score, dup_item = corpus.best(topic["seed"], title=topic["seed"])
        publish_at = datetime.datetime.combine(day, datetime.time(PUBLISH_HOUR, 0))
        slots.append({
            "slot": len(slots) + 1,
            "date": day.isoformat(),
            "weekday_ar": ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"][day.weekday()],
            "publish_at": publish_at.strftime("%Y-%m-%dT%H:%M:%S") + ("+02:00" if tz_offset == 2 else ""),
            "kind": kind,
            "category": config.ARTICLE_CATEGORY,
            "topic": topic["seed"],
            "demand_evidence": {
                "google_suggestions": topic.get("suggestion_count", 0),
                "intent_hits": topic.get("intent_hits", 0),
                "demand_score": topic.get("demand_score", 0),
                "source": topic.get("source", ""),
                "sample_queries": topic.get("suggestions", [])[:6],
            },
            "our_coverage_items": topic.get("coverage_items", 0),
            "coverage_sample": topic.get("coverage_sample", []),
            "dedupe_guard": {"best_existing_similarity": round(dup_score, 3),
                             "closest_existing": (dup_item or {}).get("title", ""),
                             "limit": config.DUP_BLOCK},
            "internal_links": _related_links(index, topic["seed"]),
            "angle": "",
        })

    # زاوية الكتابة لكل نوع
    angles = {
        "evergreen": "شرح دائم: الأرقام الحالية + كيف تُحسب + ما الذي يحرّكها، بلغة قارئ غير متخصص.",
        "trending": "تحليل مرتبط بما يبحث عنه الناس الآن، بأرقام موثقة وتاريخ نشر واضح لكل معلومة.",
        "local": "زاوية محلية: الخبر من المحلة الكبرى وأثره العملي على السكان، بمصادر محلية.",
    }
    for s in slots:
        s["angle"] = angles[s["kind"]]

    plan = {"built_at": store.now_ms(), "weeks": weeks, "cadence": "3 مقالات أسبوعيًا (أحد/ثلاثاء/خميس) 10:00 القاهرة",
            "slots": slots,
            "guards": ["لا كتابة في موضوع تشابهه مع عنوان منشور >= %.2f" % config.DUP_BLOCK,
                       "كل مقال لازم مصدرين على الأقل بروابط تفتح",
                       "النشر مش هيحصل غير بعد اعتماد المستخدم من قناة موثوقة"]}
    store.write_json(config.PLAN_FILE, plan)

    lines = ["# خطة النشر — أسبوعين", "",
             f"الإيقاع: {plan['cadence']}. المواعيد بتوقيت القاهرة.", "",
             "| # | التاريخ | النوع | الموضوع | طلب (اقتراحات/نية) | تغطيتنا | أقرب مادة موجودة |",
             "|---|---|---|---|---|---|---|"]
    for s in slots:
        d = s["demand_evidence"]
        lines.append(f"| {s['slot']} | {s['date']} ({s['weekday_ar']}) | {s['kind']} | {s['topic']} | "
                     f"{d['google_suggestions']}/{d['intent_hits']} | {s['our_coverage_items']} | "
                     f"{s['dedupe_guard']['closest_existing'][:50]} ({s['dedupe_guard']['best_existing_similarity']}) |")
    lines += ["", "## الزوايا", ""]
    for s in slots:
        lines.append(f"### {s['slot']}. {s['topic']} — {s['date']}")
        lines.append(f"- {s['angle']}")
        if s["demand_evidence"]["sample_queries"]:
            lines.append("- استعلامات فعلية: " + "، ".join(s["demand_evidence"]["sample_queries"][:5]))
        if s["internal_links"]:
            lines.append("- لينكات داخلية مقترحة: " + "، ".join(l["anchor"] for l in s["internal_links"][:3]))
        lines.append("")
    store.write_text(config.OUT_DIR + "/plan.md", "\n".join(lines) + "\n")
    return plan


if __name__ == "__main__":
    print(len(build()["slots"]))
