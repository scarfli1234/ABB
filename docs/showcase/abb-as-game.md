# 离谱演示：把界面变成一个「对话小镇」游戏

> 这条属于「离谱但好用」的那类：**每个对话 = 一个 NPC，走到 NPC 旁边按 E 才能继续那条对话**；
> 通知做成**专门的 NPC**，有新通知时它主动走到你身边开启对话。

## 玩法

- 打开 `/grpapp/game`（或全屏接管它）：夜色草原上的小镇，地图上站着一个个 NPC
- **每个 NPC 对应一条真实对话**（`/api/chats` 里的聊天，标题就是 NPC 名字）
- 走到 NPC 旁边按 **E** → 弹出对话面板，读历史（`/api/history`）、发消息（`/api/chat` 流式），回复直接写进那条对话
- **通知使者**（📯）站在右上角：`/api/notices` 里一出现未读，它就会走到你身边（光环变金），按 E 看通知、点「知道了」标记已读
- 右下「↩ 回主界面」传送门：走进去按 E 回到原来的 ABB 界面
- 键盘：`WASD` / 方向键移动，`E` 交互，`Esc` 离开对话

## 截图

![对话小镇](images/demo-game-1-town.png)

每个发光圆球是一个 NPC（= 一条对话），头顶名字是对话标题，走近会亮环并提示「E 和「xxx」说话」。

![和 NPC 对话](images/demo-game-2-npc-dialog.png)

按 E 之后弹出的对话面板：顶部是 NPC 名 + 头像 + 消息数，中间是这条对话的历史，底部输入框直接发消息（走真实 `/api/chat`）。

![通知使者走到你身边](images/demo-game-3-notice-npc.png)

有新通知时，通知使者会从地图右上走到你身边，头顶提示「通知使者（有未读）」。

![通知内容](images/demo-game-4-notice-dialog.png)

按 E 看通知，点「知道了」就标记已读（同时使者回到待命）。

## 怎么做到的

- 一个自研整页 `assets/grpapps/game.html`（Canvas 2D 渲染 + 键盘输入 + SSE 解析 `/api/chat`）
- 数据全部走现有接口：`/api/chats`（NPC 名单）、`/api/history`（NPC 对话历史）、`/api/chat`（发消息）、`/api/notices`（通知使者）
- 页面内暴露 `window.__game` 便于调试（player / NPC / interact / openDlg）
- 想退出：`page.fullscreen_off`，或直接访问 `/`

## 说明

- 没有新增后端接口，纯前端把「对话」映射成「NPC」，所以换一个账号数据就跟着变
- 通知没有新接口依赖：轮询 `/api/notices`，有未读就触发使者出巡
