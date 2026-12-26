package com.wugui.datax.admin.ai.entity;

import lombok.Data;

import java.util.List;

/** AI 生成任务请求：支持数据源+表自动生成 DataX JSON，或直接提供 jobJson。 */
@Data
public class AiGenerateRequest {
    /** 任务名称（必填） */
    private String jobDesc;
    /** Cron 表达式（必填） */
    private String jobCron;
    /** 执行器 ID（必填） */
    private Integer jobGroup;
    /** 所属项目 ID */
    private Integer projectId;
    /** 路由策略，默认 FIRST */
    private String executorRouteStrategy;
    /** 阻塞策略，默认 SERIAL_EXECUTION */
    private String executorBlockStrategy;
    /** JobHandler，BEAN 类型默认 executorJobHandler */
    private String executorHandler;
    /** 任务类型，默认 BEAN */
    private String glueType;
    /** 任务负责人，默认 ai */
    private String author;
    /** 子任务 ID 串（逗号分隔） */
    private String childJobId;
    /** 失败重试次数 */
    private Integer executorFailRetryCount;
    /** 超时秒数 */
    private Integer executorTimeout;
    /** 自带 DataX JSON；提供时跳过 buildJobJson */
    private String jobJson;
    /** 读端数据源 ID */
    private Long readerDatasourceId;
    private List<String> readerTables;
    private List<String> readerColumns;
    /** 写端数据源 ID */
    private Long writerDatasourceId;
    private List<String> writerTables;
    private List<String> writerColumns;
    /** false=仅预览（默认），true=确认创建 */
    private boolean confirm;
}
