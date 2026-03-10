#!/usr/bin/env node
/**
 * TradingView Bridge - Node.js 层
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

class TradingViewBridge {
  constructor() {
    this.client = null;
    this.quoteSession = null;
    this.markets = new Map(); // symbol -> Market
    this.subscriptions = new Map(); // symbol -> { onData, onLoaded, onError }
    this.rl = null;
  }

  // 发送消息给 Python (stdout)
  static send(message) {
    console.log(JSON.stringify(message));
  }

  // 启动 Bridge
  async start() {
    log('INFO', 'TradingView Bridge 启动中...');

    // 创建 TradingView 客户端
    this.client = new TradingView.Client();
    this.quoteSession = new this.client.Session.Quote({ fields: 'all' });

    log('INFO', 'TradingView 客户端已创建');

    // 发送就绪信号
    TradingViewBridge.send({ type: 'ready', message: 'TradingView Bridge 已就绪' });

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
  }

  // 处理命令
  handleCommand(line) {
    try {
      const cmd = JSON.parse(line);
      log('DEBUG', '收到命令:', cmd);

      switch (cmd.action) {
        case 'subscribe':
          this.handleSubscribe(cmd);
          break;
        case 'unsubscribe':
          // this.handleUnsubscribe(cmd);
          break;
        case 'ping':
          TradingViewBridge.send({ type: 'pong', id: cmd.id });
          break;
        case 'shutdown':
          this.shutdown();
          break;
        default:
          TradingViewBridge.send({ type: 'error', message: `未知命令: ${cmd.action}` });
      }
    } catch (err) {
      log('ERROR', '解析命令失败:', err.message);
      TradingViewBridge.send({ type: 'error', message: `Invalid JSON: ${err.message}` });
    }
  }

  // 处理订阅
  handleSubscribe(cmd) {
    const { symbol, name = symbol, requestId } = cmd;

    if (this.markets.has(symbol)) {
      TradingViewBridge.send({
        type: 'subscribed',
        symbol,
        requestId,
        message: `已订阅: ${symbol}`,
      });
      return;
    }

    try {
      const market = new this.quoteSession.Market(symbol);

      market.onLoaded(() => {
        log('INFO', `[成功] ${name}(${symbol}) 已订阅`);
        TradingViewBridge.send({
          type: 'loaded',
          symbol,
          name,
          message: `${name}(${symbol}) 已订阅`,
        });
      });

      market.onData((data) => {
        // 发送行情数据给 Python
        TradingViewBridge.send({
          type: 'quote',
          symbol,
          name,
          data: this.formatQuoteData(data),
        });
      });

      market.onError((...err) => {
        log('ERROR', `[错误] ${name}(${symbol}):`, ...err);
        TradingViewBridge.send({
          type: 'error',
          symbol,
          name,
          message: err.join(' '),
        });
      });

      this.markets.set(symbol, market);

      TradingViewBridge.send({
        type: 'subscribed',
        symbol,
        name,
        requestId,
        message: `订阅请求已发送: ${symbol}`,
      });
    } catch (err) {
      log('ERROR', `订阅失败 ${symbol}:`, err.message);
      TradingViewBridge.send({
        type: 'error',
        symbol,
        requestId,
        message: `订阅失败: ${err.message}`,
      });
    }
  }

  // 处理取消订阅，无法重新订阅
  handleUnsubscribe(cmd) {
    const { symbol, requestId } = cmd;
    const market = this.markets.get(symbol);

    if (market) {
      market.close();
      this.markets.delete(symbol);
      log('INFO', `[取消订阅] ${symbol}`);
      TradingViewBridge.send({
        type: 'unsubscribed',
        symbol,
        requestId,
        message: `已取消订阅: ${symbol}`,
      });
    } else {
      TradingViewBridge.send({
        type: 'error',
        symbol,
        requestId,
        message: `未找到订阅: ${symbol}`,
      });
    }
  }

  // 格式化行情数据
  formatQuoteData(data) {
    if (!data) return null;

    return {
      lp: data.lp, // 最新价
      lp_time: data.lp_time, // 时间戳
      currency_code: data.currency_code, // 货币代码
      high_price: data.high_price, // 最高价
      low_price: data.low_price, // 最低价
      open_price: data.open_price, // 开盘价
      prev_close_price: data.prev_close_price, // 昨收
      volume: data.volume, // 成交量
      change: data.change, // 涨跌额
      change_percent: data.change_percent, // 涨跌幅
      bid: data.bid, // 买一
      ask: data.ask, // 卖一
      bid_size: data.bid_size, // 买量
      ask_size: data.ask_size, // 卖量
      // 原始数据保留
      raw: data,
    };
  }

  // 关闭所有资源
  shutdown() {
    log('INFO', '正在关闭 TradingView Bridge...');

    // 关闭所有市场订阅
    for (const [symbol, market] of this.markets) {
      log('DEBUG', `关闭市场订阅: ${symbol}`);
      market.close();
    }
    this.markets.clear();

    // 关闭会话和客户端
    if (this.quoteSession) {
      this.quoteSession.delete();
    }
    if (this.client) {
      this.client.end();
    }

    if (this.rl) {
      this.rl.close();
    }

    TradingViewBridge.send({ type: 'shutdown', message: 'TradingView Bridge 已关闭' });
    process.exit(0);
  }
}

// 启动 Bridge
const bridge = new TradingViewBridge();
bridge.start();
