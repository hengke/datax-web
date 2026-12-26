package com.wugui.datax.admin.ai.service;

import com.baomidou.mybatisplus.core.conditions.query.QueryWrapper;
import com.baomidou.mybatisplus.core.conditions.update.UpdateWrapper;
import com.wugui.datax.admin.ai.entity.AiApiToken;
import com.wugui.datax.admin.ai.security.AiPrincipal;
import com.wugui.datax.admin.mapper.AiApiTokenMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.Arrays;
import java.util.Base64;
import java.util.Collections;
import java.util.Date;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;

/** AI API Token 生命周期管理：签发、校验、吊销。数据库仅存 SHA-256 哈希。 */
@Service
public class AiApiTokenService {

    private static final Set<String> ALLOWED_SCOPES = Collections.unmodifiableSet(new HashSet<>(Arrays.asList(
            "read", "job:write", "job:execute", "log:write", "token:manage")));

    @Autowired
    private AiApiTokenMapper tokenMapper;

    /** 高权限引导 Token：仅在环境变量中配置时生效，不落库。 */
    @Value("${AI_ADMIN_TOKEN:}")
    private String bootstrapToken;

    private final SecureRandom secureRandom = new SecureRandom();

    /** 签发新 Token，明文仅通过返回值交出一次。 */
    public Map<String, Object> createToken(String name, List<String> scopes, Integer expireDays, String createdBy) {
        if (name == null || name.trim().isEmpty()) {
            throw new IllegalArgumentException("name is required");
        }
        if (scopes == null || scopes.isEmpty()) {
            throw new IllegalArgumentException("scopes is required");
        }
        Set<String> normalized = scopes.stream().map(String::trim).collect(Collectors.toSet());
        for (String scope : normalized) {
            if (!ALLOWED_SCOPES.contains(scope)) {
                throw new IllegalArgumentException("Unsupported scope: " + scope);
            }
        }
        byte[] bytes = new byte[24];
        secureRandom.nextBytes(bytes);
        String raw = "dax_" + Base64.getUrlEncoder().withoutPadding().encodeToString(bytes);

        AiApiToken entity = new AiApiToken();
        entity.setName(name.trim());
        entity.setTokenPrefix(raw.substring(0, Math.min(8, raw.length())));
        entity.setTokenHash(sha256(raw));
        entity.setScopes(String.join(",", normalized));
        entity.setStatus(1);
        entity.setCreatedBy(createdBy == null ? "bootstrap" : createdBy);
        entity.setCreatedAt(new Date());
        if (expireDays != null && expireDays > 0) {
            entity.setExpireAt(new Date(System.currentTimeMillis() + expireDays.longValue() * 86400000L));
        }
        tokenMapper.insert(entity);

        Map<String, Object> result = new HashMap<>();
        result.put("id", entity.getId());
        result.put("name", entity.getName());
        result.put("token", raw);
        result.put("tokenPrefix", entity.getTokenPrefix());
        result.put("scopes", entity.getScopes());
        result.put("expireAt", entity.getExpireAt());
        return result;
    }

    /** 校验 Token，返回主体；失败返回 null。 */
    public AiPrincipal authenticate(String raw) {
        if (raw == null || raw.trim().isEmpty()) {
            return null;
        }
        String trimmed = raw.trim();
        if (bootstrapToken != null && !bootstrapToken.isEmpty()
                && MessageDigest.isEqual(bootstrapToken.getBytes(StandardCharsets.UTF_8),
                        trimmed.getBytes(StandardCharsets.UTF_8))) {
            return new AiPrincipal(0L, "bootstrap-admin", ALLOWED_SCOPES, true);
        }
        AiApiToken token = tokenMapper.selectOne(new QueryWrapper<AiApiToken>()
                .eq("token_hash", sha256(trimmed)));
        if (token == null || token.getStatus() == null || token.getStatus() != 1) {
            return null;
        }
        if (token.getExpireAt() != null && token.getExpireAt().before(new Date())) {
            return null;
        }
        Set<String> scopes = Arrays.stream(token.getScopes().split(","))
                .map(String::trim).filter(s -> !s.isEmpty()).collect(Collectors.toSet());
        tokenMapper.update(null, new UpdateWrapper<AiApiToken>()
                .eq("id", token.getId()).set("last_used_at", new Date()));
        return new AiPrincipal(token.getId(), token.getName(), scopes, false);
    }

    /** Token 列表（不含哈希）。 */
    public List<Map<String, Object>> listTokens() {
        List<AiApiToken> tokens = tokenMapper.selectList(new QueryWrapper<AiApiToken>().orderByDesc("id"));
        return tokens.stream().map(t -> {
            Map<String, Object> m = new HashMap<>();
            m.put("id", t.getId());
            m.put("name", t.getName());
            m.put("tokenPrefix", t.getTokenPrefix());
            m.put("scopes", t.getScopes());
            m.put("status", t.getStatus());
            m.put("expireAt", t.getExpireAt());
            m.put("lastUsedAt", t.getLastUsedAt());
            m.put("createdBy", t.getCreatedBy());
            m.put("createdAt", t.getCreatedAt());
            m.put("revokedAt", t.getRevokedAt());
            return m;
        }).collect(Collectors.toList());
    }

    /** 吊销 Token（幂等）。 */
    public boolean revokeToken(Long id) {
        return tokenMapper.update(null, new UpdateWrapper<AiApiToken>()
                .eq("id", id)
                .eq("status", 1)
                .set("status", 0)
                .set("revoked_at", new Date())) > 0;
    }

    private static String sha256(String input) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            byte[] digest = md.digest(input.getBytes(StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder(digest.length * 2);
            for (byte b : digest) {
                sb.append(String.format("%02x", b));
            }
            return sb.toString();
        } catch (Exception e) {
            throw new IllegalStateException("SHA-256 unavailable", e);
        }
    }
}
