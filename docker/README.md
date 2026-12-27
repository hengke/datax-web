# DataX-Web 容器化部署

镜像拆分为两个，按职责分别打包；DataX 运行时外置到宿主机，不打进镜像：

| 镜像 | 内容 | 用途 |
|---|---|---|
| `datax-web:3.0.0` | `datax-admin.jar`（已内嵌 web 前端静态资源）、JRE 11、tzdata、curl | admin 服务：UI、`/api/**`、`/ai/v1/**`；**不含 DataX 与 Python** |
| `datax-executor:3.0.0` | `datax-executor.jar`、JRE 11、Python 3（含 `venv`/`pip`）、tzdata | 执行器：接收 admin 调度，运行 DataX 同步任务与 GLUE 脚本任务；DataX 由宿主机 `DATAX_HOME`（默认 `/opt/datax`）只读挂载 |

两个镜像均以非 root（`uid/gid=10001` 的 `datax` 用户）运行 Java 进程，并内置 `HEALTHCHECK`。

`docker-compose.yml` 编排 `mysql`、`admin`、`executor` 三个服务，两个应用服务分别使用对应镜像。

## 1. 前置条件

- 无需预先在宿主机编译 jar：两个镜像均采用**多阶段构建**，jar 在 Docker 编译阶段由源码产出，运行阶段只含 JRE 与产物
- 已安装 Docker 29+（BuildKit；镜像构建不再依赖 DataX）
- 宿主机已有 DataX 运行时目录（默认 `/opt/datax`，`DATAX_HOME` 可覆盖），须包含 `bin/datax.py` 与 `plugin/`；该目录在运行时以**只读**方式挂载进 executor 容器，需对 uid `10001` 可读、可执行（一般 644/755 即可）
- 首次构建需能访问镜像仓库与 Maven/npm 源（内网环境可传 `BUILD_PROXY` 代理）

## 2. 构建镜像

```bash
# 两个镜像一起构建（需要代理访问外网时传 BUILD_PROXY，内网源可直连则省略）
BUILD_PROXY=http://<proxy-host>:<port> bash docker/build-image.sh

# 也可以分开构建（均不再需要 DataX 目录）
TARGET=web bash docker/build-image.sh        # 仅 datax-web:3.0.0
TARGET=executor bash docker/build-image.sh   # 仅 datax-executor:3.0.0
```

多阶段构建流程（编译与运行彻底分离）：

| 镜像 | 阶段 1（编译） | 阶段 2 | 运行阶段 |
|---|---|---|---|
| `datax-web:3.0.0` | `node:22-bookworm-slim`：`npm install` + `npm run build:prod` 生成 `web/dist` | `maven:3.9.9-eclipse-temurin-8`：把 `web/dist` 拷入 `datax-admin/src/main/resources/static`，`mvn -pl datax-admin -am package` | `eclipse-temurin:11-jre-jammy`：仅 JRE + `datax-admin.jar` + curl/tzdata；无 SDK/Maven/Node/Python |
| `datax-executor:3.0.0` | `maven:3.9.9-eclipse-temurin-8`：`mvn -pl datax-executor -am package` | — | `eclipse-temurin:11-jre-jammy`：JRE + `datax-executor.jar` + Python3（含 venv/pip）；DataX 运行时在启动时从宿主机挂载 |

其他约定：

1. Maven 使用 `docker/maven-settings.xml` 的阿里云镜像源；npm 使用 `NPM_REGISTRY`（默认 `https://registry.npmmirror.com`）；apt 源（Debian 编译阶段与 Ubuntu 运行阶段）→ `mirrors.aliyun.com`。
2. 构建期代理参数 `http_proxy/https_proxy/no_proxy`（`--build-arg`）只作用于编译阶段，不写入运行时 `ENV`。
3. `.dockerignore` 排除了 `node_modules`、`target`、`static`、`web/dist` 等，构建上下文只包含源码。
4. 构建上下文根为仓库根目录，两个 Dockerfile 分别为 `docker/Dockerfile`（web/admin）与 `docker/Dockerfile.executor`（executor）。
5. `entrypoint.sh` 通过 `COPY --chmod=755` 进入镜像（根 `.gitattributes` 保证 `docker/*.sh` 为 LF）。
6. 运行镜像内不安装 Maven/JDK（编译依赖只存在于编译阶段），运行进程经入口脚本 `setpriv` 降权为 `datax` 用户；入口启动时（root）会把挂载卷 `/data` 的属主修正为 `10001`，兼容旧版 root 卷。
7. DataX 运行时不进镜像：compose 将宿主机 `${DATAX_HOME}` 的 `bin/conf/lib/plugin/script` 只读挂载到 `/opt/datax/`，`log/log_perf/tmp/job` 使用命名卷（可写，属主 `10001`）。
8. 运行阶段基础镜像按 digest 固定（`eclipse-temurin:11-jre-jammy@sha256:89de...`），并在构建时执行 `apt-get upgrade -y` 应用 Ubuntu 安全更新；升级 digest 时通过 `docker buildx imagetools inspect eclipse-temurin:11-jre-jammy --format '{{.Digest}}'` 获取新值并同步 `Dockerfile`、`Dockerfile.executor`、`build-image.sh`，重建后复跑扫描与验收。

可覆盖参数：`TARGET`、`WEB_IMAGE_TAG`、`EXECUTOR_IMAGE_TAG`、`BASE_IMAGE`、`MAVEN_IMAGE`、`NODE_IMAGE`、`NPM_REGISTRY`、`APT_MIRROR`、`BUILD_PROXY`。

> 注意：运行阶段 `BASE_IMAGE` 默认 `eclipse-temurin:11-jre-jammy`（Ubuntu 22.04，已是 JRE 而非 JDK）。Spring Boot 2.1.4 内嵌 Groovy 不兼容 JDK 21，必须使用 JDK 11 运行。

## 3. 配置与启动

```bash
cp docker/.env.example docker/.env   # 填入真实口令；docker/.env 已被忽略，禁止提交
# 默认 DATAX_HOME=/opt/datax；DataX 在其他路径时修改 docker/.env 的 DATAX_HOME
docker compose --env-file docker/.env -f docker/docker-compose.yml up -d
docker compose --env-file docker/.env -f docker/docker-compose.yml ps
```

首次启动 MySQL 数据卷为空时会自动导入 `bin/db/datax_web.sql` 与 `bin/db/ai_api.sql`（`MYSQL_DATABASE=DB_DATABASE`）。已有数据卷不会重复导入。

默认端口映射：

| 服务 | 容器名 | 端口 | 说明 |
|---|---|---|---|
| `datax-mysql` | `datax-web-mysql` | 仅容器网络内 3306 | 元数据库，不对外暴露 |
| `datax-admin` | `datax-web-admin` | `28456`（`ADMIN_PORT`） | UI、`/api/**`、`/ai/v1/**` |
| `datax-executor` | `datax-web-executor` | `28081`（`EXECUTOR_PORT`）/ `29999`（`EXECUTOR_RPC_PORT`） | 执行器 Web 与 RPC |

容器间通过 compose 自定义网络 `datax-net` 以服务名通信：admin 连接 `datax-mysql:3306`，executor 向 `http://datax-admin:28456` 注册。

持久化卷：

- `datax-mysql-data` → MySQL 数据
- `datax-data` → `/data`（admin 与 executor 共享，含 `applogs/`、`json/`、`venvs/`）
- `datax-log`、`datax-log-perf`、`datax-tmp`、`datax-job` → DataX 可写目录（分别挂到 `/opt/datax/{log,log_perf,tmp,job}`）

## 4. Python 脚本任务与虚拟环境

executor 中两类 Python 任务共用同一套 Python 3.10 基础环境：

- **DataX 同步任务**：固定使用系统 `python`（DataX 仅依赖标准库），不受 venv 影响
- **GLUE(Python) 脚本任务**：不写指令时走系统 `python`（仅标准库）；**首行写 `# venv: <名称>`** 时改用 `/data/venvs/<名称>/bin/python`

脚本示例（首行指令须在最前面，支持 `# venv: etl` / `#venv=etl`，名称允许字母、数字、`._-`）：

```python
# venv: etl
import sys
import pandas as pd

print("interpreter:", sys.executable)
```

创建环境并安装依赖（venv 位于持久卷 `/data/venvs`，容器重建后仍保留；建议用 `-u 10001` 保持属主一致）。executor 镜像内置 `venv-manager` 命令，推荐直接使用：

```bash
docker exec -u 10001 datax-web-executor venv-manager list
docker exec -u 10001 datax-web-executor venv-manager create etl
docker cp requirements-etl.txt datax-web-executor:/data/requirements-etl.txt
docker exec -u 10001 datax-web-executor venv-manager install etl /data/requirements-etl.txt
```

### 4.1 界面选择与未使用 venv 清理

- 任务编辑页选择「Python任务」时，会出现「Python 虚拟环境」下拉框：选择已有 venv 会自动在脚本首行写入 `# venv: <名称>`，切回「系统 Python（仅标准库）」会移除首行指令；若脚本首行引用了不存在的 venv，下拉框会标出「不存在，请先创建」。
- 点击「管理虚拟环境」可列出所有 venv（大小、被哪些任务引用），**仅未被 `GLUE_PYTHON` 任务引用的环境可删除**；对应后端接口为 `GET /api/venvs`、`DELETE /api/venvs/{name}`（JWT 鉴权，删除时再次校验引用，防止任务运行中误删）。
- 命令行删除（不检查任务引用，需先确认）：`docker exec -u 10001 datax-web-executor venv-manager remove etl --force`。

### 4.2 离线 wheelhouse 安装

无外网或内网 PyPI 不可用时，可先在有网机器下载 wheel 包，再以只读方式挂载进 executor：

```bash
# 1) 有网机器准备 wheel 目录（按目标平台 Python 3.10 下载）
pip download -r requirements-etl.txt -d /opt/datax-wheelhouse
# 2) docker/.env 设置 WHEELHOUSE_HOST_DIR=/opt/datax-wheelhouse，并取消 compose 中 /opt/wheelhouse 只读挂载注释
#    或直接拷贝进容器：docker cp /opt/datax-wheelhouse datax-web-executor:/opt/wheelhouse
# 3) 容器内离线安装（--no-index --find-links $WHEELHOUSE_DIR）
docker exec -u 10001 datax-web-executor venv-manager install etl /data/requirements-etl.txt --offline
```

- pip 源由 compose 环境变量 `PIP_INDEX_URL`（及可选 `PIP_TRUSTED_HOST`）控制，可在 `docker/.env` 中改成内网 PyPI 镜像；容器运行阶段不走构建代理，需保证容器网络能访问该源
- venv 名称不存在或解释器不可执行时，任务会失败并在任务日志中明确提示缺失路径与创建命令
- 不建议把依赖装到系统 Python（全局污染、任务互相覆盖），也不建议直接在脚本内 `pip install`

## 5. 验证部署

```bash
# 页面与健康检查（/ai/v1/health 无 Token 应返回 401，说明鉴权链路生效）
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:28456/
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:28456/ai/v1/health

# 查看容器状态与日志
docker compose --env-file docker/.env -f docker/docker-compose.yml ps
docker logs --tail 100 datax-web-admin
docker logs --tail 100 datax-web-executor
```

### 自动化验收（14 项）

宿主机装有 Python 3 时，可运行仓库自带的容器化验收脚本（会在本机执行 `docker`/`docker compose`）：

```bash
ENV_FILE=/opt/datax-web-deploy/.env python3 docker/smoke_test.py --report /tmp/smoke-report.md
# 可选：若容器网络需经代理访问 PyPI，可为 CT-13 的 venv pip 安装临时指定代理（不写入容器/镜像环境）
ENV_FILE=/opt/datax-web-deploy/.env SMOKE_PIP_PROXY=http://<proxy-host>:<port> \
  python3 docker/smoke_test.py --report /tmp/smoke-report.md
```

脚本从部署 `.env` 读取 `MYSQL_ROOT_PASSWORD`、`AI_ADMIN_TOKEN` 等，不内置任何口令，覆盖：

| 编号 | 检查项 |
|---|---|
| CT-01/02 | 镜像拆分：web 仅含 JRE11 + admin jar（无 DataX/Python）；executor 含 JRE11 + Python3（venv/pip）+ executor jar 且镜像内不含 DataX；运行中容器 DataX 外置挂载可见且只读；两个镜像 apt 国内源、无构建代理残留 |
| CT-03 | mysql / admin / executor 三容器 healthy |
| CT-04 | 前端页面与 `/static` 资源可访问 |
| CT-05/06 | AI API 无 Token 401、引导 Token 签发正式 Token、health/schema |
| CT-07 | 执行器注册到 `job_registry` 并同步 `job_group.address_list` |
| CT-08/09 | 前端 JWT 登录与 `/api/job/pageList` 正常；仅 AI Token 访问后台返回 403 |
| CT-10 | 数据库初始化：`datax_web.sql` + `ai_api.sql` 表结构与 admin 用户 |
| CT-11 | 同步任务端到端：创建 → 手动触发 → 容器内 DataX（外置挂载）执行 → `job_log=200` 且目标表数据一致（中文/emoji） |
| CT-13 | Python 脚本任务：创建 venv，脚本首行 `# venv: smoke-venv` 使其以 `/data/venvs/smoke-venv/bin/python` 执行；设置 `SMOKE_PIP_PROXY` 时先 `pip install six`，并在任务脚本内 `import six` 校验第三方依赖 |
| CT-14 | venv 管理：`GET /api/venvs` 列出 venv 及任务引用；正在使用的 venv 删除被拒；未使用 venv 可经 `DELETE /api/venvs/{name}` 删除；`venv-manager list` 输出一致 |
| CT-12 | `compose down`（保留卷）→ `up` 后数据保留、执行器重新注册、任务仍可查 |

最后一次验收结果：**PASS 14 / FAIL 0**，其中 CT-13 在 venv 内完成 PyPI `pip install six` 并 `import six 1.17.0`，CT-14 校验 venv 管理 API/CLI。

浏览器打开 `http://localhost:28456/`，初始管理员为 `bin/db/datax_web.sql` 中的 `admin` 用户（初始口令 `123456`）。生产使用请登录后立即修改密码。

## 6. 运维

```bash
# 停止（保留数据卷）
docker compose --env-file docker/.env -f docker/docker-compose.yml down
# 升级应用：重新构建镜像后重建容器
BUILD_PROXY=http://<proxy-host>:<port> bash docker/build-image.sh
docker compose --env-file docker/.env -f docker/docker-compose.yml up -d
# 升级 DataX：替换宿主机 DATAX_HOME（默认 /opt/datax）目录内容后重启执行器即可，无需重建镜像
docker restart datax-web-executor
# 清空全部数据（慎用，会同时清空 /data 下的 venvs 与 DataX 日志卷）
docker compose --env-file docker/.env -f docker/docker-compose.yml down -v
```

### 6.1 `DATAX_HOME` 权限与版本基线

executor 容器内 Java 以 uid/gid `10001` 运行，`DATAX_HOME` 以只读方式挂载；宿主机目录需满足：

- `bin/`、`conf/`、`lib/`、`plugin/`、`script/` 目录 `755`、普通文件 `644`、`bin/datax.py` 与插件入口脚本至少对 others 有 `r`/`x`
- `log/`、`log_perf/`、`tmp/`、`job/` 无需在宿主机准备：由 compose 独立命名卷提供，入口启动时自动把卷属主修正为 `10001`

部署前后建议在宿主机执行只读检查（`DATAX_HOME` 按需覆盖）：

```bash
DATAX_HOME=${DATAX_HOME:-/opt/datax}
# 结构检查：启动器与常用插件齐备
test -x "$DATAX_HOME/bin/datax.py" && \
  test -d "$DATAX_HOME/plugin/reader/mysqlreader" && \
  test -d "$DATAX_HOME/plugin/writer/mysqlwriter" && echo datax-structure-ok
# 权限基线：找出对 others 不可读的文件/不可进入的目录及非可执行启动器（应为空）
find "$DATAX_HOME"/{bin,conf,lib,plugin,script} \( ! -perm -o+r -o -type d ! -perm -o+x \) -printf '%m %p\n' | head -20
find "$DATAX_HOME/bin" -type f ! -perm -o+x -printf '%m %p\n' | head -20
# 版本校验：宿主机与容器内应一致
python3 "$DATAX_HOME/bin/datax.py" --version | head -2
docker exec -u 10001 datax-web-executor python /opt/datax/bin/datax.py --version | head -2
# 以运行用户验证只读挂载可读、可执行
docker exec -u 10001 datax-web-executor sh -c 'test -x /opt/datax/bin/datax.py && echo datax-exec-ok'
```

版本与内容一致性：对 `bin/conf/lib/plugin/script` 生成校验和并随部署记录（如 `find "$DATAX_HOME"/{bin,conf,lib,plugin,script} -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum`），多节点或升级后比对。升级 DataX 时替换宿主机目录内容后 `docker restart datax-web-executor`，再执行上述版本检查与一次同步任务验证。

### 6.2 多节点共享只读 DataX 挂载（设计）

单机 compose 使用宿主机 bind mount；扩展多个 executor 节点时，必须保证所有节点看到**同一版本的只读 DataX**，避免调度到不同节点时插件/JDBC 驱动版本漂移。可选方案：

| 方案 | 适用环境 | 实现要点 |
|---|---|---|
| NFS 只读共享 | 虚拟机/裸机多节点（最简单） | NFS 服务端导出 `ro,sync,root_squash`（例如 `/srv/datax 10.0.0.0/8(ro,sync,root_squash,no_subtree_check)`）；各节点挂到同一 `DATAX_HOME` 并复用 compose 的 `:ro` 子目录挂载；按 6.1 对齐 uid `10001` 权限 |
| K8s `ReadOnlyMany` PV/PVC | Kubernetes | 使用支持 ROX 的 NFS/CSI 存储提供 PV，各 executor Pod 以 `readOnly: true` 挂载；写目录 `log/log_perf/tmp/job` 用各 Pod 独立的 `emptyDir` 覆盖 |
| 统一制品 + init 容器 | 无共享存储 | 构建 `datax-runtime:<version>` 镜像或由 init 容器从制品库拉取同版本 DataX 到本地卷，附 sha256 清单校验；升级按版本化路径 `DATAX_HOME=/opt/datax/<version>` 滚动切换 |

K8s 挂载示例（ROX PVC + 本地写目录）：

```yaml
volumes:
  - name: datax-ro
    persistentVolumeClaim:
      claimName: datax-ro-pvc        # accessModes: [ReadOnlyMany]
  - name: datax-writable
    emptyDir: {}
volumeMounts:
  - { name: datax-ro, mountPath: /opt/datax/bin, subPath: bin, readOnly: true }
  - { name: datax-ro, mountPath: /opt/datax/conf, subPath: conf, readOnly: true }
  - { name: datax-ro, mountPath: /opt/datax/lib, subPath: lib, readOnly: true }
  - { name: datax-ro, mountPath: /opt/datax/plugin, subPath: plugin, readOnly: true }
  - { name: datax-ro, mountPath: /opt/datax/script, subPath: script, readOnly: true }
  - { name: datax-writable, mountPath: /opt/datax/log }
  - { name: datax-writable, mountPath: /opt/datax/log_perf }
  - { name: datax-writable, mountPath: /opt/datax/tmp }
  - { name: datax-writable, mountPath: /opt/datax/job }
```

关键约束：共享目录只读、写目录节点本地化（禁止多节点写同一 DataX 日志目录）；升级采用「新版本目录 → 更新 `DATAX_HOME` → 滚动重启 executor」，便于回退；所有节点的 `DATAX_HOME` 校验和、Python/JRE 版本、`DATAX_JOB_ACCESS_TOKEN` 保持一致。

### 6.3 卷增长与日志清理

干净卷部署后实测约 24 小时：`datax-mysql-data` 约 211MB、`datax-data`（含 `applogs/`、`json/`、`venvs/`）约 20MB，四个 DataX 卷（`log/log_perf/tmp/job`）合计不足 40KB。主要增长来源为 MySQL 数据/binlog、executor 任务日志与 DataX 同步日志，`venvs/` 随第三方依赖安装增长。建议基线：

- **容器 stdout 日志**：在 `/etc/docker/daemon.json` 配置 `"log-opts": {"max-size": "50m", "max-file": "3"}` 后重启 dockerd（已有容器需重建后生效）。
- **DataX 同步日志**（保留 7 天，容器内以 uid `10001` 清理）：
  ```bash
  docker exec -u 10001 datax-web-executor sh -c \
    'find /opt/datax/log /opt/datax/log_perf -type f -mtime +7 -delete'
  ```
- **executor 任务日志**（保留 14 天；只清 `*.log`，保留 `gluesource/` 脚本源码供审计）：
  ```bash
  docker exec -u 10001 datax-web-executor sh -c \
    'find /data/applogs/executor/jobhandler -type f -name "*.log" -mtime +14 -delete'
  ```
- **MySQL binlog**：在 compose 的 `datax-mysql.command` 增加 `--binlog-expire-logs-seconds=604800`（7 天），避免长期运行后 binlog 无限增长。
- **监控与构建缓存**：定期 `docker system df -v` 观察卷体积；构建缓存可用 `docker builder prune` 释放（不影响运行卷）。
- **DataX 插件精简（按需）**：宿主机 `/opt/datax` 约 1.8GB 几乎全在 `plugin/`（oss/hdfs/hbase 系列单个插件 100MB+）。若只用 MySQL/文件/流任务，可将未用插件目录**移动到备份目录**（不要直接删除，便于回退），保留 `mysqlreader/mysqlwriter`、`txtfilereader/txtfilewriter`、`ftpreader/ftpwriter`、`streamreader/streamwriter` 等实际使用的插件后重启 executor 验证。

## 7. 注意事项

- 两个镜像均不内置任何口令或站点配置，所有运行参数由 `docker/.env` 注入；`docker/.env` 已在 `.gitignore`。
- web 镜像不含 DataX 与 Python，只运行 `datax-admin`；executor 镜像不含 `datax-admin.jar` 且不含 DataX 本体，只运行 `datax-executor`。角色与镜像不匹配、或宿主机 DataX 未挂载时 entrypoint 会立即报错退出。
- 两个镜像使用同一 JRE 基础镜像 `eclipse-temurin:11-jre-jammy`（非 JDK、非 Alpine），编译用的 JDK/Maven/Node 只存在于多阶段构建的编译阶段，不进入运行镜像。
- 实测体积（2026-12-28 应用 apt 安全升级后）：`datax-web:3.0.0` 磁盘约 810MB；`datax-executor:3.0.0` 磁盘约 558MB（DataX 的 1.8GB 留在宿主机，由只读挂载提供；apt 升级安全补丁使两镜像各增约 70MB）。
- 两个镜像的 Java 进程均以 `datax`（uid/gid 10001）非 root 运行（`docker top` 可验证）；入口脚本以 root 启动，仅修正挂载卷 `/data` 属主后立即 `setpriv` 降权。镜像内置 `HEALTHCHECK`（web 用 curl 探测首页，executor 校验 `/proc/1/cmdline` 中的 `datax-executor.jar`），与 compose 健康检查一致。
- DataX 外置后升级数据同步插件/JDBC 驱动只需更新宿主机 `DATAX_HOME` 并重启 executor；代价是每台 executor 宿主机都需要准备同一版本的 DataX 目录。本 compose 为单机部署，若扩展多节点建议将 DataX 放到共享只读存储统一挂载。
- `datax-log/log-perf/tmp/job` 为 DataX 运行期写入目录，位于独立命名卷，不污染宿主机 `/opt/datax/log`；清理时执行 `docker volume rm`（先停容器）或将目录清空即可。
- 构建期代理仅通过 `--build-arg` 使用，不写入镜像 `ENV`，运行时容器不走上网代理。
- admin 连接 MySQL 的 JDBC URL 固定带 `allowPublicKeyRetrieval=true&useSSL=false`，避免 MySQL 8.4 重启后 `caching_sha2_password` 认证缓存失效导致 `Public Key Retrieval is not allowed`。
- `DATAX_JOB_ACCESS_TOKEN` 必填且 admin/executor 必须一致，空值会导致登录签发 JWT 失败。
- 执行器以 compose 服务名 `datax-executor` 注册到 admin（`DATAX_JOB_EXECUTOR_IP=datax-executor`），`job_registry` / `job_group.address_list` 中保存的是 `datax-executor:29999` 而非容器 IP；容器被重建或重启导致 IP 变化后仍可正常调度。
- executor 启动时若 admin 尚未监听，注册会失败并在 30s 心跳周期后自动重试；admin 端 `JobRegistryMonitorHelper` 也会按周期把注册结果同步到 `job_group.address_list`，首次部署到可调度约需 30~60s。
- 若宿主机需代理才能访问 Docker Hub / 镜像源，除 `daemon.json` 的 `registry-mirrors` 外，还需为 dockerd 配置系统级代理（如 `/etc/systemd/system/docker.service.d/http-proxy.conf` 设置 `HTTP_PROXY/HTTPS_PROXY`，并 `systemctl daemon-reload && systemctl restart docker`）；`daemon.json` 的 `proxies` 只作用于容器，不作用于 dockerd 自身拉镜像。
- 本仓库的 WSL 环境在最后一个客户端退出后约 8 秒回收，容器随之暂停；再次进入 WSL 且 `docker` 服务启动后，带 `restart: unless-stopped` 的容器会自动恢复（恢复后容器 IP 可能变化，但不影响基于服务名的调度）。
