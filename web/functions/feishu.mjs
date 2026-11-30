const OPEN = 'https://open.feishu.cn/open-apis'
const ACCOUNTS = 'https://accounts.feishu.cn'
const SCOPES = 'offline_access im:chat:readonly im:message:readonly im:message.group_msg:get_as_user contact:user.base:readonly'

export class FeishuError extends Error {
  constructor(code, status = 502) {
    super(code)
    this.code = code
    this.status = status
  }
}

async function requestJson(url, options = {}, token = '') {
  let response
  try {
    response = await fetch(url, {
      ...options,
      signal: AbortSignal.timeout(20000),
      headers: {
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    })
  } catch {
    throw new FeishuError('feishu_unavailable', 503)
  }
  const text = await response.text()
  if (text.length > 2_000_000) throw new FeishuError('feishu_response_too_large')
  let payload
  try {
    payload = JSON.parse(text)
  } catch {
    throw new FeishuError('feishu_invalid_response')
  }
  if (!response.ok || payload.code !== undefined && payload.code !== 0 || payload.error) {
    const code = Number(payload.code)
    if (code === 99991663 || code === 99991664 || response.status === 401) {
      throw new FeishuError('feishu_reauth_required', 401)
    }
    if (code === 99991672) throw new FeishuError('feishu_contact_permission_missing')
    if (code === 41050) throw new FeishuError('feishu_contact_scope_restricted')
    throw new FeishuError('feishu_request_failed')
  }
  return payload.data || payload
}

export function authorizeUrl(appId, redirectUri, state, challenge) {
  const query = new URLSearchParams({
    client_id: appId,
    response_type: 'code',
    redirect_uri: redirectUri,
    scope: SCOPES,
    state,
    code_challenge: challenge,
    code_challenge_method: 'S256',
  })
  return `${ACCOUNTS}/open-apis/authen/v1/authorize?${query}`
}

export function exchangeCode(appId, appSecret, code, redirectUri, verifier) {
  return requestJson(`${ACCOUNTS}/oauth/v3/token`, {
    method: 'POST',
    body: JSON.stringify({
      grant_type: 'authorization_code',
      client_id: appId,
      client_secret: appSecret,
      code,
      redirect_uri: redirectUri,
      code_verifier: verifier,
    }),
  })
}

export function refreshUserToken(appId, appSecret, refreshToken) {
  return requestJson(`${ACCOUNTS}/oauth/v3/token`, {
    method: 'POST',
    body: JSON.stringify({
      grant_type: 'refresh_token',
      client_id: appId,
      client_secret: appSecret,
      refresh_token: refreshToken,
    }),
  })
}

export const userInfo = token => requestJson(`${OPEN}/authen/v1/user_info`, {}, token)

export async function listChats(token) {
  const chats = []
  let pageToken = ''
  const seen = new Set()
  for (let page = 0; page < 5; page += 1) {
    const query = new URLSearchParams({ page_size: '100' })
    if (pageToken) query.set('page_token', pageToken)
    const data = await requestJson(`${OPEN}/im/v1/chats?${query}`, {}, token)
    for (const item of data.items || []) {
      if (item.chat_id) chats.push({
        chat_id: String(item.chat_id),
        chat_name: String(item.name || '未命名群聊').slice(0, 200),
        chat_type: String(item.chat_type || 'group').slice(0, 40),
      })
    }
    if (!data.has_more || !data.page_token || seen.has(data.page_token)) break
    seen.add(data.page_token)
    pageToken = data.page_token
  }
  return chats
}

export function listMessages(token, chatId, { pageToken = '', startTime = 0 } = {}) {
  const query = new URLSearchParams({
    container_id_type: 'chat',
    container_id: chatId,
    page_size: '50',
    sort_type: 'ByCreateTimeDesc',
  })
  if (pageToken) query.set('page_token', pageToken)
  else if (startTime) query.set('start_time', String(startTime))
  return requestJson(`${OPEN}/im/v1/messages?${query}`, {}, token)
}

export async function chatMembers(token, chatId) {
  const names = new Map()
  let pageToken = ''
  const seen = new Set()
  for (let page = 0; page < 5; page += 1) {
    const query = new URLSearchParams({ page_size: '100' })
    if (pageToken) query.set('page_token', pageToken)
    const data = await requestJson(`${OPEN}/im/v1/chats/${encodeURIComponent(chatId)}/members?${query}`, {}, token)
    for (const member of data.items || []) {
      const id = member.member_id
      const values = typeof id === 'string' ? [id] : [id?.open_id, id?.user_id, id?.union_id]
      for (const value of values) if (value && member.name) names.set(String(value), String(member.name).slice(0, 120))
    }
    if (!data.has_more || !data.page_token || seen.has(data.page_token)) break
    seen.add(data.page_token)
    pageToken = data.page_token
  }
  return names
}

export const userProfile = (token, userId) => requestJson(
  `${OPEN}/contact/v3/users/${encodeURIComponent(userId)}?user_id_type=open_id`,
  {},
  token,
)

function decodeContent(value) {
  let current = value
  for (let i = 0; i < 2 && typeof current === 'string'; i += 1) {
    try { current = JSON.parse(current) } catch { return current }
  }
  return current
}

function collectText(value, depth = 0) {
  if (depth > 8) return []
  if (typeof value === 'string') return [value]
  if (Array.isArray(value)) return value.flatMap(item => collectText(item, depth + 1)).slice(0, 200)
  if (!value || typeof value !== 'object') return []
  const parts = []
  for (const key of ['title', 'text', 'content', 'content_v2', 'elements', 'fields', 'value', 'name']) {
    if (key in value) parts.push(...collectText(value[key], depth + 1))
  }
  if (parts.length) return parts
  const skipped = new Set(['style', 'url', 'image_key', 'template', 'fallback', 'width', 'size', 'tag'])
  for (const [key, item] of Object.entries(value)) if (!skipped.has(key)) parts.push(...collectText(item, depth + 1))
  return parts.slice(0, 200)
}

function cleanText(value) {
  return String(value || '')
    .replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi, '')
    .replace(/<style\b[^>]*>[\s\S]*?<\/style>/gi, '')
    .replace(/<br\s*\/?>/gi, '\n')
    .replace(/<\/(?:p|div|li|h[1-6]|tr|blockquote|section|article)>/gi, '\n')
    .replace(/<[^>]+>/g, '')
    .replace(/&nbsp;/gi, ' ')
    .replace(/&lt;/gi, '<')
    .replace(/&gt;/gi, '>')
    .replace(/&amp;/gi, '&')
    .replace(/&quot;/gi, '"')
    .replace(/&#39;/gi, "'")
    .replace(/[\t \u00a0]+/g, ' ')
    .split('\n').map(line => line.trim()).join('\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
    .slice(0, 8000)
}

function collectLinks(value, output = [], depth = 0) {
  if (depth > 8 || output.length >= 20) return output
  if (Array.isArray(value)) {
    for (const item of value) collectLinks(item, output, depth + 1)
  } else if (value && typeof value === 'object') {
    for (const [key, item] of Object.entries(value)) {
      if ((key === 'url' || key === 'href' || key === 'link') && typeof item === 'string') {
        try {
          const url = new URL(item)
          if (url.protocol === 'https:') output.push(url.href.slice(0, 1000))
        } catch { /* 忽略非链接字段 */ }
      } else collectLinks(item, output, depth + 1)
    }
  }
  return output
}

export function parseMessage(item, selfId, memberNames) {
  const content = decodeContent(item.body?.content || item.body?.content_v2 || '{}')
  let text = cleanText(collectText(content).join(' '))
  const mentions = Array.isArray(item.mentions) ? item.mentions.slice(0, 30) : []
  const mentionNames = new Map()
  let mentionsAll = false
  let mentionsSelf = false
  for (const mention of mentions) {
    const id = mention.id
    const idValue = typeof id === 'string' ? id : id?.open_id || id?.user_id || ''
    const key = String(mention.key || '')
    const name = String(mention.name || '').slice(0, 120)
    if (idValue && name) {
      mentionNames.set(String(idValue), name)
      memberNames.set(String(idValue), name)
    }
    if (key === '@_all' || idValue === 'all' || name === '所有人') mentionsAll = true
    if (selfId && idValue === selfId) mentionsSelf = true
    if (key) text = text.split(key).join(name ? `@${name}` : '@用户')
  }
  text = cleanText(text.replaceAll('@_all', '@所有人').replace(/@_user_\d+/g, '@用户'))
  const sender = item.sender || {}
  const senderId = String(sender.id || '')
  return {
    message_id: String(item.message_id || ''),
    chat_id: String(item.chat_id || ''),
    msg_type: String(item.msg_type || item.body?.msg_type || 'text').slice(0, 40),
    create_time: Number(item.create_time || 0),
    sender_id: senderId,
    sender_name: memberNames.get(senderId) || String(sender.name || senderId || '系统消息').slice(0, 120),
    sender_type: String(sender.sender_type || ''),
    text,
    mentions_all: mentionsAll,
    mentions_self: mentionsSelf,
    links: [...new Set(collectLinks(content))],
    mentions: mentions.map(mention => ({
      key: String(mention.key || '').slice(0, 100),
      name: String(mention.name || '').slice(0, 120),
      id: typeof mention.id === 'string' ? mention.id : String(mention.id?.open_id || mention.id?.user_id || ''),
    })),
  }
}
