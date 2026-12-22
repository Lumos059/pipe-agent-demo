package com.wcp;

import com.wcp.auth.ForbiddenException;
import com.wcp.auth.ProjectAccess;
import org.h2.jdbcx.JdbcDataSource;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockHttpServletRequest;

import java.util.List;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

class ProjectAccessTest {

    private JdbcTemplate jdbc;
    private ProjectAccess access;
    private MockHttpServletRequest request;

    @BeforeEach
    void setUp() {
        JdbcDataSource dataSource = new JdbcDataSource();
        dataSource.setURL("jdbc:h2:mem:" + UUID.randomUUID() + ";MODE=MySQL;DB_CLOSE_DELAY=-1");
        jdbc = new JdbcTemplate(dataSource);
        jdbc.execute("""
                CREATE TABLE sys_project (
                    id BIGINT PRIMARY KEY,
                    path VARCHAR(512) NOT NULL,
                    owner_user_id BIGINT
                )
                """);
        jdbc.execute("""
                CREATE TABLE project_member (
                    project_id BIGINT NOT NULL,
                    user_id BIGINT NOT NULL,
                    role VARCHAR(16) NOT NULL,
                    scope VARCHAR(16) NOT NULL
                )
                """);
        jdbc.update("INSERT INTO sys_project(id, path) VALUES (1, '/1'), (2, '/1/2')");
        access = new ProjectAccess(jdbc);
        request = new MockHttpServletRequest();
        request.setAttribute("uid", 10L);
        request.setAttribute("role", "INPUT");
    }

    @Test
    void selfScopeDoesNotGrantChildProject() {
        jdbc.update("INSERT INTO project_member(project_id, user_id, role, scope) VALUES (1, 10, 'INPUT', 'SELF')");
        access.requireInput(request, 1);
        assertThrows(ForbiddenException.class, () -> access.requireView(request, 2));
        assertEquals(List.of(1L), access.visibleProjectIds(request));
    }

    @Test
    void subtreeScopeInheritsReadAndInputButNotManagerAccess() {
        jdbc.update("INSERT INTO project_member(project_id, user_id, role, scope) VALUES (1, 10, 'INPUT', 'SUBTREE')");
        access.requireInput(request, 2);
        assertThrows(ForbiddenException.class, () -> access.requireManager(request, 2));
        assertEquals(List.of(1L, 2L), access.visibleProjectIds(request));
    }

    @Test
    void projectOwnerInheritsManagerAccessToDescendants() {
        jdbc.update("UPDATE sys_project SET owner_user_id = 10 WHERE id = 1");
        access.requireManager(request, 2);
    }

    @Test
    void platformAdminHasGlobalAccess() {
        request.setAttribute("role", "ADMIN");
        access.requireManager(request, 2);
        assertEquals(List.of(1L, 2L), access.visibleProjectIds(request));
    }
}
