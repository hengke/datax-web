package com.wugui.datax.admin.ai.security;

import lombok.AllArgsConstructor;
import lombok.Data;

import java.util.Set;

/** 已认证的 AI API 调用主体。 */
@Data
@AllArgsConstructor
public class AiPrincipal {
    private Long tokenId;
    private String name;
    private Set<String> scopes;
    private boolean bootstrap;

    public boolean hasScope(String scope) {
        return scopes.contains(scope) || scopes.contains("*");
    }
}
