"""تطبيع النص العربي وبصمات التشابه. كل الحسابات على النص المطبَّع، لا على الخام."""
import re
import unicodedata

DIACRITICS = re.compile(r"[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]")
TATWEEL = "\u0640"
NON_WORD = re.compile(r"[^\w\u0600-\u06ff]+", re.UNICODE)

AR_MAP = {
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ء": "",
    "ى": "ي", "ئ": "ي", "ؤ": "و",
    "ة": "ه",
    "ﻻ": "لا",
}

DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

STOPWORDS = set("""
في من على إلى عن مع أن إن كان كانت يكون تكون هذا هذه ذلك تلك التي الذي الذين ما لا لم لن قد كل بعض غير بين بعد قبل
حتى عند لدى منذ خلال ضمن حول ضد نحو دون سوى إذا لو ثم أو و لكن بل كما وهو وهي هو هي هم هن أنا نحن أنت
على عليه عليها فيه فيها به بها له لها منه منها إليه إليها كانوا هناك هنا الآن اليوم أمس غدا أمس
أيضا كذلك فقط جدا حول عدة سوف سيتم تم يتم وقد وكان وقال قالت قال يقول
news رويترز واس أ ف ب
""".split())

# كلمات وظيفية إنجليزية متكررة في عناوين المصادر الأجنبية
STOPWORDS |= set("the a an and or of to in on for with at by from as is are was were be been this that".split())


def normalize(text):
    """يطبّع للبحث: بدون تشكيل، توحيد الألف/الياء/التاء المربوطة، أرقام لاتينية."""
    s = unicodedata.normalize("NFKC", str(text or ""))
    s = s.translate(DIGITS)
    s = s.replace(TATWEEL, "")
    s = DIACRITICS.sub("", s)
    for a, b in AR_MAP.items():
        s = s.replace(a, b)
    s = NON_WORD.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def tokens(text, min_len=3):
    return [t for t in normalize(text).split() if len(t) >= min_len and t not in STOPWORDS]


def token_set(text):
    return set(tokens(text))


def bigrams(text):
    ts = tokens(text)
    return {f"{a} {b}" for a, b in zip(ts, ts[1:])}


def char_shingles(text, n=4):
    s = normalize(text).replace(" ", "")
    if len(s) < n:
        return {s} if s else set()
    return {s[i:i + n] for i in range(len(s) - n + 1)}


def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def title_key(title):
    """مفتاح العنوان: توكنات مرتبة بدون تكرار — يمسك نفس الخبر بصياغتين."""
    return " ".join(sorted(token_set(title)))
