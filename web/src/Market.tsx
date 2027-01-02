import { watchSize } from "./responsive";
import { useMemo, useEffect, useRef, useState, ReactNode } from "react";
import { init, use, graphic } from "echarts/core";
import { CandlestickChart, LineChart } from "echarts/charts";
import {
  GridComponent,
  TooltipComponent,
  MarkPointComponent,
  DataZoomComponent,
} from "echarts/components";
import { SVGRenderer } from "echarts/renderers";
import {
  ChartCandlestick,
  ChartSpline,
  Maximize2,
  Archive,
  Radio,
  ArrowUpRight,
} from "lucide-react";
import { Delta, fmt, Modal, Segments } from "./ui";
use([
  CandlestickChart,
  LineChart,
  GridComponent,
  TooltipComponent,
  MarkPointComponent,
  DataZoomComponent,
  SVGRenderer,
]);

type Candle = [string, number, number, number, number];
const date = (day: string) => day.split("-").reverse().join(".");
function periodFrom(end: string, months: number) {
  const start = new Date(end);
  const day = start.getUTCDate();
  start.setUTCMonth(start.getUTCMonth() - months, 1);
  const max = new Date(
    Date.UTC(start.getUTCFullYear(), start.getUTCMonth() + 1, 0),
  ).getUTCDate();
  start.setUTCDate(Math.min(day, max));
  return start.toISOString().slice(0, 10);
}
function Trace({
  rows,
  intraday,
  theme,
  candles,
}: {
  rows: Candle[];
  intraday: boolean;
  theme: string;
  candles: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const display = useRef<() => void>(() => {});
  const current = useRef(rows);
  useEffect(() => {
    const node = ref.current!;
    const chart = init(node, undefined, { renderer: "svg" });
    const styles = getComputedStyle(document.body);
    const color = styles.getPropertyValue("--accent").trim();
    const border = styles.getPropertyValue("--edge").trim();
    const muted = styles.getPropertyValue("--muted").trim();
    const short = new Intl.DateTimeFormat("ru-RU", {
      day: "numeric",
      month: "short",
      timeZone: "UTC",
    });
    const long = new Intl.DateTimeFormat("ru-RU", {
      month: "short",
      year: "2-digit",
      timeZone: "UTC",
    });
    function configure() {
      const rows = current.current;
      const showMillis =
        intraday &&
        rows[0][0].length > 16 &&
        Date.parse(rows.at(-1)![0]) - Date.parse(rows[0][0]) < 8000;
      const label = (d: string) =>
        intraday
          ? showMillis
            ? d.slice(14, 23)
            : d.slice(11, d.length > 16 ? 19 : 16)
          : date(d);
      const count = node.clientWidth < 480 ? 4 : 7;
      const interval = Math.max(1, Math.ceil((rows.length - 1) / (count - 1)));
      chart.setOption({
        dataZoom: intraday
          ? []
          : [
              {
                type: "inside",
                filterMode: "filter",
                zoomOnMouseWheel: "ctrl",
                minValueSpan: 5,
              },
            ],
        animation:
          !intraday && !matchMedia("(prefers-reduced-motion: reduce)").matches,
        animationDuration: 420,
        animationEasing: "cubicOut",
        textStyle: { fontFamily: "Inter Variable, sans-serif" },
        grid: { left: 4, right: 6, top: 15, bottom: 3, containLabel: true },
        tooltip: {
          trigger: "axis",
          confine: true,
          renderMode: "richText",
          backgroundColor: "#24243b",
          borderWidth: 0,
          padding: 12,
          textStyle: { color: "#fff", fontSize: 12, lineHeight: 20 },
          axisPointer: { type: "line", lineStyle: { color, type: "dashed" } },
          formatter: (params: { dataIndex: number }[]) => {
            if (!params?.length) return "";
            const [d, o, c, l, h] = rows[params[0].dataIndex];
            return (
              (intraday && d.length > 16 ? d.slice(11, 23) : label(d)) +
              "\n" +
              (candles
                ? [
                    "Открытие   " + fmt(o, 4),
                    "Максимум   " + fmt(h, 4),
                    "Минимум    " + fmt(l, 4),
                    "Закрытие    " + fmt(c, 4),
                  ].join("\n")
                : fmt(c, 4)) +
              " ₽"
            );
          },
        },
        xAxis: {
          data: rows.map((r) => r[0]),
          type: "category",
          boundaryGap: candles || rows.length === 1,
          axisLine: { show: false },
          axisTick: { show: false },
          axisLabel: {
            fontSize: 11,
            margin: 15,
            color: muted,
            hideOverlap: true,
            interval: interval - 1,
            showMaxLabel: true,
            formatter: (day: string) =>
              intraday
                ? label(day)
                : (rows.length > 300 ? long : short)
                    .format(new Date(day))
                    .replaceAll(".", "")
                    .replace(" г", ""),
          },
        },
        yAxis: {
          position: "right",
          type: "value",
          scale: true,
          splitNumber: 4,
          axisLabel: {
            color: muted,
            fontSize: 11,
            margin: 13,
            formatter: (v: number) => fmt(v, 4),
          },
          splitLine: { lineStyle: { type: "dashed", color: border } },
        },
        series: [
          candles
            ? {
                type: "candlestick",
                barMaxWidth: 22,
                data: rows.map((r) => r.slice(1)),
                itemStyle: {
                  color: "#0bb084",
                  borderColor: "#0bb084",
                  color0: "#ee5b70",
                  borderColor0: "#ee5b70",
                },
              }
            : {
                type: "line",
                data: rows.map((r) => r[2]),
                smooth: intraday ? false : 0.16,
                showSymbol: intraday && rows.length <= 12,
                symbol: "circle",
                symbolSize: 8,
                clip: false,
                lineStyle: { color, width: 2.6 },
                itemStyle: { color, borderWidth: 2, borderColor: "#fff" },
                areaStyle: {
                  color: new graphic.LinearGradient(0, 0, 0, 1, [
                    { offset: 0, color: "rgba(126,91,255,.44)" },
                    { offset: 1, color: "rgba(126,91,255,.015)" },
                  ]),
                },
                markPoint: {
                  symbol: "circle",
                  symbolSize: 10,
                  label: { show: false },
                  itemStyle: {
                    color,
                    borderWidth: 2,
                    borderColor: "#fff",
                    shadowBlur: 6,
                    shadowColor: color,
                  },
                  data: [{ coord: [rows.length - 1, rows.at(-1)![2]] }],
                },
              },
        ],
      });
    }
    display.current = configure;
    return watchSize(chart, configure);
  }, [theme, candles, intraday]);
  useEffect(() => {
    current.current = rows;
    display.current();
  }, [theme, candles, intraday, rows]);
  return (
    <div
      ref={ref}
      className="trace"
      role="img"
      aria-label={
        (candles ? "Свечи" : intraday ? "Цены сделок" : "Цены закрытия") +
        " с " +
        (intraday ? rows[0][0].slice(11, 19) : date(rows[0][0])) +
        " по " +
        (intraday ? rows.at(-1)![0].slice(11, 19) : date(rows.at(-1)![0]))
      }
    />
  );
}
type Tick = {
  ticker: string;
  source: string;
  asof: string;
  last: number;
  age_seconds?: number;
  lag_ms?: number;
  mode: string;
  time_kind?: string;
  session?: string;
};
type Feed = {
  ticker: string;
  latest: Tick | null;
  bars: Candle[];
  connected: boolean;
  samples?: [string, number][];
};
type Tape = { tick: Tick; bars: Candle[]; samples: Candle[] };
function updateTape(old: Tape | undefined, tick: Tick, bars: Candle[]): Tape {
  const same =
    old &&
    old.tick.session === tick.session &&
    old.tick.asof.slice(0, 10) === tick.asof.slice(0, 10);
  if (
    same &&
    old.tick.asof === tick.asof &&
    old.tick.last === tick.last &&
    JSON.stringify(old.bars.at(-1)) === JSON.stringify(bars.at(-1))
  )
    return old;
  const cutoff = Date.parse(tick.asof) - 60000;
  const samples = same
    ? old.samples
        .filter((r) => r[0] !== tick.asof && Date.parse(r[0]) > cutoff)
        .slice(-1199)
    : [];
  samples.push([tick.asof, tick.last, tick.last, tick.last, tick.last]);
  return { tick, bars, samples };
}

function useTape(ticker: string) {
  const [feed, update] = useState<Feed>(),
    [tape, record] = useState<Tape>(),
    [lost, offline] = useState(false);
  useEffect(() => {
    let received = Date.now();
    const events = new EventSource(
      "/api/quotes/events?ticker=" + encodeURIComponent(ticker),
    );
    const stop = () => {
      offline(true);
      update(undefined);
    };
    events.onmessage = (e) => {
      let next: Feed;
      try {
        next = JSON.parse(e.data);
      } catch {
        stop();
        return;
      }
      if (
        next.ticker !== ticker ||
        !Array.isArray(next.bars) ||
        (next.latest && next.latest.ticker !== ticker)
      )
        return;
      received = Date.now();
      offline(false);
      update(next);
      const tick = next.latest;
      if (
        tick?.mode === "stream" &&
        tick.time_kind === "trade" &&
        next.bars.length
      ) {
        record((old) => updateTape(old, tick, next.bars));
      }
    };
    events.onerror = () => {
      if (events.readyState === EventSource.CLOSED) stop();
    };
    const check = setInterval(() => {
      if (Date.now() - received > 3500) stop();
    }, 500);
    return () => {
      clearInterval(check);
      events.close();
    };
  }, [ticker]);
  const fresh = !!(
    feed?.latest?.mode === "stream" &&
    feed.latest.time_kind === "trade" &&
    feed.bars.length &&
    !lost
  );
  return { feed, tape, fresh, lost };
}

export default function Market({
  ticker,
  theme,
  fallback,
  onMarket,
}: {
  ticker: string;
  theme: string;
  fallback: ReactNode;
  onMarket: () => void;
}) {
  const [data, set] = useState<Candle[]>(),
    [months, period] = useState("6"),
    [mode, change] = useState("curve"),
    [big, expand] = useState(false);
  const [view, choose] = useState<"auto" | "archive" | "now">("auto");
  const { feed, tape, fresh, lost } = useTape(ticker);
  const [span, zoom] = useState("ticks");
  const zoomLevel = span === "ticks" && mode === "bar" ? "15" : span;
  useEffect(() => {
    const cancel = new AbortController();
    fetch("/api/history/" + ticker, { signal: cancel.signal })
      .then((r) => (r.ok ? r.json() : []))
      .then((rows) => set(Array.isArray(rows) ? rows : []))
      .catch(() => {
        if (!cancel.signal.aborted) set([]);
      });
    return () => cancel.abort();
  }, [ticker]);
  const history = useMemoRows(data, months);
  const liveRows = useMemo(() => {
    if (!tape) return [];
    if (zoomLevel === "ticks") return tape.samples;
    const end = Date.parse(tape.bars.at(-1)![0] + ":00+03:00");
    return tape.bars.filter(
      (row) =>
        end - Date.parse(row[0] + ":00+03:00") < Number(zoomLevel) * 60000,
    );
  }, [tape, zoomLevel]);
  const intraday = view === "now" || (view === "auto" && !!tape);
  const rows = intraday ? liveRows : history;
  const sampleKey = JSON.stringify(feed?.samples ?? []);
  const delayed = useMemo<Candle[]>(
    () =>
      (JSON.parse(sampleKey) as [string, number][]).map(([time, price]) => [
        time,
        price,
        price,
        price,
        price,
      ]),
    [sampleKey],
  );
  const last = rows.at(-1);
  const nowButton = (
    <button
      className={"now-button" + (fresh ? " on" : "")}
      aria-pressed={intraday}
      onClick={() => choose(intraday ? "archive" : "now")}
    >
      <Radio size={15} />
      {intraday ? (data?.length ? "Архив" : "Отчёты") : "Сейчас"}
    </button>
  );
  if (!intraday && !data)
    return (
      <article className="card center">
        <span
          className="spinner-border"
          role="status"
          aria-label="Загружаем график"
        />
      </article>
    );
  if (!intraday && !data?.length)
    return (
      <div className="no-archive">
        {fallback}
        <div className="between">
          <small>Дневной архив {ticker} недоступен</small>
          {nowButton}
        </div>
      </div>
    );
  const latest = feed?.latest;
  const clockText = (at: string) =>
    date(at.slice(0, 10)) +
    (at.includes("T") ? " · " + at.slice(11, 19) + " МСК" : "");
  const first = rows[0]?.[intraday ? 1 : 2];
  const content = (wide: boolean) => (
    <>
      <div className="between market-head">
        <h2>
          {wide ? ticker : "Динамика акций"}
          <span className="symbol">{wide ? "MOEX" : ticker}</span>
        </h2>
        <div className="tools">
          {nowButton}
          {last && (
            <Segments
              label="Вид графика"
              items={[
                ["curve", <ChartSpline aria-label="Линия" size={18} />],
                ["bar", <ChartCandlestick aria-label="Свечи" size={18} />],
              ]}
              value={mode}
              change={change}
            />
          )}
          {!wide && (
            <button
              className="iconbtn outline"
              aria-label="Развернуть график"
              onClick={() => expand(true)}
            >
              <Maximize2 size={16} />
            </button>
          )}
        </div>
      </div>
      {last ? (
        <>
          <div className="between timeline">
            <div
              className="market-value"
              title={
                intraday
                  ? "Изменение с начала выбранного участка потока"
                  : "Цена закрытия и изменение с " +
                    date(rows[0][0]) +
                    " по " +
                    date(last[0])
              }
            >
              <b>{fmt(last[2], 4)} ₽</b>
              <Delta value={(last[2] / first - 1) * 100} />
            </div>
            {intraday ? (
              <Segments
                label="Глубина потока"
                value={zoomLevel}
                change={(value) => {
                  if (value === "ticks") change("curve");
                  zoom(value);
                }}
                items={[
                  ["ticks", "60 с"],
                  ["15", "15 мин"],
                  ["60", "1 ч"],
                  ["240", "4 ч"],
                ]}
              />
            ) : (
              <Segments
                label="Период графика"
                value={months}
                change={period}
                items={[
                  ["1", "1М"],
                  ["3", "3М"],
                  ["6", "6М"],
                  ["12", "1Г"],
                  ["0", "Всё"],
                ]}
              />
            )}
          </div>
          {intraday && (
            <div className="between tape-head">
              <span className={"delta " + (fresh ? "gain" : "flat")}>
                {fresh ? "В эфире" : lost ? "Связь потеряна" : "Пауза"} ·{" "}
                {tape?.tick.source}
              </span>
              <small>
                {fresh
                  ? "Сделка " + clockText(tape!.tick.asof)
                  : "Последняя сделка " + clockText(tape!.tick.asof)}
              </small>
            </div>
          )}
          <Trace
            rows={rows}
            candles={mode === "bar"}
            theme={theme}
            intraday={intraday}
          />
        </>
      ) : (
        <div className="no-quotes">
          {latest && (
            <div>
              <div className="market-value">
                <b>{fmt(latest.last, 4)} ₽</b>
                <span className="delta flat">
                  {latest.mode === "stale"
                    ? "Устарела"
                    : latest.mode === "delayed"
                      ? "С задержкой"
                      : "Котировка"}
                </span>
              </div>
              <small>
                {latest.source} · {clockText(latest.asof)}
              </small>
            </div>
          )}
          {delayed.length > 1 && (
            <>
              <Trace rows={delayed} candles={false} theme={theme} intraday />
              <small className="samples-info">
                Снимки с задержкой · {delayed.length} за день · между точками
                могут быть перерывы
              </small>
            </>
          )}
          <div className="waiting">
            <Radio size={21} />
            <div>
              <b>
                {lost
                  ? "Переподключение к FinAgent"
                  : feed?.connected
                    ? "Ожидание сделок " + ticker
                    : "Подключите поток сделок"}
              </b>
              <p>
                {lost
                  ? "Связь с терминалом потеряна. Повторяем подключение."
                  : feed?.connected
                    ? "График появится после первой свежей сделки на Мосбирже."
                    : "Настройте БКС один раз. При следующих запусках FinAgent подключится автоматически."}
              </p>
              {!feed?.connected && !lost && (
                <details className="setup-help">
                  <summary>Как подключить котировки</summary>
                  <p>
                    В веб-кабинете БКС откройте «Профиль» → «Счета и тарифы» →
                    нужный счёт → «Токены API». Выпустите токен «Только для
                    чтения».
                  </p>
                  <p>
                    Откройте «Котировки-онлайн.command» на Mac, Quotes.cmd в
                    Windows или Quotes.command в Linux. Введите токен в
                    локальном окне и разрешите доступ к зашифрованному файлу.
                    Для Алора доступен ручной режим.
                  </p>
                  <div className="tools wrap">
                    <a
                      href="https://trade-api.bcs.ru/"
                      rel="noreferrer"
                      target="_blank"
                    >
                      Инструкция БКС ↗
                    </a>
                    <a
                      href="https://github.com/ilyaero1911/finagent/blob/main/docs/desktop.md"
                      rel="noreferrer"
                      target="_blank"
                    >
                      Настройка FinAgent ↗
                    </a>
                  </div>
                </details>
              )}
            </div>
          </div>
        </div>
      )}
      <div className="between chart-foot">
        {intraday ? (
          <span>
            {fresh
              ? (zoomLevel === "ticks"
                  ? "Цены · до сервера "
                  : "1 мин · до сервера ") +
                fmt(tape!.tick.lag_ms ?? 0, 0) +
                " мс"
              : tape
                ? "Нет свежих сделок"
                : "MOEX · TQBR"}
          </span>
        ) : (
          <span>
            <Archive size={14} />
            Архив MOEX · {date(last![0])}
          </span>
        )}
        <button className="linklike" onClick={onMarket}>
          Котировки <ArrowUpRight size={15} />
        </button>
      </div>
    </>
  );
  return (
    <article className={"card market" + (intraday ? " intraday" : "")}>
      {content(false)}
      {big && (
        <Modal wide title="Динамика акций" onClose={() => expand(false)}>
          {content(true)}
        </Modal>
      )}
    </article>
  );
}
function useMemoRows(data: Candle[] | undefined, months: string) {
  return useMemo(() => {
    if (!data?.length) return [];
    if (months === "0") return data;
    const from = periodFrom(data.at(-1)![0], Number(months));
    return data.filter((r) => r[0] >= from);
  }, [data, months]);
}
