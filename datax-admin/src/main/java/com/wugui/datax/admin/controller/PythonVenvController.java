package com.wugui.datax.admin.controller;

import com.wugui.datax.admin.entity.JobInfo;
import com.wugui.datax.admin.mapper.JobInfoMapper;
import com.wugui.datatx.core.biz.model.ReturnT;
import com.wugui.datatx.core.util.PythonVenvUtil;
import io.swagger.annotations.Api;
import io.swagger.annotations.ApiOperation;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import javax.annotation.Resource;
import java.io.File;
import java.io.IOException;
import java.nio.file.FileVisitResult;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.SimpleFileVisitor;
import java.nio.file.attribute.BasicFileAttributes;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Python 虚拟环境管理：admin 与 executor 共享 /data 卷，故可直接读取 DATAX_PY_VENV_HOME。
 * 只列出/删除未被 GLUE_PYTHON 任务引用的环境；创建与安装依赖由 executor 容器内 venv-manager 完成。
 */
@RestController
@RequestMapping("/api/venvs")
@Api(tags = "Python 虚拟环境管理接口")
public class PythonVenvController {

    @Resource
    private JobInfoMapper jobInfoMapper;

    @GetMapping
    @ApiOperation("列出可用 Python venv 及其任务引用")
    public ReturnT<List<Map<String, Object>>> list() {
        Map<String, List<Integer>> usage = usageByVenv();
        List<Map<String, Object>> result = new ArrayList<>();
        for (String name : PythonVenvUtil.listVenvNames()) {
            File dir = new File(PythonVenvUtil.getVenvHome(), name);
            List<Integer> jobIds = usage.getOrDefault(name, Collections.<Integer>emptyList());
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("name", name);
            item.put("python", PythonVenvUtil.resolvePython(name).getAbsolutePath());
            item.put("sizeBytes", PythonVenvUtil.directorySize(dir));
            item.put("usedByJobIds", jobIds);
            item.put("inUse", !jobIds.isEmpty());
            result.add(item);
        }
        return new ReturnT<>(result);
    }

    @DeleteMapping("/{name}")
    @ApiOperation("删除未被引用的 Python venv")
    public ReturnT<String> delete(@PathVariable("name") String name) {
        if (!PythonVenvUtil.isValidVenvName(name)) {
            return new ReturnT<>(ReturnT.FAIL_CODE, "非法的 venv 名称: " + name);
        }
        List<Integer> jobIds = usageByVenv().getOrDefault(name, Collections.<Integer>emptyList());
        if (!jobIds.isEmpty()) {
            return new ReturnT<>(ReturnT.FAIL_CODE, "venv [" + name + "] 正被任务 " + jobIds + " 使用，不能删除");
        }
        File dir = new File(PythonVenvUtil.getVenvHome(), name);
        if (!dir.isDirectory()) {
            return new ReturnT<>(ReturnT.FAIL_CODE, "venv 不存在: " + name);
        }
        try {
            deleteRecursively(dir.toPath());
        } catch (IOException e) {
            return new ReturnT<>(ReturnT.FAIL_CODE, "删除 venv 失败: " + e.getMessage());
        }
        return ReturnT.SUCCESS;
    }

    private Map<String, List<Integer>> usageByVenv() {
        Map<String, List<Integer>> usage = new HashMap<>();
        List<JobInfo> jobs = jobInfoMapper.findAll();
        if (jobs == null) {
            return usage;
        }
        for (JobInfo job : jobs) {
            if ("GLUE_PYTHON".equals(job.getGlueType())) {
                String name = PythonVenvUtil.parseVenvName(job.getGlueSource());
                if (name != null) {
                    usage.computeIfAbsent(name, k -> new ArrayList<Integer>()).add(job.getId());
                }
            }
        }
        return usage;
    }

    private static void deleteRecursively(Path root) throws IOException {
        Files.walkFileTree(root, new SimpleFileVisitor<Path>() {
            @Override
            public FileVisitResult visitFile(Path file, BasicFileAttributes attrs) throws IOException {
                Files.deleteIfExists(file);
                return FileVisitResult.CONTINUE;
            }

            @Override
            public FileVisitResult postVisitDirectory(Path dir, IOException exc) throws IOException {
                if (exc != null) {
                    throw exc;
                }
                Files.deleteIfExists(dir);
                return FileVisitResult.CONTINUE;
            }
        });
    }
}
