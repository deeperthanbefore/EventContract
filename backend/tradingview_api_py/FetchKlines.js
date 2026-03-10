const TradingView = require('@mathieuc/tradingview');

/**
 * 获取指定市场指定周期的K线数据Demo
 * 
 * 使用说明:
 * 1. 无需登录即可获取公开市场数据
 * 2. 市场格式: "交易所:交易对" (如: BINANCE:BTCUSDT)
 * 3. 周期格式: 
 *    - 秒: '1S'
 *    - 分钟: '1', '5', '15', '30', '60'
 *    - 小时: '240' (4小时)
 *    - 天: 'D'
 *    - 周: 'W'
 *    - 月: 'M'
 */

// ==================== 配置区域 ====================
const CONFIG = {
  // 市场代码 (交易所:交易对)
  // 常见市场示例:
  // - BINANCE:BTCUSDT (币安比特币/泰达币)
  // - BINANCE:ETHUSDT (币安以太坊/泰达币)
  // - NASDAQ:AAPL (纳斯达克苹果股票)
  // - FX:EURUSD (外汇欧元/美元)
  symbol: 'BINANCE:BTCUSDT',
  
  // 时间周期
  timeframe: '60', // 1小时K线 (可选: '1S', '1', '5', '15', '30', '60', '240', 'D', 'W', 'M')
  
  // 获取K线数量
  range: 100, // 获取最近100根K线
};
// =================================================

console.log('========================================');
console.log('   TradingView K线数据获取工具');
console.log('========================================');
console.log(`市场: ${CONFIG.symbol}`);
console.log(`周期: ${CONFIG.timeframe}`);
console.log(`数量: ${CONFIG.range}`);
console.log('========================================\n');

// 创建客户端 (无需登录)
const client = new TradingView.Client();

// 创建图表会话
const chart = new client.Session.Chart();

// 设置市场和周期
chart.setMarket(CONFIG.symbol, {
  timeframe: CONFIG.timeframe,
  range: CONFIG.range,
});

// 错误处理
chart.onError((...err) => {
  console.error('图表错误:', ...err);
  client.end();
  process.exit(1);
});

// 市场信息加载完成
chart.onSymbolLoaded(() => {
  console.log(`✅ 市场 "${chart.infos.description}" 加载成功!`);
  console.log(`   交易所: ${chart.infos.exchange}`);
  console.log(`   货币: ${chart.infos.currency_id}`);
  console.log(`   类型: ${chart.infos.type}`);
  console.log('----------------------------------------\n');
});

// K线数据更新
chart.onUpdate(() => {
  if (!chart.periods || chart.periods.length === 0) {
    console.log('⏳ 等待数据...');
    return;
  }

  // 获取K线数据
  const periods = chart.periods;
  
  console.log(`📊 获取到 ${periods.length} 根K线数据\n`);
  
  // 打印最新的5根K线
  console.log('最新5根K线:');
  console.log('----------------------------------------');
  console.log('时间                | 开盘       | 最高       | 最低       | 收盘       | 成交量');
  console.log('----------------------------------------');
  
  periods.slice(0, 5).forEach((k) => {
    const date = new Date(k.time * 1000);
    const timeStr = date.toLocaleString('zh-CN');
    console.log(
      `${timeStr} | ` +
      `${k.open.toFixed(2).padStart(10)} | ` +
      `${k.max.toFixed(2).padStart(10)} | ` +
      `${k.min.toFixed(2).padStart(10)} | ` +
      `${k.close.toFixed(2).padStart(10)} | ` +
      `${k.volume.toFixed(4)}`
    );
  });
  
  console.log('----------------------------------------\n');
  
  // 计算并显示一些统计信息
  const latest = periods[0];
  const prev = periods[1];
  const change = ((latest.close - prev.close) / prev.close * 100).toFixed(2);
  const changeSymbol = change >= 0 ? '📈' : '📉';
  
  console.log('最新价格统计:');
  console.log('----------------------------------------');
  console.log(`最新价: ${latest.close.toFixed(2)} ${chart.infos.currency_id || 'USDT'}`);
  console.log(`涨跌幅: ${changeSymbol} ${change}%`);
  console.log(`最高价: ${latest.max.toFixed(2)}`);
  console.log(`最低价: ${latest.min.toFixed(2)}`);
  console.log(`成交量: ${latest.volume.toFixed(4)}`);
  console.log('----------------------------------------\n');
  
  // 完成任务，关闭连接
  console.log('✅ 数据获取完成，关闭连接...');
  chart.delete();
  client.end();
});

// 处理程序退出
process.on('SIGINT', () => {
  console.log('\n\n⚠️ 程序被中断，正在关闭连接...');
  client.end();
  process.exit(0);
});
