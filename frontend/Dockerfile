# 多阶段构建 - 构建阶段
FROM node:20-alpine AS builder

# 接收构建参数
ARG VITE_API_URL

# 设置工作目录
WORKDIR /app

# 复制 package 文件
COPY package*.json ./

# 安装依赖
RUN npm ci

# 复制源代码
COPY . .

# 设置环境变量供 Vite 构建使用
ENV VITE_API_URL=$VITE_API_URL

# 构建应用
RUN npm run build

# 生产阶段 - 使用 nginx 提供静态文件
FROM nginx:alpine

# 复制自定义 nginx 主配置（包含 worker_connections 等核心配置）
COPY nginx.main.conf /etc/nginx/nginx.conf

# 复制 nginx server 模板配置（启动时注入 resolver 和后端上游）
COPY nginx.conf.template /etc/nginx/templates/default.conf.template

# 复制启动脚本：动态读取容器 DNS 并渲染配置
COPY docker-entrypoint.sh /docker-entrypoint.sh
RUN sed -i 's/\r$//' /docker-entrypoint.sh
RUN chmod +x /docker-entrypoint.sh

# 从构建阶段复制构建产物
COPY --from=builder /app/dist /usr/share/nginx/html

# 暴露端口
EXPOSE 80

# 启动 nginx（先渲染模板，再启动）
CMD ["/docker-entrypoint.sh"]
