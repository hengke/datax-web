package com.wugui.datax.admin.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.wugui.datax.admin.entity.JobRole;
import org.apache.ibatis.annotations.Mapper;
import org.springframework.stereotype.Repository;

/**
 * 角色管理 Mapper（job_role）
 *
 * @author wugui
 */
@Mapper
@Repository
public interface JobRoleMapper extends BaseMapper<JobRole> {
}
