-- ============================================================================
-- 水效碳管一体化平台 · M0/M1 数据模型
-- 方言约束：本文件同时可在 MySQL 8 与 H2(MySQL 模式) 执行，
--           因此不使用 ENGINE / CHARSET / COMMENT / CREATE INDEX。
--           生产 MySQL 侧如需补充引擎与索引，见 docs/02-数据模型.md §5。
-- ============================================================================

-- 1. 账号（全系统唯一，按手机号去重；role: ADMIN/LEADER/INPUT/VIEWER）
CREATE TABLE IF NOT EXISTS sys_user (
  id            BIGINT AUTO_INCREMENT PRIMARY KEY,
  name          VARCHAR(64)  NOT NULL,
  phone         VARCHAR(32)  NOT NULL,
  role          VARCHAR(16)  NOT NULL DEFAULT 'INPUT',
  password_hash VARCHAR(128),
  avatar        VARCHAR(255),
  status        VARCHAR(16)  NOT NULL DEFAULT 'ACTIVE',
  auth_version  INT          NOT NULL DEFAULT 0,
  created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uk_user_phone UNIQUE (phone)
);

-- 1a. 账号扩展资料（独立于项目关系，便于跨项目复用同一人员信息）
CREATE TABLE IF NOT EXISTS sys_user_profile (
  user_id      BIGINT PRIMARY KEY,
  employee_no  VARCHAR(64),
  CONSTRAINT uk_user_employee_no UNIQUE (employee_no)
);

-- 2. 项目（树形，深度不限；层级由 parent 决定）
CREATE TABLE IF NOT EXISTS sys_project (
  id            BIGINT AUTO_INCREMENT PRIMARY KEY,
  parent_id     BIGINT,
  path          VARCHAR(512) NOT NULL,
  level_no      INT          NOT NULL DEFAULT 1,
  type          VARCHAR(16)  NOT NULL DEFAULT 'PROJECT',
  code          VARCHAR(64)  NOT NULL,
  name          VARCHAR(255) NOT NULL,
  category      VARCHAR(32),
  owner_user_id BIGINT,
  year_no       INT,
  coverage      VARCHAR(512),
  district      VARCHAR(128),
  start_date    DATE,
  end_date      DATE,
  org_name      VARCHAR(255),
  source        VARCHAR(255),
  status        VARCHAR(16)  NOT NULL DEFAULT 'ACTIVE',
  created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uk_project_code UNIQUE (code)
);

-- 3. 项目人员关系（1 个账号 + N 条项目关系）
CREATE TABLE IF NOT EXISTS project_member (
  id         BIGINT AUTO_INCREMENT PRIMARY KEY,
  project_id BIGINT       NOT NULL,
  user_id    BIGINT       NOT NULL,
  org_name   VARCHAR(128),
  role       VARCHAR(32)  NOT NULL,
  scope      VARCHAR(255),
  created_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uk_member UNIQUE (project_id, user_id)
);

-- 4. 项目批次（批次挂项目，不挂子项目；标准版本在此锁定）
CREATE TABLE IF NOT EXISTS project_batch (
  id             BIGINT AUTO_INCREMENT PRIMARY KEY,
  project_id     BIGINT       NOT NULL,
  batch_no       VARCHAR(64)  NOT NULL,
  year_no        INT,
  round_no       INT          NOT NULL DEFAULT 1,
  start_date     DATE,
  end_date       DATE,
  std_version_id BIGINT,
  status         VARCHAR(16)  NOT NULL DEFAULT 'ONGOING',
  created_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uk_batch_no UNIQUE (batch_no)
);

-- 5. 体检标准版本（一个版本 = 一套完整标准；被批次引用后 locked=1）
CREATE TABLE IF NOT EXISTS std_version (
  id             BIGINT AUTO_INCREMENT PRIMARY KEY,
  category       VARCHAR(32)  NOT NULL,
  category_name  VARCHAR(64)  NOT NULL,
  version_no     VARCHAR(32)  NOT NULL,
  version_name   VARCHAR(128) NOT NULL,
  status         VARCHAR(16)  NOT NULL DEFAULT 'ENABLED',
  effective_date DATE,
  source         VARCHAR(255),
  thresholds_json TEXT,
  degrade_json   TEXT,
  locked         TINYINT      NOT NULL DEFAULT 0,
  dim_count      INT          NOT NULL DEFAULT 0,
  item_count     INT          NOT NULL DEFAULT 0,
  pending        TINYINT      NOT NULL DEFAULT 0,
  created_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uk_std_version UNIQUE (category, version_no)
);

-- 6. 评判维度
CREATE TABLE IF NOT EXISTS std_dimension (
  id          BIGINT AUTO_INCREMENT PRIMARY KEY,
  version_id  BIGINT       NOT NULL,
  code        VARCHAR(32)  NOT NULL,
  name        VARCHAR(128) NOT NULL,
  weight      DECIMAL(6,2) NOT NULL,
  sort_no     INT          NOT NULL DEFAULT 0,
  CONSTRAINT uk_dim UNIQUE (version_id, code)
);

-- 7. 评判细项（判定线 4/3/2/1 以 rule_json 存储，见 docs/01-评分口径.md）
CREATE TABLE IF NOT EXISTS std_item (
  id              BIGINT AUTO_INCREMENT PRIMARY KEY,
  dimension_id    BIGINT       NOT NULL,
  code            VARCHAR(32)  NOT NULL,
  name            VARCHAR(255) NOT NULL,
  unit            VARCHAR(16),
  rule_type       VARCHAR(16)  NOT NULL,
  rule_json       TEXT         NOT NULL,
  veto_on_score   INT,
  no_data_policy  VARCHAR(32)  NOT NULL DEFAULT 'EXCLUDE',
  basis           VARCHAR(512),
  note            VARCHAR(255),
  online_method   VARCHAR(512),
  offline_method  VARCHAR(512),
  sources         VARCHAR(64)  NOT NULL DEFAULT 'MANUAL,API',
  default_source  VARCHAR(16)  NOT NULL DEFAULT 'MANUAL',
  sort_no         INT          NOT NULL DEFAULT 0,
  CONSTRAINT uk_item UNIQUE (dimension_id, code)
);

-- 8. 一票否决条款
CREATE TABLE IF NOT EXISTS std_veto (
  id         BIGINT AUTO_INCREMENT PRIMARY KEY,
  version_id BIGINT       NOT NULL,
  code       VARCHAR(32)  NOT NULL,
  item_code  VARCHAR(32),
  veto_text  VARCHAR(512) NOT NULL,
  CONSTRAINT uk_veto UNIQUE (version_id, code)
);

-- 9. 管段（基础属性走 attrs_json，五类共用一张表）
CREATE TABLE IF NOT EXISTS segment (
  id            BIGINT AUTO_INCREMENT PRIMARY KEY,
  project_id    BIGINT       NOT NULL,
  node_id       BIGINT       NOT NULL,
  code          VARCHAR(64)  NOT NULL,
  name          VARCHAR(255) NOT NULL,
  category      VARCHAR(32)  NOT NULL,
  owner_user_id BIGINT,
  attrs_json    TEXT,
  status        VARCHAR(16)  NOT NULL DEFAULT 'ACTIVE',
  created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uk_segment_code UNIQUE (code)
);

-- 10. 管段批次（分数落库，报告按快照复现；calc_version 记录算法版本）
CREATE TABLE IF NOT EXISTS segment_batch (
  id               BIGINT AUTO_INCREMENT PRIMARY KEY,
  segment_id       BIGINT       NOT NULL,
  batch_id         BIGINT       NOT NULL,
  std_version_id   BIGINT       NOT NULL,
  status           VARCHAR(16)  NOT NULL DEFAULT 'DRAFT',
  score            DECIMAL(6,2),
  dim_scores_json  TEXT,
  level_code       VARCHAR(8),
  level_name       VARCHAR(32),
  score_level_code VARCHAR(8),
  veto_hit         TINYINT      NOT NULL DEFAULT 0,
  veto_json        TEXT,
  item_count       INT          NOT NULL DEFAULT 0,
  filled_count     INT          NOT NULL DEFAULT 0,
  calc_version     VARCHAR(32),
  report_no        VARCHAR(64),
  submitted_by     BIGINT,
  submitted_at     DATETIME,
  CONSTRAINT uk_seg_batch UNIQUE (segment_id, batch_id)
);

-- 11. 细项取值（一个管段批次 × 一个细项 = 一条；重新提交按最新覆盖并留痕）
CREATE TABLE IF NOT EXISTS segment_item_value (
  id                BIGINT AUTO_INCREMENT PRIMARY KEY,
  segment_batch_id  BIGINT       NOT NULL,
  item_code         VARCHAR(32)  NOT NULL,
  source            VARCHAR(16)  NOT NULL,
  raw_value         VARCHAR(255),
  score             INT,
  filled_by         BIGINT,
  filled_at         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uk_siv UNIQUE (segment_batch_id, item_code)
);

-- 12. 草稿（暂存不评分、不计完成度）
CREATE TABLE IF NOT EXISTS draft (
  id           BIGINT AUTO_INCREMENT PRIMARY KEY,
  segment_id   BIGINT      NOT NULL,
  batch_id     BIGINT      NOT NULL,
  payload_json TEXT        NOT NULL,
  updated_at   DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uk_draft UNIQUE (segment_id, batch_id)
);
