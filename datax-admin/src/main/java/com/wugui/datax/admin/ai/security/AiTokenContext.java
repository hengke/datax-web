package com.wugui.datax.admin.ai.security;

/** 当前线程绑定的 AI Token 主体，请求结束后务必 clear。 */
public final class AiTokenContext {

    private static final ThreadLocal<AiPrincipal> HOLDER = new ThreadLocal<>();

    private AiTokenContext() {}

    public static void set(AiPrincipal principal) {
        HOLDER.set(principal);
    }

    public static AiPrincipal get() {
        return HOLDER.get();
    }

    public static void require(String scope) {
        AiPrincipal principal = HOLDER.get();
        if (principal == null || !principal.hasScope(scope)) {
            throw new AiForbiddenException("Missing required scope: " + scope);
        }
    }

    public static void clear() {
        HOLDER.remove();
    }
}
