import { useEffect, useRef } from "react";
import * as ec from "echarts/core";
import { LineChart, BarChart } from "echarts/charts";
import { TooltipComponent, GridComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
ec.use([LineChart, BarChart, TooltipComponent, GridComponent, CanvasRenderer]);
export function Chart({
  points,
  unit,
  bar = false,
}: {
  points: [string, number | null][];
  unit: string;
  bar?: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current) return;
    const c = ec.init(ref.current);
    const observer = new ResizeObserver(() => c.resize());
    observer.observe(ref.current);
    return () => {
      observer.disconnect();
      c.dispose();
    };
  }, [!!points.length]);
  useEffect(() => {
    if (!ref.current) return;
    ec.getInstanceByDom(ref.current)?.setOption({
      animation: !matchMedia("(prefers-reduced-motion:reduce)").matches,
      animationDuration: 320,
      tooltip: { trigger: "axis", renderMode: "richText" },
      grid: { left: 48, right: 20, bottom: 30, top: 18 },
      xAxis: {
        type: "category",
        data: points.map((x) => x[0]),
        axisTick: { show: false },
        axisLine: { show: false },
        axisLabel: { color: "#8997ad", hideOverlap: true },
      },
      yAxis: {
        type: "value",
        scale: true,
        splitNumber: 4,
        axisLabel: { color: "#8997ad" },
        splitLine: { lineStyle: { color: "#8997ad30", type: "dashed" } },
      },
      series: [
        {
          name: unit,
          type: bar ? "bar" : "line",
          barMaxWidth: 44,
          data: points.map((x) => x[1]),
          smooth: 0.22,
          showSymbol: points.length < 3,
          itemStyle: { color: "#307aff", borderRadius: 6 },
          areaStyle: {
            color: new ec.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: "#3884ff55" },
              { offset: 1, color: "#3884ff02" },
            ]),
          },
        },
      ],
    });
  }, [points, unit, bar]);
  return points.length ? (
    <div className="chart" ref={ref} />
  ) : (
    <p className="empty">等待设备上报数据</p>
  );
}
