"""واجهة سطر الأوامر لنظام إدارة المحتوى."""
import argparse
import datetime
import json

from . import (article as art_mod, config, demand, gate, inventory, perf, plan,
               schedule, seo, store)


def _print_checks(checks):
    for it in checks.get("items", []):
        mark = {"pass": "✓", "warn": "!", "fail": "✗"}.get(it["status"], "?")
        print(f"  {mark} {it['name']}: {it['detail']}")
    if checks.get("structural_errors"):
        print("  أخطاء بنيوية:", "، ".join(checks["structural_errors"]))
    print("  النتيجة:", "ناجح" if checks.get("passed") else "فيه فشل")


def cmd_index(args):
    idx = inventory.build()
    print(f"جرد: {idx['total']} مادة | تكرار: {idx['duplicate_cluster_count']} مجموعة | "
          f"أقسام فاضية: {[c for c in idx['categories_in_nav'] if c not in idx['categories']]}")
    print("التقرير:", config.OUT_DIR + "/inventory-report.md")


def cmd_demand(args):
    d = demand.build(offline=args.offline)
    for r in d["topics"][:8]:
        print(f"  {r['opportunity']:>6}  {r['seed']:<32} اقتراحات={r['suggestion_count']:<3} تغطيتنا={r['coverage_items']}")
    print("ترندات النهارده:", len(d["trends_today"]), "| التقرير:", config.OUT_DIR + "/demand-report.md")


def cmd_plan(args):
    start = datetime.date.fromisoformat(args.start) if args.start else None
    p = plan.build(weeks=args.weeks, start=start)
    for s in p["slots"]:
        print(f"  {s['slot']:>2}. {s['date']} {s['weekday_ar']:<7} {s['kind']:<9} {s['topic']}")
    print("الخطة:", config.OUT_DIR + "/plan.md")


def cmd_check(args):
    art = art_mod.load(args.slug)
    checks = seo.check(art, verify=args.verify)
    art_mod.save(art)
    _print_checks(checks)
    if args.verify and art.get("_link_status"):
        bad = {u: r for u, r in art["_link_status"].items() if not r["ok"]}
        print("  لينكات فاشلة:", bad if bad else "مفيش")
        art.pop("_link_status", None)
        art_mod.save(art)


def cmd_links(args):
    idx = store.read_json(config.INDEX_FILE)
    art = art_mod.load(args.slug)
    for s in seo.internal_link_suggestions(idx, art):
        print(f"  {s['similarity']:<6} {s['anchor']}  ->  {s['url']}")


def cmd_submit(args):
    print(gate.submit(art_mod.load(args.slug)))


def cmd_review(args):
    art = art_mod.load(args.slug)
    sources = None
    if args.verify_sources:
        sources = seo.verify_links([s["url"] for s in (art.get("sources") or [])])
        bad = {u: r for u, r in sources.items() if not r["ok"]}
        print("  المصادر:", f"{len(sources) - len(bad)}/{len(sources)} شغال" +
              (f" | فاشل: {list(bad)}" if bad else ""))
    print(gate.record_review(art, args.reviewer, args.verdict, args.notes, sources))


def cmd_approve(args):
    art = art_mod.load(args.slug)
    res = gate.approve(art, args.actor, args.role, args.reason)
    print(res)


def cmd_reject(args):
    art = art_mod.load(args.slug)
    print(gate.reject(art, args.actor, args.role, args.reason))


def cmd_publish(args):
    art = art_mod.load(args.slug)
    res = schedule.publish_now(art)
    print(json.dumps(res, ensure_ascii=False, indent=1))


def cmd_export(args):
    art = art_mod.load(args.slug)
    res = schedule.export(art, write=args.write)
    print(json.dumps({k: v for k, v in res.items() if k != "item"}, ensure_ascii=False, indent=1))
    if res.get("ok"):
        print("العنصر الجاهز:", config.OUT_DIR + f"/export-{art['slug']}.json")


def cmd_perf(args):
    p = perf.build(days_old=args.days)
    print("تحليلات متاحة:", p["analytics_available"])
    if not p["analytics_available"]:
        print("insufficient_data — المطلوب:", "؛ ".join(p["missing"]))
    for c in p["refresh_candidates"]:
        print("  تحديث:", c["title"][:60], "|", "؛ ".join(c["reasons"]))


def cmd_report(args):
    """حزمة المراجعة: جرد + طلب + خطة + مقال، في ملف واحد."""
    idx = store.read_json(config.INDEX_FILE) or {}
    dem = store.read_json(config.DEMAND_FILE) or {}
    pl = store.read_json(config.PLAN_FILE) or {}
    arts = art_mod.list_all()
    parts = ["# حزمة مراجعة نظام المحتوى — مِرصد", "",
             f"تاريخ الإنشاء: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')}", ""]
    for f in ("inventory-report.md", "demand-report.md", "plan.md"):
        path = config.OUT_DIR + "/" + f
        try:
            parts += ["\n---\n", open(path, encoding="utf-8").read()]
        except FileNotFoundError:
            parts += [f"\n(مفيش {f})\n"]
    for a in arts:
        parts += ["\n---\n", art_mod.to_markdown(a), "\n", seo.report_markdown(a)]
    out = config.OUT_DIR + "/review-package.md"
    store.write_text(out, "\n".join(parts))
    print("حزمة المراجعة:", out, "| مقالات:", len(arts))


def main(argv=None):
    p = argparse.ArgumentParser(prog="cms", description="نظام إدارة المحتوى لمِرصد")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("index", help="جرد المحتوى المنشور").set_defaults(fn=cmd_index)

    d = sub.add_parser("demand", help="قياس الطلب على البحث")
    d.add_argument("--offline", action="store_true")
    d.set_defaults(fn=cmd_demand)

    pl = sub.add_parser("plan", help="خطة النشر")
    pl.add_argument("--weeks", type=int, default=2)
    pl.add_argument("--start")
    pl.set_defaults(fn=cmd_plan)

    c = sub.add_parser("check", help="فحص مقال")
    c.add_argument("slug")
    c.add_argument("--verify", action="store_true", help="افتح اللينكات فعلًا")
    c.set_defaults(fn=cmd_check)

    l = sub.add_parser("links", help="اقتراح لينكات داخلية")
    l.add_argument("slug")
    l.set_defaults(fn=cmd_links)

    s = sub.add_parser("submit", help="إرسال للمراجعة")
    s.add_argument("slug")
    s.set_defaults(fn=cmd_submit)

    rv = sub.add_parser("review", help="تسجيل مراجعة المحتوى (ChatGPT) + التحقق من المصادر")
    rv.add_argument("slug")
    rv.add_argument("--reviewer", required=True)
    rv.add_argument("--verdict", required=True, choices=["pass", "fail"])
    rv.add_argument("--notes", default="")
    rv.add_argument("--verify-sources", action="store_true", help="افتح كل مصدر فعليًا وسجّل النتيجة")
    rv.set_defaults(fn=cmd_review)

    ap = sub.add_parser("approve", help="اعتماد")
    ap.add_argument("slug")
    ap.add_argument("--actor", required=True)
    ap.add_argument("--role", required=True)
    ap.add_argument("--reason", required=True)
    ap.set_defaults(fn=cmd_approve)

    rj = sub.add_parser("reject", help="رفض")
    rj.add_argument("slug")
    rj.add_argument("--actor", required=True)
    rj.add_argument("--role", required=True)
    rj.add_argument("--reason", required=True)
    rj.set_defaults(fn=cmd_reject)

    pb = sub.add_parser("publish", help="نشر فوري في data/news.json (بعد نجاح المراجعة والاعتماد)")
    pb.add_argument("slug")
    pb.set_defaults(fn=cmd_publish)

    e = sub.add_parser("export", help="تصدير لمسار النشر المجدول (تاريخ مستقبلي مقصود)")
    e.add_argument("slug")
    e.add_argument("--write", action="store_true")
    e.set_defaults(fn=cmd_export)

    pf = sub.add_parser("perf", help="متابعة الأداء")
    pf.add_argument("--days", type=int, default=90)
    pf.set_defaults(fn=cmd_perf)

    sub.add_parser("report", help="حزمة المراجعة").set_defaults(fn=cmd_report)

    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
