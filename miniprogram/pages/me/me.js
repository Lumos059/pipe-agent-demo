const api = require("../../utils/api");

Page({
  data: {
    user: {},
    project: null,
    stats: null,
    loading: true,
    error: "",
    showPasswordForm: false,
    currentPassword: "",
    newPassword: "",
    confirmPassword: "",
    passwordBusy: false
  },

  onShow() {
    this.loadProfile();
  },

  async loadProfile() {
    this.setData({ loading: true, error: "" });
    try {
      const user = wx.getStorageSync("wcp.user");
      if (!user || !wx.getStorageSync("wcp.token")) {
        wx.reLaunch({ url: "/pages/login/login" });
        return;
      }
      const profile = await api.request("/api/auth/me");
      const projects = await api.request("/api/projects");
      const selectedId = wx.getStorageSync("wcp.projectId");
      const project = (projects || []).find(item => String(item.id) === String(selectedId))
        || (projects || []).find(item => item.segmentCount > 0)
        || (projects || [])[0]
        || null;
      let stats = null;
      if (project) {
        let workbench = await api.request(`/api/projects/${project.id}/workbench`);
        const batches = workbench.batches || [];
        const selectedBatchId = wx.getStorageSync("wcp.batchId");
        const selectedBatch = (batches || []).find(item => String(item.id) === String(selectedBatchId))
          || batches.find(item => item.id === workbench.currentBatchId)
          || batches[0]
          || null;
        if (selectedBatch) {
          workbench = await api.request(
            `/api/projects/${project.id}/workbench?batchId=${selectedBatch.id}`
          );
        }
        stats = {
          segmentCount: (workbench.kpi && workbench.kpi.segments) || 0,
          evaluatedCount: (workbench.kpi && workbench.kpi.submitted) || 0,
          batchCount: batches.length
        };
        getApp().globalData.projectId = project.id;
        getApp().globalData.batchId = selectedBatch ? selectedBatch.id : null;
        wx.setStorageSync("wcp.projectId", project.id);
        if (selectedBatch) wx.setStorageSync("wcp.batchId", selectedBatch.id);
      }
      const currentUser = { ...user, ...(profile || {}) };
      this.setData({
        user: currentUser,
        avatarText: (currentUser.name || "用").slice(0, 1),
        phoneDisplay: this.maskPhone(currentUser.phone),
        project,
        stats,
        loading: false
      });
    } catch (error) {
      this.setData({ loading: false, error: error.message || "个人信息加载失败" });
    }
  },

  maskPhone(phone) {
    if (!phone || phone.length < 7) return phone || "";
    return phone.slice(0, 3) + "****" + phone.slice(-4);
  },

  togglePasswordForm() {
    this.setData({
      showPasswordForm: !this.data.showPasswordForm,
      currentPassword: "",
      newPassword: "",
      confirmPassword: ""
    });
  },

  onPasswordInput(event) {
    const field = event.currentTarget.dataset.field;
    this.setData({ [field]: event.detail.value });
  },

  async changePassword() {
    const { currentPassword, newPassword, confirmPassword } = this.data;
    if (!currentPassword || !newPassword) {
      wx.showToast({ title: "请填写当前密码和新密码", icon: "none" });
      return;
    }
    if (newPassword.length < 8 || !/[A-Za-z]/.test(newPassword) || !/[0-9]/.test(newPassword)) {
      wx.showToast({ title: "新密码至少8位，且包含字母和数字", icon: "none" });
      return;
    }
    if (newPassword !== confirmPassword) {
      wx.showToast({ title: "两次输入的新密码不一致", icon: "none" });
      return;
    }
    this.setData({ passwordBusy: true });
    try {
      await api.request("/api/auth/password", "PUT", { currentPassword, newPassword });
      wx.showToast({ title: "密码已修改，请重新登录", icon: "none" });
      setTimeout(() => api.logout(), 700);
    } catch (error) {
      this.setData({ passwordBusy: false });
      wx.showToast({ title: error.message || "密码修改失败", icon: "none" });
    }
  },

  openAssistant() {
    wx.showToast({ title: "小程序语音助手尚未接入，请在PC端使用智能体", icon: "none", duration: 2500 });
  },

  logout() {
    wx.showModal({
      title: "退出登录",
      content: "确认退出当前账号？",
      success: result => {
        if (result.confirm) {
          api.logout();
          wx.reLaunch({ url: "/pages/login/login" });
        }
      }
    });
  }
});
