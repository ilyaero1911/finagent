"""Manually keyed references independent from the response renderer."""

import json
from pathlib import Path

from .agents import ask

cases = [
    ("Выручка X5 по МСФО", 4642034),
    ("Выручка X5 по РСБУ", 85661.971),
    ("Чистая прибыль Яндекса", 79579),
    ("Выручка Яндекса по ФНС", 87999.12),
    ("Операционная прибыль X5 за 2023", 178873),
    ("Чистый долг X5", 226974),
    ("Текущая ликвидность X5", 0.671),
    ("Выручка Apple за 2024", 391035),
    ("Чистая прибыль Microsoft за 2024", 88136),
    ("Выручка МТС за 2025", 476837.411),
    ("Капитал Яндекса за 2024", 293797),
    ("Денежные средства Apple за 2023", 29965),
    ("Чистый долг Яндекса за 2024", 48494),
    ("Маржа X5 за 2025", 1.791),
    ("Выручка Сбера", None),
    ("Выручка за 2030", None),
    ("Прогноз прибыли X5", None),
    ("Квартальная выручка X5", None),
    ("Выручка Microsoft по РСБУ", None),
    ("Выручка X5 за 2020", None),
    ("Сколько заработал Яндекс?", 79579),
    ("Валовая прибыль Яндекса", None),
    ("Оборот X5", 4642034),
    ("Какова сумма заимствований X5?", 405428),
]


def evaluate():
    tests = []
    for q, gold in cases:
        a = ask(q=q, ticker="X5", standard="МСФО", year=2025)
        got = a["facts"][0]["value"] if a["facts"] else None
        tests.append(
            dict(
                q=q,
                gold=gold,
                predicted=got,
                correct=gold == got,
                linked=bool(a["facts"] and a["facts"][0]["sources"]),
            )
        )
    return dict(
        total=len(tests),
        correct=sum(t["correct"] for t in tests),
        unsupported=sum(t["gold"] is None for t in tests),
        false_answers=sum(
            t["gold"] is None and t["predicted"] is not None for t in tests
        ),
        tests=tests,
    )


if __name__ == "__main__":
    result = evaluate()
    print([t for t in result["tests"] if not t["correct"]])
    Path("reports/qa.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
