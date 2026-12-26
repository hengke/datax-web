package com.wugui.datax.admin.ai.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.io.Serializable;
import java.util.Date;

/** AI API 操作审计实体。 */
@Data
@TableName("ai_audit_log")
public class AiAuditLog implements Serializable {
    private static final long serialVersionUID = 1L;

    @TableId(value = "id", type = IdType.AUTO)
    private Long id;
    private Long tokenId;
    private String tokenName;
    private String method;
    private String path;
    private Integer status;
    private String detail;
    private String clientIp;
    private Date createdAt;
}
