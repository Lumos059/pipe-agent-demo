package com.wcp.auth;

import com.wcp.common.NotFoundException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestAttribute;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** 认证：手机号 + 口令换 JWT。 */
@RestController
@RequestMapping("/api/auth")
public class AuthController {

    private final JdbcTemplate jdbc;

    public AuthController(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public record LoginRequest(String phone, String password) {
    }

    public record PasswordRequest(String currentPassword, String newPassword) {
    }

    public record RegisterRequest(String name, String phone, String password) {
    }

    @PostMapping("/login")
    public Map<String, Object> login(@RequestBody LoginRequest req) {
        if (req.phone() == null || req.password() == null) {
            throw new IllegalArgumentException("手机号和密码不能为空");
        }
        List<Map<String, Object>> rows = jdbc.queryForList("""
                SELECT id, name, phone, role, password_hash, status, auth_version FROM sys_user WHERE phone = ?
                """, req.phone().trim());
        if (rows.isEmpty()) throw new NotFoundException("账号不存在");
        Map<String, Object> u = rows.get(0);
        if (!"ACTIVE".equals(u.get("status"))) throw new IllegalArgumentException("账号已停用");
        String stored = (String) u.get("password_hash");
        if (!PasswordService.verify(req.password(), stored)) {
            throw new IllegalArgumentException("密码不正确");
        }
        long id = ((Number) u.get("id")).longValue();
        String name = (String) u.get("name");
        String role = (String) u.get("role");
        int authVersion = ((Number) u.get("auth_version")).intValue();
        Map<String, Object> user = new LinkedHashMap<>();
        user.put("id", id);
        user.put("name", name);
        user.put("phone", u.get("phone"));
        user.put("role", role);
        user.put("roleName", roleName(role));

        Map<String, Object> out = new LinkedHashMap<>();
        out.put("token", TokenService.issue(id, name, role, authVersion));
        out.put("user", user);
        return out;
    }

    @PostMapping("/register")
    public Map<String, Object> register(@RequestBody RegisterRequest req) {
        String name = req.name() == null ? "" : req.name().trim();
        String phone = req.phone() == null ? "" : req.phone().trim();
        String password = req.password() == null ? "" : req.password();
        if (name.isEmpty()) throw new IllegalArgumentException("姓名不能为空");
        if (!phone.matches("\\d{11}")) throw new IllegalArgumentException("手机号需为 11 位数字");
        if (password.length() < 6) throw new IllegalArgumentException("密码至少 6 位");
        List<Map<String, Object>> existing = jdbc.queryForList(
                "SELECT id FROM sys_user WHERE phone = ?", phone);
        if (!existing.isEmpty()) throw new IllegalArgumentException("该手机号已注册");
        jdbc.update("INSERT INTO sys_user(name, phone, role, password_hash) VALUES (?,?,?,?)",
                name, phone, "VIEWER", PasswordService.hash(password));
        return login(new LoginRequest(phone, password));
    }

    @GetMapping("/me")
    public Map<String, Object> me(@RequestAttribute("uid") Long uid,
                                  @RequestAttribute("name") String name,
                                  @RequestAttribute("role") String role) {
        return Map.of("id", uid, "name", name, "role", role, "roleName", roleName(role));
    }

    @PutMapping("/password")
    public Map<String, Object> changePassword(@RequestAttribute("uid") Long uid,
                                              @RequestBody PasswordRequest request) {
        if (request.currentPassword() == null || request.newPassword() == null) {
            throw new IllegalArgumentException("当前密码和新密码不能为空");
        }
        if (request.newPassword().length() < 8
                || !request.newPassword().matches(".*[A-Za-z].*")
                || !request.newPassword().matches(".*[0-9].*")) {
            throw new IllegalArgumentException("新密码至少 8 位，且必须同时包含字母和数字");
        }
        List<Map<String, Object>> rows = jdbc.queryForList(
                "SELECT password_hash FROM sys_user WHERE id = ? AND status = 'ACTIVE'", uid);
        if (rows.isEmpty()) throw new NotFoundException("账号不存在或已停用");
        if (!PasswordService.verify(request.currentPassword(), (String) rows.get(0).get("password_hash"))) {
            throw new IllegalArgumentException("当前密码不正确");
        }
        jdbc.update("""
                UPDATE sys_user SET password_hash = ?, auth_version = auth_version + 1 WHERE id = ?
                """, PasswordService.hash(request.newPassword()), uid);
        return Map.of("updated", true, "message", "密码已修改，请使用新密码重新登录");
    }

    public static String roleName(String role) {
        return switch (role == null ? "" : role) {
            case "ADMIN" -> "平台管理员";
            case "LEADER" -> "项目负责人";
            case "INPUT" -> "录入员";
            case "VIEWER" -> "只读";
            default -> "未分配";
        };
    }
}
