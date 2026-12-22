package com.wcp.auth;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 极简 JWT（HS256）：不引第三方库，header.payload.signature 三段 Base64URL。
 * <p>demo 用固定密钥；生产应换成配置项 + 定期轮换。
 */
public final class TokenService {

    private static final String SECRET = "wcp-demo-secret-please-change-in-prod";
    private static final long TTL_MS = 12 * 3600 * 1000L;

    private TokenService() {
    }

    public static String issue(long userId, String name, String role) {
        return issue(userId, name, role, 0);
    }

    public static String issue(long userId, String name, String role, int authVersion) {
        long exp = System.currentTimeMillis() + TTL_MS;
        String header = b64("{\"alg\":\"HS256\",\"typ\":\"JWT\"}");
        String payload = b64("{\"uid\":" + userId + ",\"name\":\"" + esc(name) + "\","
                + "\"role\":\"" + esc(role) + "\",\"authVersion\":" + authVersion + ",\"exp\":" + exp + "}");
        String sign = sign(header + "." + payload);
        return header + "." + payload + "." + sign;
    }

    /** 校验并返回 claims；无效或过期返回 null。 */
    public static Map<String, Object> verify(String token) {
        if (token == null) return null;
        String[] parts = token.split("\\.");
        if (parts.length != 3) return null;
        if (!sign(parts[0] + "." + parts[1]).equals(parts[2])) return null;
        try {
            String json = new String(Base64.getUrlDecoder().decode(parts[1]), StandardCharsets.UTF_8);
            Map<String, Object> claims = new LinkedHashMap<>();
            claims.put("uid", Long.parseLong(pick(json, "uid")));
            claims.put("name", pick(json, "name"));
            claims.put("role", pick(json, "role"));
            String authVersion = pick(json, "authVersion");
            claims.put("authVersion", authVersion.isBlank() ? 0 : Integer.parseInt(authVersion));
            long exp = Long.parseLong(pick(json, "exp"));
            if (exp < System.currentTimeMillis()) return null;
            return claims;
        } catch (Exception e) {
            return null;
        }
    }

    // ------------------------------------------------------------ 内部
    private static String pick(String json, String key) {
        String k = "\"" + key + "\":";
        int i = json.indexOf(k);
        if (i < 0) return "";
        int s = i + k.length();
        if (json.charAt(s) == '"') {
            int e = json.indexOf('"', s + 1);
            return json.substring(s + 1, e);
        }
        int e = s;
        while (e < json.length() && ",}".indexOf(json.charAt(e)) < 0) e++;
        return json.substring(s, e);
    }

    private static String esc(String s) {
        return s == null ? "" : s.replace("\\", "\\\\").replace("\"", "\\\"");
    }

    private static String b64(String s) {
        return Base64.getUrlEncoder().withoutPadding()
                .encodeToString(s.getBytes(StandardCharsets.UTF_8));
    }

    private static String sign(String data) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(SECRET.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
            return Base64.getUrlEncoder().withoutPadding()
                    .encodeToString(mac.doFinal(data.getBytes(StandardCharsets.UTF_8)));
        } catch (Exception e) {
            throw new IllegalStateException("签名失败", e);
        }
    }
}
