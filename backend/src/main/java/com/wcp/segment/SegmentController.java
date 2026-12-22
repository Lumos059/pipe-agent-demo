package com.wcp.segment;

import com.wcp.scoring.Result;
import com.wcp.auth.ProjectAccess;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;
import java.util.Map;
import java.util.LinkedHashMap;

/**
 * 管段体检：项目/批次 → 台账 → 动态表单 → 暂存 / 提交评分 → 结果。
 * <p>PC 与小程序共用这一套接口；小程序只是换了一身皮。
 */
@RestController
@RequestMapping("/api")
public class SegmentController {

    private final SegmentService service;
    private final ProjectAccess access;

    public SegmentController(SegmentService service, ProjectAccess access) {
        this.service = service;
        this.access = access;
    }

    @GetMapping("/health")
    public Object health() {
        return java.util.Map.of("status", "UP", "service", "wcp-backend", "stage", "M0+M1");
    }

    @GetMapping("/projects")
    public List<SegmentDtos.ProjectRow> projects(HttpServletRequest http) {
        List<Long> visible = access.visibleProjectIds(http);
        return service.listProjects().stream().filter(project -> visible.contains(project.id())).toList();
    }

    @GetMapping("/projects/{id}/batches")
    public List<SegmentDtos.BatchRow> batches(@PathVariable long id, HttpServletRequest http) {
        access.requireView(http, id);
        return service.listBatches(id);
    }

    @GetMapping("/segments/{id}/history")
    public Map<String, Object> history(@PathVariable long id, HttpServletRequest http) {
        access.requireSegmentView(http, id, null, false);
        return service.segmentHistory(id);
    }

    @GetMapping("/segments")
    public List<SegmentDtos.SegmentRow> segments(@RequestParam long batchId,
                                                 @RequestParam(required = false) String category,
                                                 @RequestParam(required = false) String status,
                                                 HttpServletRequest http) {
        access.requireBatchView(http, batchId);
        return service.listSegments(batchId, category, status);
    }

    @GetMapping("/drafts")
    public List<Map<String, Object>> drafts(@RequestParam(required = false) Long projectId,
                                            @RequestParam(required = false) Long batchId,
                                            HttpServletRequest http) {
        if (batchId != null) access.requireBatchInput(http, batchId);
        else if (projectId != null) access.requireInput(http, projectId);
        else throw new IllegalArgumentException("查询草稿必须提供 projectId 或 batchId");
        if (batchId != null && projectId != null) {
            Long actualProjectId = service.projectIdForBatch(batchId);
            if (actualProjectId == null) throw new com.wcp.common.NotFoundException("批次不存在: " + batchId);
            if (actualProjectId != projectId) throw new IllegalArgumentException("批次不属于指定项目");
        }
        return service.listDrafts(projectId, batchId);
    }

    // ---------------------------------------------------------------- 新建 / 导入

    public record SegmentReq(Long projectId, String name, String category, String code,
                             Long ownerUserId, String material, Map<String, Object> attributes) {
    }

    public record ImportReq(Long projectId, String csv) {
    }

    @PostMapping("/segments")
    public Map<String, Object> createSegment(@RequestBody SegmentReq req, HttpServletRequest http) {
        if (req.projectId() == null) throw new IllegalArgumentException("缺少 projectId");
        access.requireManager(http, req.projectId());
        Map<String, Object> attributes = new LinkedHashMap<>();
        if (req.attributes() != null) attributes.putAll(req.attributes());
        if (req.material() != null && !req.material().isBlank()) attributes.put("管材", req.material().trim());
        return service.createSegment(req.projectId(), req.name(), req.category(),
                req.code(), req.ownerUserId() == null ? requestUserId(http) : req.ownerUserId(), attributes);
    }

    private Long requestUserId(HttpServletRequest request) {
        Object uid = request.getAttribute("uid");
        if (uid instanceof Number number) return number.longValue();
        return uid == null ? null : Long.valueOf(String.valueOf(uid));
    }

    @PutMapping("/segments/{id}")
    public Map<String, Object> updateSegment(@PathVariable long id, @RequestBody SegmentReq req,
                                             HttpServletRequest http) {
        if (req.projectId() == null) throw new IllegalArgumentException("缺少 projectId");
        access.requireManager(http, req.projectId());
        Map<String, Object> attributes = new LinkedHashMap<>();
        if (req.attributes() != null) attributes.putAll(req.attributes());
        if (req.material() != null && !req.material().isBlank()) attributes.put("管材", req.material().trim());
        return service.updateSegment(id, req.projectId(), req.name(), req.ownerUserId(), attributes);
    }

    /** 批量导入（CSV/TSV 文本：名称、类别、材质）。 */
    @PostMapping("/segments/import")
    public Map<String, Object> importSegments(@RequestBody ImportReq req, HttpServletRequest http) {
        if (req.projectId() == null) throw new IllegalArgumentException("缺少 projectId");
        access.requireManager(http, req.projectId());
        return service.importCsv(req.projectId(), req.csv());
    }

    /** 动态表单：字段与 4 级下拉全部由标准驱动，前端不硬编码任何细项。
     *  <p>batchId 可省略：省略时按管段所属项目的最新批次取（一类一个批次）。 */
    @GetMapping("/segments/{id}/form")
    public SegmentDtos.FormResponse form(@PathVariable long id,
                                         @RequestParam(required = false) Long batchId,
                                         HttpServletRequest http) {
        access.requireSegmentView(http, id, batchId, false);
        return service.form(id, batchId);
    }

    @PostMapping("/segments/{id}/draft")
    public Object draft(@PathVariable long id, @RequestParam long batchId,
                        @RequestBody SegmentDtos.SubmitRequest req, HttpServletRequest http) {
        access.requireSegmentView(http, id, batchId, true);
        service.saveDraft(id, batchId, req.items());
        return java.util.Map.of("saved", true, "scored", false);
    }

    @DeleteMapping("/segments/{id}/draft")
    public Map<String, Object> deleteDraft(@PathVariable long id, @RequestParam long batchId,
                                           HttpServletRequest http) {
        access.requireSegmentView(http, id, batchId, true);
        service.deleteDraft(id, batchId);
        return Map.of("deleted", true);
    }

    /** 提交并评分：返回综合分、四级判定、否决命中、维度分与细项分明细。 */
    @PostMapping("/segments/{id}/submit")
    public Result.ScoreResult submit(@PathVariable long id, @RequestParam long batchId,
                                     @RequestBody SegmentDtos.SubmitRequest req, HttpServletRequest http) {
        access.requireSegmentView(http, id, batchId, true);
        return service.submit(id, batchId, req.items());
    }

    @GetMapping("/segments/{id}/result")
    public Result.ScoreResult result(@PathVariable long id,
                                     @RequestParam(required = false) Long batchId,
                                     HttpServletRequest http) {
        access.requireSegmentView(http, id, batchId, false);
        return service.result(id, batchId);
    }
}
