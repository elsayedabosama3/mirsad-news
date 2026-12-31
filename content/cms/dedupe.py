"""منع التكرار: مطابقة العنوان بالتوكنات + تشابه الحروف، مع فهرس مقلوب سريع."""
from collections import defaultdict

from . import arabic, config


class Corpus:
    """فهرس بسيط لكل المحتوى المنشور: يوصل لأقرب المواد لنص جديد."""

    def __init__(self, items):
        self.items = list(items)
        self.postings = defaultdict(set)  # token -> {index}
        for i, it in enumerate(self.items):
            for tok in arabic.token_set(it.get("title", "")):
                self.postings[tok].add(i)

    def candidates(self, text, limit=200):
        counts = defaultdict(int)
        for tok in arabic.token_set(text):
            for i in self.postings.get(tok, ()):
                counts[i] += 1
        ranked = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)[:limit]
        return [self.items[i] for i, _ in ranked] or self.items[:limit]

    def best(self, text, title=None):
        """يرجّع (درجة, عنصر) لأقرب مادة منشورة، والدرجة من 0 لـ1."""
        best_score, best_item = 0.0, None
        want_tokens = arabic.token_set(title or text)
        want_shingles = arabic.char_shingles(title or text)
        for it in self.candidates(title or text):
            s = 0.6 * arabic.jaccard(want_tokens, arabic.token_set(it.get("title", "")))
            s += 0.4 * arabic.jaccard(want_shingles, arabic.char_shingles(it.get("title", "")))
            if s > best_score:
                best_score, best_item = s, it
        return best_score, best_item

    def clusters(self, threshold=None):
        """مجموعات الأخبار شبه المتطابقة — دليل حقيقي على التكرار القائم."""
        threshold = config.DUP_BLOCK if threshold is None else threshold
        seen, out = set(), []
        for i, it in enumerate(self.items):
            if i in seen:
                continue
            group = [it]
            for j in range(i + 1, len(self.items)):
                if j in seen:
                    continue
                other = self.items[j]
                s = arabic.jaccard(arabic.token_set(it["title"]), arabic.token_set(other["title"]))
                if s >= threshold:
                    group.append(other)
                    seen.add(j)
            if len(group) > 1:
                seen.add(i)
                out.append(group)
        return out
