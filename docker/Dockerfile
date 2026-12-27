# DataX-Web 后台与前端（admin）运行镜像 —— 多阶段构建：编译与运行分离
# 构建：bash docker/build-image.sh（TARGET=web 可只构建本镜像，见 docker/README.md）
#   1) web-build    : Node 22 构建前端 dist（npm 缓存挂载复用）
#   2) server-build : JDK 8 + Maven 编译 datax-admin（前端 dist 内嵌进 static）
#   3) runtime      : JRE 11 运行，仅保留 datax-admin.jar，不含 SDK / Node / Python；
#                     进程以非 root（uid 10001）运行，镜像内置 HEALTHCHECK

# 基础镜像按 digest 固定，避免 tag 漂移；升级时先获取新 digest 并重建复验
ARG BASE_IMAGE=eclipse-temurin:11-jre-jammy@sha256:89de345dad2c8d1049b3239536789c510dc0477fb021a4dd78c4a83202b604bb
ARG NODE_IMAGE=node:22-bookworm-slim
ARG MAVEN_IMAGE=maven:3.9.9-eclipse-temurin-8

# ---------- 1) 前端编译 ----------
FROM ${NODE_IMAGE} AS web-build
ARG http_proxy
ARG https_proxy
ARG no_proxy
ARG HTTP_PROXY
ARG HTTPS_PROXY
ARG NO_PROXY
ARG APT_MIRROR=mirrors.aliyun.com
ARG NPM_REGISTRY=https://registry.npmmirror.com

WORKDIR /src/web
# Debian apt 源 → 国内镜像；npm 依赖存在 git 形式的包（需要 git），node 镜像默认不含 git
RUN set -eux; \
    for f in /etc/apt/sources.list /etc/apt/sources.list.d/*.list /etc/apt/sources.list.d/*.sources; do \
        [ -f "$f" ] || continue; \
        sed -i -E "s#https?://(deb|security)\.debian\.org#http://${APT_MIRROR}#g" "$f"; \
    done; \
    apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY web/package.json ./
# 部分间接依赖（tui-editor → raphael）以 github: 简写声明，npm 会解析为 ssh://git@github.com/...；
# 统一改写为 https，避免镜像内需要 ssh 客户端，也便于走 http(s) 代理
RUN --mount=type=cache,target=/root/.npm \
    git config --system url."https://github.com/".insteadOf "ssh://git@github.com/" \
    && git config --system --add url."https://github.com/".insteadOf "git@github.com:" \
    && npm config set registry "${NPM_REGISTRY}" \
    && npm install --no-audit --no-fund
COPY web/ ./
RUN npm run build:prod \
    && test -f /src/web/dist/index.html

# ---------- 2) 后端编译 ----------
FROM ${MAVEN_IMAGE} AS server-build
ARG http_proxy
ARG https_proxy
ARG no_proxy
ARG HTTP_PROXY
ARG HTTPS_PROXY
ARG NO_PROXY
ARG MAVEN_PROXY_HOST=
ARG MAVEN_PROXY_PORT=
ARG MAVEN_NON_PROXY_HOSTS=localhost|127.0.0.1

WORKDIR /src
COPY docker/maven-settings.xml /tmp/maven-settings.xml
COPY . .
COPY --from=web-build /src/web/dist/ /src/web/dist/
RUN --mount=type=cache,target=/root/.m2/repository \
    if [ -n "${MAVEN_PROXY_HOST:-}" ]; then \
      sed -i "s#</settings>#  <proxies><proxy><id>build-proxy-https</id><active>true</active><protocol>https</protocol><host>${MAVEN_PROXY_HOST}</host><port>${MAVEN_PROXY_PORT}</port><nonProxyHosts>${MAVEN_NON_PROXY_HOSTS}</nonProxyHosts></proxy><proxy><id>build-proxy-http</id><active>true</active><protocol>http</protocol><host>${MAVEN_PROXY_HOST}</host><port>${MAVEN_PROXY_PORT}</port><nonProxyHosts>${MAVEN_NON_PROXY_HOSTS}</nonProxyHosts></proxy></proxies></settings>#" /tmp/maven-settings.xml; \
    fi; \
    rm -rf datax-admin/src/main/resources/static \
    && mkdir -p datax-admin/src/main/resources/static \
    && cp -R web/dist/. datax-admin/src/main/resources/static/ \
    && mvn -B -s /tmp/maven-settings.xml -pl datax-admin -am package -Dmaven.test.skip=true \
    && ls -l datax-admin/target/datax-admin-*.jar

# ---------- 3) 运行时 ----------
FROM ${BASE_IMAGE} AS runtime
ARG http_proxy
ARG https_proxy
ARG no_proxy
ARG HTTP_PROXY
ARG HTTPS_PROXY
ARG NO_PROXY
ARG APT_MIRROR=mirrors.aliyun.com

ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    TZ=Asia/Shanghai \
    DATA_PATH=/data \
    HOME=/data \
    APP_UID=10001 \
    APP_GID=10001

# 国内镜像源：Ubuntu apt 源 → 阿里云
RUN set -eux; \
    for f in /etc/apt/sources.list /etc/apt/sources.list.d/*.list /etc/apt/sources.list.d/*.sources; do \
        [ -f "$f" ] || continue; \
        sed -i -E "s#https?://([a-z0-9.-]+\.)?(archive|security|ports)\.ubuntu\.com#http://${APT_MIRROR}#g" "$f"; \
    done

# 运行时依赖：curl（健康检查）、tzdata（时区）；创建非 root 运行用户 datax（uid 10001）
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        curl tzdata ca-certificates \
    && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y \
    && ln -snf /usr/share/zoneinfo/Asia/Shanghai /etc/localtime \
    && echo Asia/Shanghai > /etc/timezone \
    && groupadd --system --gid "${APP_GID}" datax \
    && useradd --system --uid "${APP_UID}" --gid datax --home-dir /data --shell /usr/sbin/nologin datax \
    && mkdir -p /app /data/applogs/admin \
    && chown -R "${APP_UID}:${APP_GID}" /data \
    && rm -rf /var/lib/apt/lists/* /root/.cache

# --chown 直接落属主，避免 COPY 后再 chown -R 导致大 jar 在 layers 中重复一份
COPY --from=server-build --chown=10001:10001 /src/datax-admin/target/datax-admin-*.jar /app/datax-admin.jar
COPY --chmod=755 docker/entrypoint.sh /usr/local/bin/datax-entrypoint

WORKDIR /app
EXPOSE 28456
HEALTHCHECK --interval=15s --timeout=5s --start-period=40s --retries=5 \
    CMD curl -fsS -o /dev/null "http://127.0.0.1:${SERVER_PORT:-28456}/" || exit 1
# 入口以 root 启动（修正挂载卷属主）后立即通过 setpriv 降权到 uid 10001 运行 Java
ENTRYPOINT ["/usr/local/bin/datax-entrypoint"]
