const api = require("../../utils/api");

Page({
  data: {
    projects: [], projectIndex: 0, projectId: null, projectName: "",
    batches: [], batchIndex: 0, batchId: null, segments: [],
    currentBatchNo: "", canInput: false, submitted: 0, draftCount: null,
    draftError: "", loading: true, error: ""
  },
  onShow() { this.load(); },
  async load() {
    this.setData({ loading: true, error: "" });
    try {
      const projects = await api.request("/api/projects");
      if (!projects.length) {
        this.setData({ projects: [], segments: [], loading: false, error: "当前账号没有可访问的项目" });
        return;
      }
      const app = getApp();
      const storedProject = app.globalData.projectId;
      let projectIndex = projects.findIndex((project) => project.id === Number(storedProject));
      if (projectIndex < 0) projectIndex = Math.max(0, projects.findIndex((project) => project.segmentCount > 0));
      const project = projects[projectIndex];
      const batches = await api.request("/api/projects/" + project.id + "/batches");
      const storedBatch = app.globalData.batchId;
      let batchIndex = batches.findIndex((batch) => batch.id === Number(storedBatch));
      if (batchIndex < 0) batchIndex = 0;
      const batch = batches[batchIndex];
      const segments = batch
        ? await api.request("/api/segments?batchId=" + batch.id)
        : [];
      const workbench = await api.request(
        "/api/projects/" + project.id + "/workbench" + (batch ? "?batchId=" + batch.id : "")
      );
      const canInput = ["ADMIN", "LEADER", "INPUT"].includes(workbench.projectRole);
      app.globalData.projectId = project.id;
      app.globalData.batchId = batch ? batch.id : null;
      wx.setStorageSync("wcp.projectId", project.id);
      if (batch) wx.setStorageSync("wcp.batchId", batch.id);
      const submitted = segments.filter((segment) => segment.status === "SUBMITTED").length;
      let draftCount = null;
      let draftError = "";
      if (canInput) {
        try {
          const drafts = await api.request("/api/drafts?projectId=" + project.id);
          draftCount = drafts.length;
        } catch (error) {
          draftError = error.message || "草稿暂不可用";
        }
      }
      this.setData({
        projects, projectIndex, projectId: project.id, projectName: project.name,
        batches, batchIndex, batchId: batch ? batch.id : null,
        currentBatchNo: batch ? batch.batchNo : "",
        canInput, segments, submitted, draftCount, draftError, loading: false
      });
    } catch (error) {
      this.setData({ loading: false, error: error.message || "加载项目失败" });
    }
  },
  async onProjectChange(event) {
    const projectIndex = Number(event.detail.value);
    const project = this.data.projects[projectIndex];
    if (!project) return;
    getApp().globalData.projectId = project.id;
    wx.setStorageSync("wcp.projectId", project.id);
    getApp().globalData.batchId = null;
    await this.load();
  },
  async onBatchChange(event) {
    const batchIndex = Number(event.detail.value);
    const batch = this.data.batches[batchIndex];
    if (!batch) return;
    getApp().globalData.batchId = batch.id;
    wx.setStorageSync("wcp.batchId", batch.id);
    await this.load();
  },
  openFill(event) {
    const segment = event.currentTarget.dataset.segment;
    if (!this.data.canInput) {
      if (segment.status === "SUBMITTED") {
        wx.navigateTo({
          url: "/pages/result/result?id=" + segment.id + "&batchId=" + this.data.batchId
        });
      } else {
        wx.showToast({ title: "当前账号只有查看权限", icon: "none" });
      }
      return;
    }
    if (!this.data.batchId) {
      wx.showToast({ title: "当前项目还没有体检批次", icon: "none" });
      return;
    }
    wx.navigateTo({
      url: "/pages/fill/fill?id=" + segment.id + "&code=" + encodeURIComponent(segment.code)
        + "&batchId=" + this.data.batchId
    });
  },
  goProjects() { wx.switchTab({ url: "/pages/projects/projects" }); },
  goStandards() { wx.switchTab({ url: "/pages/standards/standards" }); },
  goDrafts() { wx.navigateTo({ url: "/pages/drafts/drafts?projectId=" + this.data.projectId }); },
  goReport() {
    if (!this.data.batchId) return wx.showToast({ title: "当前项目还没有体检批次", icon: "none" });
    wx.navigateTo({
      url: "/pages/report/report?type=project&projectId=" + this.data.projectId + "&batchId=" + this.data.batchId
    });
  }
});
