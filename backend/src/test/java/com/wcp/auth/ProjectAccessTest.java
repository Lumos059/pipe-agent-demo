package com.wcp.auth;

import org.h2.jdbcx.JdbcDataSource;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockHttpServletRequest;

import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;

class ProjectAccessTest {

    private ProjectAccess access;
    private MockHttpServletRequest request;

    @BeforeEach
    void setUp() {
        JdbcDataSource source = new JdbcDataSource();
        source.setURL("jdbc:h2:mem:" + UUID.randomUUID() + ";MODE=MySQL;DB_CLOSE_DELAY=-1");
        JdbcTemplate jdbc = new JdbcTemplate(source);
        jdbc.execute("CREATE TABLE sys_project(id BIGINT PRIMARY KEY, path VARCHAR(128), owner_user_id BIGINT)");
        jdbc.execute("CREATE TABLE project_member(project_id BIGINT, user_id BIGINT, role VARCHAR(16), scope VARCHAR(16))");
        jdbc.execute("CREATE TABLE project_batch(id BIGINT PRIMARY KEY, project_id BIGINT)");
        jdbc.execute("CREATE TABLE segment(id BIGINT PRIMARY KEY, project_id BIGINT)");
        jdbc.update("INSERT INTO sys_project VALUES (1, '/1', 10), (2, '/2', 20)");
        jdbc.update("INSERT INTO project_member VALUES (1, 9, 'INPUT', 'SELF')");
        jdbc.update("INSERT INTO project_batch VALUES (101, 1), (202, 2)");
        jdbc.update("INSERT INTO segment VALUES (1001, 1)");

        access = new ProjectAccess(jdbc);
        request = new MockHttpServletRequest();
        request.setAttribute("uid", 9L);
        request.setAttribute("role", "INPUT");
    }

    @Test
    void batchAndSegmentAccessCannotCrossProjectBoundaries() {
        assertDoesNotThrow(() -> access.requireBatchInput(request, 101));
        assertThrows(ForbiddenException.class, () -> access.requireBatchView(request, 202));
        assertThrows(ForbiddenException.class, () -> access.requireSegmentView(request, 1001, 202L, false));
    }
}
