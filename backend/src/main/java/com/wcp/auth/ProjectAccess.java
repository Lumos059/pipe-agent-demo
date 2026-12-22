package com.wcp.auth;

import com.wcp.common.NotFoundException;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.List;

@Component
public class ProjectAccess {

    private final JdbcTemplate jdbc;

    public ProjectAccess(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public void requireView(HttpServletRequest request, long projectId) {
        requireRole(request, projectId, "LEADER", "INPUT", "VIEWER");
    }

    public void requireInput(HttpServletRequest request, long projectId) {
        requireRole(request, projectId, "LEADER", "INPUT");
    }

    public void requireManager(HttpServletRequest request, long projectId) {
        requireRole(request, projectId, "LEADER");
    }

    public void requireBatchView(HttpServletRequest request, long batchId) {
        requireBatchRole(request, batchId, false);
    }

    public void requireBatchInput(HttpServletRequest request, long batchId) {
        requireBatchRole(request, batchId, true);
    }

    public void requireSegmentView(HttpServletRequest request, long segmentId, Long batchId, boolean input) {
        Long projectId = jdbc.query("SELECT project_id FROM segment WHERE id = ?",
                rs -> rs.next() ? rs.getLong(1) : null, segmentId);
        if (projectId == null) throw new NotFoundException("管段不存在: " + segmentId);
        if (batchId != null) {
            Long batchProjectId = jdbc.query("SELECT project_id FROM project_batch WHERE id = ?",
                    rs -> rs.next() ? rs.getLong(1) : null, batchId);
            if (batchProjectId == null) throw new NotFoundException("批次不存在: " + batchId);
            if (!projectId.equals(batchProjectId)) {
                throw new ForbiddenException("该管段不属于指定批次的项目");
            }
        }
        if (input) requireInput(request, projectId);
        else requireView(request, projectId);
    }

    public void requirePlatformAdmin(HttpServletRequest request) {
        if (!"ADMIN".equals(request.getAttribute("role"))) {
            throw new ForbiddenException("只有平台管理员可以执行此操作");
        }
    }

    public String roleForProject(HttpServletRequest request, long projectId) {
        if ("ADMIN".equals(request.getAttribute("role"))) return "ADMIN";
        long userId = userId(request);
        String path = jdbc.query(
                "SELECT path FROM sys_project WHERE id = ?",
                rs -> rs.next() ? rs.getString(1) : null, projectId);
        if (path == null) throw new NotFoundException("项目不存在: " + projectId);

        List<Long> ancestorIds = pathIds(path);
        if (!ancestorIds.contains(projectId)) ancestorIds.add(projectId);
        String placeholders = String.join(",", java.util.Collections.nCopies(ancestorIds.size(), "?"));
        List<Object> args = new ArrayList<>(ancestorIds);

        List<Long> owned = jdbc.queryForList(
                "SELECT id FROM sys_project WHERE owner_user_id = ? AND id IN (" + placeholders + ")",
                Long.class, prepend(userId, args));
        if (!owned.isEmpty()) return "LEADER";

        args = new ArrayList<>();
        args.add(userId);
        args.addAll(ancestorIds);
        List<String> roles = jdbc.query("""
                SELECT role, project_id, scope FROM project_member
                WHERE user_id = ? AND project_id IN (""" + placeholders + ")",
                (rs, row) -> {
                    long assignedProjectId = rs.getLong("project_id");
                    boolean exact = assignedProjectId == projectId;
                    boolean inherited = "SUBTREE".equals(rs.getString("scope"));
                    return exact || inherited ? rs.getString("role") : null;
                }, args.toArray());
        return roles.stream()
                .filter(role -> role != null)
                .max(java.util.Comparator.comparingInt(ProjectAccess::rolePriority))
                .orElse(null);
    }

    public List<Long> visibleProjectIds(HttpServletRequest request) {
        if ("ADMIN".equals(request.getAttribute("role"))) {
            return jdbc.queryForList("SELECT id FROM sys_project ORDER BY id", Long.class);
        }
        long userId = userId(request);
        return jdbc.queryForList("""
                SELECT DISTINCT target.id
                FROM sys_project target
                WHERE EXISTS (
                    SELECT 1 FROM sys_project owned
                    WHERE owned.owner_user_id = ?
                      AND (target.id = owned.id OR target.path LIKE CONCAT(owned.path, '/%'))
                )
                OR EXISTS (
                    SELECT 1
                    FROM project_member pm
                    JOIN sys_project assigned ON assigned.id = pm.project_id
                    WHERE pm.user_id = ?
                      AND pm.role IN ('LEADER', 'INPUT', 'VIEWER')
                      AND (target.id = assigned.id
                           OR (pm.scope = 'SUBTREE' AND target.path LIKE CONCAT(assigned.path, '/%')))
                )
                ORDER BY target.id
                """, Long.class, userId, userId);
    }

    private void requireRole(HttpServletRequest request, long projectId, String... allowed) {
        if ("ADMIN".equals(request.getAttribute("role"))) return;
        String role = roleForProject(request, projectId);
        for (String candidate : allowed) {
            if (candidate.equals(role)) return;
        }
        throw new ForbiddenException("当前账号未获得此项目的相应权限");
    }

    private void requireBatchRole(HttpServletRequest request, long batchId, boolean input) {
        Long projectId = jdbc.query("SELECT project_id FROM project_batch WHERE id = ?",
                rs -> rs.next() ? rs.getLong(1) : null, batchId);
        if (projectId == null) throw new NotFoundException("批次不存在: " + batchId);
        if (input) requireInput(request, projectId);
        else requireView(request, projectId);
    }

    private long userId(HttpServletRequest request) {
        Object raw = request.getAttribute("uid");
        if (raw instanceof Number number) return number.longValue();
        if (raw != null) {
            try {
                return Long.parseLong(String.valueOf(raw));
            } catch (NumberFormatException ignored) {
                // Fall through to the explicit unauthenticated error.
            }
        }
        throw new ForbiddenException("无法识别当前登录账号");
    }

    private static int rolePriority(String role) {
        return switch (role) {
            case "LEADER" -> 3;
            case "INPUT" -> 2;
            case "VIEWER" -> 1;
            default -> 0;
        };
    }

    private static List<Long> pathIds(String path) {
        List<Long> ids = new ArrayList<>();
        for (String part : path.split("/")) {
            if (!part.isBlank()) ids.add(Long.parseLong(part));
        }
        return ids;
    }

    private static Object[] prepend(long first, List<Object> rest) {
        List<Object> values = new ArrayList<>();
        values.add(first);
        values.addAll(rest);
        return values.toArray();
    }
}
