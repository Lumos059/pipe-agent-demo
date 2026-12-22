package com.wcp.scoring;

import com.wcp.standard.Std;
import org.springframework.stereotype.Component;

import java.util.List;

/**
 * 细项判定：原始值 → 1/2/3/4 分（或 null = 不计分）。纯函数，无 IO，可单测。
 *
 * <p><b>边界口径（重要，评审必问）：</b>
 * <ul>
 *   <li>四档按 4 → 1 顺序匹配，<b>首命中即止</b>，因此相邻档的重叠边界统一归高档。</li>
 *   <li>例：漏损率 “4=≤9%；3=9%~12%”，9% 落在 4 分（文档两条都写了 9，取达标优先）。</li>
 *   <li>数值档用 ge/gt/le/lt 组合，天然支持 “≥0.05 / 0.03~0.05 / &lt;0.03 / 持续为0” 这类非均匀分档。</li>
 * </ul>
 */
@Component
public class ItemEvaluator {

    public record ItemEval(Integer score, String levelLabel, String display, String note) {
    }

    public ItemEval evaluate(Std.Item item, RawValue raw) {
        // 1) 取不到值：按细项配置的降级策略处理，绝不留空、绝不默认给 4 分
        if (raw == null || raw.isMissing()) {
            String reason = raw == null ? "NO_INPUT" : (raw.missingReason() == null ? "MISSING" : raw.missingReason());
            if ("SCORE_2".equals(item.noDataPolicy())) {
                // 档案/历史资料缺失类：保守打 2 分（限期更换）
                return new ItemEval(2, "降级：无资料保守计 2 分", "—", "MISSING->SCORE_2(" + reason + ")");
            }
            // 计量/监测覆盖不足类：打“—”，从维度均分剔除，权重归一化
            return new ItemEval(null, null, "—", "MISSING->EXCLUDED(" + reason + ")");
        }

        List<Std.Level> levels = item.levels();
        if (levels == null || levels.isEmpty()) {
            return new ItemEval(null, null, raw.display(item.unit()), "NO_RULE");
        }

        // 2) 定性细项：4 级下拉的选项文案即判定档
        if ("QUALITATIVE".equals(item.ruleType())) {
            String picked = raw.text();
            if (picked == null || picked.isBlank()) {
                return new ItemEval(null, null, "—", "INVALID:QUALITATIVE_REQUIRES_TEXT");
            }
            for (Std.Level lv : levels) {
                if (lv.label() != null && lv.label().trim().equals(picked.trim())) {
                    return new ItemEval(lv.score(), lv.label(), lv.label(), null);
                }
            }
            return new ItemEval(null, null, picked, "INVALID:LABEL_NOT_IN_STANDARD");
        }

        // 3) 数值细项：按判定线折算
        Double v = raw.number();
        if (v == null) {
            try {
                v = Double.valueOf(raw.text().trim());
            } catch (Exception e) {
                return new ItemEval(null, null, raw.display(item.unit()), "INVALID:NON_NUMERIC");
            }
        }
        for (Std.Level lv : levels) {
            if (!lv.isQualitative() && lv.matches(v)) {
                return new ItemEval(lv.score(), describe(lv), raw.display(item.unit()), null);
            }
        }
        return new ItemEval(null, null, raw.display(item.unit()), "INVALID:OUT_OF_RANGE");
    }

    private String describe(Std.Level lv) {
        if (lv.ge() != null && lv.le() != null) return "≥" + lv.ge() + " 且 ≤" + lv.le();
        if (lv.gt() != null && lv.le() != null) return ">" + lv.gt() + " 且 ≤" + lv.le();
        if (lv.ge() != null && lv.lt() != null) return "≥" + lv.ge() + " 且 <" + lv.lt();
        if (lv.gt() != null && lv.lt() != null) return ">" + lv.gt() + " 且 <" + lv.lt();
        if (lv.ge() != null) return "≥" + lv.ge();
        if (lv.gt() != null) return ">" + lv.gt();
        if (lv.le() != null) return "≤" + lv.le();
        if (lv.lt() != null) return "<" + lv.lt();
        return "";
    }
}
