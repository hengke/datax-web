package com.wugui.datax.admin.ai.config;

import org.springframework.context.annotation.Configuration;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configuration.WebSecurityConfigurerAdapter;
import org.springframework.security.config.http.SessionCreationPolicy;

/**
 * 为 /ai/** 建立独立的 Spring Security 过滤链并放行，
 * 认证完全交给 AiApiTokenFilter，避免影响前端 /api/** 的 JWT 链路。
 * 使用最高优先级保证该链先于默认链匹配。
 */
@Configuration
@Order(Ordered.HIGHEST_PRECEDENCE)
public class AiSecurityBypassConfig extends WebSecurityConfigurerAdapter {

    @Override
    protected void configure(HttpSecurity http) throws Exception {
        http.antMatcher("/ai/**")
                .csrf().disable()
                .authorizeRequests().anyRequest().permitAll()
                .and().sessionManagement().sessionCreationPolicy(SessionCreationPolicy.STATELESS);
    }
}
