"""
Finds the source passages most relevant to a claim, using BM25.

BM25 ranks by shared words, weighted by how rare they are. It is free, local
and explainable. Its weakness is a claim that uses none of the source's words.
"""

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import List

from documents.claims import _sentences
from documents.extract import Document

TARGET_CHARS = 600
K1, B = 1.5, 0.75
STOPWORDS = set(
    "a an and are as at be been but by can did do does for from had has have he her his in into is it its of on "
    "or our she so such than that the their them then there these they this to was we were which who will with you".split()
)


@dataclass
class Passage:
    text: str
    page: int    # 1-based
    start: int   # character range within the page
    end: int


def split_passages(document: Document) -> List[Passage]:
    """Groups of whole sentences of about 600 characters. Neighbours share one
    sentence, so a fact that spans a boundary is still found in one piece."""
    passages = []
    for number, page in enumerate(document.pages, 1):
        spans = [(line.start() + s, line.start() + e) for line in re.finditer(r"[^\n]+", page)
                 for s, e in _sentences(line.group()) if line.group()[s:e].strip()]
        first = 0
        while first < len(spans):
            last = first
            while last + 1 < len(spans) and spans[last + 1][1] - spans[first][0] <= TARGET_CHARS:
                last += 1
            start, end = spans[first][0], spans[last][1]
            passages.append(Passage(page[start:end].strip(), number, start, end))
            if last + 1 >= len(spans):
                break
            first = max(last, first + 1)
    return passages


def _stem(word: str) -> str:
    """Just enough to match "opened" with "opens" and "cities" with "city"."""
    for suffix, replacement in (("ies", "y"), ("ing", ""), ("ed", ""), ("es", ""), ("s", "")):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[:-len(suffix)] + replacement
    return word


def tokens(text: str) -> List[str]:
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.lower())
    return [_stem(w) for w in re.findall(r"\w+", text) if w not in STOPWORDS]


class Index:
    def __init__(self, passages: List[Passage]):
        self.passages = passages
        self.counts = [Counter(tokens(p.text)) for p in passages]
        self.lengths = [sum(c.values()) for c in self.counts]
        self.average = (sum(self.lengths) / len(passages) if passages else 0) or 1
        self.frequency = Counter(word for c in self.counts for word in c)

    def search(self, query: str, limit: int = 3) -> List[Passage]:
        scores = []
        for i, count in enumerate(self.counts):
            score = 0.0
            for word in set(tokens(query)):
                if count[word]:
                    idf = math.log(1 + (len(self.counts) - self.frequency[word] + 0.5) / (self.frequency[word] + 0.5))
                    score += idf * count[word] * (K1 + 1) / (
                        count[word] + K1 * (1 - B + B * self.lengths[i] / self.average))
            scores.append(score)
        best = sorted(range(len(scores)), key=lambda i: -scores[i])[:limit]
        return [self.passages[i] for i in best if scores[i] > 0]
