import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  BookOpen,
  ArrowUpRight,
  CalendarDays,
  ChartColumnIncreasing,
  ChartNoAxesCombined,
  ChartPie,
  Check,
  ChevronDown,
  Download,
  Droplets,
  FileText,
  FlaskConical,
  LayoutGrid,
  Menu,
  Moon,
  Newspaper,
  Percent,
  Printer,
  RefreshCw,
  Scale,
  Search,
  ShieldCheck,
  Sparkles,
  Sun,
  Wallet,
  X,
} from "lucide-react";
import "@tabler/core/dist/css/tabler.min.css";
import "@fontsource-variable/inter";
import { Chart } from "./Chart";
import {
  Assistant,
  Delta,
  fmt,
  Logo,
  Modal,
  names,
  pct,
  sector,
  Segments,
} from "./ui";
import Market from "./Market";
import Research from "./Research";
import "./style.css";
const Studio = React.lazy(() => import("./Studio"));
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
  "Риски",
  "Рынок",
  "Лаборатория",
  "Компании",
  "Студия",
];
const icons = [
  LayoutGrid,
  Sparkles,
  Scale,
  ShieldCheck,
  Activity,
  FlaskConical,
  BookOpen,
  Wallet,
];
function Evidence({ items }: { items: Source[] }) {
  return (
    <>
      {items?.map((e, i) => (
        <a
          className="reference"
          key={i}
          href={e.url}
          target="_blank"
          rel="noreferrer"
        >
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
        stroke="var(--accent)"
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
  feed: "Лента ЦБ",
  unavailable: "Нет данных",
};
const errors: Record<string, string> = {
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
function Board({
  ticker,
  pick,
}: {
  ticker: string;
  pick: (t: string) => void;
}) {
  const [mode, change] = useState("tiles");
  const [search, find] = useState("");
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
  const filtered =
    board?.items.filter((x: any) =>
      (x.ticker + " " + (names[x.ticker] || ""))
        .toLowerCase()
        .includes(search.trim().toLowerCase()),
    ) ?? [];
  const matches = [
    ...filtered.filter((x: any) => x.ticker === ticker),
    ...filtered.filter((x: any) => x.ticker !== ticker),
  ];
  return (
    <article className="card quotes">
      <div className="between">
        <h2>Акции Мосбиржи</h2>
        <label className="searchbox">
          <Search size={17} />
          <input
            type="search"
            aria-label="Найти бумагу"
            placeholder="Найти бумагу"
            value={search}
            onChange={(e) => find(e.target.value)}
          />
        </label>
      </div>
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
            ? "Поток сделок MOEX · Для каждой бумаги указано время последней сделки. У резервных цен есть отметка о задержке."
            : "Свежих сообщений брокера нет. Показаны данные с задержкой."}
        </p>
      )}
      {failed && <p role="alert">Соединение с таблицей прервано</p>}
      {!board && !failed && <p role="status">Подключение к котировкам…</p>}
      {board && (
        <>
          <Segments
            label="Вид котировок"
            value={mode}
            change={change}
            items={[
              ["tiles", "Карточки"],
              ["table", "Таблица"],
            ]}
          />
          {!matches.length ? (
            <p>Нет доступных котировок по выбранному запросу.</p>
          ) : mode === "tiles" ? (
            <div className="asset-board">
              {matches.map((x: any) => (
                <section className="fact" key={x.ticker}>
                  <div className="between">
                    <b>{x.ticker}</b>
                    <span
                      className={
                        "delta " +
                        (x.mode === "stream"
                          ? "gain"
                          : x.mode === "stale"
                            ? "loss"
                            : "flat")
                      }
                    >
                      {x.mode === "stream"
                        ? x.age_seconds + " с"
                        : modes[x.mode] || x.mode}
                    </span>
                  </div>
                  <div className="between">
                    <strong>{fmt(x.last, 4)} ₽</strong>
                    {D.rows.some((y) => y.ticker === x.ticker) && (
                      <button
                        aria-label={"Обзор " + x.ticker}
                        className="iconbtn outline"
                        onClick={() => pick(x.ticker)}
                      >
                        <ArrowUpRight size={17} />
                      </button>
                    )}
                  </div>
                  <small>
                    {x.asof.slice(0, 19).replace("T", " ")} · МСК
                    <br />
                    {x.source}
                  </small>
                </section>
              ))}
            </div>
          ) : (
            <div className="table-responsive" style={{ maxHeight: 510 }}>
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
                  {matches.map((x: any) => (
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
          )}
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
function Financial({
  r,
  plot,
  detail,
}: {
  r: Row;
  plot: (k: string) => React.ReactNode;
  detail: (k: string) => void;
}) {
  const [active, choose] = useState("revenue");
  return (
    <article className="card">
      <div className="between">
        <h2>Финансовая динамика</h2>
        <button
          className="iconbtn outline"
          aria-label="Источники показателя"
          onClick={() => detail(active)}
        >
          <ArrowUpRight size={17} />
        </button>
      </div>
      <div className="between">
        <Segments
          label="Показатель"
          items={[
            ["revenue", "Выручка"],
            ["profit", "Прибыль"],
            ["assets", "Активы"],
          ]}
          value={active}
          change={choose}
        />
        <small>{unit(r, active)}</small>
      </div>
      {plot(active)}
    </article>
  );
}
function Balance({
  r,
  detail,
  financial,
  history,
}: {
  r: Row;
  detail: (k: string) => void;
  financial: React.ReactNode;
  history: Row[];
}) {
  const [page, go] = useState("capital"),
    v = r.values;
  return (
    <article className="card balance">
      <div className="between">
        <h2>
          <ChartPie size={20} />
          Финансы
        </h2>
        <Segments
          label="Анализ отчётности"
          value={page}
          change={go}
          items={[
            ["capital", "Баланс"],
            ["years", "По годам"],
            ["table", "Таблица"],
          ]}
        />
      </div>
      {page === "capital" ? (
        <>
          <div className="balance-sum">
            Активы <strong>{fmt(v.assets / 1000)} млрд ₽</strong>
          </div>
          {v.autonomy >= 0 && v.autonomy <= 100 && (
            <div
              className="ratio"
              role="img"
              aria-label={"Доля капитала " + fmt(v.autonomy) + "%"}
            >
              <span style={{ width: v.autonomy + "%" }} />
            </div>
          )}
          <div className="between allocation">
            <button onClick={() => detail("autonomy")}>
              <i />
              Капитал <b>{fmt(v.autonomy)}%</b>
            </button>
            <button onClick={() => detail("assets")}>
              <i />
              Обязательства <b>{fmt(100 - v.autonomy)}%</b>
            </button>
          </div>
        </>
      ) : page === "years" ? (
        financial
      ) : (
        <Table
          rows={history}
          cols={[
            "assets",
            "equity",
            "net",
            "autonomy",
            "revenue",
            "profit",
            "margin",
            "liquidity",
          ]}
        />
      )}
      <details>
        <summary>Как читать отчётность</summary>
        <p>
          {v.liquidity < 1 &&
            "Оборотных активов меньше, чем краткосрочных обязательств. Учтите скорость оборота. "}
          {r.inn
            ? "Прибыль юрлица может включать дивиденды дочерних обществ. ИНН " +
              r.inn +
              "."
            : "В показатели группы входят дочерние общества. Для отдельного юрлица выберите РСБУ."}
        </p>
        <p>
          Чистый долг равен сумме краткосрочных и долгосрочных займов за вычетом
          денежных средств. Аренда и краткосрочные вложения исключены.
        </p>
      </details>
    </article>
  );
}
function Compare({
  r,
  jump,
  busy,
}: {
  r: Row;
  jump: (x: Row) => void;
  busy: boolean;
}) {
  const [peer, P] = useState("margin"),
    [mode, change] = useState("bars"),
    [scope, set] = useState("all");
  const rows = D.rows
    .filter(
      (x) => x.year === r.year && (scope === "all" || scope === x.standard),
    )
    .sort(
      (a, b) => (b.values[peer] ?? -Infinity) - (a.values[peer] ?? -Infinity),
    );
  const max = Math.max(1, ...rows.map((x) => Math.abs(x.values[peer] ?? 0)));
  return (
    <article className="card">
      <div className="between">
        <h2>Сравнение за {r.year} год</h2>
        <Segments
          label="Вид сравнения"
          value={mode}
          change={change}
          items={[
            ["bars", "График"],
            ["table", "Таблица"],
          ]}
        />
      </div>
      <div className="between">
        <Segments
          label="Критерий сравнения"
          value={peer}
          change={P}
          items={[
            ["margin", "Маржа"],
            ["autonomy", "Капитал"],
            ["liquidity", "Ликвидность"],
            ["growth", "Рост выручки"],
          ]}
        />
        <Segments
          label="Отчётность для сравнения"
          value={scope}
          change={set}
          items={[
            ["all", "Все"],
            ["МСФО", "МСФО"],
            ["РСБУ", "РСБУ"],
          ]}
        />
      </div>
      <p>
        {D.labels[peer]} · Сверяйте отрасль и состав группы перед сравнением.
      </p>
      {rows.length === 0 ? (
        <p>Нет отчётности по выбранному стандарту за этот год.</p>
      ) : mode === "table" ? (
        <Table rows={rows} cols={[peer, "revenue", "profit"]} />
      ) : (
        <div className="bars">
          {rows.map((x) => (
            <button
              disabled={busy}
              className={x === r ? "selected" : ""}
              key={x.ticker + x.standard}
              onClick={() => jump(x)}
            >
              <Logo ticker={x.ticker} />
              <b>{names[x.ticker]}</b>
              <small>{x.standard}</small>
              <span className="rail">
                <span
                  style={{
                    width: (Math.abs(x.values[peer] ?? 0) * 100) / max + "%",
                    background: x.values[peer] < 0 ? "var(--red)" : undefined,
                  }}
                />
              </span>
              <b>
                {x.values[peer] == null
                  ? "—"
                  : fmt(x.values[peer]) + " " + unit(x, peer)}
              </b>
            </button>
          ))}
        </div>
      )}
    </article>
  );
}
function Risks({
  filter,
  change,
}: {
  filter: string;
  change: (s: string) => void;
}) {
  const scores = D.risk.scores.filter((x: any) =>
    x.ticker.includes(filter.trim().toUpperCase()),
  );
  return (
    <article className="card">
      <div className="between">
        <h2>Риск падения на 5% за 5 сессий</h2>
        <label className="searchbox">
          <Search size={18} />
          <input
            aria-label="Поиск по тикеру"
            placeholder="Поиск по тикеру"
            value={filter}
            onChange={(e) => change(e.target.value)}
          />
          {filter && (
            <button aria-label="Сбросить" onClick={() => change("")}>
              <X size={17} />
            </button>
          )}
        </label>
      </div>
      <p>
        Исторический срез TQBR. Оценка CatBoost не калибрована. График отражает
        просадку от максимума за 20 сессий. Нажмите на карточку, чтобы увидеть
        вклад факторов SHAP в логитах.
      </p>
      <div className="tiles risk-grid">
        {scores.map((x: any) => (
          <details className="fact" key={x.ticker}>
            <summary>
              <span className="between">
                <b>{x.ticker}</b>
                <small>
                  {x.day}
                  {x.anomaly ? " · аномалия" : ""}
                </small>
              </span>
              <span className="between">
                <strong>{pct(x.score)}</strong>
                <Spark values={x.trend} />
              </span>
              <span className="linklike">
                Факторы <ChevronDown size={14} />
              </span>
            </summary>
            {Object.entries(x.drivers).map(([k, value]) => (
              <div className="between" key={k}>
                <span>{k}</span>
                <b>{String(value)}</b>
              </div>
            ))}
          </details>
        ))}
        {!scores.length && <p>Бумага не найдена</p>}
      </div>
      <a
        href={
          "https://github.com/vitalio1895/moex-candles/tree/" + D.risk.revision
        }
      >
        Архив котировок ↗
      </a>
    </article>
  );
}
function App() {
  const [dialog, openDialog] = useState(false);
  const [tab, T] = useState(0),
    [idx, I] = useState(0),
    [metric, M] = useState("revenue"),
    [query, Q] = useState(""),
    [result, R] = useState<any>(),
    [busy, B] = useState(false),
    [live, L] = useState(""),
    [link, setLink] = useState(""),
    [services, setServices] = useState<Record<string, boolean>>({}),
    [feeds, setFeeds] = useState<Record<string, any>>({}),
    [filter, F] = useState("");
  const r = D.rows[idx],
    v = r.values,
    ticker = r.ticker;
  const history = D.rows
    .filter(
      (x) =>
        x.ticker === ticker && x.standard === r.standard && x.year <= r.year,
    )
    .sort((a, b) => a.year - b.year);
  const previous = history.find((x) => x.year === r.year - 1);
  const firms = Array.from(new Set(D.rows.map((x) => x.ticker)));
  const [theme, setTheme] = useState(
    localStorage.getItem("finagent-theme") || "light",
  );
  const [open, setOpen] = useState(false);
  React.useLayoutEffect(() => {
    document.documentElement.setAttribute("data-bs-theme", theme);
    localStorage.setItem("finagent-theme", theme);
  }, [theme]);
  const nav = (i: number) => {
    openDialog(false);
    T(i);
    setOpen(false);
    window.scrollTo(0, 0);
  };
  const select = (i: number) => {
    I(i);
    F("");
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
    nav(1);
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

  const [popup, show] = useState(""),
    [search, find] = useState(""),
    [source, setSource] = useState("quotes"),
    [lab, setLab] = useState("risk");
  const [yearMenu, toggleYear] = useState(false),
    [exportMenu, toggleExport] = useState(false);
  const standards = [
    ...new Set(
      D.rows.filter((x) => x.ticker === ticker).map((x) => x.standard),
    ),
  ];
  const years = D.rows
    .filter((x) => x.ticker === ticker && x.standard === r.standard)
    .sort((a, b) => b.year - a.year);
  const company = names[ticker] || r.name;
  const suggestions: [string, string][] = [
    ["Обзор компании", "Обзор " + ticker + " за " + r.year + " год"],
    v.net != null
      ? [
          "Чистый долг",
          "Какой чистый долг у " + ticker + " за " + r.year + " год?",
        ]
      : [
          "Ликвидность",
          "Текущая ликвидность " + ticker + " за " + r.year + " год",
        ],
    D.rows.filter((x) => x.ticker === ticker && x.year === r.year).length > 1
      ? [
          "МСФО и РСБУ",
          "Сравни выручку " + ticker + " по МСФО и РСБУ за " + r.year,
        ]
      : [
          "Чистая маржа",
          "Какая чистая маржа у " + ticker + " за " + r.year + " год?",
        ],
  ];
  const pick = () => {
    find("");
    show("pick");
    setOpen(false);
  };
  const goToMarket = () => {
    setSource("quotes");
    nav(4);
  };
  const detail = (k: string) => {
    M(k);
    show("metric");
  };
  const matching = firms.filter((t) =>
    (t + " " + names[t] + " " + sector(t))
      .toLowerCase()
      .replaceAll("ё", "е")
      .includes(search.trim().toLowerCase().replaceAll("ё", "е")),
  );
  function toFirm(t: string) {
    if (busy) return;
    if (t !== ticker) select(D.rows.findIndex((x) => x.ticker === t));
    nav(0);
    show("");
  }
  function closeMenus() {
    toggleYear(false);
    toggleExport(false);
    setOpen(false);
  }
  React.useEffect(() => {
    function handle(e: KeyboardEvent) {
      if (e.key === "Escape") closeMenus();
      if (
        (e.metaKey || e.ctrlKey) &&
        e.code === "KeyK" &&
        !busy &&
        !popup &&
        !document.querySelector("dialog[open]")
      ) {
        e.preventDefault();
        closeMenus();
        pick();
      }
    }
    function close(e: Event) {
      if (!(e.target as Element).closest(".menu-holder,.mobile-nav,.hamburger"))
        closeMenus();
    }
    document.addEventListener("keydown", handle);
    document.addEventListener("pointerdown", close);
    document.addEventListener("focusin", close);
    return () => {
      document.removeEventListener("keydown", handle);
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("focusin", close);
    };
  }, [busy, popup]);
  function navButton(i: number) {
    const Icon = icons[i];
    return (
      <button
        key={i}
        aria-current={tab === i ? "page" : undefined}
        onClick={() => {
          if (i === 3) F("");
          if (i === 4) setSource("quotes");
          nav(i);
        }}
      >
        <Icon size={18} />
        {title[i]}
      </button>
    );
  }
  function plot(k: string) {
    const rows = history.filter((x) => x.values[k] != null);
    return (
      <Chart
        theme={theme}
        ticks={rows.map((x) => String(x.year))}
        values={rows.map((x) => x.values[k])}
        unit={unit(r, k)}
      />
    );
  }
  const financial = <Financial r={r} plot={plot} detail={detail} />;
  return (
    <>
      <header className="top">
        <div className="shell">
          <button className="brand" onClick={() => nav(0)}>
            <img width={36} height={36} src="/mark.svg" alt="" />
            FinAgent
          </button>
          <nav aria-label="Разделы">{[0, 7, 6, 2, 3, 4, 5].map(navButton)}</nav>
          <div className="tools">
            <button
              className="searchbutton"
              aria-label="Поиск компании"
              title="Поиск компании"
              onClick={pick}
              disabled={busy}
            >
              <Search size={19} />
              <span>⌘ K</span>
            </button>
            <button
              className="iconbtn"
              aria-label="Сменить тему"
              onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
            >
              {theme === "dark" ? <Sun size={20} /> : <Moon size={20} />}
            </button>
            <button
              className="btn primary"
              aria-label="AI-аналитик"
              onClick={() => nav(1)}
              aria-current={tab === 1 ? "page" : undefined}
            >
              <Sparkles size={17} />
              <span>AI-аналитик</span>
            </button>
            <button
              className="iconbtn hamburger"
              aria-label="Меню"
              aria-expanded={open}
              onClick={() => setOpen(!open)}
            >
              {open ? <X size={21} /> : <Menu size={21} />}
            </button>
          </div>
          {open && (
            <div className="mobile-nav">
              {[0, 7, 6, 2, 3, 4, 5, 1].map(navButton)}
            </div>
          )}
        </div>
      </header>
      <main className="shell">
        <div className="context between" hidden={tab === 6 || tab === 7}>
          <div className="firm-group">
            <button
              className="firm"
              aria-label={"Выбрать компанию, " + company}
              disabled={busy}
              onClick={pick}
            >
              <Logo ticker={ticker} />
              <span className="firm-label">
                <span className="firm-name">
                  {company} <ChevronDown size={20} />
                </span>
                <span className="secondary">
                  {ticker} <i /> MOEX <i /> {sector(ticker)}
                </span>
              </span>
            </button>
          </div>
          <div className="context-actions">
            {standards.length > 1 ? (
              <Segments
                disabled={busy}
                label="Стандарт отчётности"
                value={r.standard}
                items={standards.map((s) => [s, s])}
                change={(s) => {
                  const valid = D.rows.filter(
                    (x) => x.ticker === ticker && x.standard === s,
                  );
                  select(
                    D.rows.indexOf(
                      valid.find((x) => x.year === r.year) ?? valid[0],
                    ),
                  );
                }}
              />
            ) : (
              <span className="single-standard">{r.standard}</span>
            )}
            <div className="menu-holder">
              <button
                className="btn"
                aria-label={"Год отчётности, " + r.year}
                disabled={busy}
                aria-expanded={yearMenu}
                onClick={() => {
                  toggleYear(!yearMenu);
                  toggleExport(false);
                }}
              >
                <CalendarDays size={17} />
                {r.year}
                <ChevronDown size={15} />
              </button>
              {yearMenu && (
                <div className="floating">
                  {years.map((x) => (
                    <button
                      key={x.year}
                      aria-pressed={x.year === r.year}
                      onClick={() => {
                        select(D.rows.indexOf(x));
                        toggleYear(false);
                      }}
                    >
                      {x.year}
                      {r.year === x.year && <Check size={16} />}
                    </button>
                  ))}
                </div>
              )}
            </div>
            <div className="menu-holder">
              <button
                className="btn export"
                aria-label="Экспорт"
                aria-expanded={exportMenu}
                onClick={() => {
                  toggleExport(!exportMenu);
                  toggleYear(false);
                }}
              >
                <Download size={17} />
                <span>Экспорт</span>
                <ChevronDown size={15} />
              </button>
              {exportMenu && (
                <div className="floating">
                  <button
                    onClick={() => {
                      toggleExport(false);
                      download();
                    }}
                  >
                    <FileText size={17} />
                    Скачать Markdown
                  </button>
                  <button
                    onClick={() => {
                      toggleExport(false);
                      window.print();
                    }}
                  >
                    <Printer size={17} />
                    Печать / PDF
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
        <section key={tab} className="pane">
          {tab === 7 && (
            <React.Suspense fallback={<p>Загружаем студию…</p>}>
              <Studio
                theme={theme}
                go={goToMarket}
                initial={dialog ? "copilot" : "screen"}
                initialCode={dialog ? ticker : "X5"}
              />
            </React.Suspense>
          )}
          {tab === 6 && (
            <Research ticker={ticker} theme={theme} go={goToMarket} />
          )}
          {tab === 0 && (
            <>
              <h1 className="visually-hidden">Финансовый обзор {company}</h1>
              <div className="metrics">
                {cards.map((k, i) => {
                  const Icon = [
                    ChartColumnIncreasing,
                    Wallet,
                    Percent,
                    Droplets,
                  ][i];
                  const prev = previous?.values[k];
                  const delta =
                    prev != null &&
                    v[k] != null &&
                    (prev !== 0 || k === "margin")
                      ? k === "margin"
                        ? v[k] - prev
                        : ((v[k] - prev) / Math.abs(prev)) * 100
                      : null;
                  const money = i < 2;
                  return (
                    <button
                      key={k}
                      className={"card kpi tone" + i}
                      onClick={() => detail(k)}
                    >
                      <span className="metric-name">
                        <span className="tile-icon">
                          <Icon size={19} />
                        </span>
                        {k === "liquidity" ? "Ликвидность" : D.labels[k]}{" "}
                        <ArrowUpRight className="more" size={17} />
                      </span>
                      <strong>
                        {fmt(v[k] / (money ? 1000 : 1))}{" "}
                        <small>{money ? "млрд ₽" : unit(r, k)}</small>
                      </strong>
                      <span className="baseline">
                        {delta != null ? (
                          <>
                            <Delta value={delta} points={k === "margin"} />
                            за год
                          </>
                        ) : (
                          "Нет сравнения за год"
                        )}
                      </span>
                    </button>
                  );
                })}
              </div>
              <div className="dashboard">
                <Market
                  key={ticker}
                  ticker={ticker}
                  theme={theme}
                  fallback={financial}
                  onMarket={goToMarket}
                />
                <Assistant
                  key={idx}
                  company={company}
                  ask={ask}
                  busy={busy}
                  suggestions={suggestions}
                  open={() => nav(1)}
                />
              </div>
              <div className="dashboard">
                <Balance
                  r={r}
                  detail={detail}
                  financial={financial}
                  history={history}
                />
                {rank ? (
                  <article className="card risk-preview">
                    <div className="between">
                      <h2>
                        <ShieldCheck size={20} />
                        Рыночный риск
                      </h2>
                      <button
                        className="iconbtn outline"
                        aria-label="Подробнее о риске"
                        onClick={() => {
                          F(ticker);
                          nav(3);
                        }}
                      >
                        <ArrowUpRight size={18} />
                      </button>
                    </div>
                    <div className="between">
                      <div>
                        <strong>{pct(rank.score)}</strong>
                        <p>Оценка CatBoost</p>
                      </div>
                      <Spark values={rank.trend} />
                    </div>
                    <p>
                      Риск падения на 5% за 5 сессий. Линия показывает просадку
                      от максимума за 20 сессий.
                    </p>
                    <details>
                      <summary>Как получена оценка</summary>
                      <p>
                        Обучение на исторических данных. Оценка не калибрована.
                        Срез от {rank.day}.
                      </p>
                      <Chart
                        line
                        theme={theme}
                        ticks={rank.trend.map(
                          (_: number, i: number) =>
                            "T−" + (rank.trend.length - 1 - i),
                        )}
                        values={rank.trend}
                        unit="%"
                      />
                    </details>
                  </article>
                ) : (
                  <article className="card">
                    <h2>Рыночный риск</h2>
                    <p>Для {ticker} нет оценки модели.</p>
                    <button className="btn" onClick={() => nav(3)}>
                      Другие бумаги
                    </button>
                  </article>
                )}
              </div>
            </>
          )}
          {tab === 1 && (
            <>
              <button
                className="btn btn-primary"
                onClick={() => {
                  nav(7);
                  openDialog(true);
                }}
              >
                Открыть диалог с Qwen3 · локальная память ↗
              </button>
              <Assistant
                key={idx}
                company={company}
                suggestions={[
                  ...suggestions,
                  [
                    "Факторы прибыли",
                    "Почему изменилась чистая прибыль " +
                      ticker +
                      " за " +
                      r.year +
                      " год?",
                  ],
                  ["Поиск в PDF", "Найди в PDF расходы на персонал"],
                ]}
                busy={busy}
                ask={ask}
              />
              {busy && (
                <div role="status" className="card center">
                  <span className="spinner-border" />
                  Проверяю источники…
                </div>
              )}
              {result && (
                <article className="card result" aria-live="polite">
                  <div className="between">
                    <h2>{query}</h2>
                    <span
                      className={result.verified ? "delta gain" : "delta flat"}
                    >
                      {result.verified
                        ? "Сверено с витриной"
                        : "Требуется проверка"}
                    </span>
                  </div>
                  {result.explanations?.map((e: any) => (
                    <section
                      className="factor-notes"
                      key={e.ticker + e.standard}
                    >
                      <h2>
                        {e.ticker} · {e.standard} · {e.year}
                      </h2>
                      {e.notes.map((s: string) => (
                        <p key={s}>{s}</p>
                      ))}
                      <div className="tools">
                        {e.sources.map((v: any) => (
                          <a
                            href={v.url}
                            key={v.year}
                            target="_blank"
                            rel="noreferrer"
                          >
                            Отчёт {v.year} ↗
                          </a>
                        ))}
                      </div>
                    </section>
                  ))}
                  {result.facts?.length ? (
                    <div className="tiles">
                      {result.facts.map((f: any, i: number) => (
                        <details key={i} className="fact">
                          <summary>
                            <small>
                              {f.ticker} · {f.standard} · {f.year}
                            </small>
                            <span>{D.labels[f.metric]}</span>
                            <b>
                              {fmt(f.value, 3)} {f.unit}
                            </b>
                            <span className="linklike">
                              Источники <ChevronDown size={14} />
                            </span>
                          </summary>
                          <Evidence items={f.sources} />
                        </details>
                      ))}
                    </div>
                  ) : (
                    <p>{result.answer}</p>
                  )}
                  {result.notes?.map((x: any, i: number) => (
                    <details key={i} className="fact">
                      <summary>
                        {x.selected ? "Выбор Qwen · " : ""}
                        {x.doc} · с. {x.page}
                      </summary>
                      <p>{x.text}</p>
                      <a href={x.url} target="_blank" rel="noreferrer">
                        Открыть PDF ↗
                      </a>
                    </details>
                  ))}
                  {result.risks?.length > 0 && (
                    <div className="caveats">
                      <b>Что учесть</b>
                      {result.risks.map((x: string, i: number) => (
                        <p key={i}>{x}</p>
                      ))}
                    </div>
                  )}
                  {result.trace?.length > 0 && (
                    <details>
                      <summary>Этапы проверки</summary>
                      <p>{result.trace.join(" → ")}</p>
                    </details>
                  )}
                </article>
              )}
              <small>
                Числа рассчитываются по правилам на основе отчётности. Для
                поиска по тексту начните вопрос с «Найди в PDF».
              </small>
            </>
          )}
          {tab === 2 && (
            <Compare
              r={r}
              busy={busy}
              jump={(x) => {
                select(D.rows.indexOf(x));
                nav(0);
              }}
            />
          )}
          {tab === 3 && <Risks filter={filter} change={F} />}
          {tab === 4 && (
            <>
              <Segments
                label="Данные"
                value={source}
                change={setSource}
                items={[
                  ["quotes", "Котировки"],
                  ["reports", "Отчётность"],
                  ["status", "Система"],
                ]}
              />
              {source === "quotes" && (
                <>
                  <Board ticker={ticker} pick={toFirm} />
                  <article className="card">
                    <div className="tools wrap">
                      <button
                        className="btn"
                        disabled={live === "Загрузка…"}
                        onClick={() => refresh(ticker)}
                      >
                        <RefreshCw size={16} />
                        Котировка {ticker}
                      </button>
                      <button
                        className="btn"
                        disabled={live === "Загрузка…"}
                        onClick={() => refresh("news")}
                      >
                        <Newspaper size={16} />
                        Новости Банка России
                      </button>
                    </div>
                    {live && (
                      <div role="status" className="response">
                        {live}
                      </div>
                    )}
                    {link && (
                      <a href={link} target="_blank" rel="noreferrer">
                        Источник ответа ↗
                      </a>
                    )}
                  </article>
                </>
              )}
              {source === "reports" && (
                <article className="card">
                  <h2>
                    {r.name} · {r.standard} · {r.year}
                  </h2>
                  <div className="tools wrap">
                    <a
                      className="btn"
                      href={r.url}
                      target="_blank"
                      rel="noreferrer"
                    >
                      Открыть отчёт <ArrowUpRight size={16} />
                    </a>
                    {services.minio && r.sha256 && (
                      <a
                        className="btn"
                        href={"/api/pdf/" + r.sha256}
                        target="_blank"
                        rel="noreferrer"
                      >
                        Проверенный PDF <ArrowUpRight size={16} />
                      </a>
                    )}
                    {r.inn && <span>ИНН {r.inn}</span>}
                  </div>
                  <div className="tiles">
                    {Object.keys(v).map((k) => (
                      <button
                        className="fact"
                        key={k}
                        onClick={() => detail(k)}
                      >
                        <span>{D.labels[k]}</span>
                        <b>
                          {fmt(v[k], 3)} {unit(r, k)}
                        </b>
                        <span className="linklike">
                          Динамика и источники <ArrowUpRight size={15} />
                        </span>
                      </button>
                    ))}
                  </div>
                </article>
              )}
              {source === "status" && (
                <article className="card">
                  <div className="between">
                    <h2>Состояние системы</h2>
                    <button className="btn" onClick={inspect}>
                      <RefreshCw size={16} />
                      Обновить
                    </button>
                  </div>
                  <div className="tools wrap">
                    {Object.entries(services).map(([name, ok]) => (
                      <span
                        className={"delta " + (ok ? "gain" : "loss")}
                        key={name}
                      >
                        {name} · {ok ? "готов" : "ошибка"}
                      </span>
                    ))}
                  </div>
                  <div className="tiles">
                    {Object.entries(feeds).map(([k, x]) => (
                      <div key={k} className="fact">
                        <b>{k === "news" ? "ЦБ" : k}</b>
                        <p>{statusText(x)}</p>
                        <small>
                          Проверка {new Date(x.checked).toLocaleString("ru-RU")}
                        </small>
                      </div>
                    ))}
                  </div>
                </article>
              )}
            </>
          )}
          {tab === 5 && (
            <>
              <Segments
                label="Исследования"
                value={lab}
                change={setLab}
                items={[
                  ["risk", "Модели риска"],
                  ["pdf", "Поиск в PDF"],
                  ["lora", "LoRA"],
                ]}
              />
              {lab === "risk" && (
                <article className="card">
                  <h2>
                    <ChartNoAxesCombined size={19} /> Проверка на будущих
                    периодах
                  </h2>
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
              )}
              {lab === "pdf" && (
                <article className="card">
                  <h2>Поиск внутри PDF · 24 вопроса</h2>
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
              )}
              {lab === "lora" && (
                <article className="card">
                  <h2>Qwen2.5 · выбор инструмента</h2>
                  <p>
                    36 шаблонных запросов, шесть классов. Точное совпадение до
                    обучения {pct(D.router.base)}, после LoRA{" "}
                    {pct(D.router.lora)}. Адаптер используется в эксперименте.
                  </p>
                </article>
              )}
            </>
          )}
        </section>
        <footer>
          FinAgent · Исследовательский проект{" "}
          <span>{D.health.index ? "PDF-индекс готов" : "Режим витрины"}</span>
          <span>Не является инвестиционной рекомендацией</span>
        </footer>
      </main>
      {popup === "pick" && (
        <Modal title="Выберите компанию" onClose={() => show("")}>
          <label className="searchbox">
            <Search size={19} />
            <input
              type="search"
              aria-label="Название или тикер"
              placeholder="Название, тикер или отрасль"
              value={search}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  if (matching.length) toFirm(matching[0]);
                }
              }}
              onChange={(e) => find(e.target.value)}
            />
          </label>
          <div className="issuers">
            {matching.map((t) => (
              <button
                key={t}
                aria-pressed={t === ticker}
                onClick={() => toFirm(t)}
              >
                <Logo ticker={t} />
                <span>
                  <b>{names[t] || t}</b>
                  <small>{t}</small>
                </span>
                {t === ticker && <Check size={17} />}
              </button>
            ))}
          </div>
          {!matching.length && <p>Компаний по этому запросу нет</p>}
        </Modal>
      )}
      {popup === "metric" && (
        <Modal title={D.labels[metric]} onClose={() => show("")}>
          <div className="between">
            <span>
              {company} · {r.standard} · {r.year}
            </span>
            <b>
              {fmt(v[metric], 3)} {unit(r, metric)}
            </b>
          </div>
          {plot(metric)}
          {metric === "liquidity" && (
            <p>Оборотные активы, делённые на краткосрочные обязательства.</p>
          )}
          {metric === "margin" && (
            <p>
              Доля чистой прибыли в выручке. Изменение за год показано в
              процентных пунктах.
            </p>
          )}
          <div className="references">
            <b>Источники за {r.year} год</b>
            <Evidence items={r.evidence[metric]} />
          </div>
          <div className="tools wrap">
            <button
              className="btn primary"
              disabled={busy}
              onClick={() => {
                show("");
                ask(suggestions[0][1]);
              }}
            >
              <Sparkles size={16} />
              Получить обзор
            </button>
            <button
              className="btn"
              onClick={() => {
                show("");
                setSource("reports");
                nav(4);
              }}
            >
              Все показатели <ArrowUpRight size={16} />
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}

const root = createRoot(document.getElementById("root")!);
async function start() {
  root.render(
    <div className="startup">
      <img src="/mark.svg" width={44} height={44} alt="FinAgent" />
      <p role="status">Загружаем отчётность…</p>
    </div>,
  );
  try {
    const response = await fetch("/api/data");
    if (!response.ok) throw Error();
    const data = await response.json();
    if (!data.rows?.length) throw Error();
    D = data;
    root.render(<App />);
  } catch {
    root.render(
      <div className="startup">
        <img src="/mark.svg" width={44} height={44} alt="FinAgent" />
        <h2>Не удалось открыть отчётность</h2>
        <p role="alert">Проверьте, запущен ли локальный сервер FinAgent.</p>
        <button className="btn primary" onClick={start}>
          <RefreshCw size={17} />
          Повторить попытку
        </button>
      </div>,
    );
  }
}
start();
