package com.wcp.standard;

import java.util.List;

/**
 * 体检标准的运行时模型。
 * <p>一个 {@link Version} 就是一条完整标准（不是增量），五类管道各一条；
 * 维度 / 细项 / 权重 / 判定线 / 否决条款全部挂在版本下。
 */
public final class Std {

    private Std() {
    }

    public record Version(
            Long id,
            String category,
            String categoryName,
            String versionNo,
            String versionName,
            String status,
            String effectiveDate,
            String source,
            Thresholds thresholds,
            boolean locked,
            int dimCount,
            int itemCount,
            boolean pending,
            List<Dimension> dimensions,
            List<Veto> vetoClauses) {

        /** 便于 List 场景裁剪：只保留版本头，不带维度树。 */
        public Version header() {
            return new Version(id, category, categoryName, versionNo, versionName, status, effectiveDate,
                    source, thresholds, locked, dimCount, itemCount, pending, List.of(), List.of());
        }
    }

    /** 四级判定阈值：≥level4 Ⅳ / ≥level3 Ⅲ / ≥level2 Ⅱ / 否则 Ⅰ。 */
    public record Thresholds(double level4, double level3, double level2) {
    }

    public record Dimension(
            Long id,
            String code,
            String name,
            double weight,
            int sortNo,
            List<Item> items) {
    }

    /**
     * 评判细项。
     *
     * @param ruleType     NUMERIC（数值判定线）/ QUALITATIVE（4 级文案下拉）
     * @param levels       4/3/2/1 四档，按 score 降序求值，首命中即止
     * @param vetoOnScore  命中该分即一票否决（通常为 1），null 表示不参与否决
     * @param noDataPolicy 取不到值时：SCORE_2（档案缺失保守打 2 分）/ EXCLUDE（按权重归一化剔除）
     */
    public record Item(
            Long id,
            String dimensionCode,
            String code,
            String name,
            String unit,
            String ruleType,
            List<Level> levels,
            Integer vetoOnScore,
            String noDataPolicy,
            String basis,
            String note,
            String online,
            String offline,
            List<String> sources,
            String defaultSource) {
    }

    /**
     * 一档判定线。数值档用 ge/gt/le/lt 组合表达（可空，全部满足才算命中），
     * 定性档用 label 表达。相比固定区间，bounds 写法能直接承载文档里的
     * “≥0.05 / 0.03~0.05 / <0.03 / 持续为 0”这类非均匀分档。
     */
    public record Level(Integer score, Double ge, Double gt, Double le, Double lt, String label) {

        public boolean matches(double v) {
            if (ge != null && v < ge) return false;
            if (gt != null && v <= gt) return false;
            if (le != null && v > le) return false;
            if (lt != null && v >= lt) return false;
            return true;
        }

        /** 仅用于程序判断，不参与接口输出。 */
        @com.fasterxml.jackson.annotation.JsonIgnore
        public boolean isQualitative() {
            return label != null;
        }
    }

    public record Veto(String code, String itemCode, String text) {
    }
}
