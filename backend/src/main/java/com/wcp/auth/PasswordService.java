package com.wcp.auth;

import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.PBEKeySpec;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.Base64;

/** 口令散列：PBKDF2-HmacSHA256（JDK 自带，不引 Spring Security）。 */
public final class PasswordService {

    private static final int ITER = 12000;
    private static final int KEY_LEN = 256;
    private static final SecureRandom RND = new SecureRandom();

    private PasswordService() {
    }

    /** 返回 "salt$hash"（都是 Base64）。 */
    public static String hash(String raw) {
        byte[] salt = new byte[16];
        RND.nextBytes(salt);
        byte[] dk = pbkdf2(raw.toCharArray(), salt);
        return b64(salt) + "$" + b64(dk);
    }

    public static boolean verify(String raw, String stored) {
        if (raw == null || stored == null) return false;
        int i = stored.indexOf('$');
        if (i < 0) return false;
        byte[] salt = Base64.getDecoder().decode(stored.substring(0, i));
        byte[] expected = Base64.getDecoder().decode(stored.substring(i + 1));
        byte[] actual = pbkdf2(raw.toCharArray(), salt);
        if (actual.length != expected.length) return false;
        int diff = 0;
        for (int k = 0; k < actual.length; k++) diff |= actual[k] ^ expected[k];
        return diff == 0;
    }

    private static byte[] pbkdf2(char[] raw, byte[] salt) {
        try {
            PBEKeySpec spec = new PBEKeySpec(raw, salt, ITER, KEY_LEN);
            return SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded();
        } catch (Exception e) {
            throw new IllegalStateException("口令散列失败", e);
        }
    }

    private static String b64(byte[] b) {
        return Base64.getEncoder().encodeToString(b);
    }

    public static String sha256Hex(String s) {
        try {
            var md = java.security.MessageDigest.getInstance("SHA-256");
            byte[] d = md.digest(s.getBytes(StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder();
            for (byte x : d) sb.append(String.format("%02x", x));
            return sb.toString();
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }
}
