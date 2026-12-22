const api = require("../../utils/api");

Page({
  data: { segmentId: null, batchId: null, result: null, loading: true, error: "" },
  async onLoad(query) {
    const segmentId = Number(query.id);
    const batchId = Number(query.batchId);
    this.setData({ segmentId, batchId });
    try {
      const result = await api.request(
        "/api/segments/" + segmentId + "/result?batchId=" + batchId
      );
      this.setData({ result, loading: false });
    } catch (error) {
      this.setData({ loading: false, error: error.message || "结果加载失败" });
    }
  },
  openReport() {
    wx.navigateTo({
      url: "/pages/report/report?type=segment&id=" + this.data.segmentId + "&batchId=" + this.data.batchId
    });
  },
  continueFill() {
    wx.navigateTo({
      url: "/pages/fill/fill?id=" + this.data.segmentId + "&batchId=" + this.data.batchId
    });
  }
});
