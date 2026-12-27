# DataX-Web（AI Ready · 一体化定制版）

[![Java](https://img.shields.io/badge/Java-8-orange.svg)](https://www.oracle.com/java/)
[![Spring Boot](https://img.shields.io/badge/Spring%20Boot-2.1.4-green.svg)](https://spring.io/projects/spring-boot)
[![Vue](https://img.shields.io/badge/Vue-2.6-42b883.svg)](https://vuejs.org/)
[![License](https://img.shields.io/badge/License-GPL%20v3-blue.svg)](LICENSE)

DataX-Web 是一个基于 DataX 的分布式数据同步调度平台，提供可视化任务配置、定时调度、执行器集群管理与日志监控。
本项目 fork 自以下两个开源项目，在其基础上做深度定制与合并维护：

| 角色 | 上游项目 | 地址 |
|---|---|---|
| 后端调度与任务管理 | `WeiYe-Jing/datax-web` | https://github.com/WeiYe-Jing/datax-web |
| 前端 UI 基础框架 | `WeiYe-Jing/datax-web-ui` | https://github.com/WeiYe-Jing/datax-web-ui |

在此基础上，本分支做了三项关键改进：

1. **父子任务树状展示**：任务管理页按父子树形结构展示，支持层级缩进与展开/折叠、服务端全量排序、父任务关系维护，操作列直出「执行 / 日志 / 添加 / 编辑 / 删除」，解决子任务在平铺列表中难以定位的问题。
2. **AI Ready 能力**：新增独立 `/ai/v1/**` 命名空间，提供 `X-API-Token` 认证（scope 权限 + 审计日志）、OpenAPI 3 能力描述、任务生成预览（dry-run）、启停/触发、日志查询与执行器状态，不动原有前端 JWT 链路。
3. **前后端一体化目录**：前端源码通过 `git subtree` 并入本仓库 `web/`，构建时由一键脚本编译到 `datax-admin/src/main/resources/static/`，一个仓库管全栈、一个 admin jar 同时提供页面与 API，消除源码与静态产物版本漂移。

## 目录

- [主要功能](#主要功能)
- [架构与目录结构](#架构与目录结构)
- [技术栈](#技术栈)
- [环境要求](#环境要求)
- [用户手册](#用户手册)
- [修改日志](#修改日志)
- [许可证](#许可证)

---

## 主要功能

**数据源与任务配置**
- 数据源统一管理，支持 RDBMS、Hive、HBase、ClickHouse、MongoDB 等；RDBMS 支持批量生成同步任务。
- 任务模板、JSON 脚本可视化构建、批量创建任务；支持 DataX / Shell / Python / PowerShell 任务。
- 调度配置（Cron）、路由策略、阻塞策略、失败重试、子任务父子关系维护。

**任务管理与运维**
- 父子树形任务列表：层级缩进、自定义 `>` 展开箭头、展开/折叠全部、按 ID / 任务名称 / 所属项目服务端全量排序。
- 行内操作：执行、日志、添加（自动带入当前行作为父任务）、编辑、删除；弹窗中按「父任务」维度维护关系，自动排除自身及后代。
- 实时查看抽取日志与执行进度、终止运行中的 DataX 进程；执行器资源监控、用户与项目管理。

**AI 集成**
- 独立 Token 认证与权限域隔离、全量调用审计、OpenAPI 3 自描述。
- 任务生成预览与确认两步提交、任务启停/立即触发、日志列表与正文读取、执行器与在线节点查询。

## 架构与目录结构

```text
┌──────────────────────────────────────────────────────────────────┐
│  浏览器                                                          │
│  ├─ 开发期：http://localhost:8082  (web dev server + HMR)        │
│  └─ 部署期：http://localhost:28456  (admin jar 内置静态资源)      │
└───────────────┬──────────────────────────────────────────────────┘
                │ /api/** (JWT)      /ai/v1/** (X-API-Token)
                ▼
┌──────────────────────────────────────────────────────────────────┐
│  datax-admin  (28456) — 控制面单体                                │
│  ├─ 静态资源：src/main/resources/static/  ← web/dist 编译产物     │
│  ├─ 前端链路：JWT 认证 + 任务/数据源/日志/调度管理                 │
│  └─ AI 链路：独立过滤链 + Token/scope/审计 + OpenAPI 3            │
└───────────────┬──────────────────────────────────────────────────┘
                │ Hessian / Netty RPC (29999)
                ▼
┌──────────────────────────────────────────────────────────────────┐
│  datax-executor  (Web 28081 / RPC 29999) — 执行面                │
│  └─ python datax.py -p <json>  →  外部 DataX 引擎                 │
└──────────────────────────────────────────────────────────────────┘
```

架构模式：**构建分离、部署一体化**。后端是 Maven 多模块分层，前端在 `web/` 独立构建后静态嵌入 admin jar；admin（含 UI）与 executor 为控制面/执行面双进程。

```text
datax-web/                              # 唯一主干仓库
├── pom.xml                             # Maven 多模块
├── build.bat / build.sh                # 一键发版：前端构建 → 刷新 static → 打 jar
├── dev.bat                             # 开发启动命令速查
├── .env                                # 本机环境变量（gitignore，不入库）
├── web/                                # 前端源码（subtree 导入，保留原历史）
│   ├── src/  public/  package.json  vue.config.js
│   └── node_modules/  dist/            # 均 gitignore
├── bin/db/
│   ├── datax_web.sql                   # 基础库表
│   └── ai_api.sql                      # AI Token 与审计表
├── datax-admin/
│   ├── pom.xml
│   └── src/main/resources/
│       ├── application.yml             # 全部本机配置用 ${...} 环境变量占位符
│       ├── ai/openapi3.json            # AI API 的 OpenAPI 3 描述
│       └── static/                     # 前端编译产物，由 build 脚本生成，不入库
├── datax-executor/                     # 执行器模块
├── datax-core/                         # RPC 契约与核心调度
├── datax-rpc/                          # RPC 通信
└── datax-assembly/                     # 打包装备
```

## 技术栈

| 层 | 技术 |
|---|---|
| 后端 | Java 8（必须，Groovy 2.5.6 仅兼容 JDK8）、Spring Boot 2.1.4、MyBatis-Plus 3.3.1、Maven 多模块、XXL-JOB 衍生调度、Hessian/Netty RPC、MySQL |
| 前端 | Vue 2.6、Element-UI 2.15.14、vue-cli 3.5、sass 1.32.13、Node.js + `--openssl-legacy-provider` |
| AI API | OpenAPI 3、X-API-Token / Bearer、SHA-256 Token 哈希、scope 权限域、审计表 |
| 部署 | 单 admin jar（内置 UI）+ 单 executor jar，无需 Nginx |

## 环境要求

- **JDK 8**（不要用 JDK 11/17/21/25，jar 内 Groovy 2.5.6 会启动失败）
- **Maven 3.9+**（国内环境建议配置阿里云镜像）
- **MySQL**（初始化 `bin/db/datax_web.sql` 与 `bin/db/ai_api.sql`）
- **Node.js**（仅在开发或构建前端时需要；仅跑后端不需要）

## 用户手册

安装 DataX、配置环境变量、初始化数据库、构建与启动（开发模式 / 生产模式单 jar）、开发流程、AI Ready API 使用及集群部署等详细说明，请阅读 **[用户手册（userGuid.md）](userGuid.md)**。

## 修改日志

# v-3.0.0 — AI Ready 与前后端一体化（重大版本）
本次为架构级升级：引入 AI API 能力、重做任务父子关系展示、合并前后端为单仓库单 jar 交付

### 新增

1. 任务管理页按父子任务树形展示，支持层级缩进、展开折叠、按 ID / 任务名称 / 所属项目全量排序与父任务关系维护；
2. 操作列展开为执行、日志、添加、编辑、删除，行内添加自动带入当前父任务；
3. 新增 AI Ready API，支持 API Token 认证、权限域隔离与调用审计；
4. 支持 AI 生成任务预览、任务启停与立即触发、日志查询、执行器状态查询及 OpenAPI 3 能力描述；
5. 前端源码并入后端仓库，提供一键构建脚本，单个 admin jar 同时提供页面与 API。

### 升级：

1. 本机配置统一改为环境变量占位符，不再入库保存路径与凭据；
2. 前端适配 Node 22 构建环境；
3. README 按 GitHub 标准中文格式整理，补充上游 fork 说明与部署流程。

### 修复：

1. 修复单 jar 部署时页面与静态资源被 AI 认证过滤器拦截的问题。

# v-2.1.2

### 新增

1. 添加项目管理模块，可对任务分类管理；
2. 对RDBMS数据源增加批量任务创建功能，选择数据源，表即可根据模板批量生成DataX同步任务；
3. JSON构建增加ClickHouse数据源支持；
4. 执行器CPU.内存.负载的监控页面图形化；
5. RDBMS数据源增量抽取增加主键自增方式并优化页面参数配置；
6. 更换MongoDB数据源连接方式,重构HBase数据源JSON构建模块；
7. 脚本类型任务增加停止功能；
8. rdbms json构建增加postSql，并支持构建多个preSql，postSql；
9. 合并datax-registry模块到datax-rpc中；
10.数据源信息加密算法修改及代码优化；
11.时间增量同步支持更多时间格式；
12.日志页面增加DataX执行结果统计数据；

### 升级：

1. PostgreSql，SQLServer，Oracle 数据源JSON构建增加schema name选择；
2. DataX JSON中的字段名称与数据源关键词一致问题优化；
3. 任务管理页面按钮展示优化；
4. 日志管理页面增加任务描述信息；
5. JSON构建前端form表单不能缓存数据问题修复;
6. HIVE JSON构建增加头尾选项参数;

### 备注：
2.1.1版本不建议升级，数据源信息加密方式变更会导致之前已加密的数据源解密失败，任务运行失败。
如果需要升级请重建数据源，任务。

# v-2.1.1

### 新增

1. 添加HBase数据源支持，JSON构建可通过HBase数据源获取hbaseConfig，column；
2. 添加MongoDB数据源支持，用户仅需要选择collectionName即可完成json构建；
3. 添加执行器CPU.内存.负载的监控页面；
4. 添加24类插件DataX JSON配置样例
5. 公共字段（创建时间，创建人，修改时间，修改者）插入或更新时自动填充
6. 对swagger接口进行token验证
7. 任务增加超时时间，对超时任务kill datax进程，可配合重试策略避免网络问题导致的datax卡死。

### 升级：

1. 数据源管理对用户名和密码进行加密，提高安全性；
2. 对JSON文件中的用户名密码进行加密，执行DataX任务时解密
3. 对页面菜单整理，图标升级，提示信息等交互优化；
4. 日志输出取消项目类名等无关信息，减小文件大小，优化大文件输出，优化页面展示；
5. logback为从yml中获取日志路径配置

### 修复：

1. 任务日志过大时，查看日志报错，请求超时；

## 许可证

see [LICENSE](LICENSE)
