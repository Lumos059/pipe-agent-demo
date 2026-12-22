# 水效碳管 · 管道体检智能体（pipe-agent-demo）

> **技术栈**：Java 17 / Spring Boot 3.3.5　+　Python 3.12 / **FastAPI**　+　**Vue 3 / Vite**
> **大模型与语音**：蚂蚁「灵」平台（Ant Ling）· 对话 `Ling-3.2-air`／TTS `Ming-3.0-tts-0.5B`／ASR `Ming-3.0-asr-tiny`
> **一句话**：Java 管"手和账本"，Python 管"大脑和嘴"，Vue 管"脸"；**智能体是入口，报告是产出**。

---

## 一、跑起来（3 条命令）

```powershell
cd C:\Users\陆丝\Documents\deepseek-harness\default-workspace\pipe-agent-demo
powershell -ExecutionPolicy Bypass -File tools\build-backend.ps1   # 首次或改了 Java 才需要
powershell -ExecutionPolicy Bypass -File tools\start-all.ps1
```

打开 **<http://127.0.0.1:5174/>** ← 管理端（演示从这里进）

| 服务 | 端口 | 技术 | 职责 |
|---|---|---|---|
| PC 管理端 | **5174** | Vue 3 + Vite（产物由 stdlib 预览服务托管，代理 `/api`、`/agent`） | 总览 / 项目 / 台账 / 比对 / 报告 / 标准 / 智能体 |
| 业务后端 | **18080** | Java 17 · Spring Boot 3.3.5 | 权限、项目/批次、台账、标准、评分引擎、报告数据、批次比对 |
| 智能体 | **8000** | Python 3.12 · **FastAPI** | 意图识别、标准问答、引导填报、报告生成、语音适配、会话留痕 |

前端热更新：`cd admin-web && npm run dev` → <http://localhost:5173>

### 数据库

| 项 | 值 |
|---|---|
| 引擎 | **本机 MySQL 8.0**（phpEnv，3306），库名 `pipe_agent`，utf8mb4 |
| 账号 | `root / 123456`（见 `backend/src/main/resources/application.yml`） |
| 建表 | `db/schema.sql` 启动自动执行（全是 `CREATE TABLE IF NOT EXISTS`，可反复跑） |
| 数据持久 | ✅ 重启不丢。首次启动自动灌 5 类标准 + 演示项目/批次/管段 |
| 重置演示 | `tools\reset-db.ps1`（清表 + 重启 + 自动重新灌数） |
| 没有 MySQL | `java -jar ... --spring.profiles.active=h2` 走内存库 |

> 换 MySQL 只改 `application.yml` 里的一行 URL + 账号密码；DDL 两种库都能跑（不用 ENGINE/CHARSET 语法）。

### 大模型与语音（已接蚂蚁「灵」）

配置在 `agent/.env`（已 gitignore）：

| 项 | 值 | 用途 |
|---|---|---|
| `WCP_LLM_BASE` | `https://api.ant-ling.com/v1` | OpenAI 兼容接口 |
| `WCP_LLM_MODEL` | `Ling-3.2-air` | 意图分类 + 受控问答（非推理型，JSON 稳定） |
| `WCP_TTS_MODEL` | `Ming-3.0-tts-0.5B` | 文字转语音，返回 **wav** |
| `WCP_ASR_MODEL` | `Ming-3.0-asr-tiny` | 语音转文字（multipart） |

**三条设计红线**：
1. 模型只做「意图分类」和「组织语言」，**数字永远来自 Java**；
2. 走"受控问答"：把项目 KPI、每根管得分、相关条款作为事实包喂给模型，事实不足时它必须说"数据不足以判断"；
3. 语音是增强项，TTS/ASR 不可用时前端自动回落到浏览器合成/识别，不影响对话。

> 注意：`Ling-3.x-flash` 系列是**推理型**模型（答案在 `reasoning_content`，`content` 常为空），
> 已改成 `Ling-3.2-air`；`llm.py` 里也做了"content 为空自动加 token 重试"的兜底。

---

## 二、目录结构

```
pipe-agent-demo/
├─ backend/                    Java 业务后端
│  └─ src/main/java/com/wcp/
│     ├─ standard/             标准装载 / 只读查询 / 启动自检
│     ├─ scoring/              ★ 评分引擎（ItemEvaluator / Scorer / ValueSampler）
│     ├─ segment/              台账、动态表单、暂存、提交评分
│     ├─ project/              项目工作台（层级 / 批次 / 分类管段 / KPI）
│     ├─ report/               管段报告 + 项目报告数据
│     ├─ compare/              批次比对（逐管段 + 逐维度）
│     ├─ overview/             总览 KPI 与等级分布
│     ├─ demo/                 演示数据（2026 主批次 + 2025 历史批次）
│     └─ resources/standards/  ★ 标准的唯一维护入口（JSON）
│        ├─ municipal_water.json   市政供水管 6 维 18 项（数值判定线，手写校准）
│        ├─ building_water.json    建筑供水管 7 维 18 项
│        ├─ gas.json               燃气管道 6 维 18 项
│        ├─ sewage.json            污水管道 5 维 15 项
│        └─ fire.json              消防管道 5 维 15 项
│        （后四类由 tools/import_standards.py 从 docx 解析生成，改口径请改脚本再重跑）
│
├─ agent/                      Python 智能体（FastAPI）
│  ├─ run.py                   uvicorn 入口
│  └─ app/
│     ├─ api/routes.py         /chat /sessions /capabilities /report /tts /asr
│     ├─ schemas.py            Pydantic 契约（含报告卡、比对卡、会话）
│     ├─ dialogue.py           意图路由：上下文优先 → 全局意图 → 能力分发
│     ├─ guide.py              ★ 引导状态机（定位→选管段→逐项→提交→解读）
│     ├─ tools.py              ★ 报告 / 比对 / 待办 / 台账（智能体的"手"）
│     ├─ qa.py                 标准问答（二元组检索 + 条款引用）
│     ├─ nlu.py                中文意图与槽位抽取（16 个意图）
│     ├─ db.py                 SQLite：会话 + 消息 + 报告快照
│     ├─ session.py            会话记忆（断点续录）
│     └─ java_client.py        只读调 Java；写操作也交给 Java
│
├─ admin-web/                  Vue 3 + Vite 管理端
│  └─ src/
│     ├─ api/client.js         唯一接口层 + 四级判定常量
│     ├─ composables/useBatch.js
│     ├─ components/           LevelTag / StatCard / ScoreRing / DimBar
│     ├─ views/                Overview / ProjectList / ProjectWorkbench / Ledger
│     │                        / Compare / ProjectReport / SegmentFill
│     │                        / SegmentResult / Standards / StandardDetail / Chat
│     └─ styles/main.css       设计系统
│
├─ miniprogram/                微信小程序（登录、现场填报、标准、草稿、结果与报告预览）
├─ tools/
│  ├─ start-all.ps1 / stop-all.ps1 / build-backend.ps1
│  ├─ serve-admin.py           静态托管 + 反向代理
│  ├─ verify-m1.ps1            标准/评分内核（36 项断言）
│  └─ verify-agent.ps1         智能体全能力（40 项断言）
├─ docs/
│  ├─ 01-评分口径.md
│  └─ 03-智能体设计.md
├─ screenshots/                各页面实拍
└─ README.md
```

---

## 三、界面

| 页面 | 说明 |
|---|---|
| ![总览](screenshots/overview5.png) | **总览（项目群视角）**：五类专业 KPI + 等级分布 + 待录入 + 各专业进度 |
| ![项目工作台](screenshots/workbench.png) | **项目工作台**：批次切换、按类别分组的管段、进度与判定 |
| ![台账](screenshots/ledger5.png) | **管段台账**：可按项目/批次/类别筛选，五类同一套列 |
| ![批次比对](screenshots/compare.png) | **批次比对**：2025→2026 逐管段对照，↑↓ 差异与"新增/未变化"标注 |
| ![项目报告](screenshots/report.png) | **项目评估报告**：A4 版式，结论/等级分布/层级评估/明细/整改建议，可打印导出 PDF |
| ![标准明细](screenshots/standard-detail.png) | **标准明细**：四级阈值、否决条款、判定线与依据 |
| ![录入](screenshots/fill.png) | **管段录入**：标准驱动表单，档位按钮 + 实测值 |
| ![结果](screenshots/result.png) | **评分结果**：得分环 + 四级阶梯 + 否决横幅 + 维度分 + 明细 |
| ![智能体](screenshots/chat-report.png) | **智能体**：历史会话 + 报告卡片 + 播报 + 任务卡 + 能力面板 |

---

## 四、智能体能干什么（本轮重点）

| 能力 | 一句话说法 | 产出 |
|---|---|---|
| 引导填报 | 「开始填报」 | 逐维度逐细项问，4 档按钮来自标准快照，提交即出分 |
| **自然语言录入** | 「S007 漏损率 12.5」「结构性状况填成 2 级」「剩下的都按 4 级」 | 直接写草稿，回显改了什么、进度多少，说「提交」才提交 |
| 断点续录 | 「继续」 | 回到中断的那一项（会话 + Java 草稿双落盘） |
| 生成报告 | 「生成项目报告」「生成管段报告」 | **报告卡片**：分数/等级/KPI/重点问题 + 跳转完整报告页 |
| **语音播报** | 「播报报告」 | 服务端 TTS 合成 wav 播放（失败回落浏览器合成） |
| **语音提问** | 点 🎤 说话 | 麦克风录音 → 服务端 ASR → 自动转成一句话发出去 |
| 批次比对 | 「看批次比对」 | 汇总（↑↓/新增/退出）+ 比对卡片 + 跳转比对页 |
| 待办 / 台账 | 「我的待办」「台账概览」 | 本批次缺口清单、四级分布、最差管段 |
| 标准问答 | 「漏损率标准是多少」 | 判定线 4 档 + 依据条款号，答完自动回到原步骤 |
| **历史留痕** | 左侧「历史对话」 | 每轮问答入 SQLite，可回看、可接着聊、可删除 |

**设计边界**（这条别改）：智能体不直连数据库、不自己算分、不直接改台账。
取数与写操作全部经 Java，智能体只负责"听懂 + 组织语言 + 决定下一步"。

---

## 五、三条口径决定（已写进代码与文档）

1. **重叠边界归高档**：漏损率"4=≤9%、3=9~12%"，9% 记 4 分（达标优先）。
2. **缺失值两条策略**：档案类 → 保守 2 分；监测覆盖类 → 打"—"剔除 + 权重归一化。
3. **一票否决 ≠ 隐藏分数**：分数照算照展示，判定强制 Ⅰ 级，并给出"按分数本应是几级"。

详见 `docs/01-评分口径.md`。

---

## 五·补、演示账号（密码统一 `123456`）

| 手机号 | 角色 | 能做什么 |
|---|---|---|
| 13800000001 | 平台管理员 | 标准、全部业务 |
| 13800000002 | 项目负责人 | 管理本人负责或获授权的项目、批次与项目成员；可建管段、导入、查看报告 |
| 13800000003 | 录入员 | 在获授权项目录入、暂存并提交评分 |
| 13800000004 | 只读 | 查看获授权项目的总览 / 台账 / 报告 |

> 权限按**项目范围**强制执行：平台管理员全局可见；项目负责人、录入员、只读人员需在项目成员中获授权。
> `SELF` 仅授权当前项目，`SUBTREE` 同时授权其下级项目；后端对项目、批次、管段、报告与比对接口逐项校验。
> 智能体走 `X-Service-Key` 内部令牌，不占用任何人的账号。

> **服务是会话级进程**：三个服务（18080 / 8000 / 5174）由当前会话拉起，会话结束会一起退出。
> 重新拉起用 `powershell tools\start-all.ps1`；健康检查 `	ools\check-all.ps1`（或直接看页面右上角两个状态标签）。

## 六、进度

| 阶段 | 内容 | 状态 |
|---|---|---|
| M0 | 骨架、DDL、**MySQL 8 接入**、演示数据（1 项目群 / **5 个专业子项目** / 24 根管段） | ✅ |
| M1 | 标准结构化（市政 18 项）+ 评分引擎 + 动态表单 | ✅ |
| M2 | PC 管理端核心页面（总览/项目/工作台/台账/比对/报告/录入/结果/标准/智能体） | ✅基础流程（XMind 细项仍有缺口） |
| M3 | 项目/管段报告：A4 封面、结构图表、整改建议、趋势与打印 | ✅实现；Word 导出为 HTML 兼容 `.doc`，不是 OOXML `.docx` |
| M4 | 项目批次比对及管段历史：逐细项查看值、来源和分数变化 | ✅已实现；需结合目标数据库做运行验收 |
| M6 | 智能体：引导 + 问答 + 报告 + 播报 + 历史 + **自然语言录入** | ✅ |
| M1.5 | **其余 4 类标准导入（建筑18 / 燃气18 / 污水15 / 消防15，共 84 项）** | ✅ |
| M2.1 | **登录 + 项目范围权限（JWT）+ 项目成员管理 + 项目/批次/管段 + CSV/TSV 导入** | ✅ |
| M2.2 | **标准版本治理：复制草稿、编辑、发布校验、引用锁定** | ✅ |
| M5 | 小程序现场填报、项目/批次、标准、草稿、结果和报告预览 | 🚧 页面与接口已实现；微信开发者工具/真机验收待完成 |
| M7 | 语音：服务端 TTS/ASR 已接入，失败时浏览器回退；专业术语纠错待完善 | ✅（纠错待完善） |

> 小程序使用手机号/密码登录；短信验证码、微信授权、语音对话、附件/GIS 尚未接入。
> 修改密码使用当前密码验证，并提升账号令牌版本，使旧设备重新登录。详见 [小程序说明](miniprogram/README.md)。

---

## 七、验收

```powershell
powershell -File tools\verify-m1.ps1       # 36 项：标准 / 评分内核 / 缺失值 / 否决
powershell -File tools\verify-agent.ps1    # 引导 / 报告 / 播报 / 比对 / 历史 / 自然语言录入 / 健壮性
agent\.venv\Scripts\python.exe tools\probe_dialog.py   # 40 条真实口语覆盖度（当前 40/40）
```

> 两个脚本都会真实写入演示数据（提交评分、建会话），建议在 `tools\reset-db.ps1` 之后跑。

---

## 八、已知限制

- **数据库**：已接本机 MySQL 8（库 `pipe_agent`），重启不丢；`tools\reset-db.ps1` 一键回到干净演示态；换库只改 `application.yml` 一行。
- **演示数据**：首次建库时录入员与只读账号通过项目群 `SUBTREE` 授权关联到全部演示子项目；已有数据库不会自动扩权，需由项目负责人在工作台配置成员。
- **LLM**：已接蚂蚁灵 `Ling-3.2-air`（意图分类 + 受控问答）。想换模型改 `agent/.env` 一行；排查用 `tools\check-llm.ps1`。
- **语音**：TTS/ASR 已接 `Ming-3.0-tts-0.5B` / `Ming-3.0-asr-tiny`，实测"合成→回译"准确；方言与专业术语（管段编号）仍需加纠错词表。
- **批量导入**：在“管段台账 → 批量导入”下载 CSV 模板，填好后上传 CSV/TSV；也可直接复制 Excel 单元格区域粘贴。`.xlsx` 暂不支持直接上传，请在 Excel 中另存为 UTF-8 CSV。支持表头、BOM、带引号的逗号字段；导入结果会区分成功和失败行。
- **批次比对**：从左侧“批次比对”进入后选择项目；默认比较最近两个批次，也可以调整基准批次和对比批次。项目至少要有两个批次。
- **报告导出**：左侧导航没有单独的“导出报告”项；从项目工作台进入“项目报告”，再点报告页内的“打印 / 导出 PDF”。Word 导出与图表服务端渲染待 M3.5。
- **项目管理细项**：当前项目列表仅有名称/编号搜索和基础汇总；13 项项目档案、负责人/状态/时间等筛选、等级占比交互及项目编辑尚未完整实现。
- **管段体检细项**：当前统一台账支持项目/批次/类别/状态/关键字筛选，基础属性主要是名称、类别、材质；负责人/等级筛选、各类别专属档案字段、接口取数来源切换/附件、管段批次记录与逐细项历史比对尚未完整实现。
- **移动端**：已有手机号/密码登录、首页、项目与批次选择、标准查询、现场填报、草稿箱、评分结果和项目报告预览；项目级权限控制录入与只读操作。微信开发者工具编译、页面预览和真机验收尚未完成；短信/微信授权、语音对话、附件/GIS 与自动接口取数尚未接入。
- **数值型细项**：录入选"3 级"会按档位折算代表性值（界面标注），正式版须录实测值。
- **沙箱注意**：`npm install` 需 `--ignore-scripts`；`vite dev/build` 若报 `spawn EPERM`，换普通终端。
