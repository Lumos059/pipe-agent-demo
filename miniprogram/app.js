// 小程序端入口：与 PC 端共用同一套 Java 接口，不重复实现任何评分逻辑
App({
  globalData: {
    baseUrl: "http://127.0.0.1:18080",
    agentUrl: "http://127.0.0.1:8000",
    projectId: null,
    batchId: null,
    user: null
  },
  onLaunch() {
    let extConfig = {};
    try {
      extConfig = wx.getExtConfigSync() || {};
    } catch (error) {
      console.warn("读取小程序扩展配置失败", error);
    }
    const configuredUrl = extConfig.apiBaseUrl || wx.getStorageSync("wcp.apiBaseUrl");
    if (configuredUrl) {
      this.globalData.baseUrl = String(configuredUrl).replace(/\/+$/, "");
    }
    this.globalData.projectId = wx.getStorageSync("wcp.projectId") || null;
    this.globalData.batchId = wx.getStorageSync("wcp.batchId") || null;
    this.globalData.user = wx.getStorageSync("wcp.user") || null;
  }
});