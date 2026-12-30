import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  ArrowUpRight,
  BookOpen,
  ChartNoAxesCombined,
  ChevronRight,
  Download,
  FileText,
  FlaskConical,
  Layers3,
  MessagesSquare,
  PanelsTopLeft,
  Send,
  ShieldCheck,
  Waypoints,
  Scale,
} from "lucide-react";
import "@tabler/core/dist/css/tabler.min.css";
import "@fontsource-variable/inter";
import { Chart } from "./Chart";
import {
  Sun,
  Moon,
  Menu,
  Printer,
  BarChart3,
  TrendingUp,
  Wallet,
  Percent,
  Coins,
} from "lucide-react";
import "./style.css";
type Row = {
  ticker: string;
  name: string;
  standard: string;
  year: number;
  currency: string;
  url: string;
  values: Record<string, number>;
  evidence: Record<string, Source[]>;
  sha256?: string;
  inn?: string;
};
type Source = {
  url: string;
  location: string;
  field: string;
  year: number;
  value: number;
};
type Data = {
  rows: Row[];
  labels: Record<string, string>;
  risk: any;
  router: any;
  retrieval: any;
  health: any;
};
let D: Data;
const fmt = (x: number, n = 2) =>
  x == null || !Number.isFinite(x)
    ? "—"
    : x.toLocaleString("ru-RU", { maximumFractionDigits: n });
const pct = (x: number) => fmt(x * 100, 1) + "%";
const unit = (r: Row, k: string) =>
  ["growth", "autonomy", "margin"].includes(k)
    ? "%"
    : k === "liquidity"
      ? "×"
      : "млн " + r.currency;
const title = [
  "Обзор",
  "AI-аналитик",
  "Сравнение",
  "Рыночный риск",
  "Источники",
  "Эксперименты",
];
const icons = [
  PanelsTopLeft,
  MessagesSquare,
  Scale,
  Activity,
  BookOpen,
  FlaskConical,
];
const names: Record<string, string> = {
  X5: "X5 Group",
  MGNT: "Магнит",
  AFLT: "Аэрофлот",
  PIKK: "ПИК",
  CHMF: "Северсталь",
  PHOR: "ФосАгро",
  NLMK: "НЛМК",
  ROSN: "Роснефть",
  TATN: "Татнефть",
  LKOH: "Лукойл",
  SMLT: "Самолёт",
  MOEX: "Мосбиржа",
  GAZP: "Газпром",
  YDEX: "Яндекс",
  MTSS: "МТС",
  AAPL: "Apple",
  MSFT: "Microsoft",
};
function Evidence({ items }: { items: Source[] }) {
  return (
    <>
      {items?.map((e, i) => (
        <a key={i} href={e.url} target="_blank" rel="noreferrer">
          {e.field} · {e.year} · {e.location} <ArrowUpRight size={13} />
        </a>
      ))}
    </>
  );
}
function Spark({ values }: { values: number[] }) {
  const y = (n: number) =>
    3 +
    30 *
      (1 -
        (n - Math.min(...values)) /
          (Math.max(...values) - Math.min(...values) || 1));
  return (
    <svg width="125" height="36" viewBox="0 0 125 36">
      <polyline
        stroke="#62dcca"
        strokeWidth="1.6"
        fill="none"
        points={values
          .map((v, i) => [(i * 124) / (values.length - 1), y(v)].join(","))
          .join(" ")}
      />
    </svg>
  );
}
function Table({ rows, cols }: { rows: Row[]; cols: string[] }) {
  return (
    <div className="table-responsive">
      <table className="table table-vcenter table-hover">
        <thead>
          <tr>
            <th>Эмитент</th>
            <th>Стандарт</th>
            <th>Год</th>
            {cols.map((k) => (
              <th key={k}>{D.labels[k]}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              <td>{r.ticker}</td>
              <td>{r.standard}</td>
              <td>{r.year}</td>
              {cols.map((k) => (
                <td key={k}>
                  <a
                    href={r.evidence[k]?.[0].url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {fmt(r.values[k], 3)} {r.values[k] != null && unit(r, k)}
                  </a>
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
const modes: Record<string, string> = {
  stream: "Поток брокера",
  stale: "Старше часа",
  archive: "Архив",
  cached: "Последний сохранённый ответ",
  import: "Импорт файла",
  delayed: "С задержкой",
  previous_close: "Предыдущее закрытие",
  filing: "Годовая отчётность",
  feed: "Лента ЦБ",
  unavailable: "Нет данных",
};
const errors: Record<string, string> = {
  contact_required: "Нужен контакт SEC в .env",
  timeout: "Превышено время ожидания",
  http_403: "Доступ запрещён",
  tls_error: "Ошибка TLS",
  no_trade: "Нет цены",
  connection_error: "Ошибка соединения",
  invalid_response: "Ошибка формата",
};
function statusText(x: any) {
  return [modes[x.mode], x.source, x.asof, errors[x.error] || x.error]
    .filter(Boolean)
    .join(" · ");
}
function Board() {
  const [board, set] = useState<any>(),
    [failed, fail] = useState(false);
  React.useEffect(() => {
    const events = new EventSource("/api/quotes/events");
    let received = Date.now();
    const reset = () => {
      fail(true);
      set(undefined);
    };
    events.onmessage = (e) => {
      received = Date.now();
      set(JSON.parse(e.data));
      fail(false);
    };
    events.onerror = () => {
      if (events.readyState === EventSource.CLOSED) reset();
    };
    const watch = setInterval(() => {
      if (Date.now() - received > 3500) reset();
    }, 500);
    return () => {
      events.close();
      clearInterval(watch);
    };
  }, []);
  return (
    <article className="card card-body mb-3">
      <h3 className="card-title">Мосбиржа · акции</h3>
      <p>
        <a
          href="https://investfunds.ru/stocks/"
          target="_blank"
          rel="noreferrer"
        >
          InvestFunds ↗
        </a>{" "}
        · Резерв с задержкой · Время по Москве
      </p>
      {board && (
        <p className="text-secondary">
          {board.items.some((x: any) => x.mode === "stream")
            ? "Поток брокера · БКС показывает время обновления котировки, Алор — время последней сделки."
            : "Свежих сообщений брокера нет. Показаны данные с задержкой."}
        </p>
      )}
      {failed && <p role="alert">Соединение с таблицей прервано</p>}
      {board && (
        <>
          <div className="table-responsive" style={{ maxHeight: 360 }}>
            <table className="table table-vcenter">
              <thead>
                <tr>
                  <th>Тикер</th>
                  <th>Цена, ₽</th>
                  <th>Дата и время</th>
                  <th>Источник</th>
                  <th>Давность</th>
                </tr>
              </thead>
              <tbody>
                {board.items.map((x: any) => (
                  <tr key={x.ticker}>
                    <td>
                      <b>{x.ticker}</b>
                    </td>
                    <td>{fmt(x.last, 4)}</td>
                    <td>{x.asof.slice(0, 19).replace("T", " ")}</td>
                    <td>{x.source}</td>
                    <td>
                      <span
                        className={
                          x.mode === "stream"
                            ? "badge bg-green-lt"
                            : x.mode === "stale"
                              ? "badge bg-orange-lt"
                              : "badge bg-blue-lt"
                        }
                      >
                        {x.mode === "stale" ? "Устарела · " : ""}
                        {x.mode === "stream"
                          ? x.age_seconds + " с"
                          : x.age_minutes == null
                            ? "без времени"
                            : x.age_minutes + " мин"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {board.missing.length > 0 && (
            <div className="small text-secondary mt-2">
              Нет в таблице поставщика: {board.missing.join(", ")}
            </div>
          )}
        </>
      )}
    </article>
  );
}
function App() {
  const [tab, T] = useState(0),
    [idx, I] = useState(0),
    [metric, M] = useState("revenue"),
    [query, Q] = useState("Сравни выручку X5 по МСФО и РСБУ за 2025 год"),
    [result, R] = useState<any>(),
    [busy, B] = useState(false),
    [live, L] = useState(""),
    [link, setLink] = useState(""),
    [services, setServices] = useState<Record<string, boolean>>({}),
    [feeds, setFeeds] = useState<Record<string, any>>({}),
    [filter, F] = useState(""),
    [peer, P] = useState("margin");
  const r = D.rows[idx],
    v = r.values,
    us = r.currency === "USD",
    ticker = r.ticker;
  const history = D.rows
    .filter(
      (x) =>
        x.ticker === ticker && x.standard === r.standard && x.year <= r.year,
    )
    .sort((a, b) => a.year - b.year);
  const previous = history.find((x) => x.year === r.year - 1);
  const firms = Array.from(new Set(D.rows.map((x) => x.ticker))).sort(
    (a, b) =>
      Number(["AAPL", "MSFT"].includes(a)) -
      Number(["AAPL", "MSFT"].includes(b)),
  );
  const [theme, setTheme] = useState(localStorage.getItem("theme") || "dark");
  const [open, setOpen] = useState(false);
  React.useLayoutEffect(() => {
    document.documentElement.setAttribute("data-bs-theme", theme);
    localStorage.setItem("theme", theme);
  }, [theme]);
  const nav = (i: number) => {
    T(i);
    setOpen(false);
    window.scrollTo(0, 0);
  };
  const select = (i: number) => {
    I(i);
    M("revenue");
    R(null);
    L("");
    Q("Обзор " + D.rows[i].ticker + " за " + D.rows[i].year + " год");
  };
  const rank = D.risk.scores.find((x: any) => x.ticker === ticker);
  const ask = async (q: string) => {
    if (!q.trim() || busy) return;
    Q(q);
    B(true);
    R(null);
    T(1);
    try {
      const res = await fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ticker, standard: r.standard, year: r.year, q }),
      });
      if (!res.ok) throw Error();
      R(await res.json());
    } catch {
      R({ answer: "Проверьте длину вопроса и подключение к API." });
    } finally {
      B(false);
    }
  };
  function inspect() {
    fetch("/api/ready")
      .then((r) => r.json())
      .then((x) => setServices(x.detail || x))
      .catch(() => setServices({ API: false }));
    fetch("/api/sources")
      .then((r) => r.json())
      .then(setFeeds)
      .catch(() => setFeeds({}));
  }
  React.useEffect(() => {
    L("");
    setLink("");
    if (tab === 4) inspect();
  }, [tab, ticker]);
  const refresh = async (key: string) => {
    setLink("");
    L("Загрузка…");
    try {
      const x = await (await fetch("/api/live/" + key)).json();
      setLink(x.url || "");
      L(
        x.detail ||
          [
            statusText(x),
            x.cache_hit ? "Ответ из Redis" : "",
            x.news?.map((n: any) => n.date + " · " + n.title).join("\n") ||
              x.items
                ?.slice(-8)
                .map(
                  (a: any) =>
                    a.end + " " + a.metric + " " + fmt(a.usd) + " USD",
                )
                .join("\n") ||
              (x.last ? x.ticker + " · " + fmt(x.last) + " ₽" : ""),
          ]
            .filter(Boolean)
            .join("\n"),
      );
      inspect();
    } catch {
      L("Источник недоступен");
    }
  };
  function download() {
    const txt = [
      "# " + (names[ticker] || r.name) + " / " + r.standard + " / " + r.year,
      "",
      ...Object.keys(v).map(
        (k) =>
          "- " +
          D.labels[k] +
          " " +
          fmt(v[k], 3) +
          " " +
          unit(r, k) +
          " " +
          r.evidence[k]
            .map((e) => "[" + e.location + " " + e.year + "](" + e.url + ")")
            .join(" "),
      ),
      tab === 1 && result
        ? "\n## " +
          query +
          "\n" +
          result.answer +
          "\n" +
          (result.facts || [])
            .flatMap((f: any) => f.sources.map((e: Source) => e.url))
            .join("\n")
        : "",
      "Исследовательский отчёт. Чистый долг без аренды и краткосрочных вложений.",
    ].join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([txt], { type: "text/markdown" }));
    a.download = ticker + "-" + r.year + ".md";
    a.click();
    URL.revokeObjectURL(a.href);
  }
  const cards = ["revenue", "profit", "margin", "liquidity"];

  return (
    <>
      <aside className="navbar navbar-vertical navbar-expand-lg d-print-none">
        <div className="container-fluid">
          <button
            className="navbar-toggler"
            aria-label="Меню"
            onClick={() => setOpen(!open)}
          >
            <Menu />
          </button>
          <div className="navbar-brand">
            <span className="d-flex align-items-center gap-2">
              <span className="avatar bg-blue text-white">
                <Waypoints size={24} />
              </span>{" "}
              FinAgent
            </span>
          </div>
          <div className={"collapse navbar-collapse " + (open ? "show" : "")}>
            <ul className="navbar-nav">
              <li className="subheader px-3 pt-3 pb-2">Рабочее пространство</li>
              {title.map((n, i) => {
                const Icon = icons[i];
                return (
                  <li
                    key={i}
                    className={"nav-item " + (i === tab ? "active" : "")}
                  >
                    <button className="nav-link" onClick={() => nav(i)}>
                      <span className="nav-link-icon">
                        <Icon size={19} />
                      </span>
                      {n}
                    </button>
                  </li>
                );
              })}
              <li className="subheader px-3 pt-4 pb-2">Эмитенты</li>
              {firms.map((t) => (
                <li className="nav-item" key={t}>
                  <button
                    className={
                      "nav-link " + (ticker === t ? "text-primary fw-bold" : "")
                    }
                    disabled={busy}
                    onClick={() => {
                      select(D.rows.findIndex((x) => x.ticker === t));
                      nav(0);
                    }}
                  >
                    <span
                      className={
                        "badge me-2 " +
                        (ticker === t
                          ? "bg-blue text-white"
                          : "bg-secondary-lt")
                      }
                    >
                      {t}
                    </span>
                    {names[t] || t}
                  </button>
                </li>
              ))}
            </ul>
          </div>
          <div className="navbar-footer d-none d-lg-block px-3">
            <span className="status-dot bg-green me-2" />
            {D.health.index ? "PDF-индекс готов" : "Режим витрины"}
          </div>
        </div>
      </aside>
      <main className="page">
        <div className="page-wrapper">
          <header className="navbar d-print-none">
            <div className="container-fluid">
              <ol className="breadcrumb breadcrumb-arrows d-none d-sm-flex">
                <li className="breadcrumb-item">Терминал</li>
                <li className="breadcrumb-item active">{title[tab]}</li>
              </ol>
              <div className="btn-list ms-auto">
                <button
                  className="btn btn-icon btn-ghost-secondary"
                  aria-label="Сменить тему"
                  onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
                >
                  {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
                </button>
                <button className="btn" onClick={() => window.print()}>
                  <Printer size={16} />
                  Печать / PDF
                </button>
                <button className="btn btn-primary" onClick={download}>
                  <Download size={16} />
                  Отчёт .md
                </button>
              </div>
            </div>
          </header>
          <section className="container-fluid page-body">
            <div className="page-header mb-4 d-flex flex-row align-items-center justify-content-between gap-3 flex-wrap">
              <div>
                <div className="page-pretitle">
                  {us
                    ? "США · US GAAP"
                    : "Россия · " +
                      (r.inn ? "Юридическое лицо" : "Группа компаний")}
                </div>
                <h1 className="page-title">
                  {tab === 0 ? names[ticker] || r.name : title[tab]}
                  <span className="badge bg-blue-lt ms-2 fs-5">{ticker}</span>
                </h1>
              </div>
              <select
                className="form-select w-auto"
                disabled={busy}
                aria-label="Отчётность"
                value={idx}
                onChange={(e) => select(+e.target.value)}
              >
                {D.rows.map((x, i) => (
                  <option value={i} key={i}>
                    {x.ticker} · {x.standard} · {x.year}
                  </option>
                ))}
              </select>
            </div>
            {tab === 0 && (
              <>
                <div className="metrics">
                  {cards.map((k) => {
                    const p = previous?.values[k];
                    const d =
                      p && v[k] != null ? (v[k] - p) / Math.abs(p) : undefined;
                    return (
                      <button
                        key={k}
                        className={
                          "card card-link card-link-pop p-3 text-start " +
                          (metric === k ? "border-primary" : "")
                        }
                        aria-pressed={metric === k}
                        onClick={() => M(k)}
                      >
                        <div className="d-flex w-100 align-items-center justify-content-between mb-2">
                          <span className="subheader">{D.labels[k]}</span>
                          <span
                            className={
                              "avatar avatar-sm " +
                              [
                                "bg-blue-lt",
                                "bg-teal-lt",
                                "bg-purple-lt",
                                "bg-orange-lt",
                              ][cards.indexOf(k)]
                            }
                          >
                            {React.createElement(
                              [BarChart3, Wallet, Percent, Coins][
                                cards.indexOf(k)
                              ],
                              { size: 18 },
                            )}
                          </span>
                        </div>
                        <strong className="h1 mb-2">
                          {fmt(
                            k === "profit" || k === "revenue"
                              ? v[k] == null
                                ? NaN
                                : v[k] / 1000
                              : v[k],
                          )}{" "}
                          <i className="fs-4 fw-normal text-secondary fst-normal">
                            {k === "profit" || k === "revenue"
                              ? "млрд " + (us ? "$" : "₽")
                              : unit(r, k)}
                          </i>
                        </strong>
                        <span>
                          {d != null ? (
                            <>
                              <b className={d >= 0 ? "text-green" : "text-red"}>
                                {d >= 0 ? "+" : ""}
                                {k === "margin"
                                  ? fmt(v[k] - p!) + " п.п."
                                  : pct(d)}
                              </b>{" "}
                              за год
                            </>
                          ) : (
                            "Нет базы за прошлый год"
                          )}
                        </span>
                      </button>
                    );
                  })}
                </div>
                <div className="split">
                  <article className="card card-body mb-3">
                    <div className="d-flex justify-content-between gap-2 flex-wrap">
                      <h3 className="card-title">{D.labels[metric]}</h3>
                      <span>{unit(r, metric)}</span>
                    </div>
                    <Chart
                      theme={theme}
                      ticks={history.map((x) => String(x.year))}
                      values={history.map((x) => x.values[metric])}
                      unit={unit(r, metric)}
                    />
                    <Evidence items={r.evidence[metric]} />
                  </article>
                  {rank ? (
                    <article className="card card-body mb-3">
                      <div className="d-flex justify-content-between flex-wrap">
                        <h3 className="card-title">
                          <TrendingUp size={18} /> Просадка от максимума
                        </h3>
                        <span className="badge bg-teal-lt">TQBR</span>
                      </div>
                      <Chart
                        theme={theme}
                        line
                        ticks={rank.trend.map(
                          (_: number, i: number) =>
                            "T−" + (rank.trend.length - 1 - i),
                        )}
                        values={rank.trend}
                        unit="%"
                      />
                      <button className="btn btn-link p-0" onClick={() => T(3)}>
                        20 сессий · срез {rank.day}
                        <ChevronRight size={14} />
                      </button>
                    </article>
                  ) : (
                    <article className="card card-body mb-3">
                      <h3 className="card-title">Чистая маржа, %</h3>
                      <Chart
                        theme={theme}
                        ticks={history.map((x) => String(x.year))}
                        values={history.map((x) => x.values.margin)}
                        unit="%"
                      />
                      <Evidence items={r.evidence.margin} />
                    </article>
                  )}
                </div>
                <article className="card card-body mb-3">
                  <h3 className="card-title">
                    <ShieldCheck size={18} /> Что проверить
                  </h3>
                  <p>
                    {v.liquidity < 1
                      ? "Оборотных активов меньше, чем краткосрочных обязательств. При оценке ликвидности учтите скорость оборота. "
                      : ""}
                    {r.inn
                      ? "ИНН " +
                        r.inn +
                        ". Прибыль юрлица может включать дивиденды дочерних обществ."
                      : us
                        ? "Сравнивайте компании с учётом даты окончания финансового года."
                        : "Показатели группы включают дочерние общества. Для отдельного юрлица выберите РСБУ."}
                  </p>
                </article>
                <article className="card card-body mb-3">
                  <h3 className="card-title">
                    <MessagesSquare size={18} /> Спросить о компании
                  </h3>
                  <div className="btn-list mt-3">
                    <button
                      className="btn"
                      onClick={() => ask("Обзор " + ticker)}
                    >
                      Финансовый обзор
                    </button>
                    {(ticker === "X5" || ticker === "YDEX") && (
                      <button
                        className="btn"
                        onClick={() =>
                          ask(
                            "Сравни выручку " +
                              ticker +
                              " по МСФО и РСБУ за 2025",
                          )
                        }
                      >
                        МСФО и РСБУ за 2025
                      </button>
                    )}
                    <button
                      className="btn"
                      onClick={() => ask("Какой чистый долг?")}
                    >
                      Чистый долг
                    </button>
                  </div>
                </article>
                <article className="card card-body mb-3">
                  <h3 className="card-title">Финансовые показатели</h3>
                  <Table
                    rows={history}
                    cols={["assets", "equity", "net", "autonomy"]}
                  />
                  <p>
                    Чистый долг = краткосрочные и долгосрочные заимствования −
                    денежные средства. Аренда и краткосрочные вложения
                    исключены.
                  </p>
                </article>
              </>
            )}
            {tab === 1 && (
              <article className="card card-body mb-3">
                <h3 className="card-title">Вопрос к отчётности</h3>
                <p>
                  Для чисел укажите показатель и год. Для поиска по тексту
                  начните с «Найди в PDF». Ответы по данным витрины формируются
                  по правилам.
                </p>
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    ask(query);
                  }}
                >
                  <input
                    className="form-control"
                    aria-label="Вопрос"
                    value={query}
                    maxLength={400}
                    onChange={(e) => Q(e.target.value)}
                  />
                  <button className="btn btn-primary" disabled={busy}>
                    <Send size={17} /> Спросить
                  </button>
                </form>
                <div className="btn-list mt-3">
                  {[
                    "Обзор " + ticker,
                    "Сравни маржу X5 и Яндекса за 2025",
                    "Найди в PDF расходы на персонал",
                  ].map((x) => (
                    <button className="btn" key={x} onClick={() => ask(x)}>
                      {x}
                    </button>
                  ))}
                </div>
                {busy && <p>Проверяю источники…</p>}
                {result && (
                  <>
                    <h3 className="text-green mt-3">
                      {result.verified
                        ? "Сверено с витриной"
                        : "Требуется проверка"}
                    </h3>
                    <pre>{result.answer}</pre>
                    {result.facts?.map((f: any, i: number) => (
                      <div key={i}>
                        {f.ticker} · {f.standard} <Evidence items={f.sources} />
                      </div>
                    ))}
                    {result.notes?.map((x: any, i: number) => (
                      <p key={i}>
                        <a href={x.url} target="_blank" rel="noreferrer">
                          {x.selected ? "Выбор Qwen · " : ""}
                          {x.doc} · с. {x.page}
                        </a>{" "}
                        {x.text}
                      </p>
                    ))}
                    {result.risks?.map((x: string) => (
                      <p key={x}>{x}</p>
                    ))}
                    <p>{result.trace?.join(" → ")}</p>
                  </>
                )}
              </article>
            )}
            {tab === 2 && (
              <article className="card card-body mb-3">
                <h3 className="card-title">Сопоставление за {r.year} год</h3>
                <p>
                  Суммы указаны в валюте оригинала. Отдельно проверьте отрасль,
                  периметр и даты финансового года.
                </p>
                <select
                  className="form-select w-auto"
                  value={peer}
                  onChange={(e) => P(e.target.value)}
                >
                  {["margin", "autonomy", "liquidity", "growth"].map((k) => (
                    <option key={k} value={k}>
                      {D.labels[k]}
                    </option>
                  ))}
                </select>
                <Table
                  rows={D.rows
                    .filter((x) => x.year === r.year)
                    .sort(
                      (a, b) =>
                        (b.values[peer] ?? -Infinity) -
                        (a.values[peer] ?? -Infinity),
                    )}
                  cols={[peer, "revenue", "profit"]}
                />
              </article>
            )}
            {tab === 3 && (
              <article className="card card-body mb-3">
                <h3 className="card-title">
                  Риск снижения цены на 5% за 5 торговых сессий
                </h3>
                <p>
                  Исторический срез TQBR из архива Т-Инвестиций. Оценка CatBoost
                  не калибрована. График показывает просадку от 20-дневного
                  максимума. Вклад SHAP указан в логитах.
                </p>
                <input
                  className="form-control"
                  placeholder="Поиск по тикеру"
                  value={filter}
                  onChange={(e) => F(e.target.value)}
                />
                <div className="table-responsive">
                  <table className="table table-vcenter table-hover">
                    <thead>
                      <tr>
                        <th>Бумага</th>
                        <th>Дата</th>
                        <th>Просадка</th>
                        <th>Скор</th>
                        <th>Главный фактор</th>
                      </tr>
                    </thead>
                    <tbody>
                      {D.risk.scores
                        .filter((x: any) =>
                          x.ticker.includes(filter.toUpperCase()),
                        )
                        .map((x: any) => (
                          <tr key={x.ticker}>
                            <td>
                              {x.ticker} {x.anomaly ? "• аномалия" : ""}
                            </td>
                            <td>{x.day}</td>
                            <td>
                              <Spark values={x.trend} />
                            </td>
                            <td>{pct(x.score)}</td>
                            <td>
                              <details>
                                <summary>{Object.keys(x.drivers)[0]}</summary>
                                {Object.entries(x.drivers).map(([k, v]) => (
                                  <div key={k}>
                                    {k} {String(v)}
                                  </div>
                                ))}
                              </details>
                            </td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
                <a
                  href={
                    "https://github.com/vitalio1895/moex-candles/tree/" +
                    D.risk.revision
                  }
                >
                  Архив котировок ↗
                </a>
              </article>
            )}
            {tab === 4 && (
              <>
                <Board />
                <article className="card card-body mb-3">
                  <h3 className="card-title">
                    <Layers3 size={18} /> Исходные данные
                  </h3>
                  <p>
                    {r.name} · {r.standard} · {r.year}{" "}
                    {r.inn && " · ИНН " + r.inn}
                  </p>
                  <div className="btn-list mt-3">
                    <button className="btn" onClick={() => refresh(ticker)}>
                      {us ? "Запросить SEC" : "Котировка Мосбиржи"}
                    </button>
                    <button className="btn" onClick={() => refresh("news")}>
                      Новости Банка России
                    </button>
                  </div>
                  {live && <pre style={{ whiteSpace: "pre-wrap" }}>{live}</pre>}
                  {link && (
                    <a href={link} target="_blank" rel="noreferrer">
                      Источник ответа ↗
                    </a>
                  )}
                  {services.minio && r.sha256 && (
                    <a
                      href={"/api/pdf/" + r.sha256}
                      target="_blank"
                      rel="noreferrer"
                    >
                      Открыть проверенный PDF в MinIO ↗
                    </a>
                  )}
                  <a href={r.url} target="_blank" rel="noreferrer">
                    Открыть отчёт ↗
                  </a>
                </article>
                <article className="card card-body mb-3">
                  <h3 className="card-title">
                    <Activity size={18} /> Состояние системы
                  </h3>
                  <div className="d-flex flex-wrap gap-2 mb-3">
                    {Object.entries(services).map(([name, ok]) => (
                      <span
                        key={name}
                        className={ok ? "badge bg-green-lt" : "badge bg-red-lt"}
                      >
                        {name} · {ok ? "готов" : "ошибка"}
                      </span>
                    ))}
                  </div>
                  {Object.entries(feeds).map(([k, x]) => (
                    <div key={k} className="py-2 border-top">
                      <b>{k === "news" ? "ЦБ" : k}</b> · {statusText(x)}
                      <div className="small text-secondary">
                        Проверка {new Date(x.checked).toLocaleString("ru-RU")}
                      </div>
                    </div>
                  ))}
                  <button onClick={inspect} className="btn mt-2">
                    Обновить статус
                  </button>
                </article>
                <article className="card card-body mb-3">
                  <h3 className="card-title">
                    <FileText size={18} /> Происхождение показателей
                  </h3>
                  {Object.entries(v).map(([k, x]) => (
                    <div className="line" key={k}>
                      <b>
                        {D.labels[k]} · {fmt(x, 3)} {unit(r, k)}
                      </b>
                      <div>
                        <Evidence items={r.evidence[k]} />
                      </div>
                    </div>
                  ))}
                </article>
              </>
            )}
            {tab === 5 && (
              <>
                <article className="card card-body mb-3">
                  <h3 className="card-title">
                    <ChartNoAxesCombined size={19} /> Проверка на будущих
                    периодах
                  </h3>
                  <p>
                    {fmt(D.risk.rows)} наблюдений после расчёта признаков · 30
                    бумаг · разрыв по горизонту целевой переменной. Ниже показан
                    Average Precision. Во всех трёх периодах 95%-й интервал
                    разности AP между CatBoost и Vol 20 включает ноль.
                  </p>
                  <div className="table-responsive">
                    <table className="table table-vcenter table-hover">
                      <thead>
                        <tr>
                          {[
                            "Начало",
                            "Тест",
                            "Доля событий",
                            "Vol 20",
                            "Logit",
                            "LightGBM",
                            "CatBoost",
                          ].map((x) => (
                            <th key={x}>{x}</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {D.risk.folds.map((x: any) => (
                          <tr key={x.start}>
                            <td>{x.start}</td>
                            <td>{x.test}</td>
                            <td>{pct(x.positive)}</td>
                            {["vol20", "logit", "lightgbm", "catboost"].map(
                              (k) => (
                                <td key={k}>{fmt(x.models[k].ap, 3)}</td>
                              ),
                            )}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </article>
                <article className="card card-body mb-3">
                  <h3 className="card-title">Поиск внутри PDF · 24 вопроса</h3>
                  <div className="table-responsive">
                    <table className="table table-vcenter table-hover">
                      <thead>
                        <tr>
                          <th>Слов</th>
                          <th>Метод</th>
                          <th>Recall@5</th>
                          <th>MRR@5</th>
                          <th>NDCG@5</th>
                        </tr>
                      </thead>
                      <tbody>
                        {Object.keys(D.retrieval).flatMap((size) =>
                          Object.keys(D.retrieval[size]).map((k) => {
                            const a = D.retrieval[size][k];
                            return (
                              <tr key={size + k}>
                                <td>{size}</td>
                                <td>{k}</td>
                                <td>{pct(a.recall5)}</td>
                                <td>{fmt(a.mrr5, 3)}</td>
                                <td>{fmt(a.ndcg5, 3)}</td>
                              </tr>
                            );
                          }),
                        )}
                      </tbody>
                    </table>
                  </div>
                </article>
                <article className="card card-body mb-3">
                  <h3 className="card-title">Qwen2.5 · выбор инструмента</h3>
                  <p>
                    36 шаблонных запросов, шесть классов. Точное совпадение до
                    обучения {pct(D.router.base)}, после LoRA{" "}
                    {pct(D.router.lora)}. Адаптер используется в эксперименте.
                  </p>
                </article>
              </>
            )}
            <p>
              Исследовательский проект · Данные из годовой отчётности · Не
              является инвестиционной рекомендацией
            </p>
          </section>
        </div>
      </main>
    </>
  );
}
fetch("/api/data")
  .then((r) => r.json())
  .then((data) => {
    D = data;
    createRoot(document.getElementById("root")!).render(<App />);
  })
  .catch(() => {
    document.body.innerText =
      "Сервис данных недоступен. Проверьте /api/health.";
  });
