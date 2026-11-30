import * as defaultProvider from './feishu.mjs'
import { decryptJson, encryptJson, randomToken, sha256 } from './crypto.mjs'

const DEFAULT_ORIGIN = 'https://focusin-demo-cchle9fsiu4.qoder.zone'
const IMPORTANT_PATTERN = /待办|截止|紧急|评审|通知|日程|会议|验收|风险|阻塞/i

export function application({ db, requireUser, BackendError, config = {}, provider = defaultProvider }) {
  const fail = (code, status = 400) => { throw new BackendError(code, status) }
  const rows = result => {
    if (result.error) fail(result.error.code || 'database_error', result.error.status || 503)
    return result.data
  }
  const uuid = value => typeof value === 'string' && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value)
  const origin = () => String(config.publicOrigin || DEFAULT_ORIGIN).replace(/\/$/, '')
  const callbackUrl = () => `${origin()}/functions/v1/app/api/site/feishu/oauth/callback`
  const configured = () => Boolean(config.tokenKey)
  const requireConfig = () => { if (!configured()) fail('service_not_configured', 503) }
  const publicUser = user => user ? { id: user.id, name: user.name || '', picture: user.picture || '' } : null
  const safeAvatar = value => {
    try {
      const url = new URL(value || '')
      return url.protocol === 'https:' ? url.href.slice(0, 1000) : ''
    } catch { return '' }
  }
  const cleanKeywords = value => {
    if (!Array.isArray(value)) fail('invalid_input')
    const keywords = [...new Set(value.map(item => String(item).trim().slice(0, 50)).filter(Boolean))]
    if (keywords.length > 20 || value.some(item => String(item).length > 50)) fail('invalid_input')
    return keywords
  }
  const tokenBundle = data => {
    const expiresIn = Number(data.expires_in)
    if (!data.access_token || !Number.isFinite(expiresIn) || expiresIn <= 0) fail('feishu_invalid_response', 502)
    return {
      access_token: String(data.access_token),
      refresh_token: String(data.refresh_token || ''),
      expires_in: expiresIn,
    }
  }
  const encryptTokens = bundle => encryptJson(config.tokenKey, bundle)

  async function input(request) {
    if (!request.headers.get('content-type')?.startsWith('application/json')) fail('invalid_input')
    const reader = request.body?.getReader()
    if (!reader) return {}
    let size = 0
    const chunks = []
    try {
      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        size += value.length
        if (size > 8192) { await reader.cancel(); fail('payload_too_large', 413) }
        chunks.push(value)
      }
    } finally { reader.releaseLock() }
    const bytes = new Uint8Array(size)
    let offset = 0
    for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.length }
    try { return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes)) }
    catch { fail('invalid_input') }
  }

  async function connectionFor(user) {
    const found = rows(await db.from('account_connections')
      .select('id,owner_id,provider_user_id,display_name,avatar_url,token_cipher,token_nonce,access_expires_at,last_sync_at')
      .eq('owner_id', user.id).eq('provider', 'feishu').limit(1))
    return found?.[0] || null
  }

  async function feishuAppFor(user) {
    const found = rows(await db.from('feishu_app_credentials').select('credential_cipher,credential_nonce')
      .eq('owner_id', user.id).limit(1))
    const row = found?.[0]
    if (!row) return null
    let credentials
    try { credentials = await decryptJson(config.tokenKey, row.credential_cipher, row.credential_nonce) }
    catch { fail('feishu_app_reconfigure_required', 409) }
    if (!credentials?.app_id || !credentials?.app_secret) fail('feishu_app_reconfigure_required', 409)
    return credentials
  }

  async function requireFeishuApp(user) {
    const credentials = await feishuAppFor(user)
    if (!credentials) fail('feishu_app_not_configured', 409)
    return credentials
  }

  async function validToken(user, connection) {
    let bundle
    try {
      bundle = await decryptJson(config.tokenKey, connection.token_cipher, connection.token_nonce)
    } catch { fail('feishu_reauth_required', 401) }
    if (!bundle.access_token) fail('feishu_reauth_required', 401)
    if (Date.parse(connection.access_expires_at) > Date.now() + 60_000) return bundle
    if (!bundle.refresh_token) fail('feishu_reauth_required', 401)
    const credentials = await requireFeishuApp(user)
    let refreshed
    try {
      refreshed = tokenBundle(await provider.refreshUserToken(credentials.app_id, credentials.app_secret, bundle.refresh_token))
    } catch (error) {
      if (error instanceof provider.FeishuError) throw error
      fail('feishu_unavailable', 503)
    }
    if (!refreshed.access_token) fail('feishu_reauth_required', 401)
    const encrypted = await encryptTokens(refreshed)
    const expiresAt = new Date(Date.now() + Math.max(60, refreshed.expires_in) * 1000).toISOString()
    const updated = rows(await db.from('account_connections').update({
      token_cipher: encrypted.cipher,
      token_nonce: encrypted.nonce,
      access_expires_at: expiresAt,
    }).eq('id', connection.id).eq('owner_id', connection.owner_id).eq('token_nonce', connection.token_nonce).select('id'))
    if (!updated?.length) fail('write_conflict', 409)
    return refreshed
  }

  async function replaceConnection(user, profile, tokens) {
    const existing = await connectionFor(user)
    const encrypted = await encryptTokens(tokens)
    const providerUserId = String(profile.open_id || profile.user_id || profile.union_id || '')
    if (!providerUserId || !tokens.access_token) fail('feishu_invalid_response', 502)
    const values = {
      provider_user_id: providerUserId,
      provider_tenant_key: String(profile.tenant_key || '').slice(0, 200),
      display_name: String(profile.name || profile.nickname || '飞书用户').slice(0, 120),
      avatar_url: safeAvatar(profile.avatar_url || profile.avatar?.avatar_72 || profile.avatar?.avatar_240 || profile.avatar?.avatar_origin),
      token_cipher: encrypted.cipher,
      token_nonce: encrypted.nonce,
      access_expires_at: new Date(Date.now() + Math.max(60, tokens.expires_in) * 1000).toISOString(),
      connected_at: new Date().toISOString(),
      last_sync_at: null,
    }
    let connection
    if (existing) {
      if (existing.provider_user_id !== providerUserId) {
        rows(await db.from('source_messages').delete().eq('connection_id', existing.id).eq('owner_id', user.id))
        rows(await db.from('chat_subscriptions').delete().eq('connection_id', existing.id).eq('owner_id', user.id))
      }
      const updated = rows(await db.from('account_connections').update(values)
        .eq('id', existing.id).eq('owner_id', user.id).select('id,owner_id'))
      if (!updated?.length) fail('write_conflict', 409)
      connection = updated[0]
    } else {
      const inserted = rows(await db.from('account_connections').insertIfAbsent({
        id: crypto.randomUUID(), owner_id: user.id, provider: 'feishu', ...values,
      }, { onConflict: 'owner_id,provider' }).select('id,owner_id'))
      if (!inserted?.length) fail('write_conflict', 409)
      connection = inserted[0]
    }
    return connection
  }

  async function storeChats(user, connection, chats) {
    for (const chat of chats.slice(0, 500)) {
      const existing = rows(await db.from('chat_subscriptions').select('id')
        .eq('connection_id', connection.id).eq('owner_id', user.id).eq('chat_id', chat.chat_id).limit(1))
      if (existing?.length) {
        rows(await db.from('chat_subscriptions').update({ chat_name: chat.chat_name, chat_type: chat.chat_type })
          .eq('id', existing[0].id).eq('owner_id', user.id))
      } else {
        rows(await db.from('chat_subscriptions').insert({
          id: crypto.randomUUID(), owner_id: user.id, connection_id: connection.id,
          chat_id: chat.chat_id, chat_name: chat.chat_name, chat_type: chat.chat_type,
          selected: false, sync_mode: 'important', keywords: [], page_token: '', caught_up: false,
        }))
      }
    }
  }

  async function resolveProfiles(token, chatId, messages, warnings) {
    const memberNames = new Map()
    try { for (const [id, name] of await provider.chatMembers(token, chatId)) memberNames.set(id, name) }
    catch { warnings.push(`${chatId}：群成员昵称读取失败，将保留真实发送人 ID`) }
    const senderIds = [...new Set(messages.map(item => item.sender?.id).filter(Boolean))].slice(0, 20)
    const profiles = new Map()
    let index = 0
    async function worker() {
      while (index < senderIds.length) {
        const senderId = senderIds[index++]
        try {
          const data = await provider.userProfile(token, senderId)
          const user = data.user || data
          profiles.set(senderId, {
            name: String(user.name || user.nickname || '').slice(0, 120),
            avatar_url: safeAvatar(user.avatar_url || user.avatar?.avatar_72 || user.avatar?.avatar_240 || user.avatar?.avatar_origin),
          })
        } catch (error) {
          if (error instanceof provider.FeishuError && ['feishu_contact_permission_missing', 'feishu_contact_scope_restricted'].includes(error.code)) {
            warnings.push('部分外部成员未返回昵称或头像，聚光不会用示例身份替代')
          }
        }
      }
    }
    await Promise.all(Array.from({ length: Math.min(4, senderIds.length) }, worker))
    return { memberNames, profiles }
  }

  const isImportant = (message, mode, keywords) => mode === 'all'
    || message.mentions_all || message.mentions_self || IMPORTANT_PATTERN.test(message.text)
    || keywords.some(keyword => message.text.toLocaleLowerCase().includes(keyword.toLocaleLowerCase()))

  return async ctx => {
    const request = ctx.request
    const pathname = new URL(request.url).pathname
    const match = pathname.match(/^\/(?:functions\/v1\/)?app(?:-d[0-9a-f]{32})?(?=\/|$)(.*)$/)
    if (!match) fail('not_found', 404)
    const path = match[1] || '/'
    const method = request.method

    if (path === '/api/site/health' && method === 'GET') return Response.json({ ok: true })
    if (path === '/api/site/session' && method === 'GET') {
      const user = ctx.user || null
      const connection = user ? await connectionFor(user) : null
      let feishuApp = null
      if (user) {
        try { feishuApp = await feishuAppFor(user) } catch { feishuApp = null }
      }
      return Response.json({
        user: publicUser(user),
        configured: configured(),
        feishu_app_configured: Boolean(feishuApp),
        callback_url: callbackUrl(),
        connection: connection ? {
          display_name: connection.display_name,
          picture: connection.avatar_url,
          last_sync_at: connection.last_sync_at,
          access_expires_at: connection.access_expires_at,
        } : null,
      }, { headers: { 'Cache-Control': 'no-store' } })
    }

    const user = requireUser(ctx)

    if (path === '/api/site/feishu/app' && method === 'PUT') {
      requireConfig()
      if (await connectionFor(user)) fail('feishu_disconnect_required', 409)
      const body = await input(request)
      const appId = String(body.app_id || '').trim()
      const appSecret = String(body.app_secret || '').trim()
      if (!/^cli_[A-Za-z0-9_-]{6,100}$/.test(appId) || appSecret.length < 10 || appSecret.length > 512 || /[\u0000-\u001f]/.test(appSecret)) fail('invalid_input')
      const encrypted = await encryptJson(config.tokenKey, { app_id: appId, app_secret: appSecret })
      const values = {
        credential_cipher: encrypted.cipher,
        credential_nonce: encrypted.nonce,
        updated_at: new Date().toISOString(),
      }
      const existing = rows(await db.from('feishu_app_credentials').select('owner_id').eq('owner_id', user.id).limit(1))
      if (existing?.length) {
        const updated = rows(await db.from('feishu_app_credentials')
          .update(values).eq('owner_id', user.id).select('owner_id'))
        if (!updated?.length) fail('write_conflict', 409)
      } else {
        rows(await db.from('feishu_app_credentials').insert({ owner_id: user.id, ...values }))
      }
      return Response.json({ ok: true, feishu_app_configured: true }, { headers: { 'Cache-Control': 'no-store' } })
    }

    if (path === '/api/site/feishu/app' && method === 'DELETE') {
      requireConfig()
      if (await connectionFor(user)) fail('feishu_disconnect_required', 409)
      rows(await db.from('feishu_app_credentials').delete().eq('owner_id', user.id))
      rows(await db.from('oauth_states').delete().eq('owner_id', user.id).eq('provider', 'feishu'))
      return Response.json({ ok: true, feishu_app_configured: false }, { headers: { 'Cache-Control': 'no-store' } })
    }

    if (path === '/api/site/feishu/oauth/start' && method === 'POST') {
      requireConfig()
      const credentials = await requireFeishuApp(user)
      const state = randomToken(32)
      const verifier = randomToken(48)
      const challenge = await sha256(verifier)
      const encrypted = await encryptJson(config.tokenKey, verifier)
      rows(await db.from('oauth_states').insert({
        state_hash: await sha256(state), owner_id: user.id, provider: 'feishu',
        verifier_cipher: encrypted.cipher, verifier_nonce: encrypted.nonce,
        expires_at: new Date(Date.now() + 10 * 60_000).toISOString(),
      }))
      return Response.json({ authorize_url: provider.authorizeUrl(credentials.app_id, callbackUrl(), state, challenge) }, {
        headers: { 'Cache-Control': 'no-store' },
      })
    }

    if (path === '/api/site/feishu/oauth/callback' && method === 'GET') {
      requireConfig()
      const url = new URL(request.url)
      const state = url.searchParams.get('state') || ''
      const code = url.searchParams.get('code') || ''
      const redirect = outcome => new Response(null, {
        status: 302,
        headers: { Location: `${origin()}/?${outcome}`, 'Cache-Control': 'no-store' },
      })
      if (state.length < 20 || state.length > 200 || code.length < 10 || code.length > 1000) return redirect('feishu=oauth_failed&reason=invalid_request')
      let pending
      try {
        pending = rows(await db.from('oauth_states').delete()
          .eq('state_hash', await sha256(state)).eq('owner_id', user.id).eq('provider', 'feishu')
          .select('owner_id,verifier_cipher,verifier_nonce,expires_at').maybeSingle())
      } catch { return redirect('feishu=oauth_failed&reason=invalid_state') }
      if (!pending) return redirect('feishu=oauth_failed&reason=invalid_state')
      if (!Number.isFinite(Date.parse(pending.expires_at)) || Date.parse(pending.expires_at) < Date.now()) return redirect('feishu=oauth_failed&reason=expired_state')
      let verifier
      try { verifier = await decryptJson(config.tokenKey, pending.verifier_cipher, pending.verifier_nonce) }
      catch { return redirect('feishu=oauth_failed&reason=invalid_state') }
      let credentials
      try { credentials = await requireFeishuApp(user) }
      catch (error) {
        if (error instanceof BackendError) return redirect(`feishu=oauth_failed&reason=${encodeURIComponent(error.code)}`)
        throw error
      }
      try {
        const tokens = tokenBundle(await provider.exchangeCode(credentials.app_id, credentials.app_secret, code, callbackUrl(), verifier))
        const data = await provider.userInfo(tokens.access_token)
        const profile = data.user || data
        const connection = await replaceConnection(user, profile, tokens)
        const chats = await provider.listChats(tokens.access_token)
        await storeChats(user, connection, chats)
        return redirect('feishu=connected')
      } catch (error) {
        if (error instanceof BackendError || error instanceof provider.FeishuError) {
          return redirect(`feishu=oauth_failed&reason=${encodeURIComponent(error.code)}`)
        }
        throw error
      }
    }

    if (path === '/api/site/feishu' && method === 'DELETE') {
      const connection = await connectionFor(user)
      if (connection) {
        rows(await db.from('source_messages').delete().eq('connection_id', connection.id).eq('owner_id', user.id))
        rows(await db.from('chat_subscriptions').delete().eq('connection_id', connection.id).eq('owner_id', user.id))
        rows(await db.from('account_connections').delete().eq('id', connection.id).eq('owner_id', user.id))
      }
      rows(await db.from('oauth_states').delete().eq('owner_id', user.id).eq('provider', 'feishu'))
      return Response.json({ ok: true })
    }

    if (path === '/api/site/feishu/chats' && method === 'GET') {
      const connection = await connectionFor(user)
      if (!connection) return Response.json({ items: [] })
      const chats = rows(await db.from('chat_subscriptions')
        .select('id,chat_id,chat_name,chat_type,selected,sync_mode,keywords,caught_up,last_synced_at')
        .eq('owner_id', user.id).eq('connection_id', connection.id).order('chat_name', { ascending: true }).limit(500))
      return Response.json({ items: chats.map(chat => ({ ...chat, keywords: Array.isArray(chat.keywords) ? chat.keywords : [] })) }, {
        headers: { 'Cache-Control': 'no-store' },
      })
    }

    const chatMatch = path.match(/^\/api\/site\/feishu\/chats\/([0-9a-f-]{36})$/)
    if (chatMatch && uuid(chatMatch[1]) && method === 'PATCH') {
      const connection = await connectionFor(user)
      if (!connection) fail('not_found', 404)
      const body = await input(request)
      if (typeof body.selected !== 'undefined' && typeof body.selected !== 'boolean') fail('invalid_input')
      if (typeof body.sync_mode !== 'undefined' && !['important', 'all'].includes(body.sync_mode)) fail('invalid_input')
      const values = {}
      if (typeof body.selected === 'boolean') values.selected = body.selected
      if (body.sync_mode) values.sync_mode = body.sync_mode
      if (typeof body.keywords !== 'undefined') values.keywords = cleanKeywords(body.keywords)
      if (!Object.keys(values).length) fail('invalid_input')
      const updated = rows(await db.from('chat_subscriptions').update(values)
        .eq('id', chatMatch[1]).eq('owner_id', user.id).eq('connection_id', connection.id)
        .select('id,chat_id,chat_name,selected,sync_mode,keywords,caught_up,last_synced_at').maybeSingle())
      if (!updated) fail('not_found', 404)
      return Response.json({ ...updated, keywords: Array.isArray(updated.keywords) ? updated.keywords : [] })
    }

    if (path === '/api/site/feishu/messages' && method === 'GET') {
      const connection = await connectionFor(user)
      if (!connection) return Response.json({ items: [], hasMore: false })
      const url = new URL(request.url)
      const chatId = String(url.searchParams.get('chat_id') || '')
      const limit = Math.min(100, Math.max(1, Number(url.searchParams.get('limit') || 50)))
      const offset = Math.max(0, Number(url.searchParams.get('offset') || 0))
      if (!/^oc_[A-Za-z0-9_-]{1,120}$/.test(chatId) || !Number.isInteger(limit) || !Number.isInteger(offset) || offset > 10000) fail('invalid_input')
      const ownedChat = rows(await db.from('chat_subscriptions').select('id').eq('owner_id', user.id)
        .eq('connection_id', connection.id).eq('chat_id', chatId).limit(1))
      if (!ownedChat?.length) fail('not_found', 404)
      const items = rows(await db.from('source_messages')
        .select('id,message_id,sender_id,sender_name,sender_avatar_url,message_type,body,important,links,mentions,created_at')
        .eq('owner_id', user.id).eq('connection_id', connection.id).eq('chat_id', chatId)
        .order('created_at', { ascending: false }).order('id', { ascending: false }).range(offset, offset + limit - 1))
      return Response.json({ items, hasMore: items.length === limit }, {
        headers: { 'Cache-Control': 'no-store' },
      })
    }

    if (path === '/api/site/feishu/sync' && method === 'POST') {
      requireConfig()
      const connection = await connectionFor(user)
      if (!connection) fail('not_found', 404)
      if (connection.last_sync_at && Date.now() - Date.parse(connection.last_sync_at) < 8000) fail('sync_rate_limited', 429)
      const body = await input(request)
      const loadOlder = body.load_older === true
      const token = await validToken(user, connection)
      const chats = rows(await db.from('chat_subscriptions')
        .select('id,chat_id,chat_name,sync_mode,keywords,page_token,caught_up,last_synced_at')
        .eq('owner_id', user.id).eq('connection_id', connection.id).eq('selected', true)
        .order('chat_name', { ascending: true }).limit(20))
      let fetched = 0
      let added = 0
      let hasMore = false
      const warnings = []
      for (const chat of chats) {
        try {
          const startTime = chat.last_synced_at
            ? Math.max(0, Math.floor(Date.parse(chat.last_synced_at) / 1000) - 60)
            : Math.floor(Date.now() / 1000) - 30 * 24 * 60 * 60
          const pageToken = loadOlder ? chat.page_token : ''
          const data = await provider.listMessages(token.access_token, chat.chat_id, { pageToken, startTime })
          const items = Array.isArray(data.items) ? data.items : []
          fetched += items.length
          const { memberNames, profiles } = await resolveProfiles(token.access_token, chat.chat_id, items, warnings)
          const keywords = Array.isArray(chat.keywords) ? chat.keywords : []
          for (const item of items) {
            const parsed = provider.parseMessage(item, connection.provider_user_id, memberNames)
            if (!parsed.message_id || !parsed.chat_id) parsed.chat_id = chat.chat_id
            if (!parsed.message_id || !parsed.text || !isImportant(parsed, chat.sync_mode, keywords)) continue
            const created = new Date(parsed.create_time)
            if (Number.isNaN(created.getTime())) continue
            const profile = profiles.get(parsed.sender_id) || {}
            const inserted = rows(await db.from('source_messages').insertIfAbsent({
              id: crypto.randomUUID(), owner_id: user.id, connection_id: connection.id,
              chat_id: chat.chat_id, message_id: parsed.message_id,
              sender_id: parsed.sender_id || parsed.sender_type || 'system',
              sender_name: profile.name || parsed.sender_name || parsed.sender_id || '系统消息',
              sender_avatar_url: profile.avatar_url || '', message_type: parsed.msg_type,
              body: parsed.text, important: isImportant(parsed, 'important', keywords),
              links: parsed.links, mentions: parsed.mentions, created_at: created.toISOString(),
            }, { onConflict: 'connection_id,message_id' }).select('id'))
            if (inserted?.length) added += 1
          }
          const more = Boolean(data.has_more && data.page_token)
          hasMore ||= more
          rows(await db.from('chat_subscriptions').update({
            page_token: more ? String(data.page_token).slice(0, 1000) : '',
            caught_up: !more,
            last_synced_at: new Date().toISOString(),
          }).eq('id', chat.id).eq('owner_id', user.id))
        } catch (error) {
          if (error instanceof BackendError) throw error
          if (error instanceof provider.FeishuError && error.status === 401) throw error
          warnings.push(`${chat.chat_name}：本次同步未完成（${error instanceof provider.FeishuError ? error.code : 'provider_error'}）`)
        }
      }
      rows(await db.from('account_connections').update({ last_sync_at: new Date().toISOString() })
        .eq('id', connection.id).eq('owner_id', user.id))
      return Response.json({ ok: true, fetched, added, hasMore, warnings: [...new Set(warnings)] })
    }

    fail('not_found', 404)
  }
}
