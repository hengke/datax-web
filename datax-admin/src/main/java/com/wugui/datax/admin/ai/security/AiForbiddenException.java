package com.wugui.datax.admin.ai.security;

/** AI API 权限不足异常。 */
public class AiForbiddenException extends RuntimeException {
    public AiForbiddenException(String message) {
        super(message);
    }
}
