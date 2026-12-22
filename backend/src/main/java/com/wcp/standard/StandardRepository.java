package com.wcp.standard;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

/** 体检标准只读访问（写入只发生在启动 seeding 阶段）。 */
@Repository
public class StandardRepository {

    private final JdbcTemplate jdbc;
    private final ObjectMapper mapper;
    private final TypeReference<List<Std.Level>> levelList = new TypeReference<>() { };

    public StandardRepository(JdbcTemplate jdbc, ObjectMapper mapper) {
        this.jdbc = jdbc;
        this.mapper = mapper;
    }

    public List<Std.Version> listVersions() {
        return jdbc.query("""
                SELECT id, category, category_name, version_no, version_name, status, effective_date,
                       source, thresholds_json,
                       CASE WHEN locked = 1 OR EXISTS (
                           SELECT 1 FROM project_batch b WHERE b.std_version_id = std_version.id
                       ) THEN 1 ELSE 0 END AS locked,
                       dim_count, item_count, pending
                FROM std_version
                ORDER BY category, version_no
                """, (rs, i) -> mapHeader(rs));
    }

    public Optional<Std.Version> findById(long id) {
        List<Std.Version> rows = jdbc.query("""
                SELECT id, category, category_name, version_no, version_name, status, effective_date,
                       source, thresholds_json,
                       CASE WHEN locked = 1 OR EXISTS (
                           SELECT 1 FROM project_batch b WHERE b.std_version_id = std_version.id
                       ) THEN 1 ELSE 0 END AS locked,
                       dim_count, item_count, pending
                FROM std_version WHERE id = ?
                """, (rs, i) -> mapHeader(rs), id);
        return rows.isEmpty() ? Optional.empty() : Optional.of(withTree(rows.get(0)));
    }

    /** 某类别当前启用版本（版本号降序取第一条 ENABLED）。 */
    public Optional<Std.Version> findCurrent(String category) {
        List<Std.Version> rows = jdbc.query("""
                SELECT id, category, category_name, version_no, version_name, status, effective_date,
                       source, thresholds_json,
                       CASE WHEN locked = 1 OR EXISTS (
                           SELECT 1 FROM project_batch b WHERE b.std_version_id = std_version.id
                       ) THEN 1 ELSE 0 END AS locked,
                       dim_count, item_count, pending
                FROM std_version WHERE category = ? AND status = 'ENABLED'
                ORDER BY version_no DESC
                """, (rs, i) -> mapHeader(rs), category);
        return rows.isEmpty() ? Optional.empty() : Optional.of(withTree(rows.get(0)));
    }

    public boolean exists(String category, String versionNo) {
        Integer n = jdbc.queryForObject(
                "SELECT COUNT(1) FROM std_version WHERE category = ? AND version_no = ?",
                Integer.class, category, versionNo);
        return n != null && n > 0;
    }

    /** 加载完整维度树（维度 → 细项）与否决条款。 */
    private Std.Version withTree(Std.Version header) {
        Map<String, List<Std.Item>> byDim = new LinkedHashMap<>();
        jdbc.query("""
                SELECT i.id, i.code, i.name, i.unit, i.rule_type, i.rule_json, i.veto_on_score,
                       i.no_data_policy, i.basis, i.note, i.online_method, i.offline_method,
                       i.sources, i.default_source, d.code AS dim_code
                FROM std_item i
                JOIN std_dimension d ON d.id = i.dimension_id
                WHERE d.version_id = ?
                ORDER BY d.sort_no, i.sort_no
                """, rs -> {
            String dimCode = rs.getString("dim_code");
            byDim.computeIfAbsent(dimCode, k -> new ArrayList<>()).add(new Std.Item(
                    rs.getLong("id"),
                    dimCode,
                    rs.getString("code"),
                    rs.getString("name"),
                    rs.getString("unit"),
                    rs.getString("rule_type"),
                    parseLevels(rs.getString("rule_json")),
                    (Integer) rs.getObject("veto_on_score"),
                    rs.getString("no_data_policy"),
                    rs.getString("basis"),
                    rs.getString("note"),
                    rs.getString("online_method"),
                    rs.getString("offline_method"),
                    splitSources(rs.getString("sources")),
                    rs.getString("default_source")));
        }, header.id());

        List<Std.Dimension> dims = jdbc.query("""
                SELECT id, code, name, weight, sort_no FROM std_dimension
                WHERE version_id = ? ORDER BY sort_no
                """, (rs, i) -> new Std.Dimension(
                rs.getLong("id"),
                rs.getString("code"),
                rs.getString("name"),
                rs.getBigDecimal("weight").doubleValue(),
                rs.getInt("sort_no"),
                byDim.getOrDefault(rs.getString("code"), List.of())), header.id());

        List<Std.Veto> vetoes = jdbc.query(
                "SELECT code, item_code, veto_text FROM std_veto WHERE version_id = ? ORDER BY code",
                (rs, i) -> new Std.Veto(rs.getString("code"), rs.getString("item_code"), rs.getString("veto_text")),
                header.id());

        return new Std.Version(header.id(), header.category(), header.categoryName(), header.versionNo(),
                header.versionName(), header.status(), header.effectiveDate(), header.source(),
                header.thresholds(), header.locked(), header.dimCount(), header.itemCount(), header.pending(),
                dims, vetoes);
    }

    private Std.Version mapHeader(java.sql.ResultSet rs) throws java.sql.SQLException {
        return new Std.Version(
                rs.getLong("id"),
                rs.getString("category"),
                rs.getString("category_name"),
                rs.getString("version_no"),
                rs.getString("version_name"),
                rs.getString("status"),
                rs.getString("effective_date"),
                rs.getString("source"),
                parseThresholds(rs.getString("thresholds_json")),
                rs.getInt("locked") == 1,
                rs.getInt("dim_count"),
                rs.getInt("item_count"),
                rs.getInt("pending") == 1,
                List.of(),
                List.of());
    }

    private Std.Thresholds parseThresholds(String json) {
        try {
            Map<String, Double> m = mapper.readValue(json == null ? "{}" : json,
                    new TypeReference<Map<String, Double>>() { });
            return new Std.Thresholds(
                    m.getOrDefault("level4", 90d),
                    m.getOrDefault("level3", 80d),
                    m.getOrDefault("level2", 70d));
        } catch (Exception e) {
            return new Std.Thresholds(90, 80, 70);
        }
    }

    private List<Std.Level> parseLevels(String json) {
        try {
            List<Std.Level> levels = mapper.readValue(json, levelList);
            return levels.stream()
                    .sorted((a, b) -> Integer.compare(b.score(), a.score()))
                    .toList();
        } catch (Exception e) {
            throw new IllegalStateException("判定线 JSON 解析失败: " + json, e);
        }
    }

    private List<String> splitSources(String s) {
        if (s == null || s.isBlank()) return List.of("MANUAL");
        return Arrays.stream(s.split(",")).map(String::trim).filter(x -> !x.isEmpty()).toList();
    }

    public JdbcTemplate jdbc() {
        return jdbc;
    }
}
