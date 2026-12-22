const api = require("../../utils/api");

Page({
  data: { type: "project", report: null, loading: true, error: "" },
  async onLoad(query) {
    const type = query.type || "project";
    this.setData({ type });
    const path = type === "segment"
      ? "/api/reports/segment/" + query.id + "?batchId=" + query.batchId
      : "/api/reports/project?projectId=" + query.projectId + "&batchId=" + query.batchId;
    try {
      const report = await api.request(path);
      this.setData({ report, loading: false });
    } catch (error) {
      this.setData({ loading: false, error: error.message || "报告加载失败" });
    }
  },
  goBack() { wx.navigateBack(); }
});
