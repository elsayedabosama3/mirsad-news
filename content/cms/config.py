"""إعدادات نظام إدارة المحتوى لمِرصد. كل المسارات نسبية لجذر المستودع."""
import os

REPO = os.environ.get("MIRSAD_REPO", ".")
SITE = "https://elsayedabosama3.github.io/mirsad-news/"

NEWS = os.path.join(REPO, "data", "news.json")
SCHEDULED = os.path.join(REPO, "data", "scheduled.json")
POLICY = os.path.join(REPO, "data", "publish_policy.json")
EDITORIAL_RULES = os.path.join(REPO, "data", "editorial_rules.json")
GOLD = os.path.join(REPO, "data", "gold.json")

CONTENT_DIR = os.path.join(REPO, "content")
DATA_DIR = os.path.join(CONTENT_DIR, "data")
ARTICLES_DIR = os.path.join(CONTENT_DIR, "articles")
OUT_DIR = os.path.join(CONTENT_DIR, "out")

INDEX_FILE = os.path.join(DATA_DIR, "content_index.json")
DEMAND_FILE = os.path.join(DATA_DIR, "demand.json")
PLAN_FILE = os.path.join(DATA_DIR, "plan.json")
QUEUE_FILE = os.path.join(DATA_DIR, "queue.json")
AUDIT_FILE = os.path.join(DATA_DIR, "audit.jsonl")
PERF_FILE = os.path.join(DATA_DIR, "performance.json")

# قسم المقالات موجود في تنقّل الموقع (home.cats) وفاضي من المحتوى:
ARTICLE_CATEGORY = "مقالات"
ARTICLE_SOURCE = "مرصد الاقتصادية"
ARTICLE_ORIGIN = "own"
ARTICLE_BY = "مِرصد"

# كلمات بذرة لقياس الطلب الحقيقي على البحث (تُستكمل باقتراحات جوجل الفعلية).
SEEDS = [
    "سعر الذهب",
    "سعر الدولار",
    "التضخم في مصر",
    "أسعار الفائدة",
    "البورصة المصرية",
    "التصالح في مخالفات البناء",
    "أسعار العقارات",
    "الحد الأدنى للأجور",
    "المحلة الكبرى",
    "الغاز الطبيعي",
]

# معايير الجودة: نفس أرقام سياسة التحرير عندنا، مكتوبة هنا صراحة عشان الاختبارات.
TITLE_MIN, TITLE_MAX = 30, 65
META_MIN, META_MAX = 120, 160
MIN_WORDS = 400
MIN_SOURCES = 2
MIN_INTERNAL_LINKS = 2
MAX_INTERNAL_LINKS = 6
DUP_BLOCK = 0.62      # تشابه عنوان فوق كده = ممنوع، الموضوع مكرر
DUP_WARN = 0.45
