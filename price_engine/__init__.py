"""
Price Engine Service

独立的价格引擎服务，负责：
- 订阅币安 WebSocket 获取实时价格
- 从 PostgreSQL 加载价格目标到内存优先队列
- 监听 Redis Pub/Sub 接收配置更新和订阅请求
- 计算混合价格并推送到 Redis
- 将混合价格持久化到 PostgreSQL
"""

__version__ = "1.0.0"
