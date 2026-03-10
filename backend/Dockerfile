# 使用 Python 3.10 官方基础镜像
FROM python:3.10-slim

# 设置工作目录
WORKDIR /app

# 设置环境变量
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# 安装系统依赖
# - gcc: 用于编译某些 Python 包
# - nodejs/npm: 运行 TradingView Node.js Bridge
RUN apt-get update && apt-get install -y \
    gcc \
    nodejs \
    npm \
    && rm -rf /var/lib/apt/lists/*

# 复制依赖文件
COPY requirements.txt .

# 安装项目依赖
RUN pip install --no-cache-dir -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple

# 复制项目文件
COPY . .

# 安装 TradingView Bridge 所需的 Node.js 依赖
RUN npm install --prefix /app/tradingview_api_py @mathieuc/tradingview

# 暴露端口
EXPOSE 8000

# 启动命令：转换 DATABASE_URL 格式，执行迁移，启动应用
CMD sh -c ' \
    if echo "$DATABASE_URL" | grep -q "^postgres://"; then \
        export DATABASE_URL=$(echo "$DATABASE_URL" | sed "s|^postgres://|postgresql+asyncpg://|"); \
        echo "✓ DATABASE_URL 已从 postgres:// 转换为 asyncpg 格式"; \
    elif echo "$DATABASE_URL" | grep -q "^postgresql://"; then \
        export DATABASE_URL=$(echo "$DATABASE_URL" | sed "s|^postgresql://|postgresql+asyncpg://|"); \
        echo "✓ DATABASE_URL 已从 postgresql:// 转换为 asyncpg 格式"; \
    else \
        echo "DATABASE_URL 已是 asyncpg 格式或无需转换"; \
    fi && \
    echo "执行数据库迁移..." && \
    alembic upgrade head && \
    echo "启动 FastAPI 应用..." && \
    exec uvicorn main:app --host 0.0.0.0 --port 8000 --workers 4 \
'
