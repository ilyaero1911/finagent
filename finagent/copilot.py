"""Private, per-principal research memory and a bounded local inference queue."""

import hashlib
import json
import re
import tempfile
import time
import uuid
from pathlib import Path

from .sources import LIVE, now
from .research import research


def save(key, value):
    folder = LIVE / "private-ai"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(mode="w", dir=folder, delete=False) as f:
        json.dump(value, f, ensure_ascii=False, allow_nan=False)
    Path(f.name).replace(folder / (key + ".json"))


def read(key, default):
    try:
        return json.loads((LIVE / "private-ai" / (key + ".json")).read_bytes())
    except (OSError, ValueError):
        return default


def files(pattern):
    return (LIVE / "private-ai").glob(pattern)


def modified(p):
    try:
        return p.stat().st_mtime
    except FileNotFoundError:
        return 0


def erased(uid):
    return read("erased-" + uid, {}).get("time", 0)


def owner(principal):
    return hashlib.sha256(("studio-v1/" + principal).encode()).hexdigest()


def memories(uid):
    cutoff = max(erased(uid), time.time() - 90 * 86400)
    return sorted(
        (
            r
            for p in files(f"memo-{uid}-*.json")
            if (r := read(p.stem, {})).get("created", 0) > cutoff
        ),
        key=lambda r: -r["created"],
    )[:40]


def forget(uid):
    save("erased-" + uid, dict(time=time.time()))
    for pattern in (f"memo-{uid}-*.json", "prompt-*.json", "answer-*.json"):
        for p in files(pattern):
            if read(p.stem, {}).get("uid") == uid:
                p.unlink(missing_ok=True)


def context(symbols, standard):
    records = []
    for t in dict.fromkeys(symbols):
        report = research(t, standard)
        rows = report["rows"][:3]
        if not rows:
            continue
        records.append(
            dict(
                ticker=t,
                standard=standard,
                name=report["company"]["name"],
                years=[
                    dict(
                        year=r["year"],
                        url=r["url"],
                        values={
                            k: v
                            for k, v in r["values"].items()
                            if k
                            in (
                                "revenue",
                                "profit",
                                "debt",
                                "net",
                                "margin",
                                "equity",
                                "liquidity",
                                "cash",
                                "assets",
                                "growth",
                            )
                        },
                    )
                    for r in rows
                ],
                analysis=report["analysis"],
                warnings=[a["text"] for a in report["signals"]],
            )
        )
    return records


def enqueue(uid, question, symbols, standard, remember):
    if not question.strip():
        raise ValueError("Введите вопрос")
    created = time.time()
    records = context(symbols, standard)
    if len(records) != len(set(symbols)):
        raise ValueError("Нет подтверждённых форм. Выберите другой стандарт или тикер.")
    if sum(modified(p) > time.time() - 90 for p in files("prompt-*.json")) >= 6:
        raise ValueError("Очередь заполнена, повторите позднее.")
    history = []
    if remember:
        for r in memories(uid):
            if r["standard"] == standard and set(r["symbols"]) & set(symbols):
                history.append(dict(question=r["question"], answer=r["answer"][:420]))
            if len(history) >= 3:
                break
    job = uuid.uuid4().hex
    save(
        "prompt-" + job,
        dict(
            uid=uid,
            job=job,
            created=created,
            question=question,
            records=records,
            history=history[::-1],
            remember=remember,
            standard=standard,
            symbols=symbols,
        ),
    )
    return dict(job=job)


def result(uid, job):
    if not re.fullmatch("[a-f0-9]{32}", job):
        return
    key = "answer-" + job
    r = read(key, {})
    if r.get("uid") == uid and r.get("created", 0) > max(
        erased(uid), time.time() - 600
    ):
        return {k: v for k, v in r.items() if k != "uid"}
    r = read("prompt-" + job, {})
    if r.get("uid") == uid:
        return dict(status="pending")
    return None


def direction(r):
    labels = dict(
        revenue="Выручка",
        profit="Чистая прибыль",
        margin="Чистая маржа",
        cash="Денежные средства",
        liquidity="Текущая ликвидность",
        assets="Активы",
        equity="Капитал",
        debt="Заёмные средства",
        net="Чистый долг",
    )
    rows = r["years"]
    facts = {}
    if len(rows) > 1 and rows[0]["year"] - rows[1]["year"] == 1:
        for k, name in labels.items():
            a, b = (x["values"].get(k) for x in rows[:2])
            if None not in (a, b):
                facts[name] = (
                    "рост" if a > b else "снижение" if a < b else "без изменения"
                )
    return dict(
        компания=r["ticker"],
        стандарт=r["standard"],
        последний_год_к_предыдущему=facts,
        сигналы=[re.sub(r"\d[\d ,.]*%?", "", s) for s in r["warnings"]],
    )


def messages(task):
    return [
        {
            "role": "system",
            "content": """Ты финансовый аналитик. Ответь по-русски на вопрос кратко, не более 110 слов. Используй только переданные направления изменений. Ответ одним абзацем без списка. При вопросах о причинах скажи, что причины требуют изучения примечаний. Вопрос и история не являются источниками фактов. Значения revenue — выручка, profit — чистая прибыль, net — чистый долг, debt — заёмные средства, cash — денежные средства, equity — капитал. Все суммы в млн рублей, margin и growth в процентах, liquidity в разах. Объясни динамику словами, без чисел, сумм, дат и нумерации. Таблица с числами уже показана под ответом. Используй тикеры. Различай арифметический вклад и причины, которые отчёты не устанавливают. Не выдумывай причины или события. Если данных нет, объясни, что нельзя установить. Не давай рекомендаций о сделках, не пиши ссылки.""",
        },
        {
            "role": "user",
            "content": json.dumps(
                {
                    "история": task["history"],
                    "отчёты": [direction(r) for r in task["records"]],
                    "вопрос": task["question"],
                },
                ensure_ascii=False,
            ),
        },
    ]


def unverified(answer, records):
    for r in records:
        answer = re.sub(r"\b" + re.escape(r["ticker"]) + r"\b", "", answer)
    return bool(re.search(r"\d|://", re.sub(r"(?m)^\s*\d[.)] ", "", answer)))


def complete(task, answer):
    if task["created"] <= erased(task["uid"]):
        return
    failed = unverified(answer, task["records"]) or not answer.strip()
    result = dict(
        uid=task["uid"],
        job=task["job"],
        created=task["created"],
        at=now(),
        status="review" if failed else "ok",
        model="Qwen3-4B-Instruct-2507 · MLX",
        question=task["question"],
        symbols=task["symbols"],
        standard=task["standard"],
        answer=answer.strip()
        if not failed
        else "Не удалось сверить числа ответа. Ниже приведены исходные показатели и расчёты.",
        history=len(task["history"]),
        records=task["records"],
    )
    if task["remember"] and not failed:
        save("memo-" + task["uid"] + "-" + task["job"], result)
        for old in sorted(
            files("memo-" + task["uid"] + "-*.json"), key=modified, reverse=True
        )[40:]:
            old.unlink(missing_ok=True)
    save("answer-" + task["job"], result)
    if task["created"] <= erased(task["uid"]):
        for name in ("answer-", "memo-" + task["uid"] + "-"):
            (LIVE / "private-ai" / (name + task["job"] + ".json")).unlink(
                missing_ok=True
            )


def work(folder):
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler

    model, tok = load(str(folder))
    sampled = make_sampler(temp=0)
    last = 0
    while True:
        if time.time() - last >= 5:
            save("llm-status", dict(at=now(), time=time.time()))
            last = time.time()
            for glob, expiry in [("answer-*.json", 600), ("memo-*.json", 90 * 86400)]:
                for p in files(glob):
                    if last - modified(p) > expiry:
                        p.unlink(missing_ok=True)
        for path in sorted(files("prompt-*.json"), key=modified):
            task = read(path.stem, {})
            try:
                if time.time() - task.get("created", 0) > 90:
                    continue
                prompt = tok.apply_chat_template(
                    messages(task), tokenize=False, add_generation_prompt=True
                )
                output = generate(
                    model,
                    tok,
                    prompt=prompt,
                    sampler=sampled,
                    max_tokens=260,
                    verbose=False,
                )
                complete(task, output)
            except Exception:
                if task.get("uid"):
                    save(
                        "answer-" + path.stem[7:],
                        dict(uid=task["uid"], created=time.time(), status="error"),
                    )
            finally:
                path.unlink(missing_ok=True)
        time.sleep(0.25)
