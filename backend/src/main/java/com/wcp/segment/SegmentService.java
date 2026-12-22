package com.wcp.segment;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.wcp.common.NotFoundException;
import com.wcp.scoring.RawValue;
import com.wcp.scoring.Result;
import com.wcp.scoring.Scorer;
import com.wcp.standard.Std;
import com.wcp.standard.StandardRepository;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.sql.PreparedStatement;
import java.sql.Timestamp;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

@Service
public class SegmentService {

    private final JdbcTemplate jdbc;
    private final StandardRepository standards;
    private final Scorer scorer;
    private final ObjectMapper mapper;

    public SegmentService(JdbcTemplate jdbc, StandardRepository standards, Scorer scorer, ObjectMapper mapper) {
        this.jdbc = jdbc;
        this.standards = standards;
        this.scorer = scorer;
        this.mapper = mapper;
    }

    // ---------------------------------------------------------------- 项目 / 批次

    public List<SegmentDtos.ProjectRow> listProjects() {
        return jdbc.query("""
                SELECT p.id, p.code, p.name, p.parent_id, p.level_no, p.category, p.owner_user_id,
                       u.name AS owner_name, p.year_no, p.status, p.coverage, p.district,
                       p.start_date, p.end_date, p.org_name, p.source,
                       (SELECT COUNT(1) FROM segment s WHERE s.project_id = p.id) AS seg_cnt,
                       (SELECT COUNT(1) FROM segment_batch sb
                        WHERE sb.batch_id = (SELECT b.id FROM project_batch b WHERE b.project_id = p.id
                            ORDER BY b.year_no DESC, b.round_no DESC, b.id DESC LIMIT 1)
                          AND sb.status = 'SUBMITTED') AS submitted_cnt,
                       (SELECT AVG(sb.score) FROM segment_batch sb
                        WHERE sb.batch_id = (SELECT b.id FROM project_batch b WHERE b.project_id = p.id
                            ORDER BY b.year_no DESC, b.round_no DESC, b.id DESC LIMIT 1)
                          AND sb.status = 'SUBMITTED') AS latest_score,
                       (SELECT COUNT(1) FROM segment_batch sb
                        WHERE sb.batch_id = (SELECT b.id FROM project_batch b WHERE b.project_id = p.id
                            ORDER BY b.year_no DESC, b.round_no DESC, b.id DESC LIMIT 1)
                          AND sb.status = 'SUBMITTED' AND sb.veto_hit = 1) AS veto_cnt
                FROM sys_project p LEFT JOIN sys_user u ON u.id = p.owner_user_id
                ORDER BY p.path
                """, (rs, i) -> {
            int total = rs.getInt("seg_cnt");
            int submitted = rs.getInt("submitted_cnt");
            Double score = rs.getObject("latest_score") == null ? null : rs.getDouble("latest_score");
            String level = score == null ? null
                    : score >= 90 ? "IV" : score >= 80 ? "III" : score >= 70 ? "II" : "I";
            return new SegmentDtos.ProjectRow(
                    rs.getLong("id"), rs.getString("code"), rs.getString("name"),
                    (Long) rs.getObject("parent_id"), rs.getInt("level_no"), rs.getString("name"), total,
                    rs.getString("category"), (Long) rs.getObject("owner_user_id"), rs.getString("owner_name"),
                    (Integer) rs.getObject("year_no"), rs.getString("status"), rs.getString("coverage"),
                    rs.getString("district"), stringValue(rs.getObject("start_date")),
                    stringValue(rs.getObject("end_date")), rs.getString("org_name"), rs.getString("source"),
                    score == null ? null : Math.round(score * 10d) / 10d, level,
                    rs.getInt("veto_cnt") > 0, submitted,
                    total == 0 ? 0 : (int) Math.round(submitted * 100.0 / total));
        });
    }

    private static String stringValue(Object value) {
        return value == null ? null : String.valueOf(value);
    }

    public List<SegmentDtos.BatchRow> listBatches(long projectId) {
        return jdbc.query("""
                SELECT b.id, b.batch_no, b.year_no, b.status, b.std_version_id,
                       v.version_no,
                       (SELECT COUNT(1) FROM segment s WHERE s.project_id = b.project_id) AS seg_cnt,
                       (SELECT COUNT(1) FROM segment_batch sb WHERE sb.batch_id = b.id AND sb.status='SUBMITTED') AS sub_cnt
                FROM project_batch b LEFT JOIN std_version v ON v.id = b.std_version_id
                WHERE b.project_id = ? ORDER BY b.year_no DESC, b.round_no DESC
                """, (rs, i) -> new SegmentDtos.BatchRow(
                rs.getLong("id"), rs.getString("batch_no"), rs.getInt("year_no"), rs.getString("status"),
                rs.getLong("std_version_id"), rs.getString("version_no"),
                rs.getInt("seg_cnt"), rs.getInt("sub_cnt")), projectId);
    }

    public Long projectIdForBatch(long batchId) {
        return jdbc.query("SELECT project_id FROM project_batch WHERE id = ?",
                rs -> rs.next() ? rs.getLong(1) : null, batchId);
    }

    public Map<String, Object> segmentHistory(long segmentId) {
        List<Map<String, Object>> segmentRows = jdbc.query("""
                SELECT s.id, s.project_id, s.code, s.name, s.category, p.name AS node_name
                FROM segment s LEFT JOIN sys_project p ON p.id = s.node_id
                WHERE s.id = ?
                """, (rs, i) -> {
            Map<String, Object> segment = new LinkedHashMap<>();
            segment.put("id", rs.getLong("id"));
            segment.put("projectId", rs.getLong("project_id"));
            segment.put("code", rs.getString("code"));
            segment.put("name", rs.getString("name"));
            segment.put("category", rs.getString("category"));
            segment.put("categoryName", categoryName(rs.getString("category")));
            segment.put("nodeName", rs.getString("node_name"));
            return segment;
        }, segmentId);
        if (segmentRows.isEmpty()) throw new NotFoundException("管段不存在: " + segmentId);

        List<Map<String, Object>> records = jdbc.query("""
                SELECT b.id AS batch_id, b.batch_no, b.year_no, b.round_no,
                       sb.score, sb.level_code, sb.level_name, sb.veto_hit,
                       sb.item_count, sb.filled_count, sb.report_no, sb.submitted_at,
                       v.version_no, u.name AS submitted_by_name
                FROM segment_batch sb
                JOIN project_batch b ON b.id = sb.batch_id
                LEFT JOIN std_version v ON v.id = sb.std_version_id
                LEFT JOIN sys_user u ON u.id = sb.submitted_by
                WHERE sb.segment_id = ? AND sb.status = 'SUBMITTED'
                ORDER BY b.year_no DESC, b.round_no DESC, sb.submitted_at DESC, b.id DESC
                """, (rs, i) -> {
            Map<String, Object> record = new LinkedHashMap<>();
            record.put("batchId", rs.getLong("batch_id"));
            record.put("batchNo", rs.getString("batch_no"));
            record.put("yearNo", rs.getObject("year_no"));
            record.put("roundNo", rs.getInt("round_no"));
            record.put("score", rs.getObject("score"));
            record.put("levelCode", rs.getString("level_code"));
            record.put("levelName", rs.getString("level_name"));
            record.put("veto", rs.getInt("veto_hit") == 1);
            record.put("itemCount", rs.getInt("item_count"));
            record.put("filledCount", rs.getInt("filled_count"));
            record.put("reportNo", rs.getString("report_no"));
            record.put("submittedAt", rs.getTimestamp("submitted_at"));
            record.put("standardVersionNo", rs.getString("version_no"));
            record.put("submittedBy", rs.getString("submitted_by_name"));
            return record;
        }, segmentId);

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("segment", segmentRows.get(0));
        result.put("records", records);
        return result;
    }

    // ---------------------------------------------------------------- 台账

    public List<SegmentDtos.SegmentRow> listSegments(Long batchId, String category, String status) {
        StringBuilder sql = new StringBuilder("""
                SELECT s.id, s.code, s.name, s.category, s.node_id,
                       p.name AS node_name,
                       sb.score, sb.level_code, sb.level_name, sb.veto_hit, sb.status,
                       COALESCE(sb.item_count, (
                           SELECT COUNT(1) FROM std_item i
                           JOIN std_dimension d ON d.id = i.dimension_id
                           JOIN std_version v ON v.id = d.version_id
                           WHERE v.category = s.category AND v.status = 'ENABLED')) AS item_count,
                       sb.filled_count, s.owner_user_id, u.name AS owner_name, s.attrs_json
                FROM segment s
                LEFT JOIN sys_project p ON p.id = s.node_id
                LEFT JOIN sys_user u ON u.id = s.owner_user_id
                LEFT JOIN segment_batch sb ON sb.segment_id = s.id AND sb.batch_id = ?
                WHERE 1 = 1
                """);
        List<Object> args = new ArrayList<>();
        args.add(batchId);
        // 一个批次只属于一个项目：不按项目过滤的话，多专业会把所有管段都列出来
        Long projectId = jdbc.query("SELECT project_id FROM project_batch WHERE id = ?",
                rs -> rs.next() ? rs.getLong(1) : null, batchId);
        if (projectId != null) {
            sql.append(" AND s.project_id = ? ");
            args.add(projectId);
        }
        if (category != null && !category.isBlank()) {
            sql.append(" AND s.category = ? ");
            args.add(category);
        }
        if ("SUBMITTED".equals(status)) {
            sql.append(" AND sb.status = 'SUBMITTED' ");
        } else if ("PENDING".equals(status)) {
            sql.append(" AND (sb.status IS NULL OR sb.status <> 'SUBMITTED') ");
        }
        sql.append(" ORDER BY s.code");
        return jdbc.query(sql.toString(), (rs, i) -> new SegmentDtos.SegmentRow(
                rs.getLong("id"),
                rs.getString("code"),
                rs.getString("name"),
                rs.getString("category"),
                categoryName(rs.getString("category")),
                rs.getString("node_name"),
                (Double) rs.getObject("score", Double.class),
                rs.getString("level_code"),
                rs.getString("level_name"),
                rs.getInt("veto_hit") == 1,
                rs.getInt("filled_count"),
                rs.getInt("item_count"),
                rs.getString("status"),
                numberValue(rs.getObject("owner_user_id")),
                rs.getString("owner_name"),
                readAttributes(rs.getString("attrs_json"))), args.toArray());
    }

    // ---------------------------------------------------------------- 表单 / 提交

    public SegmentDtos.FormResponse form(long segmentId, Long batchId) {
        SegMeta seg = loadSegment(segmentId);
        long bid = batchId != null ? batchId : latestBatchOfProject(seg.projectId());
        long versionId = resolveVersionId(bid, seg.category());
        Std.Version version = standards.findById(versionId)
                .orElseThrow(() -> new NotFoundException("标准版本不存在: " + versionId));

        Long sbId = findSegmentBatchId(segmentId, bid);
        List<SegmentDtos.ExistingValue> existing = new ArrayList<>();
        if (sbId != null) {
            existing = jdbc.query("""
                    SELECT item_code, source, raw_value, score FROM segment_item_value
                    WHERE segment_batch_id = ? ORDER BY item_code
                    """, (rs, i) -> new SegmentDtos.ExistingValue(
                    rs.getString("item_code"), rs.getString("source"),
                    rs.getString("raw_value"), (Integer) rs.getObject("score")), sbId);
        }
        List<SegmentDtos.ItemInput> draftItems = jdbc.query("""
                SELECT payload_json FROM draft WHERE segment_id = ? AND batch_id = ?
                """, rs -> {
            if (!rs.next()) return List.of();
            try {
                return mapper.readValue(rs.getString(1),
                        new com.fasterxml.jackson.core.type.TypeReference<List<SegmentDtos.ItemInput>>() { });
            } catch (Exception e) {
                throw new IllegalStateException("草稿内容格式错误", e);
            }
        }, segmentId, bid);
        return new SegmentDtos.FormResponse(
                row(segmentId, bid), bid, versionId, version, existing, draftItems);
    }

    /** 没传批次时：取该管段所属项目的最新批次（一类一个批次，不能拿别的专业的批次） */
    private long latestBatchOfProject(long projectId) {
        List<Long> ids = jdbc.query(
                "SELECT id FROM project_batch WHERE project_id = ? ORDER BY year_no DESC, id DESC",
                (rs, i) -> rs.getLong("id"), projectId);
        if (ids.isEmpty()) throw new NotFoundException("该管段所属项目还没有批次: " + projectId);
        return ids.get(0);
    }

    @Transactional
    public Result.ScoreResult submit(long segmentId, long batchId, List<SegmentDtos.ItemInput> items) {
        SegMeta seg = loadSegment(segmentId);
        long versionId = resolveVersionId(batchId, seg.category());
        Std.Version version = standards.findById(versionId)
                .orElseThrow(() -> new NotFoundException("标准版本不存在: " + versionId));

        Map<String, RawValue> values = toRawValues(items);
        Result.ScoreResult result = scorer.score(version, values);
        String batchNo = jdbc.queryForObject("SELECT batch_no FROM project_batch WHERE id = ?", String.class, batchId);
        String reportNo = "SEG-" + batchNo + "-" + seg.code();

        long sbId = upsertSegmentBatch(segmentId, batchId, versionId, result, batchNo, reportNo);
        saveItemValues(sbId, values, result);
        jdbc.update("DELETE FROM draft WHERE segment_id = ? AND batch_id = ?", segmentId, batchId);
        return result;
    }

    /** 暂存：只存值，不评分、不计完成度、不生成批次记录。 */
    @Transactional
    public void saveDraft(long segmentId, long batchId, List<SegmentDtos.ItemInput> items) {
        String payload;
        try {
            payload = mapper.writeValueAsString(items == null ? List.of() : items);
        } catch (Exception e) {
            throw new IllegalStateException("草稿序列化失败", e);
        }
        int updated = jdbc.update(
                "UPDATE draft SET payload_json = ?, updated_at = CURRENT_TIMESTAMP WHERE segment_id = ? AND batch_id = ?",
                payload, segmentId, batchId);
        if (updated == 0) {
            jdbc.update("INSERT INTO draft(segment_id, batch_id, payload_json) VALUES (?,?,?)",
                    segmentId, batchId, payload);
        }
    }

    public List<Map<String, Object>> listDrafts(Long projectId, Long batchId) {
        StringBuilder sql = new StringBuilder("""
                SELECT d.segment_id, d.batch_id, d.payload_json, d.updated_at,
                       s.code, s.name, s.category, p.name AS node_name, b.batch_no, b.year_no
                FROM draft d
                JOIN segment s ON s.id = d.segment_id
                JOIN project_batch b ON b.id = d.batch_id
                LEFT JOIN sys_project p ON p.id = s.node_id
                WHERE 1 = 1
                """);
        List<Object> args = new ArrayList<>();
        if (projectId != null) {
            sql.append(" AND s.project_id = ? ");
            args.add(projectId);
        }
        if (batchId != null) {
            sql.append(" AND d.batch_id = ? ");
            args.add(batchId);
        }
        sql.append(" ORDER BY d.updated_at DESC, s.code");
        return jdbc.query(sql.toString(), (rs, i) -> {
            List<SegmentDtos.ItemInput> items;
            try {
                items = mapper.readValue(rs.getString("payload_json"),
                        new com.fasterxml.jackson.core.type.TypeReference<List<SegmentDtos.ItemInput>>() { });
            } catch (Exception e) {
                throw new IllegalStateException("草稿内容格式错误: " + rs.getString("code"), e);
            }
            Map<String, Object> draft = new LinkedHashMap<>();
            draft.put("segmentId", rs.getLong("segment_id"));
            draft.put("batchId", rs.getLong("batch_id"));
            draft.put("code", rs.getString("code"));
            draft.put("name", rs.getString("name"));
            draft.put("category", rs.getString("category"));
            draft.put("categoryName", categoryName(rs.getString("category")));
            draft.put("nodeName", rs.getString("node_name"));
            draft.put("batchNo", rs.getString("batch_no"));
            draft.put("yearNo", rs.getObject("year_no"));
            draft.put("updatedAt", rs.getTimestamp("updated_at"));
            draft.put("items", items);
            draft.put("itemCount", items.size());
            return draft;
        }, args.toArray());
    }

    @Transactional
    public void deleteDraft(long segmentId, long batchId) {
        int deleted = jdbc.update("DELETE FROM draft WHERE segment_id = ? AND batch_id = ?", segmentId, batchId);
        if (deleted == 0) throw new NotFoundException("该管段批次下没有暂存草稿");
    }

    public Result.ScoreResult result(long segmentId, Long batchId) {
        long bid = batchId != null ? batchId : latestBatchOfProject(loadSegment(segmentId).projectId());
        Long sbId = findSegmentBatchId(segmentId, bid);
        if (sbId == null) {
            throw new NotFoundException("该管段在此批次下尚未提交评分");
        }
        Result.ScoreResult stored = jdbc.queryForObject("""
                SELECT score, dim_scores_json, level_code, score_level_code, veto_hit, veto_json,
                       item_count, filled_count, calc_version
                FROM segment_batch WHERE id = ?
                """, (rs, i) -> new Result.ScoreResult(
                rs.getObject("score") == null ? null : rs.getDouble("score"),
                rs.getString("level_code"),
                Scorer.levelName(rs.getString("level_code")),
                rs.getString("score_level_code"),
                Scorer.levelName(rs.getString("score_level_code")),
                rs.getInt("veto_hit") == 1,
                readJsonList(rs.getString("veto_json")),
                List.of(),
                List.of(),
                rs.getInt("item_count"),
                rs.getInt("filled_count"),
                rs.getString("calc_version")), sbId);

        List<Result.DimScore> dims;
        try {
            dims = mapper.readValue(String.valueOf(jdbc.queryForObject(
                            "SELECT dim_scores_json FROM segment_batch WHERE id = ?", String.class, sbId)),
                    new com.fasterxml.jackson.core.type.TypeReference<List<Result.DimScore>>() { });
        } catch (Exception e) {
            dims = List.of();
        }

        List<Result.ItemScore> items = jdbc.query("""
                SELECT v.item_code, v.score, v.source, v.raw_value, i.name, i.unit,
                       d.code AS dim_code, d.name AS dim_name
                FROM segment_item_value v
                JOIN std_item i ON i.code = v.item_code
                JOIN std_dimension d ON d.id = i.dimension_id
                WHERE v.segment_batch_id = ? ORDER BY d.sort_no, i.sort_no
                """, (rs, i) -> new Result.ItemScore(
                rs.getString("item_code"), rs.getString("name"), rs.getString("dim_code"),
                rs.getString("dim_name"), (Integer) rs.getObject("score"), null,
                rs.getString("raw_value"), rs.getString("source"), rs.getString("unit"), null), sbId);

        return new Result.ScoreResult(stored.total(), stored.levelCode(), stored.levelName(),
                stored.scoreLevelCode(), stored.scoreLevelName(), stored.veto(), stored.vetoHits(),
                dims, items, stored.totalItems(), stored.filledItems(), stored.calcVersion());
    }

    // ---------------------------------------------------------------- 内部

    private SegmentDtos.SegmentRow row(long segmentId, long batchId) {
        List<SegmentDtos.SegmentRow> r = listSegments(batchId, null, null).stream()
                .filter(s -> s.id() == segmentId).toList();
        return r.isEmpty() ? null : r.get(0);
    }

    private SegMeta loadSegment(long segmentId) {
        List<SegMeta> rows = jdbc.query(
                "SELECT id, code, name, category, node_id, project_id FROM segment WHERE id = ?",
                (rs, i) -> new SegMeta(rs.getLong("id"), rs.getString("code"),
                        rs.getString("name"), rs.getString("category"),
                        rs.getLong("node_id"), rs.getLong("project_id")), segmentId);
        if (rows.isEmpty()) throw new NotFoundException("管段不存在: " + segmentId);
        return rows.get(0);
    }

    private record SegMeta(long id, String code, String name, String category, long nodeId, long projectId) {
    }

    /** 五类固定类别的中文名（标准里也有，这里用于列表展示，避免多次 join）。 */
    public static String categoryName(String category) {
        if (category == null) return "";
        return switch (category) {
            case "MUNICIPAL_WATER" -> "市政供水管";
            case "BUILDING_WATER" -> "建筑供水管";
            case "GAS" -> "燃气管道";
            case "SEWAGE" -> "污水管道";
            case "FIRE" -> "消防管道";
            default -> category;
        };
    }

    private long resolveVersionId(long batchId, String category) {
        Long vid = jdbc.query("SELECT std_version_id FROM project_batch WHERE id = ?",
                rs -> rs.next() ? (Long) rs.getObject(1) : null, batchId);
        if (vid != null) return vid;
        return standards.findCurrent(category)
                .orElseThrow(() -> new NotFoundException("该类别暂无启用标准: " + category))
                .id();
    }

    private Long findSegmentBatchId(long segmentId, long batchId) {
        List<Long> ids = jdbc.query("SELECT id FROM segment_batch WHERE segment_id = ? AND batch_id = ?",
                (rs, i) -> rs.getLong("id"), segmentId, batchId);
        return ids.isEmpty() ? null : ids.get(0);
    }

    private long upsertSegmentBatch(long segmentId, long batchId, long versionId,
                                    Result.ScoreResult r, String batchNo, String reportNo) {
        Long existing = findSegmentBatchId(segmentId, batchId);
        String dimJson = writeJson(r.dims());
        String vetoJson = writeJson(r.vetoHits());
        String levelCode = r.levelCode();
        if (existing != null) {
            jdbc.update("""
                    UPDATE segment_batch SET std_version_id=?, status='SUBMITTED', score=?, dim_scores_json=?,
                        level_code=?, level_name=?, score_level_code=?, veto_hit=?, veto_json=?,
                        item_count=?, filled_count=?, calc_version=?, report_no=?, submitted_at=CURRENT_TIMESTAMP
                    WHERE id=?
                    """,
                    versionId, bd(r.total()), dimJson, levelCode, Scorer.levelName(levelCode),
                    r.scoreLevelCode(), r.veto() ? 1 : 0, vetoJson,
                    r.totalItems(), r.filledItems(), r.calcVersion(), reportNo, existing);
            return existing;
        }
        KeyHolder kh = new GeneratedKeyHolder();
        jdbc.update(con -> {
            PreparedStatement ps = con.prepareStatement("""
                    INSERT INTO segment_batch(segment_id, batch_id, std_version_id, status, score, dim_scores_json,
                        level_code, level_name, score_level_code, veto_hit, veto_json, item_count, filled_count,
                        calc_version, report_no, submitted_at)
                    VALUES (?,?,?,'SUBMITTED',?,?,?,?,?,?,?,?,?,?,?, CURRENT_TIMESTAMP)
                    """, new String[]{"id"});
            ps.setLong(1, segmentId);
            ps.setLong(2, batchId);
            ps.setLong(3, versionId);
            ps.setBigDecimal(4, bd(r.total()));
            ps.setString(5, dimJson);
            ps.setString(6, levelCode);
            ps.setString(7, Scorer.levelName(levelCode));
            ps.setString(8, r.scoreLevelCode());
            ps.setInt(9, r.veto() ? 1 : 0);
            ps.setString(10, vetoJson);
            ps.setInt(11, r.totalItems());
            ps.setInt(12, r.filledItems());
            ps.setString(13, r.calcVersion());
            ps.setString(14, reportNo);
            return ps;
        }, kh);
        return kh.getKey().longValue();
    }

    private void saveItemValues(long sbId, Map<String, RawValue> values, Result.ScoreResult r) {
        jdbc.update("DELETE FROM segment_item_value WHERE segment_batch_id = ?", sbId);
        Map<String, Result.ItemScore> byCode = new LinkedHashMap<>();
        r.items().forEach(it -> byCode.put(it.code(), it));
        for (Map.Entry<String, RawValue> e : values.entrySet()) {
            Result.ItemScore is = byCode.get(e.getKey());
            RawValue rv = e.getValue();
            String raw = rv.isMissing() ? null : (rv.number() != null
                    ? new BigDecimal(String.valueOf(rv.number())).stripTrailingZeros().toPlainString()
                    : rv.text());
            jdbc.update("""
                    INSERT INTO segment_item_value(segment_batch_id, item_code, source, raw_value, score)
                    VALUES (?,?,?,?,?)
                    """, sbId, e.getKey(), rv.source() == null ? "MANUAL" : rv.source(),
                    raw, is == null ? null : is.score());
        }
    }

    private Map<String, RawValue> toRawValues(List<SegmentDtos.ItemInput> items) {
        Map<String, RawValue> out = new LinkedHashMap<>();
        if (items == null) return out;
        for (SegmentDtos.ItemInput in : items) {
            if (in == null || in.code() == null) continue;
            String source = in.source() == null ? "MANUAL" : in.source();
            if (Boolean.TRUE.equals(in.missing()) || in.value() == null
                    || (in.value() instanceof String s && s.isBlank())) {
                out.put(in.code(), RawValue.missing("FIELD_MISSING"));
            } else if (in.value() instanceof Number n) {
                out.put(in.code(), RawValue.num(source, n.doubleValue()));
            } else {
                out.put(in.code(), RawValue.text(source, String.valueOf(in.value())));
            }
        }
        return out;
    }

    private String writeJson(Object o) {
        try {
            return mapper.writeValueAsString(o);
        } catch (Exception e) {
            return "[]";
        }
    }

    private List<String> readJsonList(String json) {
        if (json == null || json.isBlank()) return List.of();
        try {
            return mapper.readValue(json, new com.fasterxml.jackson.core.type.TypeReference<List<String>>() { });
        } catch (Exception e) {
            return List.of();
        }
    }

    private Map<String, Object> readAttributes(String json) {
        if (json == null || json.isBlank()) return Map.of();
        try {
            return mapper.readValue(json, new com.fasterxml.jackson.core.type.TypeReference<Map<String, Object>>() { });
        } catch (Exception e) {
            throw new IllegalStateException("管段档案数据格式错误", e);
        }
    }

    private static Long numberValue(Object value) {
        return value instanceof Number number ? number.longValue() : null;
    }

    private String writeAttributes(Map<String, Object> attributes) {
        try {
            return mapper.writeValueAsString(attributes == null ? Map.of() : attributes);
        } catch (Exception e) {
            throw new IllegalArgumentException("管段档案包含无法保存的字段", e);
        }
    }

    // ---------------------------------------------------------------- 新建管段 / 导入

    private static final Map<String, String> PREFIX = Map.of(
            "MUNICIPAL_WATER", "MW", "BUILDING_WATER", "BW", "GAS", "GS",
            "SEWAGE", "SW", "FIRE", "FR");

    /** 新建一根管段；编号不传则按类别自动生成（MW-S009 这种）。 */
    @Transactional
    public Map<String, Object> createSegment(long projectId, String name, String category,
                                             String code, Long ownerUserId, Map<String, Object> attributes) {
        List<Map<String, Object>> projects = jdbc.queryForList(
                "SELECT level_no FROM sys_project WHERE id = ?", projectId);
        if (projects.isEmpty()) throw new NotFoundException("项目不存在: " + projectId);
        if (((Number) projects.get(0).get("level_no")).intValue() == 1) {
            throw new IllegalArgumentException("管段要挂在子项目下，不能挂在项目群上");
        }
        if (name == null || name.isBlank()) throw new IllegalArgumentException("管段名称不能为空");
        if (category == null || !PREFIX.containsKey(category)) {
            throw new IllegalArgumentException("管道类别不合法: " + category);
        }
        String finalCode = code;
        if (finalCode == null || finalCode.isBlank()) {
            // 管段编号全局唯一：按类别前缀顺延，直到不冲突
            int seq = 1;
            do {
                finalCode = PREFIX.get(category) + "-S" + String.format("%03d", seq++);
            } while (existsSegmentCode(finalCode) && seq < 1000);
        } else if (existsSegmentCode(finalCode)) {
            throw new IllegalArgumentException("管段编号已存在: " + finalCode);
        }
        String attrs = writeAttributes(attributes);
        jdbc.update("""
                INSERT INTO segment(project_id, node_id, code, name, category, owner_user_id, attrs_json)
                VALUES (?,?,?,?,?,?,?)
                """, projectId, projectId, finalCode, name, category, ownerUserId, attrs);
        Long id = jdbc.queryForObject("SELECT id FROM segment WHERE code = ?", Long.class, finalCode);
        return Map.of("id", id == null ? 0 : id, "code", finalCode, "name", name);
    }

    @Transactional
    public Map<String, Object> updateSegment(long segmentId, long projectId, String name,
                                             Long ownerUserId, Map<String, Object> attributes) {
        if (name == null || name.isBlank()) throw new IllegalArgumentException("管段名称不能为空");
        Long actualProjectId = jdbc.query("SELECT project_id FROM segment WHERE id = ?",
                rs -> rs.next() ? rs.getLong(1) : null, segmentId);
        if (actualProjectId == null) throw new NotFoundException("管段不存在: " + segmentId);
        if (actualProjectId != projectId) throw new IllegalArgumentException("管段不属于指定项目");
        jdbc.update("""
                UPDATE segment SET name = ?, owner_user_id = COALESCE(?, owner_user_id), attrs_json = ?
                WHERE id = ?
                """, name.trim(), ownerUserId, writeAttributes(attributes), segmentId);
        return Map.of("updated", true, "id", segmentId);
    }

    /** 批量导入：支持逗号分隔 CSV 和制表符分隔文本（名称、类别、材质）。 */
    @Transactional
    public Map<String, Object> importCsv(long projectId, String csv) {
        List<String> created = new ArrayList<>();
        List<String> failed = new ArrayList<>();
        if (csv == null || csv.isBlank()) throw new IllegalArgumentException("没有可导入的内容");
        List<List<String>> records = parseImportRecords(csv);
        for (int i = 0; i < records.size(); i++) {
            List<String> cols = records.get(i);
            if (cols.stream().allMatch(String::isBlank) || cols.get(0).startsWith("#")) continue;
            if (i == 0 && isImportHeader(cols)) continue;
            if (cols.size() < 2) {
                failed.add("第" + (i + 1) + "行：至少要有「名称,类别」");
                continue;
            }
            String name = cols.get(0).trim();
            String cat = normalizeCategory(cols.get(1).trim());
            String material = cols.size() > 2 ? cols.get(2).trim() : null;
            if (name.isEmpty() || cat == null) {
                failed.add("第" + (i + 1) + "行：名称或类别无法识别");
                continue;
            }
            try {
                Map<String, Object> attributes = material == null || material.isBlank()
                        ? Map.of() : Map.of("管材", material);
                Map<String, Object> r = createSegment(projectId, name, cat, null, null, attributes);
                created.add((String) r.get("code"));
            } catch (Exception e) {
                failed.add("第" + (i + 1) + "行：" + e.getMessage());
            }
        }
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("created", created);
        out.put("failed", failed);
        out.put("total", created.size());
        return out;
    }

    static List<List<String>> parseImportRecords(String text) {
        String input = text.startsWith("\uFEFF") ? text.substring(1) : text;
        char delimiter = detectImportDelimiter(input);
        List<List<String>> records = new ArrayList<>();
        List<String> row = new ArrayList<>();
        StringBuilder field = new StringBuilder();
        boolean quoted = false;
        for (int i = 0; i < input.length(); i++) {
            char current = input.charAt(i);
            if (current == '"') {
                if (quoted && i + 1 < input.length() && input.charAt(i + 1) == '"') {
                    field.append('"');
                    i++;
                } else {
                    quoted = !quoted;
                }
            } else if (current == delimiter && !quoted) {
                row.add(field.toString().trim());
                field.setLength(0);
            } else if ((current == '\n' || current == '\r') && !quoted) {
                row.add(field.toString().trim());
                field.setLength(0);
                records.add(row);
                row = new ArrayList<>();
                if (current == '\r' && i + 1 < input.length() && input.charAt(i + 1) == '\n') i++;
            } else {
                field.append(current);
            }
        }
        if (quoted) throw new IllegalArgumentException("CSV 引号未闭合，请检查导入文件");
        if (field.length() > 0 || !row.isEmpty()) {
            row.add(field.toString().trim());
            records.add(row);
        }
        return records;
    }

    private static char detectImportDelimiter(String input) {
        boolean quoted = false;
        int commas = 0;
        int tabs = 0;
        int chineseCommas = 0;
        for (int i = 0; i < input.length(); i++) {
            char current = input.charAt(i);
            if (current == '"') {
                if (quoted && i + 1 < input.length() && input.charAt(i + 1) == '"') i++;
                else quoted = !quoted;
            } else if (!quoted && (current == '\n' || current == '\r')) {
                break;
            } else if (!quoted && current == ',') {
                commas++;
            } else if (!quoted && current == '\t') {
                tabs++;
            } else if (!quoted && current == '，') {
                chineseCommas++;
            }
        }
        if (tabs > 0 && tabs >= commas && tabs >= chineseCommas) return '\t';
        if (commas > 0 && commas >= chineseCommas) return ',';
        return '，';
    }

    private static boolean isImportHeader(List<String> columns) {
        if (columns.size() < 2) return false;
        String first = columns.get(0).replace("\uFEFF", "").trim();
        String second = columns.get(1).trim();
        return ("名称".equals(first) || "管段名称".equals(first))
                && ("类别".equals(second) || "管道类别".equals(second) || "类型".equals(second));
    }

    private boolean existsSegmentCode(String code) {
        Integer n = jdbc.queryForObject("SELECT COUNT(1) FROM segment WHERE code = ?", Integer.class, code);
        return n != null && n > 0;
    }

    private String normalizeCategory(String s) {
        if (s == null) return null;
        if (PREFIX.containsKey(s)) return s;
        return switch (s) {
            case "市政", "市政供水", "供水", "市政供水管" -> "MUNICIPAL_WATER";
            case "建筑", "建筑供水", "二次供水", "建筑供水管" -> "BUILDING_WATER";
            case "燃气", "燃气管", "燃气管道" -> "GAS";
            case "污水", "排水", "排污", "污水管道" -> "SEWAGE";
            case "消防", "消防管", "消防管道" -> "FIRE";
            default -> null;
        };
    }

    private static BigDecimal bd(Double d) {
        return d == null ? null : BigDecimal.valueOf(d);
    }
}
