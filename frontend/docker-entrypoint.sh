#!/bin/sh
set -eu

timestamp() {
  date -u +"%Y-%m-%dT%H:%M:%SZ"
}

log_info() {
  echo "$(timestamp) [INFO] $*"
}

log_warn() {
  echo "$(timestamp) [WARN] $*"
}

log_error() {
  echo "$(timestamp) [ERROR] $*" >&2
}

normalize_resolver_list() {
  # nginx resolver 对 IPv6 需要使用 [addr] 格式，否则会被误解析为 host:port
  normalized=""
  for ns in "$@"; do
    case "$ns" in
      \[*\])
        normalized="${normalized}${normalized:+ }${ns}"
        ;;
      *:*)
        normalized="${normalized}${normalized:+ }[${ns}]"
        ;;
      *)
        normalized="${normalized}${normalized:+ }${ns}"
        ;;
    esac
  done
  echo "$normalized"
}

DEFAULT_RESOLVER="$(awk '/^nameserver/ {print $2}' /etc/resolv.conf | tr '\n' ' ' | xargs || true)"
if [ -z "${DEFAULT_RESOLVER}" ]; then
  DEFAULT_RESOLVER="1.1.1.1 8.8.8.8"
  log_warn "未从 /etc/resolv.conf 读取到 nameserver，回退到公共 DNS: ${DEFAULT_RESOLVER}"
fi

RAW_NGINX_RESOLVER="${NGINX_RESOLVER:-$DEFAULT_RESOLVER}"
export NGINX_RESOLVER="$(normalize_resolver_list $RAW_NGINX_RESOLVER)"
export BACKEND_SCHEME="${BACKEND_SCHEME:-http}"
export BACKEND_FQDN="${BACKEND_FQDN:-backend}"
export BACKEND_PORT="${BACKEND_PORT:-8000}"
export BACKEND_UPSTREAM="${BACKEND_UPSTREAM:-${BACKEND_SCHEME}://${BACKEND_FQDN}:${BACKEND_PORT}}"

if [ "${RAW_NGINX_RESOLVER}" != "${NGINX_RESOLVER}" ]; then
  log_info "DNS 规范化: raw='${RAW_NGINX_RESOLVER}' -> nginx='${NGINX_RESOLVER}'"
fi
log_info "启动参数: NGINX_RESOLVER='${NGINX_RESOLVER}', BACKEND_FQDN='${BACKEND_FQDN}', BACKEND_PORT='${BACKEND_PORT}', BACKEND_UPSTREAM='${BACKEND_UPSTREAM}'"
log_info "渲染 nginx 模板: /etc/nginx/templates/default.conf.template -> /etc/nginx/conf.d/default.conf"

if ! envsubst '${NGINX_RESOLVER} ${BACKEND_UPSTREAM}' \
  < /etc/nginx/templates/default.conf.template \
  > /etc/nginx/conf.d/default.conf; then
  log_error "nginx 配置模板渲染失败"
  exit 1
fi

log_info "nginx 配置渲染完成，开始自检"
if ! nginx -t; then
  log_error "nginx -t 校验失败，请检查模板与环境变量"
  exit 1
fi

log_info "nginx 自检通过，启动服务"
exec nginx -g "daemon off;"
