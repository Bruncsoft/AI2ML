"""The small model: it learns to sort short texts from the answers of an LLM.

Logistic regression over words and pieces of words, in plain Python with no dependencies.
It trains in seconds on a few hundred examples and runs on any computer.
"""

from __future__ import annotations

import math
import random
import re
import unicodedata
import zlib
from typing import Any, Dict, List, Optional, Tuple

DIMENSIONS = 1 << 18
Vector = Dict[int, float]


def features(text: str) -> List[int]:
    """Words, pairs of words and four-letter pieces, each as a number."""
    plain = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(char for char in plain if not unicodedata.combining(char))
    words = re.findall(r"\w+|[!?$€£%]", plain)[:400]
    parts = ["w:" + word for word in words]
    parts += [f"p:{a} {b}" for a, b in zip(words, words[1:])]
    for word in words:
        if len(word) > 4:
            parts += ["c:" + word[i:i + 4] for i in range(len(word) - 3)]
    # crc32, not hash(): hash() of a text is different every time Python starts.
    return [zlib.crc32(part.encode("utf-8")) % DIMENSIONS for part in parts]


class Student:
    """Learns from (text, label) pairs. Saved and loaded as plain JSON."""

    def __init__(self, labels: List[str]):
        self.labels = list(labels)
        self.idf: Dict[int, float] = {}
        self.weights: List[Dict[int, float]] = [{} for _ in self.labels]
        self.bias = [0.0 for _ in self.labels]

    def _vector(self, text: str) -> Vector:
        counts: Dict[int, int] = {}
        for index in features(text):
            if index in self.idf:
                counts[index] = counts.get(index, 0) + 1
        vector = {i: (1 + math.log(n)) * self.idf[i] for i, n in counts.items()}
        length = math.sqrt(sum(v * v for v in vector.values()))
        return {i: v / length for i, v in vector.items()} if length else {}

    def _probabilities(self, vector: Vector) -> List[float]:
        scores = [
            b + sum(w.get(i, 0.0) * v for i, v in vector.items())
            for w, b in zip(self.weights, self.bias)
        ]
        top = max(scores)
        powers = [math.exp(score - top) for score in scores]
        total = sum(powers)
        return [power / total for power in powers]

    def fit(self, examples: List[Tuple[str, str]], epochs: int = 14, rate: float = 4.0) -> "Student":
        seen: Dict[int, int] = {}
        for text, _ in examples:
            for index in set(features(text)):
                seen[index] = seen.get(index, 0) + 1
        self.idf = {i: math.log((1 + len(examples)) / (1 + n)) + 1 for i, n in seen.items()}
        rows = [(self._vector(text), self.labels.index(label)) for text, label in examples]
        order = random.Random(7)  # the same examples always give the same model
        for epoch in range(epochs):
            order.shuffle(rows)
            step = rate / (1 + 0.3 * epoch)
            for vector, target in rows:
                for k, p in enumerate(self._probabilities(vector)):
                    change = step * ((1.0 if k == target else 0.0) - p)
                    if abs(change) < 1e-4:
                        continue
                    self.bias[k] += change * 0.1
                    weights = self.weights[k]
                    for i, v in vector.items():
                        weights[i] = weights.get(i, 0.0) + change * v
        return self

    def predict(self, text: str) -> Tuple[str, float]:
        """The label and how sure the model is, from 0 to 1. A text it knows nothing about: 0."""
        vector = self._vector(text)
        if not vector:
            return self.labels[0], 0.0
        probabilities = self._probabilities(vector)
        best = max(range(len(self.labels)), key=probabilities.__getitem__)
        return self.labels[best], probabilities[best]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "labels": self.labels,
            "bias": self.bias,
            "idf": {str(i): v for i, v in self.idf.items()},
            "weights": [{str(i): v for i, v in w.items()} for w in self.weights],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Student":
        student = cls(data["labels"])
        student.bias = list(data["bias"])
        student.idf = {int(i): v for i, v in data["idf"].items()}
        student.weights = [{int(i): v for i, v in w.items()} for w in data["weights"]]
        return student


def lower_bound(right: int, total: int, z: float = 1.0) -> float:
    """A careful guess of the real share: 19 of 20 is not yet proof of 95 % (Wilson)."""
    if not total:
        return 0.0
    share, zz = right / total, z * z
    spread = z * math.sqrt(share * (1 - share) / total + zz / (4 * total * total))
    return (share + zz / (2 * total) - spread) / (1 + zz / total)


def exam(labels: List[str], examples: List[Tuple[str, str]], target: float, folds: int = 5) -> Dict[str, Any]:
    """How sure does the model have to be, so that it agrees with the LLM often enough?

    Every example is answered by a model that did not see it. Then we look for the lowest
    confidence from which the answers agree with the LLM in at least `target` of cases.
    `threshold` None means: not good enough yet, everything goes to the LLM.
    """
    rows = list(examples)
    random.Random(11).shuffle(rows)
    results: List[Tuple[float, bool]] = []
    for fold in range(folds):
        test = rows[fold::folds]
        train = [row for index, row in enumerate(rows) if index % folds != fold]
        if not test or len({label for _, label in train}) < 2:
            continue
        model = Student(labels).fit(train)
        for text, label in test:
            guess, confidence = model.predict(text)
            results.append((confidence, guess == label))
    results.sort(key=lambda item: -item[0])
    threshold: Optional[float] = None
    covered = agreed = right = 0
    for count, (confidence, correct) in enumerate(results, 1):
        right += correct
        if count >= 30 and confidence > 0 and lower_bound(right, count) >= target:
            threshold, covered, agreed = confidence, count, right
    return {
        "threshold": threshold,
        "examples": len(results),
        "agreement_all": round(right / len(results), 4) if results else 0.0,
        "agreement_when_sure": round(agreed / covered, 4) if covered else None,
        "share_sure": round(covered / len(results), 4) if results else 0.0,
    }
