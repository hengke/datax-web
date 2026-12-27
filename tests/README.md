# tests — WSL 专用端到端测试套件

本目录存放 datax-web 的完整测试资产：**用例定义（`TEST_CASES.md`）、可执行脚本（`run_tests.py`）、预期结果与最近一次执行报告（`TEST_REPORT.md`）**。所有用例均已在 WSL `Debian-I` 实测通过（PASS 40 / FAIL 0 / SKIP 0）。

## 目录结构

```text
tests/
├── README.md                     # 本文件：运行说明与维护约定
├── TEST_CASES.md                 # 40 条用例：编号、模块、类别、可判定预期
├── TEST_REPORT.md                # 最近一次执行的逐条实际结果（run_tests.py 自动生成）
├── run_tests.py                  # 测试执行器（Python 3 标准库，无第三方依赖）
├── start-backend.sh              # 在 WSL 内启动测试后端（JDK 11 + 本地 MySQL）
├── gen_endpoints.sh              # 从后端 Controller 源码刷新端点快照
├── fixtures/
│   ├── ai_api.sql                # AI Ready 扩展表 DDL（ai_api_token / ai_audit_log）
│   └── controller_endpoints.txt  # 后端 Controller 映射注解快照（FE-02 契约校验用）
└── jobs/                         # 运行时生成的任务 JSON，已 gitignore
```

- 建表基线 SQL 直接读取仓库 `bin/db/datax_web.sql`（单一来源，避免副本漂移）；
- 前端契约用例直接扫描仓库 `web/src/api/*.js`；
- 后端 jar、DataX 引擎、JDK 11 属运行环境，不入库。

## 安全红线

- **禁止连接 `19.143` 上的任何数据库**：`run_tests.py` 的 `guard()` 对所有 SQL、任务 JSON、HTTP 目标做硬拦截，出现 `19.143` 直接抛异常；`api_hostport()` 只允许 `127.0.0.1` / `localhost` / `::1`，所有 JDBC URL 固定为 `jdbc:mysql://127.0.0.1:3306/...`。
- 每次运行前 **drop 并重建** `datax_web_test`，不触碰业务库。
- **脚本不内置任何口令/Token**：`TEST_DB_PASSWORD`、`TEST_RO_PASSWORD`、`TEST_ADMIN_PASSWORD`、`DATAX_JOB_ACCESS_TOKEN` 全部由环境变量注入，未设置时 `start-backend.sh` / `run_tests.py` 直接报错退出；AI 测试 Token 每次运行随机生成。以下测试凭据仅用于本机 WSL 测试库，不得使用任何真实环境的口令。
- 测试范围仅限 WSL 本机：MySQL `127.0.0.1:3306`、DataX `/opt/datax`、后端 `http://127.0.0.1:8080`。

## 前置条件（WSL `Debian-I`）

| 组件 | 默认位置 / 要求 |
|---|---|
| 测试后端 jar | `/root/tests/datax-admin.jar`（可用 `DATAX_ADMIN_JAR` 覆盖；需由当前仓库源码编译，含最新接口） |
| JDK | `/opt/jdk11/bin/java`（Spring Boot 2.1.4 的 Groovy 不兼容 JDK 21；可用 `JAVA_BIN` 覆盖） |
| MySQL | 本机 127.0.0.1:3306，`root` 本地登录可用（socket 免密） |
| DataX | `/opt/datax/bin/datax.py`，可执行 Python 3（可用 `DATAX_HOME` 覆盖） |
| curl | 启动探活用 |
| 代理 | 如 WSL 内访问外网需走公司代理（本套件运行期不访问外网） |

## 一键执行

> WSL 发行版在最后一个客户端退出后约 8 秒回收，会连带杀掉后台 java 进程，因此**后端启动与测试必须在同一次 `wsl` 会话内串行完成**。

在 WSL 内执行（按实际仓库挂载路径调整 `REPO`）：

```bash
REPO=/mnt/d/MyHome/Documents/workspace/datax-web
# 以下 4 项无默认值，按本机 WSL 测试库实际情况填写并 export（不要提交到仓库）
export TEST_DB_PASSWORD='<datax_test 测试库口令>'
export TEST_RO_PASSWORD='<test_ro 只读测试账号口令>'
export TEST_ADMIN_PASSWORD='<测试库 admin 登录口令>'
export DATAX_JOB_ACCESS_TOKEN='<测试用 datax accessToken>'

"$REPO/tests/start-backend.sh" > /tmp/datax-backend.log 2>&1 &
BPID=$!
for i in $(seq 1 45); do
  curl -s -o /dev/null -m 2 http://127.0.0.1:8080/ai/v1/health && break
  sleep 2
done
python3 "$REPO/tests/run_tests.py"
rc=$?
kill "$BPID" 2>/dev/null || true
exit $rc
```

- 后端未启动时，14 条「后端/AI API」用例自动 `SKIP`，其余（DB/SYNC/FE）仍执行。
- 每次运行会重建 `tests/jobs/*.json` 并覆盖 `tests/TEST_REPORT.md`；可选环境变量：

| 变量 | 默认值 | 说明 |
|---|---|---|
| `TEST_API_BASE` | `http://127.0.0.1:8080` | 后端地址（仅允许本机） |
| `TEST_DB` | `datax_web_test` | 测试库名 |
| `TEST_DB_USER` / `TEST_DB_PASSWORD` | `datax_test` / **必填，无默认** | DataX 同步任务使用的 MySQL 测试账号（运行前按环境变量重建口令） |
| `TEST_RO_USER` / `TEST_RO_PASSWORD` | `test_ro` / **必填，无默认** | 只读越权测试账号 |
| `TEST_ADMIN_PASSWORD` | **必填，无默认** | 测试库 `admin` 登录口令；运行前用系统 libcrypt 生成 bcrypt 哈希写入测试库 |
| `DATAX_HOME` / `DATAX_PYTHON` | `/opt/datax` / `python3` | DataX 安装位置与 Python 解释器 |
| `DATAX_ADMIN_JAR` / `JAVA_BIN` | `/root/tests/datax-admin.jar` / `/opt/jdk11/bin/java` | 仅 `start-backend.sh` 使用 |
| `TEST_DATA_PATH` / `TEST_SERVER_PORT` | `/root/tests/data` / `8080` | 仅 `start-backend.sh` 使用（`data.path` 与后端端口） |
| `DATAX_JOB_ACCESS_TOKEN` | **必填，无默认** | 仅 `start-backend.sh` 使用；须显式非空，否则登录签发 JWT NPE |

## 更新后端端点快照

新增或修改 Controller 映射后，执行：

```bash
bash tests/gen_endpoints.sh
```

脚本从 `datax-admin/.../controller/*Controller.java` 与 `.../ai/controller/*Controller.java` 提取映射注解，重写 `tests/fixtures/controller_endpoints.txt`；随后将变更随代码一并提交。

## 已知环境注意点

1. 编译后端使用 JDK 8（`datax-admin` 目标字节码），运行时使用 JDK 11；不要用 JDK 21 启动 Spring Boot 2.1.4。
2. MySQL 8.4 重启后认证缓存失效，JDBC URL 必须带 `allowPublicKeyRetrieval=true&useSSL=false`（`start-backend.sh` 已内置）。
3. 登录请求必须带 `rememberMe` 字段；`datax.job.accessToken` 必须显式配置。
4. DataX 只配置任务级 `setting.speed.byte` 而未配置 `core.transport.channel.speed.byte` 会报 `Framework-03`（用例 SYNC-12 固化了该行为）。
