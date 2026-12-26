package com.wugui.datax.admin.ai.controller;

import com.wugui.datax.admin.ai.entity.AiGenerateRequest;
import com.wugui.datax.admin.ai.security.AiTokenContext;
import com.wugui.datax.admin.ai.service.AiJobService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.HashMap;
import java.util.Map;

/** AI 专用任务与日志 API。所有写操作要求对应 scope，且复用现有调度链路。 */
@RestController
@RequestMapping("/ai/v1")
public class AiJobController {

    @Autowired
    private AiJobService aiJobService;

    @GetMapping("/health")
    public Map<String, Object> health() {
        AiTokenContext.require("read");
        Map<String, Object> data = new HashMap<>();
        data.put("status", "UP");
        data.put("principal", AiTokenContext.get().getName());
        data.put("scopes", AiTokenContext.get().getScopes());
        return ok(data);
    }

    @GetMapping("/jobs")
    public Map<String, Object> listJobs(
            @RequestParam(defaultValue = "1") int current,
            @RequestParam(defaultValue = "20") int size,
            @RequestParam(required = false) String jobDesc,
            @RequestParam(required = false) Integer jobGroup,
            @RequestParam(required = false) Integer triggerStatus) {
        AiTokenContext.require("read");
        return ok(aiJobService.listJobs(current, size, jobDesc, jobGroup, triggerStatus));
    }

    @GetMapping("/jobs/{id}")
    public Map<String, Object> getJob(@PathVariable int id) {
        AiTokenContext.require("read");
        return ok(aiJobService.getJob(id));
    }

    /** 生成任务：默认 dry-run 预览，confirm=true 才写库。 */
    @PostMapping("/jobs/generate")
    public Map<String, Object> generateJob(@RequestBody AiGenerateRequest request) {
        AiTokenContext.require("job:write");
        return ok(aiJobService.generateJob(request));
    }

    @PostMapping("/jobs/{id}/start")
    public Map<String, Object> startJob(@PathVariable int id) {
        AiTokenContext.require("job:execute");
        aiJobService.startJob(id);
        return ok("started");
    }

    @PostMapping("/jobs/{id}/stop")
    public Map<String, Object> stopJob(@PathVariable int id) {
        AiTokenContext.require("job:execute");
        aiJobService.stopJob(id);
        return ok("stopped");
    }

    @PostMapping("/jobs/{id}/trigger")
    public Map<String, Object> triggerJob(@PathVariable int id,
                                          @RequestParam(required = false) String executorParam) {
        AiTokenContext.require("job:execute");
        aiJobService.triggerJob(id, executorParam);
        return ok("triggered");
    }

    @GetMapping("/logs")
    public Map<String, Object> listLogs(
            @RequestParam int jobId,
            @RequestParam(defaultValue = "1") int current,
            @RequestParam(defaultValue = "20") int size,
            @RequestParam(required = false) Integer logStatus) {
        AiTokenContext.require("read");
        return ok(aiJobService.listLogs(jobId, current, size, logStatus));
    }

    @GetMapping("/logs/{logId}/content")
    public Map<String, Object> logContent(@PathVariable long logId,
                                          @RequestParam(defaultValue = "1") int fromLineNum) throws Exception {
        AiTokenContext.require("read");
        return ok(aiJobService.getLogContent(logId, fromLineNum));
    }

    @GetMapping("/executors")
    public Map<String, Object> executors() {
        AiTokenContext.require("read");
        return ok(aiJobService.executors());
    }

    private Map<String, Object> ok(Object data) {
        Map<String, Object> map = new HashMap<>();
        map.put("code", 200);
        map.put("msg", "ok");
        map.put("data", data);
        return map;
    }
}
