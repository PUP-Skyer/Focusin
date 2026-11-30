<script setup>
import { computed, h, nextTick, onMounted, onUnmounted, inject, ref } from 'vue'
import Mascot from '../components/Mascot.vue'
import ChannelIcon from '../components/ChannelIcon.vue'
import {
  get, post, chatStream, chatSessions, createChatSession, chatSessionMessages,
  renameChatSession, reorderChatSessions, deleteChatSession,
  runWorkflow, openMessageSource, modelCatalog, listWorkspaces, chooseWorkspace, grantWorkspace,
  setWorkspaceAccess, removeWorkspace, uploadChatFiles, deleteChatUploads, authorizeWorkTask,
  skillCatalog, cancelChat, listAgentProfiles, saveAgentProfile, removeAgentProfile,
  runAgentProfile, listGoals, saveGoal, removeGoal, agentPresets
} from '../api.js'

defineProps({ jump: Object })
const setMood = inject('setMood')
const goTab = inject('goTab')
const sessions = ref([])
const currentSession = ref(null)
const ordering = ref(false)
const orderingBusy = ref(false)
const dragSessionId = ref('')
const dragOverSessionId = ref('')
const renameTarget = ref(null)
const renameDraft = ref('')
const renameBusy = ref(false)
const renameInput = ref(null)
const sessionActionBusy = ref(false)
const mobileSessionsOpen = ref(false)
const items = ref([])
const input = ref('')
const busy = ref(false)
const workflowRunning = ref(false)
const approval = ref(null)
const approvalChoice = ref('deny')
const approvalEl = ref(null)
const deciding = ref(false)
const listEl = ref(null)
const composerEl = ref(null)
const capabilityOpen = ref(false)
const capabilityCategory = ref('skills')
const capabilityQuery = ref('')
const capabilitySearchEl = ref(null)
const commandOpen = ref(false)
const commandTab = ref('agents')
const agents = ref([])
const agentPresetList = ref([])
const availableAgentPresets = computed(() => {
  const enabled = new Set(agents.value.map(item => item.preset_key).filter(Boolean))
  return agentPresetList.value.filter(item => !enabled.has(item.key))
})
const goals = ref([])
const commandBusy = ref(false)
const agentDraft = ref(blankAgent())
const goalDraft = ref(blankGoal())
const commandPrompt = ref('')
const commandResult = ref(null)
let editingAgentId = null
let editingGoalId = null
function blankAgent() { return { name: '', role: '', instructions: '', model: '', workflow_id: 'daily_brief', accent: '#e98642' } }
function blankGoal() { return { title: '', progress: 0, note: '', status: 'active' } }
const activeSkillId = ref('')
const activeChannel = ref('')
const skillCatalogList = ref([])
const calendarOpen = ref(false)
const calendarItems = ref([])
const calendarLoading = ref(false)
const connectors = ref([])
const notice = ref('')
const attachments = ref([])
const uploading = ref(false)
const fileInput = ref(null)
const folderInput = ref(null)
const workspaceOpen = ref(false)
const workspacePath = ref('')
const workspaceAccess = ref('read')
const workspaceConfirm = ref(false)
const workspaceBusy = ref(false)
const workspaces = ref([])
const modelOptions = ref([])
const defaultModel = ref('')
const modelConfigured = ref(false)
const selectedModel = ref(localStorage.getItem('fi-chat-model') || '')
const reasoningEffort = ref(localStorage.getItem('fi-chat-effort') || 'medium')
let abortController = null
let noticeTimer

const QUICK = [
  '帮我看看接下来的日程',
  '最近有哪些重要消息',
  '帮我起草一条回复',
  '汇总今天需要处理的事'
]
const WORKFLOWS = [
  { id: 'daily_brief', title: '今日重点简报', desc: '消息、待办与日程一次看清', glyph: '今' },
  { id: 'important_digest', title: '重要消息摘要', desc: '近期重点，保留原文出处', glyph: '摘' },
  { id: 'schedule_check', title: '日程体检', desc: '检查待确认与近期安排', glyph: '程' }
]
const workflowCatalog = ref([])
const availableWorkflows = computed(() => workflowCatalog.value.length ? workflowCatalog.value : WORKFLOWS)
const availablePlugins = computed(() => connectors.value
  .filter(item => item.ready && item.configured)
  .map(item => ({ key: item.key, title: item.name, desc: `检索已订阅的${item.name}会话`, glyph: '接' })))
const activeSkill = computed(() => skillCatalogList.value.find(item => item.id === activeSkillId.value))
const activePlugin = computed(() => availablePlugins.value.find(item => item.key === activeChannel.value))
const capabilityCategories = computed(() => {
  const hasPlanSkill = skillCatalogList.value.some(item => item.id === 'plan')
  return [
    { key: 'commands', label: '命令', glyph: '令', desc: '管理持续推进的长期目标', count: 1 },
    { key: 'employees', label: '数字员工', glyph: '员', desc: '启用内置岗位，或调用自己的智能体', count: agents.value.length + availableAgentPresets.value.length },
    { key: 'plans', label: '计划', glyph: '计', desc: '运行自动化，或先保存协作计划', count: availableWorkflows.value.length + (hasPlanSkill ? 1 : 0) },
    { key: 'skills', label: 'Skill', glyph: '技', desc: '选择可复用的做事方法', count: skillCatalogList.value.length },
    { key: 'knowledge', label: '知识库', glyph: '知', desc: '检索知识库，或访问已授权本地目录', count: 2 },
    { key: 'plugins', label: '插件', glyph: '接', desc: '连接已授权的消息渠道', count: availablePlugins.value.length },
    { key: 'calendar', label: '日程', glyph: '历', desc: '预览近期安排与待确认事项', count: 1 }
  ]
})
const activeCapabilityCategory = computed(() =>
  capabilityCategories.value.find(item => item.key === capabilityCategory.value) || capabilityCategories.value[0]
)
const capabilityPools = computed(() => {
  const planSkill = skillCatalogList.value.find(item => item.id === 'plan')
  return {
    commands: [
      { key: 'goals', title: '目标管理', desc: '创建、编辑并更新长期目标进度', glyph: '◎', kind: 'goals', hint: '管理' }
    ],
    employees: [
      ...agents.value.map(item => ({ id: item.id, key: `agent-${item.id}`, title: item.name, desc: item.role || '调用这位智能体处理任务', glyph: item.name.slice(0, 1), kind: 'agent', hint: '调用' })),
      ...availableAgentPresets.value.map(item => ({ id: item.key, key: `preset-${item.key}`, title: item.name, desc: `${item.role} · 封装工作流与 Prompt，点击启用`, glyph: item.glyph || '✧', kind: 'preset', hint: '启用' }))
    ],
    plans: [
      ...availableWorkflows.value.map(item => ({ ...item, kind: 'workflow', hint: '运行' })),
      ...(planSkill ? [{ ...planSkill, kind: 'skill', hint: '使用' }] : [])
    ],
    skills: skillCatalogList.value.map(item => ({ ...item, kind: 'skill', hint: '使用' })),
    knowledge: [
      { key: 'knowledge-search', title: '检索知识库', desc: '检索本地文档、Obsidian 与 Ima 已同步资料', glyph: '知', kind: 'knowledge', hint: '使用' },
      { key: 'local-workspace', title: '本地工作区', desc: '选择明确授权的目录，默认只读', glyph: '录', kind: 'workspace', hint: '授权' }
    ],
    plugins: availablePlugins.value.map(item => ({ ...item, kind: 'plugin', hint: '连接' })),
    calendar: [{ key: 'calendar', title: '查看日程', desc: '在对话中预览近期安排', glyph: '历', kind: 'calendar', hint: '预览' }]
  }
})
const capabilityItems = computed(() => {
  const query = capabilityQuery.value.trim().toLocaleLowerCase()
  if (!query) return capabilityPools.value[capabilityCategory.value] || []
  const matches = Object.values(capabilityPools.value).flat()
    .filter(item => `${item.title} ${item.desc}`.toLocaleLowerCase().includes(query))
  return [...new Map(matches.map(item => [`${item.kind}-${item.id || item.key}`, item])).values()]
})
const capabilityManagementLabel = computed(() => ({
  commands: '打开命令中心', plans: '打开工作流搭建', plugins: '管理渠道与连接器',
  calendar: '打开完整日历', skills: '管理 Skill', employees: '管理数字员工', knowledge: '管理知识库'
})[activeCapabilityCategory.value.key])
const TOOL_LABELS = {
  search_messages: '检索聚合消息',
  list_schedule: '读取日程',
  create_schedule: '创建日程',
  update_schedule: '修改日程',
  delete_schedule: '忽略日程',
  save_draft: '保存草稿',
  list_workspace: '查看工作区',
  read_workspace_file: '读取工作区文件',
  write_workspace_file: '写入工作区文件',
  read_attachment: '读取附件',
  create_plan: '保存协作计划',
  search_knowledge: '检索知识库'
}
const EFFORT_LABELS = { low: '快速', medium: '标准', high: '深入' }
const PHASE_LABELS = { planning: '分析任务', acting: '执行工具', reflecting: '检查结果', finalizing: '组织回复', done: '已完成' }
const RISK_LABELS = { safe: '只读', moderate: '需确认', sensitive: '敏感' }
const CHANNEL_LABELS = { wechat: '微信', qq: 'QQ', feishu: '飞书', email: '邮箱', dingtalk: '钉钉' }
const TOOL_FIELD_LABELS = {
  query: '检索关键词', channel: '渠道', limit: '数量', title: '标题', start_at: '时间',
  id: '编号', status: '状态', reason: '原因', ok: '结果', note: '说明', draft_id: '草稿编号',
  messages: '消息', results: '结果', text: '内容', sender: '发送者', ts: '时间', count: '数量',
  workspace_id: '目录编号', path: '路径', access: '权限', content: '文件内容',
  relative_path: '相对路径', size: '大小', group_key: '文件夹', skipped: '已跳过'
}

function decodeEncodedWords(text) {
  return String(text || '').replace(/=\?([^?]+)\?([bq])\?([^?]*)\?=/gi, (_, charset, encoding, payload) => {
    try {
      const normalized = encoding.toLowerCase() === 'b'
        ? atob(payload)
        : payload.replace(/_/g, ' ').replace(/=([0-9a-f]{2})/gi, (_, hex) =>
          String.fromCharCode(parseInt(hex, 16)))
      return new TextDecoder(charset).decode(Uint8Array.from(normalized, c => c.charCodeAt(0)))
    } catch {
      return ''
    }
  })
}

function humanText(value, multiline = false) {
  let text = typeof value === 'string' ? value : value == null ? '' : String(value)
  text = decodeEncodedWords(text)
    .replace(/=\?[^?\s]+\?[bq]\?[a-z0-9_=-]*…?/gi, '')
    .replace(/&nbsp;/gi, ' ')
    .replace(/&amp;/gi, '&')
    .replace(/&lt;/gi, '<')
    .replace(/&gt;/gi, '>')
    .replace(/&quot;/gi, '"')
    .replace(/<[^>]*>/g, ' ')
    .replace(/\\r\\n|\\n|\\r/g, '\n')
    .replace(/\r\n?/g, '\n')
    .replace(/\\/g, '')
    .replace(/\{?\s*['"]title['"]\s*:\s*['"]/gi, '')
    .replace(/[\\\s'"}]+$/, '')
  text = multiline
    ? text.replace(/[ \t]+/g, ' ').replace(/\n{3,}/g, '\n\n').trim()
    : text.replace(/\s+/g, ' ').trim()
  return text || '未命名事项'
}

function excerpt(value, limit = 78) {
  const text = humanText(value)
  return text.length > limit ? `${text.slice(0, limit)}…` : text
}

function formatToolText(value) {
  if (value == null || value === '') return ''
  if (typeof value === 'string') {
    const text = value.trim()
    if (/^[\[{]/.test(text)) {
      try { return formatToolText(JSON.parse(text)) } catch { /* 保留普通文本 */ }
    }
    return humanText(value, true)
  }
  if (Array.isArray(value)) {
    return value.map((entry, index) => `${index + 1}. ${formatToolText(entry)}`).filter(Boolean).join('\n')
  }
  if (typeof value === 'object') {
    return Object.entries(value).map(([key, entry]) => {
      if (entry == null || entry === '') return ''
      const label = TOOL_FIELD_LABELS[key] || humanText(key)
      const content = key === 'ok' ? (entry ? '成功' : '失败') : formatToolText(entry)
      return content ? `${label}：${content.replace(/\n/g, '\n  ')}` : ''
    }).filter(Boolean).join('\n')
  }
  return humanText(value, true)
}

function formatSessionTime(ts) {
  const text = humanText(ts)
  const match = text.match(/(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/)
  return match ? `${match[1]}/${match[2]} ${match[3]}:${match[4]}` : text
}

function formatEventTime(ts) {
  const text = humanText(ts)
  const match = text.match(/(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/)
  return match ? `${match[1]}-${match[2]} ${match[3]}:${match[4]}` : text
}

function parseScheduleAnswer(text) {
  const lines = humanText(text, true).split('\n').map(line => line.trim()).filter(Boolean)
  const intro = []
  const items = []
  let current = null

  for (const line of lines) {
    const match = line.match(/^(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2})\s*[｜|]\s*(.+)$/)
    if (match) {
      const detail = match[3].match(/^(.*?)[（(](已确认|待确认)[）)]\s*依据[:：]\s*(.*)$/)
      const parsedTitle = detail ? detail[1].trim() : ''
      let source = detail ? detail[3].trim() : ''
      const sourceId = source.match(/[（(]日程#(\d+)[）)]\s*$/)
      const id = sourceId ? sourceId[1] : ''
      if (sourceId) source = source.slice(0, sourceId.index).trim()
      current = {
        date: match[1],
        time: match[2],
        title: parsedTitle || source || match[3],
        status: detail ? detail[2] : '',
        source: parsedTitle ? source : '',
        id
      }
      items.push(current)
    } else if (current) {
      const sourceId = line.match(/^[（(]日程#(\d+)[）)]$/)
      if (sourceId) current.id = sourceId[1]
      else current.source = `${current.source} ${line}`.trim()
    } else {
      intro.push(line)
    }
  }

  return items.length ? { intro, items } : null
}

function answerBlocks(text) {
  const source = humanText(text, true).replace(/\r\n?/g, '\n').trim()
  const schedule = parseScheduleAnswer(source)
  if (schedule) {
    return [
      ...schedule.intro.map(line => ({ type: 'paragraph', text: line })),
      { type: 'schedule', items: schedule.items }
    ]
  }

  const lines = source.split('\n')
  const blocks = []
  let index = 0
  const isTableDivider = line => /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(line)
  const tableCells = line => line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(cell => cell.trim())

  while (index < lines.length) {
    const line = lines[index]
    const trimmed = line.trim()
    if (!trimmed) { index += 1; continue }

    const fence = trimmed.match(/^```([\w-]*)\s*$/)
    if (fence) {
      const code = []
      index += 1
      while (index < lines.length && !/^```\s*$/.test(lines[index].trim())) code.push(lines[index++])
      index += 1
      blocks.push({ type: 'code', language: fence[1] || '', text: code.join('\n') })
      continue
    }

    const heading = trimmed.match(/^(#{1,4})\s+(.+)$/)
    if (heading) {
      blocks.push({ type: 'heading', level: heading[1].length, text: heading[2].replace(/\s+#+$/, '') })
      index += 1
      continue
    }

    if (/^(\*\*|__)\s*\1$/.test(trimmed) || /^-{3,}$/.test(trimmed)) {
      blocks.push({ type: 'divider' })
      index += 1
      continue
    }

    if (/^>\s?/.test(trimmed)) {
      const quote = []
      while (index < lines.length && /^>\s?/.test(lines[index].trim())) {
        quote.push(lines[index++].trim().replace(/^>\s?/, ''))
      }
      blocks.push({ type: 'quote', text: quote.join('\n') })
      continue
    }

    if (trimmed.includes('|') && index + 1 < lines.length && isTableDivider(lines[index + 1])) {
      const headers = tableCells(trimmed)
      index += 2
      const rows = []
      while (index < lines.length && lines[index].trim().includes('|') && lines[index].trim()) {
        rows.push(tableCells(lines[index++]))
      }
      blocks.push({ type: 'table', headers, rows })
      continue
    }

    const listMatch = trimmed.match(/^([-*+·]|\d+[.、])\s+(.+)$/)
    if (listMatch) {
      const ordered = /^\d/.test(listMatch[1])
      const items = []
      while (index < lines.length) {
        const item = lines[index].trim().match(/^([-*+·]|\d+[.、])\s+(.+)$/)
        if (!item || /^\d/.test(item[1]) !== ordered) break
        items.push(item[2])
        index += 1
      }
      blocks.push({ type: 'list', ordered, items })
      continue
    }

    const paragraph = [trimmed]
    index += 1
    while (index < lines.length) {
      const next = lines[index].trim()
      if (!next || /^(#{1,4})\s+/.test(next) || /^([-*+·]|\d+[.、])\s+/.test(next) ||
          /^>\s?/.test(next) || /^```/.test(next) || (next.includes('|') && isTableDivider(lines[index + 1] || ''))) break
      paragraph.push(next)
      index += 1
    }
    blocks.push({ type: 'paragraph', text: paragraph.join('\n') })
  }
  return blocks
}

function compactLinkText(text, href = '') {
  const value = String(text || href || '').replace(/^https?:\/\//i, '').replace(/\/$/, '')
  return value.length > 42 ? `${value.slice(0, 19)}…${value.slice(-17)}` : value
}

function inlineParts(text) {
  const parts = []
  const pattern = /(`[^`\n]+`|\[[^\]\n]+\]\([^)\s]+\)|\*\*[^*\n]+\*\*|__[^_\n]+__|(?<!\*)\*[^*\n]+\*(?!\*)|~~[^~\n]+~~|https?:\/\/[^\s<>()]+|(?<!\d)(?:[01]?\d|2[0-3]):[0-5]\d(?!\d))/g
  let lastIndex = 0
  for (const match of String(text || '').matchAll(pattern)) {
    if (match.index > lastIndex) parts.push({ type: 'text', text: String(text).slice(lastIndex, match.index) })
    const token = match[0]
    if (token.startsWith('`')) parts.push({ type: 'code', text: token.slice(1, -1) })
    else if (token.startsWith('[')) {
      const link = token.match(/^\[([^\]]+)\]\(([^)]+)\)$/)
      const href = link?.[2] || ''
      parts.push(/^https?:\/\//i.test(href)
        ? { type: 'link', text: compactLinkText(link[1], href), href }
        : { type: 'text', text: link?.[1] || token })
    } else if (/^https?:\/\//i.test(token)) {
      const href = token.replace(/[，。；！？、]+$/, '')
      const trailing = token.slice(href.length)
      parts.push({ type: 'link', text: compactLinkText(href), href })
      if (trailing) parts.push({ type: 'text', text: trailing })
    } else if (token.startsWith('**') || token.startsWith('__')) parts.push({ type: 'bold', text: token.slice(2, -2) })
    else if (token.startsWith('~~')) parts.push({ type: 'strike', text: token.slice(2, -2) })
    else if (/^(?:[01]?\d|2[0-3]):[0-5]\d$/.test(token)) parts.push({ type: 'time', text: token })
    else parts.push({ type: 'italic', text: token.slice(1, -1) })
    lastIndex = match.index + token.length
  }
  if (lastIndex < String(text || '').length) parts.push({ type: 'text', text: String(text).slice(lastIndex) })
  return parts.filter(part => part.text)
}

const RichText = {
  props: { text: { type: String, default: '' } },
  setup(props) {
    const renderPart = (part, index) => {
      if (part.type === 'bold') return h('strong', { key: index }, inlineParts(part.text).map(renderPart))
      if (part.type === 'italic') return h('em', { key: index }, inlineParts(part.text).map(renderPart))
      if (part.type === 'strike') return h('del', { key: index }, part.text)
      if (part.type === 'code') return h('code', { key: index, class: 'inline-code' }, part.text)
      if (part.type === 'link') return h('a', {
        key: index, class: 'answer-link', href: part.href, target: '_blank', rel: 'noopener noreferrer', title: part.href
      }, part.text)
      if (part.type === 'time') return h('time', { key: index, class: 'inline-time-pill' }, part.text)
      return h('span', { key: index }, part.text)
    }
    return () => h('span', { class: 'rich-text' }, inlineParts(props.text).map(renderPart))
  }
}

const currentTitle = computed(() => currentSession.value?.title || '新对话')
const skillTitle = (id) => skillCatalogList.value.find(item => item.id === id)?.title || id || '技能'
const channelTitle = (key) => connectorByKey.value.get(key)?.name || CHANNEL_LABELS[key] || key || '插件'
const currentMeta = computed(() => {
  const count = Number(currentSession.value?.message_count || 0)
  return count ? `${count} 条消息 · 仅保存在本机` : '本地会话 · 仅保存在本机'
})
const connectorByKey = computed(() => new Map(connectors.value.map(c => [c.key, c])))
const connectedNames = computed(() => connectors.value
  .filter(c => c.configured)
  .map(c => c.name)
  .slice(0, 3))
const contextText = computed(() => connectedNames.value.length
  ? `已连接 ${connectedNames.value.join(' · ')}`
  : '尚未连接消息渠道')
const running = computed(() => busy.value || workflowRunning.value)
const attachmentGroups = computed(() => {
  const groups = new Map()
  for (const attachment of attachments.value) {
    const key = attachment.group_key || `file:${attachment.id}`
    if (!groups.has(key)) {
      groups.set(key, {
        key,
        id: attachment.id,
        name: attachment.kind === 'folder'
          ? attachment.group_key
          : attachment.relative_path || attachment.name,
        kind: attachment.kind,
        size: attachment.size || 0,
        count: 0,
        ids: []
      })
    }
    const group = groups.get(key)
    group.count += 1
    group.size += attachment.size || 0
    group.ids.push(attachment.id)
  }
  return [...groups.values()]
})
const modelChoices = computed(() => {
  const models = [...new Set([...modelOptions.value, defaultModel.value].filter(Boolean))]
  if (selectedModel.value && selectedModel.value !== 'local' && !models.includes(selectedModel.value)) {
    models.unshift(selectedModel.value)
  }
  return [{ value: 'local', label: '本地规则' }, ...models.map(model => ({ value: model, label: model }))]
})
const modelModeLabel = computed(() => selectedModel.value === 'local' ? '本地规则模式' : '模型自主模式')
const agentPillLabel = computed(() => selectedModel.value === 'local' ? '小聚 · 本地智能体' : '小聚 · 自主智能体')
const permissionLabel = computed(() => {
  if (!workspaces.value.length) return '未授权目录'
  return workspaces.value.some(item => item.access === 'write') ? '可编辑目录' : '只读目录'
})

function scrollBottom() {
  nextTick(() => { if (listEl.value) listEl.value.scrollTop = listEl.value.scrollHeight })
}

function showNotice(text) {
  notice.value = text
  clearTimeout(noticeTimer)
  noticeTimer = setTimeout(() => { notice.value = '' }, 3600)
}

function formatBytes(size) {
  if (!size) return '0 KB'
  if (size < 1024 * 1024) return `${Math.max(1, Math.round(size / 1024))} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}

function persistChatOptions() {
  localStorage.setItem('fi-chat-model', selectedModel.value)
  localStorage.setItem('fi-chat-effort', reasoningEffort.value)
}

async function loadChatContext() {
  try {
    const [catalog, granted, loadedSkills, loadedAgents, loadedGoals, loadedPresets, loadedWorkflows] = await Promise.all([
      modelCatalog().catch(() => ({ models: [], default: '' })),
      listWorkspaces().catch(() => []),
      skillCatalog().catch(() => []),
      listAgentProfiles().catch(() => []),
      listGoals().catch(() => []),
      agentPresets().catch(() => []),
      get('/workflows').catch(() => [])
    ])
    modelOptions.value = catalog.models || []
    defaultModel.value = catalog.default || ''
    modelConfigured.value = !!catalog.configured
    workspaces.value = granted
    skillCatalogList.value = loadedSkills
    agents.value = loadedAgents
    agentPresetList.value = loadedPresets
    workflowCatalog.value = loadedWorkflows
    goals.value = loadedGoals
    if (!selectedModel.value) selectedModel.value = catalog.default || 'local'
  } catch {
    modelOptions.value = []
  }
}

function pickFiles(folder = false) {
  if (uploading.value || running.value) return
  capabilityOpen.value = false
  workspaceOpen.value = false
  const target = folder ? folderInput.value : fileInput.value
  target?.click()
}

async function onFilesSelected(event) {
  const files = [...(event.target.files || event.dataTransfer?.files || [])]
  event.target.value = ''
  if (!files.length || !currentSession.value || uploading.value) return
  uploading.value = true
  try {
    const result = await uploadChatFiles(currentSession.value.id, files)
    attachments.value.push(...(result.attachments || []))
    if (result.skipped) showNotice(`${result.skipped} 个敏感或超量文件已跳过`)
  } catch (e) {
    showNotice(`上传失败：${e.message}`)
  } finally {
    uploading.value = false
  }
}

async function removeAttachmentGroup(group) {
  attachments.value = attachments.value.filter(item => !group.ids.includes(item.id))
  if (!currentSession.value) return
  try {
    await deleteChatUploads(currentSession.value.id, group.ids)
  } catch (e) {
    showNotice(`移除附件失败：${e.message}`)
    await loadChatContext()
  }
}

async function discardAttachments() {
  const ids = attachments.value.map(item => item.id)
  const sessionId = currentSession.value?.id
  attachments.value = []
  if (ids.length && sessionId) {
    try { await deleteChatUploads(sessionId, ids) } catch { /* 已从本次输入移除 */ }
  }
}

async function chooseLocalWorkspace() {
  if (workspaceBusy.value) return
  workspaceBusy.value = true
  try {
    const result = await chooseWorkspace()
    if (result.path) workspacePath.value = result.path
  } catch (e) {
    showNotice(`选择目录失败：${e.message}`)
  } finally {
    workspaceBusy.value = false
  }
}

async function addWorkspace() {
  const path = workspacePath.value.trim()
  if (!path || workspaceBusy.value) return
  if (workspaceAccess.value === 'write' && !workspaceConfirm.value) {
    showNotice('请先确认：允许智能体在每次审批后写入此目录')
    return
  }
  workspaceBusy.value = true
  const grantedAccess = workspaceAccess.value
  try {
    const created = await grantWorkspace(path, grantedAccess)
    workspaces.value = [...workspaces.value.filter(item => item.id !== created.id), created]
    workspacePath.value = ''
    workspaceConfirm.value = false
    workspaceAccess.value = 'read'
    showNotice(grantedAccess === 'write' ? '已授予编辑权限，写入仍需逐次确认' : '已授予目录只读权限')
  } catch (e) {
    showNotice(`目录授权失败：${e.message}`)
  } finally {
    workspaceBusy.value = false
  }
}

async function changeWorkspaceAccess(item, access) {
  if (workspaceBusy.value || item.access === access) return
  if (access === 'write' && !window.confirm(`允许智能体在每次审批后写入「${item.path}」吗？`)) return
  workspaceBusy.value = true
  try {
    const updated = await setWorkspaceAccess(item.id, access)
    workspaces.value = workspaces.value.map(entry => entry.id === updated.id ? updated : entry)
  } catch (e) {
    showNotice(`权限更新失败：${e.message}`)
  } finally {
    workspaceBusy.value = false
  }
}

async function deleteWorkspace(item) {
  workspaceBusy.value = true
  try {
    await removeWorkspace(item.id)
    workspaces.value = workspaces.value.filter(entry => entry.id !== item.id)
  } catch (e) {
    showNotice(`移除目录失败：${e.message}`)
  } finally {
    workspaceBusy.value = false
  }
}

async function loadSessions() {
  sessions.value = await chatSessions()
  if (currentSession.value) {
    const current = sessions.value.find(s => s.id === currentSession.value.id)
    if (current) currentSession.value = current
  }
}

async function loadMessages(sessionId) {
  const rows = await chatSessionMessages(sessionId)
  items.value = rows.map(m => ({
    kind: m.role, text: m.content, skillId: m.skill_id || '', channel: m.channel || ''
  }))
  scrollBottom()
}

async function selectSession(session) {
  if (running.value || uploading.value || session.id === currentSession.value?.id) return
  await discardAttachments()
  currentSession.value = session
  localStorage.setItem('fi-chat-session', session.id)
  capabilityOpen.value = false
  workspaceOpen.value = false
  mobileSessionsOpen.value = false
  try {
    await loadMessages(session.id)
  } catch (e) {
    showNotice(`读取会话失败：${e.message}`)
  }
}

async function newConversation() {
  if (running.value || uploading.value) return
  await discardAttachments()
  try {
    const session = await createChatSession()
    sessions.value.unshift(session)
    await selectSession(session)
    input.value = ''
    workspaceOpen.value = false
    mobileSessionsOpen.value = false
    nextTick(() => composerEl.value?.focus())
  } catch (e) {
    showNotice(`创建会话失败：${e.message}`)
  }
}

function beginRename(session) {
  if (!session || running.value || uploading.value || sessionActionBusy.value) return
  renameTarget.value = session
  renameDraft.value = session.title
  nextTick(() => {
    renameInput.value?.focus()
    renameInput.value?.select()
  })
}

function cancelRename() {
  if (renameBusy.value) return
  renameTarget.value = null
  renameDraft.value = ''
}

async function saveRename() {
  const target = renameTarget.value
  const title = renameDraft.value.trim()
  if (!target || !title || renameBusy.value) return
  renameBusy.value = true
  try {
    const updated = await renameChatSession(target.id, title)
    sessions.value = sessions.value.map(session => session.id === updated.id ? updated : session)
    if (currentSession.value?.id === updated.id) currentSession.value = updated
    renameTarget.value = null
    renameDraft.value = ''
    showNotice('会话名称已更新')
  } catch (e) {
    showNotice(`重命名失败：${e.message}`)
  } finally {
    renameBusy.value = false
  }
}

async function deleteConversation(session) {
  if (!session || running.value || uploading.value || sessionActionBusy.value) return
  if (!window.confirm(`删除「${session.title}」？对话记录和附件将永久移除，此操作无法撤销。`)) return
  sessionActionBusy.value = true
  try {
    await deleteChatSession(session.id)
    const wasCurrent = currentSession.value?.id === session.id
    sessions.value = sessions.value.filter(item => item.id !== session.id)
    if (renameTarget.value?.id === session.id) cancelRename()
    if (wasCurrent) {
      currentSession.value = null
      items.value = []
      attachments.value = []
      localStorage.removeItem('fi-chat-session')
      if (sessions.value.length) await selectSession(sessions.value[0])
      else await newConversation()
    }
    showNotice('对话已删除')
  } catch (e) {
    showNotice(`删除失败：${e.message}`)
  } finally {
    sessionActionBusy.value = false
  }
}

function toggleOrdering() {
  if (running.value || uploading.value || sessionActionBusy.value) return
  ordering.value = !ordering.value
  dragSessionId.value = ''
  dragOverSessionId.value = ''
}

async function moveSession(session, direction) {
  if (orderingBusy.value || running.value) return
  const index = sessions.value.findIndex(item => item.id === session.id)
  const target = index + direction
  if (index < 0 || target < 0 || target >= sessions.value.length) return
  const next = [...sessions.value]
  next.splice(index, 1)
  next.splice(target, 0, session)
  sessions.value = next
  orderingBusy.value = true
  try {
    sessions.value = await reorderChatSessions(next.map(item => item.id))
    const current = sessions.value.find(item => item.id === currentSession.value?.id)
    if (current) currentSession.value = current
  } catch (e) {
    await loadSessions()
    showNotice(`排序保存失败：${e.message}`)
  } finally {
    orderingBusy.value = false
  }
}

function onSessionDragStart(event, session) {
  if (!ordering.value || orderingBusy.value) return
  dragSessionId.value = session.id
  dragOverSessionId.value = ''
  event.dataTransfer.effectAllowed = 'move'
  event.dataTransfer.setData('text/plain', session.id)
}

async function onSessionDrop(event, target) {
  event.preventDefault()
  const sourceId = dragSessionId.value || event.dataTransfer.getData('text/plain')
  dragSessionId.value = ''
  dragOverSessionId.value = ''
  if (!sourceId || sourceId === target.id || orderingBusy.value) return
  const source = sessions.value.find(item => item.id === sourceId)
  if (!source) return
  const targetIndex = sessions.value.findIndex(item => item.id === target.id)
  const next = [...sessions.value]
  next.splice(next.findIndex(item => item.id === sourceId), 1)
  next.splice(targetIndex, 0, source)
  sessions.value = next
  orderingBusy.value = true
  try {
    sessions.value = await reorderChatSessions(next.map(item => item.id))
    const current = sessions.value.find(item => item.id === currentSession.value?.id)
    if (current) currentSession.value = current
  } catch (e) {
    await loadSessions()
    showNotice(`排序保存失败：${e.message}`)
  } finally {
    orderingBusy.value = false
  }
}

async function send(text) {
  const msg = (text ?? input.value).trim()
  const pendingAttachments = [...attachments.value]
  const attachmentIds = pendingAttachments.map(item => item.id)
  if ((!msg && !attachmentIds.length) || running.value || uploading.value || !currentSession.value) return
  const displayText = msg || `请查看我上传的 ${attachmentGroups.value.length} 项内容。`
  const model = selectedModel.value
  const effort = reasoningEffort.value
  const requestSkillId = activeSkillId.value
  const requestChannel = activeChannel.value
  persistChatOptions()
  input.value = ''
  attachments.value = []
  capabilityOpen.value = false
  workspaceOpen.value = false
  busy.value = true
  setMood('working')
  items.value.push({ kind: 'user', text: displayText, skillId: requestSkillId, channel: requestChannel })

  const assistant = {
    kind: 'assistant', text: '', thinking: [], tools: [], plan: '', task: null, phase: '', round: 0, maxRounds: 0,
    model, reasoningEffort: effort, startedAt: Date.now(), endedAt: null,
    skillId: requestSkillId, channel: requestChannel,
    context: null, metrics: null, requestId: '', failed: false
  }
  items.value.push(assistant)
  let sawApproval = false
  abortController = new AbortController()
  scrollBottom()

  try {
    for await (const ev of chatStream(displayText, {
      sessionId: currentSession.value.id,
      signal: abortController.signal,
      model,
      reasoningEffort: effort,
      attachmentIds,
      skillId: requestSkillId,
      channel: requestChannel
    })) {
      if (ev.request_id) assistant.requestId = ev.request_id
      if (ev.type === 'agent_start') {
        assistant.model = ev.model || model
        assistant.reasoningEffort = ev.reasoning_effort || effort
        assistant.maxRounds = ev.max_rounds || 0
        assistant.phase = 'planning'
      } else if (ev.type === 'status') {
        assistant.phase = ev.phase || assistant.phase
        assistant.round = ev.round || assistant.round
        scrollBottom()
      } else if (ev.type === 'plan') {
        assistant.plan = ev.text || ''
        assistant.round = ev.round || assistant.round
        scrollBottom()
      } else if (ev.type === 'plan_confirm') {
        assistant.task = {
          id: ev.task_id, title: ev.title, goal: ev.goal, steps: ev.steps || [], status: ev.status
        }
        if (!assistant.text) assistant.text = `计划已保存，共 ${assistant.task.steps.length} 步。授权后小聚才会开始执行。`
        assistant.phase = 'done'
        scrollBottom()
      } else if (ev.type === 'round_start') {
        assistant.round = ev.round || assistant.round
        assistant.maxRounds = ev.max_rounds || assistant.maxRounds
        if (ev.context) assistant.context = ev.context
      } else if (ev.type === 'round_end') {
        assistant.round = ev.round || assistant.round
      } else if (ev.type === 'delta') { assistant.text += ev.text; scrollBottom() }
      else if (ev.type === 'thinking') assistant.thinking.push(ev.text)
      else if (ev.type === 'thinking_done') assistant.phase = assistant.phase === 'planning' ? 'finalizing' : assistant.phase
      else if (ev.type === 'tool_start') {
        assistant.tools.push({ name: ev.name, args: ev.args, risk: ev.risk, ok: null, result: '' })
        scrollBottom()
      } else if (ev.type === 'tool_end') {
        const tool = assistant.tools.find(x => x.name === ev.name && x.ok === null)
        if (tool) { tool.ok = ev.ok; tool.result = ev.result }
        scrollBottom()
      } else if (ev.type === 'approval') {
        sawApproval = true
        approval.value = ev
        approvalChoice.value = 'deny'
        deciding.value = false
        setMood('waiting')
        scrollBottom()
        nextTick(() => approvalEl.value?.focus())
      } else if (ev.type === 'approval_resolved') {
        if (approval.value && approval.value.id === ev.id) approval.value = null
        setMood(ev.decision === 'approve' ? 'working' : 'error')
      } else if (ev.type === 'error') {
        assistant.failed = true
        assistant.text += `${assistant.text ? '\n' : ''}${ev.message}`
      } else if (ev.type === 'done') {
        if (ev.task_id && !assistant.task) assistant.task = { id: ev.task_id, title: assistant.plan || '协作计划', steps: [] }
        if (!assistant.text) assistant.text = ev.content
        assistant.model = ev.model || assistant.model
        assistant.round = ev.rounds ?? assistant.round
        assistant.metrics = ev.metrics || null
        assistant.failed = !!ev.error
        assistant.phase = 'done'
        assistant.endedAt = Date.now()
      }
    }
    if (!assistant.text) assistant.text = '已处理完成。'
  } catch (e) {
    if (e.name !== 'AbortError') {
      assistant.failed = true
      assistant.text += `${assistant.text ? '\n' : ''}连接本地服务失败：${e.message}`
    } else {
      assistant.failed = true
      if (!assistant.text) assistant.text = '已停止，本轮结果未完整生成。'
    }
  } finally {
    assistant.endedAt = Date.now()
    for (const tool of assistant.tools) {
      if (tool.ok === null) {
        tool.ok = false
        tool.result = '执行已中断'
      }
    }
    busy.value = false
    abortController = null
    setMood(sawApproval ? 'idle' : 'happy')
    setTimeout(() => setMood('idle'), 2200)
    try { await loadSessions() } catch { /* 保留当前会话视图 */ }
    scrollBottom()
  }
}

async function authorizeTask(message) {
  if (!message.task || message.authorizing) return
  message.authorizing = true
  try {
    await authorizeWorkTask(message.task.id)
    message.task.status = 'running'
    message.text += '\n\n已授权，小聚正在工作台按步骤执行。'
    goTab('tasks')
  } catch (e) {
    showNotice(`启动计划失败：${e.message}`)
  } finally {
    message.authorizing = false
  }
}

function stop() {
  const requestId = assistantRequestId()
  abortController?.abort()
  if (requestId) cancelChat(requestId).catch(() => {})
}
function assistantRequestId() {
  return [...items.value].reverse().find(item => item.kind === 'assistant' && !item.endedAt)?.requestId || ''
}

async function decide(decision) {
  if (!approval.value || deciding.value) return
  deciding.value = true
  approvalChoice.value = decision
  try {
    await post(`/approvals/${approval.value.id}/decision`, { decision })
  } catch (e) {
    deciding.value = false
    showNotice(`审批提交失败：${e.message}`)
  }
}

function onApprovalKeydown(e) {
  if (!approval.value || deciding.value) return
  if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
    approvalChoice.value = approvalChoice.value === 'deny' ? 'approve' : 'deny'
    e.preventDefault()
  } else if (e.key === 'Enter') {
    e.preventDefault()
    decide(approvalChoice.value)
  } else if (e.key === 'Escape') {
    e.preventDefault()
    decide('deny')
  }
}

function toggleCapabilities() {
  capabilityOpen.value = !capabilityOpen.value
  workspaceOpen.value = false
  if (capabilityOpen.value) {
    nextTick(() => capabilitySearchEl.value?.focus())
  }
}

function setCapabilityCategory(category) {
  capabilityCategory.value = category
  capabilityQuery.value = ''
  nextTick(() => capabilitySearchEl.value?.focus())
}

function scrollCapabilityResults(event) {
  const list = event.currentTarget
  const unit = event.deltaMode === 1 ? 24 : event.deltaMode === 2 ? list.clientHeight : 1
  event.preventDefault()
  list.scrollTop += event.deltaY * unit
}

function selectCapability(item) {
  if (item.kind === 'workflow') executeWorkflow(item.id)
  else if (item.kind === 'skill') useSkill(item)
  else if (item.kind === 'plugin') usePlugin(item)
  else if (item.kind === 'calendar') openCalendar()
  else if (item.kind === 'knowledge') useKnowledge()
  else if (item.kind === 'workspace') openWorkspaceCapability()
  else if (item.kind === 'agent') openAgentCommand(item.id)
  else if (item.kind === 'preset') enableAgentPreset(item.id)
  else if (item.kind === 'goals') openGoalCommand()
}

function useKnowledge() {
  capabilityOpen.value = false
  input.value = '请检索知识库：'
  nextTick(() => {
    composerEl.value?.focus()
    composerEl.value?.setSelectionRange(input.value.length, input.value.length)
  })
}

function openWorkspaceCapability() {
  capabilityOpen.value = false
  workspaceOpen.value = true
}

async function enableAgentPreset(key) {
  if (commandBusy.value) return
  const preset = agentPresetList.value.find(item => item.key === key)
  if (!preset) return
  commandBusy.value = true
  try {
    const profile = await saveAgentProfile({
      name: preset.name, role: preset.role, instructions: preset.instructions,
      workflow_id: preset.workflow_id, schedule: preset.schedule,
      preset_key: preset.key, accent: preset.accent
    })
    await refreshCommands()
    openAgentCommand(profile.id)
    showNotice(`已启用「${preset.name}」`)
  } catch (e) { showNotice(`启用失败：${e.message}`) }
  finally { commandBusy.value = false }
}

function openAgentCommand(id = '') {
  capabilityOpen.value = false
  workspaceOpen.value = false
  commandOpen.value = true
  commandTab.value = 'agents'
  commandResult.value = null
  commandPrompt.value = ''
  editAgent(id)
}

function openGoalCommand() {
  capabilityOpen.value = false
  workspaceOpen.value = false
  commandOpen.value = true
  commandTab.value = 'goals'
  resetGoalDraft()
}

function editAgent(agent) {
  editingAgentId = agent?.id || null
  agentDraft.value = agent ? {
    name: agent.name, role: agent.role || '', instructions: agent.instructions || '',
    model: agent.model || '', workflow_id: agent.workflow_id || 'daily_brief', accent: agent.accent || '#e98642'
  } : blankAgent()
  commandResult.value = null
  commandPrompt.value = ''
}

function resetGoalDraft() {
  editingGoalId = null
  goalDraft.value = blankGoal()
}

function editGoal(goal) {
  editingGoalId = goal.id
  goalDraft.value = { title: goal.title, progress: goal.progress, note: goal.note || '', status: goal.status }
}

async function refreshCommands() {
  const [loadedAgents, loadedGoals] = await Promise.all([listAgentProfiles(), listGoals()])
  agents.value = loadedAgents
  goals.value = loadedGoals
}

async function saveCommandAgent() {
  if (!agentDraft.value.name.trim() || commandBusy.value) return
  commandBusy.value = true
  try {
    await saveAgentProfile(agentDraft.value, editingAgentId)
    const message = editingAgentId ? '智能体已更新' : '智能体已创建'
    await refreshCommands()
    editAgent()
    showNotice(message)
  } catch (e) { showNotice(`保存失败：${e.message}`) }
  finally { commandBusy.value = false }
}

async function deleteCommandAgent() {
  if (!editingAgentId || commandBusy.value || !window.confirm('删除这个智能体及其运行记录？')) return
  commandBusy.value = true
  try {
    await removeAgentProfile(editingAgentId)
    await refreshCommands()
    editAgent()
    showNotice('智能体已删除')
  } catch (e) { showNotice(`删除失败：${e.message}`) }
  finally { commandBusy.value = false }
}

async function runCommandAgent() {
  if (!editingAgentId || !commandPrompt.value.trim() || commandBusy.value) return
  commandBusy.value = true
  commandResult.value = null
  try {
    const run = await runAgentProfile(editingAgentId, commandPrompt.value.trim())
    commandResult.value = { status: run.status, events: JSON.parse(run.result || '[]') }
    await refreshCommands()
  } catch (e) { showNotice(`运行失败：${e.message}`) }
  finally { commandBusy.value = false }
}

async function saveCommandGoal() {
  if (!goalDraft.value.title.trim() || commandBusy.value) return
  commandBusy.value = true
  try {
    await saveGoal(goalDraft.value, editingGoalId)
    const message = editingGoalId ? '目标已更新' : '目标已创建'
    await refreshCommands()
    resetGoalDraft()
    showNotice(message)
  } catch (e) { showNotice(`保存失败：${e.message}`) }
  finally { commandBusy.value = false }
}

async function deleteCommandGoal(id) {
  if (commandBusy.value || !window.confirm('删除这个目标？')) return
  commandBusy.value = true
  try {
    await removeGoal(id)
    if (editingGoalId === id) resetGoalDraft()
    await refreshCommands()
    showNotice('目标已删除')
  } catch (e) { showNotice(`删除失败：${e.message}`) }
  finally { commandBusy.value = false }
}

async function updateGoalProgress(goal, progress) {
  if (commandBusy.value) return
  commandBusy.value = true
  try {
    await saveGoal({ ...goal, progress, status: progress === 100 ? 'completed' : 'active' }, goal.id)
    await refreshCommands()
  } catch (e) { showNotice(`进度更新失败：${e.message}`) }
  finally { commandBusy.value = false }
}

function openCapabilityManagement() {
  const category = activeCapabilityCategory.value.key
  capabilityOpen.value = false
  if (category === 'commands') openGoalCommand()
  else if (category === 'plugins') usePlugin({ key: 'connectors' })
  else if (category === 'plans' || category === 'skills' || category === 'employees' || category === 'knowledge') {
    const panel = category === 'plans' ? 'builder' : category === 'employees' ? 'employees' : category === 'knowledge' ? 'knowledge' : 'skills'
    sessionStorage.setItem('fi-workbench-panel', panel)
    goTab('workbench')
  } else if (category === 'calendar') goTab('calendar')
}

async function executeWorkflow(id) {
  if (running.value || !currentSession.value) return
  capabilityOpen.value = false
  workspaceOpen.value = false
  workflowRunning.value = true
  setMood('working')
  try {
    const result = await runWorkflow(id, currentSession.value.id)
    items.value.push({ kind: 'workflow', run: result })
    try { await loadSessions() } catch { /* 保留当前工作流结果 */ }
    scrollBottom()
  } catch (e) {
    showNotice(`工作流执行失败：${e.message}`)
  } finally {
    workflowRunning.value = false
    setMood('happy')
    setTimeout(() => setMood('idle'), 1800)
  }
}

function useSkill(skill) {
  capabilityOpen.value = false
  activeSkillId.value = activeSkillId.value === skill.id ? '' : skill.id
  if (!activeSkillId.value) return
  input.value = skill.prompt || ''
  nextTick(() => {
    composerEl.value?.focus()
    composerEl.value?.setSelectionRange(input.value.length, input.value.length)
  })
}

function usePlugin(plugin) {
  capabilityOpen.value = false
  if (plugin.key === 'connectors') return goTab('connectors')
  if (connectorByKey.value.get(plugin.key)?.configured) {
    activeChannel.value = activeChannel.value === plugin.key ? '' : plugin.key
    if (!activeChannel.value) return
    input.value = `帮我检索${plugin.title}最近的重要消息，并给出原文出处。`
    nextTick(() => composerEl.value?.focus())
    return
  }
  goTab('connectors')
  showNotice(`请先连接${plugin.title}，再回来使用这个插件。`)
}

async function openCalendar() {
  capabilityOpen.value = false
  calendarOpen.value = true
  calendarLoading.value = true
  try {
    calendarItems.value = await get('/schedule')
  } catch (e) {
    showNotice(`读取日程失败：${e.message}`)
  } finally {
    calendarLoading.value = false
  }
}

async function openSource(message) {
  const source = message.channel_key ? message : { ...message, channel_key: message.channel }
  showNotice(await openMessageSource(source))
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text)
    showNotice('已复制')
  } catch {
    showNotice('当前浏览器无法访问剪贴板')
  }
}

function toolLabel(name) {
  return TOOL_LABELS[name] || name
}

function compactToolSummary(tool) {
  const args = tool.args || {}
  if (tool.name === 'search_messages') return args.query ? `检索「${excerpt(args.query, 28)}」` : '检索聚合消息'
  if (tool.name === 'list_schedule') return '读取近期日程'
  if (tool.name === 'create_schedule') return args.title ? `创建「${excerpt(args.title, 24)}」` : '创建日程'
  if (tool.name === 'update_schedule') return args.title ? `更新「${excerpt(args.title, 24)}」` : '更新日程'
  if (tool.name === 'delete_schedule') return '忽略指定日程'
  if (tool.name === 'save_draft') return args.title ? `保存「${excerpt(args.title, 24)}」` : '保存草稿'
  if (tool.name === 'list_workspace') return args.path || '列出已授权目录'
  if (tool.name === 'read_workspace_file') return args.path || '读取工作区文件'
  if (tool.name === 'write_workspace_file') return args.path || '写入工作区文件'
  if (tool.name === 'read_attachment') return `读取附件 #${args.id || ''}`
  return excerpt(formatToolText(args), 44) || toolLabel(tool.name)
}

function processHeading(message) {
  const roundText = message.round ? `第 ${message.round} 轮` : ''
  if (!message.endedAt && message.phase && message.phase !== 'done') {
    return `${PHASE_LABELS[message.phase] || '自主处理中'}${roundText ? ` · ${roundText}` : ''}`
  }
  const failed = message.failed || message.tools?.some(t => t.ok === false)
  const steps = message.tools?.length || 0
  return `${failed ? '执行完成' : '已处理'} · ${steps} 个步骤${roundText ? ` · ${roundText}` : ''}`
}

function processSeconds(message) {
  if (!message.startedAt || !message.endedAt) return ''
  return Math.max(1, Math.round((message.endedAt - message.startedAt) / 1000))
}

function autoGrow() {
  const el = composerEl.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 144)}px`
}

function onComposerKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault()
    send()
  }
}

function onGlobalKeydown(e) {
  if (e.key !== 'Escape' || approval.value) return
  capabilityOpen.value = false
  workspaceOpen.value = false
  calendarOpen.value = false
  mobileSessionsOpen.value = false
  if (renameTarget.value) cancelRename()
}

const speechSupported = 'webkitSpeechRecognition' in window || 'SpeechRecognition' in window
const listening = ref(false)
const rec = ref(null)
let speechBase = ''
let speechFinal = ''
let speechFailed = false

function speak() {
  const recognition = rec.value
  if (recognition && listening.value) {
    recognition.stop()
    return
  }
  const R = window.SpeechRecognition || window.webkitSpeechRecognition
  if (!R) {
    showNotice('当前浏览器不支持语音识别，请使用 Chrome 或 Edge')
    return
  }
  if (!rec.value) {
    rec.value = new R()
    rec.value.lang = 'zh-CN'
    rec.value.continuous = false
    rec.value.interimResults = true
    rec.value.onstart = () => { listening.value = true }
    rec.value.onresult = (event) => {
      let interim = ''
      for (let index = event.resultIndex; index < event.results.length; index += 1) {
        const transcript = event.results[index][0].transcript
        if (event.results[index].isFinal) speechFinal += transcript
        else interim += transcript
      }
      input.value = [speechBase, speechFinal, interim].filter(Boolean).join(' ')
      autoGrow()
    }
    rec.value.onerror = (event) => {
      speechFailed = true
      const errors = {
        'not-allowed': '语音权限未开启，请在浏览器地址栏允许麦克风',
        'service-not-allowed': '浏览器语音服务不可用，请检查系统麦克风权限',
        'audio-capture': '未检测到可用麦克风',
        'network': '语音服务网络异常，请稍后重试',
        'no-speech': '没有听到语音，请再试一次'
      }
      showNotice(errors[event.error] || `语音识别失败：${event.error}`)
    }
    rec.value.onend = () => {
      listening.value = false
      if (!speechFailed && speechFinal.trim()) send()
    }
  }
  speechBase = input.value.trim()
  speechFinal = ''
  speechFailed = false
  try {
    rec.value.start()
  } catch {
    listening.value = false
    showNotice('语音识别正在启动，请稍候再试')
  }
}

onMounted(async () => {
  window.addEventListener('keydown', onGlobalKeydown)
  input.value = localStorage.getItem('fi-chat-draft') || ''
  localStorage.removeItem('fi-chat-draft')
  const requestedSkill = localStorage.getItem('fi-chat-skill') || ''
  if (requestedSkill) {
    activeSkillId.value = requestedSkill
    localStorage.removeItem('fi-chat-skill')
  }
  try {
    const [, loadedConnectors] = await Promise.all([loadSessions(), get('/connectors')])
    loadChatContext()
    connectors.value = loadedConnectors
    const loadedSessions = sessions.value
    const savedId = localStorage.getItem('fi-chat-session')
    const saved = loadedSessions.find(s => s.id === savedId)
    if (saved) currentSession.value = saved
    else if (loadedSessions[0]) currentSession.value = loadedSessions[0]
    else currentSession.value = await createChatSession()
    if (currentSession.value) {
      localStorage.setItem('fi-chat-session', currentSession.value.id)
      await loadMessages(currentSession.value.id)
    }
    await loadSessions()
  } catch (e) {
    showNotice(`对话服务暂不可用：${e.message}`)
  }
  scrollBottom()
})

onUnmounted(() => {
  window.removeEventListener('keydown', onGlobalKeydown)
  abortController?.abort()
  clearTimeout(noticeTimer)
  rec.value?.abort()
})
</script>

<template>
  <div class="chat-workspace" :class="{ 'ordering-sessions': ordering, 'session-drawer-open': mobileSessionsOpen }">
    <button v-if="mobileSessionsOpen" class="session-drawer-backdrop" aria-label="关闭会话列表" @click="mobileSessionsOpen=false" />
    <aside class="session-rail" aria-label="对话会话">
      <div class="rail-head">
        <div class="rail-heading">
          <span class="rail-label">工作空间</span>
          <small>{{ sessions.length }} 个会话</small>
        </div>
        <button class="new-chat" title="新对话" :disabled="running || sessionActionBusy" @click="newConversation">
          <span class="new-plus">+</span><span class="new-label">新对话</span>
        </button>
      </div>
      <div class="session-section-label">
        <span>{{ ordering ? '拖动或使用箭头排序' : '最近对话' }}</span>
        <button class="session-order-toggle" type="button" :disabled="running || sessionActionBusy"
          @click="toggleOrdering">{{ ordering ? '完成' : '整理' }}</button>
      </div>
      <div class="session-list">
        <div v-for="(session, index) in sessions" :key="session.id"
          class="session-item" :class="{ on: session.id === currentSession?.id, 'drag-over': dragOverSessionId === session.id }"
          :draggable="ordering && !orderingBusy && !running"
          @dragstart="onSessionDragStart($event, session)"
          @dragover.prevent="dragOverSessionId = session.id"
          @drop.prevent="onSessionDrop($event, session)"
          @dragend="dragSessionId=''; dragOverSessionId=''">
          <span v-if="ordering" class="drag-handle" title="拖动排序">⠿</span>
          <button class="session-select" :disabled="running || sessionActionBusy" @click="selectSession(session)">
            <span class="session-mark">{{ session.title.slice(0, 1) }}</span>
            <span class="session-copy">
              <b>{{ session.title }}</b>
              <small><time class="time-pill">{{ formatSessionTime(session.updated_at) }}</time><i v-if="session.message_count"> · {{ session.message_count }} 条</i></small>
            </span>
            <span class="session-active" />
          </button>
          <div v-if="ordering" class="session-order-actions">
            <button type="button" title="上移" aria-label="上移对话" :disabled="index === 0 || orderingBusy"
              @click="moveSession(session, -1)">↑</button>
            <button type="button" title="下移" aria-label="下移对话" :disabled="index === sessions.length - 1 || orderingBusy"
              @click="moveSession(session, 1)">↓</button>
          </div>
          <div v-else class="session-row-actions">
            <button type="button" title="重命名" aria-label="重命名对话" :disabled="sessionActionBusy"
              @click="beginRename(session)">✎</button>
            <button type="button" title="删除" aria-label="删除对话" :disabled="sessionActionBusy"
              @click="deleteConversation(session)">×</button>
          </div>
        </div>
        <p v-if="!sessions.length" class="rail-empty">还没有历史对话</p>
      </div>
      <div class="agent-mini">
        <Mascot mood="idle" :size="32" />
        <div class="session-copy"><b>小聚</b><small>本地消息智能体</small></div>
        <span class="online-dot" />
      </div>
    </aside>

    <section class="conversation">
      <header class="conversation-head">
        <div class="conversation-title">
          <button class="mobile-sessions" title="管理对话" aria-label="管理对话" @click="mobileSessionsOpen=true">☷</button>
          <button class="mobile-new" title="新对话" :disabled="running" @click="newConversation">+</button>
          <div class="title-copy">
            <h2>{{ currentTitle }}</h2>
            <p>{{ currentMeta }}</p>
          </div>
          <span class="agent-pill" :class="{ autonomous: selectedModel !== 'local' }"><span />{{ agentPillLabel }}</span>
        </div>
        <div class="head-actions">
          <div v-if="currentSession" class="conversation-manage">
            <button type="button" title="重命名对话" aria-label="重命名当前对话"
              :disabled="running || sessionActionBusy" @click="beginRename(currentSession)">✎</button>
            <button type="button" title="删除对话" aria-label="删除当前对话"
              :disabled="running || sessionActionBusy" @click="deleteConversation(currentSession)">×</button>
          </div>
          <span class="context-pill" :title="contextText"><i />{{ contextText }}</span>
          <button class="calendar-link" @click="openCalendar"><span>历</span>查看日程</button>
        </div>
      </header>

      <div ref="listEl" class="messages">
        <div v-if="!items.length" class="welcome">
          <div class="welcome-top">
            <div class="welcome-mark"><Mascot mood="happy" :size="62" /></div>
            <div><p class="eyebrow">FOCUSIN AGENT</p><span class="ready-label"><i />小聚正在待命</span></div>
          </div>
          <h1>把注意力留给<br class="desktop-break" />真正重要的事。</h1>
          <p class="welcome-desc">我会基于你已订阅的消息与日程自主规划：选择工具、检查结果、继续追问，直到信息足够。先给结论，再给出处；外发内容只起草，不代发。</p>
          <div class="context-strip">
            <span class="context-strip-label">当前上下文</span>
            <b>{{ contextText }}</b>
            <span>仅读取你手动订阅的会话</span>
          </div>
          <div class="quick">
            <button v-for="(q, index) in QUICK" :key="q" class="quick-item" @click="send(q)">
              <span class="quick-index">0{{ index + 1 }}</span>
              <span>{{ q }}</span><i>↗</i>
            </button>
          </div>
        </div>

        <template v-for="(m, i) in items" :key="i">
          <div v-if="m.kind === 'user'" class="user-message-stack">
            <div v-if="m.skillId || m.channel" class="user-references">
              <span v-if="m.skillId" class="reference-chip skill-reference"><i>技</i>{{ skillTitle(m.skillId) }}</span>
              <span v-if="m.channel" class="reference-chip plugin-reference"><i>接</i>{{ channelTitle(m.channel) }}</span>
            </div>
            <div class="bub user-bub"><RichText :text="m.text" /></div>
          </div>

          <div v-else-if="m.kind === 'workflow'" class="workflow-card card">
            <div class="workflow-head">
              <span class="workflow-glyph">{{ availableWorkflows.find(w => w.id === m.run.workflow_id)?.glyph || '自' }}</span>
              <div><p class="eyebrow">自动化工作流</p><h3>{{ humanText(m.run.title) }}</h3></div>
              <span class="done-pill">已完成</span>
            </div>
            <p class="workflow-summary">{{ humanText(m.run.summary) }}</p>
            <ol class="run-steps">
              <li v-for="(step, j) in m.run.steps" :key="j">
                <span class="step-check">✓</span><b>{{ humanText(step.name) }}</b><small>{{ humanText(step.detail) }}</small>
              </li>
            </ol>
            <div v-if="m.run.data?.messages?.length" class="wf-findings">
              <p class="section-label">优先关注</p>
              <button v-for="message in m.run.data.messages.slice(0, 4)" :key="message.id"
                class="finding" @click="openSource(message)">
                <span class="finding-source">{{ CHANNEL_LABELS[message.channel] || message.channel }} · {{ humanText(message.title) }}</span>
                <b>{{ excerpt(message.text) }}</b>
                <small><time class="time-pill">{{ formatEventTime(message.ts) }}</time><span> · {{ humanText(message.sender) }}</span></small>
              </button>
            </div>
            <div v-if="m.run.data?.schedule?.length" class="wf-schedule">
              <p class="section-label">最近日程</p>
              <div v-for="event in m.run.data.schedule.slice(0, 3)" :key="event.id">
                <time class="time-pill">{{ formatEventTime(event.start_at) }}</time><span>{{ humanText(event.title) }}</span>
              </div>
            </div>
          </div>

          <div v-else class="assistant-turn">
            <div class="assistant-meta">
              <Mascot mood="idle" :size="30" />
              <div><b>小聚</b><span>消息智能体</span></div>
              <span class="model-badge" :title="modelModeLabel">{{ m.model === 'local' ? '本地规则' : (m.model || selectedModel) }}</span>
              <span v-if="m.skillId" class="skill-badge" :title="`本次调用：${skillTitle(m.skillId)}`"><i>技</i>{{ skillTitle(m.skillId) }}</span>
              <span v-if="m.channel" class="skill-badge plugin-badge" :title="`本次渠道：${channelTitle(m.channel)}`"><i>接</i>{{ channelTitle(m.channel) }}</span>
              <span v-if="m.model !== 'local'" class="effort-badge">{{ EFFORT_LABELS[m.reasoningEffort] || '标准' }}思考</span>
              <span v-if="!m.endedAt && m.phase" class="turn-state"><i />{{ PHASE_LABELS[m.phase] || '自主处理中' }}</span>
              <span v-else-if="m.text" class="turn-state done">已完成</span>
            </div>
            <div class="assistant-content">
              <div v-if="m.plan" class="agent-plan">
                <span>执行计划</span><b>{{ m.plan }}</b>
              </div>
              <div v-if="m.task" class="plan-confirm">
                <div class="plan-confirm-head"><span>协作计划</span><b>{{ m.task.title }}</b><em>等待授权</em></div>
                <p v-if="m.task.goal">{{ m.task.goal }}</p>
                <ol v-if="m.task.steps?.length"><li v-for="(step, index) in m.task.steps" :key="step.id || index">{{ step.title }}</li></ol>
                <div class="plan-confirm-foot"><small>授权后才会执行；写操作仍逐次审批。</small><button class="btn" @click="goTab('tasks')">查看工作台</button><button class="btn btn-brand" :disabled="m.authorizing || m.task.status !== 'awaiting_authorization'" @click="authorizeTask(m)">{{ m.authorizing ? '启动中…' : '授权并开始' }}</button></div>
              </div>
              <div v-if="m.tools?.length" class="process-panel">
                <details class="process" :open="!m.endedAt">
                  <summary>
                    <span class="process-caret">⌄</span>
                    <span class="process-status" :class="{ failed: m.tools.some(t => t.ok === false) }">
                      <i v-if="m.tools.some(t => t.ok === null) && !m.endedAt" class="process-spinner" />
                      <i v-else>✓</i>
                    </span>
                    <b>{{ processHeading(m) }}</b>
                    <span v-if="m.maxRounds > 1" class="process-budget">最多 {{ m.maxRounds }} 轮</span>
                    <span v-if="processSeconds(m)" class="process-time">{{ processSeconds(m) }} 秒</span>
                  </summary>
                  <div class="process-body">
                    <div v-for="(t, j) in m.tools" :key="'t' + j" class="process-row" :class="{ failed: t.ok === false }"
                      :title="formatToolText(t.args)">
                      <span class="process-check"><i v-if="t.ok === true">✓</i><i v-else-if="t.ok === false">!</i><i v-else class="process-spinner" /></span>
                      <span class="process-name">{{ toolLabel(t.name) }}</span>
                      <span class="process-command">{{ compactToolSummary(t) }}</span>
                      <em>{{ t.ok === null ? '运行中' : t.ok ? '已完成' : '失败' }}</em>
                    </div>
                  </div>
                </details>
              </div>

              <div v-if="m.context || m.metrics" class="run-context">
                <span><b>本轮上下文</b><i v-if="m.context">{{ m.context.total.toLocaleString() }} 字符</i><i v-else>本地规则模式</i></span>
                <span v-if="m.metrics"><b>模型用量</b><i>{{ m.metrics.usage_reported ? `${m.metrics.input_tokens ?? 0} 输入 / ${m.metrics.output_tokens ?? 0} 输出` : '模型未上报' }}</i></span>
                <span v-if="m.metrics?.avg_ttft_ms != null"><b>首字延迟</b><i>{{ m.metrics.avg_ttft_ms }} ms</i></span>
                <small v-if="m.context">字符是本地实际长度，不等于 Token。</small>
              </div>

              <details v-if="m.thinking?.length" class="think" :open="!m.endedAt">
                <summary><span class="think-glyph">⠿</span>{{ m.endedAt ? '已完成思考' : '思考中…' }} <span>{{ m.thinking.length }} 步</span><i>⌄</i></summary>
                <div class="think-body"><p v-for="(t, j) in m.thinking" :key="j">{{ t }}</p></div>
              </details>

              <div v-if="m.tools?.some(t => t.ok === null && t.risk !== 'safe')" class="wait-approval">
                <span>!</span>有操作正在等待你的确认，批准前不会执行。
              </div>
              <div v-if="m.text" class="bot-answer" :class="{ streaming: !m.endedAt }">
                <template v-for="(block, blockIndex) in answerBlocks(m.text)" :key="blockIndex">
                  <p v-if="block.type === 'paragraph'" class="answer-paragraph"><RichText :text="block.text" /></p>
                  <h4 v-else-if="block.type === 'heading'" class="answer-heading" :class="'level-' + block.level"><RichText :text="block.text" /></h4>
                  <hr v-else-if="block.type === 'divider'" class="answer-divider" />
                  <blockquote v-else-if="block.type === 'quote'" class="answer-quote"><RichText :text="block.text" /></blockquote>
                  <pre v-else-if="block.type === 'code'" class="answer-code"><code>{{ block.text }}</code></pre>
                  <div v-else-if="block.type === 'table'" class="answer-table-wrap">
                    <table class="answer-table">
                      <thead><tr><th v-for="(cell, cellIndex) in block.headers" :key="cellIndex"><RichText :text="cell" /></th></tr></thead>
                      <tbody><tr v-for="(row, rowIndex) in block.rows" :key="rowIndex"><td v-for="(cell, cellIndex) in row" :key="cellIndex"><RichText :text="cell" /></td></tr></tbody>
                    </table>
                  </div>
                  <div v-else-if="block.type === 'list'" class="answer-list" :class="{ ordered: block.ordered }">
                    <div v-for="(entry, entryIndex) in block.items" :key="entryIndex" class="answer-list-item">
                      <span class="answer-list-marker">{{ block.ordered ? `${entryIndex + 1}.` : '•' }}</span>
                      <p><RichText :text="entry" /></p>
                    </div>
                  </div>
                  <div v-else class="answer-schedule">
                    <article v-for="entry in block.items" :key="entry.id || `${entry.date}-${entry.time}-${entry.title}`" class="answer-schedule-item">
                      <div class="answer-item-meta">
                        <time class="time-pill">{{ entry.date }} {{ entry.time }}</time>
                        <span v-if="entry.status" class="answer-status" :class="entry.status === '已确认' ? 'confirmed' : 'pending'">
                          {{ entry.status }}
                        </span>
                      </div>
                      <div class="answer-item-body">
                        <h4>{{ entry.title }}</h4>
                        <p v-if="entry.source" class="answer-source"><span>依据</span>{{ entry.source }}</p>
                      </div>
                    </article>
                  </div>
                </template>
              </div>
              <div v-if="m.text" class="assistant-actions">
                <span>内容来自本机已订阅上下文</span>
                <button class="copy-btn" title="复制回复" @click="copyText(m.text)">复制回复</button>
              </div>
            </div>
          </div>
        </template>
      </div>

      <div class="composer-wrap">
        <div v-if="capabilityOpen" class="cap-menu card" role="dialog" aria-label="添加并调用能力">
          <aside class="cap-rail">
            <div class="cap-rail-head">
              <Mascot mood="happy" :size="30" />
              <span><b>添加能力</b><small>按需调用 · 授权使用</small></span>
            </div>
            <nav class="cap-nav" aria-label="能力分类">
              <button v-for="category in capabilityCategories" :key="category.key"
                :class="{ active: capabilityCategory === category.key }"
                @click="setCapabilityCategory(category.key)">
                <span class="cap-nav-glyph">{{ category.glyph }}</span>
                <b>{{ category.label }}</b><i>{{ category.count }}</i>
              </button>
            </nav>
            <div class="cap-local"><i />本地规则已启用</div>
          </aside>
          <div class="cap-content">
            <div class="cap-search-row">
              <label class="cap-search">
                <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5" /><path d="m16 16 4 4" /></svg>
                <input ref="capabilitySearchEl" v-model="capabilityQuery" placeholder="搜索 Skill、数字员工、插件、计划或知识库…"
                  aria-label="搜索能力" @keydown.esc="capabilityOpen = false" />
                <button v-if="capabilityQuery" title="清空搜索" aria-label="清空搜索" @click="capabilityQuery = ''">×</button>
              </label>
              <button class="close-btn" title="关闭" aria-label="关闭能力菜单" @click="capabilityOpen = false">×</button>
            </div>
            <div class="cap-content-head">
              <div><h3>{{ capabilityQuery.trim() ? '搜索结果' : activeCapabilityCategory.label }}</h3><p>{{ capabilityQuery.trim() ? `在所有能力中查找“${capabilityQuery.trim()}”` : activeCapabilityCategory.desc }}</p></div>
              <span>{{ capabilityItems.length }} 项</span>
            </div>
            <div class="cap-results" @wheel="scrollCapabilityResults">
              <button v-for="item in capabilityItems" :key="`${item.kind}-${item.id || item.key}`"
                :class="{ selected: item.kind === 'skill' && activeSkillId === item.id || item.kind === 'plugin' && activeChannel === item.key }"
                :disabled="running" @click="selectCapability(item)">
                <ChannelIcon v-if="item.kind === 'plugin'" :channel="item.key" />
                <span v-else class="cap-glyph">{{ item.glyph }}</span>
                <span class="cap-item-copy"><b>{{ item.title }}</b><small>{{ item.desc }}</small></span>
                <span class="cap-item-action">
                  {{ item.kind === 'skill' && activeSkillId === item.id || item.kind === 'plugin' && activeChannel === item.key ? '已选择' : item.hint }}
                </span>
              </button>
              <div v-if="!capabilityItems.length" class="cap-empty-state">
                <span>⌕</span><b>没有找到匹配能力</b><p>换个关键词，或切换左侧分类。</p>
              </div>
            </div>
            <div class="cap-menu-footer">
              <span><i>✓</i>外发只起草，写入需审批</span>
              <button v-if="capabilityManagementLabel" @click="openCapabilityManagement">{{ capabilityManagementLabel }} →</button>
              <span v-else>滚轮浏览 · 点击使用</span>
            </div>
          </div>
        </div>

        <div v-if="commandOpen" class="command-backdrop" @click.self="commandOpen = false">
          <section class="command-panel card" role="dialog" aria-modal="true" aria-labelledby="command-title" @keydown.esc="commandOpen = false">
            <header class="command-header"><div><p class="eyebrow">CHAT COMMANDS</p><h2 id="command-title">命令中心</h2><p>在当前对话中调用智能体、管理长期目标。</p></div><button class="close-btn" aria-label="关闭命令中心" @click="commandOpen = false">×</button></header>
            <nav class="command-tabs" aria-label="命令类型"><button :class="{ on: commandTab === 'agents' }" @click="commandTab = 'agents'">✧ 智能体 <i>{{ agents.length }}</i></button><button :class="{ on: commandTab === 'goals' }" @click="commandTab = 'goals'">◎ 目标 <i>{{ goals.length }}</i></button></nav>
            <section v-if="commandTab === 'agents' && availableAgentPresets.length" class="command-presets"><div><b>内置数字员工</b><small>内置岗位、Prompt 与工作流，点击即可启用</small></div><div class="command-preset-list"><button v-for="preset in availableAgentPresets" :key="preset.key" :disabled="commandBusy" @click="enableAgentPreset(preset.key)"><span :style="{ background: preset.accent || '#e98642' }">{{ preset.glyph || preset.name.slice(0, 1) }}</span><b>{{ preset.name }}</b><small>{{ preset.role }}</small><i>启用</i></button></div></section>
            <div v-if="commandTab === 'agents'" class="command-body agent-command-body">
              <aside class="command-list"><button :class="{ on: !editingAgentId }" @click="editAgent()">＋ 新建智能体</button><button v-for="agent in agents" :key="agent.id" :class="{ on: editingAgentId === agent.id }" @click="editAgent(agent)"><span class="command-avatar" :style="{ background: agent.accent || '#e98642' }">{{ agent.name.slice(0, 1) }}</span><span><b>{{ agent.name }}</b><small>{{ agent.role || '通用助手' }}</small></span><i>›</i></button><p v-if="!agents.length" class="command-empty">暂无智能体，创建后可在此直接派发任务。</p></aside>
              <div class="command-editor">
                <form class="command-form" @submit.prevent="saveCommandAgent"><h3>{{ editingAgentId ? '编辑智能体' : '新建智能体' }}</h3><div class="command-form-grid"><label>名称<input v-model="agentDraft.name" maxlength="60" required placeholder="例如：资料整理员" /></label><label>角色定位<input v-model="agentDraft.role" maxlength="120" placeholder="这位智能体擅长什么" /></label></div><label>工作准则<textarea v-model="agentDraft.instructions" rows="4" maxlength="8000" placeholder="角色指令、输出格式与边界…" /></label><div class="command-form-grid three"><label>模型（留空用默认）<input v-model="agentDraft.model" maxlength="120" placeholder="默认模型" /></label><label>工作流<select v-model="agentDraft.workflow_id"><option v-for="flow in availableWorkflows" :key="flow.id" :value="flow.id">{{ flow.title || flow.name }}{{ flow.custom ? ' · 自定义' : '' }}</option></select></label><label>主题色<input v-model="agentDraft.accent" type="color" /></label></div><div class="command-actions"><button class="btn btn-brand" :disabled="commandBusy || !agentDraft.name.trim()">保存智能体</button><button v-if="editingAgentId" type="button" class="text-btn danger" :disabled="commandBusy" @click="deleteCommandAgent">删除</button></div></form>
                <section v-if="editingAgentId" class="command-run"><h3>派发任务</h3><textarea v-model="commandPrompt" rows="4" maxlength="12000" placeholder="给这位智能体一个明确任务…" /><button class="btn btn-brand" :disabled="commandBusy || !commandPrompt.trim()" @click="runCommandAgent">{{ commandBusy ? '执行中…' : '开始运行' }}</button><div v-if="commandResult" class="command-result"><b>本次结果 · {{ commandResult.status === 'completed' ? '已完成' : '失败' }}</b><p v-for="(event, index) in commandResult.events" :key="index">{{ event.type === 'text' ? event.text : event.type === 'error' ? event.message : `需要操作审批：${event.tool}` }}</p></div></section>
              </div>
            </div>
            <div v-else class="command-body goal-command-body">
              <form class="command-form" @submit.prevent="saveCommandGoal"><h3>{{ editingGoalId ? '编辑目标' : '新建目标' }}</h3><label>目标标题<input v-model="goalDraft.title" maxlength="160" required placeholder="要持续推进的事情" /></label><label>备注<textarea v-model="goalDraft.note" rows="2" maxlength="1000" placeholder="完成标准或下一步（可选）" /></label><div class="command-form-grid"><label>进度 <b>{{ goalDraft.progress }}%</b><input v-model.number="goalDraft.progress" type="range" min="0" max="100" step="5" /></label><label>状态<select v-model="goalDraft.status"><option value="active">进行中</option><option value="completed">已完成</option></select></label></div><div class="command-actions"><button class="btn btn-brand" :disabled="commandBusy || !goalDraft.title.trim()">{{ editingGoalId ? '保存修改' : '创建目标' }}</button><button v-if="editingGoalId" type="button" class="btn" @click="resetGoalDraft">取消</button></div></form>
              <div class="command-goal-list"><article v-for="goal in goals" :key="goal.id" class="command-goal"><header><span :class="{ done: goal.status === 'completed' }">{{ goal.status === 'completed' ? '✓' : '◎' }}</span><div><h3>{{ goal.title }}</h3><p>{{ goal.note || '暂无备注' }}</p></div><b>{{ goal.progress }}%</b></header><div class="command-goal-track"><span :style="{ width: goal.progress + '%' }" /></div><footer><input aria-label="更新目标进度" type="range" min="0" max="100" step="5" :value="goal.progress" :disabled="commandBusy" @change="updateGoalProgress(goal, Number($event.target.value))" /><button class="text-btn" @click="editGoal(goal)">编辑</button><button class="text-btn danger" :disabled="commandBusy" @click="deleteCommandGoal(goal.id)">删除</button></footer></article><p v-if="!goals.length" class="command-empty">暂无目标。先创建一个可以持续推进的目标。</p></div>
            </div>
            <footer class="command-footer"><span>外发只起草 · 工具写入仍需逐次审批</span><span>进度由你确认，不自动夸大完成度</span></footer>
          </section>
        </div>

        <div v-if="workspaceOpen" class="workspace-menu card" role="dialog" aria-label="本地目录访问权限">
          <div class="workspace-head">
            <div><p class="eyebrow">LOCAL WORKSPACE</p><h3>访问本地目录</h3></div>
            <button class="close-btn" title="关闭" @click="workspaceOpen = false">×</button>
          </div>
          <p class="workspace-intro">只授权你明确选择的目录。默认只读，敏感文件始终不可访问。</p>
          <label class="workspace-path">
            <span>目录绝对路径</span>
            <div class="workspace-path-row">
              <input v-model="workspacePath" placeholder="选择目录或手动填写，如 D:\项目\资料" @keydown.enter.prevent="addWorkspace" />
              <button class="btn workspace-choose" :disabled="workspaceBusy" @click="chooseLocalWorkspace">
                {{ workspaceBusy ? '请稍候…' : '选择目录' }}
              </button>
            </div>
          </label>
          <div class="workspace-grant-row">
            <div class="access-switch" aria-label="新目录访问权限">
              <button :class="{ on: workspaceAccess === 'read' }" @click="workspaceAccess = 'read'; workspaceConfirm = false">只读</button>
              <button :class="{ on: workspaceAccess === 'write' }" @click="workspaceAccess = 'write'">可编辑</button>
            </div>
            <button class="btn btn-brand" :disabled="!workspacePath.trim() || workspaceBusy" @click="addWorkspace">授权目录</button>
          </div>
          <label v-if="workspaceAccess === 'write'" class="workspace-confirm">
            <input v-model="workspaceConfirm" type="checkbox" />
            <span>我确认允许写入；每次实际写入仍会单独审批。</span>
          </label>
          <div v-if="workspaces.length" class="workspace-list">
            <p class="workspace-list-label">已授权目录</p>
            <article v-for="item in workspaces" :key="item.id" class="workspace-item">
              <span class="workspace-item-icon">▱</span>
              <div class="workspace-item-copy"><b :title="item.path">{{ item.path }}</b><small>{{ item.access === 'write' ? '可编辑 · 写入需审批' : '只读' }}</small></div>
              <div class="workspace-item-actions">
                <button :class="{ on: item.access === 'read' }" :disabled="workspaceBusy" @click="changeWorkspaceAccess(item, 'read')">只读</button>
                <button :class="{ on: item.access === 'write' }" :disabled="workspaceBusy" @click="changeWorkspaceAccess(item, 'write')">编辑</button>
                <button class="remove-workspace" title="移除目录" :disabled="workspaceBusy" @click="deleteWorkspace(item)">×</button>
              </div>
            </article>
          </div>
          <p class="workspace-security">路径会被限制在已授权目录内；系统目录、密钥文件与凭据目录不可访问。</p>
        </div>

        <footer class="composer card" @dragover.prevent @drop.prevent="onFilesSelected">
          <div v-if="attachmentGroups.length" class="attachment-strip">
            <div v-for="group in attachmentGroups" :key="group.key" class="attachment-chip">
              <span class="attachment-kind">{{ group.kind === 'folder' ? '▱' : '▤' }}</span>
              <span class="attachment-copy"><b :title="group.name">{{ group.name }}</b><small>{{ group.count > 1 ? `${group.count} 个文件 · ${formatBytes(group.size)}` : formatBytes(group.size) }}</small></span>
              <button title="移除附件" :disabled="uploading" @click="removeAttachmentGroup(group)">×</button>
            </div>
          </div>
          <div v-if="activeSkill || activePlugin" class="active-capabilities">
            <span v-if="activeSkill" class="active-capability"><i>技</i>{{ activeSkill.title }}<button title="移除技能" @click="activeSkillId = ''">×</button></span>
            <span v-if="activePlugin" class="active-capability"><i>接</i>{{ activePlugin.title }}<button title="移除渠道插件" @click="activeChannel = ''">×</button></span>
            <small>仅本次及后续对话轮次生效</small>
          </div>
          <textarea ref="composerEl" v-model="input" rows="1" placeholder="问消息、查日程，或添加本地文件……"
            @input="autoGrow" @keydown="onComposerKeydown" />
          <div class="composer-toolbar">
            <div class="composer-tools">
              <button class="composer-icon plus-btn" title="添加能力" aria-label="添加能力" :aria-expanded="capabilityOpen"
                :disabled="running" @click="toggleCapabilities">+</button>
              <button class="composer-icon" title="上传文件" aria-label="上传文件"
                :disabled="running || uploading" @click="pickFiles(false)">
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m9 12 5.4-5.4a2.1 2.1 0 0 1 3 3L10.2 17a3.5 3.5 0 0 1-5-5L11 6.2" /></svg>
              </button>
              <button class="composer-icon folder-btn" title="上传文件夹" aria-label="上传文件夹"
                :disabled="running || uploading" @click="pickFiles(true)">
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 7.5h6l2 2h10v9.1a1.4 1.4 0 0 1-1.4 1.4H4.4A1.4 1.4 0 0 1 3 18.6V7.5Z" /><path d="M3 7.5V6a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v2" /></svg>
              </button>
              <button class="permission-pill" :class="{ granted: workspaces.length }" :aria-expanded="workspaceOpen"
                :disabled="running" @click="workspaceOpen = !workspaceOpen; capabilityOpen = false">
                <span>⚠</span>{{ permissionLabel }}<i>⌄</i>
              </button>
              <span v-if="uploading" class="upload-state"><i />上传中</span>
            </div>
            <div class="composer-options">
              <label class="select-control model-control">
                <span class="model-glyph">✦</span>
                <select v-model="selectedModel" class="composer-select model-select" title="选择模型" aria-label="选择模型" @change="persistChatOptions">
                  <option v-for="model in modelChoices" :key="model.value" :value="model.value">{{ model.label }}</option>
                </select>
              </label>
              <button class="composer-icon model-settings" title="配置模型与测试连接" aria-label="配置模型" @click="goTab('settings')">
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7Z" /><path d="m19.4 15 .1.2-2 3.4-2.4-.2-1.7 1.7-.4 2.4h-4l-.4-2.4-1.7-1.7-2.4.2-2-3.4.1-.2L3.2 12l1.4-1.8-.1-.2 2-3.4 2.4.2 1.7-1.7.4-2.4h4l.4 2.4 1.7 1.7 2.4-.2 2 3.4-.1.2L20.8 12l-1.4 1.8Z" /></svg>
              </button>
              <label class="select-control effort-control">
                <span>思考</span>
                <select v-model="reasoningEffort" class="composer-select effort-select" title="思考强度" aria-label="思考强度" @change="persistChatOptions">
                  <option v-for="(label, value) in EFFORT_LABELS" :key="value" :value="value">{{ label }}</option>
                </select>
              </label>
              <button class="composer-icon voice-btn" :class="{ listening }" :title="listening ? '停止聆听' : speechSupported ? '语音输入' : '当前浏览器不支持语音识别'" aria-label="语音输入" :aria-pressed="listening" :disabled="!speechSupported || running" @click="speak">
                <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3M9 21h6" /></svg>
                <i v-if="listening" class="voice-wave" />
              </button>
              <button v-if="busy" class="stop-btn" @click="stop"><span>停止</span><i>■</i></button>
              <button v-else class="send-btn" aria-label="发送消息" :disabled="(!input.trim() && !attachments.length) || uploading || workflowRunning || !currentSession" @click="send()">
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M6.5 10.5 12 5l5.5 5.5" /></svg>
              </button>
            </div>
          </div>
          <input ref="fileInput" class="hidden-input" type="file" multiple @change="onFilesSelected" />
          <input ref="folderInput" class="hidden-input" type="file" webkitdirectory directory multiple @change="onFilesSelected" />
        </footer>
        <div class="composer-hint"><span>Enter 发送 · Shift + Enter 换行</span><span>{{ workspaces.length ? `${workspaces.length} 个目录已授权` : '消息与凭据仅保存在本机' }}</span></div>
      </div>
    </section>
  </div>

  <div v-if="calendarOpen" class="drawer-mask" @click.self="calendarOpen = false">
    <aside class="calendar-preview card">
      <div class="drawer-head"><div><p class="eyebrow">CALENDAR</p><h3>近期日程</h3></div><button class="close-btn" @click="calendarOpen = false">×</button></div>
      <p v-if="calendarLoading" class="drawer-empty">正在读取日程…</p>
      <p v-else-if="!calendarItems.length" class="drawer-empty">暂时没有日程。</p>
      <div v-else class="calendar-list">
        <div v-for="event in calendarItems.slice(0, 8)" :key="event.id" class="calendar-item">
          <time class="time-pill">{{ formatEventTime(event.start_at) }}</time>
          <div><b>{{ humanText(event.title) }}</b><small>{{ event.status === 'confirmed' ? '已确认' : '待确认' }}</small></div>
          <button v-if="event.source" title="查看原文" @click="openSource(event.source)">↗</button>
        </div>
      </div>
      <button class="btn btn-brand full-calendar" @click="goTab('calendar')">打开完整日历</button>
    </aside>
  </div>

  <div v-if="approval" class="mask" @click.self="decide('deny')">
    <div ref="approvalEl" class="approve card" role="dialog" aria-modal="true" aria-labelledby="approval-title"
      tabindex="-1" @keydown="onApprovalKeydown">
      <div class="warn-bar"><span>!</span>敏感操作审批 · 点击遮罩默认拒绝</div>
      <div class="approval-heading">
        <p class="eyebrow">HUMAN IN THE LOOP</p>
        <h4 id="approval-title">{{ toolLabel(approval.tool) }} <span :class="'risk r-' + approval.risk">{{ RISK_LABELS[approval.risk] || approval.risk }}</span></h4>
        <p>小聚需要你的明确许可，才会继续执行。</p>
      </div>
      <div class="ap-args">
        <span class="t-label">操作内容</span>
        <p>{{ formatToolText(approval.args) }}</p>
      </div>
      <p class="approval-note">仅本次授权。操作执行后会写入本地审计日志。</p>
      <div class="ap-acts">
        <button class="btn" :class="{ selected: approvalChoice === 'deny' }" :disabled="deciding" @click="decide('deny')">拒绝</button>
        <button class="btn btn-primary" :class="{ selected: approvalChoice === 'approve' }" :disabled="deciding" @click="decide('approve')">批准执行</button>
      </div>
      <p class="approval-shortcut">← → 选择 · Enter 确认 · Esc 拒绝</p>
    </div>
  </div>

  <Teleport to="body">
    <Transition name="modal-fade">
      <div v-if="renameTarget" class="rename-backdrop" @click.self="cancelRename">
        <form class="rename-dialog" role="dialog" aria-modal="true" aria-labelledby="rename-title" @submit.prevent="saveRename">
          <header><div><p>MANAGE CONVERSATION</p><h2 id="rename-title">重命名对话</h2></div>
            <button type="button" aria-label="关闭" :disabled="renameBusy" @click="cancelRename">×</button></header>
          <label for="session-name">会话名称</label>
          <input id="session-name" ref="renameInput" v-model="renameDraft" maxlength="32"
            autocomplete="off" :disabled="renameBusy" @keydown.esc.stop.prevent="cancelRename" />
          <p>最多 32 个字符，名称会保存在本机。</p>
          <footer><button type="button" class="btn" :disabled="renameBusy" @click="cancelRename">取消</button>
            <button type="submit" class="btn btn-brand" :disabled="renameBusy || !renameDraft.trim()">{{ renameBusy ? '保存中…' : '保存名称' }}</button></footer>
        </form>
      </div>
    </Transition>
  </Teleport>

  <div v-if="notice" class="toast">{{ notice }}</div>
</template>

<style scoped>
.command-backdrop { position: fixed; inset: 0; z-index: 80; display: grid; place-items: center; padding: 24px; background: rgb(28 20 14 / 34%); backdrop-filter: blur(5px); }
.command-panel { display: flex; flex-direction: column; width: min(860px, 100%); max-height: min(780px, calc(100vh - 48px)); padding: 0; overflow: hidden; border-radius: 20px; box-shadow: 0 24px 80px rgb(40 25 12 / 22%); font-family: "Microsoft YaHei", "Microsoft YaHei UI", "PingFang SC", system-ui, sans-serif; }
.command-header { display: flex; justify-content: space-between; gap: 20px; padding: 22px 24px 18px; border-bottom: 1px solid var(--line); }.command-header h2 { margin: 4px 0 6px; font-size: 22px; }.command-header p:last-child { margin: 0; color: var(--text-3); font-size: 12px; }
.command-tabs { display: flex; gap: 6px; padding: 12px 24px 0; }.command-tabs button { display: flex; align-items: center; gap: 7px; padding: 8px 13px; border: 1px solid transparent; border-radius: 9px; background: transparent; color: var(--text-3); font-size: 12px; cursor: pointer; }.command-tabs button.on { border-color: color-mix(in srgb,var(--brand) 25%,var(--line)); background: var(--brand-weak); color: var(--brand-strong); font-weight: 650; }.command-tabs i { font-style: normal; opacity: .7; }
.command-presets { padding: 14px 24px 0; }.command-presets > div:first-child { display: flex; align-items: baseline; gap: 10px; margin-bottom: 9px; }.command-presets b { font-size: 12px; }.command-presets small { color: var(--text-3); font-size: 10px; }.command-preset-list { display: flex; gap: 8px; padding-bottom: 4px; overflow-x: auto; scrollbar-width: thin; }.command-preset-list button { position: relative; display: grid; grid-template-columns: 30px auto; grid-template-rows: auto auto; column-gap: 8px; min-width: 150px; padding: 9px; border: 1px solid var(--line); border-radius: 11px; background: var(--surface); color: var(--text); text-align: left; cursor: pointer; }.command-preset-list button:hover { border-color: var(--brand); background: var(--brand-weak); }.command-preset-list button > span { grid-row: 1 / 3; width: 30px; height: 30px; display: grid; place-items: center; border-radius: 8px; color: #fff; font-size: 11px; font-weight: 700; }.command-preset-list b { align-self: end; font-size: 11px; }.command-preset-list small { font-size: 9px; }.command-preset-list i { position: absolute; top: 6px; right: 7px; color: var(--brand-strong); font-size: 9px; font-style: normal; opacity: 0; }.command-preset-list button:hover i { opacity: 1; }
.command-body { min-height: 0; padding: 18px 24px 24px; overflow-y: auto; }.agent-command-body { display: grid; grid-template-columns: 210px minmax(0,1fr); gap: 20px; }.command-list { display: flex; flex-direction: column; gap: 5px; align-self: start; }.command-list > button { display: flex; align-items: center; gap: 9px; width: 100%; padding: 10px; border: 1px solid transparent; border-radius: 10px; background: transparent; color: var(--text); text-align: left; cursor: pointer; }.command-list > button:hover,.command-list > button.on { border-color: var(--line); background: var(--surface-2); }.command-list > button > span:nth-child(2) { flex: 1; min-width: 0; }.command-list b,.command-list small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }.command-list b { font-size: 12px; }.command-list small { margin-top: 3px; color: var(--text-3); font-size: 10px; }.command-list i { color: var(--text-3); font-style: normal; }.command-avatar { width: 30px; height: 30px; display: grid; place-items: center; flex-shrink: 0; border-radius: 9px; color: #fff; font-size: 12px; font-weight: 700; }
.command-editor { min-width: 0; }.command-form { display: flex; flex-direction: column; gap: 12px; }.command-form h3,.command-run h3 { margin: 0; font-size: 15px; }.command-form label { display: flex; flex-direction: column; gap: 6px; color: var(--text-2); font-size: 11px; }.command-form input:not([type="range"]):not([type="color"]),.command-form select,.command-form textarea,.command-run textarea { width: 100%; padding: 9px 10px; border: 1px solid var(--line); border-radius: 9px; outline: none; background: var(--surface); color: var(--text); font: inherit; font-size: 12px; }.command-form input:focus,.command-form select:focus,.command-form textarea:focus,.command-run textarea:focus { border-color: var(--brand); }.command-form textarea,.command-run textarea { resize: vertical; line-height: 1.6; }.command-form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }.command-form-grid.three { grid-template-columns: 1.4fr 1fr 64px; }.command-form input[type="color"] { width: 100%; height: 35px; padding: 3px; border: 1px solid var(--line); border-radius: 8px; background: var(--surface); }.command-actions { display: flex; align-items: center; gap: 12px; }
.command-run { display: flex; flex-direction: column; align-items: flex-start; gap: 10px; margin-top: 18px; padding-top: 18px; border-top: 1px dashed var(--line); }.command-result { width: 100%; padding: 12px; border-radius: 10px; background: var(--surface-2); }.command-result b { font-size: 11px; }.command-result p { margin: 8px 0 0; color: var(--text-2); font-size: 12px; line-height: 1.7; white-space: pre-wrap; overflow-wrap: anywhere; }
.goal-command-body { display: grid; grid-template-columns: minmax(0,1fr) minmax(0,1.2fr); gap: 22px; }.command-goal-list { display: flex; flex-direction: column; gap: 10px; }.command-goal { padding: 13px; border: 1px solid var(--line); border-radius: 12px; }.command-goal header { display: flex; align-items: flex-start; gap: 9px; }.command-goal header > span { color: var(--brand); }.command-goal header > span.done { color: var(--ok); }.command-goal header > div { flex: 1; min-width: 0; }.command-goal h3 { margin: 0; font-size: 12px; }.command-goal p { margin: 5px 0 0; color: var(--text-3); font-size: 10px; line-height: 1.5; }.command-goal header > b { color: var(--brand-strong); font-size: 12px; }.command-goal-track { height: 4px; margin: 12px 0 7px; overflow: hidden; border-radius: 9px; background: var(--surface-2); }.command-goal-track span { display: block; height: 100%; border-radius: inherit; background: var(--brand); }.command-goal footer { display: flex; align-items: center; gap: 9px; }.command-goal footer input { flex: 1; min-width: 30px; accent-color: var(--brand); }.command-goal footer button { flex-shrink: 0; font-size: 10px; }.command-empty { color: var(--text-3); font-size: 11px; line-height: 1.7; }.command-footer { display: flex; justify-content: space-between; gap: 12px; padding: 11px 24px; border-top: 1px solid var(--line); background: var(--surface-2); color: var(--text-3); font-size: 10px; }
@media (max-width: 720px) { .command-backdrop { padding: 10px; }.command-panel { max-height: calc(100vh - 20px); }.command-header,.command-body { padding-inline: 16px; }.agent-command-body,.goal-command-body { grid-template-columns: 1fr; }.command-list { max-height: 170px; overflow-y: auto; }.command-form-grid.three { grid-template-columns: 1fr 1fr 54px; }.command-footer span:last-child { display: none; } }
.chat-workspace {
  display: grid; grid-template-columns: 208px minmax(0, 1fr); height: 100%; min-height: 0;
  overflow: hidden; border: 1px solid var(--line); border-radius: 16px;
  background: var(--surface); box-shadow: var(--shadow-1);
  font-family: "Microsoft YaHei", "Microsoft YaHei UI", "PingFang SC", system-ui, sans-serif;
}
.calendar-preview, .approve, .toast {
  font-family: "Microsoft YaHei", "Microsoft YaHei UI", "PingFang SC", system-ui, sans-serif;
}
.session-rail {
  display: flex; flex-direction: column; min-height: 0; padding: 16px 12px 12px;
  border-right: 1px solid var(--line);
  background: color-mix(in srgb, var(--surface-2) 68%, var(--surface));
}
.rail-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 22px; }
.rail-heading { min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.rail-label { color: var(--text); font-size: var(--text-sm); font-weight: 700; letter-spacing: -.01em; }
.rail-heading small { color: var(--text-3); font-size: 10px; }
.new-chat {
  height: 34px; display: inline-flex; align-items: center; gap: 5px; padding: 0 11px;
  border: 1px solid var(--text); border-radius: 999px; background: var(--text); color: var(--surface);
  font-size: var(--text-xs); font-weight: 600; transition: background var(--dur-1) var(--ease-out), transform var(--dur-1) var(--ease-out);
}
.new-chat:hover { background: color-mix(in srgb, var(--text) 86%, var(--surface)); }
.new-chat:active { transform: scale(.97); }
.new-chat:disabled { opacity: .45; pointer-events: none; }
.new-plus { font-size: 17px; font-weight: 400; line-height: 1; }
.session-section-label { display: flex; align-items: center; gap: 6px; margin: 0 8px 8px; color: var(--text-3); font-size: 10px; font-weight: 600; letter-spacing: .08em; }
.session-section-label > span { min-width: 0; flex: 1; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.session-order-toggle { flex-shrink: 0; padding: 2px 6px; border: none; border-radius: 5px; background: transparent; color: var(--brand-strong); font: inherit; font-size: 10px; letter-spacing: 0; }
.session-order-toggle:hover { background: var(--brand-weak); }
.session-order-toggle:disabled { opacity: .45; pointer-events: none; }
.session-list { flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; gap: 4px; }
.session-item {
  position: relative; display: flex; align-items: center; gap: 4px; width: 100%; min-height: 52px;
  padding: 4px; border: 1px solid transparent; border-radius: 10px;
  color: var(--text-2); transition: background var(--dur-1) var(--ease-out), border-color var(--dur-1) var(--ease-out), opacity var(--dur-1);
}
.session-item:hover { background: color-mix(in srgb, var(--surface) 55%, transparent); }
.session-item.on { border-color: var(--line); background: var(--surface); color: var(--text); box-shadow: 0 1px 2px rgba(29,28,26,.04); }
.session-item.drag-over { border-color: var(--brand); background: var(--brand-weak); }
.session-item[draggable="true"] { cursor: grab; }
.session-item[draggable="true"]:active { cursor: grabbing; }
.session-select { min-width: 0; flex: 1; display: flex; align-items: center; gap: 9px; padding: 4px; border: none; border-radius: 7px; background: transparent; color: inherit; text-align: left; }
.session-select:disabled { opacity: .5; pointer-events: none; }
.session-mark {
  width: 28px; height: 28px; display: grid; place-items: center; flex-shrink: 0;
  border-radius: 8px; background: var(--surface-2); color: var(--text-3);
  font-size: var(--text-xs); font-weight: 700;
}
.session-item.on .session-mark { background: var(--brand-weak); color: var(--brand-strong); }
.session-copy { min-width: 0; flex: 1; display: flex; flex-direction: column; gap: 3px; }
.session-copy b { overflow: hidden; font-size: var(--text-xs); font-weight: 700; white-space: nowrap; text-overflow: ellipsis; }
.session-copy small { display: flex; align-items: center; gap: 4px; color: var(--text-3); font-size: 10px; white-space: nowrap; }
.session-copy small i { font-style: normal; }
.time-pill {
  display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0;
  padding: 3px 8px; border: 1px solid color-mix(in srgb, var(--brand) 18%, var(--line));
  border-radius: 999px; background: var(--brand-weak); color: var(--brand-strong);
  font-family: inherit; font-size: 10px; font-weight: 700; font-variant-numeric: tabular-nums;
  line-height: 1.2; white-space: nowrap;
}
.session-active { width: 5px; height: 5px; flex-shrink: 0; border-radius: 50%; background: transparent; }
.session-item.on .session-active { background: var(--brand); }
.session-row-actions, .session-order-actions { display: flex; flex-shrink: 0; align-items: center; gap: 1px; }
.session-row-actions { opacity: 0; pointer-events: none; transition: opacity var(--dur-1); }
.session-item:hover .session-row-actions, .session-item:focus-within .session-row-actions { opacity: 1; pointer-events: auto; }
.session-row-actions button, .session-order-actions button {
  width: 23px; height: 26px; display: grid; place-items: center; padding: 0;
  border: none; border-radius: 6px; background: transparent; color: var(--text-3);
  font: inherit; font-size: 13px; line-height: 1;
}
.session-row-actions button:hover, .session-order-actions button:hover { background: var(--surface-2); color: var(--brand-strong); }
.session-row-actions button:last-child:hover { color: var(--warn); }
.session-row-actions button:disabled, .session-order-actions button:disabled { opacity: .35; pointer-events: none; }
.drag-handle { flex-shrink: 0; width: 18px; color: var(--text-3); font-size: 16px; text-align: center; }
.session-order-actions { flex-direction: column; }
.session-order-actions button { width: 22px; height: 20px; font-size: 12px; }
.rail-empty { padding: 12px 8px; color: var(--text-3); font-size: var(--text-xs); line-height: 1.6; }
.agent-mini { display: flex; align-items: center; gap: 9px; margin-top: 12px; padding: 13px 8px 2px; border-top: 1px solid var(--line); }
.online-dot { width: 7px; height: 7px; margin-left: auto; border-radius: 50%; background: var(--ok); box-shadow: 0 0 0 3px color-mix(in srgb, var(--ok) 12%, transparent); }

.conversation { min-width: 0; min-height: 0; display: flex; flex-direction: column; background: var(--surface); }
.conversation-head {
  min-height: 72px; display: flex; align-items: center; justify-content: space-between; gap: 16px;
  padding: 14px 24px; border-bottom: 1px solid var(--line);
}
.conversation-title { min-width: 0; display: flex; align-items: center; gap: 12px; }
.title-copy { min-width: 0; }
.conversation-title h2 { margin: 0; overflow: hidden; font-size: 17px; font-weight: 700; letter-spacing: -.02em; white-space: nowrap; text-overflow: ellipsis; }
.title-copy p { margin: 3px 0 0; color: var(--text-3); font-size: 10px; line-height: 1.4; }
.agent-pill {
  display: inline-flex; align-items: center; gap: 6px; flex-shrink: 0; padding: 5px 9px;
  border: 1px solid var(--line); border-radius: 999px; background: var(--surface-2);
  color: var(--text-2); font-size: 10px; font-weight: 500;
}
.agent-pill span { width: 6px; height: 6px; border-radius: 50%; background: var(--ok); }
.agent-pill.autonomous { border-color: color-mix(in srgb, var(--brand) 28%, var(--line)); background: var(--brand-weak); color: var(--brand-strong); }
.agent-pill.autonomous span { background: var(--brand); box-shadow: 0 0 0 3px color-mix(in srgb, var(--brand) 10%, transparent); }
.head-actions { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
.context-pill {
  max-width: 220px; display: inline-flex; align-items: center; gap: 6px; overflow: hidden;
  color: var(--text-3); font-size: 10px; white-space: nowrap; text-overflow: ellipsis;
}
.context-pill i, .ready-label i { width: 6px; height: 6px; flex-shrink: 0; border-radius: 50%; background: var(--brand); }
.calendar-link {
  height: 34px; display: inline-flex; align-items: center; gap: 7px; padding: 0 12px;
  border: 1px solid var(--line); border-radius: 999px; background: var(--surface);
  color: var(--text-2); font-size: var(--text-xs); font-weight: 600;
  transition: border-color var(--dur-1) var(--ease-out), color var(--dur-1) var(--ease-out);
}
.calendar-link span { color: var(--brand-strong); font-size: 10px; font-weight: 700; }
.calendar-link:hover { border-color: var(--brand); color: var(--brand-strong); }
.mobile-new { display: none; width: 34px; height: 34px; place-items: center; border: 1px solid var(--line); border-radius: 50%; background: var(--surface); font-size: 18px; }
.mobile-sessions { display: none; width: 34px; height: 34px; place-items: center; border: 1px solid var(--line); border-radius: 50%; background: var(--surface); color: var(--text-2); font-size: 17px; }
.conversation-manage { display: flex; align-items: center; gap: 2px; padding: 2px; border: 1px solid var(--line); border-radius: 999px; }
.conversation-manage button { width: 27px; height: 27px; display: grid; place-items: center; padding: 0; border: none; border-radius: 50%; background: transparent; color: var(--text-3); font: inherit; font-size: 13px; }
.conversation-manage button:hover { background: var(--surface-2); color: var(--brand-strong); }
.conversation-manage button:last-child:hover { color: var(--warn); }
.conversation-manage button:disabled { opacity: .4; pointer-events: none; }
.session-drawer-backdrop { display: none; }
.rename-backdrop { position: fixed; z-index: 120; inset: 0; display: grid; place-items: center; padding: 20px; background: rgba(29,28,26,.3); backdrop-filter: blur(4px); -webkit-backdrop-filter: blur(4px); }
.rename-dialog { width: min(420px, 100%); padding: 22px; border: 1px solid var(--line); border-radius: 16px; background: var(--surface); box-shadow: var(--shadow-2); font-family: "Microsoft YaHei", "Microsoft YaHei UI", "PingFang SC", system-ui, sans-serif; }
.rename-dialog header { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; margin-bottom: 20px; }
.rename-dialog header p { margin: 0 0 4px; color: var(--brand-strong); font-size: 9px; font-weight: 700; letter-spacing: .12em; }
.rename-dialog h2 { margin: 0; font-size: var(--text-xl); }
.rename-dialog header button { width: 30px; height: 30px; border: none; border-radius: 7px; background: transparent; color: var(--text-3); font-size: 21px; }
.rename-dialog header button:hover { background: var(--surface-2); }
.rename-dialog label { display: block; margin-bottom: 7px; color: var(--text-2); font-size: var(--text-xs); font-weight: 600; }
.rename-dialog input { width: 100%; height: 42px; padding: 0 12px; border: 1px solid var(--line); border-radius: 9px; background: var(--surface-2); color: var(--text); font: inherit; font-size: var(--text-base); outline: none; }
.rename-dialog input:focus { border-color: var(--brand); box-shadow: 0 0 0 3px color-mix(in srgb, var(--brand) 12%, transparent); }
.rename-dialog > p { margin: 8px 0 0; color: var(--text-3); font-size: var(--text-xs); }
.rename-dialog footer { display: flex; justify-content: flex-end; gap: 8px; margin-top: 22px; }
.modal-fade-enter-active, .modal-fade-leave-active { transition: opacity 150ms var(--ease-out); }
.modal-fade-enter-from, .modal-fade-leave-to { opacity: 0; }

.messages {
  flex: 1; min-height: 0; overflow-y: auto; padding: 24px clamp(20px, 4vw, 48px) 28px;
  display: flex; flex-direction: column; gap: 24px; scroll-behavior: smooth;
  background: radial-gradient(circle at 18% 0%, color-mix(in srgb, var(--brand-weak) 28%, transparent), transparent 32%), var(--surface);
}
.welcome { position: relative; width: min(760px, 100%); margin: auto; padding: clamp(24px, 5vh, 52px) 0; }
.welcome-top { display: flex; align-items: center; gap: 13px; margin-bottom: 28px; }
.welcome-mark {
  width: 74px; height: 74px; display: grid; place-items: center; border: 1px solid color-mix(in srgb, var(--gold) 32%, var(--line));
  border-radius: 22px; background: linear-gradient(145deg, var(--cream), var(--surface)); box-shadow: 0 10px 26px rgba(11, 75, 72, .1);
}
.eyebrow { margin: 0 0 5px; color: var(--brand-strong); font-size: 10px; font-weight: 700; letter-spacing: .13em; }
.ready-label { display: inline-flex; align-items: center; gap: 6px; color: var(--text-2); font-size: var(--text-xs); }
.ready-label i { background: var(--ok); box-shadow: 0 0 0 3px color-mix(in srgb, var(--ok) 10%, transparent); }
.welcome h1 { max-width: 660px; margin: 0; font-size: clamp(30px, 3.4vw, 42px); font-weight: 750; line-height: 1.16; letter-spacing: -.045em; }
.welcome-desc { max-width: 620px; margin: 18px 0 0; color: var(--text-2); font-size: 15px; line-height: 1.8; }
.context-strip {
  display: flex; align-items: center; gap: 12px; margin: 28px 0 18px; padding: 12px 14px;
  border: 1px solid var(--line); border-radius: 10px; background: color-mix(in srgb, var(--surface-2) 62%, transparent);
  color: var(--text-3); font-size: 10px;
}
.context-strip-label { color: var(--text-3); font-weight: 600; letter-spacing: .04em; }
.context-strip b { color: var(--text-2); font-size: var(--text-xs); font-weight: 600; }
.context-strip > span:last-child { margin-left: auto; }
.quick { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.quick-item {
  display: flex; align-items: center; gap: 12px; min-height: 58px; padding: 12px 14px;
  border: 1px solid var(--line); border-radius: 12px; background: var(--surface);
  color: var(--text); text-align: left; font-size: var(--text-sm); font-weight: 700;
  transition: border-color var(--dur-1) var(--ease-out), background var(--dur-1) var(--ease-out), transform var(--dur-1) var(--ease-out);
}
.quick-item:hover { border-color: color-mix(in srgb, var(--brand) 55%, var(--line)); background: color-mix(in srgb, var(--brand-weak) 32%, var(--surface)); transform: translateY(-1px); }
.quick-item:active { transform: scale(.99); }
.quick-index { color: var(--brand-strong); font-family: var(--font-mono); font-size: 10px; }
.quick-item i { margin-left: auto; color: var(--text-3); font-size: 14px; font-style: normal; }
.quick-item:hover i { color: var(--brand-strong); }

.user-message-stack { align-self: flex-end; display: flex; flex-direction: column; align-items: flex-end; gap: 7px; max-width: min(82%, 680px); }
.user-references { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 6px; }
.reference-chip { display: inline-flex; align-items: center; gap: 5px; min-height: 25px; padding: 3px 9px 3px 5px; border: 1px solid color-mix(in srgb, var(--brand) 22%, var(--line)); border-radius: 999px; background: var(--brand-weak); color: var(--brand-strong); font-size: 10px; font-weight: 700; }
.reference-chip i { width: 17px; height: 17px; display: grid; place-items: center; border-radius: 50%; background: var(--brand); color: #fff; font-size: 8px; font-style: normal; }
.plugin-reference { border-color: color-mix(in srgb, var(--link) 18%, var(--line)); background: color-mix(in srgb, var(--link) 8%, var(--surface)); color: var(--link); }
.plugin-reference i { background: var(--link); }
.user-bub {
  align-self: flex-end; max-width: 100%; padding: 12px 16px;
  border: 1px solid var(--line); border-radius: 14px 14px 4px 14px;
  background: var(--surface-2); color: var(--text); font-size: 14px; line-height: 1.7; white-space: pre-wrap;
}
.assistant-turn { align-self: center; width: min(780px, 100%); }
.assistant-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 7px 9px; margin-bottom: 10px; }
.assistant-meta > div { display: flex; align-items: baseline; gap: 7px; }
.assistant-meta b { font-size: var(--text-sm); font-weight: 700; }
.assistant-meta > div span { color: var(--text-3); font-size: 10px; }
.model-badge, .effort-badge {
  display: inline-flex; align-items: center; min-height: 20px; padding: 0 7px;
  border: 1px solid var(--line); border-radius: 999px; background: var(--surface-2);
  color: var(--text-3); font-size: 9px; line-height: 1; white-space: nowrap;
}
.effort-badge { border-color: color-mix(in srgb, var(--brand) 18%, var(--line)); background: var(--brand-weak); color: var(--brand-strong); }
.skill-badge { display: inline-flex; align-items: center; gap: 4px; min-height: 20px; padding: 0 7px; border: 1px solid color-mix(in srgb, var(--brand) 18%, var(--line)); border-radius: 999px; background: var(--brand-weak); color: var(--brand-strong); font-size: 9px; line-height: 1; white-space: nowrap; }
.skill-badge i { width: 13px; height: 13px; display: grid; place-items: center; border-radius: 50%; background: var(--brand); color: #fff; font-size: 7px; font-style: normal; }
.skill-badge.plugin-badge { border-color: color-mix(in srgb, var(--link) 18%, var(--line)); background: color-mix(in srgb, var(--link) 8%, var(--surface)); color: var(--link); }
.skill-badge.plugin-badge i { background: var(--link); }
.turn-state { display: inline-flex; align-items: center; gap: 5px; margin-left: auto; color: var(--brand-strong); font-size: 10px; }
.turn-state i { width: 5px; height: 5px; border-radius: 50%; background: var(--brand); animation: breathe 1s infinite; }
.turn-state.done { color: var(--ok); }
.assistant-content { min-width: 0; padding-left: 39px; }
.agent-plan {
  display: flex; align-items: flex-start; gap: 9px; margin-bottom: 8px; padding: 9px 11px;
  border: 1px solid color-mix(in srgb, var(--brand) 18%, var(--line)); border-radius: 10px;
  background: color-mix(in srgb, var(--brand-weak) 45%, var(--surface)); color: var(--text-2);
  font-size: var(--text-xs); line-height: 1.6;
}
.agent-plan span { flex-shrink: 0; color: var(--brand-strong); font-size: 9px; font-weight: 700; letter-spacing: .04em; }
.agent-plan b { font-weight: 500; }
.plan-confirm { margin-bottom: 12px; padding: 14px; border: 1px solid color-mix(in srgb, var(--brand) 24%, var(--line)); border-radius: 12px; background: color-mix(in srgb, var(--brand-weak) 52%, var(--surface)); }
.plan-confirm-head { display: flex; align-items: center; gap: 8px; }.plan-confirm-head > span { color: var(--brand-strong); font-size: 10px; font-weight: 700; }.plan-confirm-head b { min-width: 0; overflow: hidden; font-size: var(--text-xs); text-overflow: ellipsis; white-space: nowrap; }.plan-confirm-head em { margin-left: auto; flex-shrink: 0; padding: 3px 7px; border-radius: 999px; background: var(--surface); color: var(--brand-strong); font-size: 9px; font-style: normal; }
.plan-confirm > p { margin: 9px 0; color: var(--text-2); font-size: var(--text-xs); line-height: 1.65; }.plan-confirm ol { display: flex; flex-direction: column; gap: 5px; margin: 0; padding-left: 19px; color: var(--text-2); font-size: 11px; line-height: 1.55; }.plan-confirm-foot { display: flex; align-items: center; gap: 7px; margin-top: 12px; padding-top: 11px; border-top: 1px solid color-mix(in srgb, var(--brand) 12%, var(--line)); }.plan-confirm-foot small { flex: 1; color: var(--text-3); font-size: 9px; }.plan-confirm-foot .btn { height: 30px; padding-inline: 11px; font-size: 10px; }
.think, .process { width: 100%; border: 1px solid var(--line); border-radius: 11px; background: var(--surface); color: var(--text-2); }
.think { margin-top: 8px; background: color-mix(in srgb, var(--surface-2) 55%, var(--surface)); }
.think summary, .process summary { cursor: pointer; list-style: none; display: flex; align-items: center; gap: 8px; min-height: 40px; padding: 9px 12px; }
.think summary::-webkit-details-marker, .process summary::-webkit-details-marker { display: none; }
.think summary { font-size: var(--text-xs); }
.think summary > span:nth-of-type(2) { margin-left: auto; color: var(--text-3); font-size: 10px; }
.think summary > i, .process-caret { color: var(--text-3); font-size: 12px; font-style: normal; transition: transform var(--dur-1) var(--ease-out); }
.think[open] summary > i, .process[open] .process-caret { transform: rotate(180deg); }
.think-glyph { color: var(--text-3); font-size: 15px; line-height: 1; }
.think-body { padding: 0 14px 11px 35px; }
.think-body p { margin: 5px 0; color: var(--text-3); font-size: var(--text-xs); line-height: 1.65; }
.process-panel { margin-bottom: 4px; }
.run-context { display: flex; flex-wrap: wrap; gap: 7px 16px; margin: 0 0 12px; padding: 10px 12px; border: 1px solid var(--line); border-radius: 10px; background: color-mix(in srgb, var(--surface-2) 65%, transparent); }
.run-context > span { display: flex; align-items: center; gap: 7px; color: var(--text-3); font-size: 10px; }
.run-context b { color: var(--text-2); font-weight: 600; }
.run-context i { color: var(--brand-strong); font-style: normal; font-variant-numeric: tabular-nums; }
.run-context small { width: 100%; color: var(--text-3); font-size: 9px; }
.process { overflow: hidden; }
.process summary b { min-width: 0; font-size: var(--text-xs); font-weight: 600; }
.process-status, .process-check { display: grid; place-items: center; flex-shrink: 0; width: 18px; height: 18px; border-radius: 50%; background: color-mix(in srgb, var(--ok) 12%, var(--surface)); color: var(--ok); font-size: 10px; font-style: normal; }
.process-status.failed, .process-row.failed .process-check { background: color-mix(in srgb, var(--warn) 12%, var(--surface)); color: var(--warn); }
.process-spinner { width: 10px; height: 10px; border: 1.5px solid color-mix(in srgb, var(--brand) 25%, transparent); border-top-color: var(--brand); border-radius: 50%; animation: spin 800ms linear infinite; }
.process-budget { flex-shrink: 0; color: var(--text-3); font-size: 9px; }
.process-time { margin-left: auto; color: var(--text-3); font-size: 10px; font-variant-numeric: tabular-nums; }
.process-body { padding: 2px 10px 9px; border-top: 1px solid var(--line); }
.process-row { display: flex; align-items: center; gap: 9px; min-height: 35px; padding: 7px 4px; color: var(--text-2); font-size: 11px; }
.process-row + .process-row { border-top: 1px solid color-mix(in srgb, var(--line) 65%, transparent); }
.process-check { width: 16px; height: 16px; font-size: 9px; }
.process-name { flex-shrink: 0; font-weight: 600; }
.process-command { flex: 1; min-width: 0; overflow: hidden; color: var(--text-3); text-overflow: ellipsis; white-space: nowrap; }
.process-row em { flex-shrink: 0; color: var(--text-3); font-size: 9px; font-style: normal; }
.t-readable { padding: 10px 11px; border-radius: 8px; background: var(--surface-2); }
.t-readable + .t-readable { margin-top: 8px; }
.t-label { display: block; margin-bottom: 5px; color: var(--text-3); font-size: 9px; font-weight: 700; letter-spacing: .04em; }
.t-readable p { max-height: 180px; margin: 0; overflow: auto; color: var(--text-2); font-family: inherit; font-size: 11px; line-height: 1.7; white-space: pre-wrap; overflow-wrap: anywhere; }
.wait-approval { display: flex; align-items: center; gap: 8px; margin: 4px 0 12px; padding: 10px 12px; border-radius: 10px; background: var(--brand-weak); color: var(--brand-strong); font-size: var(--text-xs); }
.wait-approval span { width: 17px; height: 17px; display: grid; place-items: center; border-radius: 50%; background: var(--brand); color: #fff; font-size: 10px; font-weight: 700; }
.bot-answer { margin-top: 14px; color: var(--text); font-size: 14px; line-height: 1.85; letter-spacing: .005em; overflow-wrap: anywhere; }
.bot-answer.streaming { animation: answer-in .18s ease-out; }
.rich-text { white-space: pre-line; }
.rich-text strong { color: var(--text); font-weight: 700; }
.rich-text em { color: var(--text-2); }
.rich-text del { color: var(--text-3); }
.answer-paragraph { margin: 0 0 14px; }
.answer-paragraph:last-child { margin-bottom: 0; }
.answer-link { display: inline-block; max-width: min(100%, 320px); overflow: hidden; color: var(--link); font-weight: 600; line-height: 1.45; text-decoration: underline; text-decoration-thickness: 1px; text-underline-offset: 3px; white-space: nowrap; text-overflow: ellipsis; vertical-align: baseline; }
.answer-link:hover { color: color-mix(in srgb, var(--link) 82%, var(--text)); text-decoration-thickness: 2px; }
.answer-link:focus-visible { outline: 2px solid color-mix(in srgb, var(--link) 45%, transparent); outline-offset: 2px; border-radius: 2px; }
.inline-code { margin: 0 2px; padding: 2px 6px; border: 1px solid var(--line); border-radius: 5px; background: var(--surface-2); color: var(--text-2); font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: .88em; }
.inline-time-pill { display: inline-flex; align-items: center; margin: 0 2px; padding: 1px 7px; border: 1px solid color-mix(in srgb, var(--brand) 18%, var(--line)); border-radius: 999px; background: var(--brand-weak); color: var(--brand-strong); font-size: inherit; font-weight: 700; font-variant-numeric: tabular-nums; line-height: 1.45; white-space: nowrap; }
.answer-item-meta .time-pill { font-size: inherit; }
.answer-heading { margin: 22px 0 9px; color: var(--text); font-family: "Microsoft YaHei", "PingFang SC", sans-serif; font-weight: 700; line-height: 1.55; letter-spacing: -.015em; }
.answer-heading:first-child { margin-top: 0; }
.answer-heading.level-1 { font-size: 21px; }
.answer-heading.level-2 { font-size: 18px; }
.answer-heading.level-3, .answer-heading.level-4 { font-size: 15px; }
.answer-divider { height: 1px; margin: 20px 0; border: 0; background: var(--line); }
.answer-quote { margin: 14px 0; padding: 10px 14px; border-left: 3px solid color-mix(in srgb, var(--brand) 55%, var(--line)); border-radius: 0 8px 8px 0; background: var(--surface-2); color: var(--text-2); }
.answer-quote p { margin: 0; }
.answer-code { margin: 14px 0; padding: 14px; overflow-x: auto; border: 1px solid var(--line); border-radius: 10px; background: var(--surface-2); color: var(--text-2); font-size: 12px; line-height: 1.7; white-space: pre; }
.answer-table-wrap { margin: 14px 0; overflow-x: auto; border: 1px solid var(--line); border-radius: 10px; }
.answer-table { width: 100%; border-collapse: collapse; font-size: 13px; line-height: 1.65; }
.answer-table th, .answer-table td { padding: 9px 12px; border-right: 1px solid var(--line); border-bottom: 1px solid var(--line); text-align: left; vertical-align: top; }
.answer-table th { background: var(--surface-2); color: var(--text-2); font-weight: 700; }
.answer-table tr:last-child td { border-bottom: 0; }
.answer-table th:last-child, .answer-table td:last-child { border-right: 0; }
.answer-list { display: flex; flex-direction: column; gap: 8px; margin: 6px 0 16px; padding: 0; list-style: none; }
.answer-list.ordered { gap: 10px; }
.answer-list-item { display: grid; grid-template-columns:20px minmax(0, 1fr); gap: 7px; align-items: start; }
.answer-list-marker { color: var(--brand-strong); font-weight: 700; line-height: 1.85; }
.answer-list-item p { margin: 0; }
.answer-schedule { margin: 16px 0 2px; border-top: 1px solid var(--line); }
.answer-schedule-item { display: grid; grid-template-columns: 132px minmax(0, 1fr); gap: 14px; padding: 13px 0; border-bottom: 1px solid var(--line); }
.answer-item-meta { display: flex; flex-direction: column; align-items: flex-start; gap: 7px; }
.answer-status { display: inline-flex; align-items: center; min-height: 20px; padding: 2px 8px; border-radius: 999px; font-size: 10px; font-weight: 700; line-height: 1.4; }
.answer-status.pending { background: var(--brand-weak); color: var(--brand-strong); }
.answer-status.confirmed { background: color-mix(in srgb, var(--ok) 11%, var(--surface)); color: color-mix(in srgb, var(--ok) 82%, var(--text)); }
.answer-item-body { min-width: 0; }
.answer-item-body h4 { margin: 0 0 4px; color: var(--text); font-size: 14px; font-weight: 700; line-height: 1.65; }
.answer-source { margin: 0; color: var(--text-3); font-size: 12px; line-height: 1.65; }
.answer-source span { margin-right: 7px; color: var(--text-3); font-weight: 700; }
.assistant-actions { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-top: 14px; color: var(--text-3); font-size: 9px; }
.copy-btn { border: none; background: transparent; color: var(--text-3); font-size: 10px; }
.copy-btn:hover { color: var(--brand-strong); }

.workflow-card { align-self: center; width: min(780px, 100%); padding: 20px; border-radius: 14px; }
.workflow-head { display: flex; align-items: center; gap: 12px; }
.workflow-glyph { width: 40px; height: 40px; display: grid; place-items: center; flex-shrink: 0; border-radius: 12px; background: var(--brand-weak); color: var(--brand-strong); font-size: var(--text-sm); font-weight: 700; }
.workflow-head h3 { margin: 0; font-size: 16px; letter-spacing: -.01em; }
.done-pill { margin-left: auto; padding: 4px 9px; border-radius: 999px; background: color-mix(in srgb, var(--ok) 11%, var(--surface)); color: color-mix(in srgb, var(--ok) 82%, var(--text)); font-size: 10px; font-weight: 600; }
.workflow-summary { margin: 18px 0; color: var(--text); font-size: 15px; font-weight: 600; line-height: 1.65; }
.run-steps { display: flex; flex-direction: column; gap: 0; margin: 0 0 18px; padding: 0; list-style: none; }
.run-steps li { position: relative; display: grid; grid-template-columns: 22px 1fr; gap: 2px 10px; min-height: 42px; padding: 7px 0; }
.run-steps li:not(:last-child)::after { content: ''; position: absolute; left: 10px; top: 28px; bottom: -5px; width: 1px; background: var(--line); }
.step-check { position: relative; z-index: 1; grid-row: span 2; width: 21px; height: 21px; display: grid; place-items: center; border-radius: 50%; background: color-mix(in srgb, var(--ok) 12%, var(--surface)); color: var(--ok); font-size: 10px; font-weight: 700; }
.run-steps b { font-size: var(--text-xs); font-weight: 600; }
.run-steps small { color: var(--text-3); font-size: 10px; line-height: 1.5; }
.section-label { margin: 0 0 9px; color: var(--text-3); font-size: 10px; font-weight: 600; letter-spacing: .04em; }
.wf-findings { display: flex; flex-direction: column; gap: 7px; }
.finding { display: flex; flex-direction: column; gap: 4px; width: 100%; padding: 11px 12px; border: 1px solid var(--line); border-radius: 10px; background: var(--surface); color: var(--text); text-align: left; transition: border-color var(--dur-1) var(--ease-out), background var(--dur-1) var(--ease-out); }
.finding:hover { border-color: color-mix(in srgb, var(--brand) 50%, var(--line)); background: color-mix(in srgb, var(--brand-weak) 22%, var(--surface)); }
.finding small { display: flex; align-items: center; gap: 4px; color: var(--text-3); font-size: 10px; }
.finding-source { color: var(--brand-strong); font-size: 10px; font-weight: 700; }
.finding b { font-size: var(--text-xs); font-weight: 700; line-height: 1.6; }
.wf-schedule { margin-top: 16px; }
.wf-schedule > div { display: flex; align-items: center; gap: 12px; padding: 8px 0; border-top: 1px solid var(--line); font-size: var(--text-xs); }
.wf-schedule time { color: var(--brand-strong); font-variant-numeric: tabular-nums; }

.composer-wrap { position: relative; width: min(900px, 100%); margin: 0 auto; padding: 12px 0 16px; }
.composer {
  display: flex; flex-direction: column; gap: 10px; padding: 18px 16px 12px; border: 1px solid #deddd8; border-radius: 22px;
  background: var(--surface); box-shadow: 0 2px 4px rgba(29,28,26,.02), 0 12px 32px rgba(29,28,26,.045);
  transition: border-color var(--dur-1) var(--ease-out), box-shadow var(--dur-1) var(--ease-out);
}
.composer:focus-within { border-color: color-mix(in srgb, var(--brand) 48%, var(--line)); box-shadow: 0 0 0 3px color-mix(in srgb, var(--brand) 7%, transparent), 0 12px 32px rgba(29,28,26,.05); }
.composer textarea { width: 100%; min-width: 0; min-height: 62px; max-height: 144px; padding: 2px 6px 8px; border: none; outline: none; resize: none; background: transparent; font-size: 16px; line-height: 1.65; }
.composer textarea::placeholder { color: var(--text-3); }
.active-capabilities { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; }
.active-capability { display: inline-flex; align-items: center; gap: 6px; padding: 4px 5px 4px 7px; border: 1px solid color-mix(in srgb, var(--brand) 22%, var(--line)); border-radius: 999px; background: var(--brand-weak); color: var(--brand-strong); font-size: 10px; }
.active-capability i { display: grid; place-items: center; width: 16px; height: 16px; border-radius: 50%; background: var(--brand); color: #fff; font-size: 8px; font-style: normal; }
.active-capability button { width: 17px; height: 17px; padding: 0; border: none; border-radius: 50%; background: transparent; color: inherit; cursor: pointer; }
.active-capabilities > small { margin-left: auto; color: var(--text-3); font-size: 9px; }
.composer-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 10px; min-width: 0; padding-top: 11px; border-top: 1px dashed var(--line); }
.composer-tools, .composer-options { display: flex; align-items: center; gap: 6px; min-width: 0; }
.composer-icon { position: relative; width: 34px; height: 34px; display: grid; place-items: center; flex-shrink: 0; border: 1px solid transparent; border-radius: 50%; background: transparent; color: var(--text-2); line-height: 1; transition: background var(--dur-1) var(--ease-out), color var(--dur-1) var(--ease-out), border-color var(--dur-1) var(--ease-out); }
.composer-icon svg { width: 19px; height: 19px; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; }
.composer-icon:hover { background: var(--surface-2); color: var(--text); }
.model-settings { width: 28px; height: 28px; margin-left: -4px; color: var(--text-3); }
.model-settings svg { width: 16px; height: 16px; }
.composer-icon:disabled { opacity: .4; pointer-events: none; }
.plus-btn { border-color: var(--line); background: var(--surface); color: var(--text); font-size: 22px; font-weight: 300; }
.plus-btn:hover, .plus-btn[aria-expanded="true"] { border-color: var(--brand); background: var(--brand-weak); color: var(--brand-strong); }
.folder-btn { color: var(--text-3); }
.permission-pill { height: 32px; display: inline-flex; align-items: center; gap: 5px; padding: 0 7px; border: none; border-radius: 8px; background: transparent; color: #d92d20; font-size: 11px; white-space: nowrap; transition: background var(--dur-1) var(--ease-out); }
.permission-pill > span { font-size: 13px; line-height: 1; }
.permission-pill > i { color: currentColor; font-size: 11px; font-style: normal; opacity: .7; }
.permission-pill:hover, .permission-pill[aria-expanded="true"] { background: rgba(217,45,32,.07); }
.permission-pill.granted { color: #12805c; }
.permission-pill.granted:hover, .permission-pill.granted[aria-expanded="true"] { background: rgba(18,128,92,.08); }
.upload-state { display: inline-flex; align-items: center; gap: 5px; color: var(--text-3); font-size: 10px; white-space: nowrap; }
.upload-state i { width: 6px; height: 6px; border-radius: 50%; background: var(--brand); animation: breathe 1s infinite; }
.select-control { display: flex; align-items: center; gap: 4px; height: 32px; padding: 0 4px; border: 1px solid transparent; border-radius: 8px; background: transparent; color: var(--text-3); font-size: 11px; }
.select-control:hover { background: var(--surface-2); }
.select-control > span { flex-shrink: 0; }
.select-control:focus-within { border-color: var(--line); background: var(--surface-2); }
.model-control { flex: 1; min-width: 0; max-width: 210px; }
.model-glyph { color: var(--text-2); font-size: 14px; }
.effort-control { flex-shrink: 0; }
.composer-select { height: 30px; max-width: none; padding: 0 18px 0 1px; border: none; border-radius: 8px; outline: none; background: transparent; color: var(--text-2); font: inherit; font-size: 11px; cursor: pointer; text-overflow: ellipsis; }
.effort-select { width: 56px; }
.voice-btn { position: relative; color: var(--text-2); }
.voice-btn.listening { background: var(--brand-weak); color: var(--brand-strong); }
.voice-btn.listening::after { content: ""; position: absolute; inset: -3px; border: 1px solid var(--brand); border-radius: 10px; animation: voice-pulse 1.4s ease-out infinite; }
.voice-btn:disabled { opacity: .45; cursor: not-allowed; }
.voice-wave { position: absolute; right: 5px; bottom: 5px; width: 5px; height: 5px; border-radius: 50%; background: var(--brand); }
.send-btn { width: 38px; height: 38px; display: inline-grid; place-items: center; flex-shrink: 0; padding: 0; border: none; border-radius: 11px; background: #169c79; color: #fff; transition: background var(--dur-1) var(--ease-out), transform var(--dur-1) var(--ease-out), opacity var(--dur-1) var(--ease-out); }
.send-btn svg { width: 21px; height: 21px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
.send-btn:hover { background: #128565; }
.send-btn:active { transform: scale(.95); }
.send-btn:disabled { background: color-mix(in srgb, #169c79 34%, var(--surface)); color: color-mix(in srgb, #fff 72%, transparent); pointer-events: none; }
.stop-btn { height: 38px; display: inline-flex; align-items: center; gap: 7px; padding: 0 12px; border: none; border-radius: 11px; background: #e8f5f0; color: #128565; font-size: 11px; font-weight: 600; }
.stop-btn i { font-size: 9px; font-style: normal; }
.hidden-input { display: none; }
.composer-hint { display: flex; justify-content: space-between; gap: 10px; padding: 8px 4px 0; color: var(--text-3); font-size: 9px; }
.attachment-strip { display: flex; gap: 7px; padding: 1px 0 5px; overflow-x: auto; scrollbar-width: thin; }
.attachment-chip { min-width: 180px; max-width: 250px; display: flex; align-items: center; gap: 8px; padding: 7px 8px; border: 1px solid var(--line); border-radius: 10px; background: var(--surface-2); }
.attachment-kind { width: 27px; height: 27px; display: grid; place-items: center; flex-shrink: 0; border-radius: 7px; background: var(--surface); color: var(--brand-strong); font-size: 14px; }
.attachment-copy { min-width: 0; flex: 1; display: flex; flex-direction: column; gap: 2px; }
.attachment-copy b { overflow: hidden; font-size: 10px; font-weight: 600; white-space: nowrap; text-overflow: ellipsis; }
.attachment-copy small { color: var(--text-3); font-size: 9px; }
.attachment-chip button { width: 22px; height: 22px; display: grid; place-items: center; flex-shrink: 0; border: none; border-radius: 50%; background: transparent; color: var(--text-3); font-size: 15px; }
.attachment-chip button:hover { background: var(--surface); color: var(--text); }

.workspace-menu {
  position: absolute; left: 0; bottom: calc(100% + 8px); z-index: 31; width: min(460px, 100%);
  max-height: min(620px, calc(100vh - 180px)); overflow-y: auto; padding: 20px;
  border-radius: 16px; box-shadow: var(--shadow-2); animation: menu-in 180ms var(--ease-out);
}
.workspace-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 14px; }
.workspace-head h3 { margin: 0; font-size: 18px; letter-spacing: -.02em; }
.workspace-intro { margin: 10px 0 16px; color: var(--text-2); font-size: var(--text-xs); line-height: 1.65; }
.workspace-path { display: flex; flex-direction: column; gap: 6px; }
.workspace-path span, .workspace-list-label { color: var(--text-3); font-size: 10px; font-weight: 600; }
.workspace-path-row { display: flex; align-items: center; gap: 8px; }
.workspace-path input { flex: 1; min-width: 0; width: 100%; height: 40px; padding: 0 11px; border: 1px solid var(--line); border-radius: 9px; outline: none; background: var(--surface-2); font: inherit; font-size: var(--text-xs); }
.workspace-choose { flex-shrink: 0; height: 40px; padding-inline: 12px; white-space: nowrap; }
.workspace-choose:disabled { cursor: wait; opacity: .6; }
.workspace-path input:focus-visible { border-color: var(--brand); box-shadow: 0 0 0 3px color-mix(in srgb, var(--brand) 12%, transparent); }
.workspace-grant-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-top: 10px; }
.workspace-grant-row .btn { height: 34px; font-size: 10px; }
.access-switch { display: inline-flex; padding: 3px; border: 1px solid var(--line); border-radius: 999px; background: var(--surface-2); }
.access-switch button { height: 26px; padding: 0 11px; border: none; border-radius: 999px; background: transparent; color: var(--text-3); font-size: 10px; }
.access-switch button.on { background: var(--surface); color: var(--text); box-shadow: 0 1px 3px rgba(29,28,26,.08); }
.workspace-confirm { display: flex; align-items: flex-start; gap: 8px; margin-top: 12px; padding: 10px; border-radius: 9px; background: color-mix(in srgb, var(--warn) 9%, var(--surface)); color: color-mix(in srgb, var(--warn) 78%, var(--text)); font-size: 10px; line-height: 1.55; }
.workspace-confirm input { margin-top: 2px; accent-color: var(--warn); }
.workspace-list { margin-top: 18px; padding-top: 15px; border-top: 1px solid var(--line); }
.workspace-list-label { margin: 0 0 9px; }
.workspace-item { display: flex; align-items: center; gap: 9px; padding: 9px 0; }
.workspace-item + .workspace-item { border-top: 1px solid var(--line); }
.workspace-item-icon { width: 30px; height: 30px; display: grid; place-items: center; flex-shrink: 0; border-radius: 8px; background: var(--brand-weak); color: var(--brand-strong); }
.workspace-item-copy { min-width: 0; flex: 1; display: flex; flex-direction: column; gap: 3px; }
.workspace-item-copy b { overflow: hidden; font-size: 10px; font-weight: 600; white-space: nowrap; text-overflow: ellipsis; }
.workspace-item-copy small { color: var(--text-3); font-size: 9px; }
.workspace-item-actions { display: flex; align-items: center; gap: 4px; }
.workspace-item-actions button { height: 25px; padding: 0 7px; border: 1px solid transparent; border-radius: 999px; background: transparent; color: var(--text-3); font-size: 9px; }
.workspace-item-actions button.on { border-color: var(--line); background: var(--surface-2); color: var(--text); }
.workspace-item-actions .remove-workspace { width: 25px; padding: 0; font-size: 15px; }
.workspace-item-actions .remove-workspace:hover { background: color-mix(in srgb, var(--warn) 9%, var(--surface)); color: var(--warn); }
.workspace-security { margin: 14px 0 0; padding: 10px 11px; border-radius: 9px; background: var(--surface-2); color: var(--text-3); font-size: 9px; line-height: 1.6; }

.cap-menu {
  position: absolute; left: 0; bottom: calc(100% + 8px); z-index: 30;
  display: grid; grid-template-columns: 148px minmax(0, 1fr); width: min(700px, 100%);
  max-height: min(520px, calc(100vh - 180px)); overflow: hidden; padding: 0;
  border-radius: 18px; box-shadow: var(--shadow-2); animation: menu-in 180ms var(--ease-out);
}
.cap-rail {
  display: flex; flex-direction: column; min-height: 0; padding: 16px 12px 12px;
  border-right: 1px solid var(--line); background: color-mix(in srgb, var(--surface-2) 72%, var(--surface));
}
.cap-rail-head { display: flex; align-items: center; gap: 9px; padding: 2px 4px 16px; }
.cap-brand-mark { width: 30px; height: 30px; display: grid; place-items: center; flex-shrink: 0; border-radius: 9px; background: var(--brand); color: #fff; font-size: 15px; }
.cap-rail-head > span:last-child { min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.cap-rail-head b { font-size: 12px; font-weight: 700; }
.cap-rail-head small { color: var(--text-3); font-size: 9px; white-space: nowrap; }
.cap-nav { display: flex; flex-direction: column; gap: 4px; }
.cap-nav button { height: 40px; display: flex; align-items: center; gap: 9px; padding: 0 9px; border: 1px solid transparent; border-radius: 10px; background: transparent; color: var(--text-2); text-align: left; transition: background var(--dur-1) var(--ease-out), color var(--dur-1) var(--ease-out), border-color var(--dur-1) var(--ease-out); }
.cap-nav button:hover { background: color-mix(in srgb, var(--surface) 55%, transparent); color: var(--text); }
.cap-nav button.active { border-color: color-mix(in srgb, var(--brand) 18%, var(--line)); background: var(--surface); color: var(--brand-strong); box-shadow: 0 1px 3px rgba(29,28,26,.05); }
.cap-nav-glyph { width: 25px; height: 25px; display: grid; place-items: center; flex-shrink: 0; border-radius: 7px; background: color-mix(in srgb, var(--text) 5%, transparent); font-size: 9px; font-weight: 700; }
.cap-nav button.active .cap-nav-glyph { background: var(--brand-weak); }
.cap-nav b { font-size: 12px; font-weight: 600; }
.cap-nav i { min-width: 20px; margin-left: auto; padding: 2px 5px; border-radius: 999px; background: color-mix(in srgb, var(--text) 6%, transparent); color: var(--text-3); font-size: 9px; font-style: normal; text-align: center; font-variant-numeric: tabular-nums; }
.cap-nav button.active i { background: var(--brand-weak); color: var(--brand-strong); }
.cap-local { display: flex; align-items: center; gap: 6px; margin: auto 4px 0; padding-top: 14px; color: var(--text-3); font-size: 9px; }
.cap-local i { width: 6px; height: 6px; border-radius: 50%; background: var(--ok); }
.cap-content { display: flex; flex-direction: column; min-width: 0; min-height: 0; padding: 16px; }
.cap-search-row { display: flex; align-items: center; gap: 8px; }
.cap-search { flex: 1; min-width: 0; height: 38px; display: flex; align-items: center; gap: 8px; padding: 0 10px; border: 1px solid var(--line); border-radius: 10px; background: var(--surface-2); transition: border-color var(--dur-1) var(--ease-out), box-shadow var(--dur-1) var(--ease-out); }
.cap-search:focus-within { border-color: color-mix(in srgb, var(--brand) 55%, var(--line)); box-shadow: 0 0 0 3px color-mix(in srgb, var(--brand) 9%, transparent); }
.cap-search svg { width: 16px; height: 16px; flex-shrink: 0; fill: none; stroke: var(--text-3); stroke-width: 1.7; stroke-linecap: round; }
.cap-search input { flex: 1; min-width: 0; border: none; outline: none; background: transparent; font: inherit; font-size: 12px; }
.cap-search input::placeholder { color: var(--text-3); }
.cap-search button { width: 22px; height: 22px; display: grid; place-items: center; flex-shrink: 0; padding: 0; border: none; border-radius: 50%; background: transparent; color: var(--text-3); font-size: 15px; }
.cap-search button:hover { background: var(--surface); color: var(--text); }
.close-btn { width: 30px; height: 30px; display: grid; place-items: center; flex-shrink: 0; border: none; border-radius: 50%; background: var(--surface-2); color: var(--text-2); font-size: 18px; line-height: 1; }
.close-btn:hover { background: var(--brand-weak); color: var(--brand-strong); }
.cap-content-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; padding: 17px 2px 12px; }
.cap-content-head h3 { margin: 0; font-size: 17px; letter-spacing: -.02em; }
.cap-content-head p { margin: 4px 0 0; color: var(--text-3); font-size: 10px; }
.cap-content-head > span { flex-shrink: 0; padding: 3px 7px; border-radius: 999px; background: var(--surface-2); color: var(--text-3); font-size: 9px; font-variant-numeric: tabular-nums; }
.cap-results { display: flex; flex-direction: column; gap: 6px; min-height: 0; overflow-y: auto; overscroll-behavior: contain; padding-right: 2px; scrollbar-width: thin; }
.cap-results > button { display: flex; align-items: center; gap: 10px; min-width: 0; min-height: 58px; padding: 9px 10px; border: 1px solid transparent; border-radius: 11px; background: transparent; color: var(--text); text-align: left; transition: border-color var(--dur-1) var(--ease-out), background var(--dur-1) var(--ease-out); }
.cap-results > button:hover { border-color: var(--line); background: var(--surface-2); }
.cap-results > button.selected { border-color: color-mix(in srgb, var(--brand) 35%, var(--line)); background: var(--brand-weak); }
.cap-results > button:disabled { opacity: .45; pointer-events: none; }
.cap-glyph { width: 32px; height: 32px; display: grid; place-items: center; flex-shrink: 0; border: 1px solid var(--line); border-radius: 9px; background: var(--surface); color: var(--brand-strong); font-size: 10px; font-weight: 700; }
.cap-results > button.selected .cap-glyph { border-color: color-mix(in srgb, var(--brand) 25%, var(--line)); }
.cap-results :deep(.chic) { width: 32px; height: 32px; border-radius: 9px; box-shadow: none; }
.cap-results :deep(.chic svg) { width: 17px; height: 17px; }
.cap-item-copy { min-width: 0; flex: 1; display: flex; flex-direction: column; gap: 4px; }
.cap-item-copy b { overflow: hidden; font-size: 12px; font-weight: 700; white-space: nowrap; text-overflow: ellipsis; }
.cap-item-copy small { overflow: hidden; color: var(--text-3); font-size: 10px; line-height: 1.45; white-space: nowrap; text-overflow: ellipsis; }
.cap-item-action { flex-shrink: 0; padding: 4px 8px; border-radius: 999px; background: var(--surface-2); color: var(--text-3); font-size: 9px; }
.cap-results > button:hover .cap-item-action, .cap-results > button.selected .cap-item-action { background: var(--surface); color: var(--brand-strong); }
.cap-empty-state { display: grid; place-items: center; padding: 42px 16px; color: var(--text-3); text-align: center; }
.cap-empty-state > span { margin-bottom: 8px; color: var(--brand-strong); font-size: 26px; }
.cap-empty-state b { color: var(--text-2); font-size: 12px; }
.cap-empty-state p { margin: 5px 0 0; font-size: 10px; }
.cap-menu-footer { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--line); color: var(--text-3); font-size: 9px; }
.cap-menu-footer > span { display: inline-flex; align-items: center; gap: 5px; }
.cap-menu-footer i { width: 14px; height: 14px; display: grid; place-items: center; border-radius: 50%; background: color-mix(in srgb, var(--ok) 12%, var(--surface)); color: var(--ok); font-size: 8px; font-style: normal; }
.cap-menu-footer button { flex-shrink: 0; padding: 0; border: none; background: transparent; color: var(--brand-strong); font-size: 10px; font-weight: 600; }
.cap-menu-footer button:hover { text-decoration: underline; text-underline-offset: 3px; }

.drawer-mask { position: fixed; inset: 0; z-index: 55; background: rgba(29, 28, 26, .2); backdrop-filter: blur(3px); }
.calendar-preview { position: absolute; top: 80px; right: 24px; bottom: 24px; width: min(390px, calc(100vw - 32px)); padding: 22px; overflow-y: auto; border-radius: 16px; box-shadow: var(--shadow-2); animation: drawer-in 220ms var(--ease-out); }
.drawer-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; margin-bottom: 20px; }
.drawer-head h3 { margin: 0; font-size: 21px; letter-spacing: -.02em; }
.drawer-empty { padding: 36px 0; color: var(--text-3); text-align: center; font-size: var(--text-sm); }
.calendar-list { display: flex; flex-direction: column; gap: 9px; }
.calendar-item { display: flex; align-items: center; gap: 13px; padding: 13px; border: 1px solid var(--line); border-radius: 10px; background: var(--surface-2); }
.calendar-item time { min-width: 72px; color: var(--brand-strong); font-size: var(--text-xs); font-variant-numeric: tabular-nums; }
.calendar-item > div { min-width: 0; display: flex; flex-direction: column; gap: 3px; }
.calendar-item b { font-size: var(--text-sm); font-weight: 700; }
.calendar-item small { color: var(--text-3); font-size: 10px; }
.calendar-item button { width: 30px; height: 30px; margin-left: auto; border: none; border-radius: 50%; background: var(--surface); color: var(--brand-strong); }
.full-calendar { width: 100%; height: 40px; margin-top: 20px; border-color: var(--text); background: var(--text); color: var(--surface); }
.full-calendar:hover { border-color: color-mix(in srgb, var(--text) 86%, var(--surface)); background: color-mix(in srgb, var(--text) 86%, var(--surface)); color: var(--surface); }

.mask { position: fixed; inset: 0; z-index: 70; display: grid; place-items: center; padding: 16px; background: rgba(29, 28, 26, .34); backdrop-filter: blur(5px); }
.approve { width: min(460px, 100%); overflow: hidden; border-radius: 16px; outline: none; box-shadow: var(--shadow-2); animation: approve-in 180ms var(--ease-out); }
.warn-bar { display: flex; align-items: center; gap: 8px; padding: 11px 18px; background: var(--warn); color: #fff; font-size: var(--text-xs); font-weight: 600; }
.warn-bar span { width: 17px; height: 17px; display: grid; place-items: center; border: 1px solid rgba(255,255,255,.6); border-radius: 50%; font-size: 10px; }
.approval-heading { margin: 20px 20px 14px; }
.approval-heading h4 { display: flex; align-items: center; gap: 9px; margin: 0; font-size: 18px; }
.approval-heading h4 .risk { margin-left: 0; }
.approval-heading > p:last-child { margin: 8px 0 0; color: var(--text-2); font-size: var(--text-xs); line-height: 1.6; }
.ap-args { max-height: 210px; margin: 0 20px; padding: 13px; overflow: auto; border-radius: 10px; background: var(--surface-2); font-family: inherit; font-size: var(--text-xs); line-height: 1.7; }
.ap-args p { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; }
.approval-note { margin: 13px 20px 0; color: var(--text-3); font-size: var(--text-xs); line-height: 1.6; }
.ap-acts { display: flex; justify-content: flex-end; gap: 10px; margin: 20px; }
.ap-acts .btn { min-width: 92px; height: 38px; }
.ap-acts .btn-primary { border-color: var(--text); background: var(--text); color: var(--surface); }
.ap-acts .btn-primary:hover { border-color: color-mix(in srgb, var(--text) 86%, var(--surface)); background: color-mix(in srgb, var(--text) 86%, var(--surface)); color: var(--surface); }
.ap-acts .btn.selected { border-color: var(--brand); box-shadow: 0 0 0 3px color-mix(in srgb, var(--brand) 12%, transparent); }
.approval-shortcut { margin: -8px 20px 16px; color: var(--text-3); font-size: 9px; text-align: right; }
.toast { position: fixed; left: 50%; bottom: 28px; z-index: 90; max-width: min(520px, calc(100vw - 32px)); padding: 11px 17px; transform: translateX(-50%); border-radius: 999px; background: #241f1a; color: #fff; box-shadow: var(--shadow-2); font-size: var(--text-xs); }

@keyframes breathe { 50% { opacity: .4; transform: scale(.86); } }
@keyframes spin { to { transform: rotate(360deg); } }
@keyframes menu-in { from { opacity: 0; transform: translateY(8px) scale(.99); } to { opacity: 1; transform: none; } }
@keyframes drawer-in { from { opacity: 0; transform: translateX(18px); } to { opacity: 1; transform: none; } }
@keyframes approve-in { from { opacity: 0; transform: translateY(6px) scale(.985); } to { opacity: 1; transform: none; } }
@keyframes answer-in { from { opacity: .55; } to { opacity: 1; } }
@keyframes voice-pulse { from { opacity: .7; transform: scale(.92); } to { opacity: 0; transform: scale(1.18); } }

@media (max-width: 1120px) {
  .chat-workspace { grid-template-columns: 188px minmax(0, 1fr); }
  .agent-pill { display: none; }
  .context-pill { max-width: 170px; }
  .conversation-head { padding-inline: 20px; }
}
@media (max-width: 960px) {
  .chat-workspace { grid-template-columns: 68px minmax(0, 1fr); }
  .session-rail { padding: 14px 9px 10px; }
  .rail-heading, .session-section-label, .new-label, .session-copy, .session-active, .agent-mini .session-copy, .online-dot { display: none; }
  .rail-head { justify-content: center; margin-bottom: 16px; }
  .new-chat { width: 38px; height: 38px; justify-content: center; padding: 0; }
  .session-item { justify-content: center; min-height: 44px; padding: 7px 0; border: none; }
  .session-item.on { border: none; background: var(--surface); }
  .session-select { justify-content: center; }
  .session-row-actions { display: none; }
  .session-mark { width: 30px; height: 30px; }
  .agent-mini { justify-content: center; padding-inline: 0; }
  .context-pill { display: none; }
  .messages { padding-inline: 22px; }
}
@media (min-width: 621px) and (max-width: 960px) {
  .session-section-label { display: flex; justify-content: center; margin: 0 0 8px; }
  .session-section-label > span { display: none; }
  .session-order-toggle { min-width: 40px; padding: 4px 6px; text-align: center; }
  .ordering-sessions .drag-handle { display: none; }
  .ordering-sessions .session-item { flex-wrap: wrap; gap: 0; padding: 4px 0; }
  .ordering-sessions .session-select { flex: 0 0 100%; }
  .ordering-sessions .session-order-actions { width: 100%; flex-direction: row; justify-content: center; }
}
@media (max-width: 900px) {
  .composer-toolbar { flex-wrap: wrap; }
  .composer-options { margin-left: auto; }
  .model-control { max-width: 180px; }
}
@media (max-width: 720px) {
  .conversation-head { min-height: 66px; padding: 12px 16px; }
  .conversation-title { gap: 9px; }
  .conversation-title h2 { font-size: 16px; }
  .calendar-link { width: 34px; padding: 0; justify-content: center; font-size: 0; }
  .calendar-link span { font-size: 11px; }
  .messages { padding: 20px 16px 24px; }
  .welcome { padding-block: 24px; }
  .welcome h1 { font-size: 30px; }
  .welcome-desc { font-size: 14px; }
  .context-strip { flex-wrap: wrap; gap: 7px 10px; }
  .context-strip > span:last-child { width: 100%; margin-left: 0; }
  .quick { grid-template-columns: 1fr; }
  .assistant-content { padding-left: 0; }
  .assistant-meta { margin-bottom: 12px; }
  .answer-schedule-item { grid-template-columns: 1fr; gap: 7px; }
  .answer-item-meta { flex-direction: row; align-items: center; }
  .composer-wrap { padding-inline: 0; }
  .composer-toolbar { flex-wrap: wrap; }
  .composer-options { margin-left: auto; }
  .model-control { max-width: 180px; }
  .workflow-card { padding: 16px; }
  .cap-menu { position: fixed; left: 12px; right: 12px; bottom: 108px; grid-template-columns: 1fr; grid-template-rows: auto minmax(0, 1fr); width: auto; max-width: none; max-height: calc(100vh - 140px); }
  .cap-rail { padding: 8px; border-right: 0; border-bottom: 1px solid var(--line); }
  .cap-rail-head, .cap-local { display: none; }
  .cap-nav { flex-direction: row; gap: 5px; overflow-x: auto; scrollbar-width: none; }
  .cap-nav button { flex: 0 0 auto; height: 34px; gap: 7px; padding: 0 10px; }
  .cap-nav-glyph { width: 22px; height: 22px; }
  .cap-content { padding: 12px; }
  .cap-content-head { padding: 13px 2px 9px; }
  .workspace-menu { position: fixed; left: 12px; right: 12px; bottom: 108px; width: auto; max-width: none; max-height: calc(100vh - 140px); }
  .composer-hint span:last-child { display: none; }
}
@media (max-width: 620px) {
  .chat-workspace { display: block; border-radius: 12px; }
  .conversation { height: 100%; }
  .session-rail { display: none; }
  .mobile-new, .mobile-sessions { display: grid; }
  .session-drawer-backdrop { position: fixed; z-index: 90; inset: 0; display: block; border: none; background: rgba(29,28,26,.28); backdrop-filter: blur(2px); -webkit-backdrop-filter: blur(2px); }
  .session-drawer-open .session-rail { position: fixed; z-index: 91; top: 0; bottom: 0; left: 0; display: flex; width: min(280px, 86vw); padding: 18px 12px 14px; box-shadow: var(--shadow-2); }
  .session-drawer-open .rail-heading, .session-drawer-open .session-section-label, .session-drawer-open .new-label, .session-drawer-open .session-copy, .session-drawer-open .session-active, .session-drawer-open .agent-mini .session-copy, .session-drawer-open .online-dot { display: flex; }
  .session-drawer-open .rail-heading { display: flex; flex-direction: column; }
  .session-drawer-open .rail-head { justify-content: space-between; }
  .session-drawer-open .new-chat { width: auto; padding: 0 11px; }
  .session-drawer-open .session-item { justify-content: flex-start; min-height: 52px; padding: 4px; border: 1px solid transparent; }
  .session-drawer-open .session-select { justify-content: flex-start; }
  .session-drawer-open .session-row-actions { display: flex; opacity: 1; pointer-events: auto; }
  .session-drawer-open .agent-mini { justify-content: flex-start; padding-inline: 8px; }
  .conversation-head { padding-inline: 12px; }
  .user-message-stack { max-width: 92%; }
  .assistant-actions > span { display: none; }
  .assistant-actions { justify-content: flex-end; }
  .tool summary em { display: none; }
  .calendar-preview { top: 72px; right: 12px; bottom: 12px; width: calc(100vw - 24px); }
  .composer { border-radius: 18px; }
  .composer-tools { width: 100%; }
  .composer-options { width: 100%; justify-content: flex-end; }
  .model-control { flex: 1; max-width: none; }
  .workspace-item { align-items: flex-start; flex-wrap: wrap; }
  .workspace-item-copy { min-width: calc(100% - 45px); }
  .workspace-item-actions { margin-left: 39px; }
}
@media (max-width: 420px) {
  .permission-pill { padding-inline: 8px; font-size: 9px; }
  .composer-tools { gap: 4px; }
  .composer-options { gap: 5px; }
}
@media (prefers-reduced-motion: reduce) {
  .messages, .cap-menu, .workspace-menu, .calendar-preview, .approve, .tool-node.run, .turn-state i, .voice-btn.listening::after { animation: none; scroll-behavior: auto; }
}
</style>
