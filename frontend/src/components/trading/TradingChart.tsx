import { useEffect, useLayoutEffect, useRef, useState, useCallback } from 'react';
import { 
  createChart, 
  type IChartApi, 
  type CandlestickData, 
  type HistogramData,
  type Time
} from 'lightweight-charts';
import { marketService, type KlineInterval } from '../../services/marketService';
import { debounce } from 'lodash';
import { formatErrorForDisplay } from '../../utils/errorHandler';
import { 
  calculateSMA, 
  getKlineLimitByInterval, 
  calculatePricePrecision
} from '../../utils/chartHelpers';
import { CHART_COLORS } from '../../constants/trading';

/**
 * MA 指标数据接口
 */
export interface MAData {
  ma5: number | null;
  ma10: number | null;
  ma20: number | null;
}

/**
 * TradingChart 组件属性接口
 */
interface TradingChartProps {
  /** 交易对符号（如 "BTC/AXI"） */
  symbol: string;
  /** K 线时间间隔（如 "1m", "15m", "1h", "4h", "1d", "1w"） */
  interval: string;
  /** 实时价格（从父组件传入，避免重复 SSE 连接） */
  currentPrice?: string | null;
  /** 时间间隔变化回调（可选） */
  onIntervalChange?: (interval: string) => void;
  /** Ticker 数据更新回调（可选） */
  onTickerUpdate?: (tickerData: any) => void;
  /** MA 数据更新回调（可选） */
  onMAUpdate?: (maData: MAData) => void;
  /** 价格精度（可选） */
  pricePrecision?: number;
}



/**
 * 交易图表组件
 * 
 * 使用 TradingView Lightweight Charts 渲染专业 K 线图表，
 * 支持实时数据更新、移动平均线指标和响应式布局。
 * 
 * @param props - 组件属性
 */
export default function TradingChart({ symbol, interval, currentPrice, onIntervalChange, onTickerUpdate, onMAUpdate, pricePrecision }: TradingChartProps) {
  // DOM 引用
  const chartContainerRef = useRef<HTMLDivElement>(null);
  
  // 图表实例引用
  const chartRef = useRef<IChartApi | null>(null);
  const candlestickSeriesRef = useRef<any>(null); // 蜡烛图系列
  const volumeSeriesRef = useRef<any>(null); // 成交量系列
  const ma5SeriesRef = useRef<any>(null); // MA5 移动平均线
  const ma10SeriesRef = useRef<any>(null); // MA10 移动平均线
  const ma20SeriesRef = useRef<any>(null); // MA20 移动平均线
  
  // 状态管理
  const [isChartReady, setIsChartReady] = useState(false); // 图表是否已初始化
  const [isLoading, setIsLoading] = useState(true); // K 线数据是否正在加载
  const [error, setError] = useState<string | null>(null);
  
  // 存储所有 K 线数据，用于实时更新
  const allKlineDataRef = useRef<CandlestickData<Time>[]>([]);

  /**
   * 计算当前 MA 值
   * 从 K 线数据中提取最新的 MA 值
   */
  const calculateCurrentMA = useCallback((data: CandlestickData<Time>[]): MAData => {
    const result: MAData = {
      ma5: null,
      ma10: null,
      ma20: null,
    };

    if (data.length >= 5) {
      const ma5Data = calculateSMA(data, 5);
      if (ma5Data.length > 0) {
        result.ma5 = ma5Data[ma5Data.length - 1].value;
      }
    }

    if (data.length >= 10) {
      const ma10Data = calculateSMA(data, 10);
      if (ma10Data.length > 0) {
        result.ma10 = ma10Data[ma10Data.length - 1].value;
      }
    }

    if (data.length >= 20) {
      const ma20Data = calculateSMA(data, 20);
      if (ma20Data.length > 0) {
        result.ma20 = ma20Data[ma20Data.length - 1].value;
      }
    }

    return result;
  }, []);

  // 将价格数据传递给父组件
  useEffect(() => {
    if (currentPrice && onTickerUpdate) {
      // 转换为 ticker 格式
      const tickerData = {
        lastPrice: parseFloat(currentPrice),
        priceChangePercent: 0, // 需要从其他来源获取
        highPrice: 0,
        lowPrice: 0,
        volume: 0,
        quoteVolume: 0,
      };
      onTickerUpdate(tickerData);
    }
  }, [currentPrice, onTickerUpdate]);

  // 响应式布局处理函数引用
  const handleResizeRef = useRef<ReturnType<typeof debounce> | null>(null);

  /**
   * 初始化图表
   * 创建图表实例、蜡烛图系列、成交量系列和移动平均线系列
   * 使用 useLayoutEffect 确保在 DOM 渲染后同步执行
   */
  useLayoutEffect(() => {
    if (!chartContainerRef.current) {
      return;
    }

    // 如果图表已存在，不重复创建
    if (chartRef.current) {
      return;
    }

    console.log('初始化图表...');

    // 创建图表实例
    const chart = createChart(chartContainerRef.current, {
      layout: {
        background: { color: CHART_COLORS.backgroundColor },
        textColor: CHART_COLORS.textColor,
      },
      grid: {
        vertLines: { color: CHART_COLORS.gridColor },
        horzLines: { color: CHART_COLORS.gridColor },
      },
      crosshair: {
        mode: 1, // Normal crosshair mode
        vertLine: {
          width: 1,
          color: CHART_COLORS.crosshairColor,
          style: 2, // Dashed
        },
        horzLine: {
          width: 1,
          color: CHART_COLORS.crosshairColor,
          style: 2, // Dashed
        },
      },
      rightPriceScale: {
        borderColor: CHART_COLORS.borderColor,
      },
      timeScale: {
        borderColor: CHART_COLORS.borderColor,
        timeVisible: true,
        secondsVisible: false,
      },
      handleScroll: {
        mouseWheel: true,
        pressedMouseMove: true,
        horzTouchDrag: true,
        vertTouchDrag: true,
      },
      handleScale: {
        axisPressedMouseMove: true,
        mouseWheel: true,
        pinch: true,
      },
    });

    // 创建蜡烛图系列
    const candlestickSeries = chart.addCandlestickSeries({
      upColor: CHART_COLORS.upColor,
      downColor: CHART_COLORS.downColor,
      borderUpColor: CHART_COLORS.upColor,
      borderDownColor: CHART_COLORS.downColor,
      wickUpColor: CHART_COLORS.upColor,
      wickDownColor: CHART_COLORS.downColor,
    });

    // 创建成交量柱状图系列
    const volumeSeries = chart.addHistogramSeries({
      color: '#475569',
      priceFormat: {
        type: 'volume',
      },
      priceScaleId: 'volume',
      priceLineVisible: false,
      lastValueVisible: false,
    });

    // 配置成交量价格刻度
    chart.priceScale('volume').applyOptions({
      scaleMargins: {
        top: 0.8,
        bottom: 0,
      },
    });

    // 创建移动平均线系列（不显示标题）
    const ma5Series = chart.addLineSeries({
      color: CHART_COLORS.ma5Color,
      lineWidth: 1,
      priceLineVisible: false,
      lastValueVisible: false,
    });

    const ma10Series = chart.addLineSeries({
      color: CHART_COLORS.ma10Color,
      lineWidth: 1,
      priceLineVisible: false,
      lastValueVisible: false,
    });

    const ma20Series = chart.addLineSeries({
      color: CHART_COLORS.ma20Color,
      lineWidth: 1,
      priceLineVisible: false,
      lastValueVisible: false,
    });

    chartRef.current = chart;
    candlestickSeriesRef.current = candlestickSeries;
    volumeSeriesRef.current = volumeSeries;
    ma5SeriesRef.current = ma5Series;
    ma10SeriesRef.current = ma10Series;
    ma20SeriesRef.current = ma20Series;

    // 响应式布局（使用防抖优化）
    const handleResize = debounce(() => {
      if (chartContainerRef.current && chartRef.current) {
        try {
          const { width, height } = chartContainerRef.current.getBoundingClientRect();
          if (width > 0 && height > 0) {
            chartRef.current.applyOptions({ width, height });
          }
        } catch (err) {
          console.error('调整图表尺寸时出错:', err);
        }
      }
    }, 200);

    handleResizeRef.current = handleResize;

    window.addEventListener('resize', handleResize);
    handleResize();

    // 标记图表已准备好
    setIsChartReady(true);
    console.log('图表初始化完成');

    // 组件卸载时的清理逻辑
    return () => {
      // 延迟清理，避免 React Strict Mode 导致的立即销毁问题
      setTimeout(() => {
        // 只有在图表确实不再需要时才清理
        if (!chartContainerRef.current) {
          console.log('清理图表资源...');
          
          // 移除事件监听器
          if (handleResizeRef.current) {
            window.removeEventListener('resize', handleResizeRef.current);
            handleResizeRef.current.cancel();
            handleResizeRef.current = null;
          }
          
          // 清理图表实例
          if (chartRef.current) {
            try {
              chartRef.current.remove();
            } catch (err) {
              console.error('销毁图表时出错:', err);
            } finally {
              chartRef.current = null;
            }
          }
          
          // 清理系列引用
          candlestickSeriesRef.current = null;
          volumeSeriesRef.current = null;
          ma5SeriesRef.current = null;
          ma10SeriesRef.current = null;
          ma20SeriesRef.current = null;
          
          // 清理数据引用
          allKlineDataRef.current = [];
          
          console.log('图表资源清理完成');
          setIsChartReady(false);
        }
      }, 100);
    };
  }, []); // 只在组件挂载时初始化一次

  // 加载历史 K 线数据
  useEffect(() => {
    // 等待图表初始化完成
    if (!isChartReady || !candlestickSeriesRef.current || !volumeSeriesRef.current) {
      return;
    }

    // 防止空 symbol 导致无效请求
    if (!symbol || symbol.trim() === '') {
      console.warn('Symbol 为空，跳过加载 K 线数据');
      return;
    }

    let isCancelled = false;

    const loadKlineData = async () => {
      setIsLoading(true);
      setError(null);

      try {
        // 根据时间周期获取建议的数据量
        const limit = getKlineLimitByInterval(interval);

        // 获取 K 线数据（使用后端 API）
        const klines = await marketService.getChartKlines(symbol, interval as KlineInterval, limit);

        // 如果组件已卸载或 symbol 已变化，不更新状态
        if (isCancelled) {
          return;
        }

        if (klines.length === 0) {
          throw new Error('未获取到 K 线数据');
        }

        // K 线数据已经是图表格式
        const candlestickData: CandlestickData<Time>[] = klines.map(k => ({
          time: k.time as Time,
          open: k.open,
          high: k.high,
          low: k.low,
          close: k.close,
        }));

        const volumeData: HistogramData<Time>[] = klines.map(k => ({
          time: k.time as Time,
          value: k.volume,
          color: k.close >= k.open ? CHART_COLORS.volumeUpColor : CHART_COLORS.volumeDownColor,
        }));

        // 保存到 ref 供实时更新使用
        allKlineDataRef.current = [...candlestickData];

        // 使用交易对的精度，如果没有则智能计算
        let precision: number;
        if (pricePrecision !== undefined) {
          precision = pricePrecision;
        } else {
          // 智能计算价格精度（基于所有收盘价）
          const prices = candlestickData.map(d => d.close);
          precision = calculatePricePrecision(prices);
        }

        // 设置蜡烛图价格格式
        candlestickSeriesRef.current?.applyOptions({
          priceFormat: {
            type: 'price',
            precision: precision,
            minMove: Math.pow(10, -precision),
          },
        });

        // 设置数据到图表
        candlestickSeriesRef.current?.setData(candlestickData);
        volumeSeriesRef.current?.setData(volumeData);

        // 计算并设置移动平均线
        if (candlestickData.length >= 5) {
          const ma5Data = calculateSMA(candlestickData, 5);
          ma5SeriesRef.current?.setData(ma5Data);
        }

        if (candlestickData.length >= 10) {
          const ma10Data = calculateSMA(candlestickData, 10);
          ma10SeriesRef.current?.setData(ma10Data);
        }

        if (candlestickData.length >= 20) {
          const ma20Data = calculateSMA(candlestickData, 20);
          ma20SeriesRef.current?.setData(ma20Data);
        }

        // 自动调整可见范围
        chartRef.current?.timeScale().fitContent();

        // 计算并传递 MA 数据给父组件
        if (onMAUpdate) {
          const maData = calculateCurrentMA(candlestickData);
          onMAUpdate(maData);
        }

        setIsLoading(false);
      } catch (err) {
        if (!isCancelled) {
          console.error('加载 K 线数据失败:', err);
          const errorMessage = formatErrorForDisplay(err);
          setError(errorMessage);
          setIsLoading(false);
        }
      }
    };

    loadKlineData();

    // 清理函数：取消异步操作
    return () => {
      isCancelled = true;
    };
  }, [isChartReady, symbol, interval]);

  /**
   * 获取时间间隔对应的秒数
   */
  const getIntervalSeconds = useCallback((intervalStr: string): number => {
    const map: Record<string, number> = {
      '1m': 60,
      '5m': 300,
      '15m': 900,
      '1h': 3600,
      '4h': 14400,
      '1d': 86400,
      '1w': 604800,
    };
    return map[intervalStr] || 60;
  }, []);

  // 处理 SSE 实时价格更新（使用防抖优化）
  const updateChartWithPrice = useCallback(
    debounce((price: number, currentInterval: string) => {
      if (!candlestickSeriesRef.current || !volumeSeriesRef.current) {
        return;
      }

      // 验证价格有效性
      if (price <= 0) {
        console.warn('无效的价格:', price);
        return;
      }

      const currentData = allKlineDataRef.current;
      
      // 检查是否有数据（K线数据可能还在加载中）
      if (currentData.length === 0) {
        return;
      }

      const lastCandle = currentData[currentData.length - 1];
      const now = Math.floor(Date.now() / 1000); // 当前时间（秒）
      
      // 根据时间间隔计算周期长度（秒）
      const intervalSeconds = getIntervalSeconds(currentInterval);
      
      // 计算当前时间应该属于哪根 K 线的起始时间
      const currentCandleTime = Math.floor(now / intervalSeconds) * intervalSeconds;
      
      // 判断是否需要创建新 K 线
      if (currentCandleTime > (lastCandle.time as number)) {
        // 需要创建新 K 线
        console.log(`创建新 K 线: time=${currentCandleTime}, price=${price}`);
        
        const newCandle: CandlestickData<Time> = {
          time: currentCandleTime as Time,
          open: price,
          high: price,
          low: price,
          close: price,
        };
        
        // 添加到数据数组
        currentData.push(newCandle);
        candlestickSeriesRef.current.update(newCandle);
        
        // 新 K 线的成交量初始为 0（因为没有真实成交量数据）
        volumeSeriesRef.current.update({
          time: currentCandleTime as Time,
          value: 0,
          color: CHART_COLORS.volumeUpColor,
        });
      } else {
        // 更新现有 K 线
        const updatedCandle: CandlestickData<Time> = {
          time: lastCandle.time,
          open: lastCandle.open,
          high: Math.max(lastCandle.high, price),
          low: Math.min(lastCandle.low, price),
          close: price,
        };

        currentData[currentData.length - 1] = updatedCandle;
        candlestickSeriesRef.current.update(updatedCandle);
        
        // 更新成交量颜色（根据涨跌）
        volumeSeriesRef.current.update({
          time: lastCandle.time,
          value: 0, // 保持成交量不变
          color: price >= updatedCandle.open ? CHART_COLORS.volumeUpColor : CHART_COLORS.volumeDownColor,
        });
      }

      // 重新计算移动平均线
      if (currentData.length >= 5) {
        const ma5Data = calculateSMA(currentData, 5);
        ma5SeriesRef.current?.setData(ma5Data);
      }

      if (currentData.length >= 10) {
        const ma10Data = calculateSMA(currentData, 10);
        ma10SeriesRef.current?.setData(ma10Data);
      }

      if (currentData.length >= 20) {
        const ma20Data = calculateSMA(currentData, 20);
        ma20SeriesRef.current?.setData(ma20Data);
      }

      // 计算并传递 MA 数据给父组件
      if (onMAUpdate) {
        const maData = calculateCurrentMA(currentData);
        onMAUpdate(maData);
      }

      // 自动滚动到最新位置
      chartRef.current?.timeScale().scrollToRealTime();
    }, 100), // 100ms 防抖
    [onMAUpdate, calculateCurrentMA, getIntervalSeconds]
  );

  // 监听实时价格更新（从父组件传入）
  useEffect(() => {
    if (currentPrice) {
      const price = parseFloat(currentPrice);
      if (!isNaN(price)) {
        updateChartWithPrice(price, interval);
      }
    }

    // 清理防抖函数
    return () => {
      updateChartWithPrice.cancel();
    };
  }, [currentPrice, updateChartWithPrice, interval]);

  // 周期选项（仅支持 1m 周期，与后端 K 线混合策略保持一致）
  const intervals = [
    { value: '1m', label: '1m' },
  ];

  return (
    <div className="relative bg-slate-950 rounded-xl border border-slate-800 overflow-hidden">
      {/* 周期选择器 */}
      <div className="absolute top-2 left-2 z-10 flex items-center gap-1 bg-slate-900/80 backdrop-blur-sm rounded-lg p-1">
        {intervals.map((item) => (
          <button
            key={item.value}
            onClick={() => onIntervalChange?.(item.value)}
            className={`px-2.5 py-1 text-xs font-medium rounded transition-colors ${
              interval === item.value
                ? 'bg-slate-700 text-white'
                : 'text-slate-400 hover:text-white hover:bg-slate-800/50'
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      {/* 加载状态覆盖层 */}
      {isLoading && (
        <div className="absolute inset-0 z-20 flex items-center justify-center bg-slate-950/90">
          <div className="text-center">
            <div className="w-12 h-12 border-4 border-slate-700 border-t-indigo-500 rounded-full animate-spin mx-auto mb-3" />
            <p className="text-slate-400 text-sm">加载图表数据...</p>
          </div>
        </div>
      )}

      {/* 错误状态覆盖层 */}
      {error && (
        <div className="absolute inset-0 z-20 flex items-center justify-center bg-slate-950/90">
          <div className="text-center">
            <svg className="w-12 h-12 text-red-500 mx-auto mb-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            <p className="text-red-400 text-sm mb-2">{error}</p>
            <button
              onClick={() => {
                setError(null);
                setIsLoading(true);
              }}
              className="px-4 py-2 bg-slate-800 hover:bg-slate-700 rounded-lg text-sm transition-colors"
            >
              重试
            </button>
          </div>
        </div>
      )}


      
      {/* 图表容器 - 始终渲染 */}
      <div ref={chartContainerRef} className="h-80" />
      
      {/* 成交量图表容器 */}
      <div className="h-20 border-t border-slate-800" />
    </div>
  );
}
