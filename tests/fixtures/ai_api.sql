-- AI Ready API 扩展表（在 datax_web.sql 之后执行）
-- 1) API Token：仅保存 SHA-256 哈希，明文只在创建时返回一次
CREATE TABLE `ai_api_token` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `name` varchar(64) NOT NULL COMMENT 'Token 名称/用途',
  `token_prefix` varchar(16) NOT NULL COMMENT '明文前 8 位，仅用于识别',
  `token_hash` varchar(64) NOT NULL COMMENT 'SHA-256 十六进制哈希',
  `scopes` varchar(255) NOT NULL COMMENT '逗号分隔权限域：read,job:write,job:execute,token:manage',
  `status` tinyint(4) NOT NULL DEFAULT 1 COMMENT '1=启用 0=禁用',
  `expire_at` datetime DEFAULT NULL COMMENT '过期时间，NULL 表示永不过期',
  `last_used_at` datetime DEFAULT NULL,
  `created_by` varchar(64) DEFAULT 'system',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `revoked_at` datetime DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_token_hash` (`token_hash`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='AI API Token';

-- 2) 操作审计：记录所有 AI API 调用，便于追溯
CREATE TABLE `ai_audit_log` (
  `id` bigint(20) NOT NULL AUTO_INCREMENT,
  `token_id` bigint(20) DEFAULT NULL,
  `token_name` varchar(64) DEFAULT NULL,
  `method` varchar(10) NOT NULL,
  `path` varchar(255) NOT NULL,
  `status` int(11) NOT NULL,
  `detail` varchar(1000) DEFAULT NULL,
  `client_ip` varchar(64) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_created_at` (`created_at`),
  KEY `idx_token_id` (`token_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='AI API 操作审计';
