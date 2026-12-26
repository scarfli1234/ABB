# ABB v0.1.0

首个可下载发布版：**一个能听你说、能改自己的 Agent**。

## 这个版本有什么

- **一句话改自己**：酒馆 / 商业视频平台（登录注册 + 会员扫码支付）/ 赛博朋克霓虹风 三组真实演示（截图在 `docs/showcase/images/`）
- **自我修复**：`selfcheck` 体检 + `self.heal` 按层自愈（服务/模块/界面/插件/记忆）+ `/rescue` 恢复控制台 + 外部看门狗
- **改自己更方便**：`files.edit` 批量 edits、`page.app_patch` 整页小块补丁、`ask.user` 向用户提问的选项小框、`choices` 快捷选项
- **安全边界**：风险只升不降、写前快照、语义护栏（可改不可降级）、越线改动红警示 + 双备份
- **零依赖**：Python 标准库 + 单文件前端；本地模型（Qwen4-35B-A3B @ RTX 3090）即可跑，不要云端 API

## 怎么用

```bat
deploy.bat
```

或：

```bat
python -m venv .venv
.venv\Scripts\python -m aoa.server
```

浏览器打开 `http://127.0.0.1:8913`，首次进配置向导（账号密码 → 模型接口 → 实例名）。

## 本机实测配置

Windows 11 Pro (Build 26300) · Intel Core i9-10900K · NVIDIA RTX 3090 · 128 GB RAM · 本地 llama.cpp Qwen4-35B-A3B（131K 上下文）

## 文件

- 源码 zip：`abb-0.1.0.zip`（纯源码，不含运行数据/本地配置）
- 许可：MIT
