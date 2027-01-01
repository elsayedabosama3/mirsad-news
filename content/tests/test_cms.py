"""اختبارات النظام على بيانات حقيقية: التطبيع، التكرار، البوابة، التصدير."""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cms import arabic, article as art_mod, config, dedupe, gate, inventory, schedule, seo  # noqa: E402


def make_article(**over):
    base = {
        "slug": "test-article", "title": "سعر الذهب في مصر: كيف يُحسب سعر الجرام في السوق المحلي",
        "meta_description": "شرح مبسط لطريقة حساب سعر جرام الذهب في مصر من سعر الأونصة العالمي، "
                            "وما يضاف عليه من مصنعية ودمغة وضريبة عند الشراء من محلات الصاغة.",
        "category": "مقالات", "keywords": ["سعر الذهب"],
        "body": [{"h": "أولا"}, {"p": "سعر الذهب في مصر يُحسب من الأونصة العالمية بسعر الدولار. " * 25},
                 {"h": "ثانيا"}, {"p": "المصنعية والدمغة تُضاف على السعر المعلن عند الشراء. " * 25}],
        "sources": [{"name": "أ", "url": "https://a.example/x"}, {"name": "ب", "url": "https://b.example/y"}],
        "internal_links": [{"anchor": "أ", "url": config.SITE + "n/abc.html"},
                           {"anchor": "ب", "url": config.SITE + "n/def.html"}],
        "image": {"path": "photos/x.png", "alt": "نص بديل"},
        "status": "draft",
    }
    base.update(over)
    return base


def verified_sources(art, ok=True):
    return {s["url"]: {"status": 200 if ok else 404, "ok": ok} for s in art["sources"]}


class TempRepo(unittest.TestCase):
    """الاختبارات ما تكتبش في المستودع: مسارات مؤقتة للمقالات والسجل والتقارير."""

    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="cms-test-")
        self._saved = (config.ARTICLES_DIR, config.DATA_DIR, config.OUT_DIR, config.AUDIT_FILE, config.NEWS, config.SCHEDULED)
        config.ARTICLES_DIR = os.path.join(self._tmp, "articles")
        config.DATA_DIR = os.path.join(self._tmp, "data")
        config.OUT_DIR = os.path.join(self._tmp, "out")
        config.AUDIT_FILE = os.path.join(self._tmp, "data", "audit.jsonl")
        config.NEWS = os.path.join(self._tmp, "news.json")
        with open(config.NEWS, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "news": []}, f)
        config.SCHEDULED = os.path.join(self._tmp, "scheduled.json")
        with open(config.SCHEDULED, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "paused": False, "items": []}, f)
        for d in (config.ARTICLES_DIR, config.DATA_DIR, config.OUT_DIR):
            os.makedirs(d, exist_ok=True)

    def tearDown(self):
        config.ARTICLES_DIR, config.DATA_DIR, config.OUT_DIR, config.AUDIT_FILE, config.NEWS, config.SCHEDULED = self._saved
        shutil.rmtree(self._tmp, ignore_errors=True)


class TestArabic(unittest.TestCase):
    def test_normalize_unifies_letters(self):
        self.assertEqual(arabic.normalize("أسعارُ الذّهب"), "اسعار الذهب")
        self.assertEqual(arabic.normalize("مصنعية"), arabic.normalize("مَصْنَعِيَّة"))
        self.assertEqual(arabic.normalize("١٢٣"), "123")

    def test_tokens_drop_stopwords(self):
        self.assertNotIn("في", arabic.tokens("سعر الذهب في مصر"))
        self.assertIn("الذهب", arabic.tokens("سعر الذهب في مصر"))


class TestDedupe(unittest.TestCase):
    def test_same_story_two_phrasings_is_caught(self):
        items = [{"id": "1", "title": "سعر الذهب اليوم في مصر ينخفض مع بداية تعاملات الخميس", "cat": "x",
                  "src": "s", "url": "u", "at": 0, "origin": "", "body": ""}]
        corpus = dedupe.Corpus(items)
        score, _ = corpus.best("سعر الذهب اليوم في مصر ينخفض مع بداية التعاملات الخميس", title="سعر الذهب اليوم في مصر ينخفض مع بداية التعاملات الخميس")
        self.assertGreater(score, config.DUP_BLOCK)

    def test_unrelated_topic_scores_low(self):
        items = [{"id": "1", "title": "سعر الذهب اليوم في مصر ينخفض", "cat": "x", "src": "s",
                  "url": "u", "at": 0, "origin": "", "body": ""}]
        score, _ = dedupe.Corpus(items).best("مباراة الأهلي والزمالك في الدوري المصري",
                                            title="مباراة الأهلي والزمالك في الدوري المصري")
        self.assertLess(score, config.DUP_WARN)


class TestGate(TempRepo):
    def test_export_refused_before_approval(self):
        art = make_article(status="submitted")
        ok, why = gate.can_publish(art)
        self.assertFalse(ok)
        self.assertIn("مش معتمدة", why)

    def test_approve_refused_without_review(self):
        art = make_article(status="submitted")
        res = gate.approve(art, "Elsayed Mohamed", "chairman", "اعتماد بعد مراجعة الأرقام والمصادر")
        self.assertFalse(res["ok"])
        self.assertIn("مراجعة", res["reason"])

    def test_approve_refused_when_sources_not_verified(self):
        art = make_article(status="submitted")
        gate.record_review(art, "ChatGPT", "pass", "المراجعة تمام", verified_sources(art, ok=False))
        res = gate.approve(art, "Elsayed Mohamed", "chairman", "اعتماد بعد مراجعة الأرقام والمصادر")
        self.assertFalse(res["ok"])
        self.assertIn("المصادر", res["reason"])

    def test_approve_refused_when_review_failed(self):
        art = make_article(status="submitted")
        gate.record_review(art, "ChatGPT", "fail", "فيه أرقام مش مدعومة", verified_sources(art))
        res = gate.approve(art, "Elsayed Mohamed", "chairman", "اعتماد بعد مراجعة الأرقام والمصادر")
        self.assertFalse(res["ok"])

    def test_review_then_approve_then_export_allowed(self):
        art = make_article(status="submitted")
        rv = gate.record_review(art, "ChatGPT", "pass", "المراجعة تمام والمصادر مؤكدة", verified_sources(art))
        self.assertTrue(rv["ok"])
        self.assertTrue(rv["sources_verified"])
        res = gate.approve(art, "Elsayed Mohamed", "chairman", "اعتماد آلي بعد مراجعة ناجحة للمحتوى والمصادر")
        self.assertTrue(res["ok"])
        ok, _ = gate.can_publish(art)
        self.assertTrue(ok)

    def test_body_change_after_review_voids_it(self):
        art = make_article(status="submitted")
        gate.record_review(art, "ChatGPT", "pass", "المراجعة تمام والمصادر مؤكدة", verified_sources(art))
        art["body"][1]["p"] = "نص مختلف تماما"
        res = gate.approve(art, "Elsayed Mohamed", "chairman", "اعتماد بعد مراجعة الأرقام والمصادر")
        self.assertFalse(res["ok"])
        self.assertIn("اتغيّر", res["reason"])

    def test_body_change_after_approval_voids_it(self):
        art = make_article(status="submitted")
        gate.record_review(art, "ChatGPT", "pass", "المراجعة تمام والمصادر مؤكدة", verified_sources(art))
        gate.approve(art, "Elsayed", "chairman", "اعتماد بعد مراجعة المصادر والأرقام")
        art["body"][1]["p"] = "نص مختلف تماما"
        ok, why = gate.can_publish(art)
        self.assertFalse(ok)
        self.assertIn("اتغيّر", why)

    def test_wrong_role_refused(self):
        art = make_article(status="submitted")
        res = gate.approve(art, "someone", "intern", "سبب طويل بما يكفي للاعتماد")
        self.assertFalse(res["ok"])

    def test_short_reason_refused(self):
        art = make_article(status="submitted")
        res = gate.approve(art, "Elsayed", "chairman", "تمام")
        self.assertFalse(res["ok"])


class TestSeo(unittest.TestCase):
    def test_long_title_fails(self):
        art = make_article(title="ع" * 90)
        checks = seo.check(art, index=None)
        self.assertFalse(checks["passed"])

    def test_good_article_passes(self):
        checks = seo.check(make_article(), index=None)
        self.assertTrue(checks["passed"], checks["failures"])

    def test_raw_url_in_body_fails(self):
        art = make_article()
        art["body"][1]["p"] = "شوف https://example.com/kbir للتفاصيل"
        checks = seo.check(art, index=None)
        item = [c for c in checks["items"] if c["name"] == "مفيش روابط في نص الخبر"][0]
        self.assertEqual(item["status"], "fail")
        self.assertFalse(checks["passed"])


class TestExportShape(TempRepo):
    def test_news_item_matches_repo_schema(self):
        art = make_article(status="submitted", publish_at="2027-01-10T10:00:00+02:00")
        gate.record_review(art, "ChatGPT", "pass", "المراجعة تمام والمصادر مؤكدة", verified_sources(art))
        gate.approve(art, "Elsayed", "chairman", "اعتماد بعد مراجعة الأرقام والمصادر")
        item = schedule.to_news_item(art)
        real = json.load(open(os.path.join(os.environ.get("MIRSAD_REPO", "."), "data", "news.json"),
                              encoding="utf-8"))["news"][0]
        missing = [k for k in real if k not in item]
        self.assertEqual(missing, [], f"حقول ناقصة عن شكل المستودع: {missing}")
        self.assertEqual(item["origin"], "own")
        self.assertEqual(item["cat"], "مقالات")
        self.assertEqual(item["auto"], 0)

    def test_exported_item_has_no_links_or_refs(self):
        art = make_article(status="submitted", publish_at="2027-01-10T10:00:00+02:00")
        gate.record_review(art, "ChatGPT", "pass", "المراجعة تمام والمصادر مؤكدة", verified_sources(art))
        gate.approve(art, "Elsayed", "chairman", "اعتماد بعد مراجعة الأرقام والمصادر")
        for item in (schedule.to_news_item(art), schedule.to_scheduled_item(art)):
            self.assertEqual(item["refs"], "")
            self.assertNotIn("http", item["b"])

    def test_export_refuses_body_with_links(self):
        art = make_article(status="submitted", publish_at="2027-01-10T10:00:00+02:00")
        art["body"][1]["p"] = art["body"][1]["p"] + " https://example.com/x"
        gate.record_review(art, "ChatGPT", "pass", "المراجعة تمام والمصادر مؤكدة", verified_sources(art))
        gate.approve(art, "Elsayed", "chairman", "اعتماد بعد مراجعة الأرقام والمصادر")
        res = schedule.export(art, write=False)
        self.assertFalse(res["ok"])
        self.assertIn("رابط", res["reason"])

    def test_publish_now_writes_news_row(self):
        art = make_article(status="submitted", publish_at="2027-01-10T10:00:00+02:00")
        gate.record_review(art, "ChatGPT", "pass", "المراجعة تمام والمصادر مؤكدة", verified_sources(art))
        gate.approve(art, "Elsayed", "chairman", "اعتماد بعد مراجعة الأرقام والمصادر")
        res = schedule.publish_now(art)
        self.assertTrue(res["ok"], res)
        news = json.load(open(config.NEWS, encoding="utf-8"))
        row = news["news"][0]
        self.assertEqual(row["id"], res["id"])
        self.assertEqual(row["st"], "published")
        self.assertEqual(row["refs"], "")
        self.assertNotIn("http", row["b"])

    def test_publish_now_is_idempotent(self):
        art = make_article(status="submitted", publish_at="2027-01-10T10:00:00+02:00")
        gate.record_review(art, "ChatGPT", "pass", "المراجعة تمام والمصادر مؤكدة", verified_sources(art))
        gate.approve(art, "Elsayed", "chairman", "اعتماد بعد مراجعة الأرقام والمصادر")
        self.assertTrue(schedule.publish_now(art)["ok"])
        second = schedule.publish_now(art)
        self.assertFalse(second["ok"])
        self.assertEqual(len(json.load(open(config.NEWS, encoding="utf-8"))["news"]), 1)

    def test_publish_now_refused_without_approval(self):
        art = make_article(status="submitted", publish_at="2027-01-10T10:00:00+02:00")
        res = schedule.publish_now(art)
        self.assertFalse(res["ok"])

    def test_publish_now_refused_when_publishing_paused(self):
        art = make_article(status="submitted", publish_at="2027-01-10T10:00:00+02:00")
        gate.record_review(art, "ChatGPT", "pass", "المراجعة تمام والمصادر مؤكدة", verified_sources(art))
        gate.approve(art, "Elsayed", "chairman", "اعتماد بعد مراجعة الأرقام والمصادر")
        with open(config.SCHEDULED, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "paused": True, "items": []}, f)
        res = schedule.publish_now(art)
        self.assertFalse(res["ok"])
        self.assertIn("paused", res["reason"])
        self.assertEqual(json.load(open(config.NEWS, encoding="utf-8"))["news"], [])

    def test_item_id_is_stable(self):
        art = make_article()
        self.assertEqual(schedule.news_item_id(art["slug"]), schedule.news_item_id(art["slug"]))
        self.assertEqual(len(schedule.news_item_id(art["slug"])), 13)


class TestRealRepoData(unittest.TestCase):
    """لو المستودع موجود، نتأكد إن الجرد بيشتغل على المحتوى الحقيقي."""

    def setUp(self):
        if not os.path.exists(config.NEWS):
            self.skipTest("مفيش data/news.json")
        self._tmp = tempfile.mkdtemp(prefix="cms-index-")
        self._saved = (config.INDEX_FILE, config.OUT_DIR)
        config.INDEX_FILE = os.path.join(self._tmp, "content_index.json")
        config.OUT_DIR = self._tmp

    def tearDown(self):
        if getattr(self, "_saved", None):
            config.INDEX_FILE, config.OUT_DIR = self._saved
            shutil.rmtree(self._tmp, ignore_errors=True)

    def test_inventory_runs_on_real_data(self):
        idx = inventory.build()
        self.assertGreater(idx["total"], 50)
        self.assertIn("categories", idx)
        self.assertGreaterEqual(idx["duplicate_cluster_count"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
