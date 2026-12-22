const api = require("../../utils/api");

Page({
  data: { categories: [], categoryIndex: 0, category: "", versions: [], versionId: null, detail: null, loading: true, error: "" },
  async onShow() {
    if (this.data.categories.length) return;
    await this.load();
  },
  async load() {
    this.setData({ loading: true, error: "" });
    try {
      const versions = await api.request("/api/standards/categories");
      const categoryMap = new Map();
      versions.forEach((version) => {
        if (!categoryMap.has(version.category)) {
          categoryMap.set(version.category, { code: version.category, name: version.categoryName });
        }
      });
      const categories = [...categoryMap.values()];
      const category = categories.length ? categories[0].code : "";
      this.setData({ categories, category, loading: false });
      if (category) await this.loadVersions(category);
    } catch (error) {
      this.setData({ loading: false, error: error.message || "标准列表加载失败" });
    }
  },
  async loadVersions(category) {
    this.setData({ category, versions: [], detail: null, error: "" });
    try {
      const versions = await api.request("/api/standards/" + category + "/versions");
      const enabled = versions.find((version) => version.status === "ENABLED");
      const versionId = (enabled && enabled.id) || (versions[0] && versions[0].id) || null;
      this.setData({ versions: versions || [], versionId });
      if (versionId) await this.loadDetail(versionId);
    } catch (error) {
      this.setData({ error: error.message || "标准版本加载失败" });
    }
  },
  onCategoryChange(event) {
    const categoryIndex = Number(event.detail.value);
    const category = this.data.categories[categoryIndex] && this.data.categories[categoryIndex].code;
    this.setData({ categoryIndex });
    if (category) this.loadVersions(category);
  },
  onVersionChange(event) {
    const versionId = Number(event.currentTarget.dataset.id);
    this.setData({ versionId });
    this.loadDetail(versionId);
  },
  async loadDetail(versionId) {
    try {
      const detail = await api.request("/api/standards/versions/" + versionId);
      this.setData({
        detail: {
          ...detail,
          dimensions: detail.dimensions || [],
          vetoClauses: detail.vetoClauses || [],
          thresholds: detail.thresholds || {}
        },
        versionId
      });
    } catch (error) {
      this.setData({ error: error.message || "标准明细加载失败" });
    }
  }
});
