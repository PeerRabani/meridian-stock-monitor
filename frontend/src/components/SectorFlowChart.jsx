import { useEffect, useRef, useState } from 'react';
import {
  createChart,
  HistogramSeries,
  LineSeries,
  ColorType,
  LineStyle,
} from 'lightweight-charts';

function formatAxisFlow(market, val) {
  const abs = Math.abs(val);
  const sign = val < 0 ? '-' : '';
  if (market === 'US') {
    if (abs >= 1e9) return `${sign}$${(abs / 1e9).toFixed(1)}B`;
    if (abs >= 1e6) return `${sign}$${(abs / 1e6).toFixed(0)}M`;
    return `${sign}$${Math.round(abs)}`;
  }
  if (market === 'JP') {
    if (abs >= 1e12) return `${sign}¥${(abs / 1e12).toFixed(1)}T`;
    if (abs >= 1e9) return `${sign}¥${(abs / 1e9).toFixed(0)}B`;
    return `${sign}¥${(abs / 1e6).toFixed(0)}M`;
  }
  const cr = abs / 1e7;
  if (cr >= 1000) return `${sign}₹${(cr / 1000).toFixed(1)}kCr`;
  return `${sign}₹${cr.toFixed(0)}Cr`;
}

export default function SectorFlowChart({ history, market, theme }) {
  const containerRef = useRef(null);
  const [rangeDays, setRangeDays] = useState(30);
  const [mode, setMode] = useState('NET_CUM'); // NET_CUM | IN_OUT

  useEffect(() => {
    const el = containerRef.current;
    if (!el || !history || history.length === 0) return;

    const sliced = history.slice(-rangeDays);
    // Re-baseline cumulative curve to start of selected window so pattern is crystal clear
    const baseOffset = sliced.length > 0 ? sliced[0].cumulative_flow - sliced[0].net_flow : 0;

    const isDark = theme === 'dark';
    const chart = createChart(el, {
      width: el.clientWidth,
      height: 270,
      layout: {
        background: { type: ColorType.Solid, color: isDark ? '#151a21' : '#ffffff' },
        textColor: isDark ? '#a8b2bf' : '#4e5663',
        fontFamily: "'JetBrains Mono', monospace",
        fontSize: 11,
      },
      grid: {
        vertLines: { color: isDark ? '#212832' : '#efede6' },
        horzLines: { color: isDark ? '#212832' : '#efede6' },
      },
      rightPriceScale: {
        borderColor: isDark ? '#28303b' : '#e2dfd7',
        visible: true,
      },
      leftPriceScale: {
        borderColor: isDark ? '#28303b' : '#e2dfd7',
        visible: mode === 'NET_CUM',
      },
      timeScale: {
        borderColor: isDark ? '#28303b' : '#e2dfd7',
        timeVisible: false,
      },
      crosshair: {
        vertLine: { color: isDark ? '#4ea1db' : '#174b73', width: 1, style: LineStyle.Dashed },
        horzLine: { color: isDark ? '#4ea1db' : '#174b73', width: 1, style: LineStyle.Dashed },
      },
    });

    if (mode === 'NET_CUM') {
      const netSeries = chart.addSeries(HistogramSeries, {
        priceScaleId: 'left',
        priceFormat: {
          type: 'custom',
          formatter: (v) => formatAxisFlow(market, v),
        },
      });
      netSeries.setData(
        sliced.map((d) => ({
          time: d.time,
          value: d.net_flow,
          color:
            d.net_flow >= 0
              ? isDark
                ? 'rgba(52, 195, 136, 0.72)'
                : 'rgba(12, 116, 73, 0.72)'
              : isDark
                ? 'rgba(240, 101, 88, 0.72)'
                : 'rgba(190, 51, 37, 0.72)',
        }))
      );

      const cumSeries = chart.addSeries(LineSeries, {
        priceScaleId: 'right',
        color: isDark ? '#4ea1db' : '#174b73',
        lineWidth: 2,
        priceFormat: {
          type: 'custom',
          formatter: (v) => formatAxisFlow(market, v),
        },
      });
      cumSeries.setData(
        sliced.map((d) => ({
          time: d.time,
          value: d.cumulative_flow - baseOffset,
        }))
      );
      cumSeries.createPriceLine({
        price: 0,
        color: isDark ? '#4c5766' : '#9aa3af',
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: false,
        title: 'Neutral',
      });
    } else {
      const inflowSeries = chart.addSeries(LineSeries, {
        priceScaleId: 'right',
        color: isDark ? '#34c388' : '#0c7449',
        lineWidth: 2,
        title: 'Inflow',
        priceFormat: {
          type: 'custom',
          formatter: (v) => formatAxisFlow(market, v),
        },
      });
      inflowSeries.setData(sliced.map((d) => ({ time: d.time, value: d.inflow })));

      const outflowSeries = chart.addSeries(LineSeries, {
        priceScaleId: 'right',
        color: isDark ? '#f06558' : '#be3325',
        lineWidth: 2,
        title: 'Outflow',
        priceFormat: {
          type: 'custom',
          formatter: (v) => formatAxisFlow(market, v),
        },
      });
      outflowSeries.setData(sliced.map((d) => ({ time: d.time, value: d.outflow })));
    }

    chart.timeScale().fitContent();

    const observer = new ResizeObserver((entries) => {
      for (const entry of entries) {
        if (entry.contentRect.width > 0) {
          chart.applyOptions({ width: Math.floor(entry.contentRect.width) });
        }
      }
    });
    observer.observe(el);

    return () => {
      observer.disconnect();
      chart.remove();
    };
  }, [history, market, theme, rangeDays, mode]);

  return (
    <div>
      <div className="chart-controls" style={{ justifyContent: 'space-between' }}>
        <div className="filter-group" style={{ width: 'auto' }}>
          <button
            id="btn-flow-mode-net"
            type="button"
            className={`chart-toggle ${mode === 'NET_CUM' ? 'active' : ''}`}
            onClick={() => setMode('NET_CUM')}
          >
            Daily Net + Cumulative Curve
          </button>
          <button
            id="btn-flow-mode-io"
            type="button"
            className={`chart-toggle ${mode === 'IN_OUT' ? 'active' : ''}`}
            onClick={() => setMode('IN_OUT')}
          >
            Inflow vs Outflow Lines
          </button>
        </div>

        <div className="filter-group" style={{ width: 'auto' }}>
          {[15, 30, 60].map((d) => (
            <button
              key={d}
              id={`btn-flow-range-${d}`}
              type="button"
              className={`chart-toggle ${rangeDays === d ? 'active' : ''}`}
              onClick={() => setRangeDays(d)}
            >
              {d}D
            </button>
          ))}
        </div>
      </div>

      <div ref={containerRef} className="chart-mount" aria-label="Sector historical inflow and outflow chart" />
    </div>
  );
}
