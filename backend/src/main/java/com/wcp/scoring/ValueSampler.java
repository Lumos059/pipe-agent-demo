package com.wcp.scoring;

import com.wcp.standard.Std;

import java.math.BigDecimal;
import java.math.RoundingMode;

/**
 * 按判定档反推一个“落在该档内”的示例值。
 * <p>用途有二：① 生成演示数据；② 单测里做「档位 → 取值 → 再判定」的往返校验，
 * 保证 84 个细项 × 4 档的边界口径不会写错。
 */
public final class ValueSampler {

    private ValueSampler() {
    }

    public static Object sample(Std.Item item, Std.Level lv) {
        if (lv.label() != null) {
            return lv.label();
        }
        double v;
        if (lv.ge() != null && lv.le() != null) {
            v = (lv.ge() + lv.le()) / 2d;
        } else if (lv.gt() != null && lv.le() != null) {
            v = (lv.gt() + lv.le()) / 2d;
        } else if (lv.ge() != null && lv.lt() != null) {
            v = (lv.ge() + lv.lt()) / 2d;
        } else if (lv.gt() != null && lv.lt() != null) {
            v = (lv.gt() + lv.lt()) / 2d;
        } else if (lv.ge() != null) {
            // 只给下限：取 2% 余量；百分比类取「下限 + 1」并封顶 100，便于阅读
            v = "%".equals(item.unit()) && lv.ge() >= 90
                    ? Math.min(100d, lv.ge() + 1d)
                    : lv.ge() * 1.02d;
        } else if (lv.gt() != null) {
            v = lv.gt() * 1.02d;
        } else if (lv.le() != null) {
            v = lv.le() * 0.98d;
        } else if (lv.lt() != null) {
            v = lv.lt() * 0.98d;
        } else {
            throw new IllegalStateException("判定档既无数值边界也无文案: " + lv);
        }
        return round3(v);
    }

    private static double round3(double v) {
        return BigDecimal.valueOf(v).setScale(3, RoundingMode.HALF_UP).doubleValue();
    }
}
