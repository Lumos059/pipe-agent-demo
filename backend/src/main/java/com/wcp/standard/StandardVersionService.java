package com.wcp.standard;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.wcp.common.NotFoundException;
import com.wcp.scoring.ItemEvaluator;
import com.wcp.scoring.RawValue;
import com.wcp.scoring.ValueSampler;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.sql.PreparedStatement;
import java.time.LocalDate;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

@Service
public class StandardVersionService {

    private final JdbcTemplate jdbc;
    private final StandardRepository repository;
    private final ObjectMapper mapper;
    private final ItemEvaluator evaluator;

    public StandardVersionService(JdbcTemplate jdbc, StandardRepository repository,
                                  ObjectMapper mapper, ItemEvaluator evaluator) {
        this.jdbc = jdbc;
        this.repository = repository;
        this.mapper = mapper;
        this.evaluator = evaluator;
    }

    public record DraftRequest(String versionNo, String versionName) {
    }

    public record UpdateRequest(String versionName, String effectiveDate, String source,
                                Std.Thresholds thresholds, List<Std.Dimension> dimensions,
                                List<Std.Veto> vetoClauses) {
    }

    @Transactional
    public Std.Version createDraft(long sourceId, DraftRequest request) {
        if (request == null) throw new IllegalArgumentException("缺少版本号和版本名称");
        Std.Version source = repository.findById(sourceId)
                .orElseThrow(() -> new NotFoundException("标准版本不存在: " + sourceId));
        String versionNo = required(request.versionNo(), "版本号不能为空");
        String versionName = required(request.versionName(), "版本名称不能为空");
        ensureUnique(source.category(), versionNo);

        KeyHolder key = new GeneratedKeyHolder();
        jdbc.update(con -> {
            PreparedStatement ps = con.prepareStatement("""
                    INSERT INTO std_version(category, category_name, version_no, version_name, status,
                        effective_date, source, thresholds_json, degrade_json, locked, dim_count, item_count, pending)
                    SELECT category, category_name, ?, ?, 'DRAFT', effective_date, source, thresholds_json,
                           degrade_json, 0, dim_count, item_count, pending
                    FROM std_version WHERE id = ?
                    """, new String[]{"id"});
            ps.setString(1, versionNo);
            ps.setString(2, versionName);
            ps.setLong(3, sourceId);
            return ps;
        }, key);
        long draftId = key.getKey().longValue();

        for (Std.Dimension dimension : source.dimensions()) {
            KeyHolder dimensionKey = new GeneratedKeyHolder();
            jdbc.update(con -> {
                PreparedStatement ps = con.prepareStatement("""
                        INSERT INTO std_dimension(version_id, code, name, weight, sort_no)
                        VALUES (?, ?, ?, ?, ?)
                        """, new String[]{"id"});
                ps.setLong(1, draftId);
                ps.setString(2, dimension.code());
                ps.setString(3, dimension.name());
                ps.setBigDecimal(4, java.math.BigDecimal.valueOf(dimension.weight()));
                ps.setInt(5, dimension.sortNo());
                return ps;
            }, dimensionKey);
            long dimensionId = dimensionKey.getKey().longValue();
            for (Std.Item item : dimension.items()) {
                jdbc.update("""
                        INSERT INTO std_item(dimension_id, code, name, unit, rule_type, rule_json, veto_on_score,
                            no_data_policy, basis, note, online_method, offline_method, sources, default_source,
                            sort_no)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """, dimensionId, item.code(), item.name(), item.unit(), item.ruleType(),
                        writeJson(item.levels()), item.vetoOnScore(), item.noDataPolicy(), item.basis(),
                        item.note(), item.online(), item.offline(), String.join(",", item.sources()),
                        item.defaultSource(), itemOrder(dimension, item));
            }
        }
        for (Std.Veto veto : source.vetoClauses()) {
            jdbc.update("INSERT INTO std_veto(version_id, code, item_code, veto_text) VALUES (?, ?, ?, ?)",
                    draftId, veto.code(), veto.itemCode(), veto.text());
        }
        return repository.findById(draftId).orElseThrow();
    }

    @Transactional
    public Std.Version updateDraft(long id, UpdateRequest request) {
        if (request == null) throw new IllegalArgumentException("缺少草稿内容");
        Std.Version current = requireEditableDraft(id);
        String versionName = required(request.versionName(), "版本名称不能为空");
        LocalDate effectiveDate = parseDate(request.effectiveDate());
        String source = request.source() == null ? null : request.source().trim();
        Std.Thresholds thresholds = request.thresholds() == null
                ? current.thresholds() : request.thresholds();
        List<Std.Dimension> dimensions = request.dimensions() == null
                ? current.dimensions() : request.dimensions();
        List<Std.Veto> vetoes = request.vetoClauses() == null
                ? current.vetoClauses() : request.vetoClauses();

        validateStructure(thresholds, dimensions, vetoes, false);
        int updated = jdbc.update("""
                UPDATE std_version SET version_name = ?, effective_date = ?, source = ?,
                    thresholds_json = ?, dim_count = ?, item_count = ?, pending = 0
                WHERE id = ? AND status = 'DRAFT'
                """, versionName, effectiveDate == null ? null : java.sql.Date.valueOf(effectiveDate),
                source, writeJson(thresholds), dimensions.size(),
                dimensions.stream().mapToInt(d -> d.items().size()).sum(), id);
        if (updated != 1) throw new IllegalArgumentException("草稿状态已变化，请刷新后重试");
        jdbc.update("DELETE FROM std_veto WHERE version_id = ?", id);
        jdbc.update("""
                DELETE FROM std_item WHERE dimension_id IN
                    (SELECT id FROM std_dimension WHERE version_id = ?)
                """, id);
        jdbc.update("DELETE FROM std_dimension WHERE version_id = ?", id);

        int dimensionOrder = 0;
        for (Std.Dimension dimension : dimensions) {
            dimensionOrder++;
            KeyHolder dimensionKey = new GeneratedKeyHolder();
            final int dimSort = dimensionOrder;
            jdbc.update(con -> {
                PreparedStatement ps = con.prepareStatement("""
                        INSERT INTO std_dimension(version_id, code, name, weight, sort_no)
                        VALUES (?, ?, ?, ?, ?)
                        """, new String[]{"id"});
                ps.setLong(1, id);
                ps.setString(2, dimension.code().trim());
                ps.setString(3, dimension.name().trim());
                ps.setBigDecimal(4, java.math.BigDecimal.valueOf(dimension.weight()));
                ps.setInt(5, dimSort);
                return ps;
            }, dimensionKey);
            long dimensionId = dimensionKey.getKey().longValue();

            int itemOrder = 0;
            for (Std.Item item : dimension.items()) {
                itemOrder++;
                jdbc.update("""
                        INSERT INTO std_item(dimension_id, code, name, unit, rule_type, rule_json, veto_on_score,
                            no_data_policy, basis, note, online_method, offline_method, sources, default_source,
                            sort_no)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """, dimensionId, item.code().trim(), item.name().trim(), blankToNull(item.unit()),
                        item.ruleType(), writeJson(item.levels()), item.vetoOnScore(), item.noDataPolicy(),
                        blankToNull(item.basis()), blankToNull(item.note()), blankToNull(item.online()),
                        blankToNull(item.offline()), String.join(",", item.sources()), item.defaultSource(), itemOrder);
            }
        }
        for (Std.Veto veto : vetoes) {
            jdbc.update("INSERT INTO std_veto(version_id, code, item_code, veto_text) VALUES (?, ?, ?, ?)",
                    id, veto.code().trim(), blankToNull(veto.itemCode()), veto.text().trim());
        }
        return repository.findById(id).orElseThrow();
    }

    @Transactional
    public Std.Version publish(long id) {
        Std.Version draft = requireEditableDraft(id);
        validateStructure(draft.thresholds(), draft.dimensions(), draft.vetoClauses(), true);
        jdbc.update("UPDATE std_version SET status = 'ARCHIVED' WHERE category = ? AND status = 'ENABLED'",
                draft.category());
        int published = jdbc.update("UPDATE std_version SET status = 'ENABLED' WHERE id = ? AND status = 'DRAFT'", id);
        if (published != 1) throw new IllegalArgumentException("草稿状态已变化，请刷新后重试");
        return repository.findById(id).orElseThrow();
    }

    private Std.Version requireEditableDraft(long id) {
        Std.Version version = repository.findById(id)
                .orElseThrow(() -> new NotFoundException("标准版本不存在: " + id));
        Integer references = jdbc.queryForObject(
                "SELECT COUNT(1) FROM project_batch WHERE std_version_id = ?", Integer.class, id);
        if (version.locked() || references != null && references > 0) {
            throw new IllegalArgumentException("该标准版本已被批次引用并锁定，不能修改");
        }
        if (!"DRAFT".equals(version.status())) {
            throw new IllegalArgumentException("只有草稿版本可以编辑");
        }
        return version;
    }

    private void ensureUnique(String category, String versionNo) {
        if (repository.exists(category, versionNo)) {
            throw new IllegalArgumentException("该类别下版本号已存在: " + versionNo);
        }
    }

    private void validateStructure(Std.Thresholds thresholds, List<Std.Dimension> dimensions,
                                   List<Std.Veto> vetoes, boolean requireComplete) {
        if (thresholds == null || !Double.isFinite(thresholds.level4())
                || !Double.isFinite(thresholds.level3()) || !Double.isFinite(thresholds.level2())
                || thresholds.level4() > 100 || thresholds.level4() < 0
                || thresholds.level3() < 0 || thresholds.level3() > 100
                || thresholds.level2() < 0 || thresholds.level2() > 100
                || !(thresholds.level4() > thresholds.level3()
                && thresholds.level3() > thresholds.level2())) {
            throw new IllegalArgumentException("四级阈值必须在 0–100 之间，且Ⅳ级 > Ⅲ级 > Ⅱ级");
        }
        if (dimensions == null || dimensions.isEmpty()) {
            throw new IllegalArgumentException("至少需要一个评判维度");
        }
        double weightSum = 0;
        Set<String> dimensionCodes = new HashSet<>();
        Set<String> itemCodes = new HashSet<>();
        Set<String> vetoItemCodes = new HashSet<>();
        for (Std.Dimension dimension : dimensions) {
            if (dimension == null || blank(dimension.code()) || blank(dimension.name())) {
                throw new IllegalArgumentException("维度编码和名称不能为空");
            }
            if (requireComplete && (dimension.items() == null || dimension.items().isEmpty())) {
                throw new IllegalArgumentException("发布版本时每个维度至少需要一个细项");
            }
            if (!dimensionCodes.add(dimension.code().trim())) {
                throw new IllegalArgumentException("维度编码重复: " + dimension.code());
            }
            if (!Double.isFinite(dimension.weight()) || dimension.weight() < 0) {
                throw new IllegalArgumentException("维度权重必须是非负有效数字: " + dimension.code());
            }
            weightSum += dimension.weight();
            if (dimension.items() == null) throw new IllegalArgumentException("维度细项列表不能为空: " + dimension.code());
            for (Std.Item item : dimension.items()) {
                validateItem(item, itemCodes);
                if (item.vetoOnScore() != null) vetoItemCodes.add(item.code().trim());
            }
        }
        if (requireComplete && Math.abs(weightSum - 100d) > 0.001d) {
            throw new IllegalArgumentException("维度权重合计必须为 100%，当前为 " + weightSum + "%");
        }
        if (vetoes == null) throw new IllegalArgumentException("否决条款列表不能为空");
        Set<String> vetoCodes = new HashSet<>();
        for (Std.Veto veto : vetoes) {
            if (veto == null || blank(veto.code()) || blank(veto.text())) {
                throw new IllegalArgumentException("否决条款编码和内容不能为空");
            }
            if (!vetoCodes.add(veto.code().trim())) {
                throw new IllegalArgumentException("否决条款编码重复: " + veto.code());
            }
            if (!blank(veto.itemCode()) && !itemCodes.contains(veto.itemCode().trim())) {
                throw new IllegalArgumentException("否决条款关联的细项不存在: " + veto.itemCode());
            }
            if (!blank(veto.itemCode()) && !vetoItemCodes.contains(veto.itemCode().trim())) {
                throw new IllegalArgumentException("关联细项未配置一票否决分值: " + veto.itemCode());
            }
        }
    }

    private void validateItem(Std.Item item, Set<String> itemCodes) {
        if (item == null || blank(item.code()) || blank(item.name())) {
            throw new IllegalArgumentException("细项编码和名称不能为空");
        }
        String code = item.code().trim();
        if (!itemCodes.add(code)) throw new IllegalArgumentException("细项编码重复: " + code);
        if (item.ruleType() == null || !List.of("NUMERIC", "QUALITATIVE").contains(item.ruleType())) {
            throw new IllegalArgumentException("细项规则类型不合法: " + code);
        }
        if (item.noDataPolicy() == null || !List.of("SCORE_2", "EXCLUDE").contains(item.noDataPolicy())) {
            throw new IllegalArgumentException("无数据策略不合法: " + code);
        }
        if (item.vetoOnScore() != null && item.vetoOnScore() != 1) {
            throw new IllegalArgumentException("一票否决分值必须为 1 分: " + code);
        }
        if (item.levels() == null || item.levels().size() != 4) {
            throw new IllegalArgumentException("细项必须配置 4/3/2/1 四档: " + code);
        }
        List<Std.Level> levels = item.levels();
        Set<String> labels = new HashSet<>();
        for (int i = 0; i < 4; i++) {
            Std.Level level = levels.get(i);
            int expectedScore = 4 - i;
            if (level == null || level.score() == null || level.score() != expectedScore) {
                throw new IllegalArgumentException("细项档位必须按 4、3、2、1 排序: " + code);
            }
            boolean qualitative = "QUALITATIVE".equals(item.ruleType());
            if (qualitative) {
                if (blank(level.label())) throw new IllegalArgumentException("定性档位文案不能为空: " + code);
                if (!labels.add(level.label().trim())) {
                    throw new IllegalArgumentException("定性档位文案不能重复: " + code);
                }
            } else {
                if (level.label() != null || level.ge() == null && level.gt() == null
                        && level.le() == null && level.lt() == null) {
                    throw new IllegalArgumentException("数值档位必须配置数值边界: " + code);
                }
                Object sample;
                try {
                    sample = ValueSampler.sample(item, level);
                } catch (RuntimeException e) {
                    throw new IllegalArgumentException("细项数值边界无效: " + code + " 第" + expectedScore + "档");
                }
                RawValue raw = RawValue.num("VALIDATION", ((Number) sample).doubleValue());
                Integer actual = evaluator.evaluate(item, raw).score();
                if (actual == null || actual != expectedScore) {
                    throw new IllegalArgumentException("细项数值边界不能正确命中第" + expectedScore + "档: " + code);
                }
            }
        }
        if (item.sources() == null || item.sources().isEmpty() || blank(item.defaultSource())
                || !item.sources().contains(item.defaultSource())) {
            throw new IllegalArgumentException("数据来源必须至少配置一项，且默认来源必须包含在内: " + code);
        }
    }

    private LocalDate parseDate(String value) {
        if (blank(value)) return null;
        try {
            return LocalDate.parse(value.trim());
        } catch (RuntimeException e) {
            throw new IllegalArgumentException("生效日期格式应为 YYYY-MM-DD");
        }
    }

    private String writeJson(Object value) {
        try {
            return mapper.writeValueAsString(value);
        } catch (Exception e) {
            throw new IllegalStateException("标准内容序列化失败", e);
        }
    }

    private int itemOrder(Std.Dimension dimension, Std.Item item) {
        List<Std.Item> items = dimension.items();
        return items == null ? 1 : items.indexOf(item) + 1;
    }

    private static String required(String value, String message) {
        if (blank(value)) throw new IllegalArgumentException(message);
        return value.trim();
    }

    private static String blankToNull(String value) {
        return blank(value) ? null : value.trim();
    }

    private static boolean blank(String value) {
        return value == null || value.isBlank();
    }
}
