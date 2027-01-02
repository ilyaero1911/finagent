import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

import requests
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from . import briefing, copilot, intelligence, portfolio, quotes
from .distress import rank
from .filings import read
from .sources import RU, now, save

router = APIRouter(prefix="/api/studio")
Symbol = Annotated[str, Field(pattern=r"^[A-Z0-9]{1,12}$")]


class Report(BaseModel):
    symbols: list[Symbol] = Field(min_length=1, max_length=6)
    standard: Literal["МСФО", "РСБУ"] = "РСБУ"
    years: int = Field(ge=1, le=5, default=5)


class Basket(BaseModel):
    symbols: list[Symbol] = Field(min_length=2, max_length=10)
    weights: list[Annotated[float, Field(ge=0, le=100)]] = Field(
        min_length=2, max_length=10
    )
    method: Literal["equal", "min", "parity", "sharpe", "manual"] = "equal"
    window: int = Field(ge=200, le=2500, default=756)
    fee: float = Field(ge=0, le=200, default=5)


@router.get("/screen")
def screen():
    return intelligence.scan()


@router.get("/news")
def news():
    return intelligence.news()


@router.get("/graph/{ticker}")
def graph(ticker: str):
    if ticker not in RU:
        raise HTTPException(404)
    result = intelligence.graph(ticker)
    snapshot = read("relations", {})
    stored = snapshot.get("items", {}).get(ticker, {})
    if (
        stored.get("inn")
        and stored["inn"] == result.get("inn")
        and stored.get("children")
    ):
        result["edges"] = [
            dict(**x, kind="Дочерняя компания") for x in stored["children"]
        ] + [x for x in result["edges"] if not x.get("share")]
        result["projection"] = snapshot["at"]
    holdings = intelligence.HOLDINGS
    links = []
    owners = holdings.get(ticker, [])
    if (
        owners
        and stored.get("inn") == result.get("inn")
        and all(x in stored.get("owners", []) for x in owners)
    ):
        result["projection"] = snapshot["at"]
        owners = [x for x in stored["owners"] if x in owners]
    for x in owners:
        links.append(dict(**x, kind="Акционеры"))
        if x["parent"]:
            links.append(
                dict(
                    label="РФ → " + x["label"],
                    kind="Цепочка владения",
                    basis="РФ владела 100% посредника. Указана доля посредника в эмитенте.",
                    share=x["share"],
                    asof=x["asof"],
                    url=x["url"],
                )
            )
        for t, others in holdings.items():
            if t == ticker:
                continue
            for y in others:
                if (y["parent"] or y["id"]) == (x["parent"] or x["id"]):
                    links.append(
                        dict(
                            label=t,
                            ticker=t,
                            kind="Общий собственник",
                            url=x["url"],
                            other=y["url"],
                            basis=f"РФ в раскрытиях разных лет. {ticker} через {x['label']} · {x['asof']}. {t} через {y['label']} · {y['asof']}. Одновременное владение не установлено.",
                        )
                    )
    result["edges"] = links + result["edges"]
    return result


@router.get("/depth/{ticker}")
def depth(ticker: str):
    if ticker not in RU:
        raise HTTPException(404)
    clock = datetime.now(UTC)

    def fresh(row, key, maxage):
        try:
            return (
                0 <= (clock - datetime.fromisoformat(row[key])).total_seconds() < maxage
            )
        except (ValueError, TypeError, KeyError):
            return False

    if not fresh(read("watch-" + ticker, {}), "at", 8):
        save("watch-" + ticker, {"at": now()})
    service = read("depth-service", {})
    ok = fresh(service, "at", 6) and ticker in service.get("confirmed", [])
    book = read("depth-" + ticker, {})
    live, active = quotes.broker_state(clock)
    row = live.get(ticker, {})
    return dict(
        confirmed=ok,
        connected=active,
        book=book if ok and fresh(book, "asof", 10) else None,
        tape=row.get("tape", []),
        last=row.get("last"),
        lag=row.get("lag_ms"),
    )


@router.post("/portfolio")
def simulate(body: Basket):
    try:
        return portfolio.simulate(**body.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@router.post("/report")
def report(body: Report, pptx: bool = False):
    try:
        result = briefing.build(**body.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    if not pptx:
        return result
    if not result["items"]:
        raise HTTPException(422, "Не найдено ни одной формы")
    return Response(
        briefing.presentation(result),
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": "attachment; filename=FinAgent.pptx"},
    )


@router.post("/document/{ext}")
async def document(ext: Literal["pdf", "docx", "xlsx"], request: Request):
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415)
    q = request.headers.get("x-search", "")
    from urllib.parse import unquote

    query = unquote(q)[:300]
    if len(query.strip()) < 3:
        raise HTTPException(422, "Введите запрос")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 8_000_000:
            raise HTTPException(413, "Файл больше 8 МБ")
        raw.extend(chunk)
    try:
        return await run_in_threadpool(briefing.retrieve, bytes(raw), ext, query)
    except Exception:
        raise HTTPException(
            422, "Не удалось прочитать документ. Проверьте формат и отсутствие пароля."
        ) from None


@router.get("/calendar/{ticker}")
def calendar(ticker: str):
    if ticker not in RU:
        raise HTTPException(404)
    result = [
        dict(day=x["day"], url=x["url"], title=x["title"])
        for x in intelligence.news()
        if ticker in x["tickers"]
    ]
    report = intelligence.research.research(ticker)
    d = report["dividends"]
    result.extend(
        dict(day=x["day"], url=d["source"], title=f"Реестр дивидендов · {x['rub']} ₽")
        for x in d.get("items", [])
        if x.get("day")
    )
    result.extend(
        dict(
            day=str(x["date"])[:10],
            url=x["url"],
            title=f"Публикация {x['standard']} за {x['year']} год",
        )
        for x in report["rows"]
        if x.get("date")
    )
    return sorted(result, key=lambda x: x["day"], reverse=True)


class Task(BaseModel):
    question: str = Field(min_length=3, max_length=400)
    standard: Literal["МСФО", "РСБУ"]
    years: int = Field(ge=1, le=5)


@router.post("/plan")
def plan(task: Task):
    try:
        return briefing.plan(**task.model_dump())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


class Question(BaseModel):
    symbols: list[Symbol] = Field(min_length=1, max_length=3)
    question: str = Field(min_length=1, max_length=400)
    standard: Literal["МСФО", "РСБУ"]
    remember: bool = False


def account(request):
    if not getattr(request.state, "principal", None):
        raise HTTPException(403, "Нужен авторизованный вход в FinAgent")
    return copilot.owner(request.state.principal)


def available():
    return -5 <= time.time() - copilot.read("llm-status", {}).get("time", 0) < 60


@router.get("/copilot/status")
def status(request: Request):
    uid = account(request)
    return dict(
        online=available(),
        history=[
            {k: r[k] for k in ("at", "symbols", "question", "answer", "standard")}
            for r in copilot.memories(uid)
        ],
    )


@router.post("/copilot", status_code=202)
def ask(request: Request, body: Question):
    uid = account(request)
    if not available():
        raise HTTPException(
            503, "Запустите локальный AI через Запустить-Enterprise.command"
        )
    if set(body.symbols) - RU:
        raise HTTPException(404, "Неизвестный тикер")
    try:
        return copilot.enqueue(
            uid, body.question, body.symbols, body.standard, body.remember
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/copilot/result/{job}")
def answer(request: Request, job: str):
    r = copilot.result(account(request), job)
    if not r:
        raise HTTPException(404, "Ответ недоступен или срок ожидания истёк")
    return r


@router.delete("/copilot/memory")
def erase(request: Request):
    copilot.forget(account(request))
    return dict(ok=True)


Amount = Annotated[float, Field(ge=0, le=1e16, allow_inf_nan=False)]


class Balance(BaseModel):
    sector: Literal["C", "F"]
    assets: float = Field(gt=0, le=1e16, allow_inf_nan=False)
    equity: float = Field(ge=-1e16, le=1e16, allow_inf_nan=False)
    profit: float = Field(ge=-1e16, le=1e16, allow_inf_nan=False)
    revenue: Amount
    cl: Amount
    ca: Amount
    cash: Amount


RISK_KEY = Path("/run/secrets/risk-key")


@router.post("/distress")
def distress(body: Balance):
    if (
        not body.cash <= body.ca <= body.assets
        or body.equity + body.cl > body.assets + body.assets * 1e-8
    ):
        raise HTTPException(422, "Проверьте баланс, оборотные активы и обязательства")
    ratios = [
        v / body.assets
        for v in (body.equity, body.profit, body.revenue, body.cl, body.ca, body.cash)
    ]
    try:
        local = rank(ratios)
    except ValueError as exc:
        raise HTTPException(422, "Некорректные данные") from exc
    backend = "Локальный расчёт"
    if RISK_KEY.exists():
        backend = "Резервный локальный расчёт"
        try:
            with requests.Session() as client:
                client.trust_env = False
                res = client.post(
                    "http://finagent-control-plane:30187/rank",
                    headers={"Authorization": "Bearer " + RISK_KEY.read_text().strip()},
                    json=ratios,
                    timeout=(1.5, 2),
                    allow_redirects=False,
                )
                if res.status_code == 200 and res.json() == local:
                    return dict(**local, backend="Kubernetes")
        except (OSError, ValueError, requests.RequestException):
            pass
    return dict(**local, backend=backend)
