from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from . import briefing, intelligence, portfolio, quotes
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
    return result


@router.get("/depth/{ticker}")
def depth(ticker: str):
    if ticker not in RU:
        raise HTTPException(404)
    clock = datetime.now(timezone.utc)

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
