#!/usr/bin/env node
/**
 * TradingView K线数据桥接层 - Node.js 层
 * 通过 stdin/stdout 与 Python 进程通信
 * 协议: JSON Lines (每行一个 JSON 对象)
 */

const TradingView = require('@mathieuc/tradingview');
const readline = require('readline');

// 日志输出到 stderr，避免污染 stdout 的 JSON 通信
function log(level, message, ...args) {
  const timestamp = new Date().toISOString();
  const logLine = `[${timestamp}] [${level}] ${message}`;
  console.error(logLine, ...args);
}

class TradingViewKlinesBridge {
  constructor() {
    this.client = null;
    this.rl = null;
    this.running = false;
  }

  // 发送消息给 Python (stdout)
  static send(message) {
    console.log(JSON.stringify(message));
  }

  // 启动 Bridge
  async start() {
    log('INFO', 'TradingView Klines Bridge 启动中...');

    // 创建 TradingView 客户端
    this.client = new TradingView.Client();

    log('INFO', 'TradingView 客户端已创建');

    // 发送就绪信号
    TradingViewKlinesBridge.send({ type: 'ready', message: 'TradingView Klines Bridge 已就绪' });

    // 设置 stdin 读取
    this.rl = readline.createInterface({
      input: process.stdin,
      output: process.stdout,
      terminal: false,
    });

    // 处理来自 Python 的命令
    this.rl.on('line', (line) => {
      this.handleCommand(line);
    });

    this.rl.on('close', () => {
      log('INFO', 'stdin 已关闭，正在退出...');
      this.shutdown();
    });

    // 处理进程信号
    process.on('SIGINT', () => this.shutdown());
    process.on('SIGTERM', () => this.shutdown());

    this.running = true;
  }

  // 处理命令
  handleCommand(line) {
    try {
      const cmd = JSON.parse(line);
      log('DEBUG', '收到命令:', cmd);

      switch (cmd.action) {
        case 'get_klines':
          this.handleGetKlines(cmd);
          break;
        case 'shutdown':
          this.shutdown();
          break;
        default:
          TradingViewKlinesBridge.send({ type: 'error', message: `未知命令: ${cmd.action}` });
      }
    } catch (err) {
      log('ERROR', '解析命令失败:', err.message);
      TradingViewKlinesBridge.send({ type: 'error', message: `Invalid JSON: ${err.message}` });
    }
  }

  // 处理获取 K 线命令
  async handleGetKlines(cmd) {
    const { symbol, timeframe, range, to, requestId } = cmd;

    log('INFO', `获取 K 线: ${symbol}, 周期: ${timeframe}, 数量: ${range}`);

    // 创建图表会话
    const chart = new this.client.Session.Chart();

    // 设置市场和周期
    const chartConfig = {
      timeframe: timeframe,
    };

    if (range !== undefined) {
      chartConfig.range = range;
    }

    if (to !== undefined && to !== null) {
      chartConfig.to = to;
    }

    chart.setMarket(symbol, chartConfig);

    // 错误处理
    chart.onError((...err) => {
      log('ERROR', `图表错误 ${symbol}:`, ...err);
      TradingViewKlinesBridge.send({
        type: 'error',
        requestId,
        symbol,
        message: err.join(' ')
      });
      chart.delete();
    });

    // 市场信息加载完成
    chart.onSymbolLoaded(() => {
      log('INFO', `市场 "${chart.infos.description}" 加载成功`);
    });

    // K 线数据更新
    chart.onUpdate(() => {
      if (!chart.periods || chart.periods.length === 0) {
        log('WARN', `未获取到 ${symbol} 的数据`);
        TradingViewKlinesBridge.send({
          type: 'klines',
          requestId,
          symbol,
          klines: []
        });
        chart.delete();
        return;
      }

      const periods = chart.periods;
      log('INFO', `获取到 ${periods.length} 根 K 线数据`);

      // 转换为统一格式
      const klines = periods.map(p => ({
        time: p.time,  // Unix 时间戳（秒）
        open: p.open,
        high: p.max,
        low: p.min,
        close: p.close,
        volume: p.volume || 0
      }));

      // 按时间正序排列
      klines.sort((a, b) => a.time - b.time);

      TradingViewKlinesBridge.send({
        type: 'klines',
        requestId,
        symbol,
        klines
      });

      // 完成后关闭图表
      chart.delete();
    });
  }

  // 关闭所有资源
  shutdown() {
    log('INFO', '正在关闭 TradingView Klines Bridge...');

    this.running = false;

    // 关闭会话和客户端
    if (this.client) {
      this.client.end();
    }

    if (this.rl) {
      this.rl.close();
    }

    TradingViewKlinesBridge.send({ type: 'shutdown', message: 'TradingView Klines Bridge 已关闭' });
    process.exit(0);
  }
}

// 启动 Bridge
const bridge = new TradingViewKlinesBridge();
bridge.start().catch(err => {
  console.error('[ERROR]', err);
  process.exit(1);
});
