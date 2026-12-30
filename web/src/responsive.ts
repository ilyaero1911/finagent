import type { ECharts } from "echarts/core";

// Chrome may paginate before a ResizeObserver sees the A4 layout.
// Keep the chart inside the printable width even when printing from a wide display.
export function watchSize(chart: ECharts, configure?: () => void) {
  const node = chart.getDom();
  let printing = false;
  function resize() {
    if (printing || !node.clientWidth) return;
    chart.resize({ width: "auto", height: "auto" });
    configure?.();
  }
  function before() {
    printing = true;
    chart.resize({ width: 684, height: 260, animation: { duration: 0 } });
    chart.getZr().flush();
  }
  function after() {
    printing = false;
    resize();
  }
  const observer = new ResizeObserver(resize);
  observer.observe(node);
  window.addEventListener("beforeprint", before);
  window.addEventListener("afterprint", after);
  return () => {
    window.removeEventListener("beforeprint", before);
    window.removeEventListener("afterprint", after);
    observer.disconnect();
    chart.dispose();
  };
}
