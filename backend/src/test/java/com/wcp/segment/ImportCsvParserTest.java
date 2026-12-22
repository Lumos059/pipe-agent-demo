package com.wcp.segment;

import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

class ImportCsvParserTest {

    @Test
    void parsesUtf8CsvWithHeaderAndQuotedComma() {
        List<List<String>> rows = SegmentService.parseImportRecords(
                "\uFEFF名称,类别,材质\r\n\"幸福街, DN200 段\",供水,\"球墨铸铁, K9\"");

        assertEquals(List.of(
                List.of("名称", "类别", "材质"),
                List.of("幸福街, DN200 段", "供水", "球墨铸铁, K9")
        ), rows);
    }

    @Test
    void parsesExcelCopiedTabSeparatedRows() {
        List<List<String>> rows = SegmentService.parseImportRecords(
                "名称\t类别\t材质\n幸福街 DN200 段\t供水\t钢管");

        assertEquals(List.of(
                List.of("名称", "类别", "材质"),
                List.of("幸福街 DN200 段", "供水", "钢管")
        ), rows);
    }

    @Test
    void rejectsUnclosedCsvQuotes() {
        assertThrows(IllegalArgumentException.class,
                () -> SegmentService.parseImportRecords("\"幸福街,供水,钢管"));
    }
}
