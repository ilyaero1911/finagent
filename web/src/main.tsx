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
  x == null ? "—" : x.toLocaleString("ru-RU", { maximumFractionDigits: n });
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
    <div className="scroll">
      <table>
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
function App() {
  const [tab, T] = useState(0),
    [idx, I] = useState(0),
    [metric, M] = useState("revenue"),
    [query, Q] = useState("Сравни выручку X5 по МСФО и РСБУ за 2025 год"),
    [result, R] = useState<any>(),
    [busy, B] = useState(false),
    [live, L] = useState(""),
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
  const firms = Object.keys(names);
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
  const refresh = async (key: string) => {
    L("Загрузка…");
    try {
      const x = await (await fetch("/api/live/" + key)).json();
      L(
        x.detail ||
          (Array.isArray(x)
            ? x.map((n) => n.date + " · " + n.title).join("\n")
            : x.items
              ? x.items
                  .slice(-8)
                  .map(
                    (a: any) =>
                      a.end + " " + a.metric + " " + fmt(a.usd) + " USD",
                  )
                  .join("\n")
              : x.ticker + " · " + fmt(x.last) + " ₽ · " + x.asof),
      );
    } catch {
      L("Источник недоступен");
    }
  };
  function download() {
    const txt = [
      "# " + names[ticker] + " / " + r.standard + " / " + r.year,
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
  const max = Math.max(
    1,
    ...history.map((x) => Math.abs(x.values[metric] || 0)),
  );
  return (
    <>
      <aside>
        <h2>
          <Waypoints color="#64ebce" size={29} /> FinAgent
        </h2>
        <small>ИССЛЕДОВАНИЕ</small>
        {title.map((n, i) => {
          const Icon = icons[i];
          return (
            <button
              key={i}
              onClick={() => T(i)}
              className={i === tab ? "active" : ""}
            >
              <Icon size={18} />
              {n}
            </button>
          );
        })}
        <small>ЭМИТЕНТЫ</small>
        {firms.map((t) => (
          <button
            key={t}
            className={ticker === t ? "chosen" : ""}
            disabled={busy}
            onClick={() => {
              select(D.rows.findIndex((x) => x.ticker === t));
              T(0);
            }}
          >
            <b>{t}</b>
            {names[t]}
          </button>
        ))}
        <footer>
          <span className="dot" />{" "}
          {D.health.index ? "PDF-индекс готов" : "Режим витрины"}
          <br />
          FinAgent / 1.0
        </footer>
      </aside>
      <main>
        <header>
          <span>
            Терминал <ChevronRight size={13} /> {title[tab]}
          </span>
          <div className="actions">
            <button onClick={() => window.print()}>Печать / PDF</button>
            <button className="primary" onClick={download}>
              <Download size={15} /> Отчёт .md
            </button>
          </div>
        </header>
        <section>
          <div className="row">
            <div>
              <small>
                {us
                  ? "США · US GAAP"
                  : "РОССИЯ · " + (r.inn ? "ЮРЛИЦО" : "ГРУППА")}
              </small>
              <h1>
                {tab === 0 ? names[ticker] : title[tab]} <em>{ticker}</em>
              </h1>
            </div>
            <select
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
              <div className="grid">
                {cards.map((k) => {
                  const p = previous?.values[k];
                  const d =
                    p && v[k] != null ? (v[k] - p) / Math.abs(p) : undefined;
                  return (
                    <button
                      key={k}
                      className={"card " + (metric === k ? "focus" : "")}
                      onClick={() => M(k)}
                    >
                      {D.labels[k]}
                      <strong>
                        {fmt(
                          k === "profit" || k === "revenue"
                            ? v[k] / 1000
                            : v[k],
                        )}{" "}
                        <i>
                          {k === "profit" || k === "revenue"
                            ? "млрд " + (us ? "$" : "₽")
                            : unit(r, k)}
                        </i>
                      </strong>
                      <span>
                        {d != null ? (
                          <>
                            <b className={d >= 0 ? "up" : "down"}>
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
                <article>
                  <div className="row">
                    <h3>{D.labels[metric]}</h3>
                    <span>{unit(r, metric)}</span>
                  </div>
                  <div className="chart">
                    {history.map((x, i) => (
                      <div className="col" key={x.year}>
                        <b>{fmt(x.values[metric], 3)}</b>
                        <div
                          style={{
                            height:
                              (Math.abs(x.values[metric] || 0) / max) * 145 + 3,
                            background:
                              x.values[metric] < 0
                                ? "#e98b78"
                                : i === history.length - 1
                                  ? "#63e1c4"
                                  : "#396b86",
                          }}
                        />
                        <span>{x.year}</span>
                      </div>
                    ))}
                  </div>
                  <Evidence items={r.evidence[metric]} />
                </article>
                <article>
                  <h3>
                    <ShieldCheck size={19} /> Что проверить
                  </h3>
                  <p>
                    {v.liquidity < 1
                      ? "Оборотных активов меньше, чем краткосрочных обязательств. Важно учесть скорость оборота и условия расчётов."
                      : "Проверьте состав оборотных активов и сроки погашения долга."}
                  </p>
                  <p>
                    {r.inn
                      ? "ИНН " +
                        r.inn +
                        ". Показатели отдельной компании могут включать дивиденды дочерних обществ."
                      : us
                        ? "Сверяйте даты окончания финансового года перед сравнением."
                        : "Показатели группы включают дочерние общества. Для отдельного юрлица выберите РСБУ."}
                  </p>
                  {rank && (
                    <button className="link" onClick={() => T(3)}>
                      Модель рыночного риска <ChevronRight size={16} />
                    </button>
                  )}
                </article>
              </div>
              <article>
                <h3>
                  <MessagesSquare size={18} /> Спросить о компании
                </h3>
                <div className="actions">
                  <button onClick={() => ask("Обзор " + ticker)}>
                    Финансовый обзор
                  </button>
                  {!us && ticker !== "MTSS" && (
                    <button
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
                  <button onClick={() => ask("Какой чистый долг?")}>
                    Чистый долг
                  </button>
                </div>
              </article>
              <article>
                <h3>Финансовые показатели</h3>
                <Table
                  rows={history}
                  cols={["assets", "equity", "net", "autonomy"]}
                />
                <p>
                  Чистый долг = краткосрочные и долгосрочные заимствования −
                  денежные средства. Аренда и краткосрочные вложения исключены.
                </p>
              </article>
            </>
          )}
          {tab === 1 && (
            <article>
              <h3>Вопрос к отчётности</h3>
              <p>
                Для чисел укажите показатель и год. Для поиска по тексту начните
                с «Найди в PDF». Ответы по данным витрины формируются по
                правилам.
              </p>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  ask(query);
                }}
              >
                <input
                  aria-label="Вопрос"
                  value={query}
                  maxLength={400}
                  onChange={(e) => Q(e.target.value)}
                />
                <button className="primary" disabled={busy}>
                  <Send size={17} /> Спросить
                </button>
              </form>
              <div className="actions">
                {[
                  "Обзор " + ticker,
                  "Сравни маржу X5 и Яндекса за 2025",
                  "Найди в PDF расходы на персонал",
                ].map((x) => (
                  <button key={x} onClick={() => ask(x)}>
                    {x}
                  </button>
                ))}
              </div>
              {busy && <p>Проверяю источники…</p>}
              {result && (
                <>
                  <h3 className="up">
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
            <article>
              <h3>Сопоставление за {r.year} год</h3>
              <p>
                Суммы указаны в валюте оригинала. Отдельно проверьте отрасль,
                периметр и даты финансового года.
              </p>
              <select value={peer} onChange={(e) => P(e.target.value)}>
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
            <article>
              <h3>Риск снижения цены на 5% за 5 торговых сессий</h3>
              <p>
                Исторический срез TQBR из архива Т-Инвестиций. Оценка CatBoost
                не калибрована. График показывает просадку от 20-дневного
                максимума. Вклад SHAP указан в логитах.
              </p>
              <input
                placeholder="Поиск по тикеру"
                value={filter}
                onChange={(e) => F(e.target.value)}
              />
              <div className="scroll">
                <table>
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
              <article>
                <h3>
                  <Layers3 size={18} /> Исходные данные
                </h3>
                <p>
                  {r.name} · {r.standard} · {r.year}{" "}
                  {r.inn && " · ИНН " + r.inn}
                </p>
                <div className="actions">
                  <button onClick={() => refresh(ticker)}>
                    {us ? "Запросить SEC" : "Запросить MOEX ISS"}
                  </button>
                  <button onClick={() => refresh("news")}>
                    Новости Банка России
                  </button>
                </div>
                <pre>{live}</pre>
                <a href={r.url} target="_blank" rel="noreferrer">
                  Открыть отчёт ↗
                </a>
              </article>
              <article>
                <h3>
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
              <article>
                <h3>
                  <ChartNoAxesCombined size={19} /> Проверка на будущих периодах
                </h3>
                <p>
                  {fmt(D.risk.rows)} наблюдений после расчёта признаков · 30
                  бумаг · разрыв по горизонту целевой переменной. Ниже показан
                  Average Precision.
                </p>
                <div className="scroll">
                  <table>
                    <thead>
                      <tr>
                        {[
                          "Начало",
                          "Тест",
                          "Доля событий",
                          "Vol 20",
                          "Logit",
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
                          {["vol20", "logit", "catboost"].map((k) => (
                            <td key={k}>{fmt(x.models[k].ap, 3)}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </article>
              <article>
                <h3>Поиск внутри PDF · 24 вопроса</h3>
                <div className="scroll">
                  <table>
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
              <article>
                <h3>Qwen2.5 · выбор инструмента</h3>
                <p>
                  36 шаблонных запросов, шесть классов. Точное совпадение до
                  обучения {pct(D.router.base)}, после LoRA {pct(D.router.lora)}
                  . Адаптер используется в эксперименте.
                </p>
              </article>
            </>
          )}
          <p>
            Исследовательский проект · Данные из годовой отчётности · Не
            является инвестиционной рекомендацией
          </p>
        </section>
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
