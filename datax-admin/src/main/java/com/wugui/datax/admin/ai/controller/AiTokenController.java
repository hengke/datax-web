package com.wugui.datax.admin.ai.controller;

import com.wugui.datax.admin.ai.security.AiPrincipal;
import com.wugui.datax.admin.ai.security.AiTokenContext;
import com.wugui.datax.admin.ai.service.AiApiTokenService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** AI API Token 管理：创建、列表、吊销。需 token:manage 权限。 */
@RestController
@RequestMapping("/ai/v1/tokens")
public class AiTokenController {

    @Autowired
    private AiApiTokenService tokenService;

    @PostMapping
    public Map<String, Object> create(@RequestBody Map<String, Object> body) {
        AiTokenContext.require("token:manage");
        AiPrincipal principal = AiTokenContext.get();
        String name = body.get("name") == null ? null : String.valueOf(body.get("name"));
        List<String> scopes = body.get("scopes") instanceof List
                ? ((List<?>) body.get("scopes")).stream().map(String::valueOf).collect(java.util.stream.Collectors.toList())
                : (body.get("scopes") == null ? null : java.util.Arrays.asList(String.valueOf(body.get("scopes")).split(",")));
        Integer expireDays = body.get("expireDays") == null ? null : Integer.valueOf(String.valueOf(body.get("expireDays")));
        Map<String, Object> created = tokenService.createToken(name, scopes, expireDays, principal.getName());
        return ok(created);
    }

    @GetMapping
    public Map<String, Object> list() {
        AiTokenContext.require("token:manage");
        return ok(tokenService.listTokens());
    }

    @DeleteMapping("/{id}")
    public Map<String, Object> revoke(@PathVariable Long id) {
        AiTokenContext.require("token:manage");
        boolean changed = tokenService.revokeToken(id);
        Map<String, Object> data = new HashMap<>();
        data.put("id", id);
        data.put("revoked", changed);
        return ok(data);
    }

    private Map<String, Object> ok(Object data) {
        Map<String, Object> map = new HashMap<>();
        map.put("code", 200);
        map.put("msg", "ok");
        map.put("data", data);
        return map;
    }
}
