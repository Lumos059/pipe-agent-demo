package com.wcp.auth;

import org.h2.jdbcx.JdbcDataSource;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;

import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class PasswordChangeTest {

    private JdbcTemplate jdbc;
    private AuthController auth;
    private AuthInterceptor interceptor;

    @BeforeEach
    void setUp() {
        JdbcDataSource source = new JdbcDataSource();
        source.setURL("jdbc:h2:mem:" + UUID.randomUUID() + ";MODE=MySQL;DB_CLOSE_DELAY=-1");
        jdbc = new JdbcTemplate(source);
        jdbc.execute("""
                CREATE TABLE sys_user(
                    id BIGINT PRIMARY KEY, name VARCHAR(64), phone VARCHAR(32), role VARCHAR(16),
                    password_hash VARCHAR(128), status VARCHAR(16), auth_version INT NOT NULL DEFAULT 0
                )
                """);
        jdbc.update("INSERT INTO sys_user VALUES (1, '成员', '13800000000', 'INPUT', ?, 'ACTIVE', 0)",
                PasswordService.hash("oldPass123"));
        auth = new AuthController(jdbc);
        interceptor = new AuthInterceptor("test-service", jdbc);
    }

    @Test
    void passwordChangeInvalidatesExistingTokensAndAllowsNewLogin() throws Exception {
        String oldToken = TokenService.issue(1, "成员", "INPUT", 0);

        auth.changePassword(1L, new AuthController.PasswordRequest("oldPass123", "newPass456"));

        MockHttpServletResponse oldResponse = new MockHttpServletResponse();
        assertFalse(interceptor.preHandle(request(oldToken), oldResponse, new Object()));
        assertEquals(401, oldResponse.getStatus());

        var login = auth.login(new AuthController.LoginRequest("13800000000", "newPass456"));
        String newToken = (String) login.get("token");
        MockHttpServletResponse newResponse = new MockHttpServletResponse();
        assertTrue(interceptor.preHandle(request(newToken), newResponse, new Object()));
    }

    private MockHttpServletRequest request(String token) {
        MockHttpServletRequest request = new MockHttpServletRequest();
        request.addHeader("Authorization", "Bearer " + token);
        return request;
    }
}
