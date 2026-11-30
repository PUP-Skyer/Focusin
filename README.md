# 聚光 FocusIn · 消息智能体聚合平台

> 聚合消息，聚焦要事。**不是让你看更多消息，而是让你少看消息。**

聚光 FocusIn 是一款面向学生与职场人的本地优先消息工作台：把授权后的课程群、项目群、邮件与日程汇到一个入口，由「小聚」智能体区分重点、整理依据并推进下一步。

## 立即体验

- **在线体验站：** https://focusin-demo-cchle9fsiu4.qoder.zone
- **产品展示页：** https://focusin-showcase-cchle9fsiu4.qoder.zone
- **5 分钟完整产品演示：** https://focusin-showcase-cchle9fsiu4.qoder.zone/assets/focusin-douyin-web.mp4
- **Windows 桌面版 v0.1.0（ZIP）：** https://desktop-08bep5g.uua2a.com/s/focusin-desktop-download/FocusIn-0.1.0-windows-x64.zip

匿名访客可以直接浏览明确标注的示例数据，无需配置模型或真实账号。真实渠道与模型凭据由每位用户自行填写。

## 它适合谁

- 同时使用多个课程群、项目群和邮箱，容易错过重要消息的人；
- 希望先看今日重点，再决定处理顺序的人；
- 需要把聊天中的待办、会议和资料快速整理成日程或清单的人；
- 在意本地数据、授权范围与操作确认边界的用户。

## 核心能力

### 1. 消息聚合与智能分诊

- 飞书 OpenAPI 与邮箱 IMAP 真实接入；
- 待办、日程、通知、重要、闲聊五类分诊；
- 关键词、@我、@所有人和重要消息优先呈现；
- 消息详情保留原文依据，并支持回到原平台继续查看。

### 2. 小聚新对话 Agent

- 支持用户自行配置 OpenAI 兼容模型；
- 可选择模型与思考强度；
- 结合消息、日程、知识库和本地工作区回答问题；
- 支持每日简报、资料整理、日程汇总等工具调用；
- 无模型密钥时仍可使用本地规则模式完成基础演示。

### 3. 工作台与自动化

- 可视化工作流搭建；
- 数字员工、Skills 与插件入口；
- 消息处理、资料整理和任务推进可编排为可编辑流程；
- 关键写入与外发动作仍需用户确认。

### 4. 日程、知识与本地工作区

- 同一天日程集中展示，待确认事项可折叠；
- 日程保留原文依据，确认前不会自动写入；
- 知识库可只读访问用户选择的本地目录；
- 本地工作区默认只读，写入需要逐次授权。

## 3 分钟体验路线

1. 打开[在线体验站](https://focusin-demo-cchle9fsiu4.qoder.zone)，查看「今日聚光」。
2. 点击一条示例消息，查看自动分类、详情与原文依据。
3. 进入「新对话」，输入“今天我要先处理什么”。
4. 查看小聚返回的今日重点与下一步建议。
5. 如需真实数据，再填写自己的模型或飞书应用配置，并手动选择要同步的群聊。

> 未勾选的群聊不会请求、拉取或存储。演示站不会向匿名访客展示真实用户消息。

## 界面预览

| 今日重点 | 消息分诊 | 新对话执行 |
| --- | --- | --- |
| ![今日聚光](web/showcase/assets/overview-focus.webp) | ![重点消息](web/showcase/assets/message-triage.webp) | ![每日简报结果](web/showcase/assets/chat-workflow-result.png) |

完整产品展示与桌面端下载请访问[产品展示页](https://focusin-showcase-cchle9fsiu4.qoder.zone)。

## 用 Qoder 开发与部署

本作品的开发、联调、测试与部署由 Qoder 协作完成，主要用于：

- 需求拆解与核心页面实现；
- 前后端接口联调与真实渠道排错；
- 根据真实反馈迭代导航、消息详情、日历、新对话和工作台；
- 补齐邮件链接与附件展示，并通过真实订阅邮件回归验证；
- 实现群聊 allowlist、本机凭据保存、匿名示例数据与外发草稿等边界；
- 构建 Windows 桌面端，并通过 Qoder Sites 发布展示页和公开体验站。

![Qoder 开发过程](web/showcase/assets/qoder-development.png)

## 隐私与安全边界

- **群聊手动选择：** 只同步用户明确勾选的会话，未选择的不请求、不拉取、不存储。
- **用户自行授权：** 不索取或代填平台密码；飞书 App ID / App Secret 由用户在自己的账号下填写。
- **本机优先：** 凭据与业务数据保存在用户本机，公开部署不包含本地数据库或私人消息。
- **外发仅草稿：** 邮件和消息先生成草稿，发送由用户显式完成。
- **工作区默认只读：** 写入需要逐次确认。
- **匿名隔离：** 公网匿名访客只能查看明确标注的示例数据。

## 功能边界与版本说明

- **已接入：** 飞书 OpenAPI、邮箱 IMAP、用户自行配置的 OpenAI 兼容模型。
- **规划中：** 微信、QQ、钉钉等渠道，不作为当前已完成能力宣传。
- **外部群限制：** 飞书外部群成员接口存在分页与范围限制，无法保证所有成员昵称自动解析。
- **桌面版：** 当前 `v0.1.0` 为早期版本，不包含网页版最新的渠道凭据与工作台改动；完整体验请优先使用网页版。
- **桌面版使用：** 下载 ZIP 后解压，双击 `FocusIn-0.1.0-windows-x64.exe` 运行。
- **ZIP 校验：** SHA256 `60d1b2167bb04fadcf52aca19725978bf9e2312c8e456cc8a85f34344ea1afd3`。
- **EXE 校验：** SHA256 `574fdda2f6e5e39255d83336708cff2ae440297a1eb53f3771420b4fa8d59ad1`。

## 本地运行

```bash
# 后端（Python 3.10+）
cd backend
uv venv .venv && uv pip install -r requirements.txt
.venv/Scripts/python -m uvicorn app:app --host 127.0.0.1 --port 8765

# 前端（Node 18+）
cd web
pnpm install
pnpm run dev
```

Windows 下也可以直接双击 `start.bat`，浏览器打开 `http://localhost:5180`。

## 技术栈

- **前端：** Vue 3、Vite
- **后端：** FastAPI、SQLite、SSE
- **智能体：** OpenAI 兼容模型、工具注册表、审批门、审计记录
- **桌面端：** Windows 单文件打包、WebView2
- **部署：** Qoder Sites

## License

GPL-3.0
