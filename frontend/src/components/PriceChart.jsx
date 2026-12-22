import { useEffect, useRef, useState } from 'react';
import {
  createChart,
  CandlestickSeries,
  LineSeries,
  HistogramSeries,
  ColorType,
  LineStyle,
} from 'lightweight-charts';

export default function PriceChart({ candles, tradePlan, theme }) {
  const containerRef = useRef(null);
  const [showEma, setShowEma] = useState(true);
  const [showBb, setShowBb] = useState(false);
  const [showLevels, setShowLevels] = useState(true);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || !candles || candles.length === 0) return;

    const isDark = theme === 'dark';
    const chart = createChart(el, {
      width: el.clientWidth,
      height: 270,
      layout: {
        background: { type: ColorType.Solid, color: isDark ? '#171b21' : '#ffffff' },
        textColor: isDark ? '#a8b2bf' : '#4e5663',
        fontFamily: "'JetBrains Mono', monospace",
        fontSize: 11,
      },
      grid: {
        vertLines: { color: isDark ? '#232a34' : '#efede6' },
        horzLines: { color: isDark ? '#232a34' : '#efede6' },
      },
      rightPriceScale: {
        borderColor: isDark ? '#28303b' : '#e2dfd7',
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

    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: '#0c7449',
      downColor: '#be3325',
      borderVisible: false,
      wickUpColor: '#0c7449',
      wickDownColor: '#be3325',
    });

    candleSeries.setData(
      candles.map((c) => ({
        time: c.time,
        open: c.open,
        high: c.high,
        low: c.low,
        close: c.close,
      }))
    );

    const volSeries = chart.addSeries(HistogramSeries, {
      priceFormat: { type: 'volume' },
      priceScaleId: '',
    });
    volSeries.priceScale().applyOptions({
      scaleMargins: { top: 0.82, bottom: 0 },
    });
    volSeries.setData(
      candles.map((c) => ({
        time: c.time,
        value: c.volume,
        color:
          c.close >= c.open
            ? isDark
              ? 'rgba(52, 195, 136, 0.28)'
              : 'rgba(12, 116, 73, 0.22)'
            : isDark
              ? 'rgba(240, 101, 88, 0.28)'
              : 'rgba(190, 51, 37, 0.22)',
      }))
    );

    if (showEma) {
      const ema20Series = chart.addSeries(LineSeries, {
        color: '#174b73',
        lineWidth: 1.5,
        priceLineVisible: false,
        lastValueVisible: false,
      });
      ema20Series.setData(
        candles.filter((c) => c.ema20 !== null).map((c) => ({ time: c.time, value: c.ema20 }))
      );

      const ema50Series = chart.addSeries(LineSeries, {
        color: '#b56a00',
        lineWidth: 1.5,
        priceLineVisible: false,
        lastValueVisible: false,
      });
      ema50Series.setData(
        candles.filter((c) => c.ema50 !== null).map((c) => ({ time: c.time, value: c.ema50 }))
      );
    }

    if (showBb) {
      const bbUpper = chart.addSeries(LineSeries, {
        color: isDark ? 'rgba(168, 178, 191, 0.45)' : 'rgba(78, 86, 99, 0.35)',
        lineWidth: 1,
        lineStyle: LineStyle.Dotted,
        priceLineVisible: false,
        lastValueVisible: false,
      });
      bbUpper.setData(
        candles.filter((c) => c.bb_upper !== null).map((c) => ({ time: c.time, value: c.bb_upper }))
      );

      const bbLower = chart.addSeries(LineSeries, {
        color: isDark ? 'rgba(168, 178, 191, 0.45)' : 'rgba(78, 86, 99, 0.35)',
        lineWidth: 1,
        lineStyle: LineStyle.Dotted,
        priceLineVisible: false,
        lastValueVisible: false,
      });
      bbLower.setData(
        candles.filter((c) => c.bb_lower !== null).map((c) => ({ time: c.time, value: c.bb_lower }))
      );
    }

    if (showLevels && tradePlan) {
      candleSeries.createPriceLine({
        price: tradePlan.breakout_pivot,
        color: '#174b73',
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: '20D Pivot',
      });
      candleSeries.createPriceLine({
        price: tradePlan.stop_loss,
        color: '#be3325',
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: 'ATR Stop',
      });
      candleSeries.createPriceLine({
        price: tradePlan.target_1,
        color: '#0c7449',
        lineWidth: 1,
        lineStyle: LineStyle.Dotted,
        axisLabelVisible: true,
        title: 'T1 (1.5R)',
      });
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
  }, [candles, tradePlan, theme, showEma, showBb, showLevels]);

  return (
    <div>
      <div className="chart-controls">
        <button
          id="toggle-chart-ema"
          type="button"
          className={`chart-toggle ${showEma ? 'active' : ''}`}
          onClick={() => setShowEma((v) => !v)}
        >
          EMA 20 / 50
        </button>
        <button
          id="toggle-chart-bb"
          type="button"
          className={`chart-toggle ${showBb ? 'active' : ''}`}
          onClick={() => setShowBb((v) => !v)}
        >
          Bollinger (20,2)
        </button>
        <button
          id="toggle-chart-levels"
          type="button"
          className={`chart-toggle ${showLevels ? 'active' : ''}`}
          onClick={() => setShowLevels((v) => !v)}
        >
          Pivot / Stop / T1
        </button>
      </div>
      <div ref={containerRef} className="chart-mount" aria-label="Interactive candlestick price chart" />
    </div>
  );
}
