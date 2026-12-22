package com.wcp.standard;

import com.wcp.auth.ProjectAccess;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import com.wcp.common.NotFoundException;

import java.util.List;

/** 体检标准查询与平台管理员版本维护：复制草稿、编辑、发布。 */
@RestController
@RequestMapping("/api/standards")
public class StandardController {

    private final StandardRepository repo;
    private final StandardVersionService versions;
    private final ProjectAccess access;

    public StandardController(StandardRepository repo, StandardVersionService versions, ProjectAccess access) {
        this.repo = repo;
        this.versions = versions;
        this.access = access;
    }

    /** 五类入口：每类给启用版本数、维度数、细项数、是否有录入默认版本。 */
    @GetMapping("/categories")
    public List<Std.Version> categories() {
        return repo.listVersions().stream().map(Std.Version::header).toList();
    }

    @GetMapping("/{category}/versions")
    public List<Std.Version> versions(@PathVariable String category) {
        return repo.listVersions().stream()
                .filter(v -> v.category().equals(category))
                .map(Std.Version::header)
                .toList();
    }

    /** 字段级明细：维度 → 细项（判定线 / 来源 / 依据 / 否决）。 */
    @GetMapping("/versions/{id}")
    public Std.Version detail(@PathVariable long id) {
        return repo.findById(id).orElseThrow(() -> new NotFoundException("标准版本不存在: " + id));
    }

    @PostMapping("/versions/{id}/draft")
    public Std.Version createDraft(@PathVariable long id,
                                   @RequestBody StandardVersionService.DraftRequest request,
                                   HttpServletRequest http) {
        access.requirePlatformAdmin(http);
        return versions.createDraft(id, request);
    }

    @PutMapping("/versions/{id}")
    public Std.Version updateDraft(@PathVariable long id,
                                   @RequestBody StandardVersionService.UpdateRequest request,
                                   HttpServletRequest http) {
        access.requirePlatformAdmin(http);
        return versions.updateDraft(id, request);
    }

    @PostMapping("/versions/{id}/publish")
    public Std.Version publish(@PathVariable long id, HttpServletRequest http) {
        access.requirePlatformAdmin(http);
        return versions.publish(id);
    }
}
