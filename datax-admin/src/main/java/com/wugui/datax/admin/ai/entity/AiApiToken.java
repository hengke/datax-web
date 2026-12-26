package com.wugui.datax.admin.ai.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.io.Serializable;
import java.util.Date;

/** AI API Token 实体：仅保存哈希，不保存明文。 */
@Data
@TableName("ai_api_token")
public class AiApiToken implements Serializable {
    private static final long serialVersionUID = 1L;

    @TableId(value = "id", type = IdType.AUTO)
    private Long id;
    private String name;
    private String tokenPrefix;
    private String tokenHash;
    private String scopes;
    private Integer status;
    private Date expireAt;
    private Date lastUsedAt;
    private String createdBy;
    private Date createdAt;
    private Date revokedAt;
}
