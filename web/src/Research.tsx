import React, { useEffect, useState } from "react";
import {
  Building2,
  Search,
  Star,
  ShieldCheck,
  Activity,
  Presentation,
  Printer,
  TrendingUp,
  BookOpen,
  FileSearch,
  ArrowRight,
} from "lucide-react";
import { fmt, Logo, Segments } from "./ui";
import { Chart } from "./Chart";
import Market from "./Market";

const titles: Record<string, string> = {
  revenue: "Выручка",
  profit: "Чистая прибыль",
  margin: "Маржа",
  net: "Чистый долг",
  assets: "Активы",
  equity: "Капитал",
  debt: "Заёмные средства",
  liquidity: "Ликвидность",
  cash: "Денежные средства",
  growth: "Рост выручки",
  autonomy: "Доля капитала",
};
const stamp = (x: string) =>
  x ? new Date(x).toLocaleString("ru-RU", { timeZone: "Europe/Moscow" }) : "—";
const unit = (k: string) =>
  ["margin", "growth", "autonomy"].includes(k)
    ? "%"
    : k === "liquidity"
      ? "×"
      : "млн ₽";
function Stat({
  name,
  value,
  caption,
}: {
  name: string;
  value: any;
  caption?: string;
}) {
  return (
    <div className="r-stat">
      <small>{name}</small>
      <strong>{value}</strong>
      <small>{caption}</small>
    </div>
  );
}
function Statements({
  rows,
  printing = false,
}: {
  rows: any[];
  printing?: boolean;
}) {
  const [key, set] = useState("revenue");
  if (!rows.length)
    return (
      <p>
        Проверенных годовых форм пока нет. Откройте проверку по ИНН для запроса
        в ФНС.
      </p>
    );
  const series = rows
    .filter((x) => x.values[key] != null)
    .slice()
    .reverse();
  return (
    <>
      {!printing && (
        <>
          {" "}
          <div className="between">
            <h2>
              <BookOpen /> Динамика по годам
            </h2>
            <select
              aria-label="Показатель динамики"
              className="form-select"
              value={key}
              onChange={(e) => set(e.target.value)}
            >
              {Object.entries(titles).map(([k, name]) => (
                <option key={k} value={k}>
                  {name}
                </option>
              ))}
            </select>
          </div>
          {series.length > 0 ? (
            <Chart
              ticks={series.map((x) => String(x.year))}
              values={series.map((x) => x.values[key])}
              theme={document.documentElement.dataset.bsTheme || "light"}
              unit={unit(key)}
            />
          ) : (
            <p>Показатель не раскрыт</p>
          )}
        </>
      )}
      <div className="table-responsive">
        <table className="table">
          <thead>
            <tr>
              <th>Показатель</th>
              {rows.map((x) => (
                <th key={x.year}>
                  <a href={x.url} target="_blank" rel="noreferrer">
                    {x.year} ↗
                  </a>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {Object.keys(titles)
              .filter((k) => rows.some((x) => x.values[k] != null))
              .map((k) => (
                <tr key={k}>
                  <td>
                    {titles[k]}, {unit(k)}
                  </td>
                  {rows.map((x) => (
                    <td key={x.year}>{fmt(x.values[k])}</td>
                  ))}
                </tr>
              ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
function Forecast({ report: d }: { report: any }) {
  const m = d.market,
    v = m.validation;
  return (
    <>
      <section className="card">
        <h2>
          <TrendingUp /> Ближайшие пять торговых сессий
        </h2>
        {m.available ? (
          <>
            <p>
              Расчёт на закрытие {m.asof} по {fmt(m.count)} дневным свечам. Даты
              относятся к истории торгов, независимо от года отчётности.
            </p>
            <div className="r-grid">
              <Stat
                name="Снижение цены на 5% и более"
                value={fmt(m.probability * 100) + "%"}
                caption={
                  m.method === "logistic"
                    ? "Логистическая регрессия"
                    : "Историческая частота"
                }
              />
              <Stat
                name="Волатильность в годовом выражении"
                value={fmt(m.volatility) + "%"}
                caption={
                  m.volatility_method === "ridge"
                    ? "Гребневая регрессия"
                    : "Среднее за период"
                }
              />
              <Stat
                name="Диапазон волатильности"
                value={m.band.map((x: number) => fmt(x, 1)).join(" – ") + "%"}
                caption="По 10-му и 90-му процентилям ошибок"
              />
            </div>
            <details open>
              <summary>Как проверяли прогноз</summary>
              <p>
                Событие засчитывается, если хотя бы одно из пяти закрытий было
                ниже исходной цены на 5% или больше. Для выбора метода и
                итоговой проверки использованы разные периоды с разрывом в пять
                сессий.
              </p>
              <p>
                Проверка с {v.start} по {v.end}. Из {v.n} наблюдений произошло{" "}
                {v.events} событий. Средняя оценка{" "}
                {fmt(v.mean_probability * 100)}%, фактическая частота{" "}
                {fmt(v.frequency * 100)}%.
              </p>
              <p>
                Ошибка Брайера выбранного метода {fmt(v.brier, 4)}, базового{" "}
                {fmt(v.baseline, 4)}. Меньше означает лучше. 95% интервал
                разницы {v.interval.map((x: number) => fmt(x, 4)).join(" … ")}.{" "}
                {v.better
                  ? "Ошибка ниже базовой на этом отрезке."
                  : "Устойчивое преимущество не подтверждено."}
              </p>
              <p>
                Средняя абсолютная ошибка волатильности {fmt(v.volatility_mae)}{" "}
                п. п.{" "}
                {m.drift_alarm
                  ? "Распределение признаков изменилось. Оценка требует проверки."
                  : ""}{" "}
                Версия {m.version}. Корпоративные действия могут искажать
                доходность.
              </p>
            </details>
          </>
        ) : (
          <p>{m.reason}</p>
        )}
      </section>
      <section className="card">
        <h2>Годовые сценарии · {d.standard}</h2>
        <p>
          Продолжение медианного годового темпа. Границы соответствуют
          минимальному и максимальному изменению за доступные соседние годы. Это
          сценарии с малой выборкой.
        </p>
        <div className="r-grid">
          {Object.entries(d.scenario).map(([k, r]: any) => (
            <Stat
              key={k}
              name={titles[k] + " · " + r.year}
              value={fmt(r.value, 0) + " млн ₽"}
              caption={
                fmt(r.low, 0) +
                " – " +
                fmt(r.high, 0) +
                " млн ₽. Снижений " +
                r.declines +
                " из " +
                r.observations
              }
            />
          ))}
        </div>
        {!Object.keys(d.scenario).length && (
          <p>Недостаточно сопоставимых годовых данных.</p>
        )}
      </section>
    </>
  );
}
function Partner({ initial }: { initial: string }) {
  const [inn, set] = useState(initial || ""),
    [d, show] = useState<any>(),
    [busy, wait] = useState(false),
    [error, fail] = useState("");
  async function run(online: boolean) {
    wait(true);
    fail("");
    show(null);
    try {
      const r = await fetch("/api/company", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ inn, online }),
      });
      if (!r.ok)
        throw Error(
          r.status === 422
            ? "Проверьте контрольную цифру ИНН"
            : r.status === 429
              ? "Повторите через минуту"
              : "Проверка недоступна для этой роли или сервера",
        );
      show(await r.json());
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <section className="card">
        <h2>
          <ShieldCheck /> Проверка российского юрлица
        </h2>
        <div className="tools wrap">
          <input
            disabled={busy}
            className="form-control"
            aria-label="ИНН контрагента"
            value={inn}
            inputMode="numeric"
            placeholder="10 цифр ИНН"
            onChange={(e) => {
              set(e.target.value.replace(/\D/g, "").slice(0, 10));
              show(null);
              fail("");
            }}
          />
          <button
            className="btn primary"
            disabled={busy || inn.length !== 10}
            onClick={() => run(false)}
          >
            По местной базе
          </button>
          <button
            className="btn"
            disabled={busy || inn.length !== 10}
            onClick={() => run(true)}
          >
            Запросить в реестрах
          </button>
        </div>
        <p>
          {busy
            ? "Получаем данные…"
            : error ||
              "Онлайн-проверка передаёт ИНН в ГИР БО и при подключённом ключе в OFData. Для проверки учитывается отчётность юрлица по РСБУ."}
        </p>
      </section>
      {d && (
        <section className="card">
          <h2>{d.name || "Компания не найдена в доступных данных"}</h2>
          <p>
            ИНН {d.inn} · {d.tickers.join(", ")} ·{" "}
            {d.fiscal_status === "network"
              ? "ФНС недоступна, показан сохранённый результат"
              : d.fiscal_status === "invalid"
                ? "Данные не прошли проверку"
                : d.fiscal_status === "unavailable"
                  ? "Публикации ФНС не найдены"
                  : "Последняя проверка " + stamp(d.checked)}
          </p>
          <div className="r-grid">
            <Stat
              name="Финансовые сигналы"
              value={d.series.length ? d.flags.length : "Нет данных"}
              caption={d.stale ? "Устаревшая отчётность" : d.series[0]?.year}
            />
            <Stat
              name="Арбитражные дела"
              value={d.legal.cases ?? "Не проверено"}
            />
            <Stat
              name="Исполнительные производства"
              value={d.legal.enforcements ?? "Не проверено"}
            />
          </div>
          <strong>
            {
              {
                review: "Требуется углублённая проверка",
                insufficient: "Недостаточно свежих данных для вывода",
                partial: "Проверка неполная",
                screened: "Проверка выполнена",
              }[d.outcome as string]
            }
          </strong>
          {d.flags.map((f: any) => (
            <p key={f.text}>
              {f.text} · {fmt(f.value)} {unit(f.metric)}
            </p>
          ))}
          {d.notes.map((s: string) => (
            <p key={s}>{s}</p>
          ))}
          <p>
            Участие в деле само по себе не подтверждает нарушение.{" "}
            {d.legal.status !== "ok"
              ? "Юридические сведения не подтверждены. Проверьте первоисточники."
              : "Сведения OFData на " + stamp(d.legal.at)}
          </p>
          <div className="tools wrap">
            {[
              ["ЕГРЮЛ", "https://egrul.nalog.ru/"],
              ["Арбитраж", "https://kad.arbitr.ru/"],
              ["ФССП", "https://fssp.gov.ru/iss/ip/"],
            ].map(([n, url]) => (
              <a href={url} key={n} target="_blank" rel="noreferrer">
                {n} ↗
              </a>
            ))}
          </div>
          <Statements rows={d.series} />
        </section>
      )}
    </>
  );
}
function Health() {
  const [info, set] = useState<any>(),
    [log, setLog] = useState<any>(),
    [error, fail] = useState(false);
  useEffect(() => {
    const poll = () =>
      fetch("/api/monitor")
        .then((r) => r.json())
        .then((d) => {
          set(d);
          fail(false);
        })
        .catch(() => fail(true));
    poll();
    const timer = setInterval(poll, 5000);
    return () => clearInterval(timer);
  }, []);
  if (error || !info?.broker)
    return (
      <section className="card">
        {error ? "Мониторинг недоступен" : "Обновляем метрики…"}
      </section>
    );
  const { broker: b, quality: q } = info;
  return (
    <>
      <section className="card">
        <h2>
          <Activity /> Состояние данных
        </h2>
        <div className="r-grid">
          <Stat
            name="БКС · подписки"
            value={b.confirmed + " / " + b.requested}
            caption={
              b.active
                ? "Сигнал " + stamp(b.heartbeat)
                : "Подключение не подтверждено · " + b.state
            }
          />
          <Stat
            name="Проверено дневных свечей"
            value={fmt(q.bars)}
            caption={q.histories + " бумаг · " + stamp(q.at)}
          />
          <Stat
            name="Модели с проверкой"
            value={q.models}
            caption={"Базовый метод выбран для " + q.baseline + " бумаг"}
          />
        </div>
        {info.alerts.map((s: string) => (
          <p key={s}>{s}</p>
        ))}
        <details>
          <summary>Диагностика</summary>
          <p>
            Сдвиг признаков более чем на 1,5 стандартного отклонения за 60
            сессий · {q.drift?.join(", ") || "—"}
          </p>
          <p>Старая цена · {q.stale?.join(", ") || "—"}</p>
          <p>Свечи с ошибками · {q.invalid?.join(", ") || "—"}</p>
          <p>
            ФНС · успешно {q.filings?.ok || 0}, нет публикаций{" "}
            {q.filings?.unavailable || 0}, недоступно {q.filings?.network || 0}.
          </p>
        </details>
      </section>
      <section className="card">
        <div className="between">
          <h2>Журнал действий</h2>
          <button
            className="btn"
            onClick={() =>
              fetch("/api/audit")
                .then((r) => (r.ok ? r.json() : null))
                .then((x) => setLog(x || "restricted"))
                .catch(() => setLog("restricted"))
            }
          >
            Открыть журнал
          </button>
        </div>
        {log === "restricted" ? (
          <p>Доступно администратору</p>
        ) : (
          log?.map((e: any, i: number) => (
            <p key={i}>
              {stamp(e.at)} · {e.role} · {e.resource} · HTTP {e.status}
            </p>
          ))
        )}
      </section>
    </>
  );
}
export default function Research({
  ticker,
  theme,
  go,
}: {
  ticker: string;
  theme: string;
  go: () => void;
}) {
  const [list, setList] = useState<any>(),
    [catalogError, setCatalogError] = useState(false),
    [code, select] = useState(ticker),
    [query, search] = useState(""),
    [page, view] = useState("summary"),
    [d, set] = useState<any>(),
    [error, fail] = useState(""),
    [standard, scope] = useState(""),
    [year, period] = useState(""),
    [pinned, pin] = useState<string[]>(() =>
      JSON.parse(localStorage.getItem("finagent-stars") || "[]"),
    ),
    [stars, only] = useState(false),
    [slide, play] = useState(false),
    [sector, filter] = useState("");
  useEffect(() => {
    fetch("/api/research")
      .then((r) => r.json())
      .then((x) => {
        if (!Array.isArray(x?.items)) throw Error();
        setList(x);
      })
      .catch(() => setCatalogError(true));
  }, []);
  useEffect(() => {
    let alive = true;
    set(null);
    fail("");
    const p = new URLSearchParams();
    if (standard) p.set("standard", standard);
    if (year) p.set("year", year);
    fetch("/api/research/" + code + "?" + p)
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((x) => {
        if (alive) set(x);
      })
      .catch(() => {
        if (alive) fail("Отчёт недоступен");
      });
    return () => {
      alive = false;
    };
  }, [code, standard, year]);
  function pick(t: string) {
    select(t);
    scope("");
    period("");
    view("summary");
    search("");
    only(false);
    filter("");
  }
  const items: any[] = list?.items || [],
    matched = items.filter(
      (x: any) =>
        (!stars || pinned.includes(x.ticker)) &&
        (!sector || x.sector === sector) &&
        [x.ticker, x.name, x.legal, x.inn, x.isin, x.issuer]
          .join(" ")
          .toLowerCase()
          .includes(query.trim().toLowerCase()),
    );
  const firm = d?.company,
    latest = d?.rows[0],
    saved = pinned.includes(code);
  const pages = [
    ["summary", "Компания"],
    ["numbers", "Отчётность"],
    ["forecast", "Прогноз"],
    ["partner", "Контрагент"],
    ["health", "Мониторинг"],
  ];
  const change = (x: string) => {
    view(x);
    window.scrollTo(0, 0);
  };
  useEffect(() => {
    if (!slide) return;
    const changeSlide = (e: KeyboardEvent) => {
      if (e.key === "Escape") play(false);
      if (e.key === "ArrowRight")
        view(pages[(pages.findIndex((x) => x[0] === page) + 1) % 3][0]);
      if (e.key === "ArrowLeft")
        view(pages[(pages.findIndex((x) => x[0] === page) + 2) % 3][0]);
    };
    document.addEventListener("keydown", changeSlide);
    return () => document.removeEventListener("keydown", changeSlide);
  }, [slide, page]);
  return (
    <div className={"research" + (slide ? " presenting" : "")}>
      <div className="between research-title">
        <h1>Компании</h1>
        <p>
          {list
            ? `${items.length} бумаг TQBR · ${list.periods} годовых форм · ${list.firms} эмитентов с отчётностью`
            : catalogError
              ? "Каталог недоступен"
              : "Загружаем каталог…"}
        </p>
      </div>
      <div className="r-layout">
        <aside className="card r-list">
          <div className="tools">
            <Search size={17} />
            <input
              aria-label="Поиск эмитента"
              placeholder="Тикер, ИНН, название"
              value={query}
              onChange={(e) => search(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && matched.length)
                  pick(matched[0].ticker);
              }}
            />
          </div>
          <div className="tools">
            <select
              className="form-select"
              aria-label="Отрасль"
              value={sector}
              onChange={(e) => filter(e.target.value)}
            >
              <option value="">Все отрасли</option>
              {Array.from(new Set(items.map((x) => x.sector).filter(Boolean)))
                .sort()
                .map((s) => (
                  <option key={s}>{s}</option>
                ))}
            </select>
            <button
              aria-label="Только избранные"
              className="iconbtn"
              aria-pressed={stars}
              onClick={() => only(!stars)}
            >
              <Star size={18} fill={stars ? "currentColor" : "none"} />
            </button>
          </div>
          <div className="r-scroll">
            {list && !matched.length && <p>Нет совпадений</p>}
            {matched.map((x) => (
              <button
                key={x.ticker}
                aria-pressed={code === x.ticker}
                onClick={() => pick(x.ticker)}
              >
                <Logo ticker={x.ticker} />
                <span>
                  <b>{x.ticker}</b>
                  <small>{x.name}</small>
                </span>
                {pinned.includes(x.ticker) && <Star size={14} />}
              </button>
            ))}
          </div>
        </aside>
        <div className="r-body">
          {!d ? (
            <p>{error || "Сверяем показатели…"}</p>
          ) : (
            <>
              <section className="card r-head">
                <div className="between">
                  <div>
                    <h2>
                      {firm.name} <small>{code}</small>
                    </h2>
                    <p>
                      {firm.sector} {firm.inn && " · ИНН " + firm.inn}{" "}
                      {firm.isin && " · " + firm.isin}
                    </p>
                  </div>
                  <div className="tools">
                    <button
                      className="iconbtn"
                      aria-label="В избранное"
                      aria-pressed={saved}
                      onClick={() => {
                        const l = saved
                          ? pinned.filter((t) => t !== code)
                          : [...pinned, code];
                        pin(l);
                        localStorage.setItem(
                          "finagent-stars",
                          JSON.stringify(l),
                        );
                      }}
                    >
                      <Star size={18} fill={saved ? "currentColor" : "none"} />
                    </button>
                    <button
                      className="btn"
                      onClick={() => {
                        view("summary");
                        play(!slide);
                      }}
                    >
                      <Presentation size={16} />
                      {slide ? "Выйти" : "Презентация"}
                    </button>
                    <button className="btn" onClick={() => window.print()}>
                      <Printer size={16} /> PDF
                    </button>
                  </div>
                </div>
                <div className="r-pills">
                  {pages.slice(0, slide ? 3 : 5).map(([k, label]) => (
                    <button
                      key={k}
                      aria-pressed={page === k}
                      onClick={() => change(k)}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </section>
              {["summary", "numbers", "forecast"].includes(page) && (
                <div className="r-print">
                  <section className="card">
                    <h2>
                      {d.standard} · {latest?.year || "Отчётность"}
                    </h2>
                    {d.analysis.map((line: string) => (
                      <p key={line}>{line}</p>
                    ))}
                    <Statements rows={d.rows.slice(0, 5)} printing />
                    {d.rows.slice(0, 5).map((r: any) => (
                      <p key={r.year}>
                        {r.year} · <a href={r.url}>{r.url}</a>
                      </p>
                    ))}
                  </section>
                  <div className="r-next">
                    <h2>
                      {firm.name} · {code}
                    </h2>
                    <Forecast report={d} />
                    {d.signals.map((s: any) => (
                      <p key={s.text}>
                        {s.text} · {fmt(s.value)} {unit(s.metric)}
                      </p>
                    ))}
                  </div>
                </div>
              )}
              {page === "health" ? (
                <Health />
              ) : page === "partner" ? (
                <Partner key={code} initial={firm.inn} />
              ) : (
                <>
                  {(page === "numbers" || page === "forecast") &&
                    d.standards.length > 0 && (
                      <div className="between">
                        <Segments
                          label="Стандарт"
                          items={d.standards.map((k: string) => [k, k])}
                          value={d.standard}
                          change={(s) => {
                            scope(s);
                            period("");
                          }}
                        />
                        <select
                          className="form-select"
                          aria-label="Отчётный год"
                          value={year || d.years[0]}
                          onChange={(e) => period(e.target.value)}
                        >
                          {d.years.map((y: number) => (
                            <option key={y}>{y}</option>
                          ))}
                        </select>
                      </div>
                    )}
                  {page === "summary" && (
                    <>
                      <Market
                        key={code}
                        ticker={code}
                        theme={theme}
                        fallback={<p>Пока нет дневных свечей</p>}
                        onMarket={go}
                      />
                      <section className="card">
                        <div className="between">
                          <h2>
                            <Building2 />{" "}
                            {latest
                              ? d.standard + " · " + latest.year
                              : "Профиль эмитента"}
                          </h2>
                          <button
                            className="linklike"
                            onClick={() => change("numbers")}
                          >
                            Подробнее <ArrowRight size={16} />
                          </button>
                        </div>
                        {latest && (
                          <div className="r-grid">
                            {["revenue", "profit", "margin"].map((k) => (
                              <Stat
                                key={k}
                                name={titles[k]}
                                value={fmt(latest.values[k])}
                                caption={unit(k)}
                              />
                            ))}
                          </div>
                        )}
                        <p>{firm.legal || firm.issuer || firm.name}</p>
                        {d.analysis.map((s: string) => (
                          <p key={s}>{s}</p>
                        ))}
                        {latest && (
                          <a href={latest.url} target="_blank" rel="noreferrer">
                            Первичный отчёт ↗
                          </a>
                        )}
                        {firm.inn && d.registry && (
                          <a href={d.registry}>Реестр ЦБ · архив ↗</a>
                        )}
                        {!latest && (
                          <p>Годовая отчётность пока не подтверждена</p>
                        )}
                      </section>
                      {d.dividends.items && (
                        <section className="card">
                          <div className="between">
                            <h2>Дивиденды на акцию</h2>
                            <a
                              href={d.dividends.source}
                              target="_blank"
                              rel="noreferrer"
                            >
                              Источник ↗
                            </a>
                          </div>
                          <div className="r-scroll-x">
                            {d.dividends.items.map((x: any, i: number) => (
                              <Stat
                                key={i}
                                name={x.day || x.period}
                                value={fmt(x.rub, 4) + " ₽"}
                                caption={x.day ? "Дата реестра" : "Период"}
                              />
                            ))}
                          </div>
                        </section>
                      )}
                    </>
                  )}
                  {page === "numbers" && (
                    <>
                      <section className="card">
                        <Statements rows={d.rows} />
                      </section>
                      <section className="card">
                        <h2>
                          <FileSearch /> Проверка и сравнение
                        </h2>
                        {d.signals.map((s: any) => (
                          <p key={s.text}>
                            {s.text} · {fmt(s.value)} {unit(s.metric)}
                          </p>
                        ))}
                        <p>
                          {d.peers?.median != null
                            ? "Медианная маржа отрасли " +
                              fmt(d.peers.median) +
                              "%"
                            : "Для медианы нужны три других эмитента одной отрасли с тем же годом и стандартом."}
                        </p>
                        <div className="tools wrap">
                          {d.peers?.items.map((x: any) => (
                            <button
                              className="btn"
                              key={x.ticker}
                              onClick={() => pick(x.ticker)}
                            >
                              {x.ticker} · {fmt(x.margin)}%
                            </button>
                          ))}
                        </div>
                      </section>
                    </>
                  )}
                  {page === "forecast" && <Forecast report={d} />}
                </>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
