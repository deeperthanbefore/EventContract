# For Railway
# 阶段 1：获取官方二进制文件
FROM grafana/loki:3.6.7 AS loki-source

# 阶段 2：构建运行环境
FROM alpine:3.19

# 安装必要的基础库
RUN apk add --no-cache ca-certificates libc6-compat

# 从官方镜像拷贝程序和配置
COPY --from=loki-source /usr/bin/loki /usr/bin/loki
COPY --from=loki-source /etc/loki/local-config.yaml /etc/loki/local-config.yaml

# 【关键修改】不再切换到 loki 用户，直接使用默认的 root 用户运行
# 这能确保进程有权在 Railway 挂载的 Volume (/loki) 上创建任何子目录
USER root

# 预创建目录（虽然 root 运行会自动创建，但写在这里更保险）
RUN mkdir -p /loki/rules /loki/chunks /loki/wal

# 暴露端口
EXPOSE 3100

# 启动命令
ENTRYPOINT ["/usr/bin/loki"]
CMD ["-config.file=/etc/loki/local-config.yaml"]