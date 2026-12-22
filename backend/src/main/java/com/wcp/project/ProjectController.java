package com.wcp.project;

import com.wcp.common.NotFoundException;
import com.wcp.auth.PasswordService;
import com.wcp.auth.ProjectAccess;
import com.fasterxml.jackson.databind.JsonNode;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.transaction.annotation.Transactional;

import java.sql.PreparedStatement;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 项目工作台：一个项目一个操作台。
 * 返回层级树、批次、按类别分组的管段、以及完成度 KPI —— PC 端与智能体共用。
 */
@RestController
@RequestMapping("/api/projects")
public class ProjectController {

    private final JdbcTemplate jdbc;
    private final ProjectAccess access;

    public ProjectController(JdbcTemplate jdbc, ProjectAccess access) {
        this.jdbc = jdbc;
        this.access = access;
    }

    public record ProjectReq(String name, String code, Long parentId, String category,
                             Long ownerUserId, Integer yearNo, String coverage, String district,
                             String startDate, String endDate, String orgName, String source,
                             String status) {
    }

    public record BatchReq(String batchNo, Integer yearNo, Integer roundNo, String startDate,
                           String endDate, Long stdVersionId) {
    }

    public record MemberReq(Long userId, String name, String employeeNo, String phone, String password,
                            String orgName, String role, String scope) {
    }

    public record MemberUpdateReq(String employeeNo, String orgName, String role, String scope) {
    }

    // ------------------------------------------------------------ 新建 / 编辑项目
    @PostMapping
    public Map<String, Object> create(@RequestBody ProjectReq req, HttpServletRequest http) {
        if (req.name() == null || req.name().isBlank()) throw new IllegalArgumentException("项目名称不能为空");
        int levelNo = 1;
        String path;
        String parentCode = null;
        if (req.parentId() != null) {
            access.requireManager(http, req.parentId());
            List<Map<String, Object>> parents = jdbc.queryForList(
                    "SELECT path, level_no, code FROM sys_project WHERE id = ?", req.parentId());
            if (parents.isEmpty()) throw new NotFoundException("上级项目不存在");
            levelNo = ((Number) parents.get(0).get("level_no")).intValue() + 1;
            parentCode = (String) parents.get(0).get("code");
            path = parents.get(0).get("path") + "/";
        } else {
            access.requirePlatformAdmin(http);
            path = "/";
        }
        String code = req.code();
        if (code == null || code.isBlank()) {
            String base = parentCode == null ? "PRJ" : parentCode;
            int seq = 1;
            do {
                code = base + "-" + String.format("%02d", seq++);
            } while (existsProjectCode(code) && seq < 200);
        } else if (existsProjectCode(code)) {
            throw new IllegalArgumentException("项目编号已存在: " + code);
        }
        final String finalCode = code;
        final int lv = levelNo;
        KeyHolder kh = new GeneratedKeyHolder();
        jdbc.update(con -> {
            PreparedStatement ps = con.prepareStatement("""
                    INSERT INTO sys_project(parent_id, path, level_no, type, code, name, category,
                        owner_user_id, year_no, coverage, district, start_date, end_date, org_name, source, status)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """, new String[]{"id"});
            ps.setNull(1, java.sql.Types.BIGINT);
            if (req.parentId() != null) ps.setLong(1, req.parentId());
            ps.setString(2, "/");
            ps.setInt(3, lv);
            ps.setString(4, lv == 1 ? "PROJECT_GROUP" : "PROJECT");
            ps.setString(5, finalCode);
            ps.setString(6, req.name());
            set(ps, 7, req.category());
            Object ownerId = req.ownerUserId() != null ? req.ownerUserId() : http.getAttribute("uid");
            set(ps, 8, ownerId);
            set(ps, 9, req.yearNo());
            set(ps, 10, req.coverage());
            set(ps, 11, req.district());
            set(ps, 12, sqlDate(req.startDate()));
            set(ps, 13, sqlDate(req.endDate()));
            set(ps, 14, req.orgName());
            set(ps, 15, req.source());
            ps.setString(16, req.status() == null ? "ACTIVE" : req.status());
            return ps;
        }, kh);
        long id = kh.getKey().longValue();
        jdbc.update("UPDATE sys_project SET path = ? WHERE id = ?", path + id, id);
        return Map.of("id", id, "code", finalCode, "path", path + id, "levelNo", levelNo);
    }

    /** 允许 NULL 的参数统一走这里（驱动对 setObject(i, null) 的处理不一致）。 */
    private static void set(PreparedStatement ps, int i, Object v) throws java.sql.SQLException {
        if (v == null) ps.setNull(i, java.sql.Types.NULL);
        else ps.setObject(i, v);
    }

    private boolean existsProjectCode(String code) {
        Integer n = jdbc.queryForObject("SELECT COUNT(1) FROM sys_project WHERE code = ?", Integer.class, code);
        return n != null && n > 0;
    }

    private boolean existsBatchNo(String batchNo) {
        Integer n = jdbc.queryForObject("SELECT COUNT(1) FROM project_batch WHERE batch_no = ?",
                Integer.class, batchNo);
        return n != null && n > 0;
    }

    @GetMapping("/{id}/members")
    public List<Map<String, Object>> members(@PathVariable long id, HttpServletRequest http) {
        access.requireManager(http, id);
        return jdbc.query("""
                SELECT u.id, u.name, u.phone, u.status, up.employee_no,
                       pm.org_name, pm.role, pm.scope
                FROM project_member pm
                JOIN sys_user u ON u.id = pm.user_id
                LEFT JOIN sys_user_profile up ON up.user_id = u.id
                WHERE pm.project_id = ?
                ORDER BY pm.role, u.name
                """, (rs, row) -> {
            Map<String, Object> member = new LinkedHashMap<>();
            member.put("userId", rs.getLong("id"));
            member.put("name", rs.getString("name"));
            member.put("phone", rs.getString("phone"));
            member.put("status", rs.getString("status"));
            member.put("employeeNo", rs.getString("employee_no"));
            member.put("orgName", rs.getString("org_name"));
            member.put("role", rs.getString("role"));
            member.put("scope", rs.getString("scope"));
            return member;
        }, id);
    }

    @GetMapping("/{id}/members/lookup")
    public Map<String, Object> lookupMember(@PathVariable long id, @RequestParam String phone,
                                            HttpServletRequest http) {
        access.requireManager(http, id);
        List<Map<String, Object>> matches = jdbc.query("""
                SELECT u.id, u.name, u.phone, u.status, up.employee_no
                FROM sys_user u
                LEFT JOIN sys_user_profile up ON up.user_id = u.id
                WHERE u.phone = ?
                """, (rs, row) -> {
            Map<String, Object> match = new LinkedHashMap<>();
            match.put("userId", rs.getLong("id"));
            match.put("name", rs.getString("name"));
            match.put("phone", rs.getString("phone"));
            match.put("status", rs.getString("status"));
            match.put("employeeNo", rs.getString("employee_no"));
            return match;
        }, phone.trim());
        if (matches.isEmpty()) return Map.of("found", false);
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("found", true);
        result.put("user", matches.get(0));
        return result;
    }

    @PostMapping("/{id}/members")
    @Transactional
    public Map<String, Object> addMember(@PathVariable long id, @RequestBody MemberReq req,
                                         HttpServletRequest http) {
        access.requireManager(http, id);
        validateMemberRole(req.role(), req.scope());

        Long userId = req.userId();
        boolean created = false;
        if (userId == null) {
            if (req.phone() == null || req.phone().isBlank()) {
                throw new IllegalArgumentException("手机号不能为空");
            }
            List<Map<String, Object>> matches = jdbc.queryForList(
                    "SELECT id, status FROM sys_user WHERE phone = ?", req.phone().trim());
            if (!matches.isEmpty()) {
                if (!"ACTIVE".equals(matches.get(0).get("status"))) {
                    throw new IllegalArgumentException("该手机号对应的账号已停用");
                }
                userId = ((Number) matches.get(0).get("id")).longValue();
            } else {
                if (req.name() == null || req.name().isBlank()) {
                    throw new IllegalArgumentException("新账号姓名不能为空");
                }
                if (req.password() == null || req.password().length() < 8) {
                    throw new IllegalArgumentException("新账号初始密码至少需要 8 位");
                }
                KeyHolder userKey = new GeneratedKeyHolder();
                jdbc.update(con -> {
                    PreparedStatement ps = con.prepareStatement("""
                            INSERT INTO sys_user(name, phone, role, password_hash, status)
                            VALUES (?, ?, 'INPUT', ?, 'ACTIVE')
                            """, new String[]{"id"});
                    ps.setString(1, req.name().trim());
                    ps.setString(2, req.phone().trim());
                    ps.setString(3, PasswordService.hash(req.password()));
                    return ps;
                }, userKey);
                userId = userKey.getKey().longValue();
                created = true;
            }
        } else {
            List<Map<String, Object>> accounts = jdbc.queryForList(
                    "SELECT status FROM sys_user WHERE id = ?", userId);
            if (accounts.isEmpty()) throw new NotFoundException("账号不存在: " + userId);
            if (!"ACTIVE".equals(accounts.get(0).get("status"))) {
                throw new IllegalArgumentException("该账号已停用");
            }
        }

        final Long memberId = userId;
        if (req.employeeNo() != null && !req.employeeNo().isBlank()) {
            saveEmployeeNo(memberId, req.employeeNo().trim());
        }
        saveMembership(id, memberId, req.orgName(), req.role(), req.scope());
        return Map.of("userId", memberId, "created", created);
    }

    @PutMapping("/{id}/members/{userId}")
    @Transactional
    public Map<String, Object> updateMember(@PathVariable long id, @PathVariable long userId,
                                           @RequestBody MemberUpdateReq req, HttpServletRequest http) {
        access.requireManager(http, id);
        List<Map<String, Object>> current = jdbc.queryForList(
                "SELECT role, scope FROM project_member WHERE project_id = ? AND user_id = ?", id, userId);
        if (current.isEmpty()) throw new NotFoundException("该项目成员不存在");
        String role = req.role() == null ? (String) current.get(0).get("role") : req.role();
        String scope = req.scope() == null ? (String) current.get(0).get("scope") : req.scope();
        validateMemberRole(role, scope);
        jdbc.update("""
                UPDATE project_member
                SET org_name = COALESCE(?, org_name), role = COALESCE(?, role), scope = COALESCE(?, scope)
                WHERE project_id = ? AND user_id = ?
                """, req.orgName(), req.role(), req.scope(), id, userId);
        if (req.employeeNo() != null) {
            saveEmployeeNo(userId, req.employeeNo().isBlank() ? null : req.employeeNo().trim());
        }
        return Map.of("updated", true, "userId", userId);
    }

    private void saveEmployeeNo(long userId, String employeeNo) {
        if (employeeNo != null) {
            Integer duplicate = jdbc.queryForObject("""
                    SELECT COUNT(1) FROM sys_user_profile WHERE employee_no = ? AND user_id <> ?
                    """, Integer.class, employeeNo, userId);
            if (duplicate != null && duplicate > 0) {
                throw new IllegalArgumentException("员工编号已被其他账号使用");
            }
        }
        Integer exists = jdbc.queryForObject(
                "SELECT COUNT(1) FROM sys_user_profile WHERE user_id = ?", Integer.class, userId);
        if (exists != null && exists > 0) {
            jdbc.update("UPDATE sys_user_profile SET employee_no = ? WHERE user_id = ?", employeeNo, userId);
        } else {
            jdbc.update("INSERT INTO sys_user_profile(user_id, employee_no) VALUES (?, ?)", userId, employeeNo);
        }
    }

    private void saveMembership(long projectId, long userId, String orgName, String role, String scope) {
        Integer exists = jdbc.queryForObject("""
                SELECT COUNT(1) FROM project_member WHERE project_id = ? AND user_id = ?
                """, Integer.class, projectId, userId);
        if (exists != null && exists > 0) {
            jdbc.update("""
                    UPDATE project_member SET org_name = ?, role = ?, scope = ?
                    WHERE project_id = ? AND user_id = ?
                    """, orgName, role, scope, projectId, userId);
        } else {
            jdbc.update("""
                    INSERT INTO project_member(project_id, user_id, org_name, role, scope)
                    VALUES (?, ?, ?, ?, ?)
                    """, projectId, userId, orgName, role, scope);
        }
    }

    @DeleteMapping("/{id}/members/{userId}")
    public Map<String, Object> removeMember(@PathVariable long id, @PathVariable long userId,
                                            HttpServletRequest http) {
        access.requireManager(http, id);
        int removed = jdbc.update("DELETE FROM project_member WHERE project_id = ? AND user_id = ?", id, userId);
        if (removed == 0) throw new NotFoundException("该项目成员不存在");
        return Map.of("removed", true, "userId", userId);
    }

    private static void validateMemberRole(String role, String scope) {
        if (role == null || !List.of("LEADER", "INPUT", "VIEWER").contains(role)) {
            throw new IllegalArgumentException("项目角色只能是 LEADER、INPUT 或 VIEWER");
        }
        if (scope == null || !List.of("SELF", "SUBTREE").contains(scope)) {
            throw new IllegalArgumentException("授权范围只能是 SELF 或 SUBTREE");
        }
    }

    @PutMapping("/{id}")
    public Map<String, Object> update(@PathVariable long id, @RequestBody JsonNode req,
                                      HttpServletRequest http) {
        access.requireManager(http, id);
        Map<String, Object> current = jdbc.query("SELECT code FROM sys_project WHERE id = ?",
                rs -> rs.next() ? Map.of("code", rs.getString(1)) : null, id);
        if (current == null) throw new NotFoundException("项目不存在: " + id);

        Map<String, Object> updates = new LinkedHashMap<>();
        addTextUpdate(req, updates, "code", "code", false);
        addTextUpdate(req, updates, "name", "name", false);
        addTextUpdate(req, updates, "category", "category", true);
        addNullableNumberUpdate(req, updates, "ownerUserId", "owner_user_id", true);
        addNullableNumberUpdate(req, updates, "yearNo", "year_no", false);
        addTextUpdate(req, updates, "coverage", "coverage", true);
        addTextUpdate(req, updates, "district", "district", true);
        addDateUpdate(req, updates, "startDate", "start_date");
        addDateUpdate(req, updates, "endDate", "end_date");
        addTextUpdate(req, updates, "orgName", "org_name", true);
        addTextUpdate(req, updates, "source", "source", true);
        addTextUpdate(req, updates, "status", "status", false);

        String newCode = (String) updates.get("code");
        if (newCode != null && !newCode.equals(current.get("code")) && existsProjectCode(newCode)) {
            throw new IllegalArgumentException("项目编号已存在: " + newCode);
        }
        if (!updates.isEmpty()) {
            String assignments = updates.keySet().stream().map(column -> column + " = ?")
                    .collect(java.util.stream.Collectors.joining(", "));
            Object[] args = new Object[updates.size() + 1];
            int index = 0;
            for (Object value : updates.values()) args[index++] = value;
            args[index] = id;
            jdbc.update("UPDATE sys_project SET " + assignments + " WHERE id = ?", args);
        }
        return Map.of("updated", true, "id", id);
    }

    private static void addTextUpdate(JsonNode request, Map<String, Object> updates, String field,
                                      String column, boolean nullable) {
        if (!request.has(field)) return;
        JsonNode value = request.get(field);
        if (value.isNull()) {
            if (nullable) updates.put(column, null);
            return;
        }
        String text = value.asText();
        if (text.isBlank()) {
            if (nullable) updates.put(column, null);
            return;
        }
        updates.put(column, text);
    }

    private static void addNullableNumberUpdate(JsonNode request, Map<String, Object> updates,
                                               String field, String column, boolean longValue) {
        if (!request.has(field)) return;
        JsonNode value = request.get(field);
        updates.put(column, value.isNull() ? null : longValue ? value.longValue() : value.intValue());
    }

    private static void addDateUpdate(JsonNode request, Map<String, Object> updates, String field, String column) {
        if (!request.has(field)) return;
        JsonNode value = request.get(field);
        updates.put(column, value.isNull() ? null : sqlDate(value.asText()));
    }

    private static java.sql.Date sqlDate(String value) {
        return value == null || value.isBlank() ? null : java.sql.Date.valueOf(value);
    }

    // ------------------------------------------------------------ 新建批次
    @PostMapping("/{id}/batches")
    @Transactional
    public Map<String, Object> createBatch(@PathVariable long id, @RequestBody BatchReq req,
                                           HttpServletRequest http) {
        access.requireManager(http, id);
        List<Map<String, Object>> projects = jdbc.queryForList(
                "SELECT level_no, category FROM sys_project WHERE id = ?", id);
        if (projects.isEmpty()) throw new NotFoundException("项目不存在: " + id);
        if (((Number) projects.get(0).get("level_no")).intValue() == 1) {
            throw new IllegalArgumentException("批次要挂在子项目下，不能挂在项目群上");
        }
        if (req.stdVersionId() == null) throw new IllegalArgumentException("必须选择体检标准版本");
        List<Map<String, Object>> standard = jdbc.queryForList(
                "SELECT category, status, pending FROM std_version WHERE id = ?", req.stdVersionId());
        if (standard.isEmpty()) throw new NotFoundException("体检标准版本不存在: " + req.stdVersionId());
        if (!"ENABLED".equals(standard.get(0).get("status"))
                || ((Number) standard.get(0).get("pending")).intValue() != 0) {
            throw new IllegalArgumentException("只能选择已发布且完整的标准版本");
        }
        String projectCategory = (String) projects.get(0).get("category");
        if (projectCategory != null && !projectCategory.equals(standard.get(0).get("category"))) {
            throw new IllegalArgumentException("所选标准版本与项目管道类别不一致");
        }
        int locked = jdbc.update("""
                UPDATE std_version SET locked = 1
                WHERE id = ? AND status = 'ENABLED' AND pending = 0
                """, req.stdVersionId());
        if (locked != 1) throw new IllegalArgumentException("所选标准版本已不再生效，请刷新后重试");
        Integer cnt = jdbc.queryForObject(
                "SELECT COUNT(1) FROM project_batch WHERE project_id = ? AND year_no = ?",
                Integer.class, id, req.yearNo() == null ? 2026 : req.yearNo());
        String batchNo = req.batchNo();
        if (batchNo == null || batchNo.isBlank()) {
            int year = req.yearNo() == null ? 2026 : req.yearNo();
            int seq = (cnt == null ? 0 : cnt) + 1;
            do {
                batchNo = "B-" + year + "-" + String.format("%02d", seq++);
            } while (existsBatchNo(batchNo) && seq < 200);
        } else if (existsBatchNo(batchNo)) {
            throw new IllegalArgumentException("批次编号已存在: " + batchNo);
        }
        final String finalNo = batchNo;
        KeyHolder kh = new GeneratedKeyHolder();
        jdbc.update(con -> {
            PreparedStatement ps = con.prepareStatement("""
                    INSERT INTO project_batch(project_id, batch_no, year_no, round_no, start_date, end_date,
                        std_version_id, status)
                    VALUES (?,?,?,?,?,?,?,'ONGOING')
                    """, new String[]{"id"});
            ps.setLong(1, id);
            ps.setString(2, finalNo);
            set(ps, 3, req.yearNo());
            set(ps, 4, req.roundNo() == null ? 1 : req.roundNo());
            set(ps, 5, req.startDate());
            set(ps, 6, req.endDate());
            ps.setLong(7, req.stdVersionId());
            return ps;
        }, kh);
        return Map.of("id", kh.getKey().longValue(), "batchNo", finalNo);
    }

    @GetMapping("/{id}/workbench")
    public Map<String, Object> workbench(@PathVariable long id,
                                         @RequestParam(required = false) Long batchId,
                                         HttpServletRequest http) {
        access.requireView(http, id);
        if (batchId != null) {
            Long batchProjectId = jdbc.query("SELECT project_id FROM project_batch WHERE id = ?",
                    rs -> rs.next() ? rs.getLong(1) : null, batchId);
            if (batchProjectId == null) throw new NotFoundException("批次不存在: " + batchId);
            if (batchProjectId != id) throw new com.wcp.auth.ForbiddenException("批次不属于该项目");
        }
        List<Map<String, Object>> projects = jdbc.queryForList(
                "SELECT id, code, name, path, level_no, parent_id, year_no, category, owner_user_id, coverage, "
                        + "district, start_date, end_date, org_name, source, status "
                        + "FROM sys_project WHERE id = ?", id);
        if (projects.isEmpty()) throw new NotFoundException("项目不存在: " + id);
        Map<String, Object> p = projects.get(0);

        List<Map<String, Object>> batches = jdbc.query("""
                SELECT b.id, b.batch_no, b.year_no, b.status, b.std_version_id, v.version_no,
                       (SELECT COUNT(1) FROM segment s WHERE s.project_id = b.project_id) AS total,
                       (SELECT COUNT(1) FROM segment_batch sb WHERE sb.batch_id = b.id AND sb.status='SUBMITTED') AS done
                FROM project_batch b LEFT JOIN std_version v ON v.id = b.std_version_id
                WHERE b.project_id = ? ORDER BY b.year_no DESC, b.round_no DESC
                """, (rs, i) -> {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("id", rs.getLong("id"));
            m.put("batchNo", rs.getString("batch_no"));
            m.put("yearNo", rs.getInt("year_no"));
            m.put("status", rs.getString("status"));
            m.put("stdVersionNo", rs.getString("version_no"));
            m.put("total", rs.getInt("total"));
            m.put("done", rs.getInt("done"));
            return m;
        }, id);

        Long current = batchId;
        if (current == null) {
            current = batches.isEmpty() ? null : ((Number) batches.get(0).get("id")).longValue();
        }

        List<Map<String, Object>> children = jdbc.query("""
                SELECT c.id, c.name, c.level_no,
                       (SELECT COUNT(1) FROM segment s WHERE s.node_id = c.id) AS seg_count
                FROM sys_project c WHERE c.parent_id = ? ORDER BY c.id
                """, (rs, i) -> {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("id", rs.getLong("id"));
            m.put("name", rs.getString("name"));
            m.put("levelNo", rs.getInt("level_no"));
            m.put("segmentCount", rs.getInt("seg_count"));
            return m;
        }, id);

        List<Map<String, Object>> rows = jdbc.query("""
                SELECT s.id, s.code, s.name, s.category, s.node_id,
                       sb.score, sb.level_code, sb.level_name, sb.veto_hit, sb.status,
                       sb.item_count, sb.filled_count
                FROM segment s
                LEFT JOIN segment_batch sb ON sb.segment_id = s.id AND sb.batch_id = ?
                WHERE s.project_id = ?
                ORDER BY s.category, s.code
                """, (rs, i) -> {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("id", rs.getLong("id"));
            m.put("code", rs.getString("code"));
            m.put("name", rs.getString("name"));
            m.put("category", rs.getString("category"));
            m.put("score", rs.getObject("score") == null ? null : rs.getDouble("score"));
            m.put("levelCode", rs.getString("level_code"));
            m.put("levelName", rs.getString("level_name"));
            m.put("veto", rs.getInt("veto_hit") == 1);
            m.put("status", rs.getString("status"));
            m.put("filledCount", rs.getInt("filled_count"));
            m.put("itemCount", rs.getInt("item_count"));
            return m;
        }, current, id);

        // 按类别分组
        Map<String, List<Map<String, Object>>> byCat = new LinkedHashMap<>();
        for (Map<String, Object> r : rows) {
            byCat.computeIfAbsent((String) r.get("category"), k -> new ArrayList<>()).add(r);
        }
        List<Map<String, Object>> groups = new ArrayList<>();
        for (Map.Entry<String, List<Map<String, Object>>> e : byCat.entrySet()) {
            List<Map<String, Object>> segs = e.getValue();
            long done = segs.stream().filter(s -> "SUBMITTED".equals(s.get("status"))).count();
            double avg = segs.stream().filter(s -> s.get("score") != null)
                    .mapToDouble(s -> ((Number) s.get("score")).doubleValue()).average().orElse(0);
            Map<String, Object> g = new LinkedHashMap<>();
            g.put("category", e.getKey());
            g.put("categoryName", com.wcp.segment.SegmentService.categoryName(e.getKey()));
            g.put("total", segs.size());
            g.put("done", done);
            g.put("avgScore", done == 0 ? null : Math.round(avg * 10d) / 10d);
            g.put("segments", segs);
            groups.add(g);
        }

        long submitted = rows.stream().filter(s -> "SUBMITTED".equals(s.get("status"))).count();
        double avg = rows.stream().filter(s -> s.get("score") != null)
                .mapToDouble(s -> ((Number) s.get("score")).doubleValue()).average().orElse(0);
        Map<String, Object> kpi = new LinkedHashMap<>();
        kpi.put("segments", rows.size());
        kpi.put("submitted", submitted);
        kpi.put("pending", rows.size() - submitted);
        kpi.put("vetoCount", rows.stream().filter(s -> Boolean.TRUE.equals(s.get("veto"))).count());
        kpi.put("avgScore", submitted == 0 ? null : Math.round(avg * 10d) / 10d);
        kpi.put("progress", rows.isEmpty() ? 0 : Math.round(submitted * 100.0 / rows.size()));

        Map<String, Object> out = new LinkedHashMap<>();
        Map<String, Object> project = new LinkedHashMap<>();
        project.put("id", p.get("id"));
        project.put("code", p.get("code"));
        project.put("name", p.get("name"));
        project.put("parentId", p.get("parent_id"));
        project.put("levelNo", p.get("level_no"));
        project.put("yearNo", p.get("year_no"));
        project.put("category", p.get("category"));
        project.put("ownerUserId", p.get("owner_user_id"));
        project.put("coverage", p.get("coverage"));
        project.put("district", p.get("district"));
        project.put("startDate", p.get("start_date"));
        project.put("endDate", p.get("end_date"));
        project.put("orgName", p.get("org_name"));
        project.put("source", p.get("source"));
        project.put("status", p.get("status"));
        out.put("project", project);
        out.put("projectRole", access.roleForProject(http, id));
        out.put("batches", batches);
        out.put("currentBatchId", current);
        out.put("children", children);
        out.put("groups", groups);
        out.put("kpi", kpi);
        return out;
    }
}
