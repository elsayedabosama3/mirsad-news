"""اختبارات النظام على بيانات حقيقية: التطبيع، التكرار، البوابة، التصدير."""
import json
import os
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


class TestGate(unittest.TestCase):
    def test_export_refused_before_approval(self):
        art = make_article(status="submitted")
        ok, why = gate.can_publish(art)
        self.assertFalse(ok)
        self.assertIn("مش معتمدة", why)

    def test_approve_then_export_allowed(self):
        art = make_article(status="submitted")
        res = gate.approve(art, "Elsayed Mohamed", "chairman", "معتمد من صاحب الموقع بعد مراجعة الأرقام")
        self.assertTrue(res["ok"])
        ok, _ = gate.can_publish(art)
        self.assertTrue(ok)

    def test_body_change_after_approval_voids_it(self):
        art = make_article(status="submitted")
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

    def test_raw_url_in_body_warns(self):
        art = make_article()
        art["body"][1]["p"] = "شوف https://example.com/kbir للتفاصيل"
        checks = seo.check(art, index=None)
        warn = [c for c in checks["items"] if c["name"] == "مفيش روابط خام في نص المقال"][0]
        self.assertEqual(warn["status"], "warn")


class TestExportShape(unittest.TestCase):
    def test_news_item_matches_repo_schema(self):
        art = make_article(status="submitted", publish_at="2027-01-10T10:00:00+02:00")
        gate.approve(art, "Elsayed", "chairman", "اعتماد بعد مراجعة الأرقام والمصادر")
        item = schedule.to_news_item(art)
        real = json.load(open(os.path.join(os.environ.get("MIRSAD_REPO", "."), "data", "news.json"),
                              encoding="utf-8"))["news"][0]
        missing = [k for k in real if k not in item]
        self.assertEqual(missing, [], f"حقول ناقصة عن شكل المستودع: {missing}")
        self.assertEqual(item["origin"], "own")
        self.assertEqual(item["cat"], "مقالات")
        self.assertEqual(item["auto"], 0)

    def test_item_id_is_stable(self):
        art = make_article()
        self.assertEqual(schedule.news_item_id(art["slug"]), schedule.news_item_id(art["slug"]))
        self.assertEqual(len(schedule.news_item_id(art["slug"])), 13)


class TestRealRepoData(unittest.TestCase):
    """لو المستودع موجود، نتأكد إن الجرد بيشتغل على المحتوى الحقيقي."""

    def setUp(self):
        if not os.path.exists(config.NEWS):
            self.skipTest("مفيش data/news.json")

    def test_inventory_runs_on_real_data(self):
        idx = inventory.build()
        self.assertGreater(idx["total"], 50)
        self.assertIn("categories", idx)
        self.assertGreaterEqual(idx["duplicate_cluster_count"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
