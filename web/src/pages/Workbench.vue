<script setup>
import { computed, defineAsyncComponent, inject, nextTick, onMounted, onUnmounted, reactive, ref } from 'vue'
const WorkflowBuilder = defineAsyncComponent(() => import('../components/WorkflowBuilder.vue'))
const GameCenter = defineAsyncComponent(() => import('../components/GameCenter.vue'))
import {
  get, workbenchData, workbenchInsights, workbenchTurn, skillCatalog, runWorkflow, listDrafts, listAssets,
  chooseWorkspace,
  listAutomations, saveAutomation as saveAutomationRequest, toggleAutomation,
  runAutomation, automationHistory, removeAutomation, searchKnowledge, saveKnowledge,
  removeKnowledge, listAgentProfiles, saveAgentProfile, removeAgentProfile, runAgentProfile, agentRuns,
  knowledgeDocument, senderDisplayName, senderInitial, openMessageSource,
  externalApps as loadExternalApps, launchExternalApp, externalAppConfiguration,
  agentPresets as loadAgentPresets, knowledgeSources as loadKnowledgeSources,
  addKnowledgeSource as connectKnowledgeSource, syncKnowledgeSource, removeKnowledgeSource,
  knowledgeTree as loadKnowledgeTree, knowledgeItem, workflowTemplates,
  customWorkflows, saveCustomWorkflow, removeCustomWorkflow, IS_DEMO
} from '../api.js'

const SECTIONS = [
  { key: 'overview', label: '总览', glyph: '⌂' },
  { key: 'workflows', label: '工作流', glyph: '⇄' },
  { key: 'automations', label: '自动化', glyph: '◷' },
  { key: 'knowledge', label: '知识库', glyph: '▤' },
  { key: 'assets', label: '资产中心', glyph: '◇' },
  { key: 'extensions', label: '扩展应用', glyph: '▦' },
  { key: 'skills', label: 'Skills', glyph: '✦' },
  { key: 'employees', label: '数字员工', glyph: '♙' },
  { key: 'audit', label: '审计', glyph: '盾' }
]
const requestedSection = new URLSearchParams(location.search).get('panel')
const section = ref(requestedSection === 'builder' ? 'workflows'
  : SECTIONS.some(item => item.key === requestedSection) ? requestedSection : 'overview')
const workflowView = ref(requestedSection === 'builder' ? 'builder' : 'workflows')
const appGoChat = inject('goChat')
const appGoTab = inject('goTab')
const dashboard = ref(null)
const insights = ref(null)
const overviewMode = ref('context')
const insightFilters = reactive({ days: 7, q: '', status: '', skill_id: '' })
const turnDetail = ref(null)
const gameOpen = ref(false)
const gameChoice = ref('')
const gameActivity = ref(null)
const arcadeGames = [
  { id: 'snake', name: '贪吃蛇', glyph: '‹›', hint: '灵活转向' },
  { id: 'tetris', name: '俄罗斯方块', glyph: '▦', hint: '排列消除' },
  { id: 'blaster', name: '飞机打方块', glyph: '⌁', hint: '发射反击' }
]
function openArcade(game = '', activity = null) {
  gameChoice.value = game || arcadeGames[Math.floor(Math.random() * arcadeGames.length)].id
  gameActivity.value = activity
  gameOpen.value = true
}
const turnDetailLoading = ref(false)
const skillCatalogList = ref([])
const loading = ref(true)
const busy = ref('')
const notice = ref('')
const wbRoot = ref(null)
const lastUpdated = ref('')
const fullscreen = ref(false)
const employeeData = ref(null)
const employeeTab = ref('employees')
const employeeFormOpen = ref(false)
const employeeConsoleOpen = ref(false)
const employeePromptInput = ref(null)
const employeeNameInput = ref(null)
const extensionQuery = ref('')
const extensionFormOpen = ref(false)
const extensionForm = reactive({ name: '', url: '' })
const customExtensions = ref(readCustomExtensions())
const employeePresets = ref([])
const externalApps = ref([])
const knowledgeSources = ref([])
const knowledgeTree = ref([])
const knowledgeExpanded = ref(new Set())
const knowledgeRows = computed(() => {
  const rows = []
  const walk = (nodes, depth) => {
    for (const node of nodes) {
      rows.push({ ...node, depth })
      if (knowledgeExpanded.value.has(node.key)) walk(node.children, depth + 1)
    }
  }
  for (const source of knowledgeTree.value) walk(source.nodes, 0)
  return rows
})
const knowledgeSourceForm = reactive({ kind: 'local', name: '', path: '' })
let noticeTimer
let pollTimer

const data = reactive({
  workflows: [], runs: [], drafts: [], assets: [],
  automations: [], knowledge: [], agents: [], audit: []
})
const activeInfo = computed(() => SECTIONS.find(item => item.key === section.value) || SECTIONS[0])
const insightOutcome = computed(() => {
  const stats = insights.value?.stats || {}
  const total = Number(stats.runs) || 0
  const segments = [
    { key: 'completed', label: '已完成', value: Number(stats.completed) || 0, color: 'var(--ok)' },
    { key: 'failed', label: '失败', value: Number(stats.failed) || 0, color: 'var(--warn)' },
    { key: 'running', label: '运行中', value: Number(stats.running) || 0, color: 'var(--brand)' }
  ]
  let cursor = 0
  const gradient = segments.map(item => {
    const from = cursor
    cursor += total ? item.value / total * 100 : 0
    return `${item.color} ${from}% ${cursor}%`
  }).join(',')
  return { total, segments, background: total ? `conic-gradient(${gradient})` : 'var(--surface-2)' }
})
const insightHours = computed(() => {
  const values = Array.from({ length: 24 }, (_, hour) => ({
    hour,
    count: (insights.value?.heatmap || []).reduce((sum, day) => sum + (Number(day.hours?.[hour]) || 0), 0)
  }))
  return values.map(item => ({ ...item, height: item.count / Math.max(1, ...values.map(row => row.count)) * 100 }))
})
const insightToolTotal = computed(() => (insights.value?.tools || []).reduce((sum, item) => sum + Number(item.count || 0), 0))
const insightSkillTotal = computed(() => (insights.value?.skills || []).reduce((sum, item) => sum + Number(item.count || 0), 0))
const insightsSkillCount = computed(() => insightSkillTotal.value)
const peakHour = computed(() => insightHours.value.reduce((peak, item) => item.count > peak.count ? item : peak, insightHours.value[0]))
const runError = ref('')
const workflowForm = reactive({ name: '', workflow_id: 'daily_brief', interval_minutes: 60,
  description: '', execution_location: 'local', weekdays: [1, 2, 3, 4, 5], expires_at: '',
  output_mode: 'separate', direct_execution: false, agent_id: 0 })
const automationEditorOpen = ref(false)
const builderOpen = ref(requestedSection === 'builder')
const builderComponent = ref(null)
const builderWorkflow = ref(null)
const builderRunResult = ref(null)
const workflowTemplatesList = ref([])
const automationHistoryId = ref(null)
const automationHistoryList = ref([])
const automationHistoryBusy = ref(false)
const WEEKDAYS = [{ value: 1, label: '一' }, { value: 2, label: '二' }, { value: 3, label: '三' },
  { value: 4, label: '四' }, { value: 5, label: '五' }, { value: 6, label: '六' }, { value: 7, label: '日' }]
const automationId = ref(null)
const knowledgeForm = reactive({ title: '', content: '', source: '' })
const knowledgeQuery = ref('')
const knowledgeDetail = ref(null)
const agentForm = reactive({ name: '', role: '', instructions: '', model: '', workflow_id: 'daily_brief',
  schedule: '', workspace_name: '', integration_key: '', accent: '#e98642', preset_key: '' })
const agentId = ref(null)
const agentPrompt = ref('')
const agentRunsList = ref([])
const agentResult = ref(null)
const agentOutput = computed(() => {
  const events = Array.isArray(parsed(agentResult.value?.result)) ? parsed(agentResult.value.result) : []
  const final = events.find(event => event.type === 'done' && event.content)
  const streamed = events.filter(event => event.type === 'delta').map(event => event.text || '').join('')
  const text = final?.content || streamed
  const notices = events.filter(event => event.type === 'error' || event.type === 'approval')
  return text ? [{ type: 'text', text }, ...notices] : notices
})
const messageSources = computed(() => dashboard.value?.sources || [])
const maxMessageTotal = computed(() => Math.max(1, ...(dashboard.value?.message_trend || []).map(item => item.total)))
const currentEmployee = computed(() => employeeData.value?.employees.find(item => item.id === agentId.value) || null)
const extensionItems = computed(() => {
  const query = extensionQuery.value.trim().toLowerCase()
  const builtin = BUILTIN_EXTENSIONS.map(item => ({ ...item, custom: false }))
  const external = externalApps.value.map(item => ({ ...item, title: item.name, glyph: item.glyph, icon_url: item.icon_url,
    tag: item.kind, custom: false, external: true, action: 'external' }))
  const custom = customExtensions.value.map(item => ({ ...item, custom: true, action: 'url' }))
  return [...builtin, ...external, ...custom].filter(item => !query || `${item.title || item.name} ${item.desc || item.url}`.toLowerCase().includes(query))
})
const employeeGroups = computed(() => {
  const groups = new Map()
  for (const employee of employeeData.value?.employees || []) {
    const role = employee.role?.trim() || '通用助手'
    if (!groups.has(role)) groups.set(role, [])
    groups.get(role).push(employee)
  }
  return [...groups.entries()].map(([role, employees]) => ({ role, employees }))
})
const STATUS = { awaiting_authorization: '等待授权', running: '执行中', waiting_approval: '等待审批', review: '等待验收', completed: '已完成', cancelled: '已取消', failed: '执行失败' }

const WORKFLOW_META = {
  daily_brief: { glyph: '今', title: '今日重点简报', desc: '汇总重点消息、待办和日程' },
  important_digest: { glyph: '摘', title: '重要消息摘要', desc: '提炼近期重要消息，保留出处' },
  schedule_check: { glyph: '程', title: '日程体检', desc: '检查待确认与近期安排' }
}
const BUILTIN_EXTENSIONS = [
  { id: 'brief', title: '今日重点简报', desc: '汇总已订阅消息、待办和日程，只读不修改。', glyph: '今', tag: '只读工作流', action: 'workflow', value: 'daily_brief' },
  { id: 'radar', title: '重要消息雷达', desc: '提炼近期重要消息，保留会话与原始出处。', glyph: '雷', tag: '只读工作流', action: 'workflow', value: 'important_digest' },
  { id: 'schedule', title: '日程体检', desc: '检查待确认日程与近期时间冲突。', glyph: '历', tag: '只读工作流', action: 'workflow', value: 'schedule_check' },
  { id: 'draft', title: '回复起草', desc: '根据消息上下文起草内容，不自动外发。', glyph: '写', tag: '对话 Skill', action: 'prompt', value: '帮我根据最近的重要消息起草一条回复，只保存草稿，不要发送。' },
  { id: 'knowledge', title: '资料整理', desc: '检索本地知识库并输出带来源的摘要。', glyph: '知', tag: '对话 Skill', action: 'prompt', value: '请检索我的知识库，整理相关资料并给出处。' },
  { id: 'files', title: '本地文件助手', desc: '浏览已授权目录；写入仍需逐次审批。', glyph: '⌘', tag: '授权能力', action: 'section', value: 'workspaces' }
]
const EMPLOYEE_TABS = [
  { key: 'employees', label: '员工' },
  { key: 'workitems', label: '工作项' },
  { key: 'organization', label: '组织架构' },
  { key: 'health', label: '健康' }
]
const CHANNEL_COLORS = ['var(--brand)', '#6e8dd6', '#55a889', '#9a79c6', '#e5a44b', '#c7748f', '#7b8b98']

function flash(text) {
  notice.value = text
  clearTimeout(noticeTimer)
  noticeTimer = setTimeout(() => { notice.value = '' }, 5000)
}
function short(text, length = 100) {
  const value = String(text || '').replace(/\s+/g, ' ').trim()
  return value.length > length ? value.slice(0, length) + '…' : value
}
function fileSize(size) {
  const value = Number(size) || 0
  return value < 1048576 ? `${Math.max(1, Math.round(value / 1024))} KB` : `${(value / 1048576).toFixed(1)} MB`
}
function parsed(value) {
  if (typeof value === 'string') { try { return JSON.parse(value) } catch { return value } }
  return value
}
function sourceTotal() {
  return dashboard.value?.sources?.reduce((sum, item) => sum + item.count, 0) || 0
}
function donutBackground() {
  const total = sourceTotal()
  if (!total) return 'var(--surface-2)'
  let start = 0
  const stops = dashboard.value.sources.map((item, index) => {
    const from = start
    start += item.count / total * 100
    return `${channelColor(index)} ${from}% ${start}%`
  })
  return `conic-gradient(${stops.join(',')})`
}
function point(index, key) {
  const values = dashboard.value?.trend?.map(item => item[key]) || [0, 0, 0, 0, 0, 0, 0]
  const max = Math.max(...values, 1)
  return `${18 + index * 47},${104 - values[index] / max * 78}`
}
function trendPoints(key) {
  return (dashboard.value?.trend || []).map((_, index) => point(index, key)).join(' ')
}
function channelColor(index) {
  return CHANNEL_COLORS[index % CHANNEL_COLORS.length]
}
function sourcePercent(item) {
  const total = sourceTotal()
  return total ? Math.round(item.count / total * 100) : 0
}
function messageBarHeight(day) {
  return `${Math.max(3, day.total / maxMessageTotal.value * 100)}%`
}
function messageSegmentHeight(day, source) {
  return day.total ? `${day.channels[source.key] / day.total * 100}%` : '0%'
}
function formatTimestamp(value) {
  return value ? String(value).slice(5, 16) : '—'
}
function employeeState(employee) {
  if (employee.latest_status === 'running') return { label: '执行中', className: 'running' }
  if (employee.latest_status === 'failed') return { label: '需关注', className: 'attention' }
  if (employee.latest_status === 'completed') return { label: '在岗', className: 'ready' }
  return { label: '待命', className: 'idle' }
}
function runStatusLabel(status) {
  return { running: '执行中', completed: '已完成', failed: '失败' }[status] || status
}
function employeeWorkflow(employee) {
  return data.workflows.find(flow => flow.id === employee.workflow_id)?.title || WORKFLOW_META[employee.workflow_id]?.title || employee.workflow_id || '今日重点简报'
}
function employeeActivity(employee) {
  return employeeData.value?.runs.find(run => run.agent_id === employee.id)?.summary || '等待第一次任务'
}
function employeeIntegration(employee) {
  return externalApps.value.find(app => app.key === employee.integration_key)?.name || ''
}
function weekdayLabel(days) {
  const dayList = parsed(days)
  return Array.isArray(dayList) && dayList.length ? dayList.map(day => WEEKDAYS.find(item => item.value === day)?.label).filter(Boolean).join('、') : '每天'
}
function chooseEmployeePreset(event) {
  const preset = employeePresets.value.find(item => item.key === event.target.value)
  if (!preset) return
  Object.assign(agentForm, { name: preset.name, role: preset.role, instructions: preset.instructions,
    workflow_id: preset.workflow_id, schedule: preset.schedule, accent: preset.accent, preset_key: preset.key })
}
async function launchExternal(item) {
  if (item.launch_mode === 'web') return window.open(item.web_url, '_blank', 'noopener,noreferrer')
  busy.value = `external:${item.key}`
  try {
    const result = await launchExternalApp(item.key)
    if (result.url) window.open(result.url, '_blank', 'noopener,noreferrer')
    else flash(`${item.name} 已启动`)
  } catch (error) { flash(error.message) }
  finally { busy.value = '' }
}
async function copyExternalConfiguration(item) {
  try {
    const config = await externalAppConfiguration(item.key)
    await navigator.clipboard.writeText(JSON.stringify(config.mcp || {}, null, 2))
    flash('官方 MCP 配置片段已复制；未修改任何外部应用配置')
  } catch { flash('当前应用没有可复制的 MCP 配置') }
}
function readCustomExtensions() {
  try {
    const saved = JSON.parse(localStorage.getItem('fi-workbench-extensions') || '[]')
    if (!Array.isArray(saved)) return []
    return saved.filter(item => {
      if (!item?.name || !item?.url) return false
      try {
        const parsed = new URL(item.url)
        return parsed.protocol === 'https:' && !parsed.username && !parsed.password
      } catch { return false }
    }).slice(0, 20).map((item, index) => ({
      id: String(item.id || `custom-${index}`), name: String(item.name).slice(0, 60), url: item.url
    }))
  } catch { return [] }
}
function persistExtensions() {
  localStorage.setItem('fi-workbench-extensions', JSON.stringify(customExtensions.value))
}
function addExtension() {
  const name = extensionForm.name.trim()
  try {
    const url = new URL(extensionForm.url.trim())
    if (!name) return flash('请填写应用名称')
    if (url.protocol !== 'https:') return flash('远程应用入口必须使用 HTTPS')
    if (url.username || url.password) return flash('网页地址不能包含账号或密码')
    if (customExtensions.value.length >= 20) return flash('最多保存 20 个网页应用入口')
    customExtensions.value.push({ id: `custom-${Date.now()}`, name: name.slice(0, 60), url: url.href })
    persistExtensions()
    extensionForm.name = ''
    extensionForm.url = ''
    extensionFormOpen.value = false
    flash('网页应用入口已保存到本机')
  } catch { flash('请输入完整有效的 HTTPS 地址') }
}
function removeExtension(item) {
  if (!window.confirm(`移除「${item.name}」入口？`)) return
  customExtensions.value = customExtensions.value.filter(extension => extension.id !== item.id)
  persistExtensions()
}
async function launchExtension(item) {
  if (item.action === 'workflow') return executeWorkflow(item.value)
  if (item.action === 'prompt') return goChat(item.value)
  if (item.action === 'section') return selectSection(item.value)
  if (item.action === 'external') return launchExternal(item)
}
async function refreshDashboard() {
  const [overview, context] = await Promise.all([
    workbenchData(),
    workbenchInsights(insightFilters).catch(() => null)
  ])
  dashboard.value = overview
  insights.value = context
  lastUpdated.value = new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}
function numberOrDash(value) {
  return value == null ? '—' : Number(value).toLocaleString('zh-CN')
}
function tokenOrNotice(value, key = 'input_tokens') {
  return insights.value?.stats?.usage_reported ? numberOrDash(value) : '模型未上报'
}
function metricPercent(value) {
  return value == null ? '—' : `${value}%`
}
function maxInsight(items, key) {
  return Math.max(1, ...(items || []).map(item => Number(item[key]) || 0))
}
function trendBars() {
  return insights.value?.trend || []
}
function insightTrendPoints(key) {
  const rows = insights.value?.trend || []
  if (!insights.value?.stats?.usage_reported) return ''
  const max = Math.max(1, ...rows.map(item => item[key] || 0))
  return rows.map((item, index) => {
    const x = rows.length === 1 ? 50 : index / (rows.length - 1) * 100
    const y = 100 - (item[key] || 0) / max * 88
    return `${x},${y}`
  }).join(' ')
}
function heatLevel(count) {
  const max = Math.max(1, ...(insights.value?.heatmap || []).flatMap(item => item.hours || []))
  return count ? Math.max(1, Math.round(count / max * 4)) : 0
}
function turnStatus(status) {
  return ({ completed: '已完成', failed: '失败', running: '运行中', cancelled: '已取消' })[status] || status || '未知'
}
async function showTurn(requestId) {
  if (!requestId) return
  turnDetailLoading.value = true
  try { turnDetail.value = await workbenchTurn(requestId) }
  catch (error) { flash(`读取运行详情失败：${error.message}`) }
  finally { turnDetailLoading.value = false }
}
function closeTurn() {
  turnDetail.value = null
}
function openSession(id) {
  if (!id) return
  localStorage.setItem('fi-chat-session', id)
  appGoChat()
}
function resetInsightFilters() {
  Object.assign(insightFilters, { days: 7, q: '', status: '', skill_id: '' })
  refreshDashboard().catch(error => flash(error.message))
}
function skillTitle(id) {
  const catalog = insights.value?.skill_catalog || skillCatalogList.value
  return catalog.find(skill => skill.id === id)?.title || '通用对话'
}
async function openSource(message) {
  flash(await openMessageSource(message))
}
async function toggleFullscreen() {
  try {
    if (document.fullscreenElement) await document.exitFullscreen()
    else await wbRoot.value?.requestFullscreen()
  } catch { flash('当前浏览器不支持全屏，请使用浏览器全屏模式') }
}
function onFullscreenChange() {
  fullscreen.value = document.fullscreenElement === wbRoot.value
}
async function loadSection(key = section.value) {
  loading.value = true
  try {
    const loaders = {
      workflows: async () => {
        const [workflows, templates, custom] = await Promise.all([
          get('/workflows'), workflowTemplates(), customWorkflows()
        ])
        data.workflows = workflows
        workflowTemplatesList.value = templates
        data.workflows = [...data.workflows.filter(item => !item.custom), ...custom]
        data.runs = dashboard.value?.recent_runs || []
      },
      assets: async () => { const result = await listAssets(); data.assets = result.attachments; data.drafts = result.drafts },
      automations: async () => {
        const [automations, employees, workflows] = await Promise.all([
          listAutomations(), get('/workbench/employees'), get('/workflows')
        ])
        data.automations = automations
        data.workflows = workflows
        employeeData.value = employees
      },
      knowledge: async () => {
        const [documents, sources, tree] = await Promise.all([
          searchKnowledge(knowledgeQuery.value), loadKnowledgeSources(), loadKnowledgeTree(knowledgeQuery.value)
        ])
        data.knowledge = documents
        knowledgeSources.value = sources
        knowledgeTree.value = tree
      },
      extensions: async () => { externalApps.value = await loadExternalApps() },
      skills: async () => { skillCatalogList.value = await skillCatalog() },
      employees: async () => {
        const [employees, apps] = await Promise.all([get('/workbench/employees'), loadExternalApps()])
        employeeData.value = employees
        externalApps.value = apps
      },
      audit: async () => { data.audit = await get('/audit') }
    }
    if (loaders[key]) await loaders[key]()
  } catch (error) { flash(`读取${activeInfo.value.label}失败：${error.message}`) }
  finally { loading.value = false }
}
async function loadAll() {
  try { await refreshDashboard() } catch (error) { flash(error.message) }
  await loadSection()
}
function selectSection(key) {
  if (builderOpen.value && !builderComponent.value?.requestClose()) return
  section.value = key
  if (key === 'workflows') workflowView.value = 'workflows'
  const url = new URL(location.href)
  url.searchParams.set('panel', key)
  history.replaceState({}, '', url)
  loadSection(key)
}
function selectWorkflowView(view) {
  if (view === workflowView.value && (view === 'workflows' || builderOpen.value)) return
  if (builderOpen.value && view === 'workflows' && !builderComponent.value?.requestClose()) return
  workflowView.value = view
  const url = new URL(location.href)
  url.searchParams.set('panel', view === 'builder' ? 'builder' : 'workflows')
  history.replaceState({}, '', url)
  if (view === 'builder') openWorkflowBuilder()
}
function goChat(prompt = '') {
  if (prompt) localStorage.setItem('fi-chat-draft', prompt)
  appGoChat()
}
function useSkill(skill) {
  if (skill.id) localStorage.setItem('fi-chat-skill', skill.id)
  goChat(skill.prompt || '')
}
async function executeWorkflow(id) {
  busy.value = `workflow:${id}`
  try {
    const result = await runWorkflow(id)
    data.runs.unshift(result)
    flash(`「${result.title}」执行完成：${result.summary}`)
    return result
  } catch (error) { flash(error.message) }
  finally { busy.value = '' }
}
function closeWorkflowBuilder() {
  builderOpen.value = false
  builderWorkflow.value = null
  builderRunResult.value = null
}
function openWorkflowBuilder(workflow = null) {
  builderWorkflow.value = workflow
  builderRunResult.value = null
  builderOpen.value = true
  workflowView.value = 'builder'
}
async function saveWorkflowBuilder(payload, runAfter, markSaved) {
  busy.value = 'save'
  try {
    const saved = await saveCustomWorkflow(payload, builderWorkflow.value?.database_id || null)
    markSaved?.()
    builderWorkflow.value = saved
    await loadSection('workflows')
    flash(`工作流「${saved.name}」已保存`)
    if (runAfter) {
      builderRunResult.value = await executeWorkflow(saved.key) || null
    } else {
      closeWorkflowBuilder()
    }
  } catch (error) { flash(error.message) }
  finally { busy.value = '' }
}
async function deleteWorkflow(workflow) {
  if (!window.confirm(`删除工作流「${workflow.name}」？已有运行记录会保留。`)) return
  busy.value = `workflow-delete:${workflow.id}`
  try {
    await removeCustomWorkflow(workflow.database_id)
    await loadSection('workflows')
    flash('工作流已删除')
  } catch (error) { flash(error.message) }
  finally { busy.value = '' }
}
function resetAutomationForm() {
  automationId.value = null
  Object.assign(workflowForm, { name: '', workflow_id: 'daily_brief', interval_minutes: 60,
    description: '', execution_location: 'local', weekdays: [1, 2, 3, 4, 5], expires_at: '',
    output_mode: 'separate', direct_execution: false, agent_id: 0 })
}
async function saveAutomation() {
  if (!workflowForm.name.trim()) return flash('请填写自动化名称')
  if (!workflowForm.weekdays.length) return flash('请至少选择一个执行日')
  busy.value = 'automation'
  try {
    await saveAutomationRequest({ ...workflowForm, enabled: data.automations.find(item => item.id === automationId.value)?.enabled ?? true }, automationId.value)
    resetAutomationForm()
    automationEditorOpen.value = false
    await loadSection('automations')
    flash('自动化已保存。工具操作仍遵循逐次审批。')
  } catch (error) { flash(error.message) }
  finally { busy.value = '' }
}
function editAutomation(item) {
  automationId.value = item.id
  Object.assign(workflowForm, { name: item.name, workflow_id: item.workflow_id,
    interval_minutes: item.interval_minutes, description: item.description || '',
    execution_location: item.execution_location || 'local', weekdays: parsed(item.weekdays) || [1, 2, 3, 4, 5],
    expires_at: item.expires_at || '', output_mode: item.output_mode || 'separate',
    direct_execution: !!item.direct_execution, agent_id: item.agent_id || 0 })
  automationEditorOpen.value = true
}
function toggleWeekday(day) {
  workflowForm.weekdays = workflowForm.weekdays.includes(day)
    ? workflowForm.weekdays.filter(item => item !== day) : [...workflowForm.weekdays, day].sort()
}
async function actionAutomation(item, action) {
  busy.value = `automation:${item.id}`
  try {
    if (action === 'toggle') await toggleAutomation(item.id)
    else if (action === 'run') await runAutomation(item.id)
    else await removeAutomation(item.id)
    await loadSection('automations')
    if (action === 'run') {
      flash('自动化已执行完成')
      if (automationHistoryId.value === item.id) await showAutomationHistory(item.id)
    }
  } catch (error) { flash(error.message) }
  finally { busy.value = '' }
}
async function showAutomationHistory(id) {
  if (automationHistoryId.value === id) { automationHistoryId.value = null; return }
  automationHistoryId.value = id
  automationHistoryList.value = []
  automationHistoryBusy.value = true
  try { automationHistoryList.value = await automationHistory(id) }
  catch (error) { flash(error.message) }
  finally { automationHistoryBusy.value = false }
}
function automationResult(run) {
  return run.result?.data?.summary || run.result?.summary || (run.status === 'completed' ? '执行完成' : '执行失败')
}
function automationTitle(id) {
  return data.workflows.find(flow => flow.id === id)?.title || WORKFLOW_META[id]?.title || id
}
async function createKnowledge() {
  if (!knowledgeForm.title.trim() || !knowledgeForm.content.trim()) return flash('请填写文档标题和内容')
  busy.value = 'knowledge'
  try {
    await saveKnowledge(knowledgeForm)
    Object.assign(knowledgeForm, { title: '', content: '', source: '' })
    await loadSection('knowledge')
    flash('文档已保存，可在新对话中通过知识库工具检索。')
  } catch (error) { flash(error.message) }
  finally { busy.value = '' }
}
async function showKnowledge(doc) {
  busy.value = `knowledge:${doc.id}`
  try { knowledgeDetail.value = doc.kind === 'document' ? await knowledgeDocument(doc.id) : await knowledgeItem(doc.id) }
  catch (error) { flash(error.message) }
  finally { busy.value = '' }
}
async function showKnowledgeNode(node) {
  if (node.document) return showKnowledge(node.document)
  knowledgeDetail.value = { title: node.label, source: '文件夹', content: `此文件夹包含 ${node.children.length} 个分支。` }
}
function toggleKnowledgeNode(node) {
  if (!node.children.length) return showKnowledgeNode(node)
  const next = new Set(knowledgeExpanded.value)
  if (next.has(node.key)) next.delete(node.key)
  else next.add(node.key)
  knowledgeExpanded.value = next
}
async function pickKnowledgeDirectory() {
  try {
    const selected = await chooseWorkspace()
    if (!selected.path) return
    knowledgeSourceForm.path = selected.path
    if (!knowledgeSourceForm.name.trim()) {
      knowledgeSourceForm.name = selected.path.replace(/[\\/]+$/, '').split(/[\\/]/).pop() || '本地工作目录'
    }
  } catch (error) { flash(error.message) }
}
async function addKnowledgeSource() {
  if (!knowledgeSourceForm.name.trim()) return flash('请填写知识库名称')
  if (knowledgeSourceForm.kind !== 'ima' && !knowledgeSourceForm.path.trim()) {
    return flash(knowledgeSourceForm.kind === 'local' ? '请选择本地工作目录' : '请填写 Obsidian 库目录')
  }
  busy.value = 'knowledge-source'
  try {
    await connectKnowledgeSource(knowledgeSourceForm)
    Object.assign(knowledgeSourceForm, { kind: 'local', name: '', path: '' })
    await loadSection('knowledge')
    flash('知识库已连接，只读索引完成')
  } catch (error) { flash(error.message) }
  finally { busy.value = '' }
}
async function syncKnowledge(source) {
  busy.value = `knowledge-source:${source.id}`
  try { await syncKnowledgeSource(source.id); await loadSection('knowledge'); flash('知识库已同步') }
  catch (error) { flash(error.message) }
  finally { busy.value = '' }
}
async function deleteKnowledgeSource(source) {
  if (!window.confirm(`断开「${source.name}」？不会删除原应用中的文件。`)) return
  busy.value = `knowledge-source:${source.id}`
  try { await removeKnowledgeSource(source.id); await loadSection('knowledge') }
  catch (error) { flash(error.message) }
  finally { busy.value = '' }
}
async function deleteKnowledge(item) {
  if (item.confirm !== true) { item.confirm = true; return }
  busy.value = `knowledge:${item.id}`
  try { await removeKnowledge(item.id); await loadSection('knowledge') }
  catch (error) { flash(error.message) }
  finally { busy.value = '' }
}
function resetAgentForm() {
  agentId.value = null
  agentResult.value = null
  agentRunsList.value = []
  Object.assign(agentForm, { name: '', role: '', instructions: '', model: '', workflow_id: 'daily_brief',
    schedule: '', workspace_name: '', integration_key: '', accent: '#e98642', preset_key: '' })
}
function openEmployeeForm(employee = null) {
  if (employee) editAgent(employee)
  else resetAgentForm()
  employeeFormOpen.value = true
  employeeConsoleOpen.value = false
  nextTick(() => employeeNameInput.value?.focus())
}
function assignEmployee(employee) {
  agentId.value = employee.id
  agentPrompt.value = ''
  agentResult.value = null
  employeeConsoleOpen.value = true
  employeeFormOpen.value = false
  nextTick(() => employeePromptInput.value?.focus())
}
async function createAgent() {
  if (!agentForm.name.trim()) return flash('请填写智能体名称')
  busy.value = 'agent'
  try {
    const saved = await saveAgentProfile(agentForm, agentId.value)
    agentId.value = Array.isArray(saved) ? saved[0]?.id : saved.id
    resetAgentForm()
    employeeFormOpen.value = false
    await loadSection(section.value === 'employees' ? 'employees' : 'agents')
    flash('智能体档案已保存。')
  } catch (error) { flash(error.message) }
  finally { busy.value = '' }
}
function editAgent(item) {
  agentId.value = item.id
  Object.assign(agentForm, { name: item.name, role: item.role, instructions: item.instructions, model: item.model,
    workflow_id: item.workflow_id || 'daily_brief', schedule: item.schedule || '',
    workspace_name: item.workspace_name || '', integration_key: item.integration_key || '',
    accent: item.accent || '#e98642', preset_key: item.preset_key || '' })
  if (section.value === 'agents') loadSection('agents')
}
async function runAgent() {
  if (!agentId.value || !agentPrompt.value.trim()) return flash('请选择智能体并填写任务')
  busy.value = 'agent-run'
  agentResult.value = null
  try {
    agentResult.value = await runAgentProfile(agentId.value, agentPrompt.value)
    agentRunsList.value = await agentRuns(agentId.value)
    if (section.value === 'employees') await loadSection('employees')
    flash('智能体本次运行已结束。')
  } catch (error) { flash(error.message) }
  finally { busy.value = '' }
}
async function deleteAgent() {
  const item = (employeeData.value?.employees || data.agents).find(agent => agent.id === agentId.value)
  if (!item) return
  if (item.confirm !== true) { item.confirm = true; return }
  busy.value = 'agent-delete'
  try {
    await removeAgentProfile(item.id)
    agentId.value = null
    agentRunsList.value = []
    agentResult.value = null
    employeeFormOpen.value = false
    employeeConsoleOpen.value = false
    resetAgentForm()
    await loadSection(section.value === 'employees' ? 'employees' : 'agents')
  } catch (error) { flash(error.message) }
  finally { busy.value = '' }
}
async function showRun(run) {
  busy.value = `run:${run.id}`
  try {
    const rows = await agentRuns(run.agent_id)
    agentId.value = run.agent_id
    agentResult.value = rows.find(item => item.id === run.id)
    employeeConsoleOpen.value = true
  } finally { busy.value = '' }
}
async function copy(text) {
  try { await navigator.clipboard.writeText(String(text || '')); flash('已复制') }
  catch { flash('剪贴板不可用') }
}

onMounted(() => {
  const pendingPanel = sessionStorage.getItem('fi-workbench-panel')
  if (pendingPanel === 'builder') {
    section.value = 'workflows'
    workflowView.value = 'builder'
    builderOpen.value = true
    sessionStorage.removeItem('fi-workbench-panel')
  } else if (pendingPanel && SECTIONS.some(item => item.key === pendingPanel)) {
    section.value = pendingPanel
    sessionStorage.removeItem('fi-workbench-panel')
  }
  loadAgentPresets().then(rows => { employeePresets.value = rows }).catch(() => {})
  loadAll()
  document.addEventListener('fullscreenchange', onFullscreenChange)
  pollTimer = setInterval(() => {
    if (section.value === 'overview') refreshDashboard().catch(() => {})
    if (section.value === 'employees') loadSection('employees').catch(() => {})
  }, 10000)
})
onUnmounted(() => {
  clearInterval(pollTimer)
  clearTimeout(noticeTimer)
  document.removeEventListener('fullscreenchange', onFullscreenChange)
})
</script>

<template>
  <div class="wb" ref="wbRoot">
    <nav class="wb-tabs" aria-label="工作台模块">
      <button v-for="item in SECTIONS" :key="item.key" :class="{on:section===item.key}" @click="selectSection(item.key)"><span>{{ item.glyph }}</span>{{ item.label }}</button>
    </nav>
    <p v-if="notice" class="wb-notice" role="status">{{ notice }}</p>

    <section v-if="section==='overview' && overviewMode==='context'" class="wb-overview insight-overview">
      <div class="command-head">
        <div><p class="eyebrow"><i /> CONTEXT INTELLIGENCE</p><h2>上下文洞察</h2><p>{{ IS_DEMO ? '基于公开示例会话展示洞察结构；连接真实账号后，仅统计你的本机运行。' : '追踪每次思考、工具调用与模型反馈，数据仅来自本机真实运行。' }}</p></div>
        <div class="command-actions"><span v-if="IS_DEMO" class="demo-data-chip" title="来自公开示例会话，不代表真实模型调用">公开示例</span><small>更新于 {{ lastUpdated || '—' }}</small><button class="btn" @click="refreshDashboard().catch(error=>flash(error.message))">↻ 刷新</button></div>
      </div>
      <div class="overview-switch" role="tablist" aria-label="总览视图"><button :class="{on:overviewMode==='context'}" role="tab" :aria-selected="overviewMode==='context'" @click="overviewMode='context'">上下文洞察</button><button :class="{on:overviewMode==='messages'}" role="tab" :aria-selected="overviewMode==='messages'" @click="overviewMode='messages'">消息大屏</button></div>
      <form class="insight-filters" @submit.prevent="refreshDashboard().catch(error=>flash(error.message))">
        <label>时间范围<select v-model.number="insightFilters.days"><option :value="7">近 7 天</option><option :value="30">近 30 天</option><option :value="90">近 90 天</option></select></label>
        <label class="filter-search">搜索会话或消息<input v-model="insightFilters.q" maxlength="120" placeholder="输入关键词" /></label>
        <label>运行状态<select v-model="insightFilters.status"><option value="">全部状态</option><option value="completed">已完成</option><option value="failed">失败</option><option value="running">运行中</option></select></label>
        <label>Skill<select v-model="insightFilters.skill_id"><option value="">全部 Skill</option><option v-for="skill in insights?.skill_catalog || skillCatalogList" :key="skill.id" :value="skill.id">{{ skill.title }}</option></select></label>
        <button class="btn btn-brand" type="submit">应用筛选</button><button class="text-btn" type="button" @click="resetInsightFilters">重置</button>
      </form>
      <p v-if="!insights" class="empty panel">暂时无法读取运行洞察，请确认本地服务已启动后刷新。</p>
      <template v-else>
        <div class="insight-kpis">
          <article><span class="insight-icon">◫</span><div><span>会话</span><b>{{ numberOrDash(insights.stats.sessions) }}</b><small>筛选范围内</small></div><i class="kpi-tick" /></article>
          <article><span class="insight-icon">↗</span><div><span>智能体运行</span><b>{{ numberOrDash(insights.stats.runs) }}</b><small>成功率 {{ metricPercent(insights.stats.success_rate) }}</small></div><i class="kpi-tick" /></article>
          <article><span class="insight-icon">⌘</span><div><span>工具调用</span><b>{{ numberOrDash(insights.stats.tool_calls) }}</b><small>{{ insights.stats.llm_calls }} 次模型调用</small></div><i class="kpi-tick" /></article>
          <article><span class="insight-icon">⇥</span><div><span>输入 Token</span><b class="metric-value">{{ tokenOrNotice(insights.stats.input_tokens) }}</b><small>模型实际 usage</small></div></article>
          <article><span class="insight-icon">⇤</span><div><span>输出 Token</span><b class="metric-value">{{ tokenOrNotice(insights.stats.output_tokens, 'output_tokens') }}</b><small>缓存读取 {{ tokenOrNotice(insights.stats.cached_input_tokens, 'cached_input_tokens') }}</small></div></article>
          <article><span class="insight-icon">◷</span><div><span>首字延迟</span><b class="metric-value">{{ insights.stats.avg_ttft_ms == null ? '—' : insights.stats.avg_ttft_ms + ' ms' }}</b><small>缓存命中 {{ metricPercent(insights.stats.cache_hit_rate) }}</small></div></article>
        </div>
        <div class="insight-grid">
          <section class="panel insight-trend">
            <header><div><p class="eyebrow">ACTIVITY & USAGE</p><h3>运行与 Token 趋势</h3></div><div class="chart-legend"><span><i class="legend complete" />运行</span><span v-if="insights.stats.usage_reported"><i class="legend token" />Token</span></div></header>
            <div class="trend-summary"><span><b>{{ trendBars().reduce((sum, day) => sum + day.runs, 0) }}</b> 次运行</span><span><b>{{ trendBars().filter(day => day.runs).length }}</b> 个活跃日</span><span v-if="insights.stats.usage_reported"><b>{{ numberOrDash(Number(insights.stats.input_tokens || 0) + Number(insights.stats.output_tokens || 0)) }}</b> Token</span></div>
            <div class="insight-trend-chart">
              <div class="trend-grid-lines"><i /><i /><i /></div>
              <div v-for="day in trendBars()" :key="day.date" class="insight-trend-column" :title="`${day.label}：${day.runs} 次运行，${day.input_tokens + day.output_tokens} Token`">
                <div class="insight-run-bar" :style="{height:Math.max(day.runs ? 4 : 0,day.runs / maxInsight(trendBars(),'runs') * 100) + '%'}"><span :style="{height:(day.runs ? day.completed / day.runs * 100 : 0) + '%'}" /><i :style="{height:(day.runs ? day.failed / day.runs * 100 : 0) + '%'}" /></div>
                <b>{{ day.runs }}</b><small>{{ day.label }}</small>
              </div>
              <svg v-if="insightTrendPoints('input_tokens')" class="token-line" viewBox="0 0 100 100" preserveAspectRatio="none" aria-label="输入 Token 趋势"><polyline :points="insightTrendPoints('input_tokens')" /></svg>
            </div>
            <p class="insight-note">运行数来自本机记录；Token 仅在模型上报时绘制，其余时间不做估算。</p>
          </section>
          <aside class="panel run-health">
            <header><div><p class="eyebrow">RUN HEALTH</p><h3>运行状态</h3></div><small>{{ insightFilters.days }} 天</small></header>
            <div class="run-health-body">
              <div class="outcome-ring" :style="{background:insightOutcome.background}" role="img" :aria-label="`共 ${insightOutcome.total} 次运行`"><span><b>{{ insightOutcome.total }}</b><small>总运行</small></span></div>
              <ul><li v-for="item in insightOutcome.segments" :key="item.key"><i :style="{background:item.color}" /><span>{{ item.label }}</span><b>{{ item.value }}</b></li></ul>
            </div>
            <dl><div><dt>模型平均耗时</dt><dd>{{ insights.stats.avg_model_ms == null ? '—' : insights.stats.avg_model_ms + ' ms' }}</dd></div><div><dt>输入 / 输出 Token</dt><dd>{{ tokenOrNotice(insights.stats.input_tokens) }} / {{ tokenOrNotice(insights.stats.output_tokens, 'output_tokens') }}</dd></div><div><dt>缓存读取 Token</dt><dd>{{ tokenOrNotice(insights.stats.cached_input_tokens, 'cached_input_tokens') }}</dd></div></dl>
          </aside>
          <section class="panel heat-panel">
            <header><div><p class="eyebrow">ACTIVE HOURS</p><h3>活跃时段</h3></div><div class="heat-actions"><small>高峰 {{ peakHour.count ? String(peakHour.hour).padStart(2,'0') + ':00' : '暂无记录' }} · 本机时间</small><button class="btn heat-play" @click="openArcade()">▷ 玩一局</button></div></header>
            <div class="heatmap-scroll"><div class="heatmap" role="group" aria-label="每日二十四小时智能体运行活跃热力图，点击格子可玩小游戏"><span class="heat-label" /><span v-for="hour in 24" :key="hour" class="heat-label">{{ String(hour - 1).padStart(2,'0') }}</span><template v-for="day in insights.heatmap" :key="day.date"><b class="heat-label">{{ day.date.slice(5) }}</b><button v-for="(count,hour) in day.hours" :key="hour" type="button" tabindex="-1" class="heat-cell" :class="'level-'+heatLevel(count)" :title="`${day.date} ${hour}:00 · ${count} 次运行 · 点击玩一局`" :aria-label="`${day.date} ${hour} 时，${count} 次运行，点击玩一局`" @click="openArcade('',{date:day.date,hour,count})" /></template></div></div>
            <footer><div class="heat-legend"><span>少</span><i v-for="level in 5" :key="level" :class="'level-'+String(level - 1)" /><span>多</span></div><div class="heat-arcade"><p><b>给大脑一点留白</b><small>点击活跃格，或选一款小游戏</small></p><div class="heat-arcade-games"><button v-for="game in arcadeGames" :key="game.id" :title="game.hint" @click="openArcade(game.id)"><span>{{ game.glyph }}</span>{{ game.name }}<i>↗</i></button></div></div></footer>
          </section>
          <section class="panel usage-ranking">
            <header><div><p class="eyebrow">CAPABILITIES</p><h3>工具使用排行</h3></div><span class="panel-total">{{ insightToolTotal }} 次</span></header>
            <div v-if="!insights.tools.length" class="chart-empty"><span>⌘</span><b>还没有工具调用</b><small>运行带工具的任务后，这里会显示能力分布。</small></div>
            <div v-else class="rank-chart"><button v-for="(tool,index) in insights.tools.slice(0,6)" :key="tool.name" class="rank-row" :title="`${tool.name}：${tool.count} 次，占 ${Math.round(tool.count / insightToolTotal * 100)}%`"><em class="rank-index">{{ String(index + 1).padStart(2,'0') }}</em><span class="rank-main"><span><b>{{ tool.name }}</b><em>{{ Math.round(tool.count / insightToolTotal * 100) }}%</em></span><i><em :style="{width:tool.count / maxInsight(insights.tools,'count') * 100 + '%'}" /></i></span><strong>{{ tool.count }}</strong></button></div>
          </section>
          <section class="panel skill-ranking">
            <header><div><p class="eyebrow">SKILL ROUTING</p><h3>Skill 使用</h3></div><span class="panel-total">{{ insightSkillTotal }} 次</span></header>
            <div v-if="!insightsSkillCount" class="chart-empty"><span>✦</span><b>暂无 Skill 路由</b><small>在新对话中选择 Skill 后会在这里形成分布。</small></div>
            <div v-else class="skill-bars"><button v-for="skill in insights.skills" :key="skill.id" class="skill-bar-item" @click="insightFilters.skill_id=skill.id;refreshDashboard().catch(error=>flash(error.message))" :title="`${skill.title}：${skill.count} 次`"><span class="skill-bar-track"><i :style="{height:Math.max(6,skill.count / maxInsight(insights.skills,'count') * 100) + '%'}"><em>{{ skill.count }}</em></i></span><b>{{ skill.title }}</b></button></div>
            <p v-if="insightsSkillCount" class="insight-note">点击 Skill 可筛选对应会话与运行。</p>
          </section>
          <section class="panel hour-profile">
            <header><div><p class="eyebrow">DAILY RHYTHM</p><h3>24 小时节奏</h3></div><span class="panel-total">{{ peakHour.count ? String(peakHour.hour).padStart(2,'0') + '—' + String(Number(peakHour.hour) + 1).padStart(2,'0') + ' 时' : '暂无' }}</span></header>
            <div class="hour-bars" role="img" :aria-label="`全天运行分布，高峰为 ${peakHour.hour} 时，共 ${peakHour.count} 次`"><i v-for="item in insightHours" :key="item.hour" :style="{height:Math.max(3,item.height)+'%'}" :class="{peak:item.hour===peakHour.hour && item.count>0}" :title="`${String(item.hour).padStart(2,'0')}:00 · ${item.count} 次`" /></div>
            <div class="hour-axis"><span>00</span><span>06</span><span>12</span><span>18</span><span>24</span></div>
            <p class="hour-caption"><span>最高峰</span><b>{{ peakHour.count }} 次</b><small>{{ peakHour.count ? `集中在 ${String(peakHour.hour).padStart(2,'0')}:00 前后` : '开始一次对话后生成节奏图' }}</small></p>
          </section>
          <section class="panel insight-sessions">
            <header><div><p class="eyebrow">CONVERSATIONS</p><h3>会话活动</h3></div><small>{{ insights.sessions.length }} 个会话</small></header>
            <div v-if="!insights.sessions.length" class="empty">没有符合筛选条件的会话。</div>
            <div v-else class="session-grid"><button v-for="session in insights.sessions" :key="session.id" class="insight-session" @click="openSession(session.id)"><span class="session-state" :class="session.status" /><span class="session-copy"><b>{{ session.title }}</b><small>{{ session.preview || '暂无消息预览' }}</small><em>{{ session.model || '规则模式' }} · {{ skillTitle(session.skill_id) }}</em></span><span class="session-count"><b>{{ session.runs }}</b><small>次运行</small></span><time>{{ session.updated_at?.slice(5,16) }}</time><i>›</i></button></div>
          </section>
        </div>
        <section class="panel latest-turn"><header><div><p class="eyebrow">LATEST TRACE</p><h3>最近一次运行</h3></div><button v-if="insights.latest" @click="showTurn(insights.latest.request_id)">查看完整链路 →</button></header><div v-if="insights.latest" class="latest-turn-body"><span class="run-dot" :class="insights.latest.status" /><div><b>{{ insights.latest.session_title || insights.latest.session_id }}</b><p>{{ insights.latest.error || `${insights.latest.rounds} 轮思考 · ${insights.latest.tool_calls} 次工具调用` }}</p></div><time>{{ insights.latest.created_at }}</time><span class="tag">{{ turnStatus(insights.latest.status) }}</span></div><p v-else class="empty">发送一条新对话后，这里会显示真实运行链路。</p></section>
      </template>
    </section>

    <section v-else-if="section==='overview' && overviewMode==='messages' && dashboard" class="wb-overview">
      <div class="overview-switch" role="tablist" aria-label="总览视图"><button :class="{on:overviewMode==='context'}" role="tab" :aria-selected="overviewMode==='context'" @click="overviewMode='context'">上下文洞察</button><button :class="{on:overviewMode==='messages'}" role="tab" :aria-selected="overviewMode==='messages'" @click="overviewMode='messages'">消息大屏</button></div>
      <div class="command-head">
        <div><p class="eyebrow"><i /> MESSAGE COMMAND CENTER</p><h2>消息可视化大屏</h2><p>仅汇总你手动订阅的会话；点击消息可回到对应平台查看。</p></div>
        <div class="command-actions"><small>更新于 {{ lastUpdated || '—' }}</small><button class="btn" @click="loadAll">↻ 刷新</button><button class="btn btn-brand" @click="toggleFullscreen">{{ fullscreen ? '退出全屏' : '全屏查看' }}</button></div>
      </div>
      <div class="message-kpi-grid">
        <article><span>今日消息</span><b>{{ dashboard.message_stats.today }}</b><small>已订阅会话</small><i class="kpi-spark a" /></article>
        <article><span>近 7 日消息</span><b>{{ dashboard.message_stats.week }}</b><small>持续聚合</small><i class="kpi-spark b" /></article>
        <article><span>近 7 日重点</span><b>{{ dashboard.message_stats.important }}</b><small>重要标记与分类</small><i class="kpi-spark c" /></article>
        <article><span>活跃会话</span><b>{{ dashboard.message_stats.conversations }}</b><small>{{ dashboard.message_stats.subscriptions }} 个订阅</small><i class="kpi-spark d" /></article>
      </div>
      <div class="command-grid">
        <section class="panel volume-panel">
          <header><div><p class="eyebrow">MESSAGE VOLUME</p><h3>近 7 日消息趋势</h3></div><div class="chart-legend"><span v-for="(source,index) in messageSources" :key="source.key"><i :style="{background:channelColor(index)}" />{{ source.name || source.key }}</span></div></header>
          <div class="volume-chart" role="img" aria-label="近七日已订阅消息渠道堆叠趋势">
            <div class="volume-grid"><i /><i /><i /><i /></div>
            <div v-for="day in dashboard.message_trend" :key="day.date" class="volume-column" :title="`${day.date}：${day.total} 条消息`">
              <div class="volume-bar" :style="{height:messageBarHeight(day)}"><span v-for="(source,index) in messageSources" v-show="day.channels[source.key]" :key="source.key" :style="{height:messageSegmentHeight(day,source),background:channelColor(index)}" /></div>
              <b>{{ day.total }}</b><small>{{ day.date }}</small>
            </div>
          </div>
        </section>
        <section class="panel source-panel">
          <header><div><p class="eyebrow">CHANNEL SHARE</p><h3>渠道消息占比</h3></div><small>近 7 日</small></header>
          <div class="source-content"><div class="donut" :style="{background:donutBackground()}"><span><b>{{ sourceTotal() }}</b>消息</span></div><ul><li v-for="(item,index) in messageSources" :key="item.key"><i :style="{background:channelColor(index)}" /><span>{{ item.name || item.key }}</span><b>{{ sourcePercent(item) }}%</b></li></ul></div>
        </section>
        <section class="panel feed-panel">
          <header><div><p class="eyebrow">LIVE SIGNALS</p><h3>近期消息流</h3></div><button @click="appGoTab('messages')">全部消息 →</button></header>
          <div class="message-feed">
            <button v-for="message in dashboard.recent_messages" :key="message.id" class="message-signal" @click="openSource(message)">
              <img v-if="message.sender_avatar" :src="message.sender_avatar" :alt="senderDisplayName(message)" />
              <span v-else class="signal-avatar">{{ senderInitial(message) }}</span>
              <span class="signal-copy"><span class="signal-meta"><em>{{ message.channel_name || message.channel_key }}</em><b>{{ senderDisplayName(message) }}</b><time>{{ formatTimestamp(message.ts) }}</time></span><p>{{ short(message.text, 82) }}</p><small>{{ message.conv_title || '已订阅会话' }}</small></span>
              <i v-if="message.star || message.grp==='important'" class="signal-star">★</i>
            </button>
            <p v-if="!dashboard.recent_messages.length" class="empty">近 30 天暂无已订阅消息。</p>
          </div>
        </section>
        <aside class="panel task-pulse">
          <header><div><p class="eyebrow">TASK PULSE</p><h3>任务脉搏</h3></div><button @click="appGoTab('tasks')">事项与任务 →</button></header>
          <div class="pulse-grid"><article><span>待处理</span><b>{{ dashboard.stats.pending + dashboard.stats.review }}</b></article><article><span>运行中</span><b>{{ dashboard.stats.running }}</b></article><article><span>今日完成</span><b>{{ dashboard.stats.completed_today }}</b></article><article><span>异常</span><b>{{ dashboard.stats.failed }}</b></article></div>
          <div class="pulse-list"><button v-for="task in dashboard.recent_tasks" :key="task.id" @click="appGoTab('tasks')"><i :class="'dot '+task.status" /><span><b>{{ task.title }}</b><small>{{ STATUS[task.status] || task.status }}</small></span><em>›</em></button><p v-if="!dashboard.recent_tasks.length" class="empty">暂无协作任务。</p></div>
        </aside>
      </div>
      <div class="command-grid command-bottom">
        <section class="panel upcoming"><header><div><p class="eyebrow">UP NEXT</p><h3>接下来</h3></div><button @click="appGoTab('calendar')">查看日程 →</button></header><div v-if="!dashboard.upcoming.length" class="empty">暂无近期日程。</div><article v-for="event in dashboard.upcoming" :key="event.id"><time>{{ event.start_at?.slice(5,16) }}</time><b>{{ event.title }}</b><span>{{ event.status==='pending'?'待确认':'已确认' }}</span></article></section>
        <section class="panel"><header><div><p class="eyebrow">RECENT RUNS</p><h3>最近运行</h3></div><button @click="selectSection('workflows')">工作流 →</button></header><div v-if="!dashboard.recent_runs.length" class="empty">运行一次工作流后，记录会出现在这里。</div><button v-for="run in dashboard.recent_runs" :key="run.id" class="recent-task" @click="selectSection('workflows')"><span class="run-glyph">⇄</span><span><b>{{ run.result?.title || run.workflow_id }}</b><small>{{ run.created_at }} · {{ run.status === 'completed' ? '已完成' : run.status }}</small></span><i>›</i></button></section>
      </div>
    </section>

    <section v-else-if="section==='workflows'" class="module workflow-module">
      <div class="module-head"><div><p class="eyebrow">WORKFLOW CENTER</p><h2>工作流</h2></div><button class="btn" @click="loadSection('workflows')">↻ 刷新</button></div>
      <div class="workflow-tabs" role="tablist" aria-label="工作流视图">
        <button :class="{ on: workflowView==='workflows' }" role="tab" :aria-selected="workflowView==='workflows'" @click="selectWorkflowView('workflows')"><span>⇄</span>工作流</button>
        <button :class="{ on: workflowView==='builder' }" role="tab" :aria-selected="workflowView==='builder'" @click="selectWorkflowView('builder')"><span>⬡</span>搭建</button>
      </div>
      <template v-if="workflowView==='workflows'">
        <div class="flow-grid"><article v-for="flow in data.workflows.filter(item => !item.custom)" :key="flow.id" class="flow-card"><span class="flow-glyph">{{ WORKFLOW_META[flow.id]?.glyph || '⇄' }}</span><span class="tag">{{ flow.tag }}</span><h3>{{ flow.title }}</h3><p>{{ flow.desc }}</p><button class="btn btn-brand" :disabled="!!busy" @click="executeWorkflow(flow.id)">{{ busy===`workflow:${flow.id}`?'执行中…':'立即运行' }}</button></article></div>
        <section class="panel"><header><div><p class="eyebrow">RUN HISTORY</p><h2>运行记录</h2></div><small>{{ data.runs.length }} 条</small></header><article v-for="run in data.runs" :key="run.id" class="run-row"><div><b>{{ run.result?.title || run.workflow_id }}</b><p>{{ run.result?.summary || '运行记录' }}</p></div><time>{{ run.created_at }}</time><details v-if="run.result"><summary>查看步骤</summary><ol><li v-for="step in run.result.steps || []" :key="step.name"><b>{{ step.name }}</b><span>{{ step.detail }}</span></li></ol></details></article><p v-if="!data.runs.length" class="empty">暂无运行记录。</p></section>
      </template>
      <template v-else>
        <WorkflowBuilder v-if="builderOpen" ref="builderComponent" embedded :workflow="builderWorkflow" :templates="workflowTemplatesList" :busy="busy" :run-result="builderRunResult" @close="closeWorkflowBuilder" @save="saveWorkflowBuilder" />
        <template v-else>
          <div class="module-head builder-heading"><div><p class="eyebrow">BUILD WITH NODES</p><h3>搭建新工作流</h3><p>把消息、知识、日程与草稿节点连接成可复用流程。</p></div><button class="btn btn-brand" @click="openWorkflowBuilder()">＋ 新建工作流</button></div>
          <div class="builder-templates"><button v-for="template in workflowTemplatesList" :key="template.key" @click="openWorkflowBuilder(template)"><span>⬡</span><div><b>{{ template.name }}</b><p>{{ template.description }}</p></div><em>使用模板 →</em></button></div>
          <div class="module-head compact"><div><h3>我的工作流</h3><p>节点定义与运行结果均保存在本机。</p></div></div>
          <div class="flow-grid"><article v-for="flow in data.workflows.filter(item=>item.custom)" :key="flow.id" class="flow-card custom-flow"><span class="flow-glyph">⬡</span><span class="tag">{{ flow.nodes.length }} 个节点</span><h3>{{ flow.name }}</h3><p>{{ flow.description || '自定义工作流' }}</p><div class="flow-preview"><i v-for="node in flow.nodes" :key="node.id">{{ node.title }}</i><span>→</span></div><footer><button class="btn btn-brand" :disabled="!!busy" @click="executeWorkflow(flow.key)">立即运行</button><button class="btn" @click="openWorkflowBuilder(flow)">编辑</button><button class="text-btn danger" @click="deleteWorkflow(flow)">删除</button></footer></article></div>
          <p v-if="!data.workflows.some(item=>item.custom)" class="empty panel">还没有自定义工作流。从空白画布或上方模板开始。</p>
        </template>
      </template>
    </section>

    <section v-else-if="section==='automations'" class="module">
      <div class="module-head"><div><p class="eyebrow">SCHEDULED WORKFLOWS</p><h2>自动化</h2><p>描述目标、安排节奏并绑定员工；云端运行暂未开放，外发始终只起草。</p></div><button class="btn btn-brand" @click="resetAutomationForm();automationEditorOpen=true">＋ 新建自动化</button></div>
      <div class="automation-layout">
        <div class="automation-list">
          <article v-for="item in data.automations" :key="item.id" class="panel automation-card">
            <span class="auto-icon" :class="{off:!item.enabled}">◷</span>
            <div class="automation-main">
              <h3>{{ item.name }}</h3>
              <p>{{ automationTitle(item.workflow_id) }} · 每 {{ item.interval_minutes }} 分钟 · 周{{ weekdayLabel(item.weekdays) }}</p>
              <p v-if="item.description" class="automation-description">{{ short(item.description, 80) }}</p>
              <small>下次：{{ item.next_run_at || '已到期或暂停' }} · 上次：{{ item.last_run_at || '尚未运行' }}<em v-if="item.last_error">{{ item.last_error }}</em></small>
            </div>
            <div class="automation-actions">
              <button class="btn btn-brand" :disabled="!!busy" @click="actionAutomation(item,'run')">{{ busy===`automation:${item.id}` ? '执行中…' : '立即运行' }}</button>
              <button class="btn" :disabled="!!busy" @click="actionAutomation(item,'toggle')">{{ item.enabled?'暂停':'启用' }}</button>
              <button class="text-btn" @click="editAutomation(item)">编辑</button>
              <button class="text-btn" @click="showAutomationHistory(item.id)">{{ automationHistoryId===item.id?'收起记录':'运行记录' }}</button>
              <button class="text-btn danger" @click="actionAutomation(item,'delete')">删除</button>
            </div>
            <div v-if="automationHistoryId===item.id" class="automation-history">
              <p v-if="automationHistoryBusy" class="muted">正在读取运行记录…</p>
              <template v-else-if="automationHistoryList.length">
                <div v-for="run in automationHistoryList" :key="run.id" class="automation-run">
                  <span class="run-dot" :class="run.status" />
                  <div><b>{{ automationResult(run) }}</b><small>{{ run.created_at }} · {{ runStatusLabel(run.status) }}</small></div>
                </div>
              </template>
              <p v-else class="muted">暂无运行记录，点击“立即运行”开始。</p>
            </div>
          </article>
          <p v-if="!data.automations.length" class="empty panel">暂无自动化。新建后由本地服务按周期执行。</p>
        </div>
        <form v-if="automationEditorOpen" class="panel automation-editor" @submit.prevent="saveAutomation">
          <header><div><p class="eyebrow">AUTOMATION EDITOR</p><h3>{{ automationId ? '编辑自动化' : '新建自动化' }}</h3></div><button type="button" class="text-btn" @click="automationEditorOpen=false">取消</button></header>
          <label>名称<input v-model="workflowForm.name" maxlength="80" placeholder="例如：每天早晨重点简报" required /></label>
          <label>工作流<select v-model="workflowForm.workflow_id"><option v-for="flow in data.workflows" :key="flow.id" :value="flow.id">{{ flow.title }}{{ flow.custom?' · 自定义':'' }}</option></select></label>
          <label>工作流描述<textarea v-model="workflowForm.description" rows="4" maxlength="2000" placeholder="用自然语言说明目标、范围与输出要求…" /></label>
          <fieldset><legend>执行位置</legend><label class="choice"><input v-model="workflowForm.execution_location" type="radio" value="local" />本地运行 <small>在本机执行</small></label><label class="choice"><input v-model="workflowForm.execution_location" type="radio" value="cloud" disabled />云端运行 <small>暂未开放</small></label></fieldset>
          <fieldset><legend>计划时间</legend><label>执行间隔（分钟）<input v-model.number="workflowForm.interval_minutes" type="number" min="5" max="10080" /></label><div class="weekday-picker"><button v-for="day in WEEKDAYS" :key="day.value" type="button" :class="{on:workflowForm.weekdays.includes(day.value)}" @click="toggleWeekday(day.value)">周{{ day.label }}</button></div><label>到期日期（可选）<input v-model="workflowForm.expires_at" type="date" /></label></fieldset>
          <fieldset><legend>任务输出</legend><label class="choice"><input v-model="workflowForm.output_mode" type="radio" value="separate" />独立任务输出</label><label class="choice"><input v-model="workflowForm.output_mode" type="radio" value="merged" />合并任务输出 <small>写入 automation-{{ automationId || '新任务' }} 会话</small></label></fieldset>
          <fieldset><legend>执行授权</legend><label class="choice"><input v-model="workflowForm.direct_execution" type="checkbox" />触发后允许绑定员工继续执行 <small>工具操作仍逐次审批，不绕过权限</small></label><select v-model.number="workflowForm.agent_id"><option :value="0">不绑定员工</option><option v-for="employee in employeeData?.employees || []" :key="employee.id" :value="employee.id">{{ employee.name }}</option></select></fieldset>
          <footer><button class="btn btn-brand" :disabled="!!busy">{{ busy==='automation'?'保存中…':'保存' }}</button><button type="button" class="btn" @click="automationEditorOpen=false">取消</button></footer>
        </form>
      </div>
    </section>

    <section v-else-if="section==='skills'" class="module"><div class="module-head"><div><p class="eyebrow">REUSABLE METHODS</p><h2>Skills</h2><p>把成熟的做法带给新对话；每轮只注入当前技能指令和所需工具。</p></div><button class="btn" @click="loadSection('skills')">↻ 刷新</button></div><div v-if="loading" class="panel empty"><i class="spinner" />正在加载 Skills…</div><div v-else class="skill-grid"><button v-for="skill in skillCatalogList" :key="skill.id" @click="useSkill(skill)"><span>{{ skill.glyph }}</span><span class="tag">{{ skill.category }}</span><b>{{ skill.title }}</b><p>{{ skill.desc }}</p><i>在新对话中使用 →</i></button></div><p v-if="!loading && !skillCatalogList.length" class="empty panel">暂无可用 Skills。</p></section>

    <section v-else-if="section==='knowledge'" class="module">
      <div class="module-head"><div><p class="eyebrow">KNOWLEDGE GRAPH</p><h2>知识库</h2><p>直接连接本地工作目录、Obsidian 库与 Ima；只读索引，不修改原文件。</p></div><button class="btn" @click="loadSection('knowledge')">↻ 刷新</button></div>
      <div class="knowledge-source-grid">
        <form class="panel knowledge-connect" @submit.prevent="addKnowledgeSource"><h3>连接知识库</h3><select v-model="knowledgeSourceForm.kind"><option value="local">本地工作目录</option><option value="obsidian">Obsidian 本地库</option><option value="ima">Ima 官方 OpenAPI</option></select><input v-model="knowledgeSourceForm.name" maxlength="120" placeholder="知识库名称" required /><div v-if="knowledgeSourceForm.kind!=='ima'" class="knowledge-path-row"><input v-model="knowledgeSourceForm.path" maxlength="1000" :placeholder="knowledgeSourceForm.kind==='local'?'本地工作目录绝对路径':'Obsidian 库目录绝对路径'" /><button type="button" class="btn" @click="pickKnowledgeDirectory">选择目录</button></div><p v-else>在 FocusIn 服务环境中配置 IMA_OPENAPI_CLIENTID 与 IMA_OPENAPI_APIKEY，不读取浏览器 Cookie。</p><button class="btn btn-brand" :disabled="!!busy">连接并同步</button></form>
        <article v-for="source in knowledgeSources" :key="source.id" class="panel knowledge-source"><span>{{ source.kind==='local'?'▱':source.kind==='obsidian'?'◈':'ima' }}</span><div><h3>{{ source.name }}</h3><p>{{ source.kind!=='ima' ? source.path : source.configured ? '官方 API 凭据已配置' : '等待配置官方 API 凭据' }}</p><small v-if="source.last_error" class="source-error">{{ source.last_error }}</small><small v-else>上次同步：{{ source.last_synced_at || '尚未同步' }}</small></div><button class="btn" :disabled="!!busy" @click="syncKnowledge(source)">同步</button><button class="text-btn danger" @click="deleteKnowledgeSource(source)">断开</button></article>
      </div>
      <div class="knowledge-layout">
        <div class="knowledge-main">
          <details class="panel knowledge-import"><summary>＋ 新建本地知识文档</summary><form class="knowledge-form" @submit.prevent="createKnowledge"><input v-model="knowledgeForm.title" maxlength="160" placeholder="文档标题" /><input v-model="knowledgeForm.source" maxlength="500" placeholder="来源（可选）" /><textarea v-model="knowledgeForm.content" rows="6" maxlength="200000" placeholder="粘贴文档正文或资料内容…" /><button class="btn btn-brand" :disabled="!!busy">保存文档</button></form></details>
          <div class="knowledge-tools"><input v-model="knowledgeQuery" placeholder="搜索知识树标题或正文…" @keydown.enter.prevent="loadSection('knowledge')" /><button class="btn" @click="loadSection('knowledge')">搜索</button></div>
          <section class="panel knowledge-graph"><header><div><p class="eyebrow">CONNECTED NOTES</p><h3>知识图谱</h3></div><small>{{ knowledgeRows.length }} 个可见节点</small></header><div v-for="source in knowledgeTree" :key="source.source.id" class="graph-source"><b><span>{{ source.source.kind==='local'?'▱':source.source.kind==='obsidian'?'◈':'ima' }}</span>{{ source.source.name }}</b><div v-for="node in knowledgeRows.filter(row=>row.key.startsWith(source.source.id+':'))" :key="node.key" class="graph-node" :class="'depth-'+Math.min(node.depth,4)" :style="{'--node-accent':node.document?.source_name ? 'var(--brand)' : 'var(--text-3)'}"><button @click="toggleKnowledgeNode(node)"><i>{{ node.children.length ? knowledgeExpanded.has(node.key)?'−':'+' : '·' }}</i><span>{{ node.kind==='folder'?'▤':'▢' }}</span><b>{{ node.label }}</b></button></div><p v-if="!source.nodes.length" class="empty">暂无匹配内容。</p></div><p v-if="!knowledgeTree.length" class="empty">连接本地工作目录、Obsidian 或 Ima 后，知识树会出现在这里。</p></section>
          <details v-if="data.knowledge.length" class="panel local-documents"><summary>本地文档列表 · {{ data.knowledge.length }}</summary><article v-for="doc in data.knowledge" :key="doc.id" class="doc-card"><button class="doc-open" @click="showKnowledge(doc)"><h3>{{ doc.title }}</h3><p>{{ doc.excerpt }}</p><small>{{ doc.source || '本地知识库' }} · {{ doc.created_at }}</small></button><button class="text-btn danger" @click="deleteKnowledge(doc)">{{ doc.confirm?'再次确认删除':'删除' }}</button></article></details>
        </div>
        <aside v-if="knowledgeDetail" class="panel knowledge-detail"><header><h3>{{ knowledgeDetail.title }}</h3><button @click="knowledgeDetail=null">×</button></header><p>{{ knowledgeDetail.source_name || knowledgeDetail.source }}</p><p v-if="knowledgeDetail.path" class="detail-path">{{ knowledgeDetail.path }}</p><pre>{{ knowledgeDetail.content || knowledgeDetail.excerpt || '该 Ima 条目仅同步标题或搜索高亮；完整原文请前往 Ima 查看。' }}</pre><small>本地工作目录与 Obsidian 原文件只读、不被修改；Ima 只读同步知识库结构，搜索高亮不等同完整正文。</small></aside>
      </div>
    </section>

    <section v-else-if="section==='assets'" class="module"><div class="module-head"><div><p class="eyebrow">YOUR OUTPUTS</p><h2>资产中心</h2><p>集中查看对话附件与只起草、不发送的草稿。</p></div></div><div class="asset-grid"><section class="panel"><header><h3>对话附件 <span>{{ data.assets.length }}</span></h3></header><div class="asset-list"><article v-for="file in data.assets" :key="file.id"><span class="file-icon">{{ file.kind==='folder'?'▤':'▢' }}</span><div><b>{{ file.relative_path }}</b><small>{{ fileSize(file.size) }} · {{ file.created_at }}</small></div><a v-if="!file.demo" :href="`/api/assets/attachments/${file.id}/download`" target="_blank" rel="noopener">下载 ↗</a><small v-else>仅文件名 · 不提供下载</small></article><p v-if="!data.assets.length" class="empty">上传文件后，会集中显示在这里。</p></div></section><section class="panel"><header><h3>草稿箱 <span>{{ data.drafts.length }}</span></h3></header><div class="asset-list"><article v-for="draft in data.drafts" :key="draft.id" class="draft-card"><b>{{ draft.title }}</b><p>{{ draft.content }}</p><footer><small>{{ draft.created_at }}</small><button class="text-btn" @click="copy(draft.content)">复制</button></footer></article><p v-if="!data.drafts.length" class="empty">让小聚起草内容后，会自动保存到这里。</p></div></section></div></section>

    <section v-else-if="section==='extensions'" class="module">
      <div class="module-head"><div><p class="eyebrow">EXTENSION APPS</p><h2>扩展应用</h2><p>把工作流、Skill 与网页工具放在同一入口；自定义网页入口仅保存到本机。</p></div><button class="btn btn-brand" @click="extensionFormOpen=!extensionFormOpen">＋ 添加网页应用</button></div>
      <form v-if="extensionFormOpen" class="panel inline-form extension-form" @submit.prevent="addExtension"><label class="grow">应用名称<input v-model="extensionForm.name" maxlength="60" placeholder="例如：团队文档" /></label><label class="grow">HTTPS 地址<input v-model="extensionForm.url" maxlength="500" placeholder="https://example.com" /></label><button class="btn btn-brand">保存入口</button><button type="button" class="btn" @click="extensionFormOpen=false">取消</button></form>
      <div class="extension-toolbar"><input v-model="extensionQuery" placeholder="搜索应用、能力或说明…" /><span>{{ extensionItems.length }} 个应用</span></div>
      <div class="extension-section-title"><b>内置能力</b><small>沿用聚光的权限、审批与审计边界</small></div>
      <div class="extension-grid"><button v-for="item in extensionItems.filter(item=>!item.custom&&!item.external)" :key="item.id" class="extension-card" @click="launchExtension(item)"><span class="extension-icon">{{ item.glyph }}</span><i>{{ item.tag }}</i><h3>{{ item.title }}</h3><p>{{ item.desc }}</p><footer><b>打开应用</b><em>↗</em></footer></button></div>
      <div class="extension-section-title"><b>外部智能体与应用</b><small>依据 Magpie 的实际连接方式；不复用网页登录态</small></div>
      <div class="extension-grid"><article v-for="item in extensionItems.filter(item=>item.external)" :key="item.key" class="extension-card external-app"><span class="extension-icon official-app-icon"><img v-if="item.icon_url" :src="item.icon_url" :alt="`${item.name} 官方图标`" /><span v-else>{{ item.glyph }}</span></span><i>{{ item.detected ? '可连接' : '待安装' }}</i><h3>{{ item.name }}</h3><p>{{ item.description }}</p><small class="app-auth">{{ item.auth }}</small><footer><button class="text-btn" :disabled="!!busy" @click="launchExternal(item)">{{ item.launch_mode==='web'?'打开官方入口':item.detected?'启动应用':'检查安装' }}</button><button v-if="item.mcp" class="text-btn" @click="copyExternalConfiguration(item)">复制 MCP 配置</button></footer></article></div>
      <div v-if="customExtensions.length" class="extension-section-title"><b>我的网页应用</b><small>在新标签页打开，不读取网页凭据</small></div>
      <div v-if="customExtensions.length" class="extension-grid"><article v-for="item in extensionItems.filter(item=>item.custom)" :key="item.id" class="extension-card custom-extension"><span class="extension-icon">↗</span><i>网页入口</i><h3>{{ item.name }}</h3><p>{{ item.url }}</p><footer><a :href="item.url" target="_blank" rel="noopener noreferrer">打开网页 ↗</a><button class="text-btn danger" @click="removeExtension(item)">移除</button></footer></article></div>
      <p v-if="!extensionItems.length" class="empty panel">没有匹配的应用。</p>
    </section>

    <section v-else-if="section==='employees' && employeeData" class="module employees-page">
      <div class="module-head"><div><p class="eyebrow">DIGITAL WORKFORCE</p><h2>数字员工</h2><p>由真实智能体档案组成；任务、审批和运行结果均留在本机审计中。</p></div><button class="btn btn-brand" @click="openEmployeeForm()">＋ 雇佣员工</button></div>
      <div class="employee-command"><span class="employee-command-icon">♙</span><div><b>{{ employeeData.stats.enabled_automations ? '定时工作流已开启' : '手动接单模式' }}</b><p>{{ employeeData.stats.enabled_automations }} 个只读自动化正在调度；数字员工任务由你手动派发。</p></div><button class="btn" @click="selectSection('automations')">查看自动化 →</button></div>
      <div class="employee-kpis"><article><span>员工总数</span><b>{{ employeeData.stats.total }}</b></article><article><span>执行中</span><b>{{ employeeData.stats.running }}</b></article><article><span>今日完成</span><b>{{ employeeData.stats.completed_today }}</b></article><article><span>需关注</span><b>{{ employeeData.stats.attention }}</b></article></div>
      <nav class="employee-tabs" aria-label="数字员工视图"><button v-for="item in EMPLOYEE_TABS" :key="item.key" :class="{on:employeeTab===item.key}" @click="employeeTab=item.key">{{ item.label }}</button></nav>
      <div v-if="employeeTab==='employees'">
        <div v-if="!employeeData.employees.length" class="empty panel">还没有数字员工。点击“雇佣员工”创建第一个角色。</div>
        <div v-else class="employee-grid"><article v-for="employee in employeeData.employees" :key="employee.id" class="panel employee-card" :style="{'--employee-accent':employee.accent||'#e98642'}">
          <header><span class="employee-avatar">{{ employee.name.slice(0,1) }}</span><span :class="'employee-state '+employeeState(employee).className"><i />{{ employeeState(employee).label }}</span></header>
          <div class="employee-title"><div><h3>{{ employee.name }}</h3><p class="employee-role">{{ employee.role || '通用助手' }}</p></div><button class="text-btn" @click="openEmployeeForm(employee)">编辑</button></div>
          <p class="employee-instructions">{{ short(employee.instructions || '基于本机已订阅上下文完成任务。', 100) }}</p>
          <div class="employee-bindings"><span><i>⇄</i><b>{{ employeeWorkflow(employee) }}</b></span><span><i>◷</i><b>{{ employee.schedule || '手动接单' }}</b></span><span><i>⌘</i><b>{{ employee.workspace_name || '未绑定工作区' }}</b></span><span><i>↗</i><b>{{ employeeIntegration(employee) || (employee.integration_key ? '外部应用待安装' : '聚光内置能力') }}</b></span></div>
          <div class="employee-activity"><small>最近动态</small><p>{{ employeeActivity(employee) }}</p><div class="employee-metrics"><span><b>{{ employee.runs }}</b>次运行</span><span><b>{{ employee.success_rate }}%</b>成功率</span></div></div>
          <footer><span><small>上次运行</small><b>{{ formatTimestamp(employee.last_run_at) }}</b></span><span><small>下次运行</small><b>{{ formatTimestamp(employee.next_run_at) }}</b></span><button class="btn btn-brand" @click="assignEmployee(employee)">派发任务</button></footer>
        </article></div>
      </div>
      <div v-else-if="employeeTab==='workitems'" class="panel employee-workitems"><header><div><p class="eyebrow">WORK ITEMS</p><h3>工作项</h3></div><small>{{ employeeData.runs.length }} 条最近运行</small></header><div v-if="!employeeData.runs.length" class="empty">派发任务后，工作项会出现在这里。</div><button v-for="run in employeeData.runs" :key="run.id" class="workitem-row" @click="showRun(run)"><span :class="'workitem-state '+run.status">{{ runStatusLabel(run.status) }}</span><span><b>{{ run.agent_name }} · {{ short(run.prompt, 52) }}</b><small>{{ run.summary || '暂无结果摘要' }}</small></span><time>{{ formatTimestamp(run.created_at) }}</time><i>›</i></button></div>
      <div v-else-if="employeeTab==='organization'" class="organization-grid"><section v-for="group in employeeGroups" :key="group.role" class="panel organization-card"><header><span class="org-icon">◎</span><div><h3>{{ group.role }}</h3><small>{{ group.employees.length }} 位员工</small></div></header><button v-for="employee in group.employees" :key="employee.id" @click="assignEmployee(employee)"><span class="employee-avatar small">{{ employee.name.slice(0,1) }}</span><span><b>{{ employee.name }}</b><small>{{ employee.runs }} 次运行</small></span><i>›</i></button></section><p v-if="!employeeGroups.length" class="empty panel">创建员工后，会按角色自动生成组织架构。</p></div>
      <div v-else class="panel health-panel"><header><div><p class="eyebrow">WORKFORCE HEALTH</p><h3>运行健康</h3></div><small>根据真实运行记录计算</small></header><div v-if="!employeeData.employees.length" class="empty">暂无健康数据。</div><article v-for="employee in employeeData.employees" :key="employee.id" class="health-row"><span class="employee-avatar small">{{ employee.name.slice(0,1) }}</span><span class="health-name"><b>{{ employee.name }}</b><small>{{ employee.completed }} 成功 · {{ employee.failed }} 失败</small></span><span class="health-track"><i :style="{width:employee.success_rate+'%'}" /></span><strong>{{ employee.success_rate }}%</strong><button class="text-btn" @click="assignEmployee(employee)">派发任务</button></article></div>
      <form v-if="employeeFormOpen" class="panel agent-form employee-form" @submit.prevent="createAgent"><h3>{{ agentId ? '编辑数字员工' : '雇佣数字员工' }}</h3><label v-if="!agentId">从封装好的岗位开始<select :value="agentForm.preset_key" @change="chooseEmployeePreset"><option value="">选择员工模板</option><option v-for="preset in employeePresets" :key="preset.key" :value="preset.key">{{ preset.name }} · {{ preset.role }}</option></select></label><div class="employee-form-grid"><input ref="employeeNameInput" v-model="agentForm.name" placeholder="员工名称" maxlength="60" required /><input v-model="agentForm.role" placeholder="角色定位" maxlength="120" /><select v-model="agentForm.workflow_id"><option v-for="flow in data.workflows" :key="flow.id" :value="flow.id">{{ flow.title }}{{ flow.custom?' · 自定义':'' }}</option></select><input v-model="agentForm.schedule" placeholder="工作节奏，例如：每天 09:00" maxlength="120" /><input v-model="agentForm.workspace_name" placeholder="绑定工作区名称（可选）" maxlength="160" /><select v-model="agentForm.integration_key"><option value="">聚光内置能力</option><option v-for="app in externalApps" :key="app.key" :value="app.key">{{ app.name }} · {{ app.detected?'已检测':'待安装' }}</option></select></div><label>封装好的 Prompt 规则<textarea v-model="agentForm.instructions" rows="9" placeholder="工作准则与输出要求…" maxlength="8000" /></label><input v-model="agentForm.model" placeholder="模型 ID（留空使用默认）" maxlength="120" /><label>主题色<input v-model="agentForm.accent" type="color" /></label><div class="form-actions"><button class="btn btn-brand" :disabled="!!busy">{{ agentId?'保存修改':'创建员工' }}</button><button type="button" class="btn" @click="employeeFormOpen=false">取消</button><button v-if="agentId" type="button" class="text-btn danger" @click="deleteAgent">删除员工</button></div></form>
      <section v-if="employeeConsoleOpen && currentEmployee" class="panel agent-console employee-console"><header><h3>派发任务 · {{ currentEmployee.name }}</h3><button class="text-btn" @click="employeeConsoleOpen=false">收起</button></header><textarea ref="employeePromptInput" v-model="agentPrompt" rows="5" placeholder="给这位员工一个明确任务…" maxlength="12000" /><button class="btn btn-brand" :disabled="!!busy || !agentPrompt.trim()" @click="runAgent">{{ busy==='agent-run'?'执行中…':'开始运行' }}</button><div v-if="agentResult" class="agent-output"><b>本次结果 · {{ agentResult.status==='completed'?'已完成':'失败' }}</b><div v-for="(event,index) in agentOutput" :key="index"><p v-if="event.type==='text'">{{ event.text }}</p><p v-else-if="event.type==='error'">{{ event.message }}</p><p v-else>需要操作审批：{{ event.tool }}</p></div></div></section>
    </section>

    <section v-else-if="section==='audit'" class="module"><div class="module-head"><div><p class="eyebrow">SENTINEL</p><h2>工具审计</h2><p>每次工具调用留下风险、审批与结果证据。</p></div><button class="btn" @click="loadSection('audit')">↻ 刷新</button></div><div class="panel audit-wrap"><table><thead><tr><th>时间</th><th>工具</th><th>风险</th><th>审批</th><th>结果</th></tr></thead><tbody><tr v-for="item in data.audit" :key="item.id"><td>{{ item.ts }}</td><td>{{ item.tool }}</td><td><span :class="'risk r-'+item.risk">{{ item.risk }}</span></td><td>{{ item.approval_id ? `#${item.approval_id}` : '无需' }}</td><td>{{ short(item.result,160) }}</td></tr></tbody></table><p v-if="!data.audit.length" class="empty">暂无审计记录。</p></div></section>

    <section v-else-if="(section==='overview' && !dashboard) || (section==='employees' && !employeeData)" class="panel empty">数据读取失败，请检查本地服务后重试。<button class="btn" @click="loadAll">重新加载</button></section>
    <div v-else class="panel empty"><i class="spinner" />正在加载{{ activeInfo.label }}…</div>

    <div v-if="turnDetail" class="turn-detail-backdrop" @click.self="closeTurn">
      <section class="turn-detail" role="dialog" aria-modal="true" aria-labelledby="turn-detail-title" @keydown.esc="closeTurn">
        <header><div><p class="eyebrow">RUN TRACE</p><h2 id="turn-detail-title">运行详情</h2><p>{{ turnDetail.session_id }} · {{ turnDetail.created_at }}</p></div><button class="btn" @click="closeTurn">关闭</button></header>
        <div class="turn-summary"><span class="run-dot" :class="turnDetail.status" /><b>{{ turnStatus(turnDetail.status) }}</b><span>{{ turnDetail.model || '规则模式' }}</span><span>{{ skillTitle(turnDetail.skill_id) }}</span><span>{{ turnDetail.rounds }} 轮</span><span>{{ turnDetail.tool_calls }} 次工具</span></div>
        <p v-if="turnDetail.error" class="turn-error">{{ turnDetail.error }}</p>
        <p v-if="turnDetailLoading" class="empty">正在读取…</p>
        <div class="turn-columns"><section><h3>事件链路</h3><div v-if="!turnDetail.events.length" class="empty">暂无事件。</div><article v-for="event in turnDetail.events" :key="event.id" class="trace-event"><span class="trace-dot" :class="event.type" /><time>{{ event.created_at?.slice(11,19) }}</time><div><b>{{ event.name || event.type }}</b><small v-if="event.type==='round_start' && event.payload.context">上下文 {{ event.payload.context.total }} 字符 · 工具定义 {{ event.payload.context.tools }} 字符</small><small v-else-if="event.payload.text">{{ event.payload.text }}</small><small v-if="event.risk">风险 {{ event.risk }}</small></div><em v-if="event.duration_ms != null">{{ event.duration_ms }} ms</em></article></section><aside><h3>模型调用</h3><div v-if="!turnDetail.llm_calls.length" class="empty">暂无模型调用。</div><article v-for="call in turnDetail.llm_calls" :key="call.id" class="llm-trace"><b>第 {{ call.round_no }} 轮 · {{ turnStatus(call.status) }}</b><span>{{ call.model || '规则模式' }}</span><small>输入 {{ call.input_tokens ?? '未上报' }} · 输出 {{ call.output_tokens ?? '未上报' }}</small><small>首字 {{ call.ttft_ms == null ? '—' : call.ttft_ms + ' ms' }} · 耗时 {{ call.duration_ms == null ? '—' : call.duration_ms + ' ms' }}</small><p v-if="call.error">{{ call.error }}</p></article></aside></div>
      </section>
    </div>
    <GameCenter v-model="gameOpen" :initial-game="gameChoice" :activity="gameActivity" />
  </div>
</template>

<style scoped>
.knowledge-path-row { display: flex; gap: 8px; }.knowledge-path-row input { flex: 1; min-width: 0; }.knowledge-connect .knowledge-path-row .btn { flex-shrink: 0; }
.builder-templates { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 12px; }.builder-templates button { display: flex; align-items: center; gap: 12px; padding: 16px; border: 1px solid var(--line); border-radius: 14px; background: var(--surface); color: var(--text); text-align: left; cursor: pointer; }.builder-templates button:hover { border-color: color-mix(in srgb,var(--brand) 45%,var(--line)); }.builder-templates button > span { display: grid; place-items: center; width: 38px; height: 38px; flex-shrink: 0; border-radius: 11px; background: var(--brand-weak); color: var(--brand-strong); }.builder-templates div { flex: 1; }.builder-templates b { font-size: 13px; }.builder-templates p { margin: 4px 0 0; color: var(--text-3); font-size: 10px; line-height: 1.6; }.builder-templates em { color: var(--brand-strong); font-size: 10px; font-style: normal; white-space: nowrap; }.module-head.compact { margin-top: 12px; }.module-head.compact h3 { margin: 0; font-size: 17px; }.module-head.compact p { margin: 5px 0 0; }.flow-card footer { display: flex; flex-wrap: wrap; gap: 7px; margin-top: 16px; }.flow-preview { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; margin-top: 12px; }.flow-preview i { padding: 4px 7px; border-radius: 6px; background: var(--surface-2); color: var(--text-3); font-size: 9px; font-style: normal; }.flow-preview span { color: var(--brand); font-size: 10px; }.official-app-icon { padding: 8px; background: var(--surface) !important; border: 1px solid var(--line); }.official-app-icon img { width: 100%; height: 100%; object-fit: contain; }
.wb { --wb-line: var(--line); display: flex; flex-direction: column; gap: 18px; }
.wb-tabs { display: flex; gap: 4px; padding: 5px; overflow-x: auto; border: 1px solid var(--line); border-radius: 13px; background: var(--surface); scrollbar-width: thin; }.wb-tabs button { display: flex; align-items: center; gap: 6px; flex-shrink: 0; padding: 8px 12px; border: none; border-radius: 9px; background: transparent; color: var(--text-3); font-size: 11px; cursor: pointer; }.wb-tabs button span { font-size: 12px; }.wb-tabs button:hover { background: var(--surface-2); color: var(--text); }.wb-tabs button.on { background: var(--brand-weak); color: var(--brand-strong); font-weight: 650; }
.wb-notice { margin: 0; padding: 11px 13px; border: 1px solid color-mix(in srgb,var(--brand) 25%,var(--line)); border-radius: 10px; background: var(--brand-weak); color: var(--brand-strong); font-size: var(--text-xs); }
.kpi-grid { display: grid; grid-template-columns: repeat(6,minmax(0,1fr)); gap: 10px; }.kpi-grid article { position: relative; min-width: 0; padding: 16px; border: 1px solid var(--line); border-radius: 13px; background: var(--surface); box-shadow: var(--shadow-1); }.kpi-grid p { margin: 12px 0 5px; color: var(--text-3); font-size: 10px; }.kpi-grid b { font-size: 26px; letter-spacing: -.04em; }.kpi-grid small { display: block; margin-top: 5px; color: var(--text-3); font-size: 9px; }.kpi-icon { width: 28px; height: 28px; display: grid; place-items: center; border-radius: 8px; font-size: 13px; }.kpi-icon.wait { background: #fff1dc; color: #bd711c; }.kpi-icon.run { background: var(--brand-weak); color: var(--brand-strong); }.kpi-icon.done { background: #e3f5ee; color: #268366; }.kpi-icon.error { background: #fde8e6; color: #c74e45; }.kpi-icon.auto { background: #ece9fb; color: #7159b2; }.kpi-icon.todo { background: var(--surface-2); color: var(--text-2); }
.dash-grid { display: grid; grid-template-columns: 1.4fr 1fr; gap: 14px; }.dash-grid.lower { grid-template-columns: 1fr 1fr; }.panel { min-width: 0; padding: 18px; border: 1px solid var(--line); border-radius: 14px; background: var(--surface); box-shadow: var(--shadow-1); }.panel > header { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; margin-bottom: 16px; }.panel h2 { margin: 2px 0 0; font-size: 16px; }.panel h3 { margin: 0; font-size: 14px; }.panel header button { border: none; background: transparent; color: var(--brand-strong); font-size: 10px; cursor: pointer; }.panel header > span,.panel header > small { color: var(--text-3); font-size: 9px; }.legend { display: inline-block; width: 6px; height: 6px; margin: 0 4px 0 9px; border-radius: 50%; }.legend.complete { background: var(--brand); }.legend.failed { background: var(--warn); }
.trend-panel svg { width: 100%; height: 145px; overflow: visible; }.grid-line { fill: none; stroke: var(--line); stroke-width: 1; }.line { fill: none; stroke-width: 2.5; stroke-linecap: round; stroke-linejoin: round; }.line.complete { stroke: var(--brand); }.line.failed { stroke: var(--warn); }.trend-days { display: flex; justify-content: space-between; padding: 0 15px; color: var(--text-3); font-size: 9px; }.source-content { display: flex; align-items: center; gap: 24px; min-height: 160px; }.donut { width: 132px; height: 132px; display: grid; place-items: center; flex-shrink: 0; border-radius: 50%; }.donut > span { width: 88px; height: 88px; display: flex; flex-direction: column; align-items: center; justify-content: center; border-radius: 50%; background: var(--surface); color: var(--text-3); font-size: 9px; }.donut b { color: var(--text); font-size: 23px; }.source-content ul { flex: 1; margin: 0; padding: 0; list-style: none; }.source-content li { display: flex; align-items: center; gap: 7px; padding: 6px 0; color: var(--text-2); font-size: 10px; }.source-content li i { width: 6px; height: 6px; border-radius: 50%; background: var(--brand); }.source-content li:nth-child(2) i { background: #e5a44b; }.source-content li:nth-child(3) i { background: #6e8dd6; }.source-content li:nth-child(4) i { background: #55a889; }.source-content li b { margin-left: auto; }
.recent-task { width: 100%; display: flex; align-items: center; gap: 10px; padding: 10px 0; border: none; border-bottom: 1px solid var(--line); background: transparent; color: var(--text); text-align: left; cursor: pointer; }.recent-task:last-child { border-bottom: none; }.recent-task > span:nth-child(2) { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px; }.recent-task b { overflow: hidden; font-size: 11px; text-overflow: ellipsis; white-space: nowrap; }.recent-task small { color: var(--text-3); font-size: 9px; }.recent-task i { color: var(--text-3); font-style: normal; }.dot { width: 7px; height: 7px; border-radius: 50%; background: var(--text-3); }.dot.completed { background: var(--ok); }.dot.running,.dot.waiting_approval,.dot.awaiting_authorization,.dot.review { background: var(--brand); }.dot.failed { background: var(--warn); }.run-glyph { width: 26px; height: 26px; display: grid; place-items: center; border-radius: 7px; background: var(--brand-weak); color: var(--brand-strong); }.upcoming article { display: flex; align-items: center; gap: 14px; padding: 9px 0; border-top: 1px solid var(--line); }.upcoming time { color: var(--brand-strong); font-size: 11px; }.upcoming b { flex: 1; font-size: 11px; }.upcoming article span { color: var(--text-3); font-size: 9px; }
.module { display: flex; flex-direction: column; gap: 15px; }.module-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 18px; padding: 5px 2px; }.module-head h2 { margin: 0; font-size: 24px; letter-spacing: -.03em; }.module-head p:last-child { margin: 7px 0 0; color: var(--text-3); font-size: var(--text-xs); }.flow-grid,.skill-grid { display: grid; grid-template-columns: repeat(3,1fr); gap: 13px; }.flow-card { position: relative; display: flex; flex-direction: column; align-items: flex-start; padding: 22px; border: 1px solid var(--line); border-radius: 14px; background: var(--surface); box-shadow: var(--shadow-1); }.flow-glyph { width: 42px; height: 42px; display: grid; place-items: center; margin-bottom: 16px; border-radius: 12px; background: var(--brand-weak); color: var(--brand-strong); font-weight: 700; }.tag { position: absolute; top: 18px; right: 18px; padding: 3px 7px; border-radius: 99px; background: var(--surface-2); color: var(--text-3); font-size: 9px; }.flow-card h3 { margin: 0; font-size: 15px; }.flow-card p { flex: 1; margin: 8px 0 18px; color: var(--text-3); font-size: 11px; line-height: 1.65; }.run-row { position: relative; padding: 12px 0; border-top: 1px solid var(--line); }.run-row > div b { font-size: 12px; }.run-row p { margin: 5px 0; color: var(--text-2); font-size: 11px; }.run-row time { color: var(--text-3); font-size: 9px; }.run-row details { margin-top: 8px; }.run-row summary { color: var(--brand-strong); font-size: 10px; cursor: pointer; }.run-row ol { margin-bottom: 0; padding-left: 20px; }.run-row li { padding: 4px 0; font-size: 10px; }.run-row li span { margin-left: 8px; color: var(--text-3); }
.inline-form { display: flex; align-items: flex-end; flex-wrap: wrap; gap: 10px; }.inline-form label { display: flex; flex-direction: column; gap: 6px; min-width: 130px; color: var(--text-3); font-size: 10px; }.inline-form label.grow { flex: 1; min-width: 210px; }.inline-form input,.inline-form select { height: 35px; min-width: 0; padding: 0 9px; border: 1px solid var(--line); border-radius: 8px; outline: none; background: var(--surface); color: var(--text); font: inherit; font-size: 11px; }.inline-form .btn { height: 35px; font-size: 11px; }.automation-list,.goal-grid { display: flex; flex-direction: column; gap: 9px; }.automation-card { display: grid; grid-template-columns: auto minmax(0,1fr) auto; align-items: center; gap: 12px; }.automation-main { min-width: 0; }.automation-actions { display: flex; align-items: center; justify-content: flex-end; flex-wrap: wrap; gap: 7px; max-width: 340px; }.automation-history { grid-column: 1 / -1; display: flex; flex-direction: column; gap: 8px; padding-top: 12px; border-top: 1px solid var(--line); }.automation-run { display: flex; align-items: flex-start; gap: 9px; padding: 9px 11px; border-radius: 9px; background: var(--surface-2); }.automation-run > div { min-width: 0; }.automation-run b { display: block; overflow: hidden; font-size: 11px; text-overflow: ellipsis; white-space: nowrap; }.automation-run small { display: block; margin-top: 4px; color: var(--text-3); font-size: 9px; }.run-dot { width: 7px; height: 7px; flex-shrink: 0; margin-top: 4px; border-radius: 50%; background: var(--ok); }.run-dot.failed { background: var(--warn); }.muted { color: var(--text-3); font-size: 10px; }.automation-card h3 { font-size: 13px; }.automation-card p { margin: 4px 0; color: var(--text-2); font-size: 10px; }.automation-card small { color: var(--text-3); font-size: 9px; }.automation-card small em { margin-left: 8px; color: var(--warn); font-style: normal; }.auto-icon { width: 34px; height: 34px; display: grid; place-items: center; border-radius: 9px; background: var(--brand-weak); color: var(--brand-strong); }.auto-icon.off { background: var(--surface-2); color: var(--text-3); }
.skill-grid button { display: flex; flex-direction: column; align-items: flex-start; padding: 20px; border: 1px solid var(--line); border-radius: 14px; background: var(--surface); color: var(--text); text-align: left; cursor: pointer; transition: transform var(--dur-1),border-color var(--dur-1); }.skill-grid button:hover { transform: translateY(-2px); border-color: var(--brand); }.skill-grid button > span { width: 36px; height: 36px; display: grid; place-items: center; border-radius: 10px; background: var(--brand-weak); color: var(--brand-strong); }.skill-grid b { margin-top: 15px; font-size: 14px; }.skill-grid p { flex: 1; margin: 7px 0 15px; color: var(--text-3); font-size: 10px; }.skill-grid i { color: var(--brand-strong); font-size: 10px; font-style: normal; }
.knowledge-layout { display: grid; grid-template-columns: minmax(0,1.5fr) minmax(240px,.7fr); align-items: start; }.knowledge-main { display: flex; flex-direction: column; gap: 12px; min-width: 0; }.knowledge-form { display: flex; flex-direction: column; gap: 10px; }.knowledge-form input,.knowledge-form textarea,.knowledge-tools input { width: 100%; padding: 10px; border: 1px solid var(--line); border-radius: 8px; outline: none; background: var(--surface); color: var(--text); font: inherit; font-size: 11px; }.knowledge-form textarea { resize: vertical; line-height: 1.65; }.knowledge-form .btn { align-self: flex-start; }.knowledge-tools { display: flex; gap: 8px; }.doc-card { display: flex; align-items: flex-start; gap: 10px; }.doc-open { flex: 1; min-width: 0; border: none; background: transparent; color: var(--text); text-align: left; cursor: pointer; }.doc-open p { margin: 7px 0; color: var(--text-2); font-size: 11px; line-height: 1.65; }.doc-open small { color: var(--text-3); font-size: 9px; }.knowledge-detail { position: sticky; top: 10px; }.knowledge-detail header { align-items: center; }.knowledge-detail header button { font-size: 18px; }.knowledge-detail > p { color: var(--text-3); font-size: 10px; }.knowledge-detail pre { max-height: 65vh; overflow: auto; white-space: pre-wrap; overflow-wrap: anywhere; font-family: inherit; font-size: 11px; line-height: 1.8; }.knowledge-detail > small { color: var(--text-3); font-size: 9px; line-height: 1.7; }
.asset-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }.panel h3 span { margin-left: 5px; color: var(--text-3); font-size: 10px; font-weight: 400; }.asset-list { display: flex; flex-direction: column; gap: 8px; }.asset-list > article { padding: 10px; border-radius: 9px; background: var(--surface-2); }.asset-list article > div,.asset-list article:not(.draft-card) { display: flex; align-items: center; gap: 9px; }.asset-list article b { flex: 1; min-width: 0; font-size: 11px; overflow-wrap: anywhere; }.asset-list article small { color: var(--text-3); font-size: 9px; }.asset-list a { color: var(--brand-strong); font-size: 10px; text-decoration: none; }.file-icon { color: var(--brand-strong); }.draft-card p { max-height: 100px; overflow: auto; margin: 8px 0; color: var(--text-2); font-size: 10px; line-height: 1.7; white-space: pre-wrap; }.draft-card footer { display: flex; align-items: center; justify-content: space-between; }
.workspace-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; align-items: start; }.workspace-row { display: flex; align-items: center; gap: 8px; padding: 10px 0; border-top: 1px solid var(--line); }.workspace-row > span { color: var(--brand-strong); }.workspace-row > div { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px; }.workspace-row b { font-size: 11px; }.workspace-row small { overflow: hidden; color: var(--text-3); font-size: 9px; text-overflow: ellipsis; white-space: nowrap; }.workspace-row select { max-width: 65px; border: 1px solid var(--line); border-radius: 6px; background: var(--surface); color: var(--text-2); font-size: 9px; }.browser-panel > small { color: var(--text-3); font-size: 9px; overflow-wrap: anywhere; }.file-tree { display: flex; flex-direction: column; margin-top: 10px; }.file-tree button { display: flex; gap: 8px; padding: 8px; border: none; border-radius: 6px; background: transparent; color: var(--text-2); text-align: left; font-size: 11px; cursor: pointer; }.file-tree button:hover { background: var(--surface-2); }.file-tree span { color: var(--brand-strong); }.browser-panel pre { max-height: 320px; overflow: auto; padding: 10px; border-radius: 8px; background: var(--surface-2); white-space: pre-wrap; font-size: 10px; }
.agent-layout { display: grid; grid-template-columns: minmax(260px,.75fr) minmax(0,1.25fr); gap: 14px; align-items: start; }.agent-form { display: flex; flex-direction: column; gap: 10px; }.agent-form input,.agent-form textarea,.agent-console textarea { width: 100%; padding: 10px; border: 1px solid var(--line); border-radius: 8px; outline: none; background: var(--surface); color: var(--text); font: inherit; font-size: 11px; }.agent-form textarea,.agent-console textarea { resize: vertical; line-height: 1.65; }.agent-form .btn { align-self: flex-start; }.agent-list { margin-top: 10px; }.agent-list > button:not(.agent-delete) { width: 100%; display: flex; align-items: center; gap: 9px; padding: 11px; border: 1px solid var(--line); border-bottom: none; background: var(--surface); color: var(--text); text-align: left; cursor: pointer; }.agent-list > button:nth-child(2) { border-radius: 10px 10px 0 0; }.agent-list > button.on { background: var(--brand-weak); }.agent-list > button > div { flex: 1; display: flex; flex-direction: column; gap: 4px; }.agent-list b { font-size: 11px; }.agent-list small { color: var(--text-3); font-size: 9px; }.agent-delete { margin-top: 10px; }.agent-console header span { color: var(--brand-strong); }.agent-console textarea { margin-bottom: 10px; }.agent-output { margin-top: 15px; padding-top: 12px; border-top: 1px solid var(--line); }.agent-output > b { font-size: 11px; }.agent-output p { color: var(--text-2); font-size: 11px; line-height: 1.7; white-space: pre-wrap; }.agent-console details { margin-top: 15px; }.agent-console summary { font-size: 10px; cursor: pointer; }.agent-console details button { display: block; width: 100%; padding: 7px 0; border: none; border-bottom: 1px solid var(--line); background: transparent; color: var(--text-3); text-align: left; font-size: 9px; cursor: pointer; }
.goal-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }.goal-card { position: relative; }.goal-state { position: absolute; top: 16px; right: 16px; width: 27px; height: 27px; display: grid; place-items: center; border-radius: 50%; background: var(--brand-weak); color: var(--brand-strong); }.goal-state.completed { background: #e3f5ee; color: var(--ok); }.goal-card h3 { padding-right: 32px; }.goal-card p { min-height: 30px; color: var(--text-3); font-size: 10px; line-height: 1.6; }.goal-progress { height: 5px; overflow: hidden; border-radius: 99px; background: var(--surface-2); }.goal-progress span { display: block; height: 100%; background: var(--brand); }.goal-card footer { display: flex; align-items: center; gap: 9px; margin-top: 12px; }.goal-card footer b { font-size: 10px; }.goal-card input { flex: 1; accent-color: var(--brand); }
.channel-grid { display: grid; grid-template-columns: repeat(3,1fr); gap: 12px; }.channel-card { display: flex; align-items: center; gap: 10px; }.channel-card > div { flex: 1; }.channel-card h3 { font-size: 13px; }.channel-card p { margin: 4px 0; color: var(--text-2); font-size: 10px; }.channel-card small { color: var(--text-3); font-size: 9px; }.connected,.pending { padding: 3px 7px; border-radius: 99px; font-size: 9px; }.connected { background: #e3f5ee; color: var(--ok); }.pending { background: var(--surface-2); color: var(--text-3); }.subscription-list article { display: flex; align-items: center; gap: 9px; padding: 10px 0; border-top: 1px solid var(--line); }.subscription-list article > div { flex: 1; display: flex; flex-direction: column; gap: 4px; }.subscription-list b { font-size: 11px; }.subscription-list small,.subscription-list article > span { color: var(--text-3); font-size: 9px; }
.schedule-list { display: flex; flex-direction: column; gap: 8px; }.schedule-row { display: flex; align-items: center; gap: 13px; }.schedule-row time { display: flex; flex-direction: column; gap: 3px; color: var(--text-3); font-size: 9px; }.schedule-row time b { color: var(--brand-strong); font-size: 15px; }.schedule-row > div { flex: 1; }.schedule-row h3 { font-size: 12px; }.schedule-row p { margin: 4px 0 0; color: var(--text-3); font-size: 9px; }.waiting,.confirmed { padding: 3px 7px; border-radius: 99px; font-size: 9px; }.waiting { background: #fff1dc; color: #bd711c; }.confirmed { background: #e3f5ee; color: var(--ok); }
.audit-wrap { overflow-x: auto; }.audit-wrap table { width: 100%; border-collapse: collapse; min-width: 680px; font-size: 10px; }.audit-wrap th { padding: 8px; color: var(--text-3); text-align: left; font-weight: 500; }.audit-wrap td { padding: 10px 8px; border-top: 1px solid var(--line); vertical-align: top; line-height: 1.6; }.risk { padding: 2px 5px; border-radius: 4px; font-size: 8px; }.r-safe { background: #e3f7f1; color: #0e8a70; }.r-moderate { background: #fdeed9; color: #b05e00; }.r-sensitive { background: #ffe7e7; color: #d0342c; }
.wb:fullscreen { width: 100%; height: 100%; overflow: auto; padding: clamp(18px,2.4vw,34px); background: var(--bg); }
.command-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 20px; padding: 4px 2px 2px; }.command-head .eyebrow { display: flex; align-items: center; gap: 7px; }.command-head .eyebrow i { width: 7px; height: 7px; border-radius: 50%; background: var(--ok); box-shadow: 0 0 0 4px color-mix(in srgb,var(--ok) 12%,transparent); }.command-head h2 { margin: 0; font-size: clamp(24px,2.5vw,36px); letter-spacing: -.045em; }.command-head p:last-child { margin: 7px 0 0; color: var(--text-3); font-size: var(--text-xs); }.command-actions { display: flex; align-items: center; gap: 8px; }.command-actions small { margin-right: 4px; color: var(--text-3); font-size: 9px; white-space: nowrap; }
.message-kpi-grid { display: grid; grid-template-columns: repeat(4,minmax(0,1fr)); gap: 12px; }.message-kpi-grid article { position: relative; min-width: 0; overflow: hidden; padding: 18px; border: 1px solid var(--line); border-radius: 15px; background: linear-gradient(145deg,var(--surface),color-mix(in srgb,var(--brand-weak) 32%,var(--surface))); box-shadow: var(--shadow-1); }.message-kpi-grid article > span { color: var(--text-2); font-size: 11px; font-weight: 600; }.message-kpi-grid b { display: block; margin-top: 9px; font-size: clamp(28px,3vw,40px); line-height: 1; letter-spacing: -.05em; }.message-kpi-grid small { display: block; margin-top: 8px; color: var(--text-3); font-size: 9px; }.kpi-spark { position: absolute; right: -12px; bottom: -18px; width: 92px; height: 62px; opacity: .16; transform: rotate(-12deg); background: repeating-linear-gradient(90deg,var(--brand) 0 5px,transparent 5px 11px); clip-path: polygon(0 100%,0 72%,14% 54%,28% 66%,43% 25%,58% 47%,73% 12%,100% 58%,100% 100%); }.kpi-spark.b { background: repeating-linear-gradient(90deg,#6e8dd6 0 5px,transparent 5px 11px); }.kpi-spark.c { background: repeating-linear-gradient(90deg,#55a889 0 5px,transparent 5px 11px); }.kpi-spark.d { background: repeating-linear-gradient(90deg,#9a79c6 0 5px,transparent 5px 11px); }
.command-grid { display: grid; grid-template-columns: minmax(0,1.5fr) minmax(290px,.9fr); grid-template-areas: "volume source" "feed task"; gap: 14px; }.volume-panel { grid-area: volume; }.source-panel { grid-area: source; }.feed-panel { grid-area: feed; }.task-pulse { grid-area: task; }.command-grid .panel > header { align-items: center; margin-bottom: 12px; }.command-grid .panel h3 { margin-top: 3px; }.chart-legend { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 5px 10px; max-width: 55%; }.chart-legend span { display: inline-flex; align-items: center; gap: 5px; color: var(--text-3); font-size: 8px; }.chart-legend i { width: 6px; height: 6px; border-radius: 2px; }
.volume-chart { position: relative; height: 218px; display: flex; align-items: stretch; gap: clamp(8px,1.5vw,18px); padding: 20px 10px 0; }.volume-grid { position: absolute; inset: 20px 0 34px; display: flex; flex-direction: column; justify-content: space-between; pointer-events: none; }.volume-grid i { display: block; border-top: 1px dashed var(--line); }.volume-column { position: relative; z-index: 1; flex: 1; min-width: 0; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; }.volume-bar { width: min(34px,72%); min-height: 3px; display: flex; flex-direction: column-reverse; overflow: hidden; border-radius: 7px 7px 3px 3px; box-shadow: 0 5px 14px color-mix(in srgb,var(--brand) 10%,transparent); transition: height var(--dur-2) var(--ease-out); }.volume-bar span { display: block; width: 100%; min-height: 1px; }.volume-column b { margin-top: 7px; color: var(--text-2); font-size: 9px; }.volume-column small { margin-top: 3px; color: var(--text-3); font-size: 8px; }
.source-content { min-height: 178px; }.source-content li span { flex: 1; }.source-content li b { min-width: 34px; text-align: right; }.message-feed { max-height: 342px; overflow: auto; padding-right: 3px; }.message-signal { position: relative; width: 100%; display: flex; align-items: flex-start; gap: 10px; padding: 12px 2px; border: none; border-top: 1px solid var(--line); background: transparent; color: var(--text); text-align: left; }.message-signal:hover { background: color-mix(in srgb,var(--brand-weak) 28%,transparent); }.message-signal img,.signal-avatar { width: 32px; height: 32px; flex-shrink: 0; object-fit: cover; border-radius: 10px; background: var(--surface-2); }.signal-avatar { display: grid; place-items: center; color: var(--brand-strong); font-size: 11px; font-weight: 700; }.signal-copy { flex: 1; min-width: 0; }.signal-meta { display: flex; align-items: center; gap: 7px; min-width: 0; }.signal-meta em { padding: 2px 6px; border-radius: 99px; background: var(--brand-weak); color: var(--brand-strong); font-size: 8px; font-style: normal; }.signal-meta b { overflow: hidden; font-size: 10px; text-overflow: ellipsis; white-space: nowrap; }.signal-meta time { margin-left: auto; color: var(--text-3); font-size: 8px; white-space: nowrap; }.signal-copy p { margin: 6px 0 4px; color: var(--text-2); font-size: 11px; line-height: 1.55; }.signal-copy small { display: block; overflow: hidden; color: var(--text-3); font-size: 8px; text-overflow: ellipsis; white-space: nowrap; }.signal-star { position: absolute; right: 0; bottom: 10px; color: #e5a44b; font-size: 9px; font-style: normal; }
.pulse-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }.pulse-grid article { padding: 12px; border-radius: 10px; background: var(--surface-2); }.pulse-grid span { display: block; color: var(--text-3); font-size: 9px; }.pulse-grid b { display: block; margin-top: 5px; font-size: 23px; }.pulse-list { margin-top: 10px; }.pulse-list button { width: 100%; display: flex; align-items: center; gap: 9px; padding: 10px 0; border: none; border-top: 1px solid var(--line); background: transparent; color: var(--text); text-align: left; }.pulse-list button > span { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }.pulse-list b { overflow: hidden; font-size: 10px; text-overflow: ellipsis; white-space: nowrap; }.pulse-list small { color: var(--text-3); font-size: 8px; }.pulse-list em { color: var(--text-3); font-style: normal; }.command-bottom { grid-template-columns: 1fr 1fr; grid-template-areas: none; margin-top: 14px; }.command-bottom .upcoming article { padding-block: 11px; }
.extension-toolbar { display: flex; align-items: center; gap: 12px; }.extension-toolbar input { flex: 1; height: 40px; padding: 0 13px; border: 1px solid var(--line); border-radius: 10px; outline: none; background: var(--surface); font-size: 11px; }.extension-toolbar input:focus { border-color: var(--brand); }.extension-toolbar span { color: var(--text-3); font-size: 10px; white-space: nowrap; }.extension-section-title { display: flex; align-items: baseline; gap: 10px; margin-top: 4px; }.extension-section-title b { font-size: 12px; }.extension-section-title small { color: var(--text-3); font-size: 9px; }.extension-grid { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 12px; }.extension-card { position: relative; min-width: 0; display: flex; flex-direction: column; align-items: flex-start; padding: 19px; border: 1px solid var(--line); border-radius: 14px; background: var(--surface); color: var(--text); text-align: left; box-shadow: var(--shadow-1); }.extension-card:hover { border-color: color-mix(in srgb,var(--brand) 45%,var(--line)); }.extension-icon { width: 39px; height: 39px; display: grid; place-items: center; border-radius: 11px; background: var(--brand-weak); color: var(--brand-strong); font-size: 16px; font-weight: 700; }.extension-card > i { position: absolute; top: 20px; right: 18px; padding: 3px 7px; border-radius: 99px; background: var(--surface-2); color: var(--text-3); font-size: 8px; font-style: normal; }.extension-card h3 { margin: 15px 0 0; font-size: 14px; }.extension-card p { flex: 1; margin: 7px 0 17px; color: var(--text-3); font-size: 10px; line-height: 1.65; overflow-wrap: anywhere; }.extension-card footer { width: 100%; display: flex; align-items: center; justify-content: space-between; gap: 10px; padding-top: 11px; border-top: 1px solid var(--line); }.extension-card footer b,.extension-card footer a { color: var(--brand-strong); font-size: 10px; text-decoration: none; }.extension-card footer em { color: var(--brand-strong); font-style: normal; }.custom-extension { cursor: default; }
.employee-command { display: flex; align-items: center; gap: 13px; padding: 15px 17px; border: 1px solid color-mix(in srgb,var(--brand) 24%,var(--line)); border-radius: 14px; background: linear-gradient(120deg,var(--brand-weak),var(--surface)); }.employee-command-icon { width: 40px; height: 40px; display: grid; place-items: center; flex-shrink: 0; border-radius: 12px; background: var(--surface); color: var(--brand-strong); font-size: 20px; box-shadow: var(--shadow-1); }.employee-command > div { flex: 1; }.employee-command b { font-size: 12px; }.employee-command p { margin: 4px 0 0; color: var(--text-3); font-size: 9px; line-height: 1.6; }.employee-kpis { display: grid; grid-template-columns: repeat(4,1fr); gap: 10px; }.employee-kpis article { padding: 14px 16px; border: 1px solid var(--line); border-radius: 12px; background: var(--surface); }.employee-kpis span { color: var(--text-3); font-size: 9px; }.employee-kpis b { display: block; margin-top: 6px; font-size: 25px; }.employee-tabs { display: flex; gap: 4px; width: fit-content; padding: 4px; border: 1px solid var(--line); border-radius: 11px; background: var(--surface); }.employee-tabs button { padding: 7px 15px; border: none; border-radius: 8px; background: transparent; color: var(--text-3); font-size: 10px; }.employee-tabs button.on { background: var(--brand-weak); color: var(--brand-strong); font-weight: 650; }
.employee-grid { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 12px; }.employee-card { display: flex; flex-direction: column; }.employee-card header { display: flex; align-items: center; justify-content: space-between; }.employee-avatar { width: 42px; height: 42px; display: grid; place-items: center; border-radius: 13px; background: linear-gradient(145deg,var(--brand-weak),var(--surface-2)); color: var(--brand-strong); font-size: 16px; font-weight: 700; }.employee-avatar.small { width: 31px; height: 31px; border-radius: 9px; font-size: 11px; }.employee-state { display: inline-flex; align-items: center; gap: 5px; padding: 4px 8px; border-radius: 99px; background: var(--surface-2); color: var(--text-3); font-size: 8px; }.employee-state i { width: 5px; height: 5px; border-radius: 50%; background: currentColor; }.employee-state.ready { background: #e3f5ee; color: #268366; }.employee-state.running { background: var(--brand-weak); color: var(--brand-strong); }.employee-state.attention { background: #fde8e6; color: #c74e45; }.employee-card h3 { margin-top: 14px; font-size: 15px; }.employee-role { margin: 4px 0 0; color: var(--brand-strong); font-size: 10px; }.employee-instructions { flex: 1; min-height: 48px; margin: 10px 0; color: var(--text-3); font-size: 10px; line-height: 1.65; }.employee-metrics { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }.employee-metrics span { padding: 9px; border-radius: 8px; background: var(--surface-2); color: var(--text-3); font-size: 8px; }.employee-metrics b { margin-right: 3px; color: var(--text); font-size: 13px; }.employee-card > small { margin-top: 9px; color: var(--text-3); font-size: 8px; }.employee-card footer { display: flex; gap: 7px; margin-top: 13px; }.employee-card footer .btn { flex: 1; }
.employee-workitems > header,.health-panel > header { align-items: center; }.workitem-row { width: 100%; display: flex; align-items: center; gap: 11px; padding: 13px 0; border: none; border-top: 1px solid var(--line); background: transparent; color: var(--text); text-align: left; }.workitem-state { width: 48px; flex-shrink: 0; padding: 4px 5px; border-radius: 6px; background: var(--surface-2); color: var(--text-3); font-size: 8px; text-align: center; }.workitem-state.completed { background: #e3f5ee; color: #268366; }.workitem-state.failed { background: #fde8e6; color: #c74e45; }.workitem-state.running { background: var(--brand-weak); color: var(--brand-strong); }.workitem-row > span:nth-child(2) { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 5px; }.workitem-row b { overflow: hidden; font-size: 11px; text-overflow: ellipsis; white-space: nowrap; }.workitem-row small { overflow: hidden; color: var(--text-3); font-size: 9px; text-overflow: ellipsis; white-space: nowrap; }.workitem-row time { color: var(--text-3); font-size: 8px; white-space: nowrap; }.workitem-row > i { color: var(--text-3); font-style: normal; }
.organization-grid { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 12px; }.organization-card > header { display: flex; align-items: center; gap: 10px; }.org-icon { width: 34px; height: 34px; display: grid; place-items: center; border-radius: 10px; background: var(--brand-weak); color: var(--brand-strong); }.organization-card header small { color: var(--text-3); font-size: 8px; }.organization-card > button { width: 100%; display: flex; align-items: center; gap: 9px; padding: 10px 0; border: none; border-top: 1px solid var(--line); background: transparent; color: var(--text); text-align: left; }.organization-card > button > span:nth-child(2) { flex: 1; display: flex; flex-direction: column; gap: 3px; }.organization-card button b { font-size: 10px; }.organization-card button small { color: var(--text-3); font-size: 8px; }.organization-card button i { color: var(--text-3); font-style: normal; }.health-row { display: flex; align-items: center; gap: 11px; padding: 13px 0; border-top: 1px solid var(--line); }.health-name { width: 150px; display: flex; flex-direction: column; gap: 4px; }.health-name b { font-size: 11px; }.health-name small { color: var(--text-3); font-size: 8px; }.health-track { flex: 1; height: 7px; overflow: hidden; border-radius: 99px; background: var(--surface-2); }.health-track i { display: block; height: 100%; border-radius: inherit; background: linear-gradient(90deg,var(--brand),var(--ok)); }.health-row strong { min-width: 38px; font-size: 10px; text-align: right; }.employee-form { max-width: 760px; }.form-actions { display: flex; align-items: center; gap: 8px; }.employee-console { max-width: 900px; }
.text-btn { padding: 3px; border: none; background: transparent; color: var(--brand-strong); font-size: 10px; cursor: pointer; }.text-btn.danger { color: var(--warn); }.empty { padding: 22px 5px; color: var(--text-3); font-size: 11px; line-height: 1.7; text-align: center; }.spinner { display: inline-block; width: 14px; height: 14px; margin-right: 7px; border: 1.5px solid var(--line); border-top-color: var(--brand); border-radius: 50%; animation: spin .8s linear infinite; }@keyframes spin { to { transform: rotate(360deg); } }
.automation-layout { display: grid; grid-template-columns: minmax(0,1fr) minmax(330px,420px); gap: 14px; align-items: start; }.automation-editor { position: sticky; top: 14px; display: flex; flex-direction: column; gap: 12px; padding: 20px; }.automation-editor > header { align-items: center; margin-bottom: 2px; }.automation-editor label { display: flex; flex-direction: column; gap: 6px; color: var(--text-3); font-size: 10px; }.automation-editor input:not([type=radio]):not([type=checkbox]),.automation-editor select,.automation-editor textarea,.employee-form input:not([type=color]),.employee-form select,.employee-form textarea,.knowledge-connect input,.knowledge-connect select { width: 100%; padding: 9px 10px; border: 1px solid var(--line); border-radius: 8px; outline: none; background: var(--surface); color: var(--text); font: inherit; font-size: 11px; }.automation-editor textarea { resize: vertical; line-height: 1.65; }.automation-editor fieldset { display: flex; flex-direction: column; gap: 9px; margin: 0; padding: 12px; border: 1px solid var(--line); border-radius: 10px; }.automation-editor legend { padding: 0 5px; color: var(--text-2); font-size: 10px; font-weight: 650; }.choice { display: flex !important; flex-direction: row !important; align-items: center; gap: 7px !important; color: var(--text-2) !important; }.choice input { accent-color: var(--brand); }.choice small { margin-left: auto; color: var(--text-3); font-size: 9px; }.weekday-picker { display: grid; grid-template-columns: repeat(7,1fr); gap: 5px; }.weekday-picker button { padding: 7px 0; border: 1px solid var(--line); border-radius: 7px; background: var(--surface); color: var(--text-3); font-size: 9px; cursor: pointer; }.weekday-picker button.on { border-color: var(--brand); background: var(--brand-weak); color: var(--brand-strong); }.automation-editor footer { display: flex; gap: 8px; padding-top: 12px; border-top: 1px solid var(--line); }.automation-description { color: var(--text-3) !important; line-height: 1.6; }
.knowledge-source-grid { display: grid; grid-template-columns: minmax(250px,.8fr) minmax(0,1.2fr); gap: 12px; }.knowledge-connect { display: flex; flex-direction: column; gap: 9px; }.knowledge-connect p { margin: 0; color: var(--text-3); font-size: 9px; line-height: 1.7; }.knowledge-connect .btn { align-self: flex-start; }.knowledge-source { display: flex; align-items: center; gap: 11px; }.knowledge-source > span { width: 36px; height: 36px; display: grid; place-items: center; flex-shrink: 0; border-radius: 10px; background: var(--brand-weak); color: var(--brand-strong); font-weight: 700; }.knowledge-source > div { flex: 1; min-width: 0; }.knowledge-source h3 { font-size: 12px; }.knowledge-source p { overflow: hidden; margin: 4px 0; color: var(--text-3); font-size: 9px; text-overflow: ellipsis; white-space: nowrap; }.knowledge-source small { color: var(--text-3); font-size: 8px; }.knowledge-source .source-error { display: block; overflow: hidden; color: var(--warn); text-overflow: ellipsis; white-space: nowrap; }.knowledge-import summary,.local-documents summary { color: var(--brand-strong); font-size: 11px; cursor: pointer; }.knowledge-import .knowledge-form { margin-top: 12px; }.knowledge-graph { min-height: 320px; }.knowledge-graph > header { align-items: center; }.graph-source > b { display: flex; align-items: center; gap: 7px; margin: 16px 0 8px; font-size: 11px; }.graph-source > b span { color: var(--brand-strong); }.graph-node { position: relative; display: flex; align-items: center; min-height: 31px; margin-left: calc(var(--depth,0) * 19px); }.graph-node::before { position: absolute; left: -11px; width: 11px; border-top: 1px solid var(--line); content: ''; }.graph-node::after { position: absolute; left: 29px; top: 0; bottom: 0; border-left: 1px solid color-mix(in srgb,var(--brand) 25%,var(--line)); content: ''; }.graph-node button { position: relative; z-index: 1; display: flex; align-items: center; gap: 7px; padding: 5px 7px; border: none; border-radius: 6px; background: var(--surface); color: var(--text-2); font-size: 10px; cursor: pointer; }.graph-node button:hover { background: var(--brand-weak); }.graph-node button i { width: 14px; height: 14px; display: grid; place-items: center; border: 1px solid var(--line); border-radius: 4px; color: var(--text-3); font-size: 9px; font-style: normal; }.graph-node button span { color: var(--brand-strong); }.graph-node button b { font-weight: 500; }.depth-0 { --depth: 0; }.depth-1 { --depth: 1; }.depth-2 { --depth: 2; }.depth-3 { --depth: 3; }.depth-4 { --depth: 4; }.detail-path { padding: 7px; border-radius: 6px; background: var(--surface-2); color: var(--text-3); overflow-wrap: anywhere; }.local-documents { margin-top: 2px; }.external-app { cursor: default; }.external-app .app-auth { display: block; margin: -8px 0 13px; color: var(--text-3); font-size: 8px; }.external-app footer { flex-wrap: wrap; }
.employee-card { --employee-accent: var(--brand); position: relative; overflow: hidden; padding: 18px; }.employee-card::before { position: absolute; inset: 0 auto 0 0; width: 3px; background: var(--employee-accent); content: ''; }.employee-title { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; margin-top: 13px; }.employee-title h3 { margin: 0; font-size: 16px; }.employee-title > button { flex-shrink: 0; }.employee-instructions { display: -webkit-box; min-height: 48px; overflow: hidden; -webkit-box-orient: vertical; -webkit-line-clamp: 3; }.employee-bindings { display: grid; grid-template-columns: 1fr 1fr; gap: 7px; margin: 12px 0; }.employee-bindings > span { display: flex; align-items: center; gap: 6px; min-width: 0; padding: 8px; border-radius: 8px; background: var(--surface-2); font-size: 8px; }.employee-bindings i { color: var(--employee-accent); font-style: normal; }.employee-bindings b { overflow: hidden; color: var(--text-2); font-weight: 500; text-overflow: ellipsis; white-space: nowrap; }.employee-activity { padding: 11px 0; border-top: 1px solid var(--line); }.employee-activity > small { color: var(--text-3); font-size: 8px; }.employee-activity > p { min-height: 30px; margin: 6px 0 10px; color: var(--text-2); font-size: 10px; line-height: 1.55; }.employee-card footer { align-items: center; gap: 9px; padding-top: 12px; border-top: 1px solid var(--line); }.employee-card footer > span { display: flex; flex: 1; flex-direction: column; gap: 4px; }.employee-card footer small { color: var(--text-3); font-size: 8px; }.employee-card footer b { font-size: 9px; }.employee-card footer .btn { flex: none; min-width: 78px; }.employee-form-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }.employee-form label { display: flex; flex-direction: column; gap: 6px; color: var(--text-3); font-size: 10px; }.employee-form input[type=color] { width: 52px; height: 32px; padding: 2px; border: 1px solid var(--line); border-radius: 7px; background: var(--surface); }
.overview-switch { display: flex; width: fit-content; gap: 4px; padding: 4px; border: 1px solid var(--line); border-radius: 11px; background: var(--surface); }.overview-switch button { padding: 8px 15px; border: none; border-radius: 8px; background: transparent; color: var(--text-3); font: inherit; font-size: 11px; cursor: pointer; }.overview-switch button.on { background: var(--brand-weak); color: var(--brand-strong); font-weight: 650; }
.insight-filters { display: flex; align-items: flex-end; flex-wrap: wrap; gap: 10px; padding: 14px; border: 1px solid var(--line); border-radius: 13px; background: var(--surface); }.insight-filters label { display: flex; flex-direction: column; gap: 6px; color: var(--text-3); font-size: 9px; }.insight-filters select,.insight-filters input { height: 36px; min-width: 130px; padding: 0 10px; border: 1px solid var(--line); border-radius: 8px; outline: none; background: var(--surface); color: var(--text); font: inherit; font-size: 11px; }.insight-filters input:focus,.insight-filters select:focus { border-color: var(--brand); }.insight-filters .filter-search { flex: 1; min-width: 190px; }.insight-filters .filter-search input { width: 100%; }.insight-filters .btn { height: 36px; }
.insight-kpis { display: grid; grid-template-columns: repeat(6,minmax(0,1fr)); gap: 10px; }.insight-kpis article { display: flex; align-items: flex-start; gap: 10px; min-width: 0; padding: 16px 14px; border: 1px solid var(--line); border-radius: 13px; background: var(--surface); box-shadow: var(--shadow-1); }.insight-icon { width: 29px; height: 29px; display: grid; place-items: center; flex-shrink: 0; border-radius: 9px; background: var(--brand-weak); color: var(--brand-strong); font-size: 13px; font-style: normal; }.insight-kpis article > div { min-width: 0; }.insight-kpis article div > span { display: block; color: var(--text-3); font-size: 9px; }.insight-kpis b { display: block; margin-top: 7px; font-size: clamp(20px,2vw,27px); line-height: 1.1; letter-spacing: -.04em; }.insight-kpis b.metric-value { overflow: hidden; font-size: clamp(14px,1.4vw,19px); text-overflow: ellipsis; white-space: nowrap; }.insight-kpis small { display: block; overflow: hidden; margin-top: 7px; color: var(--text-3); font-size: 8px; line-height: 1.4; text-overflow: ellipsis; white-space: nowrap; }
.insight-grid { display: grid; grid-template-columns: minmax(0,1.6fr) minmax(270px,.9fr); gap: 14px; }.insight-grid .panel { min-width: 0; }.insight-trend-chart { position: relative; height: 208px; display: flex; align-items: stretch; gap: clamp(5px,1.2vw,14px); padding: 12px 8px 0; }.trend-grid-lines { position: absolute; inset: 14px 0 36px; display: flex; flex-direction: column; justify-content: space-between; pointer-events: none; }.trend-grid-lines i { border-top: 1px dashed var(--line); }.insight-trend-column { position: relative; z-index: 1; flex: 1; min-width: 0; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; }.insight-run-bar { width: min(28px,70%); min-height: 0; display: flex; flex-direction: column; overflow: hidden; border-radius: 6px 6px 2px 2px; background: var(--surface-2); transition: height var(--dur-2) var(--ease-out); }.insight-run-bar span { display: block; background: var(--brand); }.insight-run-bar i { display: block; background: var(--warn); }.insight-trend-column b { margin-top: 6px; color: var(--text-2); font-size: 8px; }.insight-trend-column small { margin-top: 3px; color: var(--text-3); font-size: 8px; }.token-line { position: absolute; z-index: 2; inset: 12px 8px 36px; width: calc(100% - 16px); height: calc(100% - 48px); overflow: visible; pointer-events: none; }.token-line polyline { fill: none; stroke: #6e8dd6; stroke-width: .8; vector-effect: non-scaling-stroke; }.legend.token { background: #6e8dd6; }.insight-note { margin: 11px 0 0; color: var(--text-3); font-size: 9px; line-height: 1.6; }
.context-composition dl { margin: 0; }.context-composition dl > div { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 12px 0; border-top: 1px solid var(--line); }.context-composition dt { color: var(--text-3); font-size: 10px; }.context-composition dd { margin: 0; color: var(--text); font-size: 12px; font-weight: 650; text-align: right; }.heat-panel { grid-column: 1 / -1; }.heat-actions { display: flex; align-items: center; gap: 12px; }.heat-play { height: 30px; padding-inline: 12px; color: var(--brand-strong); font-size: 10px; }.heatmap-scroll { overflow-x: auto; padding-bottom: 4px; }.heatmap { display: grid; grid-template-columns: 42px repeat(24,minmax(19px,1fr)); gap: 4px; min-width: 690px; }.heat-label { display: grid; place-items: center; color: var(--text-3); font-size: 8px; font-weight: 400; }.heat-cell { position: relative; height: 18px; padding: 0; border: none; border-radius: 4px; background: var(--surface-2); cursor: pointer; transition: transform var(--dur-1),box-shadow var(--dur-1); }.heat-cell::after { position: absolute; inset: 0; display: grid; place-items: center; border-radius: inherit; color: #fff; content: '▷'; font-size: 8px; opacity: 0; }.heat-cell:hover { z-index: 1; transform: scale(1.22); box-shadow: 0 0 0 2px var(--surface),0 0 0 3px var(--brand); }.heat-cell:hover::after,.heat-cell:focus-visible::after { opacity: 1; }.heat-cell.level-1 { background: color-mix(in srgb,var(--brand) 20%,var(--surface)); }.heat-cell.level-2 { background: color-mix(in srgb,var(--brand) 40%,var(--surface)); }.heat-cell.level-3 { background: color-mix(in srgb,var(--brand) 65%,var(--surface)); }.heat-cell.level-4 { background: var(--brand); }
.heat-arcade { display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-top: 16px; padding-top: 14px; border-top: 1px dashed var(--line); }.heat-arcade > div:first-child { display: flex; align-items: center; gap: 10px; min-width: 0; }.heat-arcade-spark { width: 31px; height: 31px; display: grid; place-items: center; flex-shrink: 0; border-radius: 9px; background: var(--brand-weak); color: var(--brand-strong); font-size: 14px; }.heat-arcade p { margin: 0; }.heat-arcade p b,.heat-arcade p small { display: block; }.heat-arcade p b { font-size: 11px; }.heat-arcade p small { margin-top: 3px; color: var(--text-3); font-size: 9px; }.heat-arcade-games { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 6px; }.heat-arcade-games button { display: inline-flex; align-items: center; gap: 6px; min-height: 32px; padding: 5px 9px; border: 1px solid var(--line); border-radius: 99px; background: var(--surface); color: var(--text-2); font-size: 9px; transition: border-color var(--dur-1),background var(--dur-1),transform var(--dur-1); }.heat-arcade-games button > span { color: var(--brand-strong); font: 700 12px var(--font-mono); }.heat-arcade-games button i { color: var(--text-3); font-size: 9px; font-style: normal; }.heat-arcade-games button:hover { border-color: var(--brand); background: var(--brand-weak); color: var(--brand-strong); transform: translateY(-1px); }
.rank-row,.skill-rank-row { width: 100%; display: grid; grid-template-columns: minmax(85px,1fr) minmax(50px,1.3fr) 30px; align-items: center; gap: 10px; padding: 10px 0; border: none; border-top: 1px solid var(--line); background: transparent; color: var(--text); text-align: left; }.rank-row span,.skill-rank-row span { overflow: hidden; font-size: 10px; text-overflow: ellipsis; white-space: nowrap; }.rank-row i,.skill-rank-row i { height: 5px; overflow: hidden; border-radius: 99px; background: var(--surface-2); }.rank-row i em,.skill-rank-row i em { display: block; height: 100%; border-radius: inherit; background: var(--brand); }.rank-row b,.skill-rank-row b { font-size: 10px; text-align: right; }.skill-rank-row { cursor: pointer; }.skill-rank-row:hover span { color: var(--brand-strong); }
.insight-sessions { grid-column: 1 / -1; }.insight-session { width: 100%; display: flex; align-items: center; gap: 11px; padding: 13px 2px; border: none; border-top: 1px solid var(--line); background: transparent; color: var(--text); text-align: left; cursor: pointer; }.insight-session:hover { background: color-mix(in srgb,var(--brand-weak) 24%,transparent); }.session-state { width: 7px; height: 7px; flex-shrink: 0; border-radius: 50%; background: var(--text-3); }.session-state.completed { background: var(--ok); }.session-state.failed { background: var(--warn); }.session-state.running { background: var(--brand); }.session-copy { flex: 1; min-width: 0; }.session-copy b,.session-copy small,.session-copy em { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }.session-copy b { font-size: 12px; }.session-copy small { margin-top: 5px; color: var(--text-2); font-size: 10px; }.session-copy em { margin-top: 5px; color: var(--text-3); font-size: 8px; font-style: normal; }.session-count { display: flex; flex-direction: column; gap: 3px; min-width: 45px; text-align: center; }.session-count b { font-size: 15px; }.session-count small { color: var(--text-3); font-size: 8px; }.insight-session time { color: var(--text-3); font-size: 9px; white-space: nowrap; }.insight-session > i { color: var(--text-3); font-style: normal; }.latest-turn-body { display: flex; align-items: center; gap: 12px; }.latest-turn-body > div { flex: 1; min-width: 0; }.latest-turn-body b { font-size: 12px; }.latest-turn-body p { margin: 5px 0 0; overflow: hidden; color: var(--text-3); font-size: 10px; text-overflow: ellipsis; white-space: nowrap; }.latest-turn-body time { color: var(--text-3); font-size: 9px; }
.turn-detail-backdrop { position: fixed; z-index: 1000; inset: 0; display: grid; place-items: center; padding: 28px; background: rgb(20 18 16 / 42%); }.turn-detail { width: min(1080px,100%); max-height: 88vh; overflow: auto; padding: 24px; border: 1px solid var(--line); border-radius: 18px; outline: none; background: var(--surface); box-shadow: 0 24px 80px rgb(20 18 16 / 24%); }.turn-detail > header { display: flex; align-items: flex-start; justify-content: space-between; gap: 18px; }.turn-detail h2 { margin: 3px 0 0; font-size: 24px; }.turn-detail header p:last-child { margin: 7px 0 0; color: var(--text-3); font-size: 10px; }.turn-summary { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-top: 18px; padding: 12px 14px; border-radius: 10px; background: var(--surface-2); font-size: 10px; }.turn-summary b { margin-right: auto; }.turn-error { padding: 10px 12px; border-radius: 8px; background: #fde8e6; color: #c74e45; font-size: 11px; }.turn-columns { display: grid; grid-template-columns: minmax(0,1.5fr) minmax(260px,.8fr); gap: 22px; margin-top: 18px; }.turn-columns h3 { margin: 0 0 8px; font-size: 13px; }.trace-event { position: relative; display: grid; grid-template-columns: 8px 58px minmax(0,1fr) auto; align-items: flex-start; gap: 8px; padding: 10px 0; border-top: 1px solid var(--line); }.trace-dot { width: 7px; height: 7px; margin-top: 4px; border-radius: 50%; background: var(--text-3); }.trace-dot.done { background: var(--ok); }.trace-dot.tool_start,.trace-dot.tool_end,.trace-dot.round_start { background: var(--brand); }.trace-dot.error { background: var(--warn); }.trace-event time { color: var(--text-3); font-size: 8px; }.trace-event b { display: block; font-size: 10px; }.trace-event small { display: block; margin-top: 4px; color: var(--text-3); font-size: 9px; line-height: 1.5; overflow-wrap: anywhere; }.trace-event em { color: var(--text-3); font-size: 8px; font-style: normal; white-space: nowrap; }.llm-trace { display: flex; flex-direction: column; gap: 6px; padding: 12px; border-top: 1px solid var(--line); background: var(--surface-2); }.llm-trace b { font-size: 10px; }.llm-trace span,.llm-trace small { color: var(--text-3); font-size: 9px; }.llm-trace p { margin: 0; color: var(--warn); font-size: 9px; overflow-wrap: anywhere; }
.insight-kpis { gap: 0; overflow: hidden; border: 1px solid var(--line); border-radius: 14px; background: var(--surface); }.insight-kpis article { position: relative; gap: 9px; padding: 13px 15px; border: none; border-right: 1px solid var(--line); border-radius: 0; background: transparent; box-shadow: none; }.insight-kpis article:last-child { border-right: none; }.insight-kpis article > div { flex: 1; }.insight-icon { width: 27px; height: 27px; border-radius: 8px; font-size: 12px; }.insight-kpis b { margin-top: 5px; font-size: clamp(20px,1.8vw,26px); }.insight-kpis b.metric-value { font-size: clamp(13px,1.2vw,17px); }.insight-kpis small { margin-top: 5px; }.kpi-tick { position: absolute; right: 12px; bottom: 12px; width: 16px; height: 3px; border-radius: 99px; background: color-mix(in srgb,var(--brand) 25%,var(--line)); }.kpi-tick::after { display: block; width: 65%; height: 100%; border-radius: inherit; background: var(--brand); content: ''; }
.insight-grid { grid-template-columns: repeat(12,minmax(0,1fr)); gap: 12px; }.insight-grid .panel { padding: 16px; }.insight-grid .panel > header { align-items: center; margin-bottom: 12px; }.insight-grid .panel h3 { margin-top: 3px; font-size: 14px; }.insight-grid .eyebrow { margin-bottom: 0; font-size: 8px; }.insight-trend { grid-column: span 9; }.run-health { grid-column: span 3; }.heat-panel { grid-column: 1 / -1; }.usage-ranking { grid-column: span 5; }.skill-ranking { grid-column: span 4; }.hour-profile { grid-column: span 3; }.insight-sessions { grid-column: 1 / -1; }.panel-total { padding: 4px 8px; border-radius: 99px; background: var(--surface-2); color: var(--text-3) !important; font-size: 9px !important; white-space: nowrap; }
.trend-summary { display: flex; flex-wrap: wrap; gap: 8px 20px; margin: -2px 0 8px; color: var(--text-3); font-size: 9px; }.trend-summary b { margin-right: 3px; color: var(--text); font-size: 13px; }.insight-trend-chart { height: 184px; padding-top: 8px; }.insight-trend-column b { font-size: 9px; }.insight-trend-column small { font-size: 8px; }.insight-note { margin-top: 8px; font-size: 8px; }
.run-health-body { display: flex; align-items: center; gap: 18px; }.outcome-ring { width: 96px; height: 96px; display: grid; place-items: center; flex-shrink: 0; border-radius: 50%; }.outcome-ring > span { width: 70px; height: 70px; display: flex; flex-direction: column; align-items: center; justify-content: center; border-radius: 50%; background: var(--surface); }.outcome-ring b { font-size: 24px; line-height: 1; letter-spacing: -.04em; }.outcome-ring small { margin-top: 5px; color: var(--text-3); font-size: 8px; }.run-health-body ul { flex: 1; min-width: 0; margin: 0; padding: 0; list-style: none; }.run-health-body li { display: flex; align-items: center; gap: 6px; padding: 6px 0; color: var(--text-3); font-size: 9px; }.run-health-body li i { width: 6px; height: 6px; border-radius: 2px; }.run-health-body li span { flex: 1; }.run-health-body li b { color: var(--text); font-size: 11px; }.run-health dl { margin: 12px 0 0; }.run-health dl > div { padding: 8px 0; }.run-health dt { font-size: 9px; }.run-health dd { font-size: 10px; }
.heat-actions { display: flex; align-items: center; gap: 10px; }.heat-actions small { color: var(--text-3); font-size: 9px; }.heat-play { height: 29px; }.heatmap { gap: 4px; }.heat-cell { height: 20px; border-radius: 4px; }.heat-panel > footer { display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-top: 11px; padding-top: 10px; border-top: 1px solid var(--line); }.heat-legend { display: flex; align-items: center; gap: 4px; flex-shrink: 0; color: var(--text-3); font-size: 8px; }.heat-legend i { width: 11px; height: 11px; border-radius: 3px; background: var(--surface-2); }.heat-legend i.level-1 { background: color-mix(in srgb,var(--brand) 20%,var(--surface)); }.heat-legend i.level-2 { background: color-mix(in srgb,var(--brand) 40%,var(--surface)); }.heat-legend i.level-3 { background: color-mix(in srgb,var(--brand) 65%,var(--surface)); }.heat-legend i.level-4 { background: var(--brand); }.heat-arcade { flex: 1; margin: 0; padding: 0; border: none; }.heat-arcade > div:first-child { display: none; }.heat-arcade p { display: none; }.heat-arcade-games { justify-content: flex-end; }.heat-arcade-games button { min-height: 29px; padding: 4px 10px; }
.chart-empty { min-height: 158px; display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 20px; border: 1px dashed var(--line); border-radius: 10px; background: color-mix(in srgb,var(--surface-2) 45%,transparent); text-align: center; }.chart-empty > span { width: 34px; height: 34px; display: grid; place-items: center; margin-bottom: 10px; border-radius: 10px; background: var(--brand-weak); color: var(--brand-strong); font-size: 15px; }.chart-empty b { font-size: 11px; }.chart-empty small { max-width: 220px; margin-top: 5px; color: var(--text-3); font-size: 9px; line-height: 1.6; }
.rank-chart { display: flex; flex-direction: column; }.rank-row { grid-template-columns: 20px minmax(0,1fr) 30px; gap: 9px; padding: 9px 0; cursor: default; }.rank-row:first-child { border-top: none; }.rank-index { color: var(--text-3); font: 8px var(--font-mono); font-style: normal; }.rank-main { min-width: 0; }.rank-main > span { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 6px; }.rank-main > span b { overflow: hidden; color: var(--text); font-size: 10px; font-weight: 550; text-overflow: ellipsis; white-space: nowrap; }.rank-main > span em { color: var(--text-3); font-size: 8px; font-style: normal; }.rank-main > i { display: block; height: 5px; overflow: hidden; border-radius: 99px; background: var(--surface-2); }.rank-main > i em { display: block; height: 100%; border-radius: inherit; background: linear-gradient(90deg,var(--brand),color-mix(in srgb,var(--brand) 55%,#e5a44b)); }.rank-row > strong { color: var(--text); font-size: 11px; text-align: right; }
.skill-bars { height: 166px; display: flex; align-items: flex-end; gap: 8px; padding-top: 12px; }.skill-bar-item { flex: 1; min-width: 0; display: flex; flex-direction: column; align-items: center; gap: 7px; padding: 0; border: none; background: transparent; color: var(--text); cursor: pointer; }.skill-bar-track { width: min(30px,80%); height: 126px; display: flex; align-items: flex-end; overflow: hidden; border-radius: 6px 6px 3px 3px; background: var(--surface-2); }.skill-bar-track > i { position: relative; width: 100%; display: block; min-height: 5px; border-radius: inherit; background: linear-gradient(180deg,color-mix(in srgb,var(--brand) 55%,#e5a44b),var(--brand)); transition: height var(--dur-2) var(--ease-out); }.skill-bar-track > i em { position: absolute; top: 5px; left: 50%; color: #fff; font-size: 8px; font-style: normal; transform: translateX(-50%); }.skill-bar-item > b { width: 100%; overflow: hidden; color: var(--text-3); font-size: 8px; font-weight: 400; text-align: center; text-overflow: ellipsis; white-space: nowrap; }.skill-bar-item:hover .skill-bar-track > i { background: var(--brand); }.skill-bar-item:hover > b { color: var(--brand-strong); }
.hour-bars { height: 126px; display: flex; align-items: flex-end; gap: 3px; padding-top: 10px; border-bottom: 1px solid var(--line); }.hour-bars i { flex: 1; min-width: 2px; border-radius: 3px 3px 0 0; background: color-mix(in srgb,var(--brand) 34%,var(--surface-2)); transition: height var(--dur-2) var(--ease-out); }.hour-bars i.peak { background: var(--brand); }.hour-axis { display: flex; justify-content: space-between; margin-top: 5px; color: var(--text-3); font: 7px var(--font-mono); }.hour-caption { display: grid; grid-template-columns: auto 1fr; align-items: center; gap: 3px 8px; margin: 13px 0 0; }.hour-caption span { color: var(--text-3); font-size: 8px; }.hour-caption b { font-size: 12px; }.hour-caption small { grid-column: 1 / -1; color: var(--text-3); font-size: 8px; line-height: 1.5; }
.session-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 22px; }.insight-session { padding: 10px 2px; }.session-copy b { font-size: 11px; }.session-copy small { margin-top: 3px; font-size: 9px; }.session-copy em { margin-top: 3px; }.session-count b { font-size: 13px; }.insight-session time { font-size: 8px; }.latest-turn { padding: 14px 16px; }.latest-turn > header { align-items: center; margin-bottom: 8px; }.latest-turn .empty { padding: 8px; }.latest-turn-body time { font-size: 8px; }
.demo-data-chip { padding: 4px 8px; border: 1px solid color-mix(in srgb,var(--brand) 22%,var(--line)); border-radius: 99px; background: var(--brand-weak); color: var(--brand-strong); font-size: 8px; font-weight: 600; white-space: nowrap; }
.rank-main > span b { text-align: left; }.latest-turn .tag { position: static; }
@media (max-width: 1120px) { .insight-kpis { grid-template-columns: repeat(3,1fr); }.insight-kpis article:nth-child(3) { border-right: none; }.insight-kpis article:nth-child(-n+3) { border-bottom: 1px solid var(--line); }.insight-grid { grid-template-columns: repeat(6,minmax(0,1fr)); }.insight-trend { grid-column: span 6; }.run-health { grid-column: span 6; }.run-health-body { float: left; width: 45%; margin-right: 24px; }.run-health dl { margin-top: 0; }.heat-panel { grid-column: 1 / -1; }.usage-ranking { grid-column: span 3; }.skill-ranking { grid-column: span 3; }.hour-profile { grid-column: 1 / -1; }.hour-bars { height: 100px; }.hour-caption { grid-template-columns: auto auto 1fr; }.hour-caption small { grid-column: auto; }.insight-sessions { grid-column: 1 / -1; } }
@media (max-width: 820px) { .insight-grid { grid-template-columns: 1fr; }.insight-grid > .panel { grid-column: 1 / -1; }.heat-panel,.insight-sessions { grid-column: 1 / -1; }.insight-session time { display: none; }.turn-columns { grid-template-columns: 1fr; }.turn-detail-backdrop { padding: 12px; }.turn-detail { max-height: 94vh; padding: 18px; } }
@media (max-width: 560px) { .insight-kpis { grid-template-columns: 1fr 1fr; }.insight-kpis article:nth-child(3) { border-right: 1px solid var(--line); }.insight-kpis article:nth-child(2n) { border-right: none; }.insight-kpis article:nth-child(-n+4) { border-bottom: 1px solid var(--line); }.insight-kpis article { padding: 12px; }.insight-filters label,.insight-filters .filter-search { width: 100%; min-width: 0; }.insight-filters select,.insight-filters input { width: 100%; }.insight-filters .btn { flex: 1; }.insight-session { gap: 8px; }.session-grid { grid-template-columns: 1fr; }.session-count { display: none; }.run-health-body { float: none; width: 100%; margin-right: 0; }.run-health dl { margin-top: 12px; }.latest-turn-body { flex-wrap: wrap; }.latest-turn-body > div { flex-basis: calc(100% - 30px); }.latest-turn-body time { width: 100%; }.latest-turn .tag { position: static; }.trace-event { grid-template-columns: 8px minmax(0,1fr) auto; }.trace-event time { display: none; }.heat-actions { align-items: flex-end; flex-direction: column; gap: 6px; }.heat-actions small { display: none; }.heat-panel > footer { align-items: flex-start; flex-direction: column; gap: 10px; }.heat-arcade { width: 100%; }.heat-arcade-games { width: 100%; justify-content: flex-start; }.heat-arcade-games button { flex: 1; justify-content: center; white-space: nowrap; }.heat-arcade-games button i { display: none; }.hour-caption { grid-template-columns: auto 1fr; }.hour-caption small { grid-column: 1 / -1; }.skill-bars { gap: 5px; }.skill-bar-item > b { font-size: 7px; }.demo-data-chip { display: none; } }
@media (max-width: 820px) { .dash-grid,.dash-grid.lower,.asset-grid,.workspace-grid,.agent-layout { grid-template-columns: 1fr; }.skill-grid,.goal-grid { grid-template-columns: 1fr 1fr; }.source-content { justify-content: center; } }
@media (max-width: 1120px) { .command-grid { grid-template-columns: minmax(0,1.25fr) minmax(260px,.85fr); }.chart-legend { max-width: 48%; }.employee-grid,.organization-grid { grid-template-columns: 1fr 1fr; } }
@media (max-width: 820px) { .command-head { align-items: flex-start; flex-direction: column; }.command-actions { width: 100%; flex-wrap: wrap; }.command-actions small { margin-right: auto; }.command-grid { grid-template-columns: 1fr; grid-template-areas: "volume" "source" "feed" "task"; }.message-kpi-grid { grid-template-columns: 1fr 1fr; }.chart-legend { max-width: 60%; }.command-bottom { grid-template-columns: 1fr; }.extension-grid { grid-template-columns: 1fr 1fr; }.employee-command { align-items: flex-start; flex-wrap: wrap; }.employee-command .btn { margin-left: 53px; } }
@media (max-width: 560px) { .kpi-grid,.flow-grid,.skill-grid,.goal-grid { grid-template-columns: 1fr 1fr; }.source-content { flex-direction: column; }.inline-form label { width: 100%; }.automation-card { flex-wrap: wrap; }.automation-card > div { flex-basis: 70%; }.panel { padding: 15px; }.message-kpi-grid,.employee-kpis { grid-template-columns: 1fr 1fr; }.command-actions small { width: 100%; }.command-actions .btn { flex: 1; }.volume-chart { gap: 7px; padding-inline: 2px; }.chart-legend { display: none; }.source-content { min-height: auto; }.employee-grid,.organization-grid,.extension-grid { grid-template-columns: 1fr; }.employee-tabs { width: 100%; overflow-x: auto; }.employee-tabs button { flex: 1; white-space: nowrap; }.health-name { width: 95px; }.health-row { flex-wrap: wrap; }.health-track { min-width: 120px; }.workitem-row time { display: none; }.extension-toolbar { align-items: stretch; flex-direction: column; }.extension-toolbar span { text-align: right; } }
@media (max-width: 1120px) { .automation-layout { grid-template-columns: 1fr; }.automation-editor { position: static; }.knowledge-source-grid { grid-template-columns: 1fr; } }
@media (max-width: 700px) { .automation-card { grid-template-columns: auto minmax(0,1fr); }.automation-actions { grid-column: 1 / -1; justify-content: flex-start; max-width: none; } }
.workflow-tabs { display: flex; gap: 5px; width: fit-content; margin-bottom: 16px; padding: 4px; border: 1px solid var(--line); border-radius: 11px; background: var(--surface); }.workflow-tabs button { display: flex; align-items: center; gap: 7px; padding: 8px 18px; border: 0; border-radius: 8px; background: transparent; color: var(--text-3); font: inherit; font-size: 11px; cursor: pointer; }.workflow-tabs button span { font-size: 14px; }.workflow-tabs button.on { background: var(--brand-weak); color: var(--brand-strong); font-weight: 700; }.builder-heading { margin-top: 4px; }.builder-heading h3 { margin: 4px 0 0; font-size: 19px; }
@media (max-width: 1120px) { .builder-templates { grid-template-columns: 1fr; } }
@media (max-width: 560px) { .builder-templates em { display: none; }.employee-form-grid { grid-template-columns: 1fr; }.knowledge-source { align-items: flex-start; flex-wrap: wrap; }.knowledge-source > div { flex-basis: calc(100% - 50px); }.automation-editor { padding: 15px; }.choice { align-items: flex-start !important; }.choice small { margin-left: 0; } }
@media (prefers-reduced-motion: reduce) { .spinner { animation: none; }.skill-grid button { transition: none; } }
</style>
