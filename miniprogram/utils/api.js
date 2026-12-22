// 统一请求封装：小程序端只调 Java，不直连智能体之外的服务
const app = getApp();

function request(path, method = "GET", data = null, options = {}) {
  return new Promise((resolve, reject) => {
    const header = { "content-type": "application/json" };
    const token = wx.getStorageSync("wcp.token");
    if (options.auth !== false && token) header.Authorization = "Bearer " + token;
    wx.request({
      url: app.globalData.baseUrl + path,
      method,
      data,
      header,
      success: (res) => {
        if (res.statusCode === 401 && options.auth !== false) {
          wx.removeStorageSync("wcp.token");
          wx.removeStorageSync("wcp.user");
          wx.reLaunch({ url: "/pages/login/login" });
          reject(new Error("登录已过期，请重新登录"));
          return;
        }
        if (res.statusCode < 400) {
          resolve(res.data);
          return;
        }
        const message = res.data && (res.data.message || res.data.detail || res.data.error);
        reject(new Error(message || "请求失败（" + res.statusCode + "）"));
      },
      fail: (error) => reject(new Error(error.errMsg || "网络请求失败"))
    });
  });
}

module.exports = {
  request,
  login: (phone, password) => request("/api/auth/login", "POST", { phone, password }, { auth: false }),
  logout: () => {
    wx.removeStorageSync("wcp.token");
    wx.removeStorageSync("wcp.user");
    wx.reLaunch({ url: "/pages/login/login" });
  }
};