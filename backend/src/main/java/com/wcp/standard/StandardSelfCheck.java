package com.wcp.standard;

import com.wcp.scoring.ItemEvaluator;
import com.wcp.scoring.RawValue;
import com.wcp.scoring.ValueSampler;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * 标准自检：每次启动（或 --wcp.selftest=true）时校验标准的“内部一致性”。
 *
 * <p>检查项（都是导入新类别时最容易翻车的地方）：
 * <ol>
 *   <li>维度权重合计 = 100%</li>
 *   <li>每个细项恰好 4 档，档位分值是 4/3/2/1</li>
 *   <li>每档都能反推出一个落在档内的示例值（判定线无空洞、无重叠歧义）</li>
 *   <li>细项编码唯一</li>
 * </ol>
 * 结果只记日志不阻塞启动，避免一条脏数据让整站起不来；需要强校验时用 fail-fast。
 */
@Component
@Order(3)
public class StandardSelfCheck implements ApplicationRunner {

    private static final Logger log = LoggerFactory.getLogger(StandardSelfCheck.class);

    private final StandardRepository repo;
    private final ItemEvaluator evaluator;
    private final boolean force;
    private final boolean failFast;

    public StandardSelfCheck(StandardRepository repo, ItemEvaluator evaluator,
                             @Value("${wcp.selftest:false}") boolean force,
                             @Value("${wcp.selftest.fail-fast:false}") boolean failFast) {
        this.repo = repo;
        this.evaluator = evaluator;
        this.force = force;
        this.failFast = failFast;
    }

    @Override
    public void run(ApplicationArguments args) {
        List<String> problems = new ArrayList<>();
        int okItems = 0;
        int levels = 0;

        for (Std.Version v : repo.listVersions()) {
            List<Std.Dimension> dims = repo.findById(v.id()).orElseThrow().dimensions();
            if (dims.isEmpty()) {
                problems.add(v.category() + " 无维度");
                continue;
            }
            double weightSum = dims.stream().mapToDouble(Std.Dimension::weight).sum();
            if (Math.abs(weightSum - 100d) > 0.001d) {
                problems.add(v.category() + " 维度权重合计 " + weightSum + "%，应为 100%");
            }
            Set<String> codes = new HashSet<>();
            for (Std.Dimension d : dims) {
                for (Std.Item item : d.items()) {
                    if (!codes.add(item.code())) {
                        problems.add(v.category() + " 细项编码重复: " + item.code());
                    }
                    if (item.levels().size() != 4) {
                        problems.add(item.code() + " 档位数 " + item.levels().size() + "，应为 4");
                        continue;
                    }
                    for (Std.Level lv : item.levels()) {
                        levels++;
                        Object sample = ValueSampler.sample(item, lv);
                        RawValue raw = sample instanceof Number n
                                ? RawValue.num("SELFTEST", n.doubleValue())
                                : RawValue.text("SELFTEST", String.valueOf(sample));
                        Integer got = evaluator.evaluate(item, raw).score();
                        if (got == null || got != lv.score()) {
                            problems.add(item.code() + " 档 " + lv.score() + " 往返失败（示例值 "
                                    + sample + " 判成 " + got + "）");
                        }
                    }
                    okItems++;
                }
            }
        }

        String summary = String.format("标准自检：%d 个版本 / %d 个细项 / %d 个档位，问题 %d 项",
                repo.listVersions().size(), okItems, levels, problems.size());
        if (problems.isEmpty()) {
            log.info(summary + " —— 全部通过");
        } else {
            problems.forEach(p -> log.error("标准自检失败: {}", p));
            log.error(summary);
            if (failFast) {
                throw new IllegalStateException("标准自检未通过，共 " + problems.size() + " 项");
            }
        }
        if (force) {
            log.info("自检明细已输出（wcp.selftest=true）");
        }
    }
}
