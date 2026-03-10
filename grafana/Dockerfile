# For Railway
FROM grafana/grafana:latest

# 切换到 root 用户来运行容器
USER root

# 确保数据目录存在（后续 Volume 挂载会覆盖这里，但写上无妨）
RUN mkdir -p /var/lib/grafana /var/lib/grafana/plugins /var/lib/grafana/dashboards

# 暴露端口
EXPOSE 3000

# 【关键修改】不要切回 472 用户！
# 保持 USER root。Grafana 官方 entrypoint 会自动在运行时执行 chown 修复 Volume 权限，
# 并通过 su-exec 自动安全降权到 472 用户运行 Grafana。