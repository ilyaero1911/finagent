import React, { useEffect, useRef, useState } from "react";
import { init, use } from "echarts/core";
import { GraphChart, ScatterChart, TreemapChart } from "echarts/charts";
import { LegendComponent, DataZoomComponent } from "echarts/components";
import { watchSize } from "./responsive";
import { Logo, fmt } from "./ui";
import Market from "./Market";
import {
  Activity,
  Bell,
  BookOpen,
  Boxes,
  ChartPie,
  ChevronRight,
  CircleAlert,
  Download,
  FlaskConical,
  GripVertical,
  LayoutGrid,
  Network,
  Newspaper,
  Plus,
  Search,
  Settings2,
  SlidersHorizontal,
  Sparkles,
  X,
} from "lucide-react";
import { Copilot, Distress, Sentiment, Tft } from "./Intelligence";
import "./studio.css";
use([
  GraphChart,
  ScatterChart,
  TreemapChart,
  LegendComponent,
  DataZoomComponent,
]);
const api = "/api/studio/";
type Item = any;
const pct = (v: number) =>
  v == null ? "—" : (v > 0 ? "+" : "") + fmt(v) + "%";
const tone = (v: number) => (v > 0 ? "gain" : v < 0 ? "loss" : "");
const palette = [
  "#7356ef",
  "#139e88",
  "#ed9d35",
  "#498bea",
  "#dc627f",
  "#8e76cd",
  "#58928c",
  "#dd7354",
  "#4577be",
  "#6d9940",
];
const post = (body: any) => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});
async function call(path: string, options?: RequestInit) {
  const r = await fetch(api + path, options);
  if (!r.ok) {
    const msg = await r.json().catch(() => ({}));
    throw Error(
      r.status === 403
        ? "Требуется роль аналитика"
        : typeof msg.detail === "string"
          ? msg.detail
          : "Проверьте параметры запроса",
    );
  }
  return r;
}
function useLoad(path: string, period = 0) {
  const [state, set] = useState<any>({});
  useEffect(() => {
    let active = true,
      clock: number;
    set({});
    async function read() {
      try {
        const r = await call(path);
        const data = await r.json();
        if (active) set({ data });
      } catch (e: any) {
        if (active) set({ error: e.message });
      }
      if (active && period) clock = window.setTimeout(read, period);
    }
    read();
    return () => {
      active = false;
      clearTimeout(clock);
    };
  }, [path, period]);
  return state;
}
function useSaved<T>(key: string, initial: T): [T, (x: T) => void] {
  const [v, set] = useState<T>(() => {
    try {
      return JSON.parse(localStorage.getItem("fa-" + key) ?? "null") ?? initial;
    } catch {
      return initial;
    }
  });
  return [
    v,
    (x) => {
      set(x);
      try {
        localStorage.setItem("fa-" + key, JSON.stringify(x));
      } catch {}
    },
  ];
}
function Plot({
  option,
  click,
  height = 295,
}: {
  option: any;
  click?: (t: any) => void;
  height?: number;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const chart = init(ref.current!, undefined, { renderer: "svg" });
    const ink = getComputedStyle(document.body)
      .getPropertyValue("--muted")
      .trim();
    chart.setOption({
      animation: false,
      textStyle: { fontFamily: "Inter Variable", color: ink },
      color: palette,
      tooltip: { trigger: "axis", renderMode: "richText", confine: true },
      grid: { left: 10, right: 25, bottom: 22, top: 42, containLabel: true },
      ...option,
    });
    if (click) chart.on("click", click);
    return watchSize(chart);
  }, [option]);
  return <div ref={ref} style={{ width: "100%", height }} />;
}
const axis = {
  type: "value",
  scale: true,
  splitLine: { lineStyle: { color: "#8694bf29" } },
};
function Kpi({ label, value, detail, cls = "" }: any) {
  return (
    <div className="skpi">
      <small>{label}</small>
      <strong className={cls}>{value}</strong>
      <small>{detail}</small>
    </div>
  );
}
function Pills({ items, value, change }: any) {
  return (
    <div className="spills">
      {items.map(([id, text]: any) => (
        <button key={id} aria-pressed={value === id} onClick={() => change(id)}>
          {text}
        </button>
      ))}
    </div>
  );
}
function Picker({ items, value, change }: any) {
  return (
    <select
      aria-label="Бумага"
      value={value}
      onChange={(e) => change(e.target.value)}
    >
      {items.map((x: Item) => (
        <option key={x.ticker} value={x.ticker}>
          {x.ticker} · {x.name}
        </option>
      ))}
    </select>
  );
}
function Spark({ v }: any) {
  if (!v?.length) return null;
  const a = Math.min(...v),
    b = Math.max(...v);
  return (
    <svg width="86" height="32" aria-hidden="true">
      <polyline
        fill="none"
        stroke={v.at(-1) >= v[0] ? "var(--green)" : "var(--red)"}
        strokeWidth="1.8"
        points={v
          .map((n: number, i: number) =>
            [
              (i * 84) / (v.length - 1 || 1),
              29 - (25 * (n - a)) / (b - a || 1),
            ].join(","),
          )
          .join(" ")}
      />
    </svg>
  );
}
function Screen({ items, open }: any) {
  const [mode, set] = useState("heat"),
    [q, search] = useState(""),
    [sector, choose] = useState(""),
    [order, sort] = useState("change"),
    [desc, flip] = useState(true);
  const [watch, pin] = useSaved<string[]>("watch", []);
  const filtered = items.filter(
    (x: Item) =>
      (!sector || x.sector === sector) &&
      [x.ticker, x.name, x.inn, x.legal]
        .join(" ")
        .toLowerCase()
        .includes(q.toLowerCase()) &&
      (mode !== "watch" || watch.includes(x.ticker)),
  );
  const val = (x: Item) => (order === "risk" ? x.score?.p : x.quote[order]);
  filtered.sort((a: Item, b: Item) =>
    val(a) == null
      ? 1
      : val(b) == null
        ? -1
        : (val(b) - val(a)) * (desc ? 1 : -1),
  );
  const live = filtered.filter((x: Item) => !x.stale && x.quote.change != null);
  const sectors = [
    ...new Set<string>(items.map((x: Item) => x.sector).filter(Boolean)),
  ];
  const tree = sectors
    .map((name) => ({
      name,
      children: live
        .filter((x: Item) => x.sector === name)
        .map((x: Item) => {
          const n = x.quote.change;
          return {
            name: x.ticker,
            value: [1 + Math.min(4, Math.abs(n)), n],
            itemStyle: {
              color:
                n === 0
                  ? "#68768a"
                  : n > 0
                    ? Math.abs(n) > 1
                      ? "#078975"
                      : "#349987"
                    : Math.abs(n) > 1
                      ? "#bf4058"
                      : "#cc6472",
            },
          };
        }),
    }))
    .filter((x) => x.children.length);
  return (
    <>
      <div className="sbar">
        <div className="squery">
          <Search size={16} />
          <input
            aria-label="Поиск по рынку"
            placeholder="Тикер, название, ИНН"
            value={q}
            onChange={(e) => search(e.target.value)}
          />
        </div>
        <select
          aria-label="Сектор"
          value={sector}
          onChange={(e) => choose(e.target.value)}
        >
          <option value="">Все отрасли</option>
          {sectors.map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
        <Pills
          items={[
            ["heat", "Карта"],
            ["table", "Скринер"],
            ["watch", "Избранное · " + watch.length],
          ]}
          value={mode}
          change={set}
        />
      </div>
      <div className="sgrid">
        <Kpi label="В выборке" value={filtered.length} detail="Акции TQBR" />
        <Kpi
          label="Выросли"
          value={live.filter((x: Item) => x.quote.change > 0).length}
          cls="gain"
          detail="За последнюю сессию"
        />
        <Kpi
          label="Снизились"
          value={live.filter((x: Item) => x.quote.change < 0).length}
          cls="loss"
          detail="К прошлому закрытию"
        />
        <Kpi
          label="Без свежей цены"
          value={filtered.length - live.length}
          detail="Старше 7 дней или нет данных"
        />
      </div>
      <section className="scard">
        {mode === "heat" ? (
          <>
            <div className="between">
              <h2>Карта рынка</h2>
              <small>Площадь зависит от модуля изменения · цена закрытия</small>
            </div>
            {live.length ? (
              <div className="smap">
                <Plot
                  height={500}
                  click={(e: any) => {
                    if (e.data?.itemStyle) open(e.name);
                  }}
                  option={{
                    tooltip: {
                      renderMode: "richText",
                      formatter: (e: any) =>
                        e.data.itemStyle
                          ? e.name + "   " + pct(e.value[1])
                          : e.name,
                    },
                    series: [
                      {
                        type: "treemap",
                        data: tree,
                        roam: false,
                        nodeClick: false,
                        breadcrumb: { show: false },
                        left: 0,
                        top: 0,
                        bottom: 0,
                        right: 0,
                        label: {
                          show: true,
                          color: "white",
                          fontWeight: 600,
                          formatter: (e: any) =>
                            e.data.itemStyle
                              ? e.name + "\n" + pct(e.value[1])
                              : e.name,
                        },
                        levels: [
                          { itemStyle: { gapWidth: 6, borderWidth: 0 } },
                          {
                            upperLabel: {
                              show: true,
                              height: 24,
                              color: "#fff",
                              fontSize: 11,
                            },
                            itemStyle: {
                              borderColor: "#3e4766",
                              gapWidth: 2,
                              borderWidth: 2,
                            },
                          },
                          { itemStyle: { borderRadius: 3 } },
                        ],
                      },
                    ],
                  }}
                />
              </div>
            ) : (
              <p>Нет закрытий за неделю. Архив доступен в скринере.</p>
            )}
          </>
        ) : (
          <>
            <div className="between">
              <h2>Дневные показатели</h2>
              <small>Выберите бумагу для открытия терминала</small>
            </div>
            <div className="stable">
              <table>
                <thead>
                  <tr>
                    <th>Бумага</th>
                    <th>30 сессий</th>
                    {[
                      ["price", "Цена, ₽"],
                      ["change", "День"],
                      ["monthly", "20 сессий"],
                      ["rsi", "RSI 14"],
                      ["sma20", "SMA 20"],
                      ["risk", "Риск −5%"],
                    ].map(([k, v]) => (
                      <th key={k}>
                        <button
                          onClick={() => {
                            sort(k);
                            flip(k !== order || !desc);
                          }}
                        >
                          {v} {order === k ? (desc ? "↓" : "↑") : ""}
                        </button>
                      </th>
                    ))}
                    <th>Дата</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((x: Item) => {
                    const t = x.ticker,
                      m = x.quote;
                    return (
                      <tr key={t}>
                        <td>
                          <div className="tools">
                            <button
                              aria-label={"Отслеживать " + t}
                              className="sstar"
                              aria-pressed={watch.includes(t)}
                              onClick={() =>
                                pin(
                                  watch.includes(t)
                                    ? watch.filter((k) => k !== t)
                                    : watch.concat(t),
                                )
                              }
                            >
                              ★
                            </button>
                            <button className="tools" onClick={() => open(t)}>
                              <Logo ticker={t} />
                              {t}
                            </button>
                          </div>
                        </td>
                        <td>
                          <Spark v={m.trend} />
                        </td>
                        <td>{fmt(m.price)}</td>
                        <td className={tone(m.change)}>{pct(m.change)}</td>
                        <td>{pct(m.monthly)}</td>
                        <td>{fmt(m.rsi)}</td>
                        <td>{fmt(m.sma20)}</td>
                        <td>{x.score ? fmt(x.score.p * 100) + "%" : "—"}</td>
                        <td>
                          {m.day || "—"} {x.stale ? "· архив" : ""}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {!filtered.length && (
              <p>
                Выберите звезду рядом с бумагой в скринере или измените фильтр.
              </p>
            )}
          </>
        )}
      </section>
    </>
  );
}
function Terminal({ items, code, pick, theme, go }: any) {
  const { data: d, error } = useLoad("depth/" + code, 950);

  const [level, set] = useSaved<string>("alert-" + code, "");
  const [direction, dir] = useSaved<string>("direction-" + code, "up");
  const hit =
    Number(level) > 0 &&
    d?.last != null &&
    (direction === "up" ? d.last >= Number(level) : d.last <= Number(level));
  const item = items.find((x: Item) => x.ticker === code);
  const [other, compare] = useState(code === "SBER" ? "YDEX" : "SBER");
  const { data: calendar } = useLoad("calendar/" + code);
  const [lines, load] = useState<any[]>([]);
  useEffect(() => {
    let alive = true;
    load([]);
    Promise.all(
      [code, other].map((t) =>
        fetch("/api/history/" + t).then((r) => (r.ok ? r.json() : [])),
      ),
    )
      .then(([a, b]) => {
        if (!alive) return;
        const m = new Map(b.map((r: any) => [r[0], r[2]]));
        const rows = a.filter((r: any) => m.has(r[0])).slice(-252);
        load(
          rows.map((r: any) => [
            r[0],
            +((r[2] / rows[0][2] - 1) * 100).toFixed(2),
            +(
              (Number(m.get(r[0])) / Number(m.get(rows[0][0])) - 1) *
              100
            ).toFixed(2),
          ]),
        );
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [code, other]);
  return (
    <>
      <div className="sbar">
        <Picker items={items} value={code} change={pick} />
        <span className="stag">
          {d?.confirmed ? "Стакан подключён" : error || "Ожидание стакана"}
        </span>
        <small>
          {d?.lag != null
            ? "Последняя сделка · " + d.lag + " мс"
            : "Нет свежих сделок"}
        </small>
      </div>
      <div className="ssplit">
        <div className="sstack">
          <Market
            key={code}
            ticker={code}
            theme={theme}
            fallback={<p>Архив не найден</p>}
            onMarket={go}
          />
          <section className="scard">
            <div className="between">
              <h2>Сравнение с {code}</h2>
              <Picker items={items} value={other} change={compare} />
            </div>
            {lines.length ? (
              <Plot
                option={{
                  legend: { textStyle: { color: "#8490a6" } },
                  xAxis: { type: "category", data: lines.map((r) => r[0]) },
                  yAxis: { ...axis, axisLabel: { formatter: "{value}%" } },
                  dataZoom: [{ type: "inside" }],
                  series: [code, other].map((t, i) => ({
                    type: "line",
                    name: t,
                    showSymbol: false,
                    data: lines.map((r) => r[i + 1]),
                    markPoint: i
                      ? undefined
                      : {
                          symbolSize: 28,
                          label: { formatter: "•" },
                          data: (calendar || [])
                            .filter((e: any) =>
                              lines.some((r) => r[0] === e.day),
                            )
                            .map((e: any) => ({
                              name: e.title,
                              coord: [
                                e.day,
                                lines.find((r) => r[0] === e.day)?.[1],
                              ],
                            })),
                        },
                  })),
                }}
              />
            ) : (
              <p>Недостаточно общих закрытий</p>
            )}
            <small>
              Изменения цены от первого общего закрытия · до 252 сессий · без
              дивидендов
            </small>
            <h2>Календарь событий · {code}</h2>
            <div className="stape">
              {calendar?.length ? (
                calendar.map((e: any, i: number) => (
                  <p key={i}>
                    {e.day} ·{" "}
                    <a target="_blank" rel="noreferrer" href={e.url}>
                      {e.title} ↗
                    </a>
                  </p>
                ))
              ) : (
                <p>Публикации и даты реестров не найдены.</p>
              )}
            </div>
          </section>
        </div>
        <div className="sstack">
          <section className="scard">
            <h2>Заявки · {code}</h2>
            {d?.book ? (
              <div className="stable">
                <table>
                  <thead>
                    <tr>
                      <th>Покупка</th>
                      <th>Шт.</th>
                      <th>Продажа</th>
                      <th>Шт.</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Array.from(
                      {
                        length: Math.max(
                          d.book.bids.length,
                          d.book.asks.length,
                        ),
                      },
                      (_, i) => (
                        <tr key={i}>
                          {["bids", "asks"].map((side) => (
                            <React.Fragment key={side}>
                              <td className={side === "bids" ? "gain" : "loss"}>
                                {fmt(d.book[side][i]?.[0], 4)}
                              </td>
                              <td>{fmt(d.book[side][i]?.[1])}</td>
                            </React.Fragment>
                          ))}
                        </tr>
                      ),
                    )}
                  </tbody>
                </table>
              </div>
            ) : (
              <p>
                Уровни появятся после обновления от БКС. Данные старше 10 секунд
                скрыты.
              </p>
            )}
            <h2>Лента сделок</h2>
            <div className="stape">
              {d?.tape?.length ? (
                d.tape
                  .slice()
                  .reverse()
                  .map(([stamp, price, lag]: any, i: number) => (
                    <div className="between" key={i}>
                      <small>{stamp.slice(11, 23)}</small>
                      <b>{fmt(price, 4)} ₽</b>
                      <small>{lag} мс</small>
                    </div>
                  ))
              ) : (
                <p>Ждём сделки на TQBR</p>
              )}
            </div>
          </section>
          <section className="scard">
            <h2>
              <Bell />
              Ценовой сигнал
            </h2>
            <div className="sbar">
              <select value={direction} onChange={(e) => dir(e.target.value)}>
                <option value="up">Не ниже</option>
                <option value="down">Не выше</option>
              </select>
              <input
                aria-label="Порог цены"
                type="number"
                placeholder="Цена, ₽"
                value={level}
                onChange={(e) => set(e.target.value)}
              />
            </div>
            {hit ? (
              <strong role="alert" className="gain">
                {code} достиг порога · {fmt(d.last)} ₽
              </strong>
            ) : (
              <small>
                Срабатывает по свежим сделкам, пока открыт терминал.
              </small>
            )}
          </section>
          <section className="scard">
            <h2>Индикаторы</h2>
            <p>
              {item.quote.day} · RSI 14 {fmt(item.quote.rsi)} · SMA 20{" "}
              {fmt(item.quote.sma20)}
            </p>
          </section>
        </div>
      </div>
    </>
  );
}
function Basket({ items }: any) {
  const [saved, save] = useSaved<any>("portfolio", {
    symbols: ["SBER", "YDEX", "LKOH", "X5"],
    weights: [25, 25, 25, 25],
    method: "parity",
    window: 756,
    fee: 5,
  });
  const [form, set] = useState<any>(saved),
    [data, show] = useState<any>(),
    [busy, wait] = useState(false),
    [error, fail] = useState(""),
    [stress, shock] = useState<number[]>([]);
  async function run() {
    wait(true);
    fail("");
    try {
      const d = await (await call("portfolio", post(form))).json();
      save(form);
      show(d);
      shock(d.weights.map(() => 0));
    } catch (e: any) {
      fail(e.message);
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    run();
  }, []);
  function update(p: any) {
    set({ ...form, ...p });
    show(null);
  }
  const s = data?.stats;
  return (
    <>
      <section className="scard">
        <div className="between">
          <h2>
            <ChartPie />
            Виртуальный портфель
          </h2>
          <button
            className="btn"
            disabled={busy || form.symbols.length >= 10}
            onClick={() =>
              update({
                symbols: [
                  ...form.symbols,
                  items.find(
                    (x: Item) =>
                      x.quote.monthly != null &&
                      !form.symbols.includes(x.ticker),
                  ).ticker,
                ],
                weights: [...form.weights, 10],
              })
            }
          >
            <Plus size={16} />
            Добавить
          </button>
        </div>
        <fieldset disabled={busy} className="sfields">
          {form.symbols.map((t: string, i: number) => (
            <div className="sasset" key={i}>
              <span style={{ background: palette[i] }} />
              <Picker
                items={items}
                value={t}
                change={(v: string) =>
                  update({
                    symbols: form.symbols.map((x: string, j: number) =>
                      i === j ? v : x,
                    ),
                  })
                }
              />
              {form.method === "manual" ? (
                <input
                  aria-label={"Вес " + t}
                  type="number"
                  value={form.weights[i]}
                  min="0"
                  max="100"
                  onChange={(e) =>
                    update({
                      weights: form.weights.map((x: number, j: number) =>
                        i === j ? Number(e.target.value) : x,
                      ),
                    })
                  }
                />
              ) : (
                <b>{data ? fmt(data.weights[i] * 100, 1) + "%" : "—"}</b>
              )}
              <button
                aria-label={"Убрать " + t}
                disabled={form.symbols.length === 2}
                onClick={() =>
                  update({
                    symbols: form.symbols.filter(
                      (_: any, j: number) => i !== j,
                    ),
                    weights: form.weights.filter(
                      (_: any, j: number) => i !== j,
                    ),
                  })
                }
              >
                <X size={15} />
              </button>
            </div>
          ))}
        </fieldset>
        {data && (
          <div className="sweights">
            {data.weights.map((w: number, i: number) => (
              <div
                key={i}
                style={{ width: w * 100 + "%", background: palette[i] }}
              />
            ))}
          </div>
        )}
        <div className="sbar">
          <select
            disabled={busy}
            aria-label="Стратегия"
            value={form.method}
            onChange={(e) => update({ method: e.target.value })}
          >
            <option value="parity">Равный вклад в риск</option>
            <option value="min">Минимум дисперсии</option>
            <option value="sharpe">Максимум Шарпа</option>
            <option value="equal">Равные доли</option>
            <option value="manual">Свои веса</option>
          </select>
          <select
            aria-label="Период"
            disabled={busy}
            value={form.window}
            onChange={(e) => update({ window: +e.target.value })}
          >
            {[252, 504, 756, 1260, 2500].map((x) => (
              <option key={x} value={x}>
                {x} сессий
              </option>
            ))}
          </select>
          <label>
            Комиссия, б.п.{" "}
            <input
              disabled={busy}
              type="number"
              min="0"
              max="200"
              value={form.fee}
              onChange={(e) => update({ fee: +e.target.value })}
            />
          </label>
          <button className="btn primary" disabled={busy} onClick={run}>
            {busy ? "Расчёт…" : "Рассчитать и сохранить"}
          </button>
        </div>
        {error && <p role="alert">{error}</p>}
        <small>
          Первые 70% общих дат для подбора весов, остальные для проверки.
          Перебалансировка каждые 21 сессию. Без дивидендов, налогов и поправок
          на корпоративные действия. Веса нормируются до 100%.
        </small>
      </section>
      {data && (
        <>
          <div className="sgrid">
            <Kpi
              label="Результат проверки"
              value={pct(s.total)}
              detail={"Равные доли " + pct(data.benchmark.total)}
              cls={tone(s.total)}
            />
            <Kpi
              label="Макс. просадка"
              value={pct(s.maxdd)}
              detail={"Годовая волатильность " + fmt(s.vol) + "%"}
            />
            <Kpi
              label="Шарп / Сортино"
              value={fmt(s.sharpe) + " / " + fmt(s.sortino)}
              detail="Безрисковая ставка 0%"
            />
            <Kpi
              label="VaR / CVaR · день"
              value={fmt(s.var) + "% / " + fmt(s.cvar) + "%"}
              detail="Исторические потери · 95%"
            />
          </div>
          <div className="sduo">
            <section className="scard">
              <h2>Проверка на истории</h2>
              <Plot
                option={{
                  legend: { textStyle: { color: "#8590a4" } },
                  xAxis: { type: "category", data: data.dates },
                  yAxis: axis,
                  series: ["Портфель", "Равные доли"].map((name, i) => ({
                    name,
                    type: "line",
                    showSymbol: false,
                    data: (i ? data.base : data.nav).map(
                      (x: number) => +(100 * x).toFixed(2),
                    ),
                  })),
                }}
              />
              <small>
                Со 100 ₽ · {data.dates[0]} — {data.dates.at(-1)} · комиссии{" "}
                {fmt(data.fees)} ₽
              </small>
            </section>
            <section className="scard">
              <h2>Эффективная граница</h2>
              <Plot
                option={{
                  tooltip: { trigger: "item", renderMode: "richText" },
                  xAxis: axis,
                  yAxis: axis,
                  series: [
                    {
                      type: "line",
                      name: "Минимальная дисперсия",
                      data: data.frontier,
                    },
                    {
                      type: "scatter",
                      symbolSize: 16,
                      name: "Портфель",
                      data: [data.point],
                    },
                  ],
                }}
              />
              <small>
                Ось X — годовой риск, ось Y — средняя доходность за год, %.
                Обучение с {data.start}.
              </small>
            </section>
            <section className="scard">
              <h2>Сценарий изменения цен</h2>
              {data.symbols.map((t: string, i: number) => (
                <label className="sshock" key={t}>
                  {t}
                  <input
                    aria-label={"Сценарий " + t}
                    type="range"
                    min="-60"
                    max="60"
                    value={stress[i] || 0}
                    onChange={(e) =>
                      shock(
                        stress.map((x, j) => (i === j ? +e.target.value : x)),
                      )
                    }
                  />
                  {stress[i]}%
                </label>
              ))}
              <h2>
                Изменение портфеля{" "}
                {pct(stress.reduce((a, x, i) => a + x * data.weights[i], 0))}
              </h2>
              <p>
                Монте-Карло · 3 000 сценариев на 20 сессий, блоки по 5 дней.
                Перцентили 5 / 50 / 95 без затрат при постоянных долях.
              </p>
              <b>{data.projection.map(pct).join("   /   ")}</b>
              <p>
                GARCH(1,1) · оценка волатильности на следующий день в годовом
                выражении{" "}
                {data.garch == null ? "недоступна" : fmt(data.garch) + "%"}
              </p>
            </section>
            <section className="scard">
              <h2>Корреляции на обучении</h2>
              <div className="stable">
                <table>
                  <thead>
                    <tr>
                      <th />
                      {data.symbols.map((t: string) => (
                        <th key={t}>{t}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {data.cov.map((r: number[], i: number) => (
                      <tr key={i}>
                        <td>{data.symbols[i]}</td>
                        {r.map((v, j) => (
                          <td
                            key={j}
                            style={{
                              background:
                                "rgba(" +
                                (v < 0 ? "228,65,112" : "113,84,237") +
                                "," +
                                Math.abs(v) * 0.28 +
                                ")",
                            }}
                          >
                            {fmt(v)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </div>
        </>
      )}
    </>
  );
}
function Warnings({ items, open }: any) {
  const [std, choose] = useState("Все"),
    [query, filter] = useState("");
  const warnings = items
    .flatMap((x: Item) =>
      x.accounts.map((g: any) => ({ ...g, t: x.ticker, name: x.name })),
    )
    .filter(
      (g: any) =>
        g.alerts.length &&
        (std === "Все" || g.standard === std) &&
        [g.t, g.name, ...g.alerts.map((a: any) => a.text)]
          .join(" ")
          .toLowerCase()
          .includes(query.toLowerCase()),
    )
    .sort(
      (a: any, b: any) =>
        Number(a.old) - Number(b.old) || b.alerts.length - a.alerts.length,
    );
  return (
    <>
      <Distress />
      <div className="sbar">
        <input
          placeholder="Тикер или сигнал"
          value={query}
          onChange={(e) => filter(e.target.value)}
        />
        <Pills
          items={["Все", "МСФО", "РСБУ"].map((v) => [v, v])}
          value={std}
          change={choose}
        />
        <small>
          {warnings.length} карточек · признаки для проверки, без оценки
          вероятности банкротства
        </small>
      </div>
      <div className="sduo">
        {warnings.map((g: any) => (
          <section className="scard" key={g.t + g.standard}>
            <div className="between">
              <button className="tools" onClick={() => open(g.t)}>
                <Logo ticker={g.t} />
                <b>
                  {g.t} · {g.name}
                </b>
              </button>
              <a href={g.url} target="_blank" rel="noreferrer">
                {g.standard} {g.year} ↗
              </a>
            </div>
            {g.old && <strong>Устаревшая форма</strong>}
            {g.alerts.map((a: any) => (
              <div className="swarn" key={a.text}>
                <CircleAlert size={18} />
                <span>{a.text}</span>
                <b>
                  {a.prior != null ? fmt(a.prior) + " → " : ""}
                  {fmt(a.value)}{" "}
                  {a.metric === "liquidity"
                    ? "×"
                    : ["margin", "growth"].includes(a.metric)
                      ? "%"
                      : "млн ₽"}
                </b>
              </div>
            ))}
          </section>
        ))}
      </div>
      {!warnings.length && <p>Совпадений нет</p>}
    </>
  );
}
function Models({ items, model: m, code, pick }: any) {
  const x = items.find((x: Item) => x.ticker === code),
    s = x.score;
  if (!m.folds)
    return (
      <section className="scard">
        <Picker items={items} value={code} change={pick} />
        <Tft m={m.tft} x={x} />
        Обучите локальные модели командой python -m finagent.panel в окружении
        лаборатории.
      </section>
    );
  return (
    <>
      <div className="sbar">
        <Picker items={items} value={code} change={pick} />
        <small>
          {fmt(m.rows, 0)} наблюдений · {m.version} · {m.revision.slice(0, 12)}
        </small>
      </div>
      <div className="sgrid">
        <Kpi
          label="Выбор на двух периодах"
          value={m.candidate}
          detail="Минимум средней ошибки"
        />
        <Kpi
          label="После проверки"
          value={m.active}
          detail="Сравнение с частотой"
        />
        <Kpi
          label={code + " · риск −5%"}
          value={s ? fmt(s.p * 100) + "%" : "—"}
          detail={s ? "5 сессий от " + s.day : "Нет свежей оценки"}
        />
        <Kpi
          label="Isolation Forest"
          value={s ? (s.anomaly ? "Аномалия" : "Без флага") : "—"}
          detail="Рыночные признаки"
        />
      </div>
      <Tft m={m.tft} x={x} />
      <section className="scard">
        <h2>Сравнение моделей</h2>
        <div className="stable">
          <table>
            <thead>
              <tr>
                <th>Метод</th>
                {m.folds.map((f: any, i: number) => (
                  <th key={i}>
                    {i === 2 ? "Тест" : "Проверка " + (i + 1)} · {f.start} —{" "}
                    {f.stop}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Object.keys(m.folds[0].metrics).map((k) => (
                <tr key={k}>
                  <td>
                    {k}
                    {k === m.active ? " ✓" : ""}
                  </td>
                  {m.folds.map((f: any, i: number) => (
                    <td key={i}>
                      {fmt(f.metrics[k].brier, 5)} / {fmt(f.metrics[k].ap, 4)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>
          Brier / Average Precision. У первого показателя лучше меньшее
          значение, у второго — большее. До начала каждого периода исключены все
          пересекающиеся целевые окна. Проверка охватывает текущий состав бумаг
          и может быть смещена из-за отсутствия ушедших с биржи компаний.
        </p>
      </section>
      {m.annual && Object.keys(m.annual).length > 0 && (
        <section className="scard">
          <h2>Годовые модели · РСБУ</h2>
          <div className="stable">
            <table>
              <thead>
                <tr>
                  <th>Показатель</th>
                  <th>Год теста</th>
                  <th>Юрлица</th>
                  <th>Без изменений</th>
                  <th>CatBoost</th>
                  <th>LightGBM</th>
                  <th>Метод после проверки</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(m.annual).map(([field, a]: any) => {
                  const year = a.year - 1,
                    c = a.checks[year];
                  return (
                    <tr key={field}>
                      <td>
                        {
                          (
                            {
                              revenue: "Выручка",
                              profit: "Прибыль",
                              debt: "Заёмные средства",
                            } as any
                          )[field]
                        }
                      </td>
                      <td>{year}</td>
                      <td>{c.n}</td>
                      <td>{fmt(c.base)}</td>
                      <td>{fmt(c.CatBoost)}</td>
                      <td>{fmt(c.LightGBM)}</td>
                      <td>
                        {a.active === "base" ? "Без изменений" : a.active}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <small>
            Средняя абсолютная ошибка, млн ₽. Выбор по предшествующему году,
            затем проверка на следующем. Из-за небольшого числа форм и возможных
            последующих исправлений выводы предварительные.
          </small>
        </section>
      )}
      {s && (
        <section className="scard">
          <h2>
            Вклады SHAP · {m.catname} · {code}
          </h2>
          {Object.entries(s.drivers).map(([k, v]: any) => (
            <div className="sdriver" key={k}>
              <span>{k}</span>
              <div>
                <div
                  style={{
                    width: Math.min(50, Math.abs(v) * 65) + "%",
                    marginLeft:
                      (v > 0 ? 50 : 50 - Math.min(50, Math.abs(v) * 65)) + "%",
                    background: v > 0 ? "var(--red)" : "var(--green)",
                  }}
                />
              </div>
              <b>{fmt(v, 4)}</b>
            </div>
          ))}
          <p>
            Три основных вклада в логарифм шансов для оценки CatBoost{" "}
            {fmt(s.cat * 100)}%. Положительные значения увеличивают оценку
            риска. Это статистические связи.
          </p>
        </section>
      )}
    </>
  );
}
function Report() {
  const [question, input] = useState(
    "Сравни 5 крупнейших нефтегазовых компаний по РСБУ за 5 лет",
  );
  const [note, message] = useState("");
  async function plan() {
    wait(true);
    fail("");
    message("");
    set(null);
    try {
      const task = await (
        await call("plan", post({ question, standard, years }))
      ).json();
      scope(task.standard);
      period(task.years);
      select(task.symbols.join(" "));
      message(task.note);
      const { symbols, ...rest } = task;
      const payload = { symbols, standard: rest.standard, years: rest.years };
      set(await (await call("report", post(payload))).json());
      remember(
        [
          payload,
          ...saved.filter((x) => JSON.stringify(x) !== JSON.stringify(payload)),
        ].slice(0, 8),
      );
    } catch (e: any) {
      fail(e.message);
    } finally {
      wait(false);
    }
  }

  const [symbols, select] = useState("X5 YDEX"),
    [standard, scope] = useState("МСФО"),
    [years, period] = useState(5),
    [report, set] = useState<any>(),
    [busy, wait] = useState(false),
    [error, fail] = useState(""),
    [query, ask] = useState("Чистая прибыль"),
    [file, attach] = useState<File>(),
    [hits, show] = useState<any[]>();
  const [saved, remember] = useSaved<any[]>("briefs", []);
  const payload = {
    symbols: Array.from(
      new Set(
        symbols
          .toUpperCase()
          .split(/[,;\s]+/)
          .filter(Boolean),
      ),
    ),
    standard,
    years,
  };
  async function run(pptx = false) {
    if (!pptx) message("");
    wait(true);
    fail("");
    try {
      const r = await call("report?pptx=" + pptx, post(payload));
      if (pptx) {
        const url = URL.createObjectURL(await r.blob()),
          a = document.createElement("a");
        a.href = url;
        a.download = "FinAgent.pptx";
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 5000);
      } else {
        set(await r.json());
        remember(
          [
            payload,
            ...saved.filter(
              (x) => JSON.stringify(x) !== JSON.stringify(payload),
            ),
          ].slice(0, 8),
        );
      }
    } catch (e: any) {
      fail(e.message);
    } finally {
      wait(false);
    }
  }
  async function upload() {
    if (!file) return;
    wait(true);
    fail("");
    show(undefined);
    try {
      if (file.size > 8000000) throw Error("Файл больше 8 МБ");
      const r = await call(
        "document/" + file.name.split(".").at(-1)?.toLowerCase(),
        {
          method: "POST",
          body: file,
          headers: {
            "Content-Type": "application/octet-stream",
            "X-Search": encodeURIComponent(query),
          },
        },
      );
      show(await r.json());
    } catch (e: any) {
      fail(e.message);
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <section className="scard">
        <h2>
          <Sparkles />
          Исследование эмитентов
        </h2>
        <form
          className="sbar"
          onSubmit={(e) => {
            e.preventDefault();
            plan();
          }}
        >
          <input
            aria-label="Задача исследования"
            style={{ flex: "1 1 270px" }}
            value={question}
            onChange={(e) => input(e.target.value)}
          />
          <button className="btn primary" disabled={busy}>
            Подобрать и сравнить
          </button>
        </form>
        {note && report && <strong>{note}</strong>}
        <p>
          До шести тикеров через пробел. Доступные формы сравниваются в рамках
          одного стандарта.
        </p>
        <div className="sbar">
          <input
            aria-label="Тикеры отчёта"
            value={symbols}
            onChange={(e) => {
              select(e.target.value);
              set(null);
            }}
          />
          <select
            value={standard}
            onChange={(e) => {
              scope(e.target.value);
              set(null);
            }}
          >
            <option>МСФО</option>
            <option>РСБУ</option>
          </select>
          <select
            value={years}
            onChange={(e) => {
              period(+e.target.value);
              set(null);
            }}
          >
            {[1, 2, 3, 4, 5].map((x) => (
              <option key={x} value={x}>
                {x} г.
              </option>
            ))}
          </select>
          <button className="btn primary" disabled={busy} onClick={() => run()}>
            Собрать отчёт
          </button>
          <button className="btn" disabled={busy} onClick={() => run(true)}>
            <Download size={16} />
            PowerPoint
          </button>
        </div>
        {saved.length > 0 && (
          <div className="sbar">
            <small>В этом браузере</small>
            {saved.map((r: any, i) => (
              <button
                className="stag"
                key={i}
                onClick={() => {
                  scope(r.standard);
                  period(r.years);
                  select(r.symbols.join(" "));
                  set(null);
                }}
              >
                {r.symbols.join(" · ")} {r.standard}
              </button>
            ))}
            <button onClick={() => remember([])}>Очистить</button>
          </div>
        )}
        {busy && <p>Обрабатываем запрос…</p>}
        {error && <p role="alert">{error}</p>}
      </section>
      {report?.missing.length > 0 && (
        <p>
          Нет форм {report.standard} для {report.missing.join(", ")}
        </p>
      )}
      <div className="sduo">
        {report?.items.map((a: any) => (
          <section className="scard" key={a.ticker}>
            <h2>
              {a.ticker} · {a.name}
            </h2>
            <div className="stable">
              <table>
                <thead>
                  <tr>
                    <th>Год</th>
                    <th>Выручка</th>
                    <th>Прибыль</th>
                    <th>Долг</th>
                  </tr>
                </thead>
                <tbody>
                  {a.rows.map((r: any) => (
                    <tr key={r.year}>
                      <td>
                        <a href={r.url} target="_blank" rel="noreferrer">
                          {r.year} ↗
                        </a>
                      </td>
                      {["revenue", "profit", "debt"].map((k) => (
                        <td key={k}>{fmt(r.values[k])}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <small>млн ₽ · {report.standard}</small>
            {a.notes.map((s: string) => (
              <p key={s}>{s}</p>
            ))}
            {a.alerts.map((v: any) => (
              <strong key={v.text}>{v.text}</strong>
            ))}
          </section>
        ))}
      </div>
      <section className="scard">
        <h2>
          <BookOpen />
          Поиск в своём документе
        </h2>
        <p>
          PDF, Excel или Word до 8 МБ. Файл обрабатывается локально без
          сохранения. Поиск по словам в первых 60 страницах PDF с распознаванием
          шести первых сканов при наличии русского OCR, до 6 листов по 1 500
          строк Excel или 5 000 абзацев Word.
        </p>
        <div className="sbar">
          <input
            type="file"
            accept=".pdf,.xlsx,.docx"
            onChange={(e) => {
              attach(e.target.files?.[0]);
              show(undefined);
            }}
          />
          <input
            aria-label="Искать в документе"
            value={query}
            onChange={(e) => {
              ask(e.target.value);
              show(undefined);
            }}
          />
          <button className="btn" disabled={!file || busy} onClick={upload}>
            <Search size={16} />
            Найти фрагменты
          </button>
        </div>
        {hits?.map((h, i) => (
          <div key={i}>
            <strong>{h.location}</strong>
            <p>{h.text}</p>
          </div>
        ))}
        {hits?.length === 0 && <p>Фрагменты не найдены</p>}
      </section>
    </>
  );
}
function News({ open }: any) {
  const { data, error } = useLoad("news", 60000),
    [q, set] = useState(""),
    [only, limit] = useState("all");
  if (!data) return <p>{error || "Загрузка ленты…"}</p>;
  const list = data.filter(
    (n: any) =>
      (only === "all" || n.tickers.length) &&
      [n.title, n.source, n.topic, ...n.tickers]
        .join(" ")
        .toLowerCase()
        .includes(q.toLowerCase()),
  );
  return (
    <>
      <div className="sbar">
        <input
          placeholder="Тикер, источник, тема"
          value={q}
          onChange={(e) => set(e.target.value)}
        />
        <Pills
          items={[
            ["all", "Вся лента"],
            ["stocks", "По эмитентам"],
          ]}
          value={only}
          change={limit}
        />
        <small>{list.length} событий</small>
      </div>
      <p>
        RuBERT читает заголовки по-русски, FinBERT получает машинный перевод.
        Для общей оценки обе модели должны выбрать один класс с уверенностью от
        60%. Темы и резервная оценка тона определяются по словарю. Изменение
        цены между закрытиями до и после даты публикации не доказывает влияния
        новости.
      </p>
      <div className="sduo">
        {list.map((n: any, i: number) => (
          <section className="scard" key={i}>
            <div className="between">
              <span className="stag">{n.topic}</span>
              <small>
                {n.day} · {n.source}
              </small>
            </div>
            <a
              className="sheadline"
              href={n.url}
              target="_blank"
              rel="noreferrer"
            >
              {n.title} ↗
            </a>
            <div className="sbar">
              {n.nlp ? (
                <Sentiment n={n.nlp} />
              ) : (
                <small className={tone(n.tone)}>
                  Словарь ·
                  {
                    ["Негативный тон", "Без явного сигнала", "Позитивный тон"][
                      n.tone + 1
                    ]
                  }
                </small>
              )}
              {n.tickers.map((t: string) => (
                <button key={t} className="stag" onClick={() => open(t)}>
                  {t} {pct(n.reaction[t])}
                </button>
              ))}
            </div>
          </section>
        ))}
      </div>
    </>
  );
}
function Graph({ code, pick, items }: any) {
  const { data: g, error } = useLoad("graph/" + code),
    [kind, filter] = useState(""),
    [current, select] = useState<any>();
  const groups = Array.from(new Set<string>(g?.edges.map((e: any) => e.kind)));
  const active = groups.includes(kind) ? kind : groups[0];
  const rows = g?.edges.filter((e: any) => e.kind === active) || [];
  return (
    <>
      <div className="sbar">
        <Picker items={items} value={code} change={pick} />
        <Pills
          items={groups.map((x) => [x, x])}
          value={active}
          change={(k: string) => {
            filter(k);
            select(null);
          }}
        />
      </div>
      <div className="sbar">
        <small>Раскрытия акционеров</small>
        {["ALRS", "SBER", "HYDR", "ROSN"]
          .filter((t) => items.some((x: any) => x.ticker === t))
          .map((t) => (
            <button
              className="stag"
              key={t}
              onClick={() => {
                pick(t);
                filter("Акционеры");
                select(null);
              }}
            >
              {t}
            </button>
          ))}
        <small>Выборочные исторические данные. Доли могли измениться.</small>
      </div>
      <div className="ssplit">
        <section className="scard">
          <div className="between">
            <h2>
              <Network />
              Связи {code} {g?.projection && <small>Neo4j</small>}
            </h2>
            <small>{rows.length} узлов · перетаскивайте мышью</small>
          </div>
          {rows.length ? (
            <Plot
              height={500}
              click={(e: any) => {
                if (e.dataIndex > 0 && e.dataType === "node")
                  select(rows[e.dataIndex - 1]);
              }}
              option={{
                tooltip: { trigger: "item", renderMode: "richText" },
                series: [
                  {
                    type: "graph",
                    layout: "none",
                    labelLayout: { hideOverlap: true },
                    roam: true,
                    draggable: true,
                    top: 60,
                    bottom: 60,
                    left: "16%",
                    right: "16%",
                    label: {
                      show: true,
                      position: "bottom",
                      fontSize: 12,
                      formatter: (e: any) =>
                        e.name.length > 18 ? e.name.slice(0, 16) + "…" : e.name,
                    },
                    lineStyle: { color: "#9083d5", width: 1.6 },
                    data: [
                      {
                        name: code,
                        symbolSize: 64,
                        x: 0,
                        y: 0,
                        label: { position: "inside", color: "#fff" },
                      },
                      ...rows.map((e: any, i: number) => ({
                        x: Math.cos((2 * Math.PI * i) / rows.length),
                        y: Math.sin((2 * Math.PI * i) / rows.length),
                        name: e.label,
                        symbolSize: 26,
                        itemStyle: { color: "#169986" },
                      })),
                    ],
                    links: rows.map((_: any, i: number) => ({
                      source: 0,
                      target: i + 1,
                    })),
                  },
                ],
              }}
            />
          ) : (
            <p>{error || "Подтверждённых связей нет"}</p>
          )}
        </section>
        <div className="sstack">
          <section className="scard">
            <h2>{code}</h2>
            <p>
              {g?.sector} · ИНН {g?.inn || "не установлен"}
            </p>
            <small>
              Общая отрасль не означает владение. Раскрытые дочерние компании
              доступны для X5 и YDEX.
            </small>
            {current && rows.includes(current) && (
              <>
                <b>
                  {current.label} · {current.kind}
                </b>
                {current.basis && <p>{current.basis}</p>}
                {current.other && (
                  <a href={current.other} target="_blank" rel="noreferrer">
                    Раскрытие {current.ticker} ↗
                  </a>
                )}
                {current.share && (
                  <p>
                    Доля участия {current.share}% на {current.asof}
                  </p>
                )}
                {current.url && (
                  <a href={current.url} target="_blank" rel="noreferrer">
                    Первоисточник ↗
                  </a>
                )}
                {current.ticker && (
                  <button className="btn" onClick={() => pick(current.ticker)}>
                    Открыть узел
                  </button>
                )}
              </>
            )}
          </section>
          <div className="scard snodes">
            {rows.map((e: any) => (
              <button
                className="between"
                key={e.label}
                onClick={() => select(e)}
              >
                {e.label} {e.share ? " · " + e.share + "%" : ""}
                <ChevronRight size={16} />
              </button>
            ))}
          </div>
        </div>
      </div>
    </>
  );
}
const sections = [
  ["screen", "Обзор рынка", LayoutGrid],
  ["terminal", "Терминал", Activity],
  ["portfolio", "Портфель", ChartPie],
  ["signals", "Сигналы", Bell],
  ["research", "Отчёты", BookOpen],
  ["models", "Модели", FlaskConical],
  ["news", "Новости", Newspaper],
  ["graph", "Связи", Network],
  ["copilot", "Диалог", Sparkles],
] as const;
export default function Studio({
  theme,
  go,
  initial = "screen",
  initialCode = "X5",
}: any) {
  const { data, error } = useLoad("screen", 120000);
  const [page, show] = useState(initial),
    [code, select] = useState(initialCode),
    [saved, sort] = useSaved<string[]>(
      "tabs",
      sections.map((x) => x[0]),
    );
  const order = [...new Set([...saved, ...sections.map((s) => s[0])])];
  const from = useRef("");
  const change = (x: string) => {
    show(x);
    window.scrollTo(0, 0);
  };
  const open = (t: string) => {
    select(t);
    change("terminal");
  };
  if (!data)
    return (
      <section className="scard">
        {error || "Подготавливаем рабочее пространство…"}
      </section>
    );
  const props = {
    items: data.items,
    model: data.model,
    code,
    pick: select,
    theme,
    go,
    open,
  };
  const View = (
    {
      screen: Screen,
      terminal: Terminal,
      portfolio: Basket,
      signals: Warnings,
      research: Report,
      models: Models,
      news: News,
      graph: Graph,
      copilot: Copilot,
    } as any
  )[page];
  return (
    <div className="studio">
      <div className="between">
        <h1>Студия</h1>
        <small>
          Мосбиржа · {data.items.length} бумаг ·{" "}
          {new Date(data.at).toLocaleTimeString("ru-RU", {
            timeZone: "Europe/Moscow",
          })}{" "}
          мск
        </small>
      </div>
      <div className="stabs">
        {order.map((id) => {
          const entry = sections.find((x) => x[0] === id);
          if (!entry) return null;
          const Icon = entry[2];
          return (
            <button
              key={id}
              draggable
              onDragStart={() => (from.current = id)}
              onDragOver={(e) => e.preventDefault()}
              onDrop={() => {
                if (!order.includes(from.current)) return;
                const next = order.filter((x) => x !== from.current);
                next.splice(order.indexOf(id), 0, from.current);
                sort(next);
              }}
              onClick={() => change(id)}
              aria-pressed={page === id}
            >
              <Icon size={18} />
              {entry[1]}
            </button>
          );
        })}
      </div>
      <View {...props} key={page === "terminal" ? code : page} />
    </div>
  );
}
