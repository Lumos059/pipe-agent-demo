# PC 管理端（Vue 3 + Vite）

**状态：M2 已完成 7 个页面**，直接对接 Java 的 `/api/**`，不含任何评分逻辑（分数只由后端算）。

## 运行

```bash
# 开发（热更新，端口 5173，代理 /api→18080、/agent→8000）
npm install --ignore-scripts     # 注意 --ignore-scripts：esbuild 的 postinstall 在受限环境会 spawn EPERM
npm run dev

# 构建 + 预览（端口 5174，由 tools/serve-admin.py 托管并代理）
npx vite build
python ../tools/serve-admin.py 5174
```

## 结构约定

| 目录 | 放什么 |
|---|---|
| `src/api/client.js` | **唯一**的接口层；页面里不出现 fetch；四级判定常量也在这里 |
| `src/composables/` | 跨页面共享状态（如 `useBatch` 当前项目/批次） |
| `src/components/` | 纯展示组件：LevelTag / StatCard / ScoreRing / DimBar |
| `src/views/` | 路由页面，一个页面一个文件，含自己的 scoped 样式 |
| `src/styles/main.css` | 设计系统：色板变量、卡片、表格、按钮、标签 |

## 页面清单

| 路由 | 页面 | 说明 |
|---|---|---|
| `/` | Overview | KPI + 等级分布 + 待录入 + 分类进度 |
| `/ledger` | Ledger | 台账筛选 + 列表 + 录入/结果入口 |
| `/river-3d` | River3D | 交互式三维河道点云示意（模拟数据） |
| `/segments/:id/fill` | SegmentFill | 标准驱动的动态表单，档位按钮 + 实测值 |
| `/segments/:id/result` | SegmentResult | 得分环、维度分、否决说明、细项明细 |
| `/standards` | Standards | 五类标准入口 |
| `/standards/:id` | StandardDetail | 四级阈值、否决条款、判定线与依据 |
| `/chat` | Chat | 智能体对话 + 任务卡 + 语音 |

## 约定

- 颜色只用 CSS 变量（`--c-brand` 等），不要在组件里写死十六进制，否则改主题要翻全库。
- 四级判定配色必须与标准文本一致：**Ⅳ 蓝 / Ⅲ 黄 / Ⅱ 橙 / Ⅰ 红**（`api/client.js` 的 `LEVELS` 是唯一来源）。
- 所有分数、判定都从接口拿，前端**不做任何二次计算**——避免"页面一个数、报告另一个数"。
- 表格列宽用 `style="width: xxx"` 固定关键列，长文本列自适应，保证五类台账切换时不跳版。
