package com.wcp.auth;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;
import org.springframework.web.servlet.HandlerInterceptor;

import java.nio.charset.StandardCharsets;
import java.util.Map;

/**
 * 鉴权拦截器：/api/** 除登录与健康检查外都要 token。
 * <p>两种合法身份：
 * <ul>
 *   <li>浏览器/小程序：Authorization: Bearer &lt;jwt&gt;</li>
 *   <li>内部服务（Python 智能体）：X-Service-Key，视为 ADMIN（它只读业务库）</li>
 * </ul>
 */
@Component
public class AuthInterceptor implements HandlerInterceptor {

    private final String serviceKey;
    private final JdbcTemplate jdbc;

    public AuthInterceptor(@Value("${wcp.service-key:wcp-internal-demo}") String serviceKey, JdbcTemplate jdbc) {
        this.serviceKey = serviceKey;
        this.jdbc = jdbc;
    }

    @Override
    public boolean preHandle(HttpServletRequest req, HttpServletResponse resp, Object handler) throws Exception {
        if ("OPTIONS".equalsIgnoreCase(req.getMethod())) return true;

        // 内部服务调用
        String svc = req.getHeader("X-Service-Key");
        if (svc != null && svc.equals(serviceKey)) {
            req.setAttribute("uid", 0L);
            req.setAttribute("name", "智能体服务");
            req.setAttribute("role", "ADMIN");
            return true;
        }

        String auth = req.getHeader("Authorization");
        String token = auth != null && auth.startsWith("Bearer ") ? auth.substring(7).trim() : null;
        Map<String, Object> claims = TokenService.verify(token);
        if (claims == null) {
            reject(resp, 401, "UNAUTHORIZED", "登录已过期，请重新登录");
            return false;
        }
        Long authVersion = jdbc.query("""
                SELECT auth_version FROM sys_user WHERE id = ? AND status = 'ACTIVE'
                """, rs -> rs.next() ? rs.getLong(1) : null, claims.get("uid"));
        if (authVersion == null || authVersion.intValue() != ((Number) claims.get("authVersion")).intValue()) {
            reject(resp, 401, "UNAUTHORIZED", "账号凭据已更新，请重新登录");
            return false;
        }
        req.setAttribute("uid", claims.get("uid"));
        req.setAttribute("name", claims.get("name"));
        req.setAttribute("role", claims.get("role"));
        return true;
    }

    public static void reject(HttpServletResponse resp, int code, String error, String msg) throws Exception {
        resp.setStatus(code);
        resp.setContentType("application/json; charset=utf-8");
        resp.getOutputStream().write(("{\"error\":\"" + error + "\",\"message\":\"" + msg + "\"}")
                .getBytes(StandardCharsets.UTF_8));
    }

    /** 角色校验：ADMIN 全通；LEADER 可管项目；INPUT 只能录；VIEWER 只读。 */
    public static void requireWriter(HttpServletRequest req) {
        Object role = req.getAttribute("role");
        if (!"ADMIN".equals(role) && !"LEADER".equals(role)) {
            throw new ForbiddenException("当前角色（" + AuthController.roleName(String.valueOf(role))
                    + "）没有新建/修改权限，请用项目负责人或管理员账号");
        }
    }

    /** 录数据：管理员 / 负责人 / 录入员可以，只读不行。 */
    public static void requireInput(HttpServletRequest req) {
        Object role = req.getAttribute("role");
        if (!"ADMIN".equals(role) && !"LEADER".equals(role) && !"INPUT".equals(role)) {
            throw new ForbiddenException("当前角色（" + AuthController.roleName(String.valueOf(role))
                    + "）为只读，不能录入或提交");
        }
    }
}
