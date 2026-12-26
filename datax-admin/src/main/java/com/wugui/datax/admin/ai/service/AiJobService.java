package com.wugui.datax.admin.ai.service;

import com.wugui.datatx.core.biz.ExecutorBiz;
import com.wugui.datatx.core.biz.model.LogResult;
import com.wugui.datatx.core.biz.model.ReturnT;
import com.wugui.datax.admin.ai.entity.AiGenerateRequest;
import com.wugui.datax.admin.core.cron.CronExpression;
import com.wugui.datax.admin.core.scheduler.JobScheduler;
import com.wugui.datax.admin.core.thread.JobTriggerPoolHelper;
import com.wugui.datax.admin.core.trigger.TriggerTypeEnum;
import com.wugui.datax.admin.dto.DataXJsonBuildDto;
import com.wugui.datax.admin.entity.JobGroup;
import com.wugui.datax.admin.entity.JobInfo;
import com.wugui.datax.admin.entity.JobLog;
import com.wugui.datax.admin.entity.JobRegistry;
import com.wugui.datax.admin.mapper.JobGroupMapper;
import com.wugui.datax.admin.mapper.JobInfoMapper;
import com.wugui.datax.admin.mapper.JobLogMapper;
import com.wugui.datax.admin.mapper.JobRegistryMapper;
import com.wugui.datax.admin.service.DataxJsonService;
import com.wugui.datax.admin.service.JobService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import java.text.ParseException;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** AI 任务能力：统一复用现有 Service/Mapper，不重复实现调度与执行逻辑。 */
@Service
public class AiJobService {

    @Autowired
    private JobService jobService;
    @Autowired
    private JobInfoMapper jobInfoMapper;
    @Autowired
    private JobLogMapper jobLogMapper;
    @Autowired
    private JobGroupMapper jobGroupMapper;
    @Autowired
    private JobRegistryMapper jobRegistryMapper;
    @Autowired
    private DataxJsonService dataxJsonService;

    public Map<String, Object> listJobs(int current, int size, String jobDesc,
                                        Integer jobGroup, Integer triggerStatus) {
        int page = Math.max(1, current);
        int limit = Math.min(200, Math.max(1, size));
        Map<String, Object> result = jobService.pageList(
                (page - 1) * limit, limit,
                jobGroup == null ? 0 : jobGroup,
                triggerStatus == null ? -1 : triggerStatus,
                jobDesc, null, 0, null, "id", "asc");
        Map<String, Object> out = new HashMap<>();
        out.put("current", page);
        out.put("size", limit);
        out.put("data", result.get("data") == null ? new ArrayList<>() : result.get("data"));
        out.put("total", result.get("recordsTotal") == null ? 0 : result.get("recordsTotal"));
        return out;
    }

    public JobInfo getJob(int id) {
        JobInfo job = jobInfoMapper.loadById(id);
        if (job == null) {
            throw new IllegalArgumentException("Job not found: " + id);
        }
        return job;
    }

    /** 预览或确认创建任务；confirm=false 时绝不写库。 */
    public Map<String, Object> generateJob(AiGenerateRequest req) {
        if (req == null) {
            throw new IllegalArgumentException("Request body is required");
        }
        if (req.getJobDesc() == null || req.getJobDesc().trim().isEmpty()) {
            throw new IllegalArgumentException("jobDesc is required");
        }
        if (req.getJobCron() == null || req.getJobCron().trim().isEmpty()) {
            throw new IllegalArgumentException("jobCron is required");
        }
        if (req.getJobGroup() == null || req.getJobGroup() <= 0) {
            throw new IllegalArgumentException("jobGroup is required");
        }
        List<String> nextTimes = nextTriggerTimes(req.getJobCron(), 3);

        String json = req.getJobJson();
        if ((json == null || json.trim().isEmpty())
                && req.getReaderDatasourceId() != null && req.getWriterDatasourceId() != null) {
            DataXJsonBuildDto dto = new DataXJsonBuildDto();
            dto.setReaderDatasourceId(req.getReaderDatasourceId());
            dto.setReaderTables(req.getReaderTables());
            dto.setReaderColumns(req.getReaderColumns());
            dto.setWriterDatasourceId(req.getWriterDatasourceId());
            dto.setWriterTables(req.getWriterTables());
            dto.setWriterColumns(req.getWriterColumns());
            json = dataxJsonService.buildJobJson(dto);
        }
        if (json == null || json.trim().isEmpty()) {
            throw new IllegalArgumentException("jobJson or reader/writer datasource ids are required");
        }

        JobInfo job = new JobInfo();
        job.setJobDesc(req.getJobDesc().trim());
        job.setJobCron(req.getJobCron().trim());
        job.setJobGroup(req.getJobGroup());
        job.setProjectId(req.getProjectId() == null ? 0 : req.getProjectId());
        job.setExecutorRouteStrategy(defaultIfBlank(req.getExecutorRouteStrategy(), "FIRST"));
        job.setExecutorBlockStrategy(defaultIfBlank(req.getExecutorBlockStrategy(), "SERIAL_EXECUTION"));
        job.setGlueType(defaultIfBlank(req.getGlueType(), "BEAN"));
        job.setExecutorHandler(defaultIfBlank(req.getExecutorHandler(), "executorJobHandler"));
        job.setChildJobId(req.getChildJobId());
        job.setExecutorFailRetryCount(req.getExecutorFailRetryCount() == null ? 0 : req.getExecutorFailRetryCount());
        job.setExecutorTimeout(req.getExecutorTimeout() == null ? 0 : req.getExecutorTimeout());
        job.setJobJson(json);
        // JobServiceImpl.add 要求 userId != 0；AI 创建的任务归属内置系统用户 1
        job.setUserId(1);

        Map<String, Object> out = new HashMap<>();
        out.put("jobInfo", job);
        out.put("nextTriggerTimes", nextTimes);
        out.put("dryRun", !req.isConfirm());

        if (req.isConfirm()) {
            ReturnT<String> ret = jobService.add(job);
            if (ret == null || ret.getCode() != ReturnT.SUCCESS_CODE) {
                throw new IllegalArgumentException("Create job failed: " + (ret == null ? "null" : ret.getMsg()));
            }
            out.put("created", true);
            out.put("id", Integer.valueOf(ret.getContent()));
            out.put("jobInfo", getJob(Integer.valueOf(ret.getContent())));
        } else {
            out.put("created", false);
        }
        return out;
    }

    public void startJob(int id) {
        checkReturn(jobService.start(id), "Start job failed");
    }

    public void stopJob(int id) {
        checkReturn(jobService.stop(id), "Stop job failed");
    }

    public void triggerJob(int id, String executorParam) {
        getJob(id);
        JobTriggerPoolHelper.trigger(id, TriggerTypeEnum.MANUAL, -1, null, executorParam);
    }

    public Map<String, Object> listLogs(int jobId, int current, int size, Integer logStatus) {
        int page = Math.max(1, current);
        int limit = Math.min(200, Math.max(1, size));
        int status = logStatus == null ? -1 : logStatus;
        List<JobLog> data = jobLogMapper.pageList((page - 1) * limit, limit, 0, jobId, null, null, status);
        int total = jobLogMapper.pageListCount((page - 1) * limit, limit, 0, jobId, null, null, status);
        Map<String, Object> out = new HashMap<>();
        out.put("current", page);
        out.put("size", limit);
        out.put("data", data);
        out.put("total", total);
        return out;
    }

    /** 通过 RPC 从执行器读取日志正文。 */
    public Map<String, Object> getLogContent(long logId, int fromLineNum) throws Exception {
        JobLog log = jobLogMapper.load(logId);
        if (log == null) {
            throw new IllegalArgumentException("Log not found: " + logId);
        }
        String address = log.getExecutorAddress();
        if (address == null || address.trim().isEmpty()) {
            List<JobRegistry> registries = jobRegistryMapper.selectList(null);
            for (JobRegistry r : registries) {
                if ("EXECUTOR".equals(r.getRegistryGroup())
                        && String.valueOf(log.getJobGroup()).equals(r.getRegistryKey())) {
                    address = r.getRegistryValue();
                    break;
                }
            }
        }
        if (address == null || address.trim().isEmpty()) {
            throw new IllegalStateException("No executor address available for log " + logId);
        }
        long triggerTime = log.getTriggerTime() == null ? System.currentTimeMillis() : log.getTriggerTime().getTime();
        ExecutorBiz biz = JobScheduler.getExecutorBiz(address.trim());
        ReturnT<LogResult> ret = biz.log(triggerTime, logId, Math.max(1, fromLineNum));
        if (ret == null || ret.getCode() != ReturnT.SUCCESS_CODE || ret.getContent() == null) {
            throw new IllegalStateException("Read log failed: " + (ret == null ? "null" : ret.getMsg()));
        }
        LogResult lr = ret.getContent();
        Map<String, Object> out = new HashMap<>();
        out.put("logId", logId);
        out.put("executorAddress", address);
        out.put("fromLineNum", lr.getFromLineNum());
        out.put("toLineNum", lr.getToLineNum());
        out.put("isEnd", lr.isEnd());
        out.put("content", lr.getLogContent());
        return out;
    }

    public Map<String, Object> executors() {
        List<JobGroup> groups = jobGroupMapper.findAll();
        List<JobRegistry> registries = jobRegistryMapper.selectList(null);
        Map<String, Object> out = new HashMap<>();
        out.put("jobGroups", groups == null ? new ArrayList<>() : groups);
        out.put("registry", registries == null ? new ArrayList<>() : registries);
        return out;
    }

    private List<String> nextTriggerTimes(String cron, int count) throws IllegalArgumentException {
        try {
            CronExpression expression = new CronExpression(cron);
            List<String> times = new ArrayList<>();
            Date cursor = new Date();
            for (int i = 0; i < count; i++) {
                Date next = expression.getNextValidTimeAfter(cursor);
                if (next == null) {
                    break;
                }
                times.add(new SimpleDateFormat("yyyy-MM-dd HH:mm:ss").format(next));
                cursor = next;
            }
            if (times.isEmpty()) {
                throw new IllegalArgumentException("Cron never fires: " + cron);
            }
            return times;
        } catch (ParseException e) {
            throw new IllegalArgumentException("Invalid cron expression: " + cron + " | " + e.getMessage());
        }
    }

    private static void checkReturn(ReturnT<String> ret, String prefix) {
        if (ret == null || ret.getCode() != ReturnT.SUCCESS_CODE) {
            throw new IllegalArgumentException(prefix + ": " + (ret == null ? "null" : ret.getMsg()));
        }
    }

    private static String defaultIfBlank(String value, String fallback) {
        return value == null || value.trim().isEmpty() ? fallback : value.trim();
    }
}
