package com.wcp.compare;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.wcp.common.NotFoundException;
import com.wcp.scoring.Result;
import com.wcp.segment.SegmentService;
import com.wcp.auth.ProjectAccess;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import jakarta.servlet.http.HttpServletRequest;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;

/** 批次比对：同一根管段跨批次、同一项目跨批次。 */
@RestController
@RequestMapping("/api/compare")
public class CompareController {

    private final JdbcTemplate jdbc;
    private final ObjectMapper mapper;
    private final SegmentService segments;
    private final ProjectAccess access;

    public CompareController(JdbcTemplate jdbc, ObjectMapper mapper, SegmentService segments, ProjectAccess access) {
        this.jdbc = jdbc;
        this.mapper = mapper;
        this.segments = segments;
        this.access = access;
    }

    /** 项目级：逐管段左右对照，标注 批次更新 / 未变化 / 新增 / 退出。 */
    @GetMapping("/segments")
    public Map<String, Object> segments(@RequestParam long projectId,
                                        @RequestParam long batchA,
                                        @RequestParam long batchB,
                                        HttpServletRequest http) {
        access.requireView(http, projectId);
        requireBatchProject(batchA, projectId);
        requireBatchProject(batchB, projectId);
        List<Map<String, Object>> rows = jdbc.query("""
                SELECT s.id, s.code, s.name, s.category,
                       a.score AS a_score, a.level_code AS a_level,
                       b.score AS b_score, b.level_code AS b_level,
                       a.veto_hit AS a_veto, b.veto_hit AS b_veto
                FROM segment s
                LEFT JOIN segment_batch a ON a.segment_id = s.id AND a.batch_id = ?
                LEFT JOIN segment_batch b ON b.segment_id = s.id AND b.batch_id = ?
                WHERE s.project_id = ?
                ORDER BY s.code
                """, (rs, i) -> {
            Map<String, Object> m = new LinkedHashMap<>();
            Double as = rs.getObject("a_score") == null ? null : rs.getDouble("a_score");
            Double bs = rs.getObject("b_score") == null ? null : rs.getDouble("b_score");
            m.put("segmentId", rs.getLong("id"));
            m.put("code", rs.getString("code"));
            m.put("name", rs.getString("name"));
            m.put("categoryName", SegmentService.categoryName(rs.getString("category")));
            m.put("aScore", as);
            m.put("aLevel", rs.getString("a_level"));
            m.put("aVeto", rs.getInt("a_veto") == 1);
            m.put("bScore", bs);
            m.put("bLevel", rs.getString("b_level"));
            m.put("bVeto", rs.getInt("b_veto") == 1);
            m.put("delta", as == null || bs == null ? null : Math.round((bs - as) * 10d) / 10d);
            m.put("type", typeOf(as, bs));
            return m;
        }, batchA, batchB, projectId);

        long up = rows.stream().filter(r -> "批次更新".equals(r.get("type"))
                && r.get("delta") != null && ((Number) r.get("delta")).doubleValue() > 0).count();
        long down = rows.stream().filter(r -> "批次更新".equals(r.get("type"))
                && r.get("delta") != null && ((Number) r.get("delta")).doubleValue() < 0).count();

        Map<String, Object> out = new LinkedHashMap<>();
        out.put("batchA", batchInfo(batchA));
        out.put("batchB", batchInfo(batchB));
        out.put("rows", rows);
        out.put("summary", Map.of(
                "total", rows.size(),
                "changed", rows.stream().filter(r -> "批次更新".equals(r.get("type"))).count(),
                "up", up,
                "down", down,
                "added", rows.stream().filter(r -> "新增".equals(r.get("type"))).count(),
                "removed", rows.stream().filter(r -> "退出".equals(r.get("type"))).count()));
        return out;
    }

    /** 管段级：按标准快照逐维度、逐细项对照。 */
    @GetMapping("/segment/{segmentId}")
    public Map<String, Object> segment(@PathVariable long segmentId,
                                       @RequestParam long batchA,
                                       @RequestParam long batchB,
                                       HttpServletRequest http) {
        access.requireSegmentView(http, segmentId, batchA, false);
        access.requireSegmentView(http, segmentId, batchB, false);
        Map<String, Object> a = dims(segmentId, batchA);
        Map<String, Object> b = dims(segmentId, batchB);
        if (a == null && b == null) throw new NotFoundException("两个批次都没有该管段的评分");

        List<Result.DimScore> da = cast(a == null ? null : a.get("dims"));
        List<Result.DimScore> db = cast(b == null ? null : b.get("dims"));
        Map<String, Result.DimScore> dimensionsA = new LinkedHashMap<>();
        Map<String, Result.DimScore> dimensionsB = new LinkedHashMap<>();
        da.forEach(dimension -> dimensionsA.put(dimension.code(), dimension));
        db.forEach(dimension -> dimensionsB.put(dimension.code(), dimension));
        Set<String> dimensionCodes = new LinkedHashSet<>(dimensionsA.keySet());
        dimensionCodes.addAll(dimensionsB.keySet());
        List<Map<String, Object>> dimensionRows = new ArrayList<>();
        for (String code : dimensionCodes) {
            Result.DimScore x = dimensionsA.get(code);
            Result.DimScore y = dimensionsB.get(code);
            Result.DimScore base = x == null ? y : x;
            Double scoreA = x == null ? null : x.score100();
            Double scoreB = y == null ? null : y.score100();
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("code", base.code());
            m.put("name", base.name());
            m.put("weightA", x == null ? null : x.weight());
            m.put("weightB", y == null ? null : y.weight());
            m.put("aScore", scoreA);
            m.put("bScore", scoreB);
            m.put("delta", scoreA == null || scoreB == null
                    ? null : Math.round((scoreB - scoreA) * 10d) / 10d);
            m.put("type", comparisonType(scoreA, scoreB));
            dimensionRows.add(m);
        }

        List<Map<String, Object>> itemsA = itemRows(segmentId, batchA);
        List<Map<String, Object>> itemsB = itemRows(segmentId, batchB);
        Map<String, Map<String, Object>> itemMapA = indexItems(itemsA);
        Map<String, Map<String, Object>> itemMapB = indexItems(itemsB);
        Set<String> itemKeys = new LinkedHashSet<>(itemMapA.keySet());
        itemKeys.addAll(itemMapB.keySet());
        List<Map<String, Object>> itemRows = new ArrayList<>();
        long changed = 0;
        long added = 0;
        long removed = 0;
        long up = 0;
        long down = 0;
        for (String key : itemKeys) {
            Map<String, Object> x = itemMapA.get(key);
            Map<String, Object> y = itemMapB.get(key);
            Map<String, Object> base = x == null ? y : x;
            Object valueA = x == null ? null : x.get("value");
            Object valueB = y == null ? null : y.get("value");
            Object scoreA = x == null ? null : x.get("score");
            Object scoreB = y == null ? null : y.get("score");
            boolean hasA = x != null && valueA != null;
            boolean hasB = y != null && valueB != null;
            String type;
            if (!hasA && !hasB) type = "无数据";
            else if (!hasA) {
                type = "新增";
                added++;
            } else if (!hasB) {
                type = "退出";
                removed++;
            } else if (Objects.equals(valueA, valueB) && Objects.equals(scoreA, scoreB)
                    && Objects.equals(x.get("source"), y.get("source"))) {
                type = "未变化";
            } else {
                type = "批次更新";
                changed++;
            }
            Double delta = scoreA instanceof Number first && scoreB instanceof Number second
                    ? Math.round((second.doubleValue() - first.doubleValue()) * 10d) / 10d
                    : null;
            if (delta != null && delta > 0) up++;
            if (delta != null && delta < 0) down++;

            Map<String, Object> row = new LinkedHashMap<>();
            row.put("code", base.get("code"));
            row.put("nameA", x == null ? null : x.get("name"));
            row.put("nameB", y == null ? null : y.get("name"));
            row.put("name", base.get("name"));
            row.put("dimensionNameA", x == null ? null : x.get("dimensionName"));
            row.put("dimensionNameB", y == null ? null : y.get("dimensionName"));
            row.put("valueA", valueA);
            row.put("scoreA", scoreA);
            row.put("sourceA", x == null ? null : x.get("source"));
            row.put("valueB", valueB);
            row.put("scoreB", scoreB);
            row.put("sourceB", y == null ? null : y.get("source"));
            row.put("delta", delta);
            row.put("type", type);
            itemRows.add(row);
        }
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("batchA", batchInfo(batchA));
        out.put("batchB", batchInfo(batchB));
        out.put("a", a == null ? Map.of() : a);
        out.put("b", b == null ? Map.of() : b);
        out.put("dims", dimensionRows);
        out.put("items", itemRows);
        out.put("itemSummary", Map.of(
                "total", itemRows.size(), "changed", changed, "added", added, "removed", removed,
                "up", up, "down", down));
        return out;
    }

    // ------------------------------------------------------------ 内部
    private List<Map<String, Object>> itemRows(long segmentId, long batchId) {
        return jdbc.query("""
                SELECT i.code, i.name, d.code AS dimension_code, d.name AS dimension_name,
                       iv.source, iv.raw_value, iv.score
                FROM segment_batch sb
                JOIN std_dimension d ON d.version_id = sb.std_version_id
                JOIN std_item i ON i.dimension_id = d.id
                LEFT JOIN segment_item_value iv
                    ON iv.segment_batch_id = sb.id AND iv.item_code = i.code
                WHERE sb.segment_id = ? AND sb.batch_id = ?
                ORDER BY d.sort_no, i.sort_no, i.code
                """, (rs, i) -> {
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("code", rs.getString("code"));
            item.put("name", rs.getString("name"));
            item.put("dimensionCode", rs.getString("dimension_code"));
            item.put("dimensionName", rs.getString("dimension_name"));
            item.put("source", rs.getString("source"));
            item.put("value", rs.getString("raw_value"));
            item.put("score", rs.getObject("score"));
            return item;
        }, segmentId, batchId);
    }

    private Map<String, Map<String, Object>> indexItems(List<Map<String, Object>> items) {
        Map<String, Map<String, Object>> indexed = new LinkedHashMap<>();
        for (Map<String, Object> item : items) {
            indexed.put(item.get("dimensionCode") + ":" + item.get("code"), item);
        }
        return indexed;
    }

    private String comparisonType(Double a, Double b) {
        if (a == null && b == null) return "无数据";
        if (a == null) return "新增";
        if (b == null) return "退出";
        return Math.abs(a - b) < 0.05 ? "未变化" : "批次更新";
    }

    private Map<String, Object> dims(long segmentId, long batchId) {
        List<Map<String, Object>> rows = jdbc.queryForList(
                "SELECT score, level_code, dim_scores_json FROM segment_batch WHERE segment_id = ? AND batch_id = ?",
                segmentId, batchId);
        if (rows.isEmpty()) return null;
        Map<String, Object> r = rows.get(0);
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("score", r.get("score") == null ? null : ((Number) r.get("score")).doubleValue());
        m.put("levelCode", r.get("level_code"));
        try {
            m.put("dims", mapper.readValue(String.valueOf(r.get("dim_scores_json")),
                    new TypeReference<List<Result.DimScore>>() { }));
        } catch (Exception e) {
            m.put("dims", List.of());
        }
        return m;
    }

    @SuppressWarnings("unchecked")
    private List<Result.DimScore> cast(Object o) {
        return o == null ? List.of() : (List<Result.DimScore>) o;
    }

    private Map<String, Object> batchInfo(long id) {
        List<Map<String, Object>> rows = jdbc.queryForList(
                "SELECT batch_no, year_no FROM project_batch WHERE id = ?", id);
        if (rows.isEmpty()) return Map.of("id", id);
        return Map.of("id", id,
                "batchNo", rows.get(0).get("batch_no"),
                "yearNo", rows.get(0).get("year_no"));
    }

    private void requireBatchProject(long batchId, long projectId) {
        Long actualProjectId = jdbc.query("SELECT project_id FROM project_batch WHERE id = ?",
                rs -> rs.next() ? rs.getLong(1) : null, batchId);
        if (actualProjectId == null) throw new NotFoundException("批次不存在: " + batchId);
        if (actualProjectId != projectId) {
            throw new com.wcp.auth.ForbiddenException("批次不属于指定项目");
        }
    }

    private String typeOf(Double a, Double b) {
        if (a == null && b == null) return "无数据";
        if (a == null) return "新增";
        if (b == null) return "退出";
        return Math.abs(a - b) < 0.05 ? "未变化" : "批次更新";
    }
}
