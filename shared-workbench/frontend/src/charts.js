import { BarChart, LineChart, RadarChart } from 'echarts/charts';
import { GridComponent, LegendComponent, RadarComponent, TooltipComponent } from 'echarts/components';
import { init, use } from 'echarts/core';
import { CanvasRenderer } from 'echarts/renderers';

use([BarChart, LineChart, RadarChart, GridComponent, LegendComponent, RadarComponent, TooltipComponent, CanvasRenderer]);

const LIGHT_DEFAULTS = {
  accent: '#1b3a5c',
  series: ['#1b3a5c', '#b4532a', '#146b5c', '#8e6a22'],
  extraSeries: ['#5e4fa2', '#9b4861', '#38769c', '#54697d'],
  inkPrimary: '#11161d',
  inkSecondary: '#4e5968',
  borderHairline: '#e2e6ec',
  borderStrong: '#c9d1dc',
  bgSurface: '#ffffff',
  fontSans: '"Inter", "Noto Sans SC", "Noto Sans CJK SC", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", system-ui, -apple-system, sans-serif',
};

const DARK_DEFAULTS = {
  accent: '#7ab3e6',
  series: ['#7ab3e6', '#e9996e', '#5bd4bc', '#dfba6c'],
  extraSeries: ['#a89ceb', '#e08ba5', '#76b9de', '#8fa6bc'],
  inkPrimary: '#f0f3f7',
  inkSecondary: '#9ca7b6',
  borderHairline: '#26303d',
  borderStrong: '#394657',
  bgSurface: '#141920',
  fontSans: '"Inter", "Noto Sans SC", "Noto Sans CJK SC", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", system-ui, -apple-system, sans-serif',
};

function readTokens(element, dark) {
  const domDark = typeof document !== 'undefined' && document.documentElement?.dataset?.theme === 'dark';
  const isDark = typeof dark === 'boolean' ? dark : domDark;
  const defaults = isDark ? DARK_DEFAULTS : LIGHT_DEFAULTS;
  const canReadDom = typeof window !== 'undefined'
    && typeof window.getComputedStyle === 'function'
    && (dark === undefined || domDark === isDark);

  const primaryStyle = canReadDom
    ? window.getComputedStyle(element?.isConnected ? element : document.body)
    : null;
  const rootStyle = canReadDom ? window.getComputedStyle(document.documentElement) : null;

  const pick = (name, fallback) => {
    const val = primaryStyle?.getPropertyValue(name)?.trim()
      || rootStyle?.getPropertyValue(name)?.trim();
    return val || fallback;
  };

  const accent = pick('--accent', defaults.accent);
  const series = [
    pick('--series-1', accent || defaults.series[0]),
    pick('--series-2', defaults.series[1]),
    pick('--series-3', defaults.series[2]),
    pick('--series-4', defaults.series[3]),
    ...defaults.extraSeries,
  ];

  return {
    isDark,
    palette: series,
    inkPrimary: pick('--ink-primary', defaults.inkPrimary),
    inkSecondary: pick('--ink-secondary', defaults.inkSecondary),
    borderHairline: pick('--border-hairline', defaults.borderHairline),
    borderStrong: pick('--border-strong', defaults.borderStrong),
    bgSurface: pick('--bg-surface', defaults.bgSurface),
    fontSans: pick('--font-sans', defaults.fontSans),
  };
}

export function mountChart(element, chart, dark) {
  if (!element || !chart) return () => {};

  const surface = init(element);
  const tokens = readTokens(element, dark);
  const reducedMotion = typeof window !== 'undefined' && typeof window.matchMedia === 'function'
    ? window.matchMedia('(prefers-reduced-motion: reduce)').matches
    : false;

  const formatScalar = (val) => {
    if (val == null || val === '' || !Number.isFinite(Number(val))) return '--';
    const num = Number(val);
    const text = Number.isInteger(num) ? String(num) : String(Number(num.toFixed(4)));
    if (!chart.unit) return text;
    return chart.unit === '%' ? `${text}%` : `${text} ${chart.unit}`;
  };

  const formatValue = (value) => (
    Array.isArray(value) ? value.map(formatScalar).join(' / ') : formatScalar(value)
  );

  const baseTooltip = {
    renderMode: 'richText',
    confine: true,
    backgroundColor: tokens.bgSurface,
    borderColor: tokens.borderHairline,
    borderWidth: 1,
    padding: [8, 12],
    textStyle: {
      color: tokens.inkPrimary,
      fontSize: 13,
      fontFamily: tokens.fontSans,
    },
    valueFormatter: formatValue,
  };

  const base = {
    backgroundColor: 'transparent',
    color: tokens.palette,
    animation: !reducedMotion,
    animationDuration: reducedMotion ? 0 : 280,
    animationEasing: 'cubicOut',
    textStyle: {
      color: tokens.inkSecondary,
      fontFamily: tokens.fontSans,
      fontSize: 13,
    },
    legend: {
      bottom: 2,
      itemGap: 16,
      itemWidth: 12,
      itemHeight: 7,
      icon: 'roundRect',
      textStyle: {
        color: tokens.inkSecondary,
        fontSize: 13,
        fontFamily: tokens.fontSans,
      },
    },
    tooltip: baseTooltip,
  };

  if (chart.kind === 'radar') {
    const narrow = (element.clientWidth || 600) < 460;
    surface.setOption({
      ...base,
      tooltip: { ...baseTooltip, trigger: 'item' },
      radar: {
        shape: 'polygon',
        center: ['50%', narrow ? '43%' : '45%'],
        radius: narrow ? '45%' : '55%',
        splitNumber: 4,
        axisNameGap: narrow ? 8 : 10,
        indicator: chart.axes.map((axis) => ({ name: axis.label, max: axis.maximum })),
        axisName: {
          color: tokens.inkSecondary,
          fontSize: 13,
          fontFamily: tokens.fontSans,
          lineHeight: 17,
        },
        axisLine: { lineStyle: { color: tokens.borderHairline, width: 1 } },
        splitLine: { lineStyle: { color: tokens.borderHairline, width: 1 } },
        splitArea: { show: false },
      },
      series: [{
        type: 'radar',
        symbol: 'circle',
        symbolSize: 5,
        lineStyle: { width: 2 },
        emphasis: {
          lineStyle: { width: 2.5 },
          areaStyle: { opacity: 0.22 },
        },
        data: chart.series.map(({ name, values }) => ({
          name,
          value: values,
          areaStyle: { opacity: 0.12 },
        })),
      }],
    });
  } else {
    const xs = chart.axes.map((axis) => axis.label);
    const isBar = chart.kind === 'bar';
    surface.setOption({
      ...base,
      grid: {
        top: 20,
        left: 16,
        right: isBar ? 16 : 20,
        bottom: 46,
        outerBoundsMode: 'same',
        outerBoundsContain: 'axisLabel',
      },
      tooltip: {
        ...baseTooltip,
        trigger: 'axis',
        axisPointer: isBar
          ? {
              type: 'shadow',
              shadowStyle: {
                color: tokens.isDark ? 'rgba(255, 255, 255, 0.04)' : 'rgba(17, 22, 29, 0.035)',
              },
            }
          : {
              type: 'line',
              lineStyle: { color: tokens.borderStrong, width: 1, type: 'solid' },
            },
      },
      xAxis: {
        type: 'category',
        data: xs,
        boundaryGap: isBar,
        axisTick: { show: false },
        axisLine: { lineStyle: { color: tokens.borderHairline } },
        axisLabel: {
          color: tokens.inkSecondary,
          fontSize: 13,
          fontFamily: tokens.fontSans,
          hideOverlap: true,
          margin: 10,
        },
      },
      yAxis: {
        type: 'value',
        scale: chart.tightValueAxis === true,
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: {
          color: tokens.inkSecondary,
          fontSize: 13,
          fontFamily: tokens.fontSans,
          margin: 10,
        },
        splitLine: {
          lineStyle: { color: tokens.borderHairline, type: 'solid', width: 1 },
        },
      },
      series: chart.series.map(({ name, values }) => (
        isBar
          ? {
              type: 'bar',
              name,
              data: values,
              barMaxWidth: 32,
              barGap: '24%',
              itemStyle: { borderRadius: [4, 4, 0, 0] },
              emphasis: { focus: 'series' },
            }
          : {
              type: 'line',
              name,
              data: values,
              smooth: false,
              showSymbol: xs.length <= 14,
              symbol: 'circle',
              symbolSize: 5,
              lineStyle: { width: 2 },
              emphasis: { focus: 'series', scale: true },
            }
      )),
    });
  }

  const observer = typeof ResizeObserver === 'function'
    ? new ResizeObserver(() => {
        if (!surface.isDisposed()) surface.resize();
      })
    : null;
  observer?.observe(element);

  let disposed = false;
  return () => {
    if (disposed) return;
    disposed = true;
    observer?.disconnect();
    if (!surface.isDisposed()) surface.dispose();
  };
}
