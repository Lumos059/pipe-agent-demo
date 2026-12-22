package com.wcp;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.wcp.auth.ProjectAccess;
import com.wcp.scoring.ItemEvaluator;
import com.wcp.standard.StandardRepository;
import com.wcp.standard.StandardVersionService;
import com.wcp.standard.Std;
import org.h2.jdbcx.JdbcDataSource;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

import java.util.List;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

class StandardVersionServiceTest {

    private JdbcTemplate jdbc;
    private StandardRepository repository;
    private StandardVersionService service;

    @BeforeEach
    void setUp() {
        JdbcDataSource dataSource = new JdbcDataSource();
        dataSource.setURL("jdbc:h2:mem:" + UUID.randomUUID() + ";MODE=MySQL;DB_CLOSE_DELAY=-1");
        jdbc = new JdbcTemplate(dataSource);
        jdbc.execute("""
                CREATE TABLE std_version (
                    id BIGINT AUTO_INCREMENT PRIMARY KEY, category VARCHAR(32), category_name VARCHAR(64),
                    version_no VARCHAR(32), version_name VARCHAR(128), status VARCHAR(16),
                    effective_date DATE, source VARCHAR(255), thresholds_json TEXT, degrade_json TEXT,
                    locked INT DEFAULT 0, dim_count INT, item_count INT, pending INT
                )
                """);
        jdbc.execute("""
                CREATE TABLE std_dimension (
                    id BIGINT AUTO_INCREMENT PRIMARY KEY, version_id BIGINT, code VARCHAR(32),
                    name VARCHAR(128), weight DECIMAL(6,2), sort_no INT
                )
                """);
        jdbc.execute("""
                CREATE TABLE std_item (
                    id BIGINT AUTO_INCREMENT PRIMARY KEY, dimension_id BIGINT, code VARCHAR(32),
                    name VARCHAR(255), unit VARCHAR(16), rule_type VARCHAR(16), rule_json TEXT,
                    veto_on_score INT, no_data_policy VARCHAR(32), basis VARCHAR(512), note VARCHAR(255),
                    online_method VARCHAR(512), offline_method VARCHAR(512), sources VARCHAR(64),
                    default_source VARCHAR(16), sort_no INT
                )
                """);
        jdbc.execute("""
                CREATE TABLE std_veto (
                    id BIGINT AUTO_INCREMENT PRIMARY KEY, version_id BIGINT, code VARCHAR(32),
                    item_code VARCHAR(32), veto_text VARCHAR(512)
                )
                """);
        jdbc.execute("CREATE TABLE project_batch (id BIGINT AUTO_INCREMENT PRIMARY KEY, std_version_id BIGINT)");
        ObjectMapper mapper = new ObjectMapper();
        repository = new StandardRepository(jdbc, mapper);
        service = new StandardVersionService(jdbc, repository, mapper, new ItemEvaluator());

        jdbc.update("""
                INSERT INTO std_version(category, category_name, version_no, version_name, status,
                    effective_date, source, thresholds_json, degrade_json, locked, dim_count, item_count, pending)
                VALUES ('GAS', '燃气管道', 'V1.0', '基础版', 'ENABLED', DATE '2025-01-01',
                    '测试标准', '{"level4":90,"level3":80,"level2":70}', '{}', 0, 1, 1, 0)
                """);
        jdbc.update("INSERT INTO std_dimension(version_id, code, name, weight, sort_no) VALUES (1, 'D1', '安全', 100, 1)");
        jdbc.update("""
                INSERT INTO std_item(dimension_id, code, name, rule_type, rule_json, no_data_policy,
                    sources, default_source, sort_no)
                VALUES (1, 'G-01', '压力状态', 'NUMERIC',
                    '[{"score":4,"ge":90},{"score":3,"ge":80,"lt":90},{"score":2,"ge":70,"lt":80},{"score":1,"lt":70}]',
                    'EXCLUDE', 'MANUAL,API', 'MANUAL', 1)
                """);
    }

    @Test
    void clonesVersionTreeAndPublishesDraft() {
        Std.Version draft = service.createDraft(1, new StandardVersionService.DraftRequest("V1.1", "升级版"));
        assertEquals("DRAFT", draft.status());
        assertEquals("GAS", draft.category());
        assertEquals("G-01", draft.dimensions().get(0).items().get(0).code());

        Std.Version published = service.publish(draft.id());
        assertEquals("ENABLED", published.status());
        assertEquals("ARCHIVED", repository.findById(1).orElseThrow().status());
    }

    @Test
    void rejectsPublishingInvalidDimensionWeight() {
        Std.Version draft = service.createDraft(1, new StandardVersionService.DraftRequest("V1.1", "升级版"));
        Std.Dimension original = draft.dimensions().get(0);
        Std.Dimension invalid = new Std.Dimension(original.id(), original.code(), original.name(),
                80, original.sortNo(), original.items());
        service.updateDraft(draft.id(), new StandardVersionService.UpdateRequest(
                draft.versionName(), draft.effectiveDate(), draft.source(), draft.thresholds(),
                List.of(invalid), draft.vetoClauses()));
        assertThrows(IllegalArgumentException.class, () -> service.publish(draft.id()));
    }

    @Test
    void preventsEditingPublishedOrBatchReferencedVersion() {
        Std.Version draft = service.createDraft(1, new StandardVersionService.DraftRequest("V1.1", "升级版"));
        service.publish(draft.id());
        assertThrows(IllegalArgumentException.class, () -> service.updateDraft(draft.id(),
                new StandardVersionService.UpdateRequest("改名", null, null, null, null, null)));

        Std.Version another = service.createDraft(1, new StandardVersionService.DraftRequest("V1.2", "再升级"));
        jdbc.update("INSERT INTO project_batch(std_version_id) VALUES (?)", another.id());
        assertThrows(IllegalArgumentException.class, () -> service.updateDraft(another.id(),
                new StandardVersionService.UpdateRequest("改名", null, null, null, null, null)));
    }
}
