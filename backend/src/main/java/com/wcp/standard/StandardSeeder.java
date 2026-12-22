package com.wcp.standard;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.core.io.Resource;
import org.springframework.core.io.support.PathMatchingResourcePatternResolver;
import org.springframework.core.annotation.Order;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.stereotype.Component;

import java.nio.charset.StandardCharsets;
import java.sql.PreparedStatement;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.List;

/**
 * 启动时把 classpath:standards/*.json 灌入标准表。
 * <p>JSON 是标准的**唯一维护入口**（业务方可读可改），DB 只是运行时载体；
 * 已存在（category + versionNo）则跳过，避免覆盖人工在页面上的调整。
 */
@Component
@Order(1)
public class StandardSeeder implements ApplicationRunner {

    private static final Logger log = LoggerFactory.getLogger(StandardSeeder.class);

    private final JdbcTemplate jdbc;
    private final ObjectMapper mapper;

    public StandardSeeder(JdbcTemplate jdbc, ObjectMapper mapper) {
        this.jdbc = jdbc;
        this.mapper = mapper;
    }

    @Override
    public void run(ApplicationArguments args) throws Exception {
        Resource[] resources = new PathMatchingResourcePatternResolver()
                .getResources("classpath:standards/*.json");
        int loaded = 0;
        for (Resource res : resources) {
            String json = new String(res.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
            // 业务方常用记事本/Excel 改这些 JSON，会带 UTF-8 BOM，这里统一剥掉
            if (!json.isEmpty() && json.charAt(0) == '\uFEFF') {
                json = json.substring(1);
            }
            JsonNode root = mapper.readTree(json.trim());
            String category = root.path("category").asText();
            String versionNo = root.path("versionNo").asText();
            if (jdbc.queryForObject(
                    "SELECT COUNT(1) FROM std_version WHERE category = ? AND version_no = ?",
                    Integer.class, category, versionNo) > 0) {
                continue;
            }
            seed(root);
            loaded++;
            log.info("标准已导入: {} {} ({})", category, versionNo, res.getFilename());
        }
        log.info("标准种子完成，本次新增 {} 个版本；库中版本数 {}",
                loaded, jdbc.queryForObject("SELECT COUNT(1) FROM std_version", Integer.class));
    }

    private void seed(JsonNode root) {
        String category = root.path("category").asText();
        boolean pending = root.path("pending").asBoolean(false);
        JsonNode thresholds = root.path("thresholds");
        int dimCount = root.path("dimensions").size();
        int itemCount = 0;
        for (JsonNode d : root.path("dimensions")) {
            itemCount += d.path("items").size();
        }
        if (itemCount == 0) {
            itemCount = root.path("itemCount").asInt(0);
        }

        KeyHolder kh = new GeneratedKeyHolder();
        final String insertVersion = """
                INSERT INTO std_version(category, category_name, version_no, version_name, status,
                    effective_date, source, thresholds_json, degrade_json, dim_count, item_count, pending)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                """;
        final String degradeJson = root.path("degrade").toString();
        final int finalItemCount = itemCount;
        jdbc.update(con -> {
            PreparedStatement ps = con.prepareStatement(insertVersion, new String[]{"id"});
            ps.setString(1, category);
            ps.setString(2, root.path("categoryName").asText());
            ps.setString(3, root.path("versionNo").asText());
            ps.setString(4, root.path("versionName").asText());
            ps.setString(5, "ENABLED");
            ps.setString(6, root.path("effectiveDate").asText(null));
            ps.setString(7, root.path("source").asText(null));
            ps.setString(8, thresholds.toString());
            ps.setString(9, degradeJson);
            ps.setInt(10, dimCount);
            ps.setInt(11, finalItemCount);
            ps.setInt(12, pending ? 1 : 0);
            return ps;
        }, kh);
        long versionId = kh.getKey().longValue();

        int dimSort = 0;
        for (JsonNode d : root.path("dimensions")) {
            dimSort++;
            KeyHolder dkh = new GeneratedKeyHolder();
            final int sort = dimSort;
            jdbc.update(con -> {
                PreparedStatement ps = con.prepareStatement(
                        "INSERT INTO std_dimension(version_id, code, name, weight, sort_no) VALUES (?,?,?,?,?)",
                        new String[]{"id"});
                ps.setLong(1, versionId);
                ps.setString(2, d.path("code").asText());
                ps.setString(3, d.path("name").asText());
                ps.setBigDecimal(4, java.math.BigDecimal.valueOf(d.path("weight").asDouble()));
                ps.setInt(5, sort);
                return ps;
            }, dkh);
            long dimId = dkh.getKey().longValue();

            int itemSort = 0;
            for (JsonNode it : d.path("items")) {
                itemSort++;
                final int is = itemSort;
                final String ruleJson = it.path("levels").toString();
                final String sources = joinSources(it.path("sources"));
                jdbc.update("""
                        INSERT INTO std_item(dimension_id, code, name, unit, rule_type, rule_json, veto_on_score,
                            no_data_policy, basis, note, online_method, offline_method, sources, default_source, sort_no)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                        """,
                        dimId,
                        it.path("code").asText(),
                        it.path("name").asText(),
                        nullable(it, "unit"),
                        it.path("ruleType").asText("QUALITATIVE"),
                        ruleJson,
                        it.hasNonNull("vetoOnScore") ? it.get("vetoOnScore").asInt() : null,
                        it.path("noDataPolicy").asText("EXCLUDE"),
                        nullable(it, "basis"),
                        nullable(it, "note"),
                        nullable(it, "online"),
                        nullable(it, "offline"),
                        sources,
                        it.path("defaultSource").asText("MANUAL"),
                        is);
            }
        }

        for (JsonNode v : root.path("vetoClauses")) {
            jdbc.update("INSERT INTO std_veto(version_id, code, item_code, veto_text) VALUES (?,?,?,?)",
                    versionId,
                    v.path("code").asText(),
                    nullable(v, "itemCode"),
                    v.path("text").asText());
        }
    }

    private String joinSources(JsonNode arr) {
        List<String> out = new ArrayList<>();
        arr.forEach(n -> out.add(n.asText()));
        return out.isEmpty() ? "MANUAL,API" : String.join(",", out);
    }

    private String nullable(JsonNode node, String field) {
        return node.hasNonNull(field) ? node.get(field).asText() : null;
    }
}
