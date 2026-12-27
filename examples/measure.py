"""Does it work? Measured on news headlines, with a real LLM.

    python3 examples/measure.py [texts to learn from] [texts for the test]

Downloads part of AG News (four topics, sorted by people), lets the LLM answer, trains the
small model on the answers of the LLM only, and compares both on texts neither has seen.
The labels made by people are used for nothing but the final score.
"""

import json
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from student import Student, exam  # noqa: E402
from teaching import Teacher, TeacherConfig, TeachingError  # noqa: E402

LABELS = ["World", "Sports", "Business", "Sci/Tech"]
SOURCE = "https://datasets-server.huggingface.co/rows?dataset=fancyzhx%2Fag_news&config=default&split=test"


def download(count):
    rows = []
    while len(rows) < count:
        with urllib.request.urlopen(f"{SOURCE}&offset={len(rows)}&length=100", timeout=30) as response:
            rows += [(r["row"]["text"], LABELS[r["row"]["label"]]) for r in json.load(response)["rows"]]
    return rows[:count]


def main():
    learn, test = (int(sys.argv[i]) if len(sys.argv) > i else default for i, default in ((1, 400), (2, 200)))
    with tempfile.TemporaryDirectory() as folder:
        teacher = Teacher(TeacherConfig(max_calls_per_day=learn + test + 1), folder)
        rows = download(learn + test)

        def ask(row):
            started = time.time()
            try:
                said = teacher.answer("What is this news about?", LABELS, row[0])
            except TeachingError as error:
                if "one of the labels" not in str(error):
                    raise
                said = None
            return (row[0], row[1], said), time.time() - started

        ask(rows[0])  # the first question only loads the model
        # Five one after another, for an honest time; the rest four at a time, to be done sooner.
        timed = [ask(row) for row in rows[:5]]
        llm_seconds = sum(seconds for _, seconds in timed) / len(timed)
        with ThreadPoolExecutor(4) as pool:
            answered = [row for row, _ in timed + list(pool.map(ask, rows[5:]))]

    examples = [(text, said) for text, _, said in answered[:learn] if said]
    start = time.time()
    student, result = Student(LABELS).fit(examples), exam(LABELS, examples, 0.9)
    print(f"LLM {teacher.config.model}: {llm_seconds:.2f} s for one answer")
    print(f"Small model: learned from {len(examples)} answers in {time.time() - start:.1f} s")
    print("Exam on what it learned from:", result)

    held = [row for row in answered[learn:] if row[2]]
    start = time.time()
    guesses = [student.predict(text) for text, _, _ in held]
    print(f"Small model: {(time.time() - start) / len(held) * 1000:.2f} ms for one answer")
    threshold = result["threshold"] if result["threshold"] is not None else 2
    sure = [(guess, truth, said) for (guess, conf), (_, truth, said) in zip(guesses, held) if conf >= threshold]
    final = [guess if conf >= threshold else said for (guess, conf), (_, _, said) in zip(guesses, held)]
    share = lambda pairs: f"{sum(a == b for a, b in pairs) / len(pairs):.1%}" if pairs else "none"
    print(f"\nOn {len(held)} new texts:")
    print(f"  answered without the LLM:          {len(sure) / len(held):.1%}")
    print(f"  of those, the same as the LLM:     {share([(g, s) for g, _, s in sure])}")
    print(f"  right (by people), only the LLM:   {share([(s, t) for _, t, s in held])}")
    print(f"  right (by people), AI2ML together: {share([(f, t) for f, (_, t, _) in zip(final, held)])}")


if __name__ == "__main__":
    main()
