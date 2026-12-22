const api = require("../../utils/api");

Page({
  data: {
    projects: [], projectIndex: 0, projectId: null, projectName: "", workbench: null, batchIndex: 0,
    canInput: false, loading: true, error: ""
  },
  onShow() { this.load(); },
  async load(projectId) {
    this.setData({ loading: true, error: "" });
    try {
      const projects = await api.request("/api/projects");
      const defaultProject = projects.find((item) => item.segmentCount > 0) || projects[0];
      const selectedId = projectId || getApp().globalData.projectId || (defaultProject && defaultProject.id);
      let projectIndex = projects.findIndex((project) => project.id === Number(selectedId));
      if (projectIndex < 0) {
        projectIndex = Math.max(0, projects.findIndex((item) => item.segmentCount > 0));
      }
      const project = projects[projectIndex];
      if (!project) {
        this.setData({
          projects, projectName: "", workbench: null, canInput: false,
          loading: false, error: "当前账号没有可访问的项目"
        });
        return;
      }
      let workbench = await api.request("/api/projects/" + project.id + "/workbench");
      const rememberedBatch = getApp().globalData.batchId;
      const batches = workbench.batches || [];
      let batchIndex = batches.findIndex((batch) => batch.id === Number(rememberedBatch));
      if (batchIndex < 0) batchIndex = 0;
      const batch = batches[batchIndex];
      if (batch) workbench = await api.request("/api/projects/" + project.id + "/workbench?batchId=" + batch.id);
      const canInput = ["ADMIN", "LEADER", "INPUT"].includes(workbench.projectRole);
      getApp().globalData.projectId = project.id;
      getApp().globalData.batchId = batch ? batch.id : null;
      wx.setStorageSync("wcp.projectId", project.id);
      if (batch) wx.setStorageSync("wcp.batchId", batch.id);
      this.setData({
        projects, projectIndex, projectId: project.id, projectName: project.name, workbench, batchIndex,
        canInput, loading: false
      });
    } catch (error) {
      this.setData({ loading: false, error: error.message || "项目工作台加载失败" });
    }
  },
  onProjectChange(event) {
    const project = this.data.projects[Number(event.detail.value)];
    if (project) this.load(project.id);
  },
  onBatchChange(event) {
    const batch = this.data.workbench.batches[Number(event.detail.value)];
    if (!batch) return;
    getApp().globalData.batchId = batch.id;
    wx.setStorageSync("wcp.batchId", batch.id);
    this.load(this.data.projectId);
  },
  openFill(event) {
    const segment = event.currentTarget.dataset.segment;
    if (!this.data.canInput) {
      if (segment.status === "SUBMITTED") {
        wx.navigateTo({
          url: "/pages/result/result?id=" + segment.id + "&batchId=" + this.data.workbench.currentBatchId
        });
      } else {
        wx.showToast({ title: "当前账号只有查看权限", icon: "none" });
      }
      return;
    }
    const currentBatchId = this.data.workbench && this.data.workbench.currentBatchId;
    if (!currentBatchId) {
      wx.showToast({ title: "项目尚无体检批次", icon: "none" });
      return;
    }
    wx.navigateTo({
      url: "/pages/fill/fill?id=" + segment.id + "&code=" + encodeURIComponent(segment.code)
        + "&batchId=" + currentBatchId
    });
  },
  openReport() {
    const currentBatchId = this.data.workbench && this.data.workbench.currentBatchId;
    if (!currentBatchId) {
      wx.showToast({ title: "项目尚无体检批次", icon: "none" });
      return;
    }
    wx.navigateTo({
      url: "/pages/report/report?type=project&projectId=" + this.data.projectId
        + "&batchId=" + currentBatchId
    });
  }
});
