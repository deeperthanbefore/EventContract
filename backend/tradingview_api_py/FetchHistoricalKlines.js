const TradingView = require('@mathieuc/tradingview');

/**
 * 获取指定时间范围的K线数据
 * 
 * 使用说明:
 * - 通过 to 参数可以指定获取某个时间点之前的K线
 * - 可以配合 range 参数获取指定数量的历史K线
 */

// ==================== 配置区域 ====================
const CONFIG = {
  // 市场代码
  symbol: 'BINANCE:BTCUSDT',
  
  // 时间周期
  timeframe: 'D', // 日线
  
  // 获取K线数量
  range: 30,
  
  // 指定结束时间 (Unix时间戳，秒)
  // 例如: 1700000000 表示 2023-11-14 22:13:20 UTC
  // 设为 null 则获取最新数据
  to: null,
  
  // 或者使用相对时间获取历史数据
  // to: Math.floor(Date.now() / 1000) - 30 * 24 * 60 * 60, // 30天前
};
// =================================================

console.log('========================================');
console.log('   TradingView 历史K线数据获取工具');
console.log('========================================');
console.log(`市场: ${CONFIG.symbol}`);
console.log(`周期: ${CONFIG.timeframe}`);
console.log(`数量: ${CONFIG.range}`);
console.log(`结束时间: ${CONFIG.to ? new Date(CONFIG.to * 1000).toLocaleString('zh-CN') : '最新'}`);
console.log('========================================\n');

const client = new TradingView.Client();
const chart = new client.Session.Chart();

// 设置市场和周期
chart.setMarket(CONFIG.symbol, {
  timeframe: CONFIG.timeframe,
  range: CONFIG.range,
  to: CONFIG.to,
});

chart.onError((...err) => {
  console.error('图表错误:', ...err);
  client.end();
  process.exit(1);
});

chart.onSymbolLoaded(() => {
  console.log(`✅ 市场 "${chart.infos.description}" 加载成功!\n`);
});

chart.onUpdate(() => {
  if (!chart.periods || chart.periods.length === 0) return;

  const periods = chart.periods;
  
  console.log(`📊 成功获取 ${periods.length} 根K线数据\n`);
  
  // 打印所有K线数据 (CSV格式，便于导出)
  console.log('K线数据 (CSV格式):');
  console.log('时间,开盘,最高,最低,收盘,成交量');
  
  // 按时间正序排列
  const sortedPeriods = [...periods].sort((a, b) => a.time - b.time);
  
  sortedPeriods.forEach((k) => {
    const date = new Date(k.time * 1000);
    const dateStr = date.toISOString().split('T')[0];
    console.log(
      `${dateStr},` +
      `${k.open.toFixed(2)},` +
      `${k.max.toFixed(2)},` +
      `${k.min.toFixed(2)},` +
      `${k.close.toFixed(2)},` +
      `${k.volume.toFixed(4)}`
    );
  });
  
  console.log('\n----------------------------------------');
  
  // 计算统计指标
  const closes = sortedPeriods.map(p => p.close);
  const highs = sortedPeriods.map(p => p.max);
  const lows = sortedPeriods.map(p => p.min);
  const volumes = sortedPeriods.map(p => p.volume);
  
  const maxPrice = Math.max(...highs);
  const minPrice = Math.min(...lows);
  const avgPrice = closes.reduce((a, b) => a + b, 0) / closes.length;
  const totalVolume = volumes.reduce((a, b) => a + b, 0);
  
  const firstPrice = sortedPeriods[0].open;
  const lastPrice = sortedPeriods[sortedPeriods.length - 1].close;
  const totalChange = ((lastPrice - firstPrice) / firstPrice * 100).toFixed(2);
  
  console.log('\n📈 区间统计:');
  console.log('----------------------------------------');
  console.log(`区间最高价: ${maxPrice.toFixed(2)}`);
  console.log(`区间最低价: ${minPrice.toFixed(2)}`);
  console.log(`区间均价: ${avgPrice.toFixed(2)}`);
  console.log(`区间涨跌幅: ${totalChange >= 0 ? '+' : ''}${totalChange}%`);
  console.log(`总成交量: ${totalVolume.toFixed(4)}`);
  console.log('----------------------------------------\n');
  
  // 完成
  console.log('✅ 数据获取完成！');
  chart.delete();
  client.end();
});

process.on('SIGINT', () => {
  console.log('\n\n⚠️ 程序被中断，正在关闭连接...');
  client.end();
  process.exit(0);
});
