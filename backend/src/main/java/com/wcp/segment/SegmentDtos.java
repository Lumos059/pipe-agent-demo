package com.wcp.segment;

import java.util.List;

/** 管段体检相关的接口契约。 */
public final class SegmentDtos {

    private SegmentDtos() {
    }

    /** 台账列表行（五类管线同一套列，跨类别可比）。 */
    public record SegmentRow(
            long id,
            String code,
            String name,
            String category,
            String categoryName,
            String nodeName,
            Double score,
            String levelCode,
            String levelName,
            boolean veto,
            int filledCount,
            int itemCount,
            String status,
            Long ownerUserId,
            String ownerName,
            java.util.Map<String, Object> attributes) {
    }

    /** 单个细项的录入值；value 可以是数字（数值型）或 4 级文案（定性型）。 */
    public record ItemInput(String code, String source, Object value, Boolean missing) {
    }

    public record SubmitRequest(List<ItemInput> items) {
    }

    public record ExistingValue(String code, String source, String display, Integer score) {
    }

    public record FormResponse(
            SegmentRow segment,
            long batchId,
            long standardVersionId,
            com.wcp.standard.Std.Version standard,
            List<ExistingValue> existing,
            List<ItemInput> draftItems) {
    }

    public record BatchRow(long id, String batchNo, int yearNo, String status, long stdVersionId,
                           String stdVersionNo, int segmentCount, int submittedCount) {
    }

    public record ProjectRow(long id, String code, String name, Long parentId, int levelNo,
                             String nodeName, int segmentCount, String category, Long ownerUserId,
                             String ownerName, Integer yearNo, String status, String coverage, String district,
                             String startDate, String endDate, String orgName, String source,
                             Double latestScore, String levelCode, boolean veto, int submittedCount,
                             int progress) {
    }
}
