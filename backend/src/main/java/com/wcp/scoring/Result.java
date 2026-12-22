package com.wcp.scoring;

import java.util.List;

/** 评分结果（就是报告与接口的公共数据契约，图表与明细同源）。 */
public final class Result {

    private Result() {
    }

    public record ItemScore(
            String code,
            String name,
            String dimensionCode,
            String dimensionName,
            Integer score,
            String levelLabel,
            String display,
            String source,
            String unit,
            String note) {

        public boolean scored() {
            return score != null;
        }
    }

    public record DimScore(
            String code,
            String name,
            double weight,
            double effectiveWeight,
            Double avgScore,
            Double score100,
            int itemCount,
            int filledCount) {
    }

    /**
     * @param total           综合得分（百分制，1 位小数）；无任何有效维度时为 null
     * @param levelCode       最终判定（一票否决后），Ⅳ/Ⅲ/Ⅱ/Ⅰ
     * @param scoreLevelCode  仅按分数得出的判定，用于报告里“分数本应是什么级”的对照
     */
    public record ScoreResult(
            Double total,
            String levelCode,
            String levelName,
            String scoreLevelCode,
            String scoreLevelName,
            boolean veto,
            List<String> vetoHits,
            List<DimScore> dims,
            List<ItemScore> items,
            int totalItems,
            int filledItems,
            String calcVersion) {
    }
}
