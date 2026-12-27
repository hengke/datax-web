#!/usr/bin/env bash
# 分开构建 DataX-Web 与 DataX-Executor 两个镜像（多阶段完整编译：编译阶段与运行阶段分离）。
# 在 WSL/Linux 的仓库根目录或任意位置执行均可；jar 在 Docker 构建阶段由源码编译产出。
#
# 用法示例：
#   BUILD_PROXY=http://<proxy-host>:<port> bash docker/build-image.sh          # 两个镜像都构建
#   TARGET=web bash docker/build-image.sh                                       # 仅构建 datax-web（admin + 前端）
#   TARGET=executor bash docker/build-image.sh                                  # 仅构建 datax-executor（执行器，DataX 运行时外置）
#
# 可选环境变量：
#   TARGET             all（默认）| web | executor
#   WEB_IMAGE_TAG      admin/web 镜像标签，默认 datax-web:3.0.0
#   EXECUTOR_IMAGE_TAG 执行器镜像标签，默认 datax-executor:3.0.0
#   BASE_IMAGE         运行阶段基础镜像，默认按 digest 固定的 eclipse-temurin:11-jre-jammy@sha256:89de...
#   MAVEN_IMAGE        编译阶段基础镜像，默认 maven:3.9.9-eclipse-temurin-8
#   NODE_IMAGE         前端编译阶段基础镜像，默认 node:22-bookworm-slim（仅 web 镜像）
#   NPM_REGISTRY       npm 镜像源，默认 https://registry.npmmirror.com
#   APT_MIRROR         Ubuntu 国内源域名，默认 mirrors.aliyun.com
#   BUILD_PROXY        构建期 HTTP 代理；未设置时回退到环境变量 https_proxy/http_proxy
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET="${TARGET:-all}"
WEB_IMAGE_TAG="${WEB_IMAGE_TAG:-datax-web:3.0.0}"
EXECUTOR_IMAGE_TAG="${EXECUTOR_IMAGE_TAG:-datax-executor:3.0.0}"
BASE_IMAGE="${BASE_IMAGE:-eclipse-temurin:11-jre-jammy@sha256:89de345dad2c8d1049b3239536789c510dc0477fb021a4dd78c4a83202b604bb}"
MAVEN_IMAGE="${MAVEN_IMAGE:-maven:3.9.9-eclipse-temurin-8}"
NODE_IMAGE="${NODE_IMAGE:-node:22-bookworm-slim}"
NPM_REGISTRY="${NPM_REGISTRY:-https://registry.npmmirror.com}"
APT_MIRROR="${APT_MIRROR:-mirrors.aliyun.com}"

PROXY="${BUILD_PROXY:-${https_proxy:-${http_proxy:-}}}"

BUILD_WEB=0
BUILD_EXECUTOR=0
case "$TARGET" in
  all) BUILD_WEB=1; BUILD_EXECUTOR=1 ;;
  web) BUILD_WEB=1 ;;
  executor) BUILD_EXECUTOR=1 ;;
  *) echo "无效 TARGET: $TARGET（可选 all | web | executor）" >&2; exit 1 ;;
esac

if [ "$BUILD_WEB" = "1" ]; then
  for f in "$ROOT/pom.xml" "$ROOT/web/package.json" "$ROOT/docker/Dockerfile" \
           "$ROOT/docker/maven-settings.xml" "$ROOT/docker/entrypoint.sh"; do
    [ -f "$f" ] || { echo "缺少构建输入: $f" >&2; exit 1; }
  done
fi
if [ "$BUILD_EXECUTOR" = "1" ]; then
  for f in "$ROOT/pom.xml" "$ROOT/datax-executor/pom.xml" "$ROOT/docker/Dockerfile.executor" \
           "$ROOT/docker/maven-settings.xml" "$ROOT/docker/entrypoint.sh"; do
    [ -f "$f" ] || { echo "缺少构建输入: $f" >&2; exit 1; }
  done
fi

COMMON_ARGS=(
  --build-arg "BASE_IMAGE=$BASE_IMAGE"
  --build-arg "MAVEN_IMAGE=$MAVEN_IMAGE"
  --build-arg "APT_MIRROR=$APT_MIRROR"
)

if [ -n "$PROXY" ]; then
  HTTPS_PROXY_VAL="${HTTPS_PROXY:-${https_proxy:-$PROXY}}"
  NO_PROXY_VAL="${NO_PROXY:-${no_proxy:-localhost,127.0.0.1,::1}}"
  # Maven（Java）不读取 http_proxy 环境变量，需要显式 JVM 代理参数
  PROXY_NO_SCHEME="${PROXY#http://}"
  PROXY_NO_SCHEME="${PROXY_NO_SCHEME#https://}"
  PROXY_NO_SCHEME="${PROXY_NO_SCHEME%%/*}"
  PROXY_HOST="${PROXY_NO_SCHEME%%:*}"
  PROXY_PORT="${PROXY_NO_SCHEME##*:}"
  [ "$PROXY_PORT" = "$PROXY_NO_SCHEME" ] && PROXY_PORT=80
  MAVEN_NON_PROXY_HOSTS="${NO_PROXY_VAL//,/|}"
  COMMON_ARGS+=(
    --build-arg "MAVEN_PROXY_HOST=$PROXY_HOST"
    --build-arg "MAVEN_PROXY_PORT=$PROXY_PORT"
    --build-arg "MAVEN_NON_PROXY_HOSTS=$MAVEN_NON_PROXY_HOSTS"
    --build-arg "http_proxy=$PROXY"
    --build-arg "https_proxy=$HTTPS_PROXY_VAL"
    --build-arg "HTTP_PROXY=$PROXY"
    --build-arg "HTTPS_PROXY=$HTTPS_PROXY_VAL"
    --build-arg "no_proxy=$NO_PROXY_VAL"
    --build-arg "NO_PROXY=$NO_PROXY_VAL"
  )
fi

echo ">>> target     : $TARGET"
echo ">>> build env  : maven=$MAVEN_IMAGE node=$NODE_IMAGE runtime=$BASE_IMAGE"
echo ">>> npm mirror : $NPM_REGISTRY"
echo ">>> apt mirror : $APT_MIRROR"
echo ">>> build proxy: ${PROXY:-<none>}"
# 运行阶段只保留 JRE / Python3 / jar；DataX 目录由 docker-compose.yml 从宿主机 DATAX_HOME 只读挂载

if [ "$BUILD_WEB" = "1" ]; then
  echo ">>> building web image (Node 构建前端 + Maven 编译 admin + JRE 运行): $WEB_IMAGE_TAG"
  docker build \
    -t "$WEB_IMAGE_TAG" \
    -f "$ROOT/docker/Dockerfile" \
    --build-arg "NODE_IMAGE=$NODE_IMAGE" \
    --build-arg "NPM_REGISTRY=$NPM_REGISTRY" \
    "${COMMON_ARGS[@]}" \
    "$ROOT"
  docker image inspect "$WEB_IMAGE_TAG" --format '>>> built {{.RepoTags}} size={{.Size}} bytes createdAt={{.Created}}'
fi

if [ "$BUILD_EXECUTOR" = "1" ]; then
  echo ">>> building executor image (Maven 编译 executor + JRE/Python3 运行，DataX 外置挂载): $EXECUTOR_IMAGE_TAG"
  docker build \
    -t "$EXECUTOR_IMAGE_TAG" \
    -f "$ROOT/docker/Dockerfile.executor" \
    "${COMMON_ARGS[@]}" \
    "$ROOT"
  docker image inspect "$EXECUTOR_IMAGE_TAG" --format '>>> built {{.RepoTags}} size={{.Size}} bytes createdAt={{.Created}}'
fi
