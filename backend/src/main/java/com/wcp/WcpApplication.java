package com.wcp;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

/**
 * 水效碳管一体化平台 · 业务后端入口。
 * <p>M0/M1 范围：体检标准结构化 + 评分引擎 + 动态表单 + 提交评分（管段级）。
 * <p>Python 智能体服务（agent/）不在此进程内，由 Java 以 BFF 方式转发。
 */
@SpringBootApplication
public class WcpApplication {

    public static void main(String[] args) {
        SpringApplication.run(WcpApplication.class, args);
    }
}
