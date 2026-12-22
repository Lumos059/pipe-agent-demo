const api = require("../../utils/api");

Page({
  data: { phone: "", password: "", saving: false, error: "" },
  onShow() {
    if (wx.getStorageSync("wcp.token")) {
      wx.switchTab({ url: "/pages/index/index" });
    }
  },
  onPhone(e) { this.setData({ phone: e.detail.value }); },
  onPassword(e) { this.setData({ password: e.detail.value }); },
  async submit() {
    if (!this.data.phone.trim() || !this.data.password) {
      this.setData({ error: "请输入手机号和密码" });
      return;
    }
    this.setData({ saving: true, error: "" });
    try {
      const result = await api.login(this.data.phone.trim(), this.data.password);
      if (!result || !result.token || !result.user) {
        throw new Error("登录响应无效，请联系管理员");
      }
      wx.setStorageSync("wcp.token", result.token);
      wx.setStorageSync("wcp.user", result.user);
      getApp().globalData.user = result.user;
      wx.switchTab({ url: "/pages/index/index" });
    } catch (error) {
      this.setData({ error: error.message || "登录失败" });
    } finally {
      this.setData({ saving: false });
    }
  }
});
