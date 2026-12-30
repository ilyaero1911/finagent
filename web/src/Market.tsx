import { watchSize } from "./responsive";
import { useMemo, useEffect, useRef, useState, ReactNode } from "react";
import { init, use, graphic } from "echarts/core";
import { CandlestickChart, LineChart } from "echarts/charts";
import {
  GridComponent,
  TooltipComponent,
  MarkPointComponent,
} from "echarts/components";
import { SVGRenderer } from "echarts/renderers";
import {
  ChartCandlestick,
  ChartSpline,
  Maximize2,
  Archive,
  ArrowUpRight,
} from "lucide-react";
import { Delta, fmt, Modal, Segments } from "./ui";
use([
  CandlestickChart,
  LineChart,
  GridComponent,
  TooltipComponent,
  MarkPointComponent,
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
  theme,
  candles,
}: {
  rows: Candle[];
  theme: string;
  candles: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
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
      const count = node.clientWidth < 480 ? 4 : 7;
      const interval = Math.max(1, Math.ceil((rows.length - 1) / (count - 1)));
      chart.setOption({
        animation: !matchMedia("(prefers-reduced-motion: reduce)").matches,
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
              date(d) +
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
          boundaryGap: candles,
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
              (rows.length > 300 ? long : short)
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
                smooth: 0.16,
                showSymbol: false,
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
    configure();
    return watchSize(chart, configure);
  }, [theme, candles, rows]);
  return (
    <div
      ref={ref}
      className="trace"
      role="img"
      aria-label={
        (candles ? "Свечи" : "Цены закрытия") +
        " с " +
        date(rows[0][0]) +
        " по " +
        date(rows.at(-1)![0])
      }
    />
  );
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
  const rows = useMemoRows(data, months);
  if (!data)
    return (
      <article className="card center">
        <span
          className="spinner-border"
          role="status"
          aria-label="Загружаем график"
        />
      </article>
    );
  if (!data.length) return <>{fallback}</>;
  if (rows.length < 2)
    return (
      <article className="card">
        <h2>Динамика акций</h2>
        <p>За этот период недостаточно торговых сессий.</p>
        <button className="btn" onClick={() => period("0")}>
          Весь архив
        </button>
      </article>
    );
  const last = rows.at(-1)!;
  const delta = (last[2] / rows[0][2] - 1) * 100;
  const content = (wide: boolean) => (
    <>
      <div className="between">
        <h2>
          {wide ? ticker : "Динамика акций"}{" "}
          <span className="symbol">{wide ? "MOEX" : ticker}</span>
        </h2>
        <div className="tools">
          <Segments
            label="Вид графика"
            items={[
              ["curve", <ChartSpline aria-label="Линия" size={18} />],
              ["bar", <ChartCandlestick aria-label="Свечи" size={18} />],
            ]}
            value={mode}
            change={change}
          />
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
      <div className="between timeline">
        <div
          className="market-value"
          title={
            "Цена закрытия и изменение с " +
            date(rows[0][0]) +
            " по " +
            date(last[0])
          }
        >
          <b>{fmt(last[2], 4)} ₽</b>
          <Delta value={delta} />
        </div>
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
      </div>
      <Trace rows={rows} candles={mode === "bar"} theme={theme} />
      <div className="between chart-foot">
        <span>
          <Archive size={14} />
          Архив MOEX · {date(last[0])}
        </span>
        <button className="linklike" onClick={onMarket}>
          Котировки <ArrowUpRight size={15} />
        </button>
      </div>
    </>
  );
  return (
    <article className="card market">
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
