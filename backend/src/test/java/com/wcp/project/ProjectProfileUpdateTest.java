package com.wcp.project;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.wcp.auth.ProjectAccess;
import org.h2.jdbcx.JdbcDataSource;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockHttpServletRequest;

import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;

class ProjectProfileUpdateTest {

    private JdbcTemplate jdbc;
    private ProjectController controller;
    private final ObjectMapper objectMapper = new ObjectMapper();

    @BeforeEach
    void setUp() {
        JdbcDataSource source = new JdbcDataSource();
        source.setURL("jdbc:h2:mem:" + UUID.randomUUID() + ";MODE=MySQL;DB_CLOSE_DELAY=-1");
        jdbc = new JdbcTemplate(source);
        jdbc.execute("""
                CREATE TABLE sys_project(
                    id BIGINT PRIMARY KEY, code VARCHAR(64), name VARCHAR(64), category VARCHAR(32),
                    owner_user_id BIGINT, year_no INT, coverage VARCHAR(512), district VARCHAR(128),
                    start_date DATE, end_date DATE, org_name VARCHAR(255), source VARCHAR(255), status VARCHAR(16)
                )
                """);
        jdbc.update("""
                INSERT INTO sys_project(id, code, name, coverage, district, start_date, end_date, org_name, source, status)
                VALUES (1, 'P-1', '项目一', '范围', '行政区', '2026-01-01', '2026-12-31', '单位', '来源', 'ACTIVE')
                """);
        controller = new ProjectController(jdbc, new ProjectAccess(jdbc));
    }

    @Test
    void explicitNullAndBlankClearOptionalFieldsWhileOmittedFieldsRemainUnchanged() throws Exception {
        MockHttpServletRequest request = new MockHttpServletRequest();
        request.setAttribute("role", "ADMIN");

        controller.update(1L, objectMapper.readTree("""
                {"coverage": null, "district": "", "startDate": null, "orgName": "新单位"}
                """), request);

        var saved = jdbc.queryForMap("SELECT coverage, district, start_date, end_date, org_name, source FROM sys_project WHERE id = 1");
        assertNull(saved.get("coverage"));
        assertNull(saved.get("district"));
        assertNull(saved.get("start_date"));
        assertEquals(java.sql.Date.valueOf("2026-12-31"), saved.get("end_date"));
        assertEquals("新单位", saved.get("org_name"));
        assertEquals("来源", saved.get("source"));
    }
}
