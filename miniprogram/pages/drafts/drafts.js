const api = require("../../utils/api");

Page({
  data: { projectId: null, drafts: [], loading: true, error: "" },
  onLoad(query) {
    const projectId = Number(query.projectId || getApp().globalData.projectId);
    this.setData({ projectId });
    this.load();
  },
  async load() {
    this.setData({ loading: true, error: "" });
    try {
      const drafts = (await api.request("/api/drafts?projectId=" + this.data.projectId))
        .map((draft) => ({ ...draft, key: draft.segmentId + "-" + draft.batchId }));
      this.setData({ drafts, loading: false });
    } catch (error) {
      this.setData({ loading: false, error: error.message || "草稿加载失败" });
    }
  },
  resume(event) {
    const draft = event.currentTarget.dataset.draft;
    wx.navigateTo({
      url: "/pages/fill/fill?id=" + draft.segmentId + "&code=" + encodeURIComponent(draft.code)
        + "&batchId=" + draft.batchId
    });
  },
  async remove(event) {
    const draft = event.currentTarget.dataset.draft;
    const result = await wx.showModal({ title: "删除草稿", content: "删除后不能恢复，确定继续吗？" });
    if (!result.confirm) return;
    try {
      await api.request("/api/segments/" + draft.segmentId + "/draft?batchId=" + draft.batchId, "DELETE");
      await this.load();
    } catch (error) {
      this.setData({ error: error.message || "草稿删除失败" });
    }
  }
});
