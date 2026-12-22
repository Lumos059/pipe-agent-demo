package com.wcp.report;

import com.wcp.common.NotFoundException;
import com.wcp.scoring.Result;
import com.wcp.scoring.Scorer;
import com.wcp.segment.SegmentService;
import com.wcp.auth.ProjectAccess;
import com.wcp.standard.Std;
import org.springframework.jdbc.core.JdbcTemplate;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 报告数据：管段级 + 项目级。
 * <p>只负责"给数据"，排版在 PC 端（A4 可打印）与智能体（文字摘要 + 播报）各自实现，
 * 但数字同源：全部来自评分引擎落库结果，不另算一套。
 */
@RestController
@RequestMapping("/api/reports")
public class ReportController {

    private static final DateTimeFormatter FMT = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm");
    private static final Std.Thresholds T = new Std.Thresholds(90, 80, 70);

    private final JdbcTemplate jdbc;
    private final SegmentService segments;
    private final ProjectAccess access;

    public ReportController(JdbcTemplate jdbc, SegmentService segments, ProjectAccess access) {
        this.jdbc = jdbc;
        this.segments = segments;
        this.access = access;
    }

    // ------------------------------------------------------------ 管段报告
    @GetMapping("/segment/{segmentId}")
    public Map<String, Object> segmentReport(@PathVariable long segmentId,
                                             @RequestParam long batchId,
                                             HttpServletRequest http) {
        access.requireSegmentView(http, segmentId, batchId, false);
        Result.ScoreResult r = segments.result(segmentId, batchId);

        Map<String, Object> seg = one("""
                SELECT s.code, s.name, s.category, s.project_id, s.node_id, s.owner_user_id,
                       p.code AS project_code, p.name AS project_name, p.path AS project_path,
                       n.name AS node_name, u.name AS owner_name
                FROM segment s
                JOIN sys_project p ON p.id = s.project_id
                LEFT JOIN sys_project n ON n.id = s.node_id
                LEFT JOIN sys_user u ON u.id = s.owner_user_id
                WHERE s.id = ?
                """, segmentId);
        Map<String, Object> batch = one("""
                SELECT b.batch_no, b.year_no, v.version_no, sb.report_no, sb.submitted_by,
                       sb.submitted_at, submitter.name AS submitted_by_name
                FROM segment_batch sb
                JOIN project_batch b ON b.id = sb.batch_id
                LEFT JOIN std_version v ON v.id = sb.std_version_id
                LEFT JOIN sys_user submitter ON submitter.id = sb.submitted_by
                WHERE sb.segment_id = ? AND sb.batch_id = ? AND sb.status = 'SUBMITTED'
                """, segmentId, batchId);
        String batchNo = String.valueOf(batch.get("batch_no"));
        String versionNo = (String) batch.get("version_no");

        List<Map<String, Object>> issues = new ArrayList<>();
        r.items().stream()
                .filter(i -> i.score() != null && i.score() <= 2)
                .sorted((a, b) -> Integer.compare(a.score(), b.score()))
                .limit(5)
                .forEach(i -> issues.add(Map.of(
                        "name", i.name(),
                        "dimension", i.dimensionName(),
                        "score", i.score(),
                        "display", i.display() == null ? "—" : i.display(),
                        "advice", advice(i.score()))));

        Map<String, Object> history = segments.segmentHistory(segmentId);
        @SuppressWarnings("unchecked")
        List<Map<String, Object>> historyRecords = (List<Map<String, Object>>) history.get("records");
        List<Map<String, Object>> trend = new ArrayList<>();
        for (int i = historyRecords.size() - 1; i >= 0; i--) {
            Map<String, Object> record = historyRecords.get(i);
            Map<String, Object> point = new LinkedHashMap<>();
            point.put("batchNo", record.get("batchNo"));
            point.put("yearNo", record.get("yearNo"));
            point.put("submittedAt", record.get("submittedAt"));
            point.put("score", record.get("score"));
            point.put("levelCode", record.get("levelCode"));
            trend.add(point);
        }

        Map<String, Object> out = new LinkedHashMap<>();
        out.put("reportNo", batch.get("report_no") == null
                ? "SEG-" + batchNo + "-" + seg.get("code") : batch.get("report_no"));
        out.put("generatedAt", LocalDateTime.now().format(FMT));
        out.put("type", "SEGMENT");
        out.put("segment", seg);
        out.put("categoryName", SegmentService.categoryName((String) seg.get("category")));
        out.put("batchId", batchId);
        out.put("batchNo", batchNo);
        out.put("yearNo", batch.get("year_no"));
        out.put("standardVersionNo", versionNo);
        out.put("submittedAt", batch.get("submitted_at"));
        out.put("submittedBy", batch.get("submitted_by_name"));
        out.put("completion", r.totalItems() == 0 ? 0
                : Math.round(r.filledItems() * 100.0 / r.totalItems()));
        out.put("trend", trend);
        out.put("result", r);
        out.put("issues", issues);
        out.put("notes", List.of(
                "口径：细项 1~4 分 → 维度均分 ÷ 4 × 100 → 按有效权重加权 → 综合得分。",
                "一票否决优先于分数：命中否决项时判定强制为 Ⅰ 级，分数照常展示。",
                "缺失值：档案类保守计 2 分；监测覆盖类打“—”并做权重归一化。",
                "本报告按批次提交时的标准版本快照渲染，标准升级不影响历史结论。"));
        return out;
    }

    // ------------------------------------------------------------ 项目报告
    @GetMapping("/project")
    public Map<String, Object> projectReport(@RequestParam long projectId,
                                             @RequestParam(required = false) Long batchId,
                                             HttpServletRequest http) {
        access.requireView(http, projectId);
        Long batch = batchId;
        if (batch == null) {
            List<Long> ids = jdbc.queryForList(
                    "SELECT id FROM project_batch WHERE project_id = ? ORDER BY year_no DESC, id DESC",
                    Long.class, projectId);
            if (ids.isEmpty()) throw new NotFoundException("该项目下没有批次");
            batch = ids.get(0);
        }
        Long batchProjectId = jdbc.query("SELECT project_id FROM project_batch WHERE id = ?",
                rs -> rs.next() ? rs.getLong(1) : null, batch);
        if (batchProjectId == null) throw new NotFoundException("批次不存在: " + batch);
        if (batchProjectId != projectId) throw new com.wcp.auth.ForbiddenException("批次不属于该项目");
        Map<String, Object> proj = one("""
                SELECT code, name, path, parent_id, level_no, category, year_no, coverage, district,
                       owner_user_id, status, org_name, source
                FROM sys_project WHERE id = ?
                """, projectId);
        String projectPath = String.valueOf(proj.get("path"));
        List<Long> visibleProjectIds = access.visibleProjectIds(http);
        List<Long> scopeIds = jdbc.query("""
                SELECT id FROM sys_project
                WHERE id = ? OR path LIKE CONCAT(?, '/%')
                ORDER BY path
                """, (rs, i) -> rs.getLong(1), projectId, projectPath).stream()
                .filter(visibleProjectIds::contains).toList();
        if (scopeIds.isEmpty()) throw new com.wcp.auth.ForbiddenException("无权查看该项目范围");
        String projectPlaceholders = String.join(",", java.util.Collections.nCopies(scopeIds.size(), "?"));
        List<Object> reportArgs = new ArrayList<>();
        reportArgs.add(batch);
        reportArgs.addAll(scopeIds);
        Map<String, Object> batchRow = one("""
                SELECT b.batch_no, b.year_no, v.version_no
                FROM project_batch b LEFT JOIN std_version v ON v.id = b.std_version_id
                WHERE b.id = ?
                """, batch);

        String reportSql = """
                SELECT s.id, s.project_id, s.code, s.name, s.category, s.node_id,
                       p.name AS node_name, p.path AS node_path, p.level_no AS node_level,
                       owner.name AS owner_name,
                       sb.score, sb.level_code, sb.level_name, sb.veto_hit
                FROM segment s
                LEFT JOIN sys_project p ON p.id = s.node_id
                LEFT JOIN sys_user owner ON owner.id = s.owner_user_id
                LEFT JOIN segment_batch sb ON sb.segment_id = s.id AND sb.batch_id = ?
                WHERE s.project_id IN (%s)
                ORDER BY s.category, s.code
                """.formatted(projectPlaceholders);
        List<Map<String, Object>> rows = jdbc.query(reportSql, (rs, i) -> {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("id", rs.getLong("id"));
            m.put("projectId", rs.getLong("project_id"));
            m.put("code", rs.getString("code"));
            m.put("name", rs.getString("name"));
            m.put("category", rs.getString("category"));
            m.put("categoryName", SegmentService.categoryName(rs.getString("category")));
            m.put("nodeName", rs.getString("node_name"));
            m.put("nodePath", rs.getString("node_path"));
            m.put("nodeLevel", rs.getInt("node_level"));
            m.put("ownerName", rs.getString("owner_name"));
            m.put("score", rs.getObject("score") == null ? null : rs.getDouble("score"));
            m.put("levelCode", rs.getString("level_code"));
            m.put("levelName", rs.getString("level_name"));
            m.put("veto", rs.getInt("veto_hit") == 1);
            return m;
        }, reportArgs.toArray());

        List<Map<String, Object>> scored = rows.stream()
                .filter(r -> r.get("score") != null)
                .sorted((a, b) -> Double.compare(((Number) a.get("score")).doubleValue(),
                        ((Number) b.get("score")).doubleValue()))
                .toList();
        double avg = scored.stream().mapToDouble(r -> ((Number) r.get("score")).doubleValue()).average().orElse(0);
        Double total = scored.isEmpty() ? null : Math.round(avg * 10d) / 10d;
        String levelCode = Scorer.levelCode(total, T);
        long veto = rows.stream().filter(r -> Boolean.TRUE.equals(r.get("veto"))).count();

        Map<String, Object> conclusion = new LinkedHashMap<>();
        conclusion.put("score", total);
        conclusion.put("levelCode", levelCode);
        conclusion.put("levelName", Scorer.levelName(levelCode));
        conclusion.put("submitted", scored.size());
        conclusion.put("total", rows.size());
        conclusion.put("completion", rows.isEmpty() ? 0 : Math.round(scored.size() * 100.0 / rows.size()));
        conclusion.put("vetoCount", veto);
        conclusion.put("redCount", rows.stream().filter(r -> "I".equals(r.get("levelCode"))).count());

        // 等级分布
        Map<String, Integer> dist = new LinkedHashMap<>();
        for (String c : List.of("IV", "III", "II", "I")) dist.put(c, 0);
        for (Map<String, Object> r : scored) {
            String c = (String) r.get("levelCode");
            if (c != null) dist.merge(c, 1, Integer::sum);
        }
        List<Map<String, Object>> levelDist = new ArrayList<>();
        for (String c : List.of("IV", "III", "II", "I")) {
            levelDist.add(Map.of("code", c, "name", Scorer.levelName(c), "count", dist.get(c)));
        }

        // 分类统计
        Map<String, List<Map<String, Object>>> byCat = new LinkedHashMap<>();
        for (Map<String, Object> r : rows) {
            byCat.computeIfAbsent((String) r.get("category"), k -> new ArrayList<>()).add(r);
        }
        List<Map<String, Object>> categoryStats = new ArrayList<>();
        for (Map.Entry<String, List<Map<String, Object>>> e : byCat.entrySet()) {
            double a = e.getValue().stream().filter(r -> r.get("score") != null)
                    .mapToDouble(r -> ((Number) r.get("score")).doubleValue()).average().orElse(0);
            long d = e.getValue().stream().filter(r -> "SUBMITTED".equals(String.valueOf(r.get("levelCode")))
                    || r.get("score") != null).count();
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("category", e.getKey());
            m.put("name", SegmentService.categoryName(e.getKey()));
            m.put("count", e.getValue().size());
            m.put("done", d);
            m.put("avgScore", d == 0 ? null : Math.round(a * 10d) / 10d);
            categoryStats.add(m);
        }

        // 层级评估（按子项目节点）
        Map<Long, Map<String, Object>> nodeMeta = new LinkedHashMap<>();
        String nodeSql = """
                SELECT id, code, name, path, level_no, owner_user_id
                FROM sys_project WHERE id IN (%s) ORDER BY path
                """.formatted(projectPlaceholders);
        jdbc.query(nodeSql, (rs) -> {
                    Map<String, Object> node = new LinkedHashMap<>();
                    node.put("id", rs.getLong("id"));
                    node.put("code", rs.getString("code"));
                    node.put("name", rs.getString("name"));
                    node.put("path", rs.getString("path"));
                    node.put("levelNo", rs.getInt("level_no"));
                    nodeMeta.put(rs.getLong("id"), node);
                }, scopeIds.toArray());
        Map<Long, List<Map<String, Object>>> byNode = new LinkedHashMap<>();
        for (Map<String, Object> r : rows) {
            long nodeId = ((Number) r.get("projectId")).longValue();
            byNode.computeIfAbsent(nodeId, k -> new ArrayList<>()).add(r);
        }
        List<Map<String, Object>> levelRows = new ArrayList<>();
        for (Map.Entry<Long, Map<String, Object>> e : nodeMeta.entrySet()) {
            List<Map<String, Object>> list = byNode.getOrDefault(e.getKey(), List.of());
            double a = list.stream().filter(r -> r.get("score") != null)
                    .mapToDouble(r -> ((Number) r.get("score")).doubleValue()).average().orElse(0);
            long d = list.stream().filter(r -> r.get("score") != null).count();
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("id", e.getKey());
            m.put("code", e.getValue().get("code"));
            m.put("name", e.getValue().get("name"));
            m.put("path", e.getValue().get("path"));
            m.put("levelNo", e.getValue().get("levelNo"));
            m.put("segmentCount", list.size());
            m.put("submitted", d);
            m.put("avgScore", d == 0 ? null : Math.round(a * 10d) / 10d);
            m.put("levelCode", d == 0 ? null : Scorer.levelCode(Math.round(a * 10d) / 10d, T));
            levelRows.add(m);
        }

        // 重点问题
        List<Map<String, Object>> issues = new ArrayList<>();
        scored.stream().filter(r -> ((Number) r.get("score")).doubleValue() < 75).limit(5).forEach(r -> {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("code", r.get("code"));
            m.put("name", r.get("name"));
            m.put("score", r.get("score"));
            m.put("levelCode", r.get("levelCode"));
            m.put("veto", r.get("veto"));
            m.put("advice", adviceByLevel((String) r.get("levelCode")));
            issues.add(m);
        });

        Map<String, Object> out = new LinkedHashMap<>();
        out.put("reportNo", "RPT-PRJ-" + batchRow.get("batch_no") + "-" + proj.get("code"));
        out.put("generatedAt", LocalDateTime.now().format(FMT));
        out.put("type", "PROJECT");
        out.put("project", proj);
        out.put("scopeProjectCount", scopeIds.size());
        out.put("batchId", batch);
        out.put("batchNo", batchRow.get("batch_no"));
        out.put("yearNo", batchRow.get("year_no"));
        out.put("standardVersionNo", batchRow.get("version_no"));
        out.put("conclusion", conclusion);
        out.put("levelDist", levelDist);
        out.put("categoryStats", categoryStats);
        out.put("levelRows", levelRows);
        out.put("segments", scored);
        out.put("pendingSegments", rows.stream().filter(r -> r.get("score") == null).toList());
        out.put("issues", issues);
        out.put("notes", List.of(
                "项目得分 = 本批次已录管段得分的算术平均（每根 1 票、等权）。",
                "四级判定：≥90 Ⅳ / 80–89 Ⅲ / 70–79 Ⅱ / <70 Ⅰ；一票否决优先。",
                "图表与明细同源，全部由评分引擎结果聚合，不另算一套。",
                "按批次绑定的标准版本快照渲染，标准升级不影响历史结论。"));
        return out;
    }

    private String advice(int score) {
        if (score <= 1) return "立即整治，按强制更换流程立项";
        if (score == 2) return "列入 1~3 年更新改造计划，同步动态监测";
        return "纳入定期复核清单，观察趋势";
    }

    /** 管段整体结论的建议，按四级判定给（不能拿总分去套细项建议）。 */
    private String adviceByLevel(String levelCode) {
        if (levelCode == null) return "补齐录入后再判定";
        return switch (levelCode) {
            case "I" -> "立即整治，按强制更换流程立项";
            case "II" -> "列入 1~3 年更新改造计划，动态监测";
            case "III" -> "定期复核 + 动态监测，评估后决定是否更换";
            default -> "常规管理，按周期巡检";
        };
    }

    /**
     * 查单行并把列名转成小写。
     * <p>Spring 的 Map 行映射器不区分大小写（Java 侧 get("name") 可用），
     * 但序列化成 JSON 时会带出数据库原始大写列名（NAME），前端就取不到值——
     * 所以在出口处统一转小写，避免前后端字段对不上。
     */
    private Map<String, Object> one(String sql, Object... args) {
        List<Map<String, Object>> rows = jdbc.query(sql, (rs, i) -> {
            var md = rs.getMetaData();
            Map<String, Object> m = new LinkedHashMap<>();
            for (int c = 1; c <= md.getColumnCount(); c++) {
                m.put(md.getColumnLabel(c).toLowerCase(), rs.getObject(c));
            }
            return m;
        }, args);
        if (rows.isEmpty()) throw new NotFoundException("记录不存在");
        return rows.get(0);
    }
}
