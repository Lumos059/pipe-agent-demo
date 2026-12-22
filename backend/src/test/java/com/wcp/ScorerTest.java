package com.wcp;

import com.wcp.scoring.RawValue;
import com.wcp.scoring.Result;
import com.wcp.scoring.Scorer;
import com.wcp.standard.Std;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** 评分链路：维度均分 → 达成率 → 权重归一化 → 综合分 → 四级 → 否决优先。 */
class ScorerTest {

    private final Scorer scorer = new Scorer(new com.wcp.scoring.ItemEvaluator(), "TEST");

    private Std.Level lv(int score) {
        return new Std.Level(score, null, null, null, null, "L" + score);
    }

    private Std.Item item(String code, String dim, Integer vetoOn, String noData) {
        return new Std.Item(1L, dim, code, "细项" + code, null, "QUALITATIVE",
                List.of(lv(4), lv(3), lv(2), lv(1)), vetoOn, noData,
                "依据", null, null, null, List.of("MANUAL"), "MANUAL");
    }

    private Std.Version version(List<Std.Item> d1, List<Std.Item> d2) {
        return new Std.Version(1L, "MUNICIPAL_WATER", "市政供水管", "V1", "测试标准", "ENABLED", null, null,
                new Std.Thresholds(90, 80, 70), false, 2, d1.size() + d2.size(), false,
                List.of(new Std.Dimension(1L, "D1", "维度一", 60, 1, d1),
                        new Std.Dimension(2L, "D2", "维度二", 40, 2, d2)),
                List.of());
    }

    private Map<String, RawValue> all(String... pairs) {
        Map<String, RawValue> m = new java.util.LinkedHashMap<>();
        for (int i = 0; i < pairs.length; i += 2) {
            m.put(pairs[i], RawValue.text("MANUAL", pairs[i + 1]));
        }
        return m;
    }

    @Test
    @DisplayName("全 4 分 → 100 分 / Ⅳ级")
    void allPerfect() {
        Std.Version v = version(
                List.of(item("A1", "D1", null, "EXCLUDE"), item("A2", "D1", null, "EXCLUDE")),
                List.of(item("B1", "D2", null, "EXCLUDE"), item("B2", "D2", null, "EXCLUDE")));
        Result.ScoreResult r = scorer.score(v, all("A1", "L4", "A2", "L4", "B1", "L4", "B2", "L4"));
        assertEquals(100.0, r.total());
        assertEquals("IV", r.levelCode());
        assertEquals(4, r.filledItems());
        assertFalse(r.veto());
    }

    @Test
    @DisplayName("全 1 分 → 25 分 / Ⅰ级")
    void allWorst() {
        Std.Version v = version(
                List.of(item("A1", "D1", null, "EXCLUDE"), item("A2", "D1", null, "EXCLUDE")),
                List.of(item("B1", "D2", null, "EXCLUDE"), item("B2", "D2", null, "EXCLUDE")));
        Result.ScoreResult r = scorer.score(v, all("A1", "L1", "A2", "L1", "B1", "L1", "B2", "L1"));
        assertEquals(25.0, r.total());
        assertEquals("I", r.levelCode());
    }

    @Test
    @DisplayName("某维度全部缺失 → 该维度剔除，权重归一化，总分不破百")
    void weightRenormalization() {
        Std.Version v = version(
                List.of(item("A1", "D1", null, "EXCLUDE"), item("A2", "D1", null, "EXCLUDE")),
                List.of(item("B1", "D2", null, "EXCLUDE"), item("B2", "D2", null, "EXCLUDE")));
        // D1: 4 与 3 → 均分 3.5 → 87.5；D2 全部缺失被剔除
        Result.ScoreResult r = scorer.score(v, all("A1", "L4", "A2", "L3"));
        assertEquals(87.5, r.total());
        assertEquals(2, r.filledItems());
        Result.DimScore d2 = r.dims().stream().filter(d -> d.code().equals("D2")).findFirst().orElseThrow();
        assertNull(d2.score100());
        assertEquals(0.0, d2.effectiveWeight());
        Result.DimScore d1 = r.dims().stream().filter(d -> d.code().equals("D1")).findFirst().orElseThrow();
        assertEquals(100.0, d1.effectiveWeight());
    }

    @Test
    @DisplayName("一票否决：分数照算照展示，最终判定强制 Ⅰ 级")
    void vetoOverridesScore() {
        Std.Version v = version(
                List.of(item("A1", "D1", 1, "EXCLUDE"), item("A2", "D1", null, "EXCLUDE")),
                List.of(item("B1", "D2", null, "EXCLUDE"), item("B2", "D2", null, "EXCLUDE")));
        Result.ScoreResult r = scorer.score(v, all("A1", "L1", "A2", "L4", "B1", "L4", "B2", "L4"));
        assertEquals(77.5, r.total());
        assertEquals("II", r.scoreLevelCode());
        assertEquals("I", r.levelCode());
        assertEquals("强制更换", r.levelName());
        assertTrue(r.veto());
        assertEquals(1, r.vetoHits().size());
    }

    @Test
    @DisplayName("一个细项都没有 → 不给分，不给级，绝不默认 4 分")
    void nothingFilled() {
        Std.Version v = version(
                List.of(item("A1", "D1", null, "EXCLUDE")),
                List.of(item("B1", "D2", null, "EXCLUDE")));
        Result.ScoreResult r = scorer.score(v, Map.of());
        assertNull(r.total());
        assertNull(r.levelCode());
        assertEquals("无法判定", r.levelName());
        assertEquals(0, r.filledItems());
    }

    @Test
    @DisplayName("四级阈值边界：90/80/70 各归高档")
    void thresholdBoundaries() {
        Std.Thresholds t = new Std.Thresholds(90, 80, 70);
        assertEquals("IV", Scorer.levelCode(90.0, t));
        assertEquals("III", Scorer.levelCode(89.9, t));
        assertEquals("III", Scorer.levelCode(80.0, t));
        assertEquals("II", Scorer.levelCode(79.9, t));
        assertEquals("II", Scorer.levelCode(70.0, t));
        assertEquals("I", Scorer.levelCode(69.9, t));
    }
}
