package com.wugui.datax.admin.controller;

import com.alibaba.fastjson.JSON;
import com.baomidou.mybatisplus.core.conditions.query.QueryWrapper;
import com.wugui.datatx.core.biz.model.ReturnT;
import com.wugui.datax.admin.entity.JobRole;
import com.wugui.datax.admin.entity.JobUser;
import com.wugui.datax.admin.mapper.JobRoleMapper;
import com.wugui.datax.admin.mapper.JobUserMapper;
import io.swagger.annotations.Api;
import io.swagger.annotations.ApiOperation;
import org.springframework.util.StringUtils;
import org.springframework.web.bind.annotation.*;

import javax.annotation.Resource;
import java.util.*;

/**
 * 角色管理接口，对应前端 web/src/api/role.js（views/permission/role.vue）
 *
 * @author wugui
 */
@RestController
@RequestMapping("/api")
@Api(tags = "角色权限接口")
public class RoleController {

    private static final int KEY_MAX_LEN = 50;
    private static final int NAME_MAX_LEN = 50;
    private static final int DESC_MAX_LEN = 200;

    @Resource
    private JobRoleMapper jobRoleMapper;

    @Resource
    private JobUserMapper jobUserMapper;

    @ApiOperation("获取系统菜单路由树（角色授权可选范围）")
    @GetMapping("/routes")
    public ReturnT<List<Map<String, Object>>> routes() {
        return new ReturnT<>(buildMenuRoutes());
    }

    @ApiOperation("角色列表")
    @GetMapping("/roles")
    public ReturnT<List<JobRole>> roles() {
        List<JobRole> list = jobRoleMapper.selectList(new QueryWrapper<JobRole>().orderByAsc("id"));
        list.forEach(RoleController::fillRoutes);
        return new ReturnT<>(list);
    }

    @ApiOperation("新增角色")
    @PostMapping("/role")
    public ReturnT<JobRole> add(@RequestBody JobRole role) {
        if (role == null || !StringUtils.hasText(role.getName())) {
            return new ReturnT<>(ReturnT.FAIL_CODE, "角色名称不能为空");
        }
        String name = role.getName().trim();
        if (name.length() > NAME_MAX_LEN) {
            return new ReturnT<>(ReturnT.FAIL_CODE, "角色名称长度不能超过 " + NAME_MAX_LEN);
        }
        String description = role.getDescription() == null ? "" : role.getDescription().trim();
        if (description.length() > DESC_MAX_LEN) {
            return new ReturnT<>(ReturnT.FAIL_CODE, "角色描述长度不能超过 " + DESC_MAX_LEN);
        }

        String key = role.getRoleKey() == null ? "" : role.getRoleKey().trim();
        if (StringUtils.hasText(key)) {
            if (key.length() > KEY_MAX_LEN) {
                return new ReturnT<>(ReturnT.FAIL_CODE, "角色标识长度不能超过 " + KEY_MAX_LEN);
            }
            if (!key.matches("[A-Za-z0-9_:\\-]+")) {
                return new ReturnT<>(ReturnT.FAIL_CODE, "角色标识仅支持字母、数字、下划线、冒号、连字符");
            }
            if (findByKey(key) != null) {
                return new ReturnT<>(ReturnT.FAIL_CODE, "角色标识已存在");
            }
        } else {
            key = generateKey(name);
        }

        JobRole entity = new JobRole();
        entity.setRoleKey(key);
        entity.setName(name);
        entity.setDescription(description);
        entity.setRoutesJson(serializeRoutes(role.getRoutes()));
        jobRoleMapper.insert(entity);
        fillRoutes(entity);
        return new ReturnT<>(entity);
    }

    @ApiOperation("修改角色")
    @PutMapping("/role/{id}")
    public ReturnT<JobRole> update(@PathVariable("id") Integer id, @RequestBody JobRole role) {
        JobRole existing = jobRoleMapper.selectById(id);
        if (existing == null) {
            return new ReturnT<>(ReturnT.FAIL_CODE, "角色不存在");
        }
        if (role == null || !StringUtils.hasText(role.getName())) {
            return new ReturnT<>(ReturnT.FAIL_CODE, "角色名称不能为空");
        }
        String name = role.getName().trim();
        if (name.length() > NAME_MAX_LEN) {
            return new ReturnT<>(ReturnT.FAIL_CODE, "角色名称长度不能超过 " + NAME_MAX_LEN);
        }
        String description = role.getDescription() == null ? "" : role.getDescription().trim();
        if (description.length() > DESC_MAX_LEN) {
            return new ReturnT<>(ReturnT.FAIL_CODE, "角色描述长度不能超过 " + DESC_MAX_LEN);
        }
        String key = role.getRoleKey() == null ? "" : role.getRoleKey().trim();
        if (StringUtils.hasText(key) && !key.equals(existing.getRoleKey())) {
            // job_user.role 以角色标识关联，修改标识会导致现有用户权限悬空
            return new ReturnT<>(ReturnT.FAIL_CODE, "角色标识不允许修改");
        }

        existing.setName(name);
        existing.setDescription(description);
        if (role.getRoutes() != null) {
            existing.setRoutesJson(serializeRoutes(role.getRoutes()));
        }
        jobRoleMapper.updateById(existing);
        fillRoutes(existing);
        return new ReturnT<>(existing);
    }

    @ApiOperation("删除角色")
    @DeleteMapping("/role/{id}")
    public ReturnT<String> delete(@PathVariable("id") Integer id) {
        JobRole existing = jobRoleMapper.selectById(id);
        if (existing == null) {
            return new ReturnT<>(ReturnT.FAIL_CODE, "角色不存在");
        }
        List<JobUser> users = jobUserMapper.findAll(null);
        if (users != null) {
            for (JobUser user : users) {
                if (existing.getRoleKey().equals(user.getRole())) {
                    return new ReturnT<>(ReturnT.FAIL_CODE,
                            "角色已被用户[" + user.getUsername() + "]使用，无法删除");
                }
            }
        }
        jobRoleMapper.deleteById(id);
        return ReturnT.SUCCESS;
    }

    // ------------------------- 内部辅助 -------------------------

    private JobRole findByKey(String key) {
        return jobRoleMapper.selectOne(new QueryWrapper<JobRole>().eq("role_key", key).last("LIMIT 1"));
    }

    /**
     * 未传角色标识时按名称生成：ROLE_ + 大写字母数字下划线；纯中文等无法转换时用随机后缀
     */
    private String generateKey(String name) {
        String slug = name.toUpperCase(Locale.ROOT)
                .replaceAll("[^A-Z0-9]+", "_")
                .replaceAll("^_+|_+$", "");
        if (slug.isEmpty()) {
            slug = "ROLE_" + UUID.randomUUID().toString().replace("-", "")
                    .substring(0, 8).toUpperCase(Locale.ROOT);
        } else if (!slug.startsWith("ROLE_")) {
            slug = "ROLE_" + slug;
        }
        if (slug.length() > KEY_MAX_LEN) {
            slug = slug.substring(0, KEY_MAX_LEN);
        }
        String candidate = slug;
        int index = 1;
        while (findByKey(candidate) != null) {
            String suffix = "_" + (++index);
            int baseLen = Math.min(slug.length(), KEY_MAX_LEN - suffix.length());
            candidate = slug.substring(0, baseLen) + suffix;
        }
        return candidate;
    }

    private static String serializeRoutes(List<Object> routes) {
        return routes == null ? "[]" : JSON.toJSONString(routes);
    }

    private static void fillRoutes(JobRole role) {
        if (role == null) {
            return;
        }
        try {
            List<Object> parsed = JSON.parseArray(role.getRoutesJson(), Object.class);
            role.setRoutes(parsed == null ? Collections.emptyList() : parsed);
        } catch (Exception e) {
            role.setRoutes(Collections.emptyList());
        }
    }

    /**
     * 菜单路由树，与 web/src/router/index.js 的业务菜单保持一致（角色授权维度的路由定义）
     */
    private static List<Map<String, Object>> buildMenuRoutes() {
        List<Map<String, Object>> routes = new ArrayList<>();
        routes.add(route("/datax/project", "项目管理", false, Collections.singletonList(
                route("jobProject", "项目管理", false, null))));
        routes.add(route("/datax/job", "任务管理", false, Arrays.asList(
                route("jobInfo", "任务管理", false, null),
                route("jsonBuild", "任务构建", false, null),
                route("jsonBuildBatch", "任务批量构建", false, null),
                route("jobTemplate", "DataX任务模板", false, null))));
        routes.add(route("/datax/datasource", "数据源管理", false, Collections.singletonList(
                route("jdbcDatasource", "数据源管理", false, null))));
        routes.add(route("/datax/log", "日志管理", false, Collections.singletonList(
                route("jobLog", "日志管理", false, null))));
        routes.add(route("/datax/executor", "执行器管理", false, Collections.singletonList(
                route("executor", "执行器管理", false, null))));
        routes.add(route("/datax/user", "用户管理", false, Collections.singletonList(
                route("user", "用户管理", false, null))));
        routes.add(route("/datax/registry", "资源监控", false, Collections.singletonList(
                route("registry", "资源监控", false, null))));
        routes.add(route("/data/log", "任务日志", true, null));
        return routes;
    }

    private static Map<String, Object> route(String path, String title, boolean hidden,
                                             List<Map<String, Object>> children) {
        Map<String, Object> node = new LinkedHashMap<>();
        node.put("path", path);
        Map<String, Object> meta = new LinkedHashMap<>();
        meta.put("title", title);
        node.put("meta", meta);
        if (hidden) {
            node.put("hidden", true);
        }
        if (children != null && !children.isEmpty()) {
            node.put("children", children);
        }
        return node;
    }
}
