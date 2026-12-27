#!/usr/bin/env bash
# DataX-Web 容器入口：ROLE=admin 启动 datax-admin（datax-web 镜像），ROLE=executor 启动 datax-executor（datax-executor 镜像）。
# 约定所有路径与配置均通过环境变量注入，镜像内不保存任何口令或站点配置。
# 以 root 启动时先修正挂载卷属主，再通过 setpriv 降权为非 root（默认 uid/gid 10001）运行 Java。
set -euo pipefail

ROLE="${ROLE:-admin}"
DATA_PATH="${DATA_PATH:-/data}"
JSON_PATH="${JSON_PATH:-$DATA_PATH/json}"
JAVA_OPTS="${JAVA_OPTS:--Xms256m -Xmx512m}"
APP_UID="${APP_UID:-10001}"
APP_GID="${APP_GID:-10001}"

mkdir -p "$DATA_PATH" "$JSON_PATH" \
         "$DATA_PATH/applogs/admin" "$DATA_PATH/applogs/executor/jobhandler"

# 根用户启动：接管挂载卷 / 已有数据卷（可能由旧版 root 容器创建），随后降权重新执行本脚本
if [ "$(id -u)" = "0" ]; then
  chown -R "${APP_UID}:${APP_GID}" "$DATA_PATH" "$JSON_PATH"
  exec setpriv --reuid="$APP_UID" --regid="$APP_GID" --clear-groups "$0" "$@"
fi

case "$ROLE" in
  admin)
    [ -f /app/datax-admin.jar ] || { echo "当前镜像不含 /app/datax-admin.jar，请使用 datax-web 镜像" >&2; exit 1; }
    : "${DB_PASSWORD:?DB_PASSWORD is required}"
    : "${DATAX_JOB_ACCESS_TOKEN:?DATAX_JOB_ACCESS_TOKEN is required}"
    DB_HOST="${DB_HOST:-datax-mysql}"
    DB_PORT="${DB_PORT:-3306}"
    DB_DATABASE="${DB_DATABASE:-datax_web}"
    DB_USERNAME="${DB_USERNAME:-datax}"
    SERVER_PORT="${SERVER_PORT:-28456}"

    # allowPublicKeyRetrieval=true：MySQL 8.4 caching_sha2_password 认证缓存失效时必需
    JDBC_URL="jdbc:mysql://${DB_HOST}:${DB_PORT}/${DB_DATABASE}?serverTimezone=Asia/Shanghai&useLegacyDatetimeCode=false&useSSL=false&nullNamePatternMatchesAll=true&useUnicode=true&characterEncoding=UTF-8&allowPublicKeyRetrieval=true"

    # DB_USERNAME / DB_PASSWORD / MAIL_USERNAME / MAIL_PASSWORD / AI_ADMIN_TOKEN 由 Spring 环境变量占位符读取
    exec java $JAVA_OPTS -jar /app/datax-admin.jar \
      --server.port="$SERVER_PORT" \
      --data.path="$DATA_PATH" \
      --spring.datasource.url="$JDBC_URL" \
      --datax.job.accessToken="$DATAX_JOB_ACCESS_TOKEN"
    ;;
  executor)
    [ -f /app/datax-executor.jar ] || { echo "当前镜像不含 /app/datax-executor.jar，请使用 datax-executor 镜像" >&2; exit 1; }
    [ -f "${PYTHON_PATH:-/opt/datax/bin/datax.py}" ] || { echo "缺少 DataX 启动器: ${PYTHON_PATH:-/opt/datax/bin/datax.py}（请确认宿主机 DATAX_HOME 已只读挂载到 /opt/datax）" >&2; exit 1; }
    : "${DATAX_JOB_ACCESS_TOKEN:?DATAX_JOB_ACCESS_TOKEN is required}"
    SERVER_PORT="${SERVER_PORT:-28081}"
    RPC_PORT="${EXECUTOR_RPC_PORT:-29999}"
    ADMIN_ADDRESSES="${DATAX_JOB_ADMIN_ADDRESSES:-http://datax-admin:28456}"
    APPNAME="${DATAX_JOB_EXECUTOR_APPNAME:-datax-executor}"
    EXECUTOR_IP="${DATAX_JOB_EXECUTOR_IP:-}"
    EXTRA_ARGS=()
    if [ -n "$EXECUTOR_IP" ]; then
      EXTRA_ARGS+=(--datax.job.executor.ip="$EXECUTOR_IP")
    fi

    exec java $JAVA_OPTS -jar /app/datax-executor.jar \
      --server.port="$SERVER_PORT" \
      --data.path="$DATA_PATH" \
      --datax.job.admin.addresses="$ADMIN_ADDRESSES" \
      --datax.job.executor.appname="$APPNAME" \
      --datax.job.executor.port="$RPC_PORT" \
      --datax.job.accessToken="$DATAX_JOB_ACCESS_TOKEN" \
      --json.path="$JSON_PATH" \
      --python.path="${PYTHON_PATH:-/opt/datax/bin/datax.py}" \
      ${EXTRA_ARGS[@]+"${EXTRA_ARGS[@]}"}
    ;;
  *)
    echo "Unsupported ROLE: $ROLE (expect admin or executor)" >&2
    exit 1
    ;;
esac
