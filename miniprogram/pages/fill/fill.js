const api = require("../../utils/api");

function numericValue(dataset, item) {
  const ge = dataset.ge == null || dataset.ge === "" ? null : Number(dataset.ge);
  const gt = dataset.gt == null || dataset.gt === "" ? null : Number(dataset.gt);
  const le = dataset.le == null || dataset.le === "" ? null : Number(dataset.le);
  const lt = dataset.lt == null || dataset.lt === "" ? null : Number(dataset.lt);
  let value = null;
  if (ge !== null && le !== null) value = (ge + le) / 2;
  else if (gt !== null && le !== null) value = (gt + le) / 2;
  else if (ge !== null && lt !== null) value = (ge + lt) / 2;
  else if (gt !== null && lt !== null) value = (gt + lt) / 2;
  else if (ge !== null) value = item.unit === "%" && ge >= 90 ? Math.min(100, ge + 1) : ge * 1.02;
  else if (gt !== null) value = gt * 1.02;
  else if (le !== null) value = le * 0.98;
  else if (lt !== null) value = lt * 0.98;
  return value === null ? dataset.label : Math.round(value * 1000) / 1000;
}

Page({
  data: {
    segmentId: null, code: "", form: null, dimensions: [], answers: {},
    batchId: null, itemCount: 0, answeredCount: 0, localProgress: 0,
    loading: true, saving: false, error: ""
  },
  async onLoad(query) {
    this.setData({ segmentId: Number(query.id), code: query.code || "" });
    const batchId = Number(query.batchId || getApp().globalData.batchId);
    try {
      const form = await api.request(
        "/api/segments/" + query.id + "/form" + (batchId ? "?batchId=" + batchId : "")
      );
      const answers = {};
      (form.existing || []).forEach((value) => {
        answers[value.code] = {
          value: value.display, score: value.score, source: value.source,
          missing: value.display == null
        };
      });
      (form.draftItems || []).forEach((value) => {
        answers[value.code] = {
          value: value.value, score: null, source: value.source,
          missing: Boolean(value.missing)
        };
      });
      this.form = form;
      this.setData({ form, batchId: form.batchId, answers, loading: false });
      this.refreshDimensions();
    } catch (error) {
      this.setData({ loading: false, error: error.message || "表单加载失败" });
    }
  },
  refreshDimensions() {
    const answers = this.data.answers;
    const standardDimensions = this.form && this.form.standard ? this.form.standard.dimensions : [];
    const dimensions = (standardDimensions || []).map((dimension) => ({
      ...dimension,
      items: dimension.items.map((item) => ({
        ...item,
        canUseApi: (item.sources || []).includes("API"),
        canUseManual: (item.sources || []).includes("MANUAL"),
        answerValue: answers[item.code] && answers[item.code].value != null ? answers[item.code].value : "",
        answerScore: answers[item.code] && answers[item.code].score != null ? answers[item.code].score : null,
        answerSource: (answers[item.code] && answers[item.code].source) || item.defaultSource || "MANUAL",
        answerMissing: Boolean(answers[item.code] && answers[item.code].missing),
        valuePlaceholder: item.unit ? `输入实测值（${item.unit}）` : "输入实测值",
        levels: item.levels.map((level) => ({
          ...level,
          selected: Boolean(answers[item.code] && answers[item.code].score === level.score)
            || (level.label && answers[item.code] && answers[item.code].value === level.label)
        }))
      }))
    }));
    const itemCount = dimensions.reduce((count, dimension) => count + dimension.items.length, 0);
    const answeredCount = dimensions.reduce((count, dimension) => count
      + dimension.items.filter((item) => this.hasAnswer(answers[item.code])).length, 0);
    this.setData({
      dimensions,
      itemCount,
      answeredCount,
      localProgress: itemCount ? Math.round(answeredCount * 100 / itemCount) : 0
    });
  },
  hasAnswer(answer) {
    return Boolean(answer && (answer.missing || (answer.value !== undefined && answer.value !== null && answer.value !== "")));
  },
  chooseLevel(event) {
    const dataset = event.currentTarget.dataset;
    const item = this.findItem(dataset.code);
    if (!item) return;
    const value = item.ruleType === "NUMERIC" ? numericValue(dataset, item) : dataset.label;
    const answers = { ...this.data.answers };
    answers[dataset.code] = {
      value, score: Number(dataset.score), missing: false,
      source: (answers[dataset.code] && answers[dataset.code].source) || item.defaultSource || "MANUAL"
    };
    this.setData({ answers });
    this.refreshDimensions();
  },
  setValue(event) {
    const code = event.currentTarget.dataset.code;
    const raw = event.detail.value;
    const answers = { ...this.data.answers };
    if (raw === "") delete answers[code];
    else {
      const number = Number(raw);
      answers[code] = {
        value: Number.isNaN(number) ? raw : number,
        score: null,
        missing: false,
        source: (answers[code] && answers[code].source)
          || (this.findItem(code) && this.findItem(code).defaultSource)
          || "MANUAL"
      };
    }
    this.setData({ answers });
    this.refreshDimensions();
  },
  chooseSource(event) {
    const code = event.currentTarget.dataset.code;
    const source = event.currentTarget.dataset.source;
    const answers = { ...this.data.answers };
    answers[code] = { ...(answers[code] || {}), source };
    this.setData({ answers });
    this.refreshDimensions();
  },
  markMissing(event) {
    const code = event.currentTarget.dataset.code;
    const item = this.findItem(code);
    const answers = { ...this.data.answers };
    answers[code] = {
      value: null,
      score: null,
      missing: true,
      source: (answers[code] && answers[code].source) || (item && item.defaultSource) || "MANUAL"
    };
    this.setData({ answers });
    this.refreshDimensions();
  },
  findItem(code) {
    const dimensions = this.form && this.form.standard ? this.form.standard.dimensions : [];
    for (const dimension of dimensions || []) {
      const item = dimension.items.find((candidate) => candidate.code === code);
      if (item) return item;
    }
    return null;
  },
  payload() {
    return Object.keys(this.data.answers).filter((code) => this.hasAnswer(this.data.answers[code])).map((code) => ({
      code,
      source: this.data.answers[code].source || "MANUAL",
      value: this.data.answers[code].value,
      missing: Boolean(this.data.answers[code].missing)
    }));
  },
  async saveDraft() {
    this.setData({ saving: true, error: "" });
    try {
      await api.request(
        "/api/segments/" + this.data.segmentId + "/draft?batchId=" + this.data.batchId,
        "POST",
        { items: this.payload() }
      );
      wx.showToast({ title: "草稿已保存", icon: "success" });
    } catch (error) {
      this.setData({ error: error.message || "草稿保存失败" });
    } finally {
      this.setData({ saving: false });
    }
  },
  async submit() {
    const unanswered = this.data.itemCount - this.data.answeredCount;
    if (unanswered > 0) {
      const decision = await wx.showModal({
        title: "仍有细项未填写",
        content: `还有 ${unanswered} 项未填写。提交后这些项目将按缺失值规则处理，仍要继续吗？`,
        confirmText: "继续提交",
        cancelText: "返回补填"
      });
      if (!decision.confirm) return;
    }
    this.setData({ saving: true, error: "" });
    try {
      const result = await api.request(
        "/api/segments/" + this.data.segmentId + "/submit?batchId=" + this.data.batchId,
        "POST",
        { items: this.payload() }
      );
      wx.setStorageSync("wcp.lastResult", result);
      wx.redirectTo({
        url: "/pages/result/result?id=" + this.data.segmentId + "&batchId=" + this.data.batchId
      });
    } catch (error) {
      this.setData({ error: error.message || "提交评分失败" });
    } finally {
      this.setData({ saving: false });
    }
  }
});
