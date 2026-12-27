# datax-web 完整测试用例集（WSL 专用）

## 0. 安全红线与测试边界

- **禁止连接 19.143 上的任何数据库**：测试脚本 `guard()` 对所有 SQL、DataX job JSON、HTTP URL 做硬拦截，出现 `19.143` 立即抛异常；同时校验所有 JDBC host 仅允许 `127.0.0.1` / `localhost` / `::1`。
- **所有测试在 WSL `Debian-I` 内完成**：目标为 WSL MySQL `127.0.0.1:3306/datax_web_test`、WSL DataX `/opt/datax`、WSL 后端 `http://127.0.0.1:8080`。
- 测试数据独立放在 `datax_web_test`，由脚本每次运行前 drop/recreate，不碰业务库 `appdb`，不碰 Windows 侧任何数据库。
- 套件位于仓库 `tests/` 目录：夹具在 `tests/fixtures/`；建表基线直接读取仓库 `bin/db/datax_web.sql`，前端契约直接扫描仓库 `web/src/api/*.js`，不保留易漂移的副本。

## 1. 环境与一键执行

| 组件 | 位置 | 说明 |
|---|---|---|
| 测试脚本 | `tests/run_tests.py` | Python 3 标准库，无第三方依赖；路径以脚本自身位置为基准 |
| 用例文档 | `tests/TEST_CASES.md` | 本文件 |
| 执行报告 | `tests/TEST_REPORT.md` | 每次运行自动覆盖；`TEST_REPORT` 可改输出路径 |
| 测试夹具 | `tests/fixtures/` | `ai_api.sql`（AI 扩展表 DDL）、`controller_endpoints.txt`（Controller 映射快照） |
| 建表基线 | `bin/db/datax_web.sql` | 仓库单一来源，setup 时与 `ai_api.sql` 一并导入 |
| 前端源码 | `web/src/api/*.js` | FE 契约用例直接扫描仓库源码 |
| 任务 JSON | `tests/jobs/` | 运行时自动生成（已 gitignore），全部指向 `127.0.0.1` |
| 后端 jar | `/root/tests/datax-admin.jar` | 不入库；由仓库源码编译后复制（可用 `DATAX_ADMIN_JAR` 覆盖） |
| 后端运行时 | `/opt/jdk11/bin/java` | Spring Boot 2.1.4 + Groovy 不兼容 JDK 21，必须用 JDK 11 |
| 启动脚本 | `tests/start-backend.sh` | 仅连 WSL 本地库，已带 `allowPublicKeyRetrieval=true` 与 `--datax.job.accessToken` |
| 端点快照脚本 | `tests/gen_endpoints.sh` | 新增/修改 Controller 映射后刷新 `fixtures/controller_endpoints.txt` |

**正确启动方式（单次 WSL 会话内串行）**：WSL 发行版在最后一个客户端退出后约 8 秒回收，会把后台 java 进程一并带走，因此后端与测试必须在同一次 `wsl` 调用内执行。参考包装脚本逻辑（`REPO` 为仓库在 WSL 内的挂载路径）：

```bash
REPO=/mnt/d/MyHome/Documents/workspace/datax-web
"$REPO/tests/start-backend.sh" > /tmp/datax-backend.log 2>&1 &
BPID=$!
for i in $(seq 1 45); do curl -s -o /dev/null -m 2 http://127.0.0.1:8080/ai/v1/health && break; sleep 2; done
python3 "$REPO/tests/run_tests.py"
kill $BPID
```

后端未启动时，14 条后端/AI API 用例自动 `SKIP`，其余照常执行。完整环境变量与维护说明见 `tests/README.md`。

## 2. 用例覆盖矩阵（7 类 × 4 模块，共 40 条）

| 模块 | 正向流程 | 反向异常 | 边界值 | 空值 | 唯一性 | 权限越权 | 兼容性 | 小计 |
|---|---|---|---|---|---|---|---|---|
| 后端数据库 DB | 01,02,10 | 04 | 05,06 | 07 | 03 | 09 | 08 | 10 |
| 同步任务 SYNC | 01,02,08 | 05,06,07,09 | 04,12 | 03 | 08 | 09 | 10,11 | 12 |
| 后端/AI API | 01,05,06,07,10,12,13 | 02,03,14 | 08 | 09 | — | 04,11 | — | 14 |
| 前端契约 FE | 01,02 | 03 | — | — | — | — | 04 | 4 |

> 同一编号可归入多个类别；完整可判定预期见第 3 节与自动生成的 `TEST_REPORT.md`。

## 3. 用例明细（每条均含可判定预期）

### 3.1 后端数据库（DB-01 ~ DB-10）

| 编号 | 类别 | 用例 | 可判定预期 |
|---|---|---|---|
| DB-01 | 正向 | 导入 `datax_web.sql` + `ai_api.sql` | `job_info`、`job_jdbc_datasource`、`job_log`、`job_user`、`job_template`、`job_role`、`ai_api_token`、`ai_audit_log` 全部存在 |
| DB-02 | 正向 | `ai_api_token` 字符集 | `information_schema.TABLES.TABLE_COLLATION` 以 `utf8mb4` 开头 |
| DB-03 | 唯一性 | 重复 `token_hash` | MySQL 报错 1062 |
| DB-04 | 反向异常 | `name` 插入 NULL | MySQL 报错 1048 |
| DB-05 | 边界值 | `name` 64 / 65 字符 | 64 成功，65 报 1406 |
| DB-06 | 边界值 | `scopes` 255 / 256 字符 | 255 成功，256 报 1406 |
| DB-07 | 空值 | `expire_at` 为 NULL | 插入成功，读回 `IS NULL = 1` |
| DB-08 | 兼容性 | 中文 + emoji 写入读回 | 读出字符串与写入完全一致 |
| DB-09 | 权限越权 | 只读账号 `test_ro` 读 `ai_api_token` | MySQL 报错 1142 |
| DB-10 | 正向 | 审计表写入与按 `token_id` 检索 | 查询返回 1 条 |

### 3.2 同步任务（SYNC-01 ~ SYNC-12）

| 编号 | 类别 | 用例 | 可判定预期 |
|---|---|---|---|
| SYNC-01 | 正向 | streamreader → streamwriter | 退出码 0，3 条记录 |
| SYNC-02 | 正向 | WSL MySQL → MySQL 全字段同步 | 退出码 0，`sync_dst` 3 行 |
| SYNC-03 | 空值 | 空源表同步 | 退出码 0，`sync_dst` 0 行 |
| SYNC-04 | 边界值 | NULL / 中文 / emoji 同步 | `note IS NULL` 行数=1，emoji 行=1 |
| SYNC-05 | 反向异常 | job JSON 不存在 | 非零退出 |
| SYNC-06 | 反向异常 | 非法 JSON | 非零退出 |
| SYNC-07 | 反向异常 | 不存在的 reader 插件 | 非零退出 |
| SYNC-08 | 唯一性 | 同一任务连续执行两次 | 两次均成功且目标表保持 3 行（幂等） |
| SYNC-09 | 权限越权 | 只读账号执行 mysqlwriter | 非零退出，写入被拒 |
| SYNC-10 | 兼容性 | channel=4 多通道并发 | 退出码 0 |
| SYNC-11 | 兼容性/安全 | 扫描所有 job JSON | 无 `19.143`，JDBC host 仅 `127.0.0.1` |
| SYNC-12 | 边界值 | 总 bps 限速未配 `core.json` 单 channel 限速 | 非零退出且报 `Framework-03` |

### 3.3 后端与 AI API（API-01 ~ API-14）

| 编号 | 类别 | 用例 | 可判定预期 |
|---|---|---|---|
| API-01 | 正向 | 有效 `X-API-Token` 调 `/ai/v1/health` | HTTP 200 |
| API-02 | 反向异常 | 无 token 调 `/ai/v1/health` | HTTP 401 |
| API-03 | 反向异常 | 错误 token 调 `/ai/v1/health` | HTTP 401 |
| API-04 | 权限越权 | read-only token 调 `POST /ai/v1/jobs/generate` | HTTP 401/403 |
| API-05 | 正向 | `POST /ai/v1/tokens` + `GET /ai/v1/tokens` | 均 HTTP 200 |
| API-06 | 正向 | `GET /ai/v1/schema` | HTTP 200，响应非空 |
| API-07 | 正向 | `POST /api/auth/login`（带 `rememberMe`）取 JWT 后调 `/api/job/pageList` | 登录 200，`content.data` 为 `Bearer ...` JWT、`content.roles` 含 `ROLE_ADMIN`，携带该 JWT 调分页 200 |
| API-08 | 边界值 | `pageNum=0 / -1`、`length=100000 / 0`（使用 `content.data` 的 JWT） | 均不返回 5xx |
| API-09 | 空值 | `POST /api/auth/login` 空请求体 | 按项目 `ReturnT` 约定返回业务失败码 `code=500` + 提示文案（HTTP 状态 200，前端 `request.js` 按 `code` 判定），响应不含堆栈 |
| API-10 | 正向 | 调用后 `ai_audit_log` 落库 | 新增 ≥2 条 |
| API-11 | 权限越权 | 仅持 AI token 调 `/api/job/pageList` | HTTP 403（AI Token 不能替代前端 JWT） |
| API-12 | 正向 | `GET /api/routes`（JWT）+ `GET /api/roles`（JWT） | 均 HTTP 200 且 `code=200`；routes 含「任务管理」「用户管理」等菜单节点，roles 至少含 `ROLE_ADMIN`、`ROLE_USER` |
| API-13 | 正向 | 角色 CRUD：`POST /api/role` → `GET /api/roles` → `PUT /api/role/{id}` → `DELETE /api/role/{id}` | 新增返回 `id` 与自动生成的 `ROLE_` 前缀 key、`routes` 回读一致；修改持久化生效；删除后列表不再包含该角色 |
| API-14 | 反向异常 | 角色接口约束：无 JWT / 空名称 / 重复 key / 修改 key / 删除被用户占用的角色 | 无 JWT 返回 HTTP 401/403；业务错误均返回 `code=500`；不产生脏数据、内置 `ROLE_ADMIN` 不被删除 |

### 3.4 前端契约（FE-01 ~ FE-04）

| 编号 | 类别 | 用例 | 可判定预期 |
|---|---|---|---|
| FE-01 | 正向 | 前端 `web/src/api/*.js` 模块齐全 | ≥10 个模块 |
| FE-02 | 正向 | 前端 URL 与后端 Controller 端点匹配 | 所有 URL 主路径均能在 `fixtures/controller_endpoints.txt` 找到映射（含 `role.js` 的 `/routes`、`/roles`、`/role`、`/role/${id}`）；改动 Controller 后需先跑 `gen_endpoints.sh` 刷新快照 |
| FE-03 | 反向异常/安全 | 前端源码扫描 `19.143` | 0 命中 |
| FE-04 | 兼容性 | `api/` 与 `/api/` 双写法 | 后端有 `/api/` 映射且前端两种写法并存 |

## 4. 已确认发现（工程视角）

| 级别 | 位置 | 问题 | 状态/处理 |
|---|---|---|---|
| ✅ 已修复（原 P1） | `web/src/api/role.js` / 后端 | `/routes`、`/roles`、`/role`、`/role/${id}` 原先在后端无任何映射（FE-02 失败） | 已补齐 `RoleController`：新增 `job_role` 表与内置角色、`JobRole` 实体扩展、`JobRoleMapper`；前端 `role.vue` 改为按 `ReturnT.content` 取数并用 `id` 编辑/删除。FE-02 已通过 |
| 🟠 P2 | `application.yml` + `datax-admin.jar` | `datax.job.accessToken` 默认为空，登录成功回调签发 JWT 时可能 NPE；登录请求体必须带 `rememberMe` 字段，否则 `JWTAuthenticationFilter.successfulAuthentication` NPE → 403 | 部署配置显式设置 `datax.job.accessToken`；前端登录保持传 `rememberMe` |
| 🟠 P2 | `/opt/datax/conf/core.json` | 仅设置 job 级 `setting.speed.byte` 而不配 `core.transport.channel.speed.byte` 会报 `Framework-03` | 需要总限速时同步配置单 channel 限速，或只用 `speed.channel` |
| 🟠 P2 | 运行环境 | Spring Boot 2.1.4 自带 Groovy 与 JDK 21 不兼容，须 JDK 8/11 | WSL 已装 Temurin 11 JRE 于 `/opt/jdk11`；Windows 编译用 `D:\Tools\OpenJDK\jdk1.8.0_231` |
| ℹ️ P3（观察项） | `JWTAuthenticationFilter` / 全局 `ReturnT` | 鉴权失败（空请求体、错误密码）统一返回 HTTP 200 + 业务 `code=500`，不是 REST 语义的 401/400；前端确实按 `code` 处理，功能不受影响 | 若后续有网关/监控按 HTTP 状态码判断错误，建议改为 401 并保留 body；否则维持现状即可 |

### 4.1 本次补齐 RoleController 的改动清单

| 文件 | 变更 |
|---|---|
| `datax-admin/.../entity/JobRole.java` | 扩展为 `id` / `roleKey`（列 `role_key`，JSON 字段名 `key`）/ `name` / `description` / `routesJson`（列 `routes`）+ 瞬态 `routes` 列表 |
| `datax-admin/.../mapper/JobRoleMapper.java` | 新增，继承 MyBatis-Plus `BaseMapper<JobRole>` |
| `datax-admin/.../controller/RoleController.java` | 新增，实现 `/api/routes`、`/api/roles`、`POST /api/role`、`PUT /api/role/{id}`、`DELETE /api/role/{id}` |
| `bin/db/datax_web.sql` | 末尾追加 `job_role` 建表语句与内置角色 `ROLE_ADMIN`、`ROLE_USER` |
| `web/src/views/permission/role.vue` | 按 `ReturnT.content` 取 routes/roles/新增与修改结果；编辑、删除改用数值 `id` |

接口行为要点：
- `PUT/DELETE /api/role/{id}` 路径参数为数值主键 `id`（`role.vue` 已对应调整）。
- 新增时 `key` 留空会按名称自动生成 `ROLE_` 前缀标识（如「测试角色WSL」→ `ROLE_WSL`）；纯中文名则用随机后缀。
- 角色标识不允许修改（`job_user.role` 以标识关联）；已被用户占用的角色不允许删除。
- 授权 `routes` 以 JSON 数组原样存入 `job_role.routes`，回读为数组返回；`/api/routes` 给出与 `web/src/router/index.js` 一致的菜单树。
- **已有数据库升级**：需手工执行 `bin/db/datax_web.sql` 末尾的 `job_role` DDL（新库导入整份 SQL 即可）；并重新部署新编译的 `datax-admin-3.0.0.jar`。

## 5. 执行记录

- 最终**完整执行**（2026-12-27 09:10，单次 WSL 会话内启动后端并跑完 40 条）：**PASS 40 / FAIL 0 / SKIP 0**，`FE-02` 等原失败项全部通过。
- 本轮新增用例 API-12/13/14 覆盖 RoleController 的正向 CRUD 与反向约束；FE-02 在重新生成 `controller_endpoints.txt` 端点快照后通过。
- 测试脚本既有修正（非产品缺陷）：① 登录请求补 `rememberMe: 0`；② 按前端实际取值从 `response.content.data` 取 JWT（已含 `Bearer ` 前缀，直接放入 `Authorization`），修正 API-07/08；③ API-09 预期对齐项目既有 `ReturnT` 约定（HTTP 200 + `code=500` + 文案），并登记为 P3 观察项。
- 编译备忘：本机 `~/.m2/repository` 初为空，首次需联网（阿里云镜像）拉依赖；示例 `MAVEN_OPTS` 走本机代理，`mvn -s <aliyun-settings> -pl datax-admin -am package -DskipTests`。若离线执行，`-o` 会因 mirror id 与缓存不一致而失败，需带同一 settings 在线校验缓存。
- 复跑注意：① WSL 发行版在最后一个客户端退出后约 8 秒回收，后端必须与测试脚本在同一次 WSL 会话内启动/运行；② MySQL 8.4 重启后认证缓存失效，JDBC URL 必须带 `allowPublicKeyRetrieval=true&useSSL=false`；③ 启动后端需显式传 `--datax.job.accessToken=<非空>`。
- **入库后复跑**（2026-12-27 09:18，从仓库 `tests/` 目录执行，单次 WSL 会话内启动后端并跑完 40 条）：**PASS 40 / FAIL 0 / SKIP 0**。脚本已改为以自身目录定位：建表基线读取仓库 `bin/db/datax_web.sql`，前端契约扫描仓库 `web/src/api/*.js`，端点快照由 `tests/gen_endpoints.sh` 生成；新增 `tests/README.md` 说明运行方式与环境变量；`tests/jobs/`、`__pycache__`、日志不入库，后端 jar 仍在 WSL 侧 `/root/tests/datax-admin.jar`（由 `DATAX_ADMIN_JAR` 指定）。
