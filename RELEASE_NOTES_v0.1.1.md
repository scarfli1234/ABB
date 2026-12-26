# ABB v0.1.1

补齐演示集与仓库稳定性的小版本更新（相对 v0.1.0）。

## 新增
- 正常演示 · 电脑工具台：标签页 + 指标组件 + 自研页
  - 电脑状态：CPU / 内存 / 磁盘 / 运行时间（`GET /api/self/status`）
  - 清理内存：`POST /api/pc/clean_mem`（仅管理员，Windows 用 EmptyWorkingSet）
  - 查看文件：`GET /api/pc/files`（仅管理员，浏览本机目录）
- 离谱演示 · 对话小镇：每个对话是一个 NPC，走到旁边按 E 才能继续对话；新通知由专门的 NPC 主动走过来激活对话

## 修复与改进
- 手机暗色模式下页面卡片对比度修复
- GitHub Pages 展示页：完整演示集链接改为 GitHub 上可渲染的版本
- 新增 README 英文一句话简介、GitHub Pages 入口与传播素材

## 本机实测配置
- Windows 11 / RTX 3090 / 本地模型 qwen4-35b-a3b
- 端口 8913，局域网可登

详见 README 与 docs/showcase。
