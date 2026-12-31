"""بوابة المراجعة: مفيش نشر قبل مراجعة محتوى مسجلة + اعتماد موثق،
ولو النص اتغيّر بعد المراجعة أو الاعتماد يبقى باطل.

قاعدة صاحب الموقع (31 ديسمبر 2026):
- أي مقال بيتنشر، مراجعة محتوى (ChatGPT) تعدي عليه الأول، والمصادر تتحقق فعليًا:
  الرابط شغال والمحتوى بيدعم اللي مكتوب.
- بعد ما المراجعة تعدي، الاعتماد والنشر بيمشوا على طول من غير رجوع للمستخدم.
- مفيش لينكات جوه نص الخبر. المصادر بتتحفظ كبيانات في ملف المقال للمراجعة والتدقيق
  ومش بتظهر في المنشور.
"""
from . import article as art_mod, config, store

ROLES = ("chairman", "editor_in_chief")
MIN_REASON = 10
VERDICTS = ("pass", "fail")


def submit(article):
    checks = article.get("checks") or {}
    if not checks.get("passed"):
        return {"ok": False, "reason": "الفحص فيه فشل — مفيش إرسال للمراجعة قبل إصلاحه",
                "failures": checks.get("failures", [])}
    article["status"] = "submitted"
    article["submitted_at"] = store.now_ms()
    art_mod.save(article)
    store.append_audit(config.AUDIT_FILE, {"act": "submit", "slug": article["slug"],
                                           "hash": art_mod.body_hash(article)})
    return {"ok": True, "status": "submitted"}


def record_review(article, reviewer, verdict, notes="", sources=None):
    """تسجيل مراجعة المحتوى (ChatGPT) ونتيجة التحقق الفعلي من كل مصدر."""
    if verdict not in VERDICTS:
        return {"ok": False, "reason": f"verdict لازم يكون واحد من {VERDICTS}"}
    if not str(reviewer or "").strip():
        return {"ok": False, "reason": "لازم اسم المراجع"}
    sources = sources or {}
    unverified = [u for u, r in sources.items() if not (r or {}).get("ok")]
    article["ai_review"] = {
        "reviewer": str(reviewer).strip(),
        "verdict": verdict,
        "notes": str(notes or "").strip(),
        "sources": sources,
        "sources_verified": bool(sources) and not unverified,
        "unverified_sources": unverified,
        "at": store.now_ms(),
        "reviewed_hash": art_mod.body_hash(article),
    }
    art_mod.save(article)
    store.append_audit(config.AUDIT_FILE, {"act": "review", "slug": article["slug"],
                                           "reviewer": article["ai_review"]["reviewer"],
                                           "verdict": verdict,
                                           "sources_ok": article["ai_review"]["sources_verified"],
                                           "hash": article["ai_review"]["reviewed_hash"]})
    return {"ok": True, "verdict": verdict,
            "sources_verified": article["ai_review"]["sources_verified"],
            "unverified_sources": unverified}


def review_blockers(article):
    """الأسباب اللي تمنع الاعتماد من ناحية المراجعة. قائمة فاضية = جاهز للاعتماد."""
    rv = article.get("ai_review") or {}
    if not rv:
        return ["مفيش مراجعة محتوى مسجلة (ChatGPT) — الاعتماد مرفوض قبلها"]
    out = []
    if rv.get("verdict") != "pass":
        out.append(f"نتيجة المراجعة {rv.get('verdict')} مش pass")
    if rv.get("reviewed_hash") != art_mod.body_hash(article):
        out.append("النص اتغيّر بعد المراجعة — مراجعة تانية مطلوبة")
    if not rv.get("sources_verified"):
        bad = rv.get("unverified_sources") or []
        out.append("المصادر مااتحققتش فعليًا" + (f": {bad}" if bad else ""))
    return out


def approve(article, actor_name, role, reason):
    if article.get("status") not in ("submitted", "approved"):
        return {"ok": False, "reason": f"الحالة {article.get('status')} — لازم يتبعت للمراجعة الأول"}
    if role not in ROLES:
        return {"ok": False, "reason": f"الدور {role} مش من أدوار الاعتماد {ROLES}"}
    if len(str(reason or "").strip()) < MIN_REASON:
        return {"ok": False, "reason": f"سبب الاعتماد لازم {MIN_REASON} حرف على الأقل"}
    blockers = review_blockers(article)
    if blockers:
        return {"ok": False, "reason": "؛ ".join(blockers), "blockers": blockers}
    article["status"] = "approved"
    article["review"] = {"actor": actor_name, "role": role, "reason": reason,
                         "at": store.now_ms(), "approved_hash": art_mod.body_hash(article),
                         "ai_review_hash": (article.get("ai_review") or {}).get("reviewed_hash")}
    art_mod.save(article)
    store.append_audit(config.AUDIT_FILE, {"act": "approve", "slug": article["slug"], "actor": actor_name,
                                           "role": role, "reason": reason,
                                           "hash": article["review"]["approved_hash"]})
    return {"ok": True, "status": "approved"}


def reject(article, actor_name, role, reason):
    if len(str(reason or "").strip()) < MIN_REASON:
        return {"ok": False, "reason": f"سبب الرفض لازم {MIN_REASON} حرف على الأقل"}
    article["status"] = "rejected"
    article["review"] = {"actor": actor_name, "role": role, "reason": reason, "at": store.now_ms()}
    art_mod.save(article)
    store.append_audit(config.AUDIT_FILE, {"act": "reject", "slug": article["slug"], "actor": actor_name,
                                           "role": role, "reason": reason})
    return {"ok": True, "status": "rejected"}


def can_publish(article):
    """الشرط للنشر: معتمد + النص ما اتغيّرش بعد الاعتماد."""
    if article.get("status") != "approved":
        return False, f"الحالة {article.get('status')} مش معتمدة"
    approved_hash = (article.get("review") or {}).get("approved_hash")
    if not approved_hash:
        return False, "مفيش بصمة اعتماد مسجلة"
    if approved_hash != art_mod.body_hash(article):
        return False, "النص اتغيّر بعد الاعتماد — لازم مراجعة تانية"
    return True, "معتمد ومطابق"
