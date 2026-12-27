# DataX-Web 用户手册

> 本文档适用于 datax-web（AI Ready · 一体化定制版），覆盖 DataX 安装、环境准备、数据库初始化、构建启动、开发流程、AI Ready API 与集群部署。项目功能与架构概览见 [README.md](README.md)。

## 目录

- [一、获取代码](#一获取代码)
- [二、安装 DataX](#二安装-datax)
- [三、环境要求](#三环境要求)
- [四、配置与初始化](#四配置与初始化)
- [五、构建与启动](#五构建与启动)
- [六、开发流程](#六开发流程)
- [七、AI Ready API](#七ai-ready-api)
- [八、启动成功](#八启动成功)
- [九、集群部署](#九集群部署)
- [Contact us](#contact-us)

# 一、获取代码

下载本仓库 `master` 分支或者 release 版本到本地。本仓库 fork 自 [WeiYe-Jing/datax-web](https://github.com/WeiYe-Jing/datax-web) 与 [WeiYe-Jing/datax-web-ui](https://github.com/WeiYe-Jing/datax-web-ui)，在其基础上做了父子任务树状展示、AI Ready 能力与前后端一体化等定制改进。

# 二、安装 DataX

* 方法一、直接下载 DataX 工具包：[DataX 下载地址](http://datax-opensource.oss-cn-hangzhou.aliyuncs.com/datax.tar.gz)

    下载后解压至本地某个目录，进入 bin 目录，即可运行同步作业：

    ```shell
    $ cd  {YOUR_DATAX_HOME}/bin
    $ python datax.py {YOUR_JOB.json}
    ```

    自检脚本：

    ```shell
    python {YOUR_DATAX_HOME}/bin/datax.py {YOUR_DATAX_HOME}/job/job.json
    ```

* 方法二、下载 DataX 源码，自己编译：[DataX 源码](https://github.com/alibaba/DataX)

    (1)、下载 DataX 源码：

    ```shell
    $ git clone git@github.com:alibaba/DataX.git
    ```

    (2)、通过 maven 打包：

    ```shell
    $ cd  {DataX_source_code_home}
    $ mvn -U clean package assembly:assembly -Dmaven.test.skip=true
    ```

    打包成功，日志显示如下：

    ```text
    [INFO] BUILD SUCCESS
    [INFO] -----------------------------------------------------------------
    [INFO] Total time: 08:12 min
    [INFO] Finished at: 2015-12-13T16:26:48+08:00
    [INFO] Final Memory: 133M/960M
    [INFO] -----------------------------------------------------------------
    ```

    打包成功后的 DataX 包位于 `{DataX_source_code_home}/target/datax/datax/`，结构如下：

    ```shell
    $ cd  {DataX_source_code_home}
    $ ls ./target/datax/datax/
    bin     conf    job     lib     log     log_perf    plugin  script  tmp
    ```

* 配置示例：从 stream 读取数据并打印到控制台

    * 第一步、创建示例的配置文件（json 格式）

        可以通过命令查看配置模板：`python datax.py -r {YOUR_READER} -w {YOUR_WRITER}`

        ```shell
        $ cd  {YOUR_DATAX_HOME}/bin
        $ python datax.py -r streamreader -w streamwriter
        DataX (UNKNOWN_DATAX_VERSION), From Alibaba !
        Copyright (C) 2010-2015, Alibaba Group. All Rights Reserved.
        Please refer to the streamreader document:
            https://github.com/alibaba/DataX/blob/master/streamreader/doc/streamreader.md

        Please refer to the streamwriter document:
            https://github.com/alibaba/DataX/blob/master/streamwriter/doc/streamwriter.md

        Please save the following configuration as a json file and  use
            python {DATAX_HOME}/bin/datax.py {JSON_FILE_NAME}.json
        to run the job.

        {
            "job": {
                "content": [
                    {
                        "reader": {
                            "name": "streamreader",
                            "parameter": {
                                "column": [],
                                "sliceRecordCount": ""
                            }
                        },
                        "writer": {
                            "name": "streamwriter",
                            "parameter": {
                                "encoding": "",
                                "print": true
                            }
                        }
                    }
                ],
                "setting": {
                    "speed": {
                        "channel": ""
                    }
                }
            }
        }
        ```

        根据模板配置 json 如下：

        ```json
        # stream2stream.json
        {
          "job": {
            "content": [
              {
                "reader": {
                  "name": "streamreader",
                  "parameter": {
                    "sliceRecordCount": 10,
                    "column": [
                      {
                        "type": "long",
                        "value": "10"
                      },
                      {
                        "type": "string",
                        "value": "hello，你好，世界-DataX"
                      }
                    ]
                  }
                },
                "writer": {
                  "name": "streamwriter",
                  "parameter": {
                    "encoding": "UTF-8",
                    "print": true
                  }
                }
              }
            ],
            "setting": {
              "speed": {
                "channel": 5
              }
            }
          }
        }
        ```

    * 第二步：启动 DataX

        ```shell
        $ cd {YOUR_DATAX_DIR_BIN}
        $ python datax.py ./stream2stream.json
        ```

        同步结束，显示日志如下：

        ```text
        ...
        2015-12-17 11:20:25.263 [job-0] INFO  JobContainer -
        任务启动时刻                    : 2015-12-17 11:20:15
        任务结束时刻                    : 2015-12-17 11:20:25
        任务总计耗时                    :                 10s
        任务平均流量                    :              205B/s
        记录写入速度                    :              5rec/s
        读出记录总数                    :                  50
        读写失败总数                    :                   0
        ```

# 三、环境要求

- **JDK 8**（必须，不要用 JDK 11/17/21/25，jar 内 Groovy 2.5.6 会启动失败）
- **Maven 3.9+**（国内环境建议配置阿里云镜像）
- **MySQL**（初始化 `bin/db/datax_web.sql` 与 `bin/db/ai_api.sql`）
- **Node.js**（仅在开发或构建前端时需要；仅跑后端不需要）
- **Python 3**（供 DataX 的 `datax.py` 启动脚本使用，随 DataX 环境准备）

# 四、配置与初始化

## 4.1 准备环境变量

在仓库根目录创建 `.env`（已被 `.gitignore` 忽略，切勿提交），按以下键名填入本机值：

```bash
DB_HOST=
DB_PORT=
DB_DATABASE=
DB_USERNAME=
DB_PASSWORD=
MAIL_USERNAME=
MAIL_PASSWORD=
DATA_PATH=
DATAX_ADMIN_PORT=
EXECUTOR_PORT=
JSON_PATH=
PYTHON_PATH=
AI_ADMIN_TOKEN=
```

`application.yml` 全部使用 `${...}` 占位符，不保存任何本机路径或明文凭据。后文命令中的 `<DATA_PATH>`、`<JSON_PATH>`、`<PYTHON_PATH>` 均取自该配置。

配置项含义（参考）：

- `DB_*`：MySQL 数据源连接信息（目前仅支持 MySQL）。
- `MAIL_USERNAME` / `MAIL_PASSWORD`：邮件告警发送账号；SMTP host、port 等其他项在 `application.yml` 中配置。
- `DATA_PATH`：应用运行与日志数据目录，启动时作为 `-Ddata.path` 传入。
- `DATAX_ADMIN_PORT` / `EXECUTOR_PORT`：admin 调度中心地址端口与 executor 执行器端口（默认分别对应 `28456` / `29999`；executor Web 端口为 `28081`）。
- `JSON_PATH` / `PYTHON_PATH`：DataX 任务 JSON 临时文件目录与 `datax.py` 脚本路径；如果系统配置了 `DATAX_HOME` 环境变量，这两项可不配，日志文件与临时 JSON 会存放在环境变量路径下。
- `AI_ADMIN_TOKEN`：AI API 初始引导 Token（正式 Token 签发后可移除）。

执行器 `datax.job` 参数通用说明（具体默认值以本仓库 `application.yml` 与启动命令为准）：

- `admin.addresses`：admin 部署地址，集群部署存在多个地址时用逗号分隔；执行器使用该地址进行心跳注册与任务结果回调。
- `appname`：执行器 AppName，同一执行器集群内需保持一致，是心跳注册的分组依据。
- `ip`：默认为空表示自动获取 IP；多网卡时可手动指定，该 IP 不绑定 Host，仅作通信用途。
- `port`：执行器 Server 端口，单机部署多个执行器时需配置不同端口。
- `logpath`：执行器运行日志存储路径，需要读写权限。
- `logretentiondays`：执行器日志保存天数，大于等于 3 时生效；`-1` 关闭自动清理。
- `jsonpath` / `pypath`：DataX JSON 临时文件保存路径与 DataX 启动脚本地址（例如 `xxx/datax/bin/datax.py`）。

## 4.2 初始化数据库

依次执行 `bin/db/datax_web.sql` 和 `bin/db/ai_api.sql`。

- `datax_web.sql`：基础库表与初始化数据（老版本更新语句中带有指定库名，执行前确认目标库）。
- `ai_api.sql`：AI Ready 扩展表（`ai_api_token`、`ai_audit_log`）。
- 已有库升级到本分支时，需补执行 `bin/db/datax_web.sql` 末尾的 `job_role` 建表语句与内置角色 `ROLE_ADMIN` / `ROLE_USER` 种子数据。

# 五、构建与启动

## 5.1 开发模式（前后端分别运行）

```bash
# 终端 1：admin（28456）
set -a && source .env && set +a
"$JAVA_HOME/bin/java" -Dserver.port=28456 -Ddata.path="$DATA_PATH" \
  -jar datax-admin/target/datax-admin-2.1.2.jar

# 终端 2：executor（Web 28081 / RPC 29999）
"$JAVA_HOME/bin/java" -Dserver.port=28081 -Ddata.path="$DATA_PATH" \
  -Ddatax.admin.port=28456 -Dexecutor.port=29999 \
  -Djson.path="$JSON_PATH" -Dpython.path="$PYTHON_PATH" \
  -jar datax-executor/target/datax-executor-2.1.2.jar

# 终端 3：前端 dev server（8082，/api/** 代理到 28456）
cd web && npm run dev
```

浏览器打开 `http://localhost:8082`。

**IDE 启动**：在 IDE 中分别运行 `DataXAdminApplication` 与 `DataXExecutorApplication`（确保 JDK 8 与 `.env` 环境变量已加载）。

## 5.2 生产模式（单 jar 一体化）

```bat
:: 先停止运行中的 admin 进程（executor 可保持在线）
build.bat
```

`build.bat` / `build.sh` 自动完成：构建 `web` 并校验 `dist/index.html` → 清空并重建 `datax-admin/src/main/resources/static` → 拷入新产物 → `mvn -B -pl datax-admin -am package -DskipTests`。随后启动 admin：

```bash
set -a && source .env && set +a
"$JAVA_HOME/bin/java" -Dserver.port=28456 -Ddata.path="$DATA_PATH" \
  -jar datax-admin/target/datax-admin-2.1.2.jar
```

浏览器打开 `http://localhost:28456/`，同一个端口提供 UI、`/api/**` 与 `/ai/v1/**`。

> **构建约束**：修改 `web/` 后发版必须运行 `build.bat`（Linux/macOS 用 `build.sh`），不要直接执行 `mvn package`，否则打出的 admin jar 不含页面。`static/` 是编译产物，不纳入版本管理；旧 `datax-web-ui` 目录仅作只读归档，严禁双写。

**参考文档**：
- [上游 Linux 环境部署文档](https://github.com/WeiYe-Jing/datax-web/blob/master/doc/datax-web/datax-web-deploy.md)
- [上游开发环境 Debug 文档](https://github.com/WeiYe-Jing/datax-web/files/5082018/datax-web.Debug.pdf)

# 六、开发流程

1. 首次拉取代码后复制环境变量模板并填本机值：`.env`（不入库）；执行两个 SQL 初始化数据库。
2. 前端调试：在 `web/` 执行 `npm install`（国内建议配置 npm 镜像）后 `npm run dev`，通过 `http://localhost:8082` 访问，`/api/**` 自动代理到本机 admin 28456。
3. 后端调试：用 JDK 8 启动 admin 与 executor，或直接在 IDE 中运行；前端改动不需要重启后端。
4. 发版：停掉运行中的 admin（executor 可保持在线），运行 `build.bat` / `build.sh` 生成最新 `static/` 并打出单 jar；只提交 `web/` 源码与后端代码，不提交 `static/`、`web/dist/`、`web/node_modules/` 和 `.env`。

# 七、AI Ready API

`/ai/v1/**` 使用独立认证过滤链，不改动前端 `/api/**` 的 JWT 链路。

- 认证头：`X-API-Token: <token>`（也支持 `Authorization: Bearer <token>`）
- Token 只保存 SHA-256 哈希，明文仅在创建时返回一次；scope：`read`、`job:write`、`job:execute`、`log:write`、`token:manage`
- 每次调用写入 `ai_audit_log`；`GET /ai/v1/schema` 返回含 `x-scope` 标注的 OpenAPI 3 文档

| 端点 | 用途 | scope |
|---|---|---|
| `GET /ai/v1/schema` | 能力自描述 | `read` |
| `GET /ai/v1/health` | 健康检查 | `read` |
| `GET /ai/v1/jobs` `/jobs/{id}` | 任务列表/详情 | `read` |
| `POST /ai/v1/jobs/generate` | 生成 DataX JSON + Cron 预览；`confirm=true` 才写库 | `job:write` |
| `POST /ai/v1/jobs/{id}/start\|stop\|trigger` | 启停 / 立即触发 | `job:execute` |
| `GET /ai/v1/logs` `/logs/{logId}/content` | 日志列表 / 读取执行器日志正文 | `read` |
| `GET /ai/v1/executors` | 执行器与在线节点 | `read` |
| `POST/GET /ai/v1/tokens`、`DELETE /ai/v1/tokens/{id}` | 签发 / 列出 / 吊销 Token | `token:manage` |

引导方式：在 `.env` 设置 `AI_ADMIN_TOKEN` 后重启 admin，用它调用 `/ai/v1/tokens` 签发正式 Token，之后可移除该变量。

```bash
curl -H "X-API-Token: <token>" "http://localhost:28456/ai/v1/jobs?size=3"
curl -X POST -H "X-API-Token: <token>" -H "Content-Type: application/json" \
  -d '{"jobDesc":"订单同步","jobCron":"0 0 2 * * ?","jobGroup":1,"readerDatasourceId":1,"readerTables":["t_order"],"writerDatasourceId":2,"writerTables":["ods.t_order"]}' \
  http://localhost:28456/ai/v1/jobs/generate
```

# 八、启动成功

- 生产模式（单 jar）：打开 `http://localhost:28456/`
- 开发模式：打开 `http://localhost:8082/`

默认管理员用户名：`admin`（密码以初始化脚本及实际环境配置为准）。

上游界面示例（dashboard）：

![dashboard](https://datax-web.oss-cn-hangzhou.aliyuncs.com/doc/dashboard.png)

# 九、集群部署

- 调度中心、执行器支持集群部署，提升调度系统灾备能力与可用性。

* 1. 调度中心集群：

    DB 配置保持一致；<br>
    集群机器时钟保持一致（单机集群忽略）；<br>

* 2. 执行器集群：

    执行器回调地址（`admin.addresses`）需要保持一致；执行器根据该配置进行执行器自动注册等操作。

    同一个执行器集群内 AppName（`executor.appname`）需要保持一致；调度中心根据该配置动态发现不同集群的在线执行器列表。

# Contact us

### QQ 交流群

![QQ群](https://datax-web.oss-cn-hangzhou.aliyuncs.com/doc/qrcode.png)
