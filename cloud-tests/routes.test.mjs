import test from 'node:test'
import assert from 'node:assert/strict'
import { randomBytes } from 'node:crypto'
import { application } from '../web/functions/routes.mjs'
import { FeishuError, parseMessage } from '../web/functions/feishu.mjs'
import { decryptJson, sha256 } from '../web/functions/crypto.mjs'

class BackendError extends Error {
  constructor(code, status = 400) {
    super(code)
    this.code = code
    this.status = status
  }
}

class FakeDatabase {
  constructor() { this.tables = {} }
  from(table) {
    this.tables[table] ||= []
    return new Query(this, table)
  }
}

class Query {
  constructor(db, table) {
    this.db = db
    this.table = table
    this.filters = []
    this.action = 'select'
    this.single = false
  }
  select(columns = '*') {
    if (this.action === 'select') this.action = 'select'
    this.columns = columns
    return this
  }
  insert(value) { this.action = 'insert'; this.value = value; return this }
  insertIfAbsent(value, options = {}) { this.action = 'insertIfAbsent'; this.value = value; this.conflict = options.onConflict; return this }
  update(value) { this.action = 'update'; this.value = value; return this }
  delete() { this.action = 'delete'; return this }
  eq(column, value) { this.filters.push([column, value]); return this }
  limit(value) { this.limitValue = value; return this }
  order(column, options = {}) { this.orders ||= []; this.orders.push([column, options.ascending !== false]); return this }
  range(start, end) { this.rangeValue = [start, end]; return this }
  maybeSingle() { this.single = true; return this }
  then(resolve, reject) { return this.execute().then(resolve, reject) }
  matches(row) { return this.filters.every(([column, value]) => row[column] === value) }
  project(row) {
    if (!this.columns || this.columns === '*') return structuredClone(row)
    return Object.fromEntries(this.columns.split(',').map(column => [column.trim(), row[column.trim()]]))
  }
  async execute() {
    const source = this.db.tables[this.table]
    let selected = source.filter(row => this.matches(row))
    if (this.action === 'insert' || this.action === 'insertIfAbsent') {
      if (this.action === 'insertIfAbsent' && this.conflict) {
        const keys = this.conflict.split(',')
        if (source.some(row => keys.every(key => row[key.trim()] === this.value[key.trim()]))) return { data: [], error: null }
      }
      source.push(structuredClone(this.value))
      return { data: [this.project(this.value)], error: null }
    }
    if (this.action === 'update') {
      selected.forEach(row => Object.assign(row, structuredClone(this.value)))
      const data = selected.map(row => this.project(row))
      return { data: this.single ? data[0] || null : data, error: null }
    }
    if (this.action === 'delete') {
      this.db.lastDeleted = selected.map(row => this.project(row))
      this.db.tables[this.table] = source.filter(row => !this.matches(row))
      return { data: this.single ? this.db.lastDeleted[0] || null : this.db.lastDeleted, error: null }
    }
    if (this.orders) {
      selected = [...selected].sort((a, b) => {
        for (const [column, ascending] of this.orders) {
          if (a[column] === b[column]) continue
          return (a[column] > b[column] ? 1 : -1) * (ascending ? 1 : -1)
        }
        return 0
      })
    }
    if (this.rangeValue) selected = selected.slice(this.rangeValue[0], this.rangeValue[1] + 1)
    if (this.limitValue !== undefined) selected = selected.slice(0, this.limitValue)
    const data = selected.map(row => this.project(row))
    return { data: this.single ? data[0] || null : data, error: null }
  }
}

const tokenKey = randomBytes(32).toString('base64url')
const config = { tokenKey, publicOrigin: 'https://focusin.example' }
const appInput = { app_id: 'cli_test_app', app_secret: 'app-secret-value' }

function fixture() {
  const db = new FakeDatabase()
  const calls = { messages: [], exchanges: 0, refreshes: 0, oauthAppIds: [], exchangeAppIds: [], refreshAppIds: [] }
  const provider = {
    FeishuError,
    authorizeUrl: (appId, redirectUri, state, challenge) => {
      calls.oauthAppIds.push(appId)
      return `https://accounts.feishu.cn/authorize?${new URLSearchParams({ client_id: appId, redirect_uri: redirectUri, state, code_challenge: challenge })}`
    },
    exchangeCode: async appId => { calls.exchanges += 1; calls.exchangeAppIds.push(appId); return { access_token: 'access-plain', refresh_token: 'refresh-plain', expires_in: 7200 } },
    refreshUserToken: async appId => { calls.refreshes += 1; calls.refreshAppIds.push(appId); return { access_token: 'access-refreshed', refresh_token: 'refresh-rotated', expires_in: 7200 } },
    userInfo: async () => ({ open_id: 'ou_user', tenant_key: 'tenant', name: '测试用户', avatar_url: 'https://example.com/avatar.png' }),
    listChats: async () => [
      { chat_id: 'oc_selected', chat_name: '已选群', chat_type: 'group' },
      { chat_id: 'oc_unselected', chat_name: '未选群', chat_type: 'group' },
    ],
    listMessages: async (token, chatId) => {
      calls.messages.push({ token, chatId })
      return {
        items: [{
          message_id: `om_${chatId}`, chat_id: chatId, msg_type: 'text', create_time: String(Date.now()),
          sender: { id: 'ou_sender', sender_type: 'user' },
          body: { content: JSON.stringify({ text: '紧急：请今天完成评审' }) }, mentions: [],
        }],
        has_more: false,
        page_token: '',
      }
    },
    chatMembers: async () => new Map([['ou_sender', '真实昵称']]),
    userProfile: async () => ({ user: { name: '真实昵称', avatar_url: 'https://example.com/sender.png' } }),
    parseMessage,
  }
  const requireUser = ctx => {
    if (!ctx.user) throw new BackendError('unauthorized', 401)
    return ctx.user
  }
  const handle = application({ db, requireUser, BackendError, config, provider })
  const request = (path, { method = 'GET', body, user = { id: 'owner-a', name: 'A' }, physical = false } = {}) => {
    const prefix = physical ? '/app-d0123456789abcdef0123456789abcdef' : '/app'
    return handle({
      user,
      request: new Request(`https://focusin.example/functions/v1${prefix}${path}`, {
        method,
        headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
        body: body === undefined ? undefined : JSON.stringify(body),
      }),
    })
  }
  return { db, calls, provider, request }
}

async function saveApp(f, body = appInput, user) {
  return f.request('/api/site/feishu/app', { method: 'PUT', body, ...(user ? { user } : {}) })
}

async function connect(f) {
  assert.equal((await saveApp(f)).status, 200)
  const start = await f.request('/api/site/feishu/oauth/start', { method: 'POST', body: {} })
  const { authorize_url } = await start.json()
  const state = new URL(authorize_url).searchParams.get('state')
  const stateHash = await sha256(state)
  const pending = f.db.tables.oauth_states.find(row => row.state_hash === stateHash)
  assert.ok(pending)
  const callback = await f.request(`/api/site/feishu/oauth/callback?code=valid-code&state=${state}`)
  assert.deepEqual(
    (({ owner_id, verifier_cipher, verifier_nonce, expires_at }) => ({ owner_id, verifier_cipher, verifier_nonce, expires_at }))(f.db.lastDeleted[0]),
    (({ owner_id, verifier_cipher, verifier_nonce, expires_at }) => ({ owner_id, verifier_cipher, verifier_nonce, expires_at }))(pending),
  )
  assert.equal(typeof await decryptJson(tokenKey, f.db.lastDeleted[0].verifier_cipher, f.db.lastDeleted[0].verifier_nonce), 'string')
  assert.equal(callback.status, 302)
  assert.equal(callback.headers.get('location'), 'https://focusin.example/?feishu=connected')
  assert.ok(f.calls.oauthAppIds.length >= 1)
  assert.ok(f.calls.oauthAppIds.every(appId => appId === 'cli_test_app'))
  assert.deepEqual(f.calls.exchangeAppIds, ['cli_test_app'])
  return state
}

test('anonymous session is public while private routes require login', async () => {
  const f = fixture()
  const session = await f.request('/api/site/session', { user: null })
  assert.equal((await session.json()).user, null)
  await assert.rejects(() => f.request('/api/site/feishu/chats', { user: null }), error => error.status === 401)
})

test('each user stores their own encrypted Feishu app credentials', async () => {
  const f = fixture()
  await saveApp(f)
  const row = f.db.tables.feishu_app_credentials[0]
  assert.equal(row.owner_id, 'owner-a')
  assert.ok(!JSON.stringify(row).includes(appInput.app_id))
  assert.ok(!JSON.stringify(row).includes(appInput.app_secret))
  assert.deepEqual(await decryptJson(tokenKey, row.credential_cipher, row.credential_nonce), {
    app_id: appInput.app_id,
    app_secret: appInput.app_secret,
  })
  const ownSession = await (await f.request('/api/site/session')).json()
  const otherSession = await (await f.request('/api/site/session', { user: { id: 'owner-b' } })).json()
  assert.equal(ownSession.feishu_app_configured, true)
  assert.equal(otherSession.feishu_app_configured, false)
  await assert.rejects(() => f.request('/api/site/feishu/oauth/start', {
    method: 'POST', body: {}, user: { id: 'owner-b' },
  }), error => error.code === 'feishu_app_not_configured')
  await saveApp(f, { app_id: 'cli_other_app', app_secret: 'other-secret-value' }, { id: 'owner-b' })
  assert.equal(f.db.tables.feishu_app_credentials.length, 2)
  assert.equal(f.db.tables.feishu_app_credentials.find(item => item.owner_id === 'owner-a').credential_cipher, row.credential_cipher)
  const otherStart = await f.request('/api/site/feishu/oauth/start', { method: 'POST', body: {}, user: { id: 'owner-b' } })
  assert.equal(otherStart.status, 200)
  assert.deepEqual(f.calls.oauthAppIds, ['cli_other_app'])
})

test('Feishu app credentials cannot be changed or removed while connected', async () => {
  const f = fixture()
  await connect(f)
  await assert.rejects(() => saveApp(f, { app_id: 'cli_other_app', app_secret: 'other-secret-value' }),
    error => error.code === 'feishu_disconnect_required')
  await assert.rejects(() => f.request('/api/site/feishu/app', { method: 'DELETE' }),
    error => error.code === 'feishu_disconnect_required')
  await f.request('/api/site/feishu', { method: 'DELETE' })
  assert.equal((await f.request('/api/site/feishu/app', { method: 'DELETE' })).status, 200)
  assert.equal(f.db.tables.feishu_app_credentials.length, 0)
})

test('invalid Feishu app input is rejected without storing credentials', async () => {
  const f = fixture()
  await assert.rejects(() => saveApp(f, { app_id: 'not-a-feishu-app', app_secret: 'app-secret-value' }),
    error => error.code === 'invalid_input')
  assert.equal(f.db.tables.feishu_app_credentials?.length || 0, 0)
})

test('OAuth state is hashed, owner-bound, single-use and supports physical function paths', async () => {
  const f = fixture()
  await saveApp(f)
  const start = await f.request('/api/site/feishu/oauth/start', { method: 'POST', body: {}, physical: true })
  const { authorize_url } = await start.json()
  const state = new URL(authorize_url).searchParams.get('state')
  assert.ok(state.length >= 40)
  assert.equal(f.db.tables.oauth_states.length, 1)
  assert.notEqual(f.db.tables.oauth_states[0].state_hash, state)
  assert.ok(!JSON.stringify(f.db.tables.oauth_states).includes('secret'))
  const wrongOwner = await f.request(`/api/site/feishu/oauth/callback?code=valid-code&state=${state}`, { user: { id: 'owner-b' } })
  assert.match(wrongOwner.headers.get('location'), /invalid_state/)
  const connectedState = await connect(f)
  const replay = await f.request(`/api/site/feishu/oauth/callback?code=valid-code&state=${connectedState}`)
  assert.match(replay.headers.get('location'), /invalid_state/)
})

test('connection stores encrypted tokens and never returns them', async () => {
  const f = fixture()
  await connect(f)
  const row = f.db.tables.account_connections[0]
  assert.equal(row.owner_id, 'owner-a')
  assert.ok(!JSON.stringify(row).includes('access-plain'))
  assert.ok(!JSON.stringify(row).includes('refresh-plain'))
  const response = await f.request('/api/site/session')
  const payload = await response.json()
  assert.equal(payload.connection.display_name, '测试用户')
  assert.ok(!JSON.stringify(payload).includes('access-plain'))
})

test('sync requests only selected chats, filters important messages and deduplicates', async () => {
  const f = fixture()
  await connect(f)
  const selected = f.db.tables.chat_subscriptions.find(chat => chat.chat_id === 'oc_selected')
  await f.request(`/api/site/feishu/chats/${selected.id}`, { method: 'PATCH', body: { selected: true, keywords: [] } })
  const first = await (await f.request('/api/site/feishu/sync', { method: 'POST', body: {} })).json()
  assert.equal(first.fetched, 1)
  assert.equal(first.added, 1)
  assert.deepEqual(f.calls.messages.map(call => call.chatId), ['oc_selected'])
  const message = f.db.tables.source_messages[0]
  assert.equal(message.sender_name, '真实昵称')
  assert.equal(message.sender_avatar_url, 'https://example.com/sender.png')
  assert.equal(message.important, true)
  f.db.tables.account_connections[0].last_sync_at = null
  const second = await (await f.request('/api/site/feishu/sync', { method: 'POST', body: {} })).json()
  assert.equal(second.added, 0)
})

test('another owner cannot update a chat or read its messages', async () => {
  const f = fixture()
  await connect(f)
  const chat = f.db.tables.chat_subscriptions[0]
  const otherConnection = { ...f.db.tables.account_connections[0], id: crypto.randomUUID(), owner_id: 'owner-b' }
  f.db.tables.account_connections.push(otherConnection)
  await assert.rejects(() => f.request(`/api/site/feishu/chats/${chat.id}`, {
    method: 'PATCH', body: { selected: true }, user: { id: 'owner-b' },
  }), error => error.status === 404)
  await assert.rejects(() => f.request('/api/site/feishu/messages?chat_id=oc_selected', {
    user: { id: 'owner-b' },
  }), error => error.status === 404)
})

test('expired access token refreshes and rotates encrypted refresh token', async () => {
  const f = fixture()
  await connect(f)
  f.db.tables.account_connections[0].access_expires_at = new Date(Date.now() - 1000).toISOString()
  const chat = f.db.tables.chat_subscriptions.find(item => item.chat_id === 'oc_selected')
  await f.request(`/api/site/feishu/chats/${chat.id}`, { method: 'PATCH', body: { selected: true } })
  await f.request('/api/site/feishu/sync', { method: 'POST', body: {} })
  assert.equal(f.calls.refreshes, 1)
  assert.deepEqual(f.calls.refreshAppIds, ['cli_test_app'])
  assert.equal(f.calls.messages[0].token, 'access-refreshed')
  assert.ok(!JSON.stringify(f.db.tables.account_connections[0]).includes('refresh-rotated'))
})

test('expired OAuth state is rejected before exchanging the code', async () => {
  const f = fixture()
  await saveApp(f)
  const start = await f.request('/api/site/feishu/oauth/start', { method: 'POST', body: {} })
  const { authorize_url } = await start.json()
  const state = new URL(authorize_url).searchParams.get('state')
  f.db.tables.oauth_states[0].expires_at = new Date(Date.now() - 1000).toISOString()
  const callback = await f.request(`/api/site/feishu/oauth/callback?code=valid-code&state=${state}`)
  assert.match(callback.headers.get('location'), /reason=expired_state/)
  assert.equal(f.calls.exchanges, 0)
  assert.equal(f.db.tables.oauth_states.length, 0)
})

test('invalid token lifetime fails closed without storing a connection', async () => {
  const f = fixture()
  f.provider.exchangeCode = async () => ({ access_token: 'access-plain', refresh_token: 'refresh-plain', expires_in: 0 })
  await saveApp(f)
  const start = await f.request('/api/site/feishu/oauth/start', { method: 'POST', body: {} })
  const { authorize_url } = await start.json()
  const state = new URL(authorize_url).searchParams.get('state')
  const callback = await f.request(`/api/site/feishu/oauth/callback?code=valid-code&state=${state}`)
  assert.match(callback.headers.get('location'), /reason=feishu_invalid_response/)
  assert.equal(f.db.tables.account_connections?.length || 0, 0)
})

test('missing service configuration fails closed', async () => {
  const db = new FakeDatabase()
  const handle = application({ db, requireUser: ctx => ctx.user, BackendError, config: {} })
  await assert.rejects(() => handle({
    user: { id: 'owner-a' },
    request: new Request('https://focusin.example/functions/v1/app/api/site/feishu/oauth/start', { method: 'POST' }),
  }), error => error.status === 503 && error.code === 'service_not_configured')
})
