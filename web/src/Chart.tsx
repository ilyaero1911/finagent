import { useEffect, useRef } from "react";
import { init, use, graphic } from "echarts/core";
import { BarChart, LineChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import { SVGRenderer } from "echarts/renderers";
use([BarChart, LineChart, GridComponent, TooltipComponent, SVGRenderer]);
export function Chart({
  ticks,
  values,
  theme,
  line = false,
  unit,
}: {
  ticks: string[];
  values: number[];
  theme: string;
  line?: boolean;
  unit: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current) return;
    const chart = init(ref.current, undefined, { renderer: "svg" });
    const styles = getComputedStyle(document.body);
    const ink = styles.color;
    const muted = styles.getPropertyValue("--tblr-secondary-color");
    const border = styles.getPropertyValue("--tblr-border-color");
    const blue = theme === "dark" ? "#4299e1" : "#206bc4";
    const color = theme === "dark" ? "#2fbf9e" : "#0ca678";
    const fmt = (n: number) =>
      n?.toLocaleString("ru-RU", { maximumFractionDigits: 3 });
    chart.setOption({
      animation: false,
      textStyle: { fontFamily: "Inter Variable, sans-serif" },
      grid: { left: 4, right: 12, bottom: 3, top: 26, containLabel: true },
      tooltip: {
        trigger: "axis",
        renderMode: "richText",
        valueFormatter: (v: number) => fmt(v) + " " + unit,
      },
      xAxis: {
        type: "category",
        data: ticks,
        axisTick: { show: false },
        axisLine: { show: false },
        axisLabel: { color: muted, interval: line ? 10 : 0, margin: 12 },
      },
      yAxis: {
        type: "value",
        splitNumber: 4,
        axisLabel: {
          color: muted,
          formatter: (v: number) => (line ? fmt(v) + "%" : fmt(v)),
        },
        splitLine: { lineStyle: { color: border, type: "dashed" } },
      },
      series: [
        line
          ? {
              type: "line",
              symbol: "none",
              data: values,
              lineStyle: { width: 2.4, color },
              areaStyle: {
                color: new graphic.LinearGradient(0, 0, 0, 1, [
                  { offset: 0, color: "rgba(12,166,120,0.04)" },
                  { offset: 1, color: "rgba(12,166,120,0.35)" },
                ]),
              },
            }
          : {
              type: "bar",
              barMaxWidth: 82,
              label: {
                show: true,
                position: "top",
                color: ink,
                fontWeight: 600,
                formatter: ({ value }: { value: number }) => fmt(value),
              },
              data: values.map((value, i) => ({
                value,
                itemStyle: {
                  color: value < 0 ? "#d63939" : blue,
                  opacity: i === values.length - 1 ? 1 : 0.62,
                  borderRadius: [4, 4, 0, 0],
                },
              })),
            },
      ],
    });
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(ref.current);
    return () => {
      observer.disconnect();
      chart.dispose();
    };
  }, [ticks.join(","), values.join(","), theme, line, unit]);
  return (
    <div
      ref={ref}
      style={{ height: 228, width: "100%" }}
      role="img"
      aria-label={ticks
        .map((t, i) => t + " " + values[i] + " " + unit)
        .join(", ")}
    />
  );
}
