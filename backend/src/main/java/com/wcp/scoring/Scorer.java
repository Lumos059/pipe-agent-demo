package com.wcp.scoring;

import com.wcp.standard.Std;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 评分引擎：细项分 → 维度均分 → 维度达成率 → 加权汇总 → 四级判定 → 一票否决优先。
 *
 * <pre>
 *   细项 s ∈ {1,2,3,4,null}          null = 取不到且策略为剔除
 *   维度均分 d  = avg(非 null 的 s) ÷ 4 × 100
 *   维度权重 w' = 原权重 ÷ Σ(有效维度原权重)      ← 缺失时必须归一化，否则总分破百
 *   综合分 S    = Σ(d × w')，恒在 0~100
 *   四级判定     ≥90 Ⅳ / ≥80 Ⅲ / ≥70 Ⅱ / 否则 Ⅰ
 *   一票否决     命中 → 最终判定 Ⅰ，分数照算照展示
 * </pre>
 */
@Component
public class Scorer {

    private final ItemEvaluator evaluator;
    private final String calcVersion;

    public Scorer(ItemEvaluator evaluator,
                  @Value("${wcp.scoring.calc-version:SCORE-1.0}") String calcVersion) {
        this.evaluator = evaluator;
        this.calcVersion = calcVersion;
    }

    public Result.ScoreResult score(Std.Version version, Map<String, RawValue> values) {
        List<Result.ItemScore> itemScores = new ArrayList<>();
        List<Result.DimScore> dimScores = new ArrayList<>();
        List<String> vetoHits = new ArrayList<>();

        double weightSumOfValidDims = 0d;
        Map<String, double[]> dimAcc = new LinkedHashMap<>(); // code -> [weight, sum, count, itemCount]

        for (Std.Dimension dim : version.dimensions()) {
            double[] acc = dimAcc.computeIfAbsent(dim.code(),
                    k -> new double[]{dim.weight(), 0d, 0d, 0d});
            for (Std.Item item : dim.items()) {                RawValue raw = values == null ? null : values.get(item.code());
                ItemEvaluator.ItemEval ev = evaluator.evaluate(item, raw);
                itemScores.add(new Result.ItemScore(
                        item.code(), item.name(), dim.code(), dim.name(),
                        ev.score(), ev.levelLabel(), ev.display(),
                        raw == null ? null : raw.source(), item.unit(), ev.note()));
                acc[3] += 1;
                if (ev.score() != null) {
                    acc[1] += ev.score();
                    acc[2] += 1;
                }
                if (ev.score() != null && item.vetoOnScore() != null
                        && item.vetoOnScore().equals(ev.score()) && !vetoHits.contains(item.name())) {
                    vetoHits.add(item.name());
                }
            }
        }

        for (double[] acc : dimAcc.values()) {
            if (acc[2] > 0 && acc[0] > 0) {
                weightSumOfValidDims += acc[0];
            }
        }

        for (Map.Entry<String, double[]> e : dimAcc.entrySet()) {
            double[] acc = e.getValue();
            double weight = acc[0];
            double filled = acc[2];
            Double avg = filled > 0 ? acc[1] / filled : null;
            Double s100 = avg == null ? null : round(avg / 4d * 100d);
            double eff = (s100 != null && weightSumOfValidDims > 0)
                    ? round(weight / weightSumOfValidDims * 100d) : 0d;
            Std.Dimension meta = version.dimensions().stream()
                    .filter(d -> d.code().equals(e.getKey())).findFirst().orElse(null);
            dimScores.add(new Result.DimScore(
                    e.getKey(),
                    meta == null ? e.getKey() : meta.name(),
                    weight,
                    eff,
                    avg == null ? null : round(avg),
                    s100,
                    (int) acc[3],
                    (int) filled));
        }

        Double total = null;
        if (weightSumOfValidDims > 0) {
            double sum = 0d;
            for (int i = 0; i < dimScores.size(); i++) {
                Result.DimScore d = dimScores.get(i);
                if (d.score100() != null) {
                    sum += d.score100() * (d.weight() / weightSumOfValidDims);
                }
            }
            total = round(sum);
        }

        String scoreLevel = levelCode(total, version.thresholds());
        boolean veto = !vetoHits.isEmpty();
        String finalLevel = veto ? "I" : scoreLevel;

        return new Result.ScoreResult(
                total,
                finalLevel,
                levelName(finalLevel),
                scoreLevel,
                levelName(scoreLevel),
                veto,
                vetoHits,
                dimScores,
                itemScores,
                itemScores.size(),
                (int) itemScores.stream().filter(Result.ItemScore::scored).count(),
                calcVersion);
    }

    public static String levelCode(Double total, Std.Thresholds t) {
        if (total == null) return null;
        if (total >= t.level4()) return "IV";
        if (total >= t.level3()) return "III";
        if (total >= t.level2()) return "II";
        return "I";
    }

    public static String levelName(String code) {
        if (code == null) return "无法判定";
        return switch (code) {
            case "IV" -> "继续运行";
            case "III" -> "评估后更换";
            case "II" -> "限期更换";
            default -> "强制更换";
        };
    }

    private static double round(double v) {
        return Math.round(v * 10d) / 10d;
    }
}
