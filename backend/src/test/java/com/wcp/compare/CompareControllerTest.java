package com.wcp.compare;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.wcp.auth.ProjectAccess;
import com.wcp.scoring.ItemEvaluator;
import com.wcp.scoring.Scorer;
import com.wcp.segment.SegmentService;
import com.wcp.standard.StandardRepository;
import org.h2.jdbcx.JdbcDataSource;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockHttpServletRequest;

import java.util.List;
import java.util.Map;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;

class CompareControllerTest {

    private JdbcTemplate jdbc;
    private SegmentService segments;
    private CompareController controller;
    private MockHttpServletRequest request;

    @BeforeEach
    void setUp() {
        JdbcDataSource dataSource = new JdbcDataSource();
        dataSource.setURL("jdbc:h2:mem:" + UUID.randomUUID() + ";MODE=MySQL;DB_CLOSE_DELAY=-1");
        jdbc = new JdbcTemplate(dataSource);
        jdbc.execute("CREATE TABLE sys_project(id BIGINT PRIMARY KEY, name VARCHAR(128))");
        jdbc.execute("""
                CREATE TABLE segment(
                    id BIGINT PRIMARY KEY, project_id BIGINT, node_id BIGINT, code VARCHAR(64),
                    name VARCHAR(128), category VARCHAR(32)
                )
                """);
        jdbc.execute("""
                CREATE TABLE project_batch(
                    id BIGINT PRIMARY KEY, project_id BIGINT, batch_no VARCHAR(64),
                    year_no INT, round_no INT, std_version_id BIGINT
                )
                """);
        jdbc.execute("CREATE TABLE std_version(id BIGINT PRIMARY KEY, version_no VARCHAR(32))");
        jdbc.execute("""
                CREATE TABLE std_dimension(
                    id BIGINT PRIMARY KEY, version_id BIGINT, code VARCHAR(32), name VARCHAR(128),
                    weight DOUBLE, sort_no INT
                )
                """);
        jdbc.execute("""
                CREATE TABLE std_item(
                    id BIGINT PRIMARY KEY, dimension_id BIGINT, code VARCHAR(32),
                    name VARCHAR(128), sort_no INT
                )
                """);
        jdbc.execute("""
                CREATE TABLE segment_batch(
                    id BIGINT PRIMARY KEY, segment_id BIGINT, batch_id BIGINT, std_version_id BIGINT,
                    status VARCHAR(16), score DOUBLE, dim_scores_json TEXT, level_code VARCHAR(8),
                    level_name VARCHAR(32), veto_hit INT, item_count INT, filled_count INT,
                    report_no VARCHAR(64), submitted_by BIGINT, submitted_at TIMESTAMP
                )
                """);
        jdbc.execute("""
                CREATE TABLE segment_item_value(
                    segment_batch_id BIGINT, item_code VARCHAR(32), source VARCHAR(16),
                    raw_value VARCHAR(255), score INT
                )
                """);
        jdbc.execute("CREATE TABLE sys_user(id BIGINT PRIMARY KEY, name VARCHAR(128))");

        jdbc.update("INSERT INTO sys_project VALUES (1, '试点项目')");
        jdbc.update("INSERT INTO segment VALUES (1, 1, 1, 'MW-S001', '测试管段', 'MUNICIPAL_WATER')");
        jdbc.update("INSERT INTO project_batch VALUES (1, 1, 'B-2025', 2025, 1, 1), (2, 1, 'B-2026', 2026, 1, 2)");
        jdbc.update("INSERT INTO std_version VALUES (1, 'V1.0'), (2, 'V1.1')");
        jdbc.update("INSERT INTO std_dimension VALUES (1, 1, 'D1', '运行状况', 100, 1), (2, 2, 'D1', '运行状况', 100, 1)");
        jdbc.update("INSERT INTO std_item VALUES (1, 1, 'I1', '漏损率', 1), (2, 2, 'I1', '漏损率', 1), (3, 2, 'I2', '压力状态', 2)");
        jdbc.update("INSERT INTO sys_user VALUES (10, '测试员')");
        String dimensionScoresA = """
                [{"code":"D1","name":"运行状况","weight":100,"effectiveWeight":100,"avgScore":3,"score100":75,"itemCount":1,"filledCount":1}]
                """.trim();
        String dimensionScoresB = """
                [{"code":"D1","name":"运行状况","weight":100,"effectiveWeight":100,"avgScore":3.5,"score100":87.5,"itemCount":2,"filledCount":2}]
                """.trim();
        jdbc.update("""
                INSERT INTO segment_batch VALUES
                (11, 1, 1, 1, 'SUBMITTED', 75, ?, 'III', '评估后更换', 0, 1, 1, 'RPT-25', 10, TIMESTAMP '2025-12-01 10:00:00'),
                (12, 1, 2, 2, 'SUBMITTED', 87.5, ?, 'III', '评估后更换', 0, 2, 2, 'RPT-26', 10, TIMESTAMP '2026-12-01 10:00:00')
                """, dimensionScoresA, dimensionScoresB);
        jdbc.update("""
                INSERT INTO segment_item_value VALUES
                    (11, 'I1', 'MANUAL', '12', 3),
                    (12, 'I1', 'MANUAL', '8', 4),
                    (12, 'I2', 'API', '0.8', 2)
                """);

        ObjectMapper mapper = new ObjectMapper();
        ProjectAccess access = new ProjectAccess(jdbc);
        segments = new SegmentService(jdbc, new StandardRepository(jdbc, mapper),
                new Scorer(new ItemEvaluator(), "TEST"), mapper);
        controller = new CompareController(jdbc, mapper, segments, access);
        request = new MockHttpServletRequest();
        request.setAttribute("role", "ADMIN");
    }

    @Test
    void comparesItemValuesAndScoresAcrossBatchSnapshots() {
        Map<String, Object> result = controller.segment(1, 1, 2, request);

        List<Map<String, Object>> items = (List<Map<String, Object>>) result.get("items");
        assertEquals(2, items.size());
        assertEquals("12", items.get(0).get("valueA"));
        assertEquals("8", items.get(0).get("valueB"));
        assertEquals(1.0, items.get(0).get("delta"));
        assertEquals("批次更新", items.get(0).get("type"));
        assertEquals("新增", items.get(1).get("type"));

        Map<String, Object> summary = (Map<String, Object>) result.get("itemSummary");
        assertEquals(1L, summary.get("changed"));
        assertEquals(1L, summary.get("added"));
        assertEquals(1L, summary.get("up"));
    }

    @Test
    void listsOnlyScoredHistoryInNewestFirstOrder() {
        Map<String, Object> history = segments.segmentHistory(1);

        List<Map<String, Object>> records = (List<Map<String, Object>>) history.get("records");
        assertEquals(2, records.size());
        assertEquals("B-2026", records.get(0).get("batchNo"));
        assertEquals("RPT-26", records.get(0).get("reportNo"));
        assertEquals("测试员", records.get(0).get("submittedBy"));
    }
}
