package com.wcp;

import com.wcp.scoring.ItemEvaluator;
import com.wcp.scoring.RawValue;
import com.wcp.scoring.Result;
import com.wcp.scoring.Scorer;
import com.wcp.scoring.ValueSampler;
import com.wcp.segment.SegmentDtos;
import com.wcp.segment.SegmentService;
import com.wcp.standard.Std;
import com.wcp.standard.StandardRepository;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;

import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * 端到端校验：DDL → 标准 JSON 灌库 → 评分引擎 → 演示数据提交。
 * 这一条通过，说明 M0+M1 的骨架是通的。
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.NONE)
class StandardIntegrationTest {

    @Autowired
    StandardRepository standards;

    @Autowired
    ItemEvaluator evaluator;

    @Autowired
    Scorer scorer;

    @Autowired
    SegmentService segments;

    @Autowired
    JdbcTemplate jdbc;

    @Test
    @DisplayName("五类标准都已入库，市政供水管 6 维 18 项、权重合计 100%")
    void standardsSeeded() {
        List<Std.Version> all = standards.listVersions();
        assertEquals(5, all.size(), "五类管道各一个版本");

        Std.Version mw = standards.findCurrent("MUNICIPAL_WATER").orElseThrow();
        assertEquals(6, mw.dimensions().size());
        assertEquals(18, mw.dimensions().stream().mapToInt(d -> d.items().size()).sum());
        double weightSum = mw.dimensions().stream().mapToDouble(Std.Dimension::weight).sum();
        assertEquals(100.0, weightSum, 0.001);
        assertEquals(4, mw.vetoClauses().size());
        assertFalse(mw.pending());
    }

    @Test
    @DisplayName("18 项 × 4 档往返校验：按判定档反推的值必须回落到同一档（五类共 336 档）")
    void everyLevelRoundTrips() {
        int checked = 0;
        for (Std.Version v : standards.listVersions()) {
            for (Std.Dimension dim : v.dimensions()) {
                for (Std.Item item : dim.items()) {
                    assertEquals(4, item.levels().size(), item.code() + " 应有 4 档");
                    for (Std.Level lv : item.levels()) {
                        Object sample = ValueSampler.sample(item, lv);
                        RawValue raw = sample instanceof Number n
                                ? RawValue.num("MANUAL", n.doubleValue())
                                : RawValue.text("MANUAL", String.valueOf(sample));
                        ItemEvaluator.ItemEval ev = evaluator.evaluate(item, raw);
                        assertEquals(lv.score(), ev.score(),
                                item.code() + " 档位往返失败，示例值=" + sample);
                        checked++;
                    }
                }
            }
        }
        assertEquals(336, checked, "84 项 × 4 档");
    }

    @Test
    @DisplayName("演示数据：8 根管，6 根已提交，四种判定与一票否决都能复现")
    void demoDataScored() {
        Integer segCount = jdbc.queryForObject("SELECT COUNT(1) FROM segment", Integer.class);
        Integer submitted = jdbc.queryForObject(
                "SELECT COUNT(1) FROM segment_batch WHERE status = 'SUBMITTED'", Integer.class);
        assertEquals(8, segCount);
        assertEquals(6, submitted);

        Integer vetoCount = jdbc.queryForObject(
                "SELECT COUNT(1) FROM segment_batch WHERE veto_hit = 1", Integer.class);
        assertTrue(vetoCount != null && vetoCount >= 1, "至少一根触发一票否决");

        List<Double> scores = jdbc.queryForList(
                "SELECT score FROM segment_batch WHERE status='SUBMITTED' ORDER BY score", Double.class);
        scores.forEach(s -> assertTrue(s >= 0 && s <= 100, "分数必须落在 0~100，实际 " + s));
        assertTrue(scores.get(0) < 90, "演示数据应包含低分管段");
        assertTrue(scores.get(scores.size() - 1) >= 60, "演示数据应包含合格管段");
    }

    @Test
    @DisplayName("提交 → 落库 → 读回，报告所需字段齐全（含维度分与 calc_version）")
    void submitPersistsAndReadsBack() {
        Long batchId = jdbc.queryForObject("SELECT MIN(id) FROM project_batch", Long.class);
        Long segmentId = jdbc.queryForObject(
                "SELECT MIN(id) FROM segment WHERE code = 'MW-S007'", Long.class);
        assertNotNull(batchId);
        assertNotNull(segmentId);

        SegmentDtos.FormResponse form = segments.form(segmentId, batchId);
        assertEquals(18, form.standard().dimensions().stream().mapToInt(d -> d.items().size()).sum());

        // 全部给 4 档
        List<SegmentDtos.ItemInput> items = form.standard().dimensions().stream()
                .flatMap(d -> d.items().stream())
                .map(i -> new SegmentDtos.ItemInput(i.code(), "MANUAL",
                        ValueSampler.sample(i, i.levels().get(0)), false))
                .toList();
        Result.ScoreResult r = segments.submit(segmentId, batchId, items);
        assertEquals(100.0, r.total());
        assertEquals("IV", r.levelCode());
        assertEquals(6, r.dims().size());

        Result.ScoreResult back = segments.result(segmentId, batchId);
        assertEquals(100.0, back.total());
        assertEquals("IV", back.levelCode());
        assertEquals(18, back.items().size());
        assertEquals("SCORE-1.0", back.calcVersion());
    }

    @Test
    @DisplayName("档案缺失类细项：取不到值按“疑罪从有”打 2 分，而不是漏空给 4 分")
    void archiveMissingFallsBackToTwo() {
        Std.Version mw = standards.findCurrent("MUNICIPAL_WATER").orElseThrow();
        Std.Item archiveItem = mw.dimensions().stream()
                .flatMap(d -> d.items().stream())
                .filter(i -> "MW-02".equals(i.code()))
                .findFirst().orElseThrow();
        assertEquals("SCORE_2", archiveItem.noDataPolicy());
        assertEquals(2, evaluator.evaluate(archiveItem, RawValue.missing("NO_ARCHIVE")).score());
    }

    @Test
    @DisplayName("五类标准全部就位：84 个细项、每类权重 100%、否决条款与文档一致")
    void allCategoriesComplete() {
        Map<String, Integer> expectItems = Map.of(
                "MUNICIPAL_WATER", 18, "BUILDING_WATER", 18, "GAS", 18, "SEWAGE", 15, "FIRE", 15);
        Map<String, Integer> expectVeto = Map.of(
                "MUNICIPAL_WATER", 4, "BUILDING_WATER", 4, "GAS", 4, "SEWAGE", 4, "FIRE", 5);
        int total = 0;
        for (var e : expectItems.entrySet()) {
            Std.Version v = standards.findCurrent(e.getKey()).orElseThrow();
            assertFalse(v.pending(), e.getKey() + " 不应再是骨架");
            int items = v.dimensions().stream().mapToInt(d -> d.items().size()).sum();
            assertEquals(e.getValue(), items, e.getKey() + " 细项数");
            assertEquals(100.0,
                    v.dimensions().stream().mapToDouble(Std.Dimension::weight).sum(), 0.001,
                    e.getKey() + " 维度权重合计应为 100%");
            assertEquals(expectVeto.get(e.getKey()), v.vetoClauses().size(),
                    e.getKey() + " 一票否决条款数");
            total += items;
        }
        assertEquals(84, total, "五类细项合计应为 84");
    }

    @Test
    @DisplayName("无数据不编分：空提交得到“无法判定”")
    void emptySubmitGivesNoScore() {
        Std.Version mw = standards.findCurrent("MUNICIPAL_WATER").orElseThrow();
        Result.ScoreResult r = scorer.score(mw, Map.of());
        assertEquals(null, r.total());
        assertEquals("无法判定", r.levelName());
    }
}
