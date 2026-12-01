import { demoRequest, demoChatStream, demoUpload } from './demo.js'

const HEADERS = { 'Content-Type': 'application/json' }
export const IS_DEMO = import.meta.env.VITE_SITES_DEMO === '1'

async function request(path, opts = {}) {
  if (IS_DEMO) return demoRequest(path, opts)
  const res = await fetch('/api' + path, opts)
  if (!res.ok) {
    let detail = ''
    try { detail = (await res.json()).detail || '' } catch { /* 使用状态码 */ }
    throw new Error(detail ? `${res.status} ${detail}` : `${res.status} ${path}`)
  }
  return res
}

async function api(path, opts = {}) {
  return (await request(path, opts)).json()
}

export const get = (p) => api(p)
export const put = (p, body) => api(p, { method: 'PUT', headers: HEADERS, body: JSON.stringify(body || {}) })
export const del = (p) => api(p, { method: 'DELETE' })
export const post = (p, body) => api(p, { method: 'POST', headers: HEADERS, body: JSON.stringify(body || {}) })
export function notifyConversationsChanged() {
  window.dispatchEvent(new Event('fi-conversations-changed'))
}

/** SSE/NDJSON 流式对话 */
export async function* chatStream(message, {
  sessionId = 'legacy', signal, model = '', reasoningEffort = '', attachmentIds = [], skillId = '', channel = ''
} = {}) {
  if (IS_DEMO) {
    yield* demoChatStream(message, { sessionId, signal, model, reasoningEffort, attachmentIds, skillId, channel })
    return
  }
  const res = await fetch('/api/chat', {
    method: 'POST', headers: HEADERS, signal,
    body: JSON.stringify({
      message, session_id: sessionId, model,
      reasoning_effort: reasoningEffort, attachment_ids: attachmentIds,
      skill_id: skillId, channel
    })
  })
  if (!res.ok) throw new Error(`${res.status} /api/chat`)
  const reader = res.body.getReader()
  const dec = new TextDecoder('utf-8')
  let buf = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buf += dec.decode(value, { stream: true })
    let i
    while ((i = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, i).trim()
      buf = buf.slice(i + 1)
      if (line) {
        try { yield JSON.parse(line) } catch { /* 忽略残行 */ }
      }
    }
  }
}

export const chatSessions = () => get('/chat/sessions')
export const createChatSession = (title = '新对话') => post('/chat/sessions', { title })
export const renameChatSession = (id, title) => put(`/chat/sessions/${encodeURIComponent(id)}`, { title })
export const reorderChatSessions = (ids) => put('/chat/sessions/order', { ids })
export const deleteChatSession = (id) => del(`/chat/sessions/${encodeURIComponent(id)}`)
export const chatSessionMessages = (id) => get(`/chat/sessions/${encodeURIComponent(id)}/messages`)
export const runWorkflow = (id, sessionId = '') => post(`/workflows/${encodeURIComponent(id)}/execute`, { session_id: sessionId })
export const workflowTemplates = () => get('/workflow-builder/templates')
export const customWorkflows = () => get('/workflow-builder')
export const saveCustomWorkflow = (body, id = null) => id
  ? put(`/workflow-builder/${id}`, body) : post('/workflow-builder', body)
export const removeCustomWorkflow = (id) => del(`/workflow-builder/${id}`)
export const modelCatalog = () => get('/models')
export const testModel = (model = '', draft = {}) => post('/models/test', { model, ...draft })
export const listProviders = () => get('/providers')
export const providerPresets = () => get('/providers/presets')
export const discoverModels = (body) => post('/providers/discover', body)
export const saveProvider = (body, id = null) => id
  ? put(`/providers/${encodeURIComponent(id)}`, body)
  : post('/providers', body)
export const defaultProvider = (id) => post(`/providers/${encodeURIComponent(id)}/default`)
export const deleteProvider = (id) => del(`/providers/${encodeURIComponent(id)}`)
export const workbenchData = () => get('/workbench')
export const workbenchInsights = (params = {}) => {
  const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== '' && value != null))
  return get(`/workbench/insights?${query}`)
}
export const workbenchTurn = (id) => get(`/workbench/turns/${encodeURIComponent(id)}`)
export const skillCatalog = () => get('/skills')
export const cancelChat = (requestId) => post(`/chat/cancel/${encodeURIComponent(requestId)}`)
export const externalApps = () => get('/external-apps')
export const launchExternalApp = (key, confirm = true) => post(`/external-apps/${encodeURIComponent(key)}/launch`, { confirm })
export const externalAppConfiguration = (key) => get(`/external-apps/${encodeURIComponent(key)}/configuration`)
export const agentPresets = () => get('/agents/presets')
export const knowledgeSources = () => get('/knowledge/sources')
export const addKnowledgeSource = (body) => post('/knowledge/sources', body)
export const syncKnowledgeSource = (id) => post(`/knowledge/sources/${id}/sync`)
export const removeKnowledgeSource = (id) => del(`/knowledge/sources/${id}`)
export const knowledgeTree = (q = '') => get(`/knowledge/tree?q=${encodeURIComponent(q)}`)
export const knowledgeItem = (id) => get(`/knowledge/items/${id}`)
export const listDrafts = () => get('/drafts')
export const listAssets = () => get('/assets')
export const browseWorkspace = (id, path = '.') => get(`/workspaces/${encodeURIComponent(id)}/browse?path=${encodeURIComponent(path)}`)
export const readWorkspaceFile = (id, path) => get(`/workspaces/${encodeURIComponent(id)}/read?path=${encodeURIComponent(path)}`)
export const listConnectors = () => get('/connectors')
export const listSubscriptions = () => get('/subscriptions')
export const conversationSummary = ({ channel, conv, account = '', force = false }) => {
  const params = new URLSearchParams({ channel, conv })
  if (account) params.set('account', account)
  if (force) params.set('force', 'true')
  return get(`/conversations/summary?${params}`)
}
export const refreshConversationSummary = (body) => post('/conversations/summary', body)
export const runTriage = (body = {}) => post('/triage/run', body)
export const triageStatus = () => get('/triage/status')
export const ragSearch = (params = {}) => {
  const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== '' && value != null))
  return get(`/rag/search?${query}`)
}
export const ragStats = () => get('/rag/stats')
export const ragReindex = (force = false) => post('/rag/reindex', { force })

export async function siteRequest(path, opts = {}) {
  const res = await fetch(`/functions/v1/app/api/site${path}`, {
    credentials: 'same-origin',
    cache: 'no-store',
    ...opts,
    headers: { 'Content-Type': 'application/json', ...(opts.headers || {}) },
  })
  if (!res.ok) {
    let detail = ''
    try {
      const payload = await res.json()
      detail = payload?.error?.message || payload?.error?.code || payload?.detail || ''
    } catch { /* 使用状态码 */ }
    const error = new Error(detail ? `${res.status} ${detail}` : `${res.status} ${path}`)
    error.status = res.status
    throw error
  }
  return res
}

export const siteApi = async (path, opts = {}) => (await siteRequest(path, opts)).json()
export const siteSession = () => siteApi('/session')
export const siteIdentity = async () => {
  const res = await fetch('/__qoder_auth/me', { credentials: 'same-origin', cache: 'no-store' })
  if (res.status === 401) return null
  if (!res.ok) throw new Error(`${res.status} 账号状态读取失败`)
  return res.json()
}
export const siteLoginUrl = (returnPath = '/connectors') =>
  `/__qoder_auth/start?return_path=${encodeURIComponent(returnPath)}`
export const saveSiteFeishuApp = body => siteApi('/feishu/app', { method: 'PUT', body: JSON.stringify(body) })
export const clearSiteFeishuApp = () => siteApi('/feishu/app', { method: 'DELETE' })
export const startSiteFeishu = () => siteApi('/feishu/oauth/start', { method: 'POST', body: '{}' })
export const disconnectSiteFeishu = () => siteApi('/feishu', { method: 'DELETE' })
export const siteFeishuChats = () => siteApi('/feishu/chats')
export const updateSiteFeishuChat = (id, body) => siteApi(`/feishu/chats/${encodeURIComponent(id)}`, {
  method: 'PATCH', body: JSON.stringify(body),
})
export const syncSiteFeishu = (loadOlder = false) => siteApi('/feishu/sync', {
  method: 'POST', body: JSON.stringify({ load_older: loadOlder }),
})
export const siteFeishuMessages = (chatId, offset = 0) => siteApi(
  `/feishu/messages?${new URLSearchParams({ chat_id: chatId, limit: '50', offset: String(offset) })}`,
)

export const listSchedule = () => get('/schedule')
export const confirmSchedule = (id) => post(`/schedule/${encodeURIComponent(id)}/confirm`)
export const dismissSchedule = (id) => post(`/schedule/${encodeURIComponent(id)}/dismiss`)
export const listAutomations = () => get('/automations')
export const saveAutomation = (body, id = null) => id ? put(`/automations/${id}`, body) : post('/automations', body)
export const toggleAutomation = (id) => post(`/automations/${id}/toggle`)
export const runAutomation = (id) => post(`/automations/${id}/run`)
export const automationHistory = (id) => get(`/automations/${id}/history`)
export const removeAutomation = (id) => del(`/automations/${id}`)
export const listGoals = () => get('/goals')
export const saveGoal = (body, id = null) => id ? put(`/goals/${id}`, body) : post('/goals', body)
export const removeGoal = (id) => del(`/goals/${id}`)
export const searchKnowledge = (q = '') => get(`/knowledge?q=${encodeURIComponent(q)}`)
export const knowledgeDocument = (id) => get(`/knowledge/${encodeURIComponent(id)}`)
export const saveKnowledge = (body) => post('/knowledge', body)
export const removeKnowledge = (id) => del(`/knowledge/${id}`)
export const listAgentProfiles = () => get('/agents')
export const saveAgentProfile = (body, id = null) => id ? put(`/agents/${id}`, body) : post('/agents', body)
export const removeAgentProfile = (id) => del(`/agents/${id}`)
export const runAgentProfile = (id, prompt) => post(`/agents/${id}/run`, { prompt })
export const agentRuns = (id) => get(`/agents/${id}/runs`)
export const serviceHealth = () => get('/health')
export const listWorkspaces = () => get('/workspaces')
export const chooseWorkspace = () => post('/workspaces/choose', { confirm: true })
export const grantWorkspace = (path, access = 'read') => post('/workspaces', { path, access, confirm: true })
export const setWorkspaceAccess = (id, access) => post(`/workspaces/${id}/access`, { access, confirm: true })
export const removeWorkspace = (id) => post(`/workspaces/${id}/delete`)

export async function listTodos(status = 'open', limit = 100, offset = 0) {
  const res = await request(`/todos?status=${encodeURIComponent(status)}&limit=${limit}&offset=${offset}`)
  const items = await res.json()
  return {
    items,
    total: Number(res.headers.get('X-Total-Count') || 0),
    openCount: Number(res.headers.get('X-Open-Count') || 0),
    doneCount: Number(res.headers.get('X-Done-Count') || 0)
  }
}
export const createTodo = (text, quadrant = '') => post('/todos', { text, quadrant })
export const updateTodo = (id, changes) => api(`/todos/${id}`, { method: 'PATCH', headers: HEADERS, body: JSON.stringify(changes) })
export const deleteTodo = (id) => api(`/todos/${id}`, { method: 'DELETE' })
export const listWorkTasks = () => get('/work/tasks')
export const workTaskDetail = (id) => get(`/work/tasks/${encodeURIComponent(id)}`)
export const authorizeWorkTask = (id) => post(`/work/tasks/${encodeURIComponent(id)}/authorize`)
export const reviewWorkTask = (id, decision, note = '') => post(`/work/tasks/${encodeURIComponent(id)}/review`, { decision, note })
export const cancelWorkTask = (id) => post(`/work/tasks/${encodeURIComponent(id)}/cancel`)
export const pendingApprovals = () => get('/approvals/pending')
export const decideApproval = (id, decision) => post(`/approvals/${id}/decision`, { decision })

export async function uploadChatFiles(sessionId, files) {
  if (IS_DEMO) return demoUpload(sessionId, [...files])
  try {
    await serviceHealth()
  } catch {
    throw new Error('本地服务未连接，请确认后端已在 8765 端口启动')
  }
  const form = new FormData()
  form.append('session_id', sessionId)
  for (const file of files) form.append('files', file, file.webkitRelativePath || file.name)
  let res
  try {
    res = await fetch('/api/chat/uploads', { method: 'POST', body: form })
  } catch {
    throw new Error('上传连接中断，请确认本地服务仍在运行后重试')
  }
  if (!res.ok) {
    let detail = ''
    try { detail = (await res.json()).detail || '' } catch { /* 使用状态码 */ }
    throw new Error(detail || `${res.status} 上传失败`)
  }
  return res.json()
}

export const deleteChatUploads = (sessionId, ids) => post('/chat/uploads/delete', { session_id: sessionId, ids })

export const GROUP_LABEL = { todo: '待办', schedule: '日程', notice: '通知', important: '重要', chatter: '闲聊' }
export const GROUP_CLASS = { todo: 'grp-todo', schedule: 'grp-schedule', notice: 'grp-notice', important: 'grp-important', chatter: 'grp-chatter' }
export const CH_CLASS = { wechat: 'ch-wechat', feishu: 'ch-feishu', dingtalk: 'ch-dingtalk', email: 'ch-email', qq: 'ch-qq' }
export const CHANNEL_META = [
  { key: 'wechat', label: '微信' },
  { key: 'qq', label: 'QQ' },
  { key: 'feishu', label: '飞书' },
  { key: 'email', label: 'QQ邮箱' },
  { key: 'dingtalk', label: '钉钉' }
]

export function conversationGroupKey(c) {
  return c.channel_key === 'email' ? `email:${c.provider_key || 'other'}` : c.channel_key
}

export function groupConversations(convs, emailAccounts = []) {
  const groups = CHANNEL_META.filter(c => c.key !== 'email').map(meta => {
    const items = convs.filter(c => c.channel_key === meta.key)
    return { ...meta, channel: meta.key, items, important: items.reduce((n, c) => n + (c.important || 0), 0) }
  }).filter(g => g.items.length)

  const accounts = new Map(emailAccounts.map(a => [a.account_key, a]))
  const emailGroups = new Map()
  for (const c of convs.filter(c => c.channel_key === 'email')) {
    const account = accounts.get(c.account_key)
    const providerKey = c.provider_key || account?.provider_key || 'other'
    const provider = c.provider || account?.provider || '其他邮箱'
    const key = `email:${providerKey}`
    let group = emailGroups.get(key)
    if (!group) {
      group = { key, channel: 'email', label: provider, title: provider, items: [], important: 0 }
      emailGroups.set(key, group)
    }
    group.items.push(c)
    group.important += c.important || 0
  }
  groups.push(...emailGroups.values())

  const known = new Set(CHANNEL_META.map(c => c.key))
  convs.filter(c => !known.has(c.channel_key)).forEach(c => {
    let group = groups.find(g => g.channel === c.channel_key)
    if (!group) {
      group = { key: c.channel_key, channel: c.channel_key, label: c.channel_key, items: [], important: 0 }
      groups.push(group)
    }
    group.items.push(c)
    group.important += c.important || 0
  })
  const order = { wechat: 0, qq: 1, feishu: 2, email: 3, dingtalk: 4 }
  groups.sort((a, b) => (order[a.channel] ?? 99) - (order[b.channel] ?? 99))
  return groups
}

export function fmtTime(ts) {
  return ts ? ts.slice(11, 16) : ''
}
export function fmtDate(ts) {
  return ts ? ts.slice(5, 10) : ''
}

export function senderDisplayName(message) {
  const sender = String(message?.sender || '').trim()
  if (!sender || sender === 'member' || /^(ou_|on_|cli_)/.test(sender)) {
    return message?.sender_id || '未知发送人'
  }
  return sender
}

export function senderInitial(message) {
  return senderDisplayName(message).slice(0, 1)
}

const EMAIL_WEBMAIL = [
  { match: ['gmail.com'], label: 'Gmail', url: 'https://mail.google.com/mail/u/0/' },
  { match: ['outlook.', 'office365', 'hotmail.'], label: 'Outlook', url: 'https://outlook.office.com/mail/' },
  { match: ['qq.com', 'foxmail.com'], label: 'QQ邮箱', url: 'https://mail.qq.com/' },
  { match: ['163.com'], label: '163邮箱', url: 'https://mail.163.com/' },
  { match: ['126.com'], label: '126邮箱', url: 'https://mail.126.com/' },
  { match: ['yeah.net'], label: 'Yeah.net', url: 'https://mail.yeah.net/' },
  { match: ['aliyun.com'], label: '阿里邮箱', url: 'https://mail.aliyun.com/' },
  { match: ['sina.', 'sina.cn'], label: '新浪邮箱', url: 'https://mail.sina.com.cn/' },
  { match: ['icloud.com', 'me.com', 'mac.com'], label: 'iCloud邮箱', url: 'https://www.icloud.com/mail/' }
]

function emailSource(m) {
  const parts = String(m.dedup_key || '').split(':')
  const host = (parts[1] || '').toLowerCase()
  const uid = parts.at(-1) || ''
  const subject = String(m.text || '').split(/\r?\n/)[0].replace(/^subject\s*[:：]\s*/i, '').slice(0, 120)
  const provider = EMAIL_WEBMAIL.find(p => p.match.some(x => host.includes(x)))
  let url = provider?.url || ''
  if (provider?.label === 'Gmail') {
    url += `#search/${encodeURIComponent(subject ? `subject:"${subject}"` : 'in:anywhere')}`
  } else if (provider?.label === 'Outlook' && subject) {
    url += `search?q=${encodeURIComponent(subject)}`
  }
  return { url, ref: uid, label: provider?.label || '网页邮箱', supported: !!url }
}

export function messageSource(m) {
  const dedup = String(m.dedup_key || '')
  if (dedup.startsWith('seed:') || dedup.startsWith('inj:')) {
    return { url: '', ref: '', label: '演示消息', supported: false }
  }
  if (m.channel_key === 'feishu' && m.conv_key) {
    return {
      url: `https://applink.feishu.cn/client/chat/open?openChatId=${encodeURIComponent(m.conv_key)}`,
      ref: dedup.startsWith('feishu:') ? dedup.slice(7) : '',
      label: '飞书会话',
      supported: true
    }
  }
  if (m.channel_key === 'email') return emailSource(m)
  if (dedup.startsWith('seed:')) {
    return { url: '', ref: '', label: '演示消息', supported: false }
  }
  const label = { wechat: '微信', qq: 'QQ', dingtalk: '钉钉' }[m.channel_key] || m.channel_key
  return { url: '', ref: dedup, label, supported: false }
}

async function copyText(text) {
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text)
    return
  }
  const input = document.createElement('textarea')
  input.value = text
  input.style.position = 'fixed'
  input.style.opacity = '0'
  document.body.appendChild(input)
  input.select()
  document.execCommand('copy')
  input.remove()
}

export async function openMessageSource(m) {
  const source = messageSource(m)
  if (source.url) window.open(source.url, '_blank', 'noopener,noreferrer')
  let copied = false
  if (source.ref) {
    try {
      await copyText(source.ref)
      copied = true
    } catch { /* 剪贴板不可用时保留页面提示 */ }
  }
  if (source.supported) {
    if (m.channel_key === 'feishu') {
      return `已打开飞书唤起页，请点击页面中的“立即打开”${copied ? '；会话定位信息已复制' : ''}`
    }
    return `已打开${source.label}${copied ? '，定位信息已复制' : ''}`
  }
  return `${source.label}暂未开放单条消息深链${copied ? '，已复制定位信息' : ''}`
}
