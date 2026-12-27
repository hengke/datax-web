package com.wugui.datax.admin.ai.security;

import com.wugui.datax.admin.ai.entity.AiAuditLog;
import com.wugui.datax.admin.ai.service.AiApiTokenService;
import com.wugui.datax.admin.mapper.AiAuditLogMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import javax.servlet.FilterChain;
import javax.servlet.ServletException;
import javax.servlet.http.HttpServletRequest;
import javax.servlet.http.HttpServletResponse;
import javax.servlet.http.HttpServletResponseWrapper;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Date;

/** /ai/** 独立 API Token 认证过滤器：支持 X-API-Token 与 Authorization: Bearer。 */
@Component
@Order(Ordered.HIGHEST_PRECEDENCE)
public class AiApiTokenFilter extends OncePerRequestFilter {

    @Autowired
    private AiApiTokenService tokenService;

    @Autowired
    private AiAuditLogMapper auditLogMapper;

    @Override
    protected boolean shouldNotFilter(HttpServletRequest request) {
        // 该过滤器只负责 /ai/** 的 API Token 认证；前端 /api/** 依旧走 JWT 链路，
        // 静态资源、/doc.html 等也不应被 AI Token 拦截。
        String uri = request.getRequestURI();
        return uri == null || !uri.startsWith("/ai/");
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        // Public UI assets must remain reachable without an AI API token so the
        // single-jar frontend can load.
        if (isPublicUiResource(request)) {
            chain.doFilter(request, response);
            return;
        }
        String raw = extractToken(request);
        AiPrincipal principal = tokenService.authenticate(raw);
        StatusCaptureResponse capture = new StatusCaptureResponse(response);
        AiTokenContext.set(principal);
        try {
            if (principal == null) {
                capture.setStatus(HttpServletResponse.SC_UNAUTHORIZED);
                writeJson(capture, HttpServletResponse.SC_UNAUTHORIZED,
                        "{\"code\":401,\"msg\":\"Invalid or expired AI API token\"}");
                return;
            }
            chain.doFilter(request, capture);
        } finally {
            try {
                audit(principal, request, capture.getStatus());
            } catch (Exception ignored) {
                // 审计失败不应影响业务响应
            }
            AiTokenContext.clear();
        }
    }

    private boolean isPublicUiResource(HttpServletRequest request) {
        String method = request.getMethod();
        if (!"GET".equalsIgnoreCase(method) && !"HEAD".equalsIgnoreCase(method)) {
            return false;
        }
        String uri = request.getRequestURI();
        return "/".equals(uri) || "/index.html".equals(uri) || "/favicon.ico".equals(uri)
                || "/avatar.jpg".equals(uri) || uri.startsWith("/static/");
    }

    private String extractToken(HttpServletRequest request) {
        String header = request.getHeader("X-API-Token");
        if (header != null && !header.trim().isEmpty()) {
            return header.trim();
        }
        String auth = request.getHeader("Authorization");
        if (auth != null && auth.regionMatches(true, 0, "Bearer ", 0, 7)) {
            return auth.substring(7).trim();
        }
        return null;
    }

    private void audit(AiPrincipal principal, HttpServletRequest request, int status) {
        AiAuditLog log = new AiAuditLog();
        log.setTokenId(principal == null ? null : principal.getTokenId());
        log.setTokenName(principal == null ? null : principal.getName());
        log.setMethod(request.getMethod());
        String uri = request.getRequestURI();
        log.setPath(uri.length() > 250 ? uri.substring(0, 250) : uri);
        log.setStatus(status);
        log.setClientIp(request.getRemoteAddr());
        log.setCreatedAt(new Date());
        auditLogMapper.insert(log);
    }

    private void writeJson(HttpServletResponse response, int status, String body) throws IOException {
        response.setStatus(status);
        response.setContentType(MediaType.APPLICATION_JSON_VALUE);
        response.setCharacterEncoding(StandardCharsets.UTF_8.name());
        response.getWriter().write(body);
        response.getWriter().flush();
    }

    private static class StatusCaptureResponse extends HttpServletResponseWrapper {
        private int status = HttpServletResponse.SC_OK;

        StatusCaptureResponse(HttpServletResponse response) {
            super(response);
        }

        @Override
        public void setStatus(int sc) {
            this.status = sc;
            super.setStatus(sc);
        }

        @Override
        public void sendError(int sc) throws IOException {
            this.status = sc;
            super.sendError(sc);
        }

        @Override
        public void sendError(int sc, String msg) throws IOException {
            this.status = sc;
            super.sendError(sc, msg);
        }

        @Override
        public int getStatus() {
            return status;
        }
    }
}
