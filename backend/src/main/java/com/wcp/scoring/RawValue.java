package com.wcp.scoring;

/**
 * 细项原始取值：要么是一个数（数值型细项），要么是一段文案（4 级定性下拉），
 * 要么明确“取不到”。来源（人工/接口）只影响展示与留痕，不影响计分。
 */
public record RawValue(String source, Double number, String text, String missingReason) {

    public static RawValue num(String source, double v) {
        return new RawValue(source, v, null, null);
    }

    public static RawValue text(String source, String v) {
        return new RawValue(source, null, v, null);
    }

    public static RawValue missing(String reason) {
        return new RawValue(null, null, null, reason);
    }

    public boolean isMissing() {
        if (missingReason != null) return true;
        return number == null && (text == null || text.isBlank());
    }

    public String display(String unit) {
        if (isMissing()) return "—";
        String base = number != null ? trimNumber(number) : text;
        if (unit != null && !unit.isBlank() && number != null) return base + " " + unit;
        return base;
    }

    private static String trimNumber(double d) {
        if (d == Math.rint(d)) return String.valueOf((long) d);
        String s = java.math.BigDecimal.valueOf(d).stripTrailingZeros().toPlainString();
        return s;
    }
}
