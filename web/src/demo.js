const STORAGE_KEY = 'focusin-sites-demo-v1'
const clone = (value) => JSON.parse(JSON.stringify(value))
const pad = (value) => String(value).padStart(2, '0')
const localDate = (date = new Date()) => `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
const localTime = (date = new Date()) => `${localDate(date)} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
const at = (dayOffset, hour, minute = 0) => {
  const date = new Date()
  date.setDate(date.getDate() + dayOffset)
  date.setHours(hour, minute, 0, 0)
  return localTime(date)
}
const uid = (prefix) => `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`

const CHANNELS = [
  { key: 'wechat', name: '微信', type: 'wechat' },
  { key: 'qq', name: 'QQ', type: 'qq' },
  { key: 'feishu', name: '飞书', type: 'feishu' },
  { key: 'email', name: 'QQ邮箱', type: 'email' },
  { key: 'dingtalk', name: '钉钉', type: 'dingtalk' }
]
const GROUPS = { todo: '待办', schedule: '日程', notice: '通知', important: '重要', chatter: '闲聊' }
const EMAIL_ACCOUNTS = [
  { account_key: 'demo-qq-mail', provider_key: 'qq', provider: 'QQ邮箱', short_label: '演示 QQ 邮箱', username: 'demo@example.com' },
  { account_key: 'demo-163-mail', provider_key: '163', provider: '163邮箱', short_label: '演示 163 邮箱', username: 'focusin.demo@example.com' }
]

const SKILLS = [
  { id: 'search', title: '消息检索', desc: '只检索演示会话，并保留示例出处。', glyph: '搜', category: '消息', prompt: '帮我检索最近的重要消息，按重要程度整理。' },
  { id: 'knowledge', title: '知识库检索', desc: '检索演示知识文档并整理重点。', glyph: '知', category: '知识', prompt: '请检索知识库，找出相关资料并总结。' },
  { id: 'draft', title: '回复起草', desc: '结合上下文起草，永不代发。', glyph: '写', category: '创作', prompt: '帮我起草一条简洁回复，只保存草稿。' },
  { id: 'plan', title: '工作计划', desc: '创建待授权计划，批准前不执行。', glyph: '计', category: '协作', prompt: '帮我制定一个工作计划，先保存计划，等我授权。' },
  { id: 'schedule', title: '日程整理', desc: '聚焦近期安排，变更仍需确认。', glyph: '历', category: '日程', prompt: '帮我整理接下来需要处理的日程。' },
  { id: 'workspace', title: '本地文件', desc: '桌面版可访问授权目录；公开版不读取本机。', glyph: '⌘', category: '本地', prompt: '查看我已授权的本地工作区。' },
  { id: 'attachments', title: '附件阅读', desc: '读取当前会话已上传的附件。', glyph: '▤', category: '本地', prompt: '请阅读当前会话上传的附件并提取重点。' },
  { id: 'daily-brief', title: '每日简报', desc: '汇总近期安排与重要消息，只读不代办。', glyph: '晨', category: '效率', prompt: '帮我生成今日简报。' },
  { id: 'meeting-prep', title: '会议准备', desc: '汇集会议安排、相关消息与知识资料。', glyph: '会', category: '协作', prompt: '帮我准备下一场会议。' },
  { id: 'weekly-review', title: '周复盘', desc: '整理本周进展、决定、风险与下周跟进。', glyph: '周', category: '效率', prompt: '帮我做本周复盘。' },
  { id: 'topic-research', title: '专题研究', desc: '综合消息与知识资料，整理带出处的结论。', glyph: '研', category: '知识', prompt: '请围绕一个主题做资料研究。' },
  { id: 'document-draft', desc: '依据资料生成并保存 Markdown 草稿。', title: '文档起草', glyph: '稿', category: '创作', prompt: '根据已有资料起草一份 Markdown 文档。' }
]

const PRESETS = [
  { key: 'information', name: '信息整理师', role: '信息整理', glyph: '整', workflow_id: 'important_digest', schedule: '每天 09:00', accent: '#e98642', instructions: '只读取已订阅会话，按主题提炼重点，保留出处；不代发消息。' },
  { key: 'calendar', name: '日程助理', role: '日程管理', glyph: '程', workflow_id: 'schedule_check', schedule: '每天 08:30', accent: '#6e8dd6', instructions: '检查近期安排与时间冲突，先给建议，不自行修改日程。' },
  { key: 'knowledge', name: '知识研究员', role: '知识管理', glyph: '研', workflow_id: 'daily_brief', schedule: '每天 10:00', accent: '#55a889', instructions: '用树状提纲整理资料，区分事实与归纳，外部知识只读。' },
  { key: 'content', name: '内容策划', role: '内容创作', glyph: '创', workflow_id: 'important_digest', schedule: '每天 14:00', accent: '#9a79c6', instructions: '生成选题与大纲，不编造案例；只保存草稿，不发布。' },
  { key: 'review', name: '项目复盘员', role: '项目协作', glyph: '复', workflow_id: 'daily_brief', schedule: '每周五 17:00', accent: '#c7748f', instructions: '依据任务记录复盘进展、问题与下一步，不夸大成果。' },
  { key: 'dev-assistant', name: '研发助理', role: '研发与仓库巡检', glyph: '研', workflow_id: 'daily_brief', schedule: '手动接单', accent: '#6e8dd6', instructions: '只检查明确授权的目录，不读取密钥；写入需要逐次审批。' }
]

const APPS = [
  { key: 'trae', name: 'Trae', glyph: 'T', kind: 'CLI / MCP', description: '通过本地安装或 MCP 配置连接，不复用登录凭据。', auth: '本机安装与用户自行登录', risk: '只读连接', web_url: '', icon_url: '/app-icons/trae.svg' },
  { key: 'deepseek-harness', name: 'DeepSeek Harness', glyph: 'D', kind: 'CLI', description: '启动本机 Harness 工作台，模型与凭据由其自行管理。', auth: '本机安装与用户自行登录', risk: '外部进程独立运行', web_url: '', icon_url: '/app-icons/deepseek-harness.svg' },
  { key: 'figma', name: 'Figma', glyph: 'F', kind: 'MCP', description: '使用 Figma 官方远程 MCP，桌面模式需开启 Dev Mode MCP。', auth: 'Figma 客户端自行完成 OAuth', risk: '不代登录、不读取 Cookie', web_url: 'https://mcp.figma.com/mcp', icon_url: '/app-icons/figma.ico', mcp: { remote: { transport: 'streamable-http', url: 'https://mcp.figma.com/mcp' } } },
  { key: 'workbuddy', name: 'WorkBuddy', glyph: 'W', kind: '桌面应用', description: '检测并启动本机 WorkBuddy，不自动改写模型配置。', auth: 'WorkBuddy 用户自行登录', risk: '启动前请保存工作', web_url: '', icon_url: '/app-icons/workbuddy.svg' },
  { key: 'kimi', name: 'Kimi', glyph: 'K', kind: 'CLI', description: '启动本机 Kimi CLI，会话与登录态由 Kimi 管理。', auth: '本机安装与用户自行登录', risk: '外部进程独立运行', web_url: '', icon_url: '/app-icons/kimi.svg' },
  { key: 'doubao', name: '豆包', glyph: '豆', kind: '官方 API / 网页', description: '通过火山方舟官方 API 使用模型，不接入网页账号或 Cookie。', auth: '火山方舟官方 API Key', risk: '模型调用遵循供应商计费', web_url: 'https://www.doubao.com/', icon_url: '/app-icons/doubao.svg' }
]

const WORKFLOWS = [
  { id: 'daily_brief', title: '今日重点简报', desc: '汇总今日重点消息、待办与日程。', tag: '只读' },
  { id: 'important_digest', title: '重要消息摘要', desc: '从近期重要消息中提炼带出处的关注点。', tag: '只读' },
  { id: 'schedule_check', title: '日程体检', desc: '检查待确认日程和最近安排。', tag: '只读' }
]

const TEMPLATES = [
  { key: 'research', name: '资料研究', description: '知识库与消息交叉检索，汇总带来源的结论。', nodes: [
    { id: 'start', type: 'trigger', title: '手动研究', config: { mode: 'manual' }, x: 50, y: 180 },
    { id: 'notes', type: 'knowledge', title: '查找资料', config: { query: '项目' }, x: 280, y: 80 },
    { id: 'messages', type: 'messages', title: '查找消息', config: { query: '项目' }, x: 280, y: 270 },
    { id: 'summary', type: 'summary', title: '研究结论', config: { title: '资料研究摘要' }, x: 540, y: 180 }
  ], edges: [{ source: 'start', target: 'notes' }, { source: 'start', target: 'messages' }, { source: 'notes', target: 'summary' }, { source: 'messages', target: 'summary' }] },
  { key: 'morning', name: '晨间简报', description: '汇总重点消息与日程，可绑定自动化执行。', nodes: [
    { id: 'start', type: 'trigger', title: '定时触发', config: { mode: 'schedule' }, x: 50, y: 180 },
    { id: 'messages', type: 'messages', title: '重点消息', config: { query: '' }, x: 280, y: 80 },
    { id: 'schedule', type: 'schedule', title: '近期日程', config: {}, x: 280, y: 270 },
    { id: 'summary', type: 'summary', title: '晨间重点', config: { title: '晨间重点简报' }, x: 540, y: 180 }
  ], edges: [{ source: 'start', target: 'messages' }, { source: 'start', target: 'schedule' }, { source: 'messages', target: 'summary' }, { source: 'schedule', target: 'summary' }] },
  { key: 'draft', name: '回复草稿', description: '检索上下文并保存草稿，不自动外发。', nodes: [
    { id: 'start', type: 'trigger', title: '手动触发', config: { mode: 'manual' }, x: 50, y: 160 },
    { id: 'messages', type: 'messages', title: '检索上下文', config: { query: '' }, x: 280, y: 160 },
    { id: 'draft', type: 'draft', title: '保存草稿', config: { title: '回复草稿' }, x: 540, y: 160 }
  ], edges: [{ source: 'start', target: 'messages' }, { source: 'messages', target: 'draft' }] }
]

function message(id, channel, conv, title, sender, text, dayOffset, hour, minute, grp, account = '') {
  return { id, channel_key: channel, account_key: account, conv_key: conv, conv_title: title,
    sender, sender_id: `demo-${id}`, text, ts: at(dayOffset, hour, minute), grp, star: id % 5 === 0,
    dedup_key: `seed:demo-${id}`, links: [], attachments: [] }
}

function initialState() {
  const messages = [
    message(101, 'feishu', 'demo-feishu-project', '产品共创群·示例', '林小满', '【版本安排】明天下午 15:00 进行公开演示走查，请提前准备好评委体验路径。', 0, 9, 12, 'important'),
    message(102, 'feishu', 'demo-feishu-project', '产品共创群·示例', '周屿', '我把演示稿的三条主线整理好了：消息汇聚、智能整理、安全授权。', 0, 9, 26, 'notice'),
    message(103, 'feishu', 'demo-feishu-project', '产品共创群·示例', '许知夏', '公开版使用示例数据，真实账号和本地文件不会上传，这点需要在介绍里说明。', 0, 9, 41, 'important'),
    message(104, 'qq', 'demo-qq-design', '设计交流群·示例', '阿橘', '新对话的输入区已经对齐，附件、技能和工作流的入口更清楚了。', 0, 10, 5, 'chatter'),
    message(105, 'qq', 'demo-qq-design', '设计交流群·示例', '北北', '时间胶囊和重要消息高亮保留，正文不要出现代码标签。', 0, 10, 18, 'todo'),
    message(106, 'email', 'demo-mail-1', 'QQ邮箱·示例收件箱', '大赛运营团队', '主题：作品提交材料提醒\n请补充公开访问链接、五段式介绍和开发过程截图。', 0, 8, 35, 'notice', 'demo-qq-mail'),
    message(107, 'email', 'demo-mail-1', 'QQ邮箱·示例收件箱', '项目协作助手', '主题：演示检查清单\n建议依次验证总览、消息流、日历、新对话和工作台。', 0, 8, 52, 'todo', 'demo-qq-mail'),
    message(108, 'wechat', 'demo-wechat-team', '周末项目组·示例', '陈一', '今晚 20:00 前把最后一轮体验问题汇总给我，明天统一确认。', 0, 11, 3, 'schedule'),
    message(109, 'dingtalk', 'demo-dingtalk-lab', '创新实验室·示例', '沈星', '知识库树状展示已经完成，外部资料默认只读，不会修改原文件。', 0, 11, 20, 'notice'),
    message(110, 'feishu', 'demo-feishu-project', '产品共创群·示例', '林小满', '走查时重点看消息折叠、日程双击和对话增删改查。', -1, 16, 22, 'todo'),
    message(111, 'email', 'demo-mail-2', '163邮箱·示例收件箱', '用户体验小组', '主题：访谈记录摘要\n受访者更关注“能否快速找到重点”和“是否真正保护隐私”。', -1, 14, 10, 'important', 'demo-163-mail'),
    message(112, 'qq', 'demo-qq-design', '设计交流群·示例', '南风', '移动端导航保持单行胶囊，窄屏下优先保留核心入口。', -1, 11, 46, 'notice'),
    message(113, 'wechat', 'demo-wechat-team', '周末项目组·示例', '陈一', '收到，我来确认最后的展示顺序。', -1, 17, 35, 'chatter'),
    message(114, 'dingtalk', 'demo-dingtalk-lab', '创新实验室·示例', '沈星', '下周一下午 14:30 安排一次知识检索演示。', -2, 10, 12, 'schedule'),
    message(115, 'feishu', 'demo-feishu-project', '产品共创群·示例', '周屿', '本周已完成 6 项体验优化，剩余 2 项进入回归检查。', -2, 15, 8, 'important'),
    message(116, 'email', 'demo-mail-1', 'QQ邮箱·示例收件箱', '开发协作机器人', '主题：构建结果\n公开演示构建已生成，正在检查静态资源完整性。', -3, 18, 30, 'notice', 'demo-qq-mail')
  ]
  const conversations = [...new Map(messages.map(item => [`${item.channel_key}|${item.account_key}|${item.conv_key}`, item])).values()]
    .map(item => {
      const rows = messages.filter(m => m.channel_key === item.channel_key && m.account_key === item.account_key && m.conv_key === item.conv_key)
      const account = EMAIL_ACCOUNTS.find(a => a.account_key === item.account_key)
      return { channel_key: item.channel_key, account_key: item.account_key, conv_key: item.conv_key,
        conv_title: item.conv_title, n: rows.length, last_ts: rows.at(-1).ts,
        important: rows.filter(m => m.grp !== 'chatter').length,
        ...(account ? { provider_key: account.provider_key, provider: account.provider, account_label: account.username } : {}) }
    }).sort((a, b) => b.last_ts.localeCompare(a.last_ts))
  const schedule = [
    { id: 201, title: '公开演示走查', start_at: at(1, 15), status: 'pending', source_msg_id: 101 },
    { id: 202, title: '汇总最后一轮体验问题', start_at: at(0, 20), status: 'pending', source_msg_id: 108 },
    { id: 203, title: '知识检索演示', start_at: at(7, 14, 30), status: 'confirmed', source_msg_id: 114 },
    { id: 204, title: '大赛材料最终检查', start_at: at(3, 10), status: 'pending', source_msg_id: 106 },
    { id: 205, title: '项目周复盘', start_at: at(5, 16), status: 'confirmed', source_msg_id: 115 },
    { id: 206, title: '移动端体验回归', start_at: at(2, 14), status: 'pending', source_msg_id: 112 },
    { id: 207, title: '演示资源归档', start_at: at(9, 11), status: 'pending', source_msg_id: 116 },
    { id: 208, title: '用户访谈记录整理', start_at: at(4, 9, 30), status: 'confirmed', source_msg_id: 111 },
    { id: 209, title: '产品共创周会', start_at: at(6, 15), status: 'pending', source_msg_id: 110 }
  ].map(event => {
    const source = messages.find(m => m.id === event.source_msg_id)
    return { ...event, end_at: '', src: source?.text || '', src_conv: source?.conv_title || '', src_ts: source?.ts || '',
      src_sender: source?.sender || '', src_channel: source?.channel_key || '', src_conv_key: source?.conv_key || '',
      src_account: source?.account_key || '', src_dedup: source?.dedup_key || '', source: source ? {
        id: source.id, text: source.text, conv: source.conv_title, ts: source.ts, sender: source.sender,
        channel_key: source.channel_key, conv_key: source.conv_key, account_key: source.account_key, dedup_key: source.dedup_key
      } : null }
  })
  const sessions = [
    { id: 'demo-chat-welcome', title: '认识聚光', created_at: at(-2, 9), updated_at: at(-1, 18), sort_order: 0, message_count: 2 },
    { id: 'demo-chat-brief', title: '整理今日重点', created_at: at(-1, 8), updated_at: at(0, 8, 40), sort_order: 1, message_count: 2 },
    { id: 'demo-chat-plan', title: '演示走查计划', created_at: at(0, 9), updated_at: at(0, 9, 20), sort_order: 2, message_count: 2 }
  ]
  const chatMessages = {
    'demo-chat-welcome': [
      { id: 301, session_id: 'demo-chat-welcome', role: 'user', content: '聚光可以帮我做什么？', created_at: at(-2, 9) },
      { id: 302, session_id: 'demo-chat-welcome', role: 'assistant', content: '我是小聚。可以把分散的消息、日程、知识和工作流收进一个工作台。\n\n- **消息**：只读取你主动订阅的会话\n- **日程**：提炼时间与待确认事项\n- **安全**：工作区默认只读，写入需要逐次授权\n- **边界**：所有外发内容只生成草稿', skill_id: 'daily-brief', created_at: at(-2, 9, 1) }
    ],
    'demo-chat-brief': [
      { id: 303, session_id: 'demo-chat-brief', role: 'user', content: '帮我整理今天需要关注的事项。', created_at: at(-1, 8) },
      { id: 304, session_id: 'demo-chat-brief', role: 'assistant', content: '## 今日重点\n\n1. **15:00 公开演示走查**：准备评委体验路径。\n2. **20:00 体验问题汇总**：汇总最后一轮反馈。\n3. **提交材料检查**：补充公开链接、介绍和过程截图。\n\n以上均为公开演示中的示例安排。', skill_id: 'daily-brief', created_at: at(-1, 8, 1) }
    ],
    'demo-chat-plan': [
      { id: 305, session_id: 'demo-chat-plan', role: 'user', content: '帮我列一个演示走查计划。', created_at: at(0, 9) },
      { id: 306, session_id: 'demo-chat-plan', role: 'assistant', content: '### 建议顺序\n\n- 总览：查看消息分布与今日重点\n- 消息流：展开消息并查看来源\n- 日历：双击日期查看当天安排\n- 新对话：体验技能、模型与流式回复\n- 工作台：查看工作流和数字员工\n\n计划先保留为草稿，确认后再执行。', skill_id: 'plan', created_at: at(0, 9, 1) }
    ]
  }
  const now = localTime()
  return {
    day: localDate(), messages, conversations, schedule, sessions, chatMessages,
    todos: [
      { id: 401, text: '准备评委公开演示体验路径', done: 0, quadrant: 'important_urgent', created_at: at(0, 8, 30), source_msg_id: 101, source: clone(messages.find(m => m.id === 101)) },
      { id: 402, text: '补充作品五段式介绍与开发截图', done: 0, quadrant: 'important_urgent', created_at: at(0, 8, 35), source_msg_id: 106, source: clone(messages.find(m => m.id === 106)) },
      { id: 403, text: '检查移动端导航与消息折叠', done: 0, quadrant: 'important_not_urgent', created_at: at(-1, 15), source_msg_id: 112, source: clone(messages.find(m => m.id === 112)) },
      { id: 404, text: '整理用户访谈关键结论', done: 1, quadrant: 'not_important_urgent', created_at: at(-2, 10), source_msg_id: 111, source: clone(messages.find(m => m.id === 111)) },
      { id: 405, text: '确认公开版不包含本地数据', done: 1, quadrant: 'important_not_urgent', created_at: at(-2, 11), source_msg_id: 103, source: clone(messages.find(m => m.id === 103)) }
    ],
    tasks: [
      { id: 501, title: '准备公开演示走查', goal: '按体验路径检查主要功能，输出问题清单。', status: 'awaiting_authorization', created_at: at(0, 9), updated_at: at(0, 9), source: '产品共创群·示例', source_msg_id: 101, attachment_ids: [], attachments: [], events: [], steps: [
        { id: 1, title: '确认检查路径', instruction: '依次检查总览、消息、日历、对话和工作台。', status: 'pending' },
        { id: 2, title: '记录体验问题', instruction: '只记录观察结果，不修改本地文件。', status: 'pending' },
        { id: 3, title: '生成走查清单', instruction: '输出 Markdown 清单草稿。', status: 'pending' }
      ] },
      { id: 502, title: '整理访谈记录', goal: '归纳用户关注点与待验证问题。', status: 'completed', created_at: at(-3, 10), updated_at: at(-1, 16), source: '用户体验小组', source_msg_id: 111, attachment_ids: [], attachments: [], events: [], steps: [
        { id: 1, title: '提取关注点', instruction: '区分原话与归纳。', status: 'done', result: '关注信息查找效率与隐私边界。' },
        { id: 2, title: '整理摘要', instruction: '形成访谈摘要草稿。', status: 'done', result: '摘要已保存到示例文档。' }
      ] }
    ],
    approvals: [{ id: 601, tool: 'save_draft', args: { title: '评委体验说明', content: '公开演示说明草稿' }, risk: 'low', created_at: now }],
    agents: PRESETS.slice(0, 4).map((preset, index) => ({ id: 701 + index, ...preset, model: '公开演示 · 本地规则', workspace_name: '',
      runs: 8 - index, completed: 7 - index, failed: index === 3 ? 1 : 0, last_run_at: at(-index, 9),
      latest_status: index === 3 ? 'failed' : 'completed', success_rate: Math.round((7 - index) / (8 - index) * 100),
      integration_key: '', created_at: at(-10, 9), updated_at: at(-1, 9) })),
    automations: [{ id: 801, name: '每日晨间简报', workflow_id: 'daily_brief', interval_minutes: 1440, enabled: 1,
      next_run_at: at(1, 9), created_at: at(-10, 9), updated_at: at(-1, 9), last_run_at: at(0, 9), last_error: '',
      description: '汇总示例消息、日程和待办。', execution_location: 'local', weekdays: '[1,2,3,4,5]', expires_at: '',
      output_mode: 'separate', direct_execution: 0, agent_id: 701 }],
    goals: [{ id: 901, title: '完成大赛公开演示', status: 'active', progress: 72, note: '验证体验路径并提交公开链接。', created_at: at(-14, 9), updated_at: at(0, 9) }],
    knowledge: [
      { id: 1001, title: '聚光产品说明', source: '示例知识库', content: '聚光 FocusIn 将消息、日程、知识和工作流汇聚到一个工作台。消息同步以用户主动订阅为边界，未订阅会话不会读取。', created_at: at(-5, 10) },
      { id: 1002, title: '公开演示检查清单', source: '示例知识库', content: '检查总览图表、消息展开、日程确认、对话管理、工作流搭建和数字员工。所有公开数据均为虚构示例。', created_at: at(-2, 11) },
      { id: 1003, title: '隐私与授权原则', source: '示例知识库', content: '工作区默认只读；写入需要明确权限和逐次审批；外发消息只生成草稿。公开演示不访问本地目录或真实账号。', created_at: at(-3, 14) }
    ],
    knowledgeSources: [{ id: 1101, kind: 'obsidian', name: '产品资料·示例', path: '', configured: true, active: 1, created_at: at(-8, 10), last_synced_at: at(0, 8) }],
    knowledgeItems: [
      { id: 1201, source_id: 1101, external_id: '产品/产品说明.md', parent_id: '产品', title: '聚光产品说明', path: '产品/产品说明.md', kind: 'markdown', content: '聚光将分散的信息收进一个工作台，由小聚协助整理和推进。', updated_at: at(-5, 10) },
      { id: 1202, source_id: 1101, external_id: '产品/体验路径.md', parent_id: '产品', title: '评委体验路径', path: '产品/体验路径.md', kind: 'markdown', content: '总览 → 消息流 → 日历 → 新对话 → 工作台。', updated_at: at(-2, 11) },
      { id: 1203, source_id: 1101, external_id: '研究/用户访谈.md', parent_id: '研究', title: '用户访谈摘要', path: '研究/用户访谈.md', kind: 'markdown', content: '用户关注快速找到重点、清晰来源和隐私授权。', updated_at: at(-3, 14) }
    ],
    customWorkflows: [], runs: [], agentRuns: [], drafts: [
      { id: 1301, title: '评委体验说明', content: '这是一个使用虚构数据的公开演示。', source: '新对话', created_at: at(0, 9, 30) }
    ], attachments: [], subscriptions: [
      { id: 1401, channel_key: 'feishu', account_key: '', conv_key: 'demo-feishu-project', conv_title: '产品共创群·示例', active: 1, added_at: at(-10, 9), keywords: '["演示","版本"]' },
      { id: 1402, channel_key: 'qq', account_key: '', conv_key: 'demo-qq-design', conv_title: '设计交流群·示例', active: 1, added_at: at(-10, 9), keywords: '[]' },
      { id: 1403, channel_key: 'email', account_key: 'demo-qq-mail', conv_key: 'demo-mail-1', conv_title: 'QQ邮箱·示例收件箱', active: 1, added_at: at(-10, 9), keywords: '[]' }
    ]
  }
}

function loadState() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null')
    if (saved?.day === localDate()) {
      saved.agents?.forEach(agent => { if (agent.model === 'demo-local') agent.model = '公开演示 · 本地规则' })
      saved.messages?.forEach(item => { if (String(item.dedup_key).startsWith('demo:')) item.dedup_key = `seed:${item.dedup_key}` })
      const todoSources = { 401: 101, 402: 106, 403: 112, 404: 111, 405: 103 }
      saved.todos?.forEach(todo => {
        const sourceId = todo.source_msg_id || todoSources[todo.id]
        if (sourceId) {
          todo.source_msg_id = sourceId
          const source = saved.messages?.find(item => item.id === sourceId)
          if (source) todo.source = clone(source)
        } else if (typeof todo.source === 'string') todo.source = null
      })
      localStorage.setItem(STORAGE_KEY, JSON.stringify(saved))
      return saved
    }
  } catch { /* 重置损坏的演示数据 */ }
  const state = initialState()
  localStorage.setItem(STORAGE_KEY, JSON.stringify(state))
  return state
}

let state = import.meta.env.VITE_SITES_DEMO === '1' ? loadState() : null
function save() { localStorage.setItem(STORAGE_KEY, JSON.stringify(state)) }
function response(data, status = 200, headers = {}) {
  return new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json', ...headers } })
}
function failure(status, detail) { return response({ detail }, status) }
function notFound() { return failure(404, '公开演示中没有这条数据') }
function parsedWeekdays(value) {
  try { const days = JSON.parse(value || '[]'); return Array.isArray(days) ? days : [] } catch { return [] }
}
function runSummary(title) {
  const summary = `已完成「${title}」的演示流程。本结果来自内置示例规则，未调用真实模型或外部服务。`
  const run = { id: uid('run'), workflow_id: title, title, status: 'completed', summary, created_at: localTime(), updated_at: localTime(), result: { summary, demo: true } }
  state.runs.unshift(run)
  state.runs = state.runs.slice(0, 50)
  save()
  return run
}
function publicWorkflow(item) {
  return { id: `custom:${item.id}`, database_id: item.id, key: `custom:${item.id}`, name: item.name, title: item.name,
    description: item.description, desc: item.description, tag: '自定义', custom: true,
    nodes: item.nodes, edges: item.edges, viewport: item.viewport, updated_at: item.updated_at }
}
function overview() {
  const todos = state.todos.filter(item => !item.done)
  const recent = state.messages.filter(item => item.grp !== 'chatter').slice(-6).reverse()
  const bars = Array.from({ length: 7 }, (_, index) => {
    const day = new Date(); day.setDate(day.getDate() - (6 - index))
    const key = localDate(day)
    const counts = {}
    state.messages.filter(item => item.ts.startsWith(key)).forEach(item => { counts[item.channel_key] = (counts[item.channel_key] || 0) + 1 })
    return { date: key.slice(5), counts }
  })
  const today = localDate()
  const hour = new Date().getHours()
  return { greeting: hour < 11 ? '早上好' : hour < 14 ? '中午好' : hour < 18 ? '下午好' : '晚上好',
    channels: CHANNELS.map(channel => ({ ...channel, msgs: state.messages.filter(m => m.channel_key === channel.key && m.ts.startsWith(today)).length,
      todo: state.todos.filter(t => !t.done && t.source?.channel_key === channel.key).length })),
    hero: { convs: new Set(state.messages.filter(m => m.ts.startsWith(today)).map(m => `${m.channel_key}|${m.account_key}|${m.conv_key}`)).size,
      msgs: state.messages.filter(m => m.ts.startsWith(today)).length, things: todos.length + state.schedule.filter(e => e.status === 'pending').length },
    recent, digest: recent.slice(0, 8), stats: { todos: todos.length, todos_done: state.todos.length - todos.length,
      todo_total: state.todos.length, pending_events: state.schedule.filter(e => e.status === 'pending').length, bars, groups: GROUPS } }
}
function workbench() {
  const now = new Date()
  const today = localDate()
  const trend = Array.from({ length: 7 }, (_, index) => {
    const day = new Date(); day.setDate(day.getDate() - (6 - index))
    const key = localDate(day)
    return { date: key.slice(5), completed: state.runs.filter(r => r.status === 'completed' && r.created_at.startsWith(key)).length + (index === 6 ? 2 : 0),
      failed: state.runs.filter(r => r.status === 'failed' && r.created_at.startsWith(key)).length }
  })
  const messageTrend = Array.from({ length: 7 }, (_, index) => {
    const day = new Date(); day.setDate(day.getDate() - (6 - index))
    const key = localDate(day)
    const channels = {}
    state.messages.filter(m => m.ts.startsWith(key)).forEach(m => { channels[m.channel_key] = (channels[m.channel_key] || 0) + 1 })
    return { date: key.slice(5), total: Object.values(channels).reduce((sum, n) => sum + n, 0), channels }
  })
  return { stats: { pending: state.tasks.filter(t => t.status === 'awaiting_authorization').length, running: 0,
      completed_today: state.tasks.filter(t => t.status === 'completed' && t.updated_at.startsWith(today)).length,
      failed: state.tasks.filter(t => t.status === 'failed').length, review: 0,
      automations: state.automations.filter(a => a.enabled).length, runs_today: state.runs.filter(r => r.created_at.startsWith(today)).length + 2,
      todos: state.todos.filter(t => !t.done).length }, trend,
    sources: CHANNELS.map(c => ({ key: c.key, name: c.name, count: state.messages.filter(m => m.channel_key === c.key).length })),
    message_stats: { today: messageTrend.at(-1).total, week: messageTrend.reduce((sum, item) => sum + item.total, 0),
      important: state.messages.filter(m => m.star || m.grp === 'important').length,
      conversations: new Set(state.messages.map(m => `${m.channel_key}|${m.account_key}|${m.conv_key}`)).size,
      subscriptions: state.subscriptions.filter(s => s.active).length, latest_at: state.messages.at(-1)?.ts || '' },
    message_trend: messageTrend, recent_messages: state.messages.slice(-12).reverse(),
    workflows: WORKFLOWS.map(w => ({ id: w.id, runs: 4 })), recent_runs: state.runs.slice(0, 8),
    recent_tasks: state.tasks.map(({ id, title, status, updated_at }) => ({ id, title, status, updated_at })),
    upcoming: state.schedule.filter(e => e.status !== 'dismissed' && new Date(e.start_at.replace(' ', 'T')) >= now).sort((a, b) => a.start_at.localeCompare(b.start_at)).slice(0, 5)
      .map(({ id, title, start_at, status }) => ({ id, title, start_at, status })) }
}
function employees() {
  const profiles = state.agents.map(agent => {
    const automations = state.automations.filter(a => a.agent_id === agent.id).map(a => ({ ...a, weekdays: parsedWeekdays(a.weekdays) }))
    return { ...agent, success_rate: agent.runs ? Math.round(agent.completed / agent.runs * 100) : 0, automations,
      next_run_at: automations.find(a => a.enabled)?.next_run_at || '', integration_detected: true }
  })
  return { employees: profiles, runs: state.agentRuns.slice(0, 50), automations: state.automations.slice(0, 20),
    stats: { total: profiles.length, running: 0, completed_today: profiles.filter(p => p.last_run_at?.startsWith(localDate()) && p.latest_status === 'completed').length,
      attention: profiles.filter(p => p.latest_status === 'failed').length, enabled_automations: state.automations.filter(a => a.enabled).length } }
}
function insights(days = 7) {
  days = Math.max(1, Math.min(Number(days) || 7, 90))
  const sessions = state.sessions.map(session => ({ ...session, preview: (state.chatMessages[session.id] || []).find(m => m.role === 'user')?.content || '', status: 'idle', model: '', skill_id: (state.chatMessages[session.id] || []).find(m => m.role === 'assistant')?.skill_id || '', last_run_id: '' }))
  const trend = Array.from({ length: days }, (_, index) => {
    const date = new Date(); date.setDate(date.getDate() - (days - 1 - index))
    const key = localDate(date)
    const runs = sessions.filter(session => String(session.updated_at || '').startsWith(key)).length
    return { date: key, label: key.slice(5), runs, completed: runs, failed: 0,
      input_tokens: 0, output_tokens: 0, usage_reported: false }
  })
  const heatmap = trend.map(item => {
    const hours = Array(24).fill(0)
    for (const session of sessions) {
      if (!String(session.updated_at || '').startsWith(item.date)) continue
      const hour = Number(String(session.updated_at).slice(11, 13))
      if (Number.isInteger(hour) && hour >= 0 && hour < 24) hours[hour] += 1
    }
    return { date: item.date, hours }
  })
  const skillCounts = {}
  for (const messages of Object.values(state.chatMessages || {})) {
    for (const message of messages) {
      if (message.role === 'assistant' && message.skill_id) skillCounts[message.skill_id] = (skillCounts[message.skill_id] || 0) + 1
    }
  }
  return { range_days: days, filters: { query: '', status: '', skill_id: '' },
    stats: { sessions: sessions.length, runs: sessions.length, completed: sessions.length, failed: 0, running: 0,
      tool_calls: 0, input_tokens: null, output_tokens: null, cached_input_tokens: null, cache_hit_rate: null,
      usage_reported: false, usage_calls: 0, llm_calls: 0, avg_ttft_ms: null, avg_model_ms: null, success_rate: 100 },
    trend, tools: [], skills: SKILLS.map(skill => ({ id: skill.id, title: skill.title, count: skillCounts[skill.id] || 0 })).filter(skill => skill.count > 0), skill_catalog: SKILLS,
    heatmap, sessions, latest: null,
    notice: '公开演示使用示例会话统计，不代表真实模型调用；未调用真实模型，因此不展示 Token、缓存或耗时。' }
}
function knowledgeTree(query = '') {
  const q = query.trim().toLowerCase()
  const rows = state.knowledgeItems.filter(item => !q || `${item.title} ${item.content}`.toLowerCase().includes(q))
  const folders = [...new Set(rows.map(item => item.parent_id))]
  return [{ source: state.knowledgeSources[0], nodes: folders.map(folder => ({ key: `demo:${folder}`, label: folder, kind: 'folder', children: [],
    document: null })).map(folder => ({ ...folder, children: rows.filter(item => item.parent_id === folder.label).map(item => ({
      key: `demo:${item.id}`, label: item.title.replace(/\.md$/, ''), kind: 'document', children: [], document: item
    })) })) }]
}

function demoChatResponse(message) {
  const normalized = String(message || '').trim()
  if (!normalized) return '请告诉我你想整理的内容。'
  if (/演示|公开|数据/.test(normalized)) return '这是聚光的**公开演示模式**。当前消息、日程、任务和知识均为虚构示例，只保存在你的浏览器中；不会连接本地后端、读取账号或上传文件。'
  if (/日程|日历|安排/.test(normalized)) return '### 近期安排\n\n- **明天 15:00**：公开演示走查\n- **今天 20:00**：汇总体验问题\n- **下周一 14:30**：知识检索演示\n\n以上为示例日程。你可以在日历中双击日期查看详情，确认前不会自动修改安排。'
  if (/工作流|计划|步骤/.test(normalized)) return '### 建议流程\n\n1. 汇总重点消息与待办\n2. 检查近期日程和时间冲突\n3. 检索相关知识资料\n4. 生成带出处的摘要\n5. 保存草稿，等待你确认\n\n这是演示计划，不会执行真实工具或发送消息。'
  if (/隐私|安全|权限/.test(normalized)) return '### 安全边界\n\n- 只读取主动订阅的会话\n- 工作区默认只读\n- 写入需要明确授权并逐次审批\n- 外发内容只生成草稿\n- 公开演示不读取本地文件和真实账号'
  if (/知识|资料|研究/.test(normalized)) return '### 示例资料要点\n\n- **产品说明**：把分散信息汇聚到一个工作台\n- **用户访谈**：关注信息查找效率与隐私边界\n- **检查清单**：覆盖总览、消息、日历、对话和工作台\n\n这些内容来自内置示例知识库。'
  return `我已收到你的问题：**${normalized.slice(0, 100)}**。\n\n### 小聚可以这样帮你\n\n- 从示例消息中提炼重点和待办\n- 整理近期日程与待确认事项\n- 检索示例知识并保留出处\n- 生成工作计划或回复草稿\n\n当前为公开演示，回复由本地示例规则生成，不会调用真实模型或访问你的电脑。`
}

export async function* demoChatStream(message, { signal, sessionId = 'legacy' } = {}) {
  const requestId = uid('demo').replace(/\D/g, '').slice(0, 16).padEnd(16, '0')
  const userText = String(message || '').trim()
  const content = userText ? demoChatResponse(userText) : '已收到附件引用。公开演示仅展示文件名，不会上传或读取文件内容；在桌面版中，小聚可以读取你明确授权的附件。'
  const session = state.sessions.find(item => item.id === sessionId)
  if (session) {
    state.chatMessages[sessionId] ||= []
    state.chatMessages[sessionId].push({ id: Date.now(), session_id: sessionId, role: 'user', content: userText || '请查看我上传的附件。', created_at: localTime() })
    session.updated_at = localTime()
    session.message_count = (session.message_count || 0) + 1
    if (session.title === '新对话' && userText) session.title = userText.slice(0, 32)
    save()
  }
  const events = [
    { type: 'agent_start', model: '公开演示 · 本地规则', reasoning_effort: '', max_rounds: 1, request_id: requestId },
    { type: 'status', phase: 'thinking', round: 1, request_id: requestId },
    { type: 'round_start', round: 1, max_rounds: 1, context: '示例消息与知识', request_id: requestId },
    ...Array.from(content).map(text => ({ type: 'delta', text, request_id: requestId })),
    { type: 'round_end', round: 1, request_id: requestId },
    { type: 'done', content, model: '公开演示 · 本地规则', rounds: 1, demo: true, request_id: requestId }
  ]
  for (const event of events) {
    if (signal?.aborted) throw new DOMException('Aborted', 'AbortError')
    await new Promise(resolve => setTimeout(resolve, event.type === 'delta' ? 12 : 80))
    yield event
  }
  if (session) {
    state.chatMessages[sessionId].push({ id: Date.now() + 1, session_id: sessionId, role: 'assistant', content, created_at: localTime() })
    session.updated_at = localTime()
    session.message_count += 1
    save()
  }
}

export async function demoUpload(sessionId, files) {
  if (!files.length) return { attachments: [], skipped: ['公开演示不会读取文件内容'] }
  const attachments = files.map((file, index) => ({ id: Date.now() + index, session_id: sessionId, name: file.name, relative_path: file.name,
    mime: file.type || 'application/octet-stream', size: file.size, kind: 'demo-upload', group_key: uid('upload'), created_at: localTime(), demo: true }))
  state.attachments.unshift(...attachments)
  save()
  return { attachments, skipped: ['仅展示文件名；公开演示不会上传或读取文件内容'] }
}

export function demoRequest(path, opts = {}) {
  const url = new URL(path, 'https://demo.invalid')
  const route = url.pathname.replace(/^\/api/, '') || '/'
  const method = String(opts.method || 'GET').toUpperCase()
  let body = {}
  try { body = opts.body ? JSON.parse(opts.body) : {} } catch { return failure(400, '请求数据格式无效') }
  const idOf = (pattern) => route.match(pattern)?.[1]
  const mutate = () => { save(); return null }

  if (route === '/health' && method === 'GET') return response({ ok: true, service: 'focusin-sites-demo', mode: 'demo' })
  if (route === '/overview' && method === 'GET') return response(overview())
  if (route === '/conversations' && method === 'GET') return response(state.conversations)
  if (route === '/email-accounts' && method === 'GET') return response(EMAIL_ACCOUNTS)
  if (route === '/messages' && method === 'GET') {
    const channel = url.searchParams.get('channel') || ''
    const conv = url.searchParams.get('conv') || ''
    const account = url.searchParams.get('account') || ''
    const rows = state.messages.filter(m => (!channel || m.channel_key === channel) && (!conv || m.conv_key === conv) && (!account || m.account_key === account))
    return response({ messages: rows, n: rows.length, chatter: rows.map((m, index) => m.grp === 'chatter' ? index : -1).filter(index => index >= 0) })
  }
  if (/^\/messages\/\d+\/star$/.test(route) && method === 'POST') {
    const item = state.messages.find(m => m.id === Number(idOf(/^\/messages\/(\d+)\/star$/)))
    if (!item) return notFound()
    item.star = item.star ? 0 : 1; mutate(); return response({ ok: true, star: item.star })
  }
  if (route === '/senders/alias' && method === 'POST') {
    const item = state.messages.find(m => m.channel_key === body.channel_key && m.sender_id === body.sender_id)
    if (!item) return failure(400, '未找到该发送人的示例消息')
    const name = String(body.name || '').trim().slice(0, 50)
    if (!name || /^(member|ou_|on_|cli_)/.test(name)) return failure(400, '请填写示例昵称')
    state.messages.filter(m => m.channel_key === item.channel_key && m.sender_id === item.sender_id).forEach(m => { m.sender = name })
    mutate(); return response({ ok: true, name, updated: 1 })
  }
  if (route === '/schedule' && method === 'GET') return response(state.schedule.filter(e => e.status !== 'dismissed').sort((a, b) => a.start_at.localeCompare(b.start_at)))
  if (/^\/schedule\/\d+\/(confirm|dismiss)$/.test(route) && method === 'POST') {
    const item = state.schedule.find(e => e.id === Number(idOf(/^\/schedule\/(\d+)\//)))
    if (!item) return notFound()
    item.status = route.endsWith('/dismiss') ? 'dismissed' : 'confirmed'; mutate(); return response({ ok: true })
  }
  if (route === '/notifications' && method === 'GET') {
    const items = state.schedule.filter(e => e.status === 'pending' && new Date(e.start_at.replace(' ', 'T')) >= new Date()).slice(0, 5)
    return response({ n: items.length, items })
  }

  if (route === '/chat/sessions' && method === 'GET') return response(state.sessions)
  if (route === '/chat/sessions' && method === 'POST') {
    const session = { id: uid('chat'), title: String(body.title || '新对话').trim().slice(0, 32) || '新对话',
      created_at: localTime(), updated_at: localTime(), sort_order: state.sessions.length, message_count: 0 }
    state.sessions.unshift(session); state.chatMessages[session.id] = []; mutate(); return response(session)
  }
  if (route === '/chat/sessions/order' && method === 'PUT') {
    if (!Array.isArray(body.ids)) return failure(400, '会话排序数据无效')
    state.sessions.forEach((session, index) => { session.sort_order = body.ids.indexOf(session.id) >= 0 ? body.ids.indexOf(session.id) : index })
    state.sessions.sort((a, b) => a.sort_order - b.sort_order); mutate(); return response(state.sessions)
  }
  const sessionId = idOf(/^\/chat\/sessions\/([^/]+)$/)
  if (sessionId && method === 'PUT') {
    const session = state.sessions.find(s => s.id === sessionId)
    if (!session) return notFound()
    session.title = String(body.title || '').trim().slice(0, 32) || '新对话'; session.updated_at = localTime(); mutate(); return response(session)
  }
  if (sessionId && method === 'DELETE') {
    state.sessions = state.sessions.filter(s => s.id !== sessionId); delete state.chatMessages[sessionId]; mutate(); return response({ ok: true })
  }
  const messagesId = idOf(/^\/chat\/sessions\/([^/]+)\/messages$/)
  if (messagesId && method === 'GET') return response(state.chatMessages[messagesId] || [])
  if (/^\/chat\/cancel\/[a-zA-Z0-9_-]+$/.test(route) && method === 'POST') return response({ ok: true })
  if (route === '/chat/uploads' && method === 'POST') return failure(400, '请使用演示上传适配器')
  if (/^\/chat\/uploads\/delete$/.test(route) && method === 'POST') {
    state.attachments = state.attachments.filter(a => !(body.ids || []).includes(a.id)); mutate(); return response({ ok: true, deleted: (body.ids || []).length })
  }

  if (route === '/models' && method === 'GET') return response({ models: ['公开演示 · 本地规则'],
    default: '公开演示 · 本地规则', providers: [], configured: true, mode: 'rules' })
  if (route === '/models/test' && method === 'POST') return response({ ok: true, message: '公开演示不发起真实模型请求', demo: true })
  if (route === '/providers' && method === 'GET') return response([])
  if (route === '/providers/presets' && method === 'GET') return response([])
  if (route.startsWith('/providers') && method !== 'GET') return failure(400, '公开演示不保存供应商凭据，请在桌面版配置')

  if (route === '/skills' && method === 'GET') return response(SKILLS)
  if (route === '/workflows' && method === 'GET') return response([...WORKFLOWS, ...state.customWorkflows.map(publicWorkflow)])
  if (route === '/workflow-builder/templates' && method === 'GET') return response(TEMPLATES)
  if (route === '/workflow-builder' && method === 'GET') return response(state.customWorkflows.map(publicWorkflow))
  if (/^\/workflow-builder(\/\d+)?$/.test(route) && (method === 'POST' || method === 'PUT')) {
    const existingId = idOf(/^\/workflow-builder\/(\d+)$/)
    const id = existingId ? Number(existingId) : Date.now()
    if (!String(body.name || '').trim()) return failure(400, '请填写工作流名称')
    if (!Array.isArray(body.nodes) || !body.nodes.length || !Array.isArray(body.edges)) return failure(400, '工作流节点格式无效')
    const workflow = { id, name: String(body.name).trim().slice(0, 80), description: String(body.description || '').slice(0, 500),
      nodes: body.nodes.slice(0, 24), edges: body.edges.slice(0, 48), viewport: body.viewport || {}, updated_at: localTime() }
    const index = state.customWorkflows.findIndex(item => item.id === id)
    if (index >= 0) state.customWorkflows[index] = workflow; else state.customWorkflows.unshift(workflow)
    mutate(); return response(publicWorkflow(workflow))
  }
  const removeWorkflowId = idOf(/^\/workflow-builder\/(\d+)$/)
  if (removeWorkflowId && method === 'DELETE') {
    if (state.automations.some(a => a.workflow_id === `custom:${removeWorkflowId}`)) return failure(400, '请先改绑引用此工作流的自动化')
    state.customWorkflows = state.customWorkflows.filter(w => w.id !== Number(removeWorkflowId)); mutate(); return response({ ok: true })
  }
  const executeWorkflowId = idOf(/^\/workflows\/(.+)\/execute$/)
  if (executeWorkflowId && method === 'POST') {
    const workflow = [...WORKFLOWS, ...state.customWorkflows.map(publicWorkflow)].find(w => w.id === decodeURIComponent(executeWorkflowId))
    if (!workflow) return notFound()
    return response(runSummary(workflow.title || workflow.name))
  }

  if (route === '/workbench' && method === 'GET') return response(workbench())
  if (route === '/workbench/employees' && method === 'GET') return response(employees())
  if (route === '/workbench/insights' && method === 'GET') return response(insights(url.searchParams.get('days') || 7))
  if (/^\/workbench\/turns\/.+$/.test(route) && method === 'GET') return response({ request_id: idOf(/^\/workbench\/turns\/(.+)$/), status: 'completed', turns: [], calls: [], events: [], demo: true })

  if (route === '/agents/presets' && method === 'GET') return response(PRESETS)
  if (route === '/agents' && method === 'GET') return response(state.agents)
  if (route === '/agents' && method === 'POST') {
    if (!String(body.name || '').trim()) return failure(400, '请填写智能体名称')
    const agent = { id: Date.now(), ...body, name: String(body.name).trim().slice(0, 60), runs: 0, completed: 0, failed: 0,
      last_run_at: '', latest_status: 'idle', created_at: localTime(), updated_at: localTime() }
    state.agents.unshift(agent); mutate(); return response(agent)
  }
  const agentId = Number(idOf(/^\/agents\/(\d+)$/))
  if (agentId && method === 'PUT') {
    const agent = state.agents.find(a => a.id === agentId); if (!agent) return notFound()
    Object.assign(agent, body, { updated_at: localTime() }); mutate(); return response(agent)
  }
  if (agentId && method === 'DELETE') {
    state.agents = state.agents.filter(a => a.id !== agentId); state.automations.forEach(a => { if (a.agent_id === agentId) a.agent_id = 0 }); mutate(); return response({ ok: true })
  }
  const agentRunId = Number(idOf(/^\/agents\/(\d+)\/run$/))
  if (agentRunId && method === 'POST') {
    const agent = state.agents.find(a => a.id === agentRunId); if (!agent) return notFound()
    const content = `「${agent.name}」已完成演示任务。任务：${String(body.prompt || '').slice(0, 160)}。本结果来自示例规则，未调用真实模型。`
    const run = { id: Date.now(), agent_id: agentId, prompt: body.prompt, status: 'completed', result: JSON.stringify([{ type: 'done', content }]), created_at: localTime(), updated_at: localTime() }
    state.agentRuns.unshift(run); agent.runs += 1; agent.completed += 1; agent.last_run_at = localTime(); agent.latest_status = 'completed'; mutate(); return response(run)
  }
  const agentRunsId = Number(idOf(/^\/agents\/(\d+)\/runs$/))
  if (agentRunsId && method === 'GET') return response(state.agentRuns.filter(r => r.agent_id === agentRunsId))

  if (route === '/knowledge' && method === 'GET') {
    const q = (url.searchParams.get('q') || '').toLowerCase()
    return response(state.knowledge.filter(item => !q || `${item.title} ${item.content}`.toLowerCase().includes(q)).map(({ id, title, source, created_at, content }) => ({ id, title, source, created_at, excerpt: content.slice(0, 360), kind: 'document' })))
  }
  if (route === '/knowledge' && method === 'POST') {
    if (!String(body.title || '').trim() || !String(body.content || '').trim()) return failure(400, '请填写文档标题和内容')
    const doc = { id: Date.now(), title: String(body.title).slice(0, 160), content: String(body.content).slice(0, 200000), source: String(body.source || '').slice(0, 500), created_at: localTime() }
    state.knowledge.unshift(doc); mutate(); return response(doc)
  }
  const documentId = Number(idOf(/^\/knowledge\/(\d+)$/))
  if (documentId && method === 'GET') {
    const doc = state.knowledge.find(item => item.id === documentId)
    return doc ? response(doc) : notFound()
  }
  if (documentId && method === 'DELETE') { state.knowledge = state.knowledge.filter(doc => doc.id !== documentId); mutate(); return response({ ok: true }) }
  if (route === '/knowledge/sources' && method === 'GET') return response(state.knowledgeSources)
  if (route === '/knowledge/sources' && method === 'POST') {
    if (body.kind !== 'ima') return failure(400, '公开演示不读取本地目录，请在桌面版连接本地知识库')
    const source = { id: Date.now(), kind: 'ima', name: String(body.name || '示例知识库').slice(0, 120), path: '', configured: false, active: 1, created_at: localTime() }
    state.knowledgeSources.unshift(source); mutate(); return response(source)
  }
  const sourceSyncId = Number(idOf(/^\/knowledge\/sources\/(\d+)\/sync$/))
  if (sourceSyncId && method === 'POST') { const source = state.knowledgeSources.find(s => s.id === sourceSyncId); if (!source) return notFound(); source.last_synced_at = localTime(); mutate(); return response({ ok: true, count: 0 }) }
  const sourceId = Number(idOf(/^\/knowledge\/sources\/(\d+)$/))
  if (sourceId && method === 'DELETE') { state.knowledgeSources = state.knowledgeSources.filter(s => s.id !== sourceId); mutate(); return response({ ok: true }) }
  if (route === '/knowledge/tree' && method === 'GET') return response(knowledgeTree(url.searchParams.get('q') || ''))
  const itemId = Number(idOf(/^\/knowledge\/items\/(\d+)$/))
  if (itemId && method === 'GET') {
    const item = state.knowledgeItems.find(i => i.id === itemId); if (!item) return notFound()
    const source = state.knowledgeSources.find(s => s.id === item.source_id)
    return response({ ...item, kind: source?.kind || 'local', source_name: source?.name || '示例知识库' })
  }

  if (route === '/external-apps' && method === 'GET') return response(APPS.map(app => ({ ...app, executable: '', detected: false, launch_mode: app.web_url ? 'web' : 'manual' })))
  const externalKey = decodeURIComponent(idOf(/^\/external-apps\/([^/]+)\/configuration$/) || '')
  if (externalKey && route.endsWith('/configuration') && method === 'GET') {
    const app = APPS.find(a => a.key === externalKey); if (!app) return notFound()
    return response({ app, mcp: app.mcp || null, note: '公开演示不修改外部应用配置。' })
  }
  const launchKey = decodeURIComponent(idOf(/^\/external-apps\/([^/]+)\/launch$/) || '')
  if (launchKey && method === 'POST') {
    const app = APPS.find(a => a.key === launchKey); if (!app) return notFound()
    if (app.web_url) return response({ ok: true, mode: 'web', url: app.web_url })
    return failure(400, '公开演示不能启动本机应用，请在桌面版使用')
  }

  if (route === '/connectors' && method === 'GET') return response(CHANNELS.map(channel => ({ ...channel, ready: false, desc: '公开演示展示示例会话，不连接真实账号。', fields: [],
    configured: false, masked: '', subscriptions: state.subscriptions.filter(s => s.channel_key === channel.key && s.active).length, accounts: channel.key === 'email' ? EMAIL_ACCOUNTS : [] })))
  if (route === '/connectors/feishu/oauth/status' && method === 'GET') return response({ connected: false, configured: false, demo: true })
  if (/^\/connectors\/[^/]+\/(credentials|test|discover|sync)$/.test(route) || route.startsWith('/connectors/feishu/oauth/')) return failure(400, '公开演示不连接真实账号或保存凭据')
  if (route === '/subscriptions' && method === 'GET') return response(state.subscriptions.map(s => ({ ...s, keywords: parsedWeekdays(s.keywords) })))
  if (/^\/connectors\/[^/]+\/subscribe$/.test(route) && method === 'POST') {
    const channel = idOf(/^\/connectors\/([^/]+)\/subscribe$/)
    const existing = state.subscriptions.find(s => s.channel_key === channel && s.account_key === (body.account_key || '') && s.conv_key === body.conv_key)
    if (existing) existing.active = body.on ? 1 : 0
    else if (body.on) state.subscriptions.unshift({ id: Date.now(), channel_key: channel, account_key: body.account_key || '', conv_key: body.conv_key,
      conv_title: body.conv_title || '示例会话', active: 1, added_at: localTime(), keywords: '[]' })
    mutate(); return response({ ok: true, active: !!body.on, subscriptions: state.subscriptions.filter(s => s.channel_key === channel && s.active).length })
  }
  if (/^\/connectors\/[^/]+\/subscriptions\/keywords$/.test(route) && method === 'POST') {
    const channel = idOf(/^\/connectors\/([^/]+)\/subscriptions\/keywords$/)
    const subscription = state.subscriptions.find(s => s.channel_key === channel && s.conv_key === body.conv_key && s.active)
    if (!subscription) return failure(400, '请先订阅该示例会话')
    const keywords = Array.isArray(body.keywords) ? body.keywords.map(item => String(item).trim().slice(0, 50)).filter(Boolean).slice(0, 20) : []
    subscription.keywords = JSON.stringify(keywords); mutate(); return response({ ok: true, keywords })
  }

  if (route === '/automations' && method === 'GET') return response(state.automations)
  if (route === '/automations' && method === 'POST') {
    if (!String(body.name || '').trim()) return failure(400, '请填写自动化名称')
    const automation = { id: Date.now(), ...body, name: String(body.name).slice(0, 80), enabled: body.enabled === false ? 0 : 1,
      weekdays: JSON.stringify(body.weekdays || [1, 2, 3, 4, 5]), next_run_at: body.enabled === false ? '' : at(1, 9), created_at: localTime(), updated_at: localTime(), last_run_at: '', last_error: '' }
    state.automations.unshift(automation); mutate(); return response(automation)
  }
  const automationId = Number(idOf(/^\/automations\/(\d+)$/))
  if (automationId && method === 'PUT') {
    const automation = state.automations.find(a => a.id === automationId); if (!automation) return notFound()
    Object.assign(automation, body, { weekdays: JSON.stringify(body.weekdays || parsedWeekdays(automation.weekdays)), enabled: body.enabled ? 1 : 0, updated_at: localTime() }); mutate(); return response(automation)
  }
  if (automationId && method === 'DELETE') { state.automations = state.automations.filter(a => a.id !== automationId); mutate(); return response({ ok: true }) }
  const automationAction = idOf(/^\/automations\/(\d+)\/(toggle|run)$/)
  if (automationAction && method === 'POST') {
    const automation = state.automations.find(a => a.id === Number(automationAction)); if (!automation) return notFound()
    if (route.endsWith('/toggle')) { automation.enabled = automation.enabled ? 0 : 1; automation.next_run_at = automation.enabled ? at(1, 9) : '' }
    else { automation.last_run_at = localTime(); automation.last_error = '' }
    automation.updated_at = localTime(); mutate(); return response(automation)
  }
  const historyId = Number(idOf(/^\/automations\/(\d+)\/history$/))
  if (historyId && method === 'GET') return response(state.runs.filter(r => r.automation_id === historyId))

  if (route === '/goals' && method === 'GET') return response(state.goals)
  if (route === '/goals' && method === 'POST') {
    if (!String(body.title || '').trim()) return failure(400, '请填写目标标题')
    const goal = { id: Date.now(), ...body, title: String(body.title).slice(0, 160), progress: body.status === 'completed' ? 100 : Math.max(0, Math.min(100, Number(body.progress) || 0)), created_at: localTime(), updated_at: localTime() }
    state.goals.unshift(goal); mutate(); return response(goal)
  }
  const goalId = Number(idOf(/^\/goals\/(\d+)$/))
  if (goalId && method === 'PUT') { const goal = state.goals.find(g => g.id === goalId); if (!goal) return notFound(); Object.assign(goal, body, { updated_at: localTime() }); mutate(); return response(goal) }
  if (goalId && method === 'DELETE') { state.goals = state.goals.filter(g => g.id !== goalId); mutate(); return response({ ok: true }) }

  if (route === '/drafts' && method === 'GET') return response(state.drafts)
  if (route === '/assets' && method === 'GET') return response({ drafts: state.drafts, attachments: state.attachments })
  if (route === '/audit' && method === 'GET') return response({ demo: true, local_files: 0, private_messages: 0, credentials: 0,
    subscriptions: state.subscriptions.filter(s => s.active).map(s => ({ channel: s.channel_key, conversation: s.conv_title, active: 1 })),
    note: '公开演示只包含虚构数据，不访问本地数据库、文件或凭据。' })
  if (route === '/workspaces' && method === 'GET') return response([])
  if (route.startsWith('/workspaces') && method !== 'GET') return failure(400, '公开演示不能访问本地目录，请在桌面版授权工作区')
  if (route === '/demo/inject' && method === 'POST') return response({ ok: true, inserted: 0, demo: true })
  if (route === '/seed' && method === 'POST') return response({ ok: true, demo: true })

  if (route === '/todos' && method === 'GET') {
    const status = url.searchParams.get('status') || 'open'
    const openCount = state.todos.filter(t => !t.done).length
    const doneCount = state.todos.length - openCount
    let rows = status === 'done' ? state.todos.filter(t => t.done) : state.todos.filter(t => !t.done)
    if (status === 'all') rows = state.todos
    const limit = Math.max(1, Number(url.searchParams.get('limit')) || 100)
    const offset = Math.max(0, Number(url.searchParams.get('offset')) || 0)
    return response(rows.slice(offset, offset + limit), 200, { 'X-Total-Count': String(rows.length), 'X-Open-Count': String(openCount), 'X-Done-Count': String(doneCount) })
  }
  if (route === '/todos' && method === 'POST') {
    const text = String(body.text || '').trim().slice(0, 300)
    if (!text) return failure(400, '待办内容不能为空')
    const todo = { id: Date.now(), text, done: 0, quadrant: String(body.quadrant || '').slice(0, 32), created_at: localTime(), source: null }
    state.todos.unshift(todo); mutate(); return response(todo)
  }
  const todoId = Number(idOf(/^\/todos\/(\d+)$/))
  if (todoId && method === 'PATCH') {
    const todo = state.todos.find(t => t.id === todoId); if (!todo) return notFound()
    if ('text' in body) { const text = String(body.text || '').trim().slice(0, 300); if (!text) return failure(400, '待办内容不能为空'); todo.text = text }
    if ('done' in body) todo.done = body.done ? 1 : 0
    if ('quadrant' in body) todo.quadrant = String(body.quadrant || '')
    mutate(); return response(todo)
  }
  if (todoId && method === 'DELETE') { state.todos = state.todos.filter(t => t.id !== todoId); mutate(); return response({ ok: true }) }

  if (route === '/work/tasks' && method === 'GET') return response(state.tasks)
  const taskId = Number(idOf(/^\/work\/tasks\/(\d+)$/))
  if (taskId && method === 'GET') {
    const task = state.tasks.find(item => item.id === taskId)
    if (!task) return notFound()
    return response({ ...task, source: clone(state.messages.find(item => item.id === task.source_msg_id) || null),
      event_count: task.events?.length || 0, pending_approvals: task.pending_approvals || [],
      pending_approvals_count: task.pending_approvals?.length || 0 })
  }
  const taskAction = idOf(/^\/work\/tasks\/(\d+)\/(authorize|cancel)$/)
  if (taskAction && method === 'POST') {
    const task = state.tasks.find(t => t.id === Number(taskAction)); if (!task) return notFound()
    task.status = route.endsWith('/cancel') ? 'cancelled' : 'running'; task.updated_at = localTime()
    task.events = [...(task.events || []), { type: 'status', status: task.status, ts: localTime() }]
    if (task.status === 'running') { task.steps.forEach(step => { step.status = 'done'; step.result ||= '演示步骤已完成' }); task.status = 'review'; task.events.push({ type: 'status', status: 'review', ts: localTime() }) }
    mutate(); return response(task)
  }
  const taskReview = idOf(/^\/work\/tasks\/(\d+)\/review$/)
  if (taskReview && method === 'POST') {
    const task = state.tasks.find(t => t.id === Number(taskReview)); if (!task) return notFound()
    task.status = body.decision === 'accept' ? 'completed' : 'running'; task.updated_at = localTime()
    task.events = [...(task.events || []), { type: 'status', status: task.status, note: body.note || '', ts: localTime() }]
    if (task.status === 'running') task.steps.forEach(step => { if (step.status === 'done') step.status = 'pending' })
    mutate(); return response(task)
  }
  if (route === '/approvals/pending' && method === 'GET') return response(state.approvals)
  const approvalId = Number(idOf(/^\/approvals\/(\d+)\/decision$/))
  if (approvalId && method === 'POST') { state.approvals = state.approvals.filter(a => a.id !== approvalId); mutate(); return response({ ok: true }) }

  return notFound()
}
