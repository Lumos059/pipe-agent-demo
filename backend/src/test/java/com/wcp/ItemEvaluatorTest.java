package com.wcp;

import com.wcp.scoring.ItemEvaluator;
import com.wcp.scoring.RawValue;
import com.wcp.standard.Std;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;

/** 判定线与降级策略的边界口径（评审最常追问的部分）。 */
class ItemEvaluatorTest {

    private final ItemEvaluator evaluator = new ItemEvaluator();

    /** 复刻“漏损率”：4=≤9%，3=9~12%，2=12~15%，1=>15%。 */
    private Std.Item loss() {
        return new Std.Item(1L, "D3", "MW-07", "漏损率", "%", "NUMERIC",
                List.of(
                        new Std.Level(4, null, null, 9d, null, null),
                        new Std.Level(3, null, 9d, 12d, null, null),
                        new Std.Level(2, null, 12d, 15d, null, null),
                        new Std.Level(1, null, 15d, null, null, null)),
                null, "EXCLUDE", "", null, null, null, List.of("API"), "API");
    }

    private Std.Item qualitative(String noData) {
        return new Std.Item(2L, "D1", "MW-01", "淘汰类管材", null, "QUALITATIVE",
                List.of(
                        new Std.Level(4, null, null, null, null, "未发现淘汰管材"),
                        new Std.Level(3, null, null, null, null, "存在但已列改造计划"),
                        new Std.Level(2, null, null, null, null, "存在且未列计划"),
                        new Std.Level(1, null, null, null, null, "存在且仍在运行")),
                1, noData, "", null, null, null, List.of("MANUAL"), "MANUAL");
    }

    @Test
    @DisplayName("数值档边界：重叠处归高档（9% 记 4 分，不是 3 分）")
    void numericBoundaries() {
        assertEquals(4, evaluator.evaluate(loss(), RawValue.num("API", 8.9)).score());
        assertEquals(4, evaluator.evaluate(loss(), RawValue.num("API", 9.0)).score());
        assertEquals(3, evaluator.evaluate(loss(), RawValue.num("API", 9.1)).score());
        assertEquals(3, evaluator.evaluate(loss(), RawValue.num("API", 12.0)).score());
        assertEquals(2, evaluator.evaluate(loss(), RawValue.num("API", 12.1)).score());
        assertEquals(2, evaluator.evaluate(loss(), RawValue.num("API", 15.0)).score());
        assertEquals(1, evaluator.evaluate(loss(), RawValue.num("API", 15.1)).score());
    }

    @Test
    @DisplayName("定性档：四条文案各自命中，未在标准内的文案不计分")
    void qualitative() {
        assertEquals(4, evaluator.evaluate(qualitative("EXCLUDE"), RawValue.text("MANUAL", "未发现淘汰管材")).score());
        assertEquals(1, evaluator.evaluate(qualitative("EXCLUDE"), RawValue.text("MANUAL", "存在且仍在运行")).score());
        assertNull(evaluator.evaluate(qualitative("EXCLUDE"), RawValue.text("MANUAL", "随便写的")).score());
    }

    @Test
    @DisplayName("缺失值：SCORE_2 保守打 2 分，EXCLUDE 打“—”剔除")
    void missingPolicy() {
        var kept = evaluator.evaluate(qualitative("SCORE_2"), RawValue.missing("NO_ARCHIVE"));
        assertEquals(2, kept.score());
        assertEquals("—", kept.display());

        var excluded = evaluator.evaluate(loss(), null);
        assertNull(excluded.score());
        assertNotNull(excluded.note());
        assertEquals("MISSING->EXCLUDED(NO_INPUT)", excluded.note());
    }

    @Test
    @DisplayName("非数值文本不会被误判成 4 分")
    void invalidNumeric() {
        var r = evaluator.evaluate(loss(), RawValue.text("MANUAL", "约百分之十"));
        assertNull(r.score());
        assertEquals("INVALID:NON_NUMERIC", r.note());
    }
}
