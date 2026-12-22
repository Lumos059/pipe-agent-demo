package com.wcp.demo;

import com.wcp.scoring.ValueSampler;
import com.wcp.segment.SegmentDtos;
import com.wcp.segment.SegmentService;
import com.wcp.standard.Std;
import com.wcp.standard.StandardRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.core.annotation.Order;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.stereotype.Component;

import java.sql.PreparedStatement;
import java.util.ArrayList;
import java.util.List;
import java.util.Random;

/**
 * 演示数据：一个项目群下 5 个专业子项目（市政/建筑/燃气/排水/消防），
 * 每个子项目一个批次、绑定各自类别的标准版本，管段按类别评分。
 *
 * <p>为什么一类一个批次：批次锁定一个标准版本，跨类别共用批次会把别的类别的细项套上来。
 *
 * <p>值不是随手编的，而是用 {@link ValueSampler} 按目标档位反推，
 * 因此演示数据与线上算法必然一致（同一套判定线）。
 */
@Component
@Order(2)
public class DemoDataSeeder implements ApplicationRunner {

    private static final Logger log = LoggerFactory.getLogger(DemoDataSeeder.class);

    private final JdbcTemplate jdbc;
    private final SegmentService segments;
    private final StandardRepository standards;
    private final boolean enabled;

    /** 一个专业子项目的配置 */
    private record Cat(String category, String prefix, String projectName, String batchNo,
                       String[] materials, String[] profiles) {
    }

    private static final List<Cat> CATS = List.of(
            new Cat("MUNICIPAL_WATER", "MW", "城北片区供水管网", "B-2026-01",
                    new String[]{"灰口铸铁管", "球墨铸铁管", "钢管", "混凝土管",
                            "镀锌钢管", "灰口铸铁管", "PE 管", "球墨铸铁管"},
                    new String[]{"GOOD", "GOOD2", "GOOD2", "MID", "BAD", "VETO", "NONE", "NONE"}),
            new Cat("BUILDING_WATER", "BW", "城北片区建筑供水管网", "B-2026-BW",
                    new String[]{"冷镀锌钢管", "PPR 管", "钢塑复合管", "不锈钢管"},
                    new String[]{"GOOD2", "MID", "VETO", "NONE"}),
            new Cat("GAS", "GS", "城北片区燃气管网", "B-2026-GS",
                    new String[]{"灰口铸铁管", "PE 管", "钢管", "球墨铸铁管"},
                    new String[]{"GOOD2", "MID", "VETO", "NONE"}),
            new Cat("SEWAGE", "SW", "城北片区排水管网", "B-2026-SW",
                    new String[]{"混凝土管", "HDPE 管", "球墨铸铁管", "砖砌方沟"},
                    new String[]{"MID", "BAD", "GOOD2", "NONE"}),
            new Cat("FIRE", "FR", "城北片区消防管网", "B-2026-FR",
                    new String[]{"镀锌钢管", "球墨铸铁管", "无缝钢管", "衬塑钢管"},
                    new String[]{"GOOD", "MID", "BAD", "NONE"})
    );

    public DemoDataSeeder(JdbcTemplate jdbc, SegmentService segments, StandardRepository standards,
                          @Value("${wcp.demo-data:true}") boolean enabled) {
        this.jdbc = jdbc;
        this.segments = segments;
        this.standards = standards;
        this.enabled = enabled;
    }

    @Override
    public void run(ApplicationArguments args) {
        if (!enabled) {
            log.info("演示数据已关闭（wcp.demo-data=false）");
            return;
        }
        Integer n = jdbc.queryForObject("SELECT COUNT(1) FROM sys_project", Integer.class);
        if (n != null && n > 0) {
            log.info("已存在项目数据，跳过演示数据生成");
            return;
        }
        if (standards.findCurrent("MUNICIPAL_WATER").isEmpty()) {
            log.warn("未找到标准，跳过演示数据");
            return;
        }

        // 四个角色各一个演示账号，密码统一 123456
        long ownerId = insert("INSERT INTO sys_user(name, phone, role, password_hash) VALUES (?,?,?,?)",
                "陈工", "13800000002", "LEADER", com.wcp.auth.PasswordService.hash("123456"));
        insert("INSERT INTO sys_user(name, phone, role, password_hash) VALUES (?,?,?,?)",
                "系统管理员", "13800000001", "ADMIN", com.wcp.auth.PasswordService.hash("123456"));
        long inputId = insert("INSERT INTO sys_user(name, phone, role, password_hash) VALUES (?,?,?,?)",
                "王师傅", "13800000003", "INPUT", com.wcp.auth.PasswordService.hash("123456"));
        long viewerId = insert("INSERT INTO sys_user(name, phone, role, password_hash) VALUES (?,?,?,?)",
                "赵主任", "13800000004", "VIEWER", com.wcp.auth.PasswordService.hash("123456"));
        long groupId = insert("""
                INSERT INTO sys_project(parent_id, path, level_no, type, code, name, owner_user_id, year_no)
                VALUES (NULL,'/1',1,'PROJECT_GROUP','PRJ-2026-CB','2026 城北片区管网体检群',?,2026)
                """, ownerId);
        jdbc.update("""
                INSERT INTO project_member(project_id, user_id, org_name, role, scope)
                VALUES (?, ?, '城北片区', 'INPUT', 'SUBTREE')
                """, groupId, inputId);
        jdbc.update("""
                INSERT INTO project_member(project_id, user_id, org_name, role, scope)
                VALUES (?, ?, '城北片区', 'VIEWER', 'SUBTREE')
                """, groupId, viewerId);

        long seq = 1;
        for (Cat c : CATS) {
            Std.Version std = standards.findCurrent(c.category()).orElse(null);
            if (std == null) {
                log.warn("跳过 {}：没有启用标准", c.category());
                continue;
            }
            seq++;
            String code = "PRJ-2026-CB-0" + seq;
            long projectId = insert("""
                    INSERT INTO sys_project(parent_id, path, level_no, type, code, name, category, owner_user_id, year_no)
                    VALUES (?,?,2,'PROJECT',?,?,?,?,2026)
                    """, groupId, "/1/" + (seq), code, c.projectName(), c.category(), ownerId);
            long batchId = insert("""
                    INSERT INTO project_batch(project_id, batch_no, year_no, round_no, start_date, end_date,
                        std_version_id, status)
                    VALUES (?,?,2026,1,'2026-01-01','2026-12-31',?,'ONGOING')
                    """, projectId, c.batchNo(), std.id());

            List<Long> ids = new ArrayList<>();
            for (int i = 0; i < c.materials().length; i++) {
                String segCode = c.prefix() + "-S00" + (i + 1);
                String segName = "第" + (i + 1) + "段 " + c.materials()[i];
                ids.add(insert("""
                        INSERT INTO segment(project_id, node_id, code, name, category, owner_user_id, attrs_json)
                        VALUES (?,?,?,?,?,?,?)
                        """, projectId, projectId, segCode, segName, c.category(), ownerId,
                        "{\"管材\":\"" + c.materials()[i] + "\"}"));
            }

            int submitted = 0;
            for (int i = 0; i < ids.size(); i++) {
                String profile = c.profiles()[i];
                if ("NONE".equals(profile)) continue;
                segments.submit(ids.get(i), batchId, buildItems(std, profile, 20260101L + seq * 100 + i));
                submitted++;
            }
            log.info("演示子项目 {}：{} 根管段，已评 {} 根（标准 {}）",
                    c.projectName(), ids.size(), submitted, std.versionNo());
        }

        // 供水专业额外造一个 2025 历史批次，用于"同管段跨批次比对"
        Std.Version mw = standards.findCurrent("MUNICIPAL_WATER").orElseThrow();
        Long mwProject = jdbc.queryForObject(
                "SELECT id FROM sys_project WHERE category = 'MUNICIPAL_WATER' AND level_no = 2 ORDER BY id LIMIT 1",
                Long.class);
        List<Long> mwSegs = jdbc.queryForList(
                "SELECT id FROM segment WHERE project_id = ? ORDER BY code", Long.class, mwProject);
        long batch2025 = insert("""
                INSERT INTO project_batch(project_id, batch_no, year_no, round_no, start_date, end_date,
                    std_version_id, status)
                VALUES (?,?,2025,1,'2025-01-01','2025-12-31',?,'FINISHED')
                """, mwProject, "B-2025-01", mw.id());
        int[] idx2025 = {0, 1, 2, 3, 5};
        String[] profiles2025 = {"GOOD2", "MID", "BAD", "MID", "VETO"};
        for (int k = 0; k < idx2025.length; k++) {
            segments.submit(mwSegs.get(idx2025[k]), batch2025,
                    buildItems(mw, profiles2025[k], 20250101L + k));
        }
        log.info("2025 历史批次完成：{} 根管段有历史评分", idx2025.length);
    }

    private List<SegmentDtos.ItemInput> buildItems(Std.Version std, String profile, long seed) {
        Random rnd = new Random(seed);
        List<SegmentDtos.ItemInput> out = new ArrayList<>();
        boolean vetoPlaced = false;
        for (Std.Dimension dim : std.dimensions()) {
            for (Std.Item item : dim.items()) {
                Std.Level target = pickLevel(item, profile, rnd, !vetoPlaced);
                if (target == null) continue;
                if (target.score() == 1 && item.vetoOnScore() != null && item.vetoOnScore() == 1) {
                    vetoPlaced = true;
                }
                Object value = ValueSampler.sample(item, target);
                out.add(new SegmentDtos.ItemInput(item.code(), item.defaultSource(), value, false));
            }
        }
        return out;
    }

    /**
     * @param allowVeto 是否允许把否决项打到 1 分（一根管最多命中一条，演示更真实）
     */
    private Std.Level pickLevel(Std.Item item, String profile, Random rnd, boolean allowVeto) {
        double r = rnd.nextDouble();
        boolean vetoItem = item.vetoOnScore() != null && item.vetoOnScore() == 1;
        int want = switch (profile) {
            case "GOOD" -> r < 0.90 ? 4 : 3;
            case "GOOD2" -> r < 0.40 ? 4 : 3;
            case "MID" -> r < 0.85 ? 3 : 2;
            case "BAD" -> r < 0.30 ? 2 : 1;
            case "VETO" -> vetoItem && allowVeto ? 1 : 3;
            default -> 0;
        };
        if (want == 0) return null;
        // 只有 VETO 那一根允许否决项落 1 分，其余保持"分数差但不否决"，便于演示两种判定路径
        if (!"VETO".equals(profile) && vetoItem && want == 1) {
            want = 2;
        }
        final int w = want;
        return item.levels().stream().filter(lv -> lv.score() == w).findFirst().orElse(null);
    }

    private long insert(String sql, Object... args) {
        KeyHolder kh = new GeneratedKeyHolder();
        jdbc.update(con -> {
            PreparedStatement ps = con.prepareStatement(sql, new String[]{"id"});
            for (int i = 0; i < args.length; i++) {
                ps.setObject(i + 1, args[i]);
            }
            return ps;
        }, kh);
        return kh.getKey().longValue();
    }
}
