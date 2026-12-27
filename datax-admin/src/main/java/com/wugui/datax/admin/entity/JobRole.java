package com.wugui.datax.admin.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableField;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import com.fasterxml.jackson.annotation.JsonIgnore;
import com.fasterxml.jackson.annotation.JsonProperty;
import io.swagger.annotations.ApiModelProperty;

import java.util.List;

/**
 * 角色管理（job_role），对应前端 views/permission/role.vue
 * key 为角色标识，与 job_user.role 保持一致（如 ROLE_ADMIN / ROLE_USER）
 *
 * @author xuxueli 2019-05-04 16:43:12
 */
@TableName("job_role")
public class JobRole {

    @TableId(type = IdType.AUTO)
    private Integer id;

    @ApiModelProperty("角色标识，与 job_user.role 一致")
    @TableField("role_key")
    private String roleKey;

    @ApiModelProperty("角色名称")
    private String name;

    @ApiModelProperty("角色描述")
    private String description;

    @ApiModelProperty("授权路由（vue-router 路由对象数组）")
    @TableField(exist = false)
    private List<Object> routes;

    /**
     * routes 列的原始 JSON 文本，仅用于持久化，不直接输出给前端
     */
    @JsonIgnore
    @TableField("routes")
    private String routesJson;

    public Integer getId() {
        return id;
    }

    public void setId(Integer id) {
        this.id = id;
    }

    @JsonProperty("key")
    public String getRoleKey() {
        return roleKey;
    }

    @JsonProperty("key")
    public void setRoleKey(String roleKey) {
        this.roleKey = roleKey;
    }

    public String getName() {
        return name;
    }

    public void setName(String name) {
        this.name = name;
    }

    public String getDescription() {
        return description;
    }

    public void setDescription(String description) {
        this.description = description;
    }

    public List<Object> getRoutes() {
        return routes;
    }

    public void setRoutes(List<Object> routes) {
        this.routes = routes;
    }

    @JsonIgnore
    public String getRoutesJson() {
        return routesJson;
    }

    @JsonIgnore
    public void setRoutesJson(String routesJson) {
        this.routesJson = routesJson;
    }
}
