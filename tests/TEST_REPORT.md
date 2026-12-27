# WSL 测试执行报告

执行时间：2026-12-27 15:22:59
测试范围：仅 WSL 本机（MySQL 127.0.0.1:3306 / DataX /opt/datax / API http://127.0.0.1:8080）
安全约束：禁止连接 19.143 任何数据库；脚本内置硬拦截与白名单校验。

结果：**PASS 40 / FAIL 0 / SKIP 0**（共 40 条）
覆盖类别：兼容性、反向异常、唯一性、权限越权、正向流程、空值、边界值

| 编号 | 模块 | 类别 | 用例 | 预期 | 结果 | 实际 |
|---|---|---|---|---|---|---|
| DB-01 | 后端数据库 | 正向流程 | 导入 datax_web.sql + ai_api.sql 后核心表齐全 | job_info/job_jdbc_datasource/job_log/ai_api_token/ai_audit_log 等全部存在 | PASS | 共 18 张表，核心表齐全 |
| DB-02 | 后端数据库 | 正向流程 | AI Token 表使用 utf8mb4 字符集 | TABLE_COLLATION 以 utf8mb4 开头 | PASS | utf8mb4_0900_ai_ci |
| DB-03 | 后端数据库 | 唯一性 | 重复 token_hash 插入被唯一索引拦截 | 报 1062 Duplicate entry | PASS | MySQL 1062 已拦截 |
| DB-04 | 后端数据库 | 反向异常 | ai_api_token 缺少 NOT NULL 字段 name | 报 1048 Column 'name' cannot be null | PASS | MySQL 1048 已拦截 |
| DB-05 | 后端数据库 | 边界值 | Token name 长度 64/65 字符边界 | 64 成功，65 报 1406 | PASS | 64 通过 / 65 拒绝 |
| DB-06 | 后端数据库 | 边界值 | scopes 255/256 字符边界 | 255 成功，256 报 1406 | PASS | 255 通过 / 256 拒绝 |
| DB-07 | 后端数据库 | 空值 | expire_at 为 NULL 表示永不过期 | 插入成功且读回为 NULL | PASS | NULL 合法 |
| DB-08 | 后端数据库 | 兼容性 | utf8mb4 中文与 emoji 写入读回一致 | 读出内容与写入完全一致 | PASS | 油气井-😀-DataX |
| DB-09 | 后端数据库 | 权限越权 | 只读测试账号尝试读 ai_api_token | 报 1142 SELECT command denied | PASS | 越权读取被拒 (1142) |
| DB-10 | 后端数据库 | 正向流程 | AI 审计表可写入并按 token_id 检索 | 插入后查询返回 1 条 | PASS | 审计记录可查 |
| SYNC-01 | 同步任务 | 正向流程 | streamreader -> streamwriter 基础同步 | 退出码 0，读出 3 条，失败 0 | PASS | exit=0, 3 条记录 |
| SYNC-02 | 同步任务 | 正向流程 | WSL MySQL -> MySQL 同步 (mysqlreader/mysqlwriter) | 退出码 0，sync_dst 3 行且内容与 sync_src 一致 | PASS | sync_dst=3 行 |
| SYNC-03 | 同步任务 | 空值 | 空源表同步 | 退出码 0，目标表 0 行 | PASS | 空表同步成功，0 行 |
| SYNC-04 | 同步任务 | 边界值 | NULL / 中文 / emoji 字段同步一致性 | 目标表 note 为 NULL 的行数=1，emoji 与中文完整保留 | PASS | NULL=1, emoji=1, 中文保留 |
| SYNC-05 | 同步任务 | 反向异常 | 任务 JSON 文件不存在 | 非零退出，不产生静默成功 | PASS | exit=1 |
| SYNC-06 | 同步任务 | 反向异常 | 非法 JSON 语法 | 非零退出，报解析错误 | PASS | exit=1 |
| SYNC-07 | 同步任务 | 反向异常 | 不存在的 reader 插件 | 非零退出，报插件加载失败 | PASS | exit=1 |
| SYNC-08 | 同步任务 | 唯一性 | 同一同步任务重复执行两次结果幂等 | 两次执行均成功且目标表保持 3 行 | PASS | 2 次执行后 3 行 |
| SYNC-09 | 同步任务 | 权限越权 | 只读 MySQL 账号执行 mysqlwriter | 非零退出，写入被数据库拒绝 | PASS | exit=1, 写入被拒 |
| SYNC-10 | 同步任务 | 兼容性 | channel=4 多通道并发执行 | 退出码 0，4 channel 并发生效 | PASS | channel=4 通过 |
| SYNC-11 | 同步任务 | 兼容性 | 安全红线：所有任务 JSON 仅指向 WSL 本机 127.0.0.1 | 不含 19.143，且 host 均为 127.0.0.1 | PASS | 扫描 10 个任务文件，无外连 |
| SYNC-12 | 同步任务 | 边界值 | 总 bps 限速未配 core.json 单 channel 限速 | 退出码非 0，报 Framework-03（需配置 core.transport.channel.speed.byte） | PASS | exit=1, Framework-03 已确认 |
| API-01 | 后端/AI API | 正向流程 | 有效 X-API-Token 调用 /ai/v1/health | HTTP 200 | PASS | HTTP 200 |
| API-02 | 后端/AI API | 反向异常 | 无 Token 调用 /ai/v1/health | HTTP 401 | PASS | HTTP 401 |
| API-03 | 后端/AI API | 反向异常 | 错误 Token 调用 /ai/v1/health | HTTP 401 | PASS | HTTP 401 |
| API-04 | 后端/AI API | 权限越权 | read-only Token 调用 POST /ai/v1/jobs/generate | HTTP 403 或 401，不允许写操作 | PASS | HTTP 403 已拒绝 |
| API-05 | 后端/AI API | 正向流程 | Token 管理：创建 -> 列表 | 创建与列表均返回 200 | PASS | create/list 通过 |
| API-06 | 后端/AI API | 正向流程 | GET /ai/v1/schema 返回结构定义 | HTTP 200，返回非空 JSON | PASS | HTTP 200, 非空 |
| API-07 | 后端/AI API | 正向流程 | 前端登录取 JWT 后调用任务分页 /api/job/pageList | 登录返回 200 与 JWT，携带 JWT 调用 pageList 返回 200 | PASS | login 200 + pageList 200 |
| API-08 | 后端/AI API | 边界值 | 分页参数 pageNum=0 / length=100000 / 负数 | 不返回 500 | PASS | 3 组边界参数无 500 |
| API-09 | 后端/AI API | 空值 | POST /api/auth/login 空请求体 | 按 ReturnT 约定返回业务失败码 500 + 提示文案（HTTP 200，前端按 code 判定），无堆栈 | PASS | HTTP 200, code=500, msg=账号或密码错误 |
| API-11 | 后端/AI API | 权限越权 | 仅持 AI API Token 访问后台 /api/job/pageList | HTTP 403，AI Token 不能替代前端 JWT | PASS | HTTP 403 权限隔离生效 |
| API-10 | 后端/AI API | 正向流程 | 审计日志随 API 调用落库 | ai_audit_log 新增 >=2 条记录 | PASS | 审计记录 +2 |
| API-12 | 后端/AI API | 正向流程 | GET /api/routes 与 GET /api/roles | JWT 鉴权后 HTTP 200 且 code=200；routes 含菜单节点，roles 至少含 ROLE_ADMIN / ROLE_USER | PASS | routes=8, roles=['ROLE_ADMIN', 'ROLE_USER'] |
| API-13 | 后端/AI API | 正向流程 | 角色 CRUD：新增生成 key → 列表 → 修改 → 删除 | 新增返回 id/自动 key 且 routes 回读一致；修改持久化；删除后列表不含该角色 | PASS | id=3 key=ROLE_WSL 新增/改/删/回读一致 |
| API-14 | 后端/AI API | 反向异常 | 角色接口约束：无 JWT / 空名称 / 重复 key / 改 key / 删除被占用角色 | 无 JWT 返回 401/403；业务错误返回 code=500 且不产生脏数据、不删除内置角色 | PASS | 无JWT=403; 空名称/重复key/改key/删除占用角色 均被拒(code=500) |
| FE-01 | 前端 | 正向流程 | 前端 API 模块齐全 | 至少 10 个 web/src/api/*.js 文件 | PASS | 15 个 API 模块 |
| FE-02 | 前端 | 正向流程 | 前端请求 URL 与后端 Controller 端点契约匹配 | 提取的所有 URL 主路径均能在后端端点清单中找到对应映射 | PASS | 69 个 URL 全部匹配 |
| FE-03 | 前端 | 反向异常 | 前端源码不得出现 19.143 数据库地址 | 扫描 0 命中 | PASS | 0 命中 |
| FE-04 | 前端 | 兼容性 | 前端 api/ 与 /api/ 两种相对路径写法均受后端支持 | 后端存在 /api/ 映射且前端两种写法并存 | PASS | 双写法兼容 |
