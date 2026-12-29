"""Small controlled experiment: route an analyst request to a financial tool."""

import json
import random
import subprocess
import sys
from pathlib import Path

folder = Path(".cache/router2")
folder.mkdir(exist_ok=True, parents=True)
base = sys.argv[1] if len(sys.argv) > 1 else "mlx-community/Qwen2.5-0.5B-Instruct-4bit"
examples = {
    "revenue": [
        "выручка",
        "доход от продаж",
        "объём реализации",
        "продажи",
        "сколько продали",
        "оборот бизнеса",
    ],
    "profit": [
        "чистая прибыль",
        "результат после налогов",
        "прибыль за год",
        "чистый доход",
        "сколько заработали",
        "что осталось после налогов",
    ],
    "liquidity": [
        "ликвидность",
        "текущая ликвидность",
        "покрытие краткосрочных обязательств",
        "current ratio",
        "хватит ли оборотных активов",
        "покрытие обязательств на год",
    ],
    "margin": [
        "чистая маржа",
        "доля прибыли в выручке",
        "рентабельность по чистой прибыли",
        "net margin",
        "маржинальность",
        "сколько прибыли на рубль выручки",
    ],
    "debt": [
        "заёмные средства",
        "сумма кредитов",
        "долг",
        "долговая нагрузка",
        "размер займов",
        "объём заимствований",
    ],
    "unknown": [
        "погода",
        "стоимость биткоина",
        "курс завтра",
        "дивиденды",
        "адрес директора",
        "курс евро",
    ],
}


def prompt(q):
    return [
        {
            "role": "system",
            "content": "Классифицируй запрос. Один код: revenue (выручка), profit (чистая прибыль), liquidity (текущая ликвидность), margin (маржа), debt (займы), unknown (прочее).",
        },
        {"role": "user", "content": q},
    ]


def dataset(idx, companies):
    return [
        (prefix + " " + vs[i] + " " + company, k)
        for k, vs in examples.items()
        for i in idx
        for company in companies
        for prefix in ["Покажи", "Оцени", "Какая динамика показателя"]
    ]


if __name__ == "__main__":
    for name, ids, companies in [
        ("train", range(4), ["X5", "Яндекса", "Apple", "Магнита"]),
        ("valid", [4], ["Microsoft"]),
    ]:
        rows = dataset(ids, companies)
        random.Random(42).shuffle(rows)
        (folder / (name + ".jsonl")).write_text(
            "".join(
                json.dumps(
                    {"messages": prompt(q) + [{"role": "assistant", "content": k}]},
                    ensure_ascii=False,
                )
                + "\n"
                for q, k in rows
            )
        )
    adapters = folder / "adapters"
    subprocess.run(
        [
            "mlx_lm.lora",
            "--model",
            base,
            "--train",
            "--data",
            str(folder),
            "--adapter-path",
            str(adapters),
            "--iters",
            "240",
            "--num-layers",
            "12",
            "--batch-size",
            "4",
            "--learning-rate",
            "0.0001",
            "--steps-per-report",
            "10",
            "--steps-per-eval",
            "50",
            "--val-batches",
            "4",
            "--mask-prompt",
            "--seed",
            "42",
        ],
        check=True,
    )
    from mlx_lm import generate, load

    out = {}
    for name, path in [("base", None), ("lora", str(adapters))]:
        model, tok = load(base, adapter_path=path)
        tests = []
        for q, k in dataset([5], ["Аэрофлота", "Северстали"]):
            p = tok.apply_chat_template(
                prompt(q), tokenize=False, add_generation_prompt=True
            )
            pred = generate(model, tok, prompt=p, max_tokens=8, verbose=False).strip()
            tests.append(dict(query=q, gold=k, pred=pred))
        out[name] = dict(
            accuracy=sum(t["gold"] == t["pred"] for t in tests) / len(tests),
            tests=tests,
        )
        print(name, out[name]["accuracy"])
    Path("reports/router.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2)
    )
