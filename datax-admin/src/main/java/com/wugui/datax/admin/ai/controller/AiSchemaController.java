package com.wugui.datax.admin.ai.controller;

import com.wugui.datax.admin.ai.security.AiTokenContext;
import org.springframework.core.io.ClassPathResource;
import org.springframework.http.MediaType;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import javax.servlet.http.HttpServletResponse;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;

/** 返回精简 OpenAPI 3 描述，供 AI Agent 自动发现能力、参数与所需 scope。 */
@RestController
@RequestMapping("/ai/v1")
public class AiSchemaController {

    @GetMapping(value = "/schema", produces = MediaType.APPLICATION_JSON_VALUE)
    public String schema(HttpServletResponse response) throws Exception {
        AiTokenContext.require("read");
        ClassPathResource resource = new ClassPathResource("ai/openapi3.json");
        try (InputStream in = resource.getInputStream(); ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[4096];
            int len;
            while ((len = in.read(buffer)) != -1) {
                out.write(buffer, 0, len);
            }
            response.setCharacterEncoding(StandardCharsets.UTF_8.name());
            return new String(out.toByteArray(), StandardCharsets.UTF_8);
        }
    }
}
