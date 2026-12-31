"""بوابة المراجعة: مفيش نشر قبل اعتماد بشري موثق، ولو النص اتغيّر بعد الاعتماد يبقى باطل.

نفس أدوار بوابة النشر الموجودة في المستودع (chairman / editor_in_chief)، ونفس فكرة
سجل التدقيق، عشان النظام الجديد ما يفتحش مسار نشر تاني.
"""
from . import article as art_mod, config, store

ROLES = ("chairman", "editor_in_chief")
MIN_REASON = 10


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


def approve(article, actor_name, role, reason):
    if article.get("status") not in ("submitted", "approved"):
        return {"ok": False, "reason": f"الحالة {article.get('status')} — لازم يتبعت للمراجعة الأول"}
    if role not in ROLES:
        return {"ok": False, "reason": f"الدور {role} مش من أدوار الاعتماد {ROLES}"}
    if len(str(reason or "").strip()) < MIN_REASON:
        return {"ok": False, "reason": f"سبب الاعتماد لازم {MIN_REASON} حرف على الأقل"}
    article["status"] = "approved"
    article["review"] = {"actor": actor_name, "role": role, "reason": reason,
                         "at": store.now_ms(), "approved_hash": art_mod.body_hash(article)}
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
    """الشرط الوحيد للنشر: معتمد + النص ما اتغيّرش بعد الاعتماد."""
    if article.get("status") != "approved":
        return False, f"الحالة {article.get('status')} مش معتمدة"
    approved_hash = (article.get("review") or {}).get("approved_hash")
    if not approved_hash:
        return False, "مفيش بصمة اعتماد مسجلة"
    if approved_hash != art_mod.body_hash(article):
        return False, "النص اتغيّر بعد الاعتماد — لازم مراجعة تانية"
    return True, "معتمد ومطابق"
