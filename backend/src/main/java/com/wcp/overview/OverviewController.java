package com.wcp.overview;

import com.wcp.auth.ProjectAccess;
import org.springframework.jdbc.core.JdbcTemplate;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 总览：KPI 卡 + 等级分布 + 分类均分。
 * <p>口径说明：项目得分 = 本批次已录管段得分的算术平均（每根 1 票、等权），
 * 与报告口径一致，避免"总览一个数、报告另一个数"。
 */
@RestController
@RequestMapping("/api/overview")
public class OverviewController {

    private final JdbcTemplate jdbc;
    private final ProjectAccess access;

    public OverviewController(JdbcTemplate jdbc, ProjectAccess access) {
        this.jdbc = jdbc;
        this.access = access;
    }

    @GetMapping
    public Map<String, Object> overview(@RequestParam(required = false) Long batchId, HttpServletRequest http) {
        Long batch = batchId;
        if (batch == null) {
            List<Long> visible = access.visibleProjectIds(http);
            if (visible.isEmpty()) {
                Map<String, Object> empty = new LinkedHashMap<>();
                empty.put("empty", true);
                return empty;
            }
            String placeholders = String.join(",", java.util.Collections.nCopies(visible.size(), "?"));
            batch = jdbc.query("SELECT MIN(id) FROM project_batch WHERE project_id IN (" + placeholders + ")",
                    rs -> rs.next() ? (Long) rs.getObject(1) : null, visible.toArray());
        }
        Map<String, Object> out = new LinkedHashMap<>();
        if (batch == null) {
            out.put("empty", true);
            return out;
        }
        access.requireBatchView(http, batch);
        Long projectId = jdbc.queryForObject(
                "SELECT project_id FROM project_batch WHERE id = ?", Long.class, batch);

        Integer segments = jdbc.queryForObject(
                "SELECT COUNT(1) FROM segment WHERE project_id = ?", Integer.class, projectId);
        Integer submitted = jdbc.queryForObject("""
                SELECT COUNT(1) FROM segment_batch sb
                JOIN segment s ON s.id = sb.segment_id
                WHERE sb.batch_id = ? AND sb.status = 'SUBMITTED'
                """, Integer.class, batch);
        Integer veto = jdbc.queryForObject("""
                SELECT COUNT(1) FROM segment_batch
                WHERE batch_id = ? AND status = 'SUBMITTED' AND veto_hit = 1
                """, Integer.class, batch);
        Double avg = jdbc.queryForObject("""
                SELECT AVG(score) FROM segment_batch
                WHERE batch_id = ? AND status = 'SUBMITTED'
                """, Double.class, batch);

        out.put("batchId", batch);
        out.put("projectId", projectId);
        out.put("segmentCount", segments == null ? 0 : segments);
        out.put("submittedCount", submitted == null ? 0 : submitted);
        out.put("vetoCount", veto == null ? 0 : veto);
        out.put("avgScore", avg == null ? null : Math.round(avg * 10d) / 10d);
        out.put("levelDist", levelDist(batch));
        out.put("categoryDist", categoryDist(batch));
        return out;
    }

    private List<Map<String, Object>> levelDist(long batchId) {
        Map<String, Integer> counts = new LinkedHashMap<>();
        for (String c : List.of("IV", "III", "II", "I")) counts.put(c, 0);
        jdbc.query("""
                SELECT level_code, COUNT(1) AS n FROM segment_batch
                WHERE batch_id = ? AND status = 'SUBMITTED' AND level_code IS NOT NULL
                GROUP BY level_code
                """, rs -> {
            counts.put(rs.getString("level_code"), rs.getInt("n"));
        }, batchId);

        List<Map<String, Object>> rows = new ArrayList<>();
        for (String code : List.of("IV", "III", "II", "I")) {
            rows.add(Map.of(
                    "code", code,
                    "name", switch (code) {
                        case "IV" -> "继续运行";
                        case "III" -> "评估后更换";
                        case "II" -> "限期更换";
                        default -> "强制更换";
                    },
                    "count", counts.getOrDefault(code, 0)));
        }
        return rows;
    }

    /**
     * 项目群视角：把下级各专业子项目的最新批次汇总到一起。
     * <p>用途：五类管道（市政/建筑/燃气/排水/消防）各自独立批次，但老板要看的是"这个片区整体怎么样"。
     */
    @GetMapping("/group")
    public Map<String, Object> groupOverview(@RequestParam long groupId, HttpServletRequest http) {
        access.requireView(http, groupId);
        List<Long> visibleProjectIds = access.visibleProjectIds(http);
        String path = jdbc.queryForObject("SELECT path FROM sys_project WHERE id = ?", String.class, groupId);
        List<Map<String, Object>> children = jdbc.query("""
                SELECT id, name, category FROM sys_project
                WHERE (path = ? OR path LIKE ?) AND id <> ? ORDER BY id
                """, (rs, i) -> {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("id", rs.getLong("id"));
            m.put("name", rs.getString("name"));
            m.put("category", rs.getString("category"));
            return m;
        }, path, path + "/%", groupId);

        int total = 0, submitted = 0, veto = 0;
        double sum = 0;
        Map<String, Integer> dist = new LinkedHashMap<>();
        for (String c : List.of("IV", "III", "II", "I")) dist.put(c, 0);

        List<Map<String, Object>> categories = new ArrayList<>();
        List<Map<String, Object>> pending = new ArrayList<>();
        List<Map<String, Object>> childRows = new ArrayList<>();

        for (Map<String, Object> child : children) {
            long pid = ((Number) child.get("id")).longValue();
            if (!visibleProjectIds.contains(pid)) continue;
            String cat = (String) child.get("category");
            List<Map<String, Object>> batches = jdbc.queryForList(
                    "SELECT id, batch_no FROM project_batch WHERE project_id = ? ORDER BY year_no DESC, id DESC",
                    pid);
            Long batchId = batches.isEmpty() ? null : ((Number) batches.get(0).get("id")).longValue();
            String batchNo = batches.isEmpty() ? null : (String) batches.get(0).get("batch_no");

            int t = 0, d = 0, v = 0;
            double s = 0;
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("projectId", pid);
            row.put("name", child.get("name"));
            row.put("category", cat);
            row.put("categoryName", com.wcp.segment.SegmentService.categoryName(cat));
            row.put("batchId", batchId);
            row.put("batchNo", batchNo);

            if (batchId != null) {
                List<Map<String, Object>> segs = jdbc.query("""
                        SELECT s.id, s.code, s.name, sb.score, sb.level_code, sb.veto_hit, sb.status
                        FROM segment s
                        LEFT JOIN segment_batch sb ON sb.segment_id = s.id AND sb.batch_id = ?
                        WHERE s.project_id = ? ORDER BY s.code
                        """, (rs, i) -> {
                    Map<String, Object> m = new LinkedHashMap<>();
                    m.put("id", rs.getLong("id"));
                    m.put("code", rs.getString("code"));
                    m.put("name", rs.getString("name"));
                    m.put("score", rs.getObject("score") == null ? null : rs.getDouble("score"));
                    m.put("levelCode", rs.getString("level_code"));
                    m.put("veto", rs.getInt("veto_hit") == 1);
                    m.put("status", rs.getString("status"));
                    return m;
                }, batchId, pid);

                for (Map<String, Object> seg : segs) {
                    t++;
                    if (seg.get("score") != null) {
                        d++;
                        s += ((Number) seg.get("score")).doubleValue();
                        String lv = (String) seg.get("levelCode");
                        if (lv != null && dist.containsKey(lv)) dist.merge(lv, 1, Integer::sum);
                        if (Boolean.TRUE.equals(seg.get("veto"))) v++;
                    }
                    if (!"SUBMITTED".equals(seg.get("status")) && pending.size() < 8) {
                        Map<String, Object> pm = new LinkedHashMap<>();
                        pm.put("id", seg.get("id"));
                        pm.put("code", seg.get("code"));
                        pm.put("name", seg.get("name"));
                        pm.put("categoryName", com.wcp.segment.SegmentService.categoryName(cat));
                        pm.put("batchId", batchId);
                        pending.add(pm);
                    }
                }
            }
            total += t;
            submitted += d;
            veto += v;
            sum += s;
            row.put("total", t);
            row.put("done", d);
            row.put("vetoCount", v);
            row.put("avgScore", d == 0 ? null : Math.round(s / d * 10d) / 10d);
            categories.add(row);
            childRows.add(row);
        }

        List<Map<String, Object>> levelDist = new ArrayList<>();
        for (String c : List.of("IV", "III", "II", "I")) {
            levelDist.add(Map.of("code", c, "name", switch (c) {
                case "IV" -> "继续运行";
                case "III" -> "评估后更换";
                case "II" -> "限期更换";
                default -> "强制更换";
            }, "count", dist.getOrDefault(c, 0)));
        }

        Map<String, Object> kpi = new LinkedHashMap<>();
        kpi.put("segments", total);
        kpi.put("submitted", submitted);
        kpi.put("pending", total - submitted);
        kpi.put("vetoCount", veto);
        kpi.put("avgScore", submitted == 0 ? null : Math.round(sum / submitted * 10d) / 10d);
        kpi.put("progress", total == 0 ? 0 : Math.round(submitted * 100.0 / total));

        Map<String, Object> out = new LinkedHashMap<>();
        out.put("groupId", groupId);
        out.put("kpi", kpi);
        out.put("levelDist", levelDist);
        out.put("categories", categories);
        out.put("children", childRows);
        out.put("pending", pending);
        return out;
    }

    private List<Map<String, Object>> categoryDist(long batchId) {        return jdbc.query("""
                SELECT s.category,
                       COUNT(1) AS total,
                       SUM(CASE WHEN sb.status = 'SUBMITTED' THEN 1 ELSE 0 END) AS done,
                       AVG(CASE WHEN sb.status = 'SUBMITTED' THEN sb.score END) AS avg_score
                FROM segment s
                LEFT JOIN segment_batch sb ON sb.segment_id = s.id AND sb.batch_id = ?
                GROUP BY s.category
                """, (rs, i) -> {
            Double a = rs.getObject("avg_score") == null ? null : rs.getDouble("avg_score");
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("category", rs.getString("category"));
            m.put("name", com.wcp.segment.SegmentService.categoryName(rs.getString("category")));
            m.put("total", rs.getInt("total"));
            m.put("done", rs.getInt("done"));
            m.put("avgScore", a == null ? null : Math.round(a * 10d) / 10d);
            return m;
        }, batchId);
    }
}
