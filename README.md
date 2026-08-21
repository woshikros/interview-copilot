# 面试助手 Codex 插件

这是一个轻量、本地优先的招聘面试辅助插件，设计方式与本地 Job Hunter 类似：Codex 负责理解和分析，Python 脚本负责本地数据与页面，腾讯会议由电脑上已有的官方 `tmeet` 调用。

插件不会打包或安装 Codex、腾讯会议、Electron、Node.js，也不会启动云端服务器。

## 能做什么

- 保存岗位 JD，并由 Codex 生成统一的必备项和加分项。
- 管理同一岗位下的多位候选人，生成简历证据分、风险点和面试问题。
- 调用本机 `tmeet` 创建腾讯会议，请求自动云录制和文字转写。
- 提供本地候选人面板和会中问题清单。
- 同步腾讯会议智能纪要和全文转写，由 Codex 生成会后辅助评估。
- 岗位关闭30天后自动删除本地候选人资料。

## 安装

前提：Windows 10/11、Codex，以及已经安装并登录的腾讯会议官方 CLI。

1. 下载或克隆本仓库。
2. 将本仓库注册为本地插件市场：

   ```powershell
   codex plugin marketplace add "完整的仓库路径"
   ```

3. 安装插件：

   ```powershell
   codex plugin add interview-copilot@interview-copilot-local
   ```

4. 新建一个 Codex 任务，对它说：`打开面试助手`。

Codex 桌面应用自带的 Python 运行环境可以直接使用；如果通过其他 Codex 环境运行，则需要 Python 3.10 或更新版本。
如果 `tmeet` 已安装但没有加入 PATH，可将环境变量 `INTERVIEW_COPILOT_TMEET` 指向 `tmeet.exe` 或 `tmeet.cmd`。

## 日常使用

- `创建一个高级产品经理岗位，这是JD：……`
- `把这三份简历加入该岗位并进行初筛`
- `为张三创建明天下午三点的腾讯会议面试`
- `打开张三的会中问题清单`
- `同步昨天的面试转写并给出辅助评估`

本地面板默认地址：<http://127.0.0.1:8765>。

完整界面和逐步操作请查看：[图文使用说明](docs/USAGE_GUIDE.md)。

## 数据位置

所有实际招聘数据保存在当前 Windows 用户目录下的 `.interview-copilot` 文件夹，不在插件或 Git 仓库中。仓库只包含程序、测试和虚构示例。

评估结果不能作为自动淘汰依据。创建会议前应告知候选人录制、转写和AI辅助评估用途，并由招聘人员完成最终判断。

## 开发和测试

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\plugins\interview-copilot\scripts\run.ps1 doctor
python -m unittest discover -s .\plugins\interview-copilot\tests -v
```

插件使用 MIT 许可证。
