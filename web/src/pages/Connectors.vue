<script setup>
import { onMounted, ref } from 'vue'
import {
  IS_DEMO, get, post, notifyConversationsChanged, siteSession, siteLoginUrl,
  saveSiteFeishuApp, clearSiteFeishuApp, startSiteFeishu, disconnectSiteFeishu,
  siteFeishuChats, updateSiteFeishuChat, syncSiteFeishu, siteFeishuMessages,
} from '../api.js'

const list = ref([])
const form = ref({})
const selectedAccount = ref({})
const testing = ref({})
const discover = ref({})   // form key -> {conversations, error, loading}
const syncing = ref({})
const syncResult = ref({})
const subs = ref([])
const openKey = ref('')
const keywordOpen = ref('')
const keywordDraft = ref({})
const keywordSaving = ref({})
const keywordFeedback = ref({})
const feishuOauth = ref({ authorized: false, configured: false, user: null })
const oauthStarting = ref(false)
const oauthFeedback = ref('')
const mode = ref('sample')
const siteUser = ref(null)
const siteState = ref({ configured: false, feishu_app_configured: false, connection: null, callback_url: '' })
const siteLoading = ref(false)
const siteFeedback = ref('')
const realChats = ref([])
const activeRealChatId = ref('')
const realMessages = ref([])
const realSyncing = ref(false)
const realSyncResult = ref(null)
const realKeywordDraft = ref('')
const realSaving = ref(false)
const realAppForm = ref({ app_id: '', app_secret: '' })
const realAppSaving = ref(false)

const formKey = (c, aid = selectedAccount.value[c.key]) =>
  c.key === 'email' ? `${c.key}:${aid || 'new'}` : c.key
const currentAccount = c => c.accounts?.find(a => a.account_key === selectedAccount.value[c.key])
const maskedFor = c => c.key === 'email' ? currentAccount(c)?.masked || {} : c.masked || {}
const configuredFor = c => c.key === 'email' ? !!currentAccount(c)?.configured : c.configured

function ensureForm(c, aid = selectedAccount.value[c.key]) {
  const key = formKey(c, aid)
  if (form.value[key]) return
  const account = c.accounts?.find(a => a.account_key === aid)
  form.value[key] = account
    ? { host: account.host, port: String(account.port || 993), username: account.username, password: '' }
    : {}
}

function selectAccount(c, aid) {
  selectedAccount.value[c.key] = aid || 'new'
  ensureForm(c)
}

async function load() {
  list.value = await get('/connectors')
  for (const c of list.value) {
    if (c.key === 'email') {
      const selected = selectedAccount.value[c.key]
      if (selected !== 'new' && !c.accounts.some(a => a.account_key === selected)) {
        selectedAccount.value[c.key] = c.accounts[0]?.account_key || 'new'
      }
      for (const a of c.accounts) ensureForm(c, a.account_key)
      ensureForm(c, 'new')
    } else {
      ensureForm(c)
    }
  }
  subs.value = await get('/subscriptions')
  keywordDraft.value = Object.fromEntries(subs.value.map(s => [subIdentity(s), keywordsOf(s).join('\n')]))
}

async function loadFeishuOauth() {
  try { feishuOauth.value = await get('/connectors/feishu/oauth/status') } catch { /* 服务未启动 */ }
}

async function startFeishuOAuth() {
  oauthStarting.value = true
  oauthFeedback.value = ''
  try {
    const result = await post('/connectors/feishu/oauth/start', { web_origin: window.location.origin })
    if (!result.ok) {
      oauthFeedback.value = result.error || '无法发起飞书授权'
      return
    }
    window.location.assign(result.authorize_url)
  } catch (error) {
    oauthFeedback.value = error.message || '无法发起飞书授权'
  } finally {
    oauthStarting.value = false
  }
}

async function logoutFeishuOAuth() {
  await post('/connectors/feishu/oauth/logout')
  await loadFeishuOauth()
  oauthFeedback.value = '已退出飞书账号，后续将使用应用机器人身份同步'
}

async function loadSiteSession() {
  siteLoading.value = true
  try {
    siteState.value = await siteSession()
    siteUser.value = siteState.value.user || null
    if (siteState.value.connection) await loadRealChats()
    else {
      realChats.value = []
      realMessages.value = []
      activeRealChatId.value = ''
    }
  } catch (error) {
    if (error.status === 401) {
      siteUser.value = null
      siteState.value.connection = null
    } else {
      siteFeedback.value = error.message || '真实账号服务暂时不可用'
    }
  } finally {
    siteLoading.value = false
  }
}

async function loadRealChats() {
  const result = await siteFeishuChats()
  realChats.value = result.items || []
  if (!realChats.value.some(chat => chat.id === activeRealChatId.value)) {
    activeRealChatId.value = realChats.value.find(chat => chat.selected)?.id || ''
    realMessages.value = []
  }
  if (activeRealChatId.value) await selectRealChat(activeRealChatId.value)
}

const activeRealChat = () => realChats.value.find(chat => chat.id === activeRealChatId.value) || null

async function selectRealChat(id) {
  activeRealChatId.value = id
  realKeywordDraft.value = activeRealChat.value?.keywords?.join('\n') || ''
  if (!id) return
  const result = await siteFeishuMessages(activeRealChat.value.chat_id)
  realMessages.value = result.items || []
}

async function toggleRealChat(chat) {
  realSaving.value = true
  try {
    await updateSiteFeishuChat(chat.id, { selected: !chat.selected })
    await loadRealChats()
  } catch (error) {
    siteFeedback.value = error.message || '保存失败'
  } finally {
    realSaving.value = false
  }
}

async function saveRealChat() {
  const chat = activeRealChat.value
  if (!chat) return
  const keywords = [...new Set(realKeywordDraft.value.split(/[,，\n]+/).map(item => item.trim()).filter(Boolean))]
  realSaving.value = true
  try {
    await updateSiteFeishuChat(chat.id, {
      sync_mode: chat.sync_mode,
      keywords,
    })
    await loadRealChats()
    siteFeedback.value = '已保存，点击「同步这个消息」应用规则'
  } catch (error) {
    siteFeedback.value = error.message || '保存失败'
  } finally {
    realSaving.value = false
  }
}

async function syncReal(loadOlder = false) {
  realSyncing.value = true
  siteFeedback.value = ''
  try {
    realSyncResult.value = await syncSiteFeishu(loadOlder)
    await loadSiteSession()
  } catch (error) {
    siteFeedback.value = error.message || '同步失败'
  } finally {
    realSyncing.value = false
  }
}

async function saveRealApp() {
  const appId = realAppForm.value.app_id.trim()
  const appSecret = realAppForm.value.app_secret.trim()
  if (!appId || !appSecret) {
    siteFeedback.value = '请填写你自己的飞书 App ID 和 App Secret'
    return
  }
  realAppSaving.value = true
  siteFeedback.value = ''
  try {
    await saveSiteFeishuApp({ app_id: appId, app_secret: appSecret })
    realAppForm.value.app_secret = ''
    await loadSiteSession()
    siteFeedback.value = '应用凭据已加密保存，现在可以连接飞书账号'
  } catch (error) {
    siteFeedback.value = error.message?.includes('feishu_disconnect_required')
      ? '请先断开当前飞书连接，再更换应用凭据'
      : error.message || '应用凭据保存失败'
  } finally {
    realAppSaving.value = false
  }
}

async function clearRealApp() {
  if (!window.confirm('清除后将删除你自己填写的飞书应用凭据，确定继续吗？')) return
  realAppSaving.value = true
  try {
    await clearSiteFeishuApp()
    realAppForm.value = { app_id: '', app_secret: '' }
    await loadSiteSession()
    siteFeedback.value = '已清除飞书应用凭据'
  } catch (error) {
    siteFeedback.value = error.message?.includes('feishu_disconnect_required')
      ? '请先断开当前飞书连接，再清除应用凭据'
      : error.message || '清除失败'
  } finally {
    realAppSaving.value = false
  }
}

async function startRealFeishu() {
  siteFeedback.value = ''
  if (!siteState.value.feishu_app_configured) {
    siteFeedback.value = '请先填写并保存你自己的飞书应用凭据'
    return
  }
  try {
    const result = await startSiteFeishu()
    window.location.assign(result.authorize_url)
  } catch (error) {
    siteFeedback.value = error.message || '无法发起飞书授权'
  }
}

async function disconnectRealFeishu() {
  if (!window.confirm('断开后将删除此账号在公开站同步的消息与群聊选择，确定继续吗？')) return
  try {
    await disconnectSiteFeishu()
    await loadSiteSession()
    siteFeedback.value = '已断开飞书账号'
  } catch (error) {
    siteFeedback.value = error.message || '断开失败'
  }
}

function realTime(value) {
  if (!value) return ''
  return new Intl.DateTimeFormat('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }).format(new Date(value))
}

function realChatUrl(chatId) {
  return `https://applink.feishu.cn/client/chat/open?openChatId=${encodeURIComponent(chatId)}`
}

onMounted(async () => {
  const params = new URLSearchParams(window.location.search)
  const feishuResult = params.get('feishu')
  if (feishuResult) mode.value = 'real'
  if (feishuResult === 'connected') { oauthFeedback.value = '飞书账号授权成功'; siteFeedback.value = '飞书账号授权成功' }
  if (feishuResult === 'denied') { oauthFeedback.value = '你取消了飞书授权'; siteFeedback.value = '你取消了飞书授权' }
  if (feishuResult === 'oauth_failed') {
    oauthFeedback.value = `飞书授权失败：${params.get('reason') || '请重试'}`
    siteFeedback.value = `飞书授权失败：${params.get('reason') || '请重试'}`
  }
  await load()
  if (IS_DEMO) await loadSiteSession()
  else await loadFeishuOauth()
})

function open(c) {
  openKey.value = openKey.value === c.key ? '' : c.key
}

async function saveCred(c) {
  const aid = selectedAccount.value[c.key]
  const key = formKey(c)
  testing.value[key] = true
  try {
    const payload = { fields: form.value[key] || {} }
    if (c.key === 'email') payload.account_id = aid === 'new' ? '' : aid
    const r = await post(`/connectors/${c.key}/credentials`, payload)
    c.test = r
    if (r.ok && c.key === 'email') selectedAccount.value[c.key] = r.account_id
    if (r.ok) {
      await load()
      await loadFeishuOauth()
      const updated = list.value.find(x => x.key === c.key)
      if (updated) await doDiscover(updated)
    }
  } finally { testing.value[key] = false }
}

async function doDiscover(c) {
  const aid = selectedAccount.value[c.key]
  if (c.key === 'email' && (!aid || aid === 'new')) return
  const key = formKey(c)
  discover.value[key] = { loading: true }
  const payload = c.key === 'email' ? { account_id: aid } : {}
  const r = await post(`/connectors/${c.key}/discover`, payload)
  discover.value[key] = { loading: false, conversations: r.conversations || [], error: r.error }
}

function isSubbed(key, convKey, accountKey = '') {
  return subs.value.some(s => s.channel_key === key && s.conv_key === convKey
    && (s.account_key || '') === accountKey && s.active)
}

async function toggleSub(c, conv) {
  const accountKey = c.key === 'email' ? selectedAccount.value[c.key] : ''
  const on = !isSubbed(c.key, conv.conv_key, accountKey)
  const r = await post(`/connectors/${c.key}/subscribe`, {
    conv_key: conv.conv_key, conv_title: conv.conv_title, account_key: accountKey, on
  })
  subs.value = await get('/subscriptions')
  c.subscriptions = r.subscriptions
}

async function doSync(c) {
  const key = formKey(c)
  syncing.value[key] = true
  syncResult.value[key] = null
  try {
    const payload = c.key === 'email' ? { account_id: selectedAccount.value[c.key] } : {}
    const result = await post(`/connectors/${c.key}/sync`, payload)
    syncResult.value[key] = result
    if (result.ok || result.fetched) notifyConversationsChanged()
  } finally { syncing.value[key] = false }
}

async function unsub(s) {
  const r = await post(`/connectors/${s.channel_key}/subscribe`, {
    conv_key: s.conv_key, conv_title: s.conv_title, account_key: s.account_key || '', on: false
  })
  subs.value = await get('/subscriptions')
  const c = list.value.find(x => x.key === s.channel_key)
  if (c) c.subscriptions = r.subscriptions
}

function subscriptionSource(s) {
  const c = list.value.find(x => x.key === s.channel_key)
  const account = c?.accounts?.find(a => a.account_key === s.account_key)
  return account ? `${c.name} · ${account.short_label}` : c?.name || s.channel_key
}

function subIdentity(s) {
  return `${s.channel_key}:${s.account_key || ''}:${s.conv_key}`
}

function keywordsOf(s) {
  return Array.isArray(s.keywords) ? s.keywords : []
}

function parseKeywordDraft(value) {
  return [...new Set(String(value || '').split(/[,，\n]+/).map(k => k.trim()).filter(Boolean))]
}

function toggleKeywords(s) {
  const key = subIdentity(s)
  if (keywordOpen.value === key) {
    keywordOpen.value = ''
    return
  }
  keywordOpen.value = key
  keywordDraft.value[key] = keywordsOf(s).join('\n')
  keywordFeedback.value[key] = ''
}

async function saveKeywords(s) {
  const key = subIdentity(s)
  const keywords = parseKeywordDraft(keywordDraft.value[key])
  if (keywords.length > 20) {
    keywordFeedback.value[key] = '每个群聊最多设置 20 个关键词'
    return
  }
  if (keywords.some(k => k.length > 50)) {
    keywordFeedback.value[key] = '单个关键词不能超过 50 个字符'
    return
  }
  keywordSaving.value[key] = true
  keywordFeedback.value[key] = ''
  try {
    const result = await post(`/connectors/${s.channel_key}/subscriptions/keywords`, {
      conv_key: s.conv_key, keywords
    })
    if (!result.ok) {
      keywordFeedback.value[key] = result.error || '保存失败'
      return
    }
    subs.value = await get('/subscriptions')
    keywordDraft.value[key] = result.keywords.join('\n')
    keywordFeedback.value[key] = '已保存，点击上方「立即同步」应用规则'
  } finally {
    keywordSaving.value[key] = false
  }
}

const status = c => c.ready
  ? (c.configured ? (c.subscriptions ? '已连接 · 监听中' : '已连接') : '待配置')
  : '实验预留'

const feishuIdentity = () => feishuOauth.value.authorized
  ? `用户身份 · ${feishuOauth.value.user?.name || '已登录'}`
  : '应用机器人身份'
</script>

<template>
  <div class="conn">
    <div v-if="IS_DEMO" class="mode-switch" role="tablist" aria-label="账号数据模式">
      <button :class="{ on: mode === 'sample' }" role="tab" :aria-selected="mode === 'sample'" @click="mode = 'sample'">
        示例会话
      </button>
      <button :class="{ on: mode === 'real' }" role="tab" :aria-selected="mode === 'real'" @click="mode = 'real'">
        我的真实账号
      </button>
      <span>{{ mode === 'sample' ? '公开演示数据与真实消息彼此隔离' : '登录后仅展示你本人的数据' }}</span>
    </div>

    <section v-if="IS_DEMO && mode === 'real'" class="card real-panel">
      <header class="real-head">
        <div>
          <span class="real-eyebrow">PRIVATE CONNECTION</span>
          <h2>我的真实账号</h2>
          <p>连接飞书后，只同步你手动勾选的群聊；公开示例不会读取或混入这些消息。</p>
        </div>
        <span class="identity-chip">{{ siteUser ? 'Qoder 已登录' : '需要登录' }}</span>
      </header>

      <p v-if="siteLoading" class="real-empty">正在读取账号状态…</p>
      <div v-else-if="!siteUser" class="real-login">
        <b>先登录 Qoder，再连接你的飞书账号</b>
        <p>登录身份用于隔离每位用户的连接、群聊选择与消息。访客无需登录也能继续浏览示例会话。</p>
        <a class="btn btn-primary" :href="siteLoginUrl('/connectors')">登录并连接真实账号</a>
      </div>
      <div v-else-if="!siteState.configured" class="real-notice">
        <b>真实账号服务尚未完成配置</b>
        <p>站点加密服务尚未就绪。飞书应用仍由每位用户自行填写；当前不会保存任何真实账号数据。</p>
      </div>
      <template v-else>
        <section v-if="!siteState.connection" class="real-app-config">
          <div class="real-app-heading">
            <div>
              <b>填写你自己的飞书应用</b>
              <p>聚光只提供输入与授权入口，不使用开发者的公共应用。凭据按你的 Qoder 账号加密保存，不会回传明文。</p>
            </div>
            <span v-if="siteState.feishu_app_configured" class="identity-chip">已加密保存</span>
          </div>
          <form class="real-app-form" @submit.prevent="saveRealApp">
            <label class="field">飞书开放平台应用 ID（cli_ 开头）
              <input v-model="realAppForm.app_id" name="app_id" autocomplete="off" spellcheck="false"
                maxlength="110" placeholder="cli_xxxxxxxxxxxxxxxx" :disabled="realAppSaving">
            </label>
            <label class="field">App Secret
              <input v-model="realAppForm.app_secret" name="app_secret" type="password" autocomplete="new-password"
                maxlength="512" placeholder="填写你自己的应用密钥" :disabled="realAppSaving">
            </label>
            <div class="real-app-actions">
              <button class="btn btn-primary" type="submit" :disabled="realAppSaving">
                {{ realAppSaving ? '保存中…' : (siteState.feishu_app_configured ? '更新应用凭据' : '加密保存应用凭据') }}
              </button>
              <button v-if="siteState.feishu_app_configured" class="btn mini-btn" type="button"
                :disabled="realAppSaving" @click="clearRealApp">清除</button>
            </div>
          </form>
          <details class="real-app-help">
            <summary>在哪里填写回调地址、申请权限和添加机器人？</summary>
            <ol>
              <li>打开飞书开放平台的「开发者后台 → 你的应用 → 安全设置」，在重定向 URL 中添加下方完整地址。</li>
              <li>在「权限管理」开通：<code>offline_access</code>、<code>im:chat:readonly</code>、<code>im:message:readonly</code>、<code>im:message.group_msg:get_as_user</code>、<code>contact:user.base:readonly</code>，并发布应用版本。</li>
              <li>启用应用机器人，把它添加到你管理的目标群；然后回到这里连接账号并手动勾选群聊。</li>
            </ol>
            <p>授权回调地址</p>
            <code>{{ siteState.callback_url }}</code>
            <p>App Secret 仅在提交时使用。断开飞书账号不会删除应用配置，方便下次重新连接。</p>
          </details>
        </section>

        <div class="real-account">
          <img v-if="siteState.connection?.picture" :src="siteState.connection.picture" alt="">
          <span v-else class="real-avatar">飞</span>
          <div>
            <b>{{ siteState.connection?.display_name || siteUser.name || '飞书账号' }}</b>
            <small>{{ siteState.connection ? '用户身份已连接' : siteState.feishu_app_configured ? '应用已就绪，等待授权' : '尚未保存应用凭据' }}</small>
          </div>
          <button v-if="siteState.connection" class="btn mini-btn" @click="disconnectRealFeishu">断开连接</button>
          <button v-else class="btn btn-primary" :disabled="!siteState.feishu_app_configured"
            @click="startRealFeishu">连接我的飞书账号</button>
        </div>

        <template v-if="siteState.connection">
          <div class="real-layout">
            <aside class="real-chats">
              <div class="real-section-head">
                <b>选择群聊</b>
                <button class="btn mini-btn" @click="loadRealChats">刷新</button>
              </div>
              <p class="real-help">未勾选的群聊不会请求消息接口。</p>
              <div v-for="chat in realChats" :key="chat.id" class="real-chat" :class="{ on: chat.id === activeRealChatId }">
                <input type="checkbox" :checked="chat.selected" :disabled="realSaving" @change="toggleRealChat(chat)">
                <button @click="selectRealChat(chat.id)">
                  <span>{{ chat.chat_name }}</span>
                  <small>{{ chat.selected ? (chat.sync_mode === 'all' ? '全部消息' : '重要消息') : '未监听' }}</small>
                </button>
              </div>
              <p v-if="!realChats.length" class="real-empty">没有发现群聊。请确认飞书应用已启用机器人并加入目标群。</p>
            </aside>

            <div class="real-stream">
              <template v-if="activeRealChat()">
                <div class="real-section-head">
                  <div>
                    <b>{{ activeRealChat().chat_name }}</b>
                    <a :href="realChatUrl(activeRealChat().chat_id)" target="_blank" rel="noopener noreferrer">在飞书打开 ↗</a>
                  </div>
                  <div class="real-sync-actions">
                    <button class="btn" :disabled="realSyncing || !activeRealChat().selected" @click="syncReal(false)">
                      {{ realSyncing ? '同步中…' : '同步最新消息' }}
                    </button>
                    <button v-if="activeRealChat().caught_up === false" class="btn mini-btn" :disabled="realSyncing" @click="syncReal(true)">加载更早</button>
                  </div>
                </div>
                <div class="real-rules">
                  <label>同步范围
                    <select v-model="activeRealChat().sync_mode">
                      <option value="important">仅重要消息（@、关键词、日程待办）</option>
                      <option value="all">这个群的全部文本消息</option>
                    </select>
                  </label>
                  <label>重要关键词
                    <textarea v-model="realKeywordDraft" rows="2" maxlength="1200" placeholder="截止、评审、紧急"></textarea>
                  </label>
                  <button class="btn mini-btn" :disabled="realSaving" @click="saveRealChat">保存规则</button>
                </div>
                <div v-if="realSyncResult" class="real-sync-result">
                  拉取 {{ realSyncResult.fetched }} 条 · 新入库 {{ realSyncResult.added }} 条
                  <span v-if="realSyncResult.hasMore"> · 还可加载更早消息</span>
                </div>
                <p v-for="warning in realSyncResult?.warnings || []" :key="warning" class="real-warning">{{ warning }}</p>
                <div v-for="message in realMessages" :key="message.id" class="real-message">
                  <img v-if="message.sender_avatar_url" :src="message.sender_avatar_url" alt="">
                  <span v-else class="real-avatar empty" aria-hidden="true"></span>
                  <div class="real-message-body">
                    <div class="real-message-meta">
                      <b>{{ message.sender_name || message.sender_id || '系统消息' }}</b>
                      <time>{{ realTime(message.created_at) }}</time>
                      <span v-if="message.important" class="important-chip">重要</span>
                    </div>
                    <p>{{ message.body }}</p>
                    <div v-if="message.links?.length" class="real-links">
                      <a v-for="link in message.links" :key="link" :href="link" target="_blank" rel="noopener noreferrer">{{ link }}</a>
                    </div>
                  </div>
                </div>
                <p v-if="!realMessages.length" class="real-empty">还没有已同步消息。保存规则后点击「同步最新消息」。</p>
              </template>
              <p v-else class="real-empty">从左侧选择一个群聊查看真实消息。</p>
            </div>
          </div>
        </template>
      </template>
      <p v-if="siteFeedback" class="oauth-feedback">{{ siteFeedback }}</p>
    </section>

    <template v-else>

    <section class="card privacy">
      <b>隐私红线</b>
      <p>{{ IS_DEMO
        ? '公开演示只展示示例会话。每位用户自行填写并加密保存飞书应用凭据，连接真实账号后只有手动勾选的群聊会被读取；未勾选的群聊不请求、不拉取、不存储。真实消息按登录用户隔离，令牌加密保存。'
        : '只有你在下面手动勾选的会话会被监听入库；没有勾选的群聊 / 文件夹，聚光不请求、不拉取、不存储任何内容。凭据仅保存在本机数据库，接口永不回传原文。' }}</p>
    </section>

    <div class="grid">
      <section v-for="c in list" :key="c.key" class="card cc"
        :class="{ open: openKey === c.key }">
        <header tabindex="0" role="button" :aria-expanded="openKey === c.key"
          @click="open(c)" @keydown.enter.prevent="open(c)" @keydown.space.prevent="open(c)">
          <span :class="['ch-dot', 'ch-' + c.key]" />
          <b>{{ c.name }}</b>
          <span class="grp" :class="c.ready ? (c.configured ? 'grp-notice' : 'grp-chatter') : 'grp-important'">
            {{ status(c) }}
          </span>
          <span class="arrow">{{ openKey === c.key ? '▾' : '▸' }}</span>
        </header>
        <p class="desc">{{ c.desc }}</p>

        <div v-if="openKey === c.key && c.ready" class="body">
          <div v-if="c.key === 'email'" class="account-switcher">
            <button v-for="a in c.accounts" :key="a.account_key"
              :class="{ on: selectedAccount[c.key] === a.account_key }"
              @click="selectAccount(c, a.account_key)">{{ a.short_label }}</button>
            <button :class="{ on: selectedAccount[c.key] === 'new' }"
              @click="selectAccount(c, 'new')">＋ 添加其他邮箱</button>
          </div>

          <div v-if="c.key === 'feishu'" class="safe-note">
            <b>官方 API 接入要求</b>
            <p>创建自建应用并开启机器人能力，申请 im:chat:readonly、im:message:readonly、
              im:message.group_msg 权限，发布后把机器人加入目标群。使用用户账号登录还需开通
              im:message.group_msg:get_as_user；真实姓名和头像需开通 contact:user.base:readonly。
              外部群需额外开启对外共享；仅同步你手动勾选的群。</p>
          </div>

          <div v-if="c.key === 'feishu'" class="oauth-panel">
            <div class="oauth-head">
              <div>
                <b>飞书账号登录</b>
                <p>使用你本人的飞书账号授权，可读取你可见且手动订阅的群聊。</p>
              </div>
              <span class="identity-chip">{{ feishuIdentity() }}</span>
            </div>
            <div v-if="feishuOauth.authorized" class="oauth-user">
              <img v-if="feishuOauth.user?.avatar_url" :src="feishuOauth.user.avatar_url" alt="">
              <span v-else class="avatar-fallback">{{ feishuOauth.user?.name?.slice(0, 1) || '飞' }}</span>
              <div class="oauth-user-copy">
                <b>{{ feishuOauth.user?.name || '飞书用户' }}</b>
                <small>用户身份授权有效</small>
              </div>
              <button class="btn mini-btn" @click="logoutFeishuOAuth">退出登录</button>
            </div>
            <div v-else class="oauth-actions">
              <button class="btn btn-primary" :disabled="oauthStarting || !configuredFor(c)" @click="startFeishuOAuth">
                {{ oauthStarting ? '正在跳转…' : '登录飞书账号' }}
              </button>
              <span v-if="!configuredFor(c)">请先保存并验证应用凭据</span>
            </div>
            <p v-if="oauthFeedback" class="oauth-feedback" :class="{ ok: oauthFeedback.includes('成功') }">
              {{ oauthFeedback }}
            </p>
            <p class="oauth-help">首次使用需在飞书开发者后台「安全设置 → 重定向 URL」添加：
              <code>http://127.0.0.1:8765/api/connectors/feishu/oauth/callback</code>
            </p>
          </div>

          <div v-if="c.key === 'wechat'" class="safe-note">
            <b>本地只读安全边界</b>
            <p>不会读取微信进程、不会自动取钥、不会 Hook 或注入，也不会联网上传数据。
              当前 PoC 仅读取你提供的静态数据库副本中的文本消息，需手动同步；
              真实 Windows 微信版本兼容性需以你的数据库副本实测。</p>
          </div>

          <div v-for="f in c.fields" :key="f.key" class="field" :class="{ 'check-field': f.type === 'checkbox' }">
            <label>{{ f.label }}</label>
            <select v-if="f.presets" v-model="form[formKey(c)][f.key]">
              <option value="" disabled>选择服务器…</option>
              <option v-for="p in f.presets" :key="p[1]" :value="p[1]">{{ p[0] }}（{{ p[1] }}）</option>
              <option value="__custom">手动输入…</option>
            </select>
            <input v-else-if="f.type === 'checkbox'" type="checkbox" v-model="form[formKey(c)][f.key]">
            <input v-else-if="!f.presets || form[formKey(c)][f.key] === '__custom'"
              :type="f.type || 'text'" v-model="form[formKey(c)][f.key]"
              :placeholder="f.placeholder || ''" autocomplete="off">
            <em v-if="f.hint" class="hint">{{ f.hint }}</em>
          </div>

          <p v-if="configuredFor(c)" class="masked">
            已保存：{{ Object.values(maskedFor(c)).filter(Boolean).join(' · ') }}
          </p>
          <p v-if="c.test && !c.test.ok" class="err">✗ {{ c.test.error }}</p>

          <div class="acts">
            <button class="btn btn-primary"
              :disabled="testing[formKey(c)] || (c.key === 'wechat' && !form[formKey(c)]?.authorized)"
              @click="saveCred(c)">{{ testing[formKey(c)] ? '验证中…' : configuredFor(c) ? '保存并重新验证' : '保存并验证' }}</button>
          </div>

          <template v-if="configuredFor(c)">
            <div class="sec-hd">
              <b>选择要监听的会话</b>
              <button class="btn mini-btn" @click="doDiscover(c)">刷新列表</button>
            </div>
            <p v-if="discover[formKey(c)]?.loading">加载中…</p>
            <p v-else-if="discover[formKey(c)]?.error" class="err">{{ discover[formKey(c)].error }}</p>
            <ul v-else-if="discover[formKey(c)]?.conversations" class="conv-list">
              <li v-for="conv in discover[formKey(c)].conversations" :key="conv.conv_key"
                :class="{ on: isSubbed(c.key, conv.conv_key, c.key === 'email' ? selectedAccount[c.key] : '') }"
                @click="toggleSub(c, conv)">
                <span class="tick">{{ isSubbed(c.key, conv.conv_key, c.key === 'email' ? selectedAccount[c.key] : '') ? '☑' : '☐' }}</span>
                <span class="t">{{ conv.conv_title }}</span>
                <em v-if="isSubbed(c.key, conv.conv_key, c.key === 'email' ? selectedAccount[c.key] : '')">监听中</em>
              </li>
              <li v-if="!discover[formKey(c)].conversations.length" class="empty">
                {{ c.key === 'wechat' ? '没有发现会话，请检查数据库副本与密钥文件' : '没有发现会话（飞书需先把机器人拉进群）' }}
              </li>
            </ul>

            <div class="acts">
              <button class="btn" :disabled="syncing[formKey(c)]" @click="doSync(c)">
                {{ syncing[formKey(c)] ? '同步中…' : '立即同步' }}
              </button>
              <div v-if="syncResult[formKey(c)]" class="sync-feedback">
                <span class="sync-r" :class="{ err: syncResult[formKey(c)].ok === false }">
                  {{ syncResult[formKey(c)].ok === false
                    ? '✗ ' + (syncResult[formKey(c)].error || syncResult[formKey(c)].errors?.join('；') || '同步失败')
                    : `✓ 拉取 ${syncResult[formKey(c)].fetched} 条 · 新入库 ${syncResult[formKey(c)].new} 条` }}
                </span>
                <span v-if="c.key === 'feishu' && syncResult[formKey(c)].identity" class="sync-identity">
                  {{ syncResult[formKey(c)].identity === 'user' ? '本次使用你的飞书账号' : '本次使用应用机器人' }}
                </span>
                <p v-if="syncResult[formKey(c)].warnings?.length" class="sync-warning">
                  {{ syncResult[formKey(c)].warnings.join('；') }}
                </p>
                <p v-if="syncResult[formKey(c)].unresolved_senders" class="sync-warning">
                  仍有 {{ syncResult[formKey(c)].unresolved_senders }} 个发送人未获得昵称。
                  可点击消息旁的“补昵称”手动修正；外部群成员名单不完整时，飞书不会返回其余外部用户昵称。
                </p>
              </div>
            </div>
          </template>
        </div>
      </section>
    </div>

    <section class="card block" v-if="subs.filter(s => s.active).length">
      <header class="blk-hd"><h3>监听清单（{{ subs.filter(s => s.active).length }} 个会话）</h3>
        <span class="blk-sub">未在清单中的会话一律不监听</span></header>
      <ul class="subs">
        <li v-for="s in subs.filter(s => s.active)" :key="subIdentity(s)"
          :class="{ editing: keywordOpen === subIdentity(s) }">
          <div class="sub-row">
            <span :class="['ch-dot', 'ch-' + s.channel_key]" />
            <b>{{ s.conv_title || s.conv_key }}</b>
            <span class="ch-name">{{ subscriptionSource(s) }}</span>
            <span v-if="s.channel_key === 'feishu'" class="kw-summary" :class="{ on: keywordsOf(s).length }">
              {{ keywordsOf(s).length ? `${keywordsOf(s).length} 个关键词` : '默认规则' }}
            </span>
            <div class="sub-actions">
              <button v-if="s.channel_key === 'feishu'" class="btn mini-btn kw-toggle"
                :aria-expanded="keywordOpen === subIdentity(s)" @click="toggleKeywords(s)">
                {{ keywordOpen === subIdentity(s) ? '收起关键词' : '关键词' }}
              </button>
              <button class="btn mini-btn" @click="unsub(s)">停止监听</button>
            </div>
          </div>
          <div v-if="s.channel_key === 'feishu' && keywordOpen === subIdentity(s)" class="kw-editor">
            <div class="kw-heading">
              <label :for="`kw-${subIdentity(s)}`">自定义重要关键词</label>
              <span>命中后标记为「重要」并保留</span>
            </div>
            <textarea :id="`kw-${subIdentity(s)}`" v-model="keywordDraft[subIdentity(s)]" rows="3"
              maxlength="1200" placeholder="例如：截止、评审、紧急&#10;多个关键词用逗号或换行分隔"></textarea>
            <div v-if="parseKeywordDraft(keywordDraft[subIdentity(s)]).length" class="kw-preview">
              <span v-for="keyword in parseKeywordDraft(keywordDraft[subIdentity(s)])" :key="keyword"># {{ keyword }}</span>
            </div>
            <p class="kw-help">仅作用于这个群聊，最多 20 个；保存后点击上方飞书的「立即同步」。</p>
            <div class="kw-actions">
              <button class="btn btn-primary mini-btn" :disabled="keywordSaving[subIdentity(s)]"
                @click="saveKeywords(s)">{{ keywordSaving[subIdentity(s)] ? '保存中…' : '保存关键词' }}</button>
              <button class="btn mini-btn" @click="keywordOpen = ''">取消</button>
              <span v-if="keywordFeedback[subIdentity(s)]" class="kw-feedback"
                :class="{ ok: keywordFeedback[subIdentity(s)].startsWith('已保存') }">
                {{ keywordFeedback[subIdentity(s)] }}
              </span>
            </div>
          </div>
        </li>
      </ul>
    </section>
    </template>
  </div>
</template>

<style scoped>
.conn { display: flex; flex-direction: column; gap: var(--sp-5); }
.privacy { padding: var(--sp-4) var(--sp-5); border-left: 3px solid var(--brand); }
.privacy b { font-family: var(--font-display); font-size: var(--text-md); line-height: 1.35; }
.privacy p { margin: 7px 0 0; font-size: var(--text-sm); color: var(--text-2); line-height: var(--leading-relaxed); }

.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(360px, 1fr)); gap: var(--sp-4); }
.cc { padding: var(--sp-5); }
.cc header { display: flex; align-items: center; gap: var(--sp-2); cursor: pointer; border-radius: 8px; }
.cc header:focus-visible { outline: 2px solid var(--brand); outline-offset: 2px; }
.cc header b { font-family: var(--font-display); font-size: var(--text-md); line-height: 1.35; font-weight: 700; }
.arrow { margin-left: auto; color: var(--text-3); }
.desc { font-size: var(--text-xs); color: var(--text-3); line-height: var(--leading-normal); margin: 9px 0 0; }
.body { margin-top: var(--sp-4); display: flex; flex-direction: column; gap: var(--sp-3); }
.safe-note { padding: 12px 14px; border: 1px solid var(--line); border-left: 3px solid var(--ok); border-radius: 8px; background: var(--surface-2); }
.safe-note b { font-size: var(--text-sm); line-height: 1.4; }
.safe-note p { margin: 5px 0 0; color: var(--text-2); font-size: var(--text-xs); line-height: var(--leading-relaxed); }
.oauth-panel {
  padding: 14px; border: 1px solid var(--line); border-left: 3px solid var(--brand);
  border-radius: 10px; background: var(--surface-2);
}
.oauth-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
.oauth-head b { font-size: var(--text-sm); line-height: 1.4; }
.oauth-head p { margin: 4px 0 0; color: var(--text-2); font-size: var(--text-xs); line-height: var(--leading-relaxed); }
.identity-chip {
  flex-shrink: 0; padding: 3px 8px; border-radius: 999px; background: var(--brand-weak);
  color: var(--brand-strong); font-size: var(--text-2xs); line-height: 1.5;
}
.oauth-user { display: flex; align-items: center; gap: 10px; margin-top: 12px; }
.oauth-user img, .avatar-fallback {
  width: 36px; height: 36px; border-radius: 50%; object-fit: cover; flex-shrink: 0;
  background: var(--brand-weak); color: var(--brand-strong);
}
.avatar-fallback { display: grid; place-items: center; font-size: var(--text-sm); font-weight: 700; }
.oauth-user-copy { display: flex; flex-direction: column; min-width: 0; }
.oauth-user-copy b { font-size: var(--text-sm); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.oauth-user-copy small { color: var(--text-3); font-size: var(--text-2xs); }
.oauth-user .btn { margin-left: auto; }
.oauth-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-top: 12px; }
.oauth-actions span { color: var(--text-3); font-size: var(--text-2xs); }
.oauth-feedback { margin: 10px 0 0; color: var(--warn); font-size: var(--text-xs); line-height: var(--leading-snug); }
.oauth-feedback.ok { color: var(--ok); }
.oauth-help { margin: 10px 0 0; color: var(--text-3); font-size: var(--text-2xs); line-height: 1.6; overflow-wrap: anywhere; }
.oauth-help code { color: var(--text-2); font-size: 11px; }
.sync-identity { color: var(--text-3); font-size: var(--text-2xs); white-space: nowrap; }
.account-switcher { display: flex; flex-wrap: wrap; gap: 6px; padding-bottom: 2px; }
.account-switcher button {
  border: 1px solid var(--line); background: var(--surface-2); color: var(--text-2);
  border-radius: 999px; padding: 6px 10px; font-size: var(--text-xs); line-height: 1.3; max-width: 100%;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.account-switcher button.on { border-color: var(--brand); background: var(--brand-weak); color: var(--brand-strong); }

.field { display: flex; flex-direction: column; gap: 7px; }
.field label { font-size: var(--text-xs); line-height: 1.4; color: var(--text-2); font-weight: 600; }
.field input, .field select {
  height: 40px; border: 1px solid var(--line); border-radius: 8px;
  padding: 0 12px; background: var(--surface-2); font-size: var(--text-base); line-height: 1.3;
}
.field input:focus-visible { outline: 2px solid var(--brand); outline-offset: 1px; }
.check-field { display: grid; grid-template-columns: 18px minmax(0, 1fr); align-items: start; column-gap: 8px; }
.check-field label { grid-column: 2; grid-row: 1; line-height: 1.5; cursor: pointer; }
.check-field input { grid-column: 1; grid-row: 1; width: 16px; height: 16px; margin: 1px 0 0; accent-color: var(--brand); }
.check-field .hint { grid-column: 2; }
.hint { font-size: var(--text-xs); line-height: var(--leading-snug); color: var(--text-3); font-style: normal; }
.masked { font-size: var(--text-xs); line-height: var(--leading-snug); color: var(--text-3); }
.err { font-size: var(--text-xs); line-height: var(--leading-snug); color: var(--warn); }

.acts { display: flex; align-items: center; gap: var(--sp-3); margin-top: var(--sp-1); }
.sec-hd { display: flex; align-items: center; justify-content: space-between; margin-top: var(--sp-3); }
.sec-hd b { font-size: var(--text-sm); font-weight: 650; }

.conv-list { list-style: none; margin: 0; padding: 0; max-height: 260px; overflow: auto; }
.conv-list li {
  display: flex; align-items: center; gap: var(--sp-2); padding: 7px var(--sp-2);
  border-radius: 8px; cursor: pointer; font-size: var(--text-sm);
}
.conv-list li:hover { background: var(--surface-2); }
.conv-list li.on { background: var(--brand-weak); }
.conv-list .tick { color: var(--brand-strong); }
.conv-list .t { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.conv-list em {
  font-style: normal; margin-left: auto; font-size: var(--text-2xs); color: var(--brand-strong);
}
.empty { font-size: var(--text-xs); color: var(--text-3); }
.sync-r { font-size: var(--text-xs); color: var(--text-2); }
.sync-feedback { min-width: 0; }
.sync-warning { margin: 6px 0 0; color: var(--warn); font-size: var(--text-xs); line-height: var(--leading-snug); }

.block { padding: var(--sp-5); }
.blk-hd { display: flex; align-items: baseline; gap: var(--sp-3); margin-bottom: var(--sp-3); }
.blk-hd h3 { margin: 0; font-size: var(--text-lg); font-weight: 700; }
.blk-sub { font-size: var(--text-xs); color: var(--text-3); margin-left: auto; }
.subs { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 2px; }
.subs li { padding: 8px 4px; border-radius: 10px; }
.subs li:hover { background: var(--surface-2); }
.subs li.editing { background: var(--surface-2); }
.sub-row { display: flex; align-items: center; gap: var(--sp-3); min-width: 0; }
.sub-row b { font-size: var(--text-sm); font-weight: 650; }
.ch-name { font-size: var(--text-xs); color: var(--text-3); }
.kw-summary {
  flex-shrink: 0; padding: 2px 8px; border: 1px solid var(--line); border-radius: 999px;
  font-size: var(--text-2xs); line-height: 1.5; color: var(--text-3); font-variant-numeric: tabular-nums;
}
.kw-summary.on { border-color: transparent; background: var(--brand-weak); color: var(--brand-strong); }
.sub-actions { display: flex; align-items: center; gap: 6px; margin-left: auto; flex-shrink: 0; }
.kw-toggle { color: var(--brand-strong); }
.kw-editor {
  margin: 10px 0 4px 26px; padding: 14px 16px; border: 1px solid var(--line);
  border-left: 3px solid var(--brand); border-radius: 8px; background: var(--surface);
}
.kw-heading { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; }
.kw-heading label { font-size: var(--text-sm); font-weight: 650; color: var(--text); }
.kw-heading span { font-size: var(--text-2xs); color: var(--text-3); }
.kw-editor textarea {
  width: 100%; min-height: 76px; margin-top: 10px; padding: 10px 12px; resize: vertical;
  border: 1px solid var(--line); border-radius: 8px; background: var(--surface-2);
  color: var(--text); font: inherit; font-size: var(--text-sm); line-height: 1.6;
}
.kw-editor textarea:focus-visible { outline: 2px solid var(--brand); outline-offset: 1px; }
.kw-preview { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 9px; }
.kw-preview span {
  max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  padding: 3px 9px; border-radius: 999px; background: var(--brand-weak);
  color: var(--brand-strong); font-size: var(--text-2xs); line-height: 1.5;
}
.kw-help { margin: 9px 0 0; color: var(--text-3); font-size: var(--text-2xs); line-height: 1.6; }
.kw-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
.kw-feedback { color: var(--warn); font-size: var(--text-2xs); line-height: 1.5; }
.kw-feedback.ok { color: var(--ok); }

.mode-switch {
  display: flex; align-items: center; gap: 6px; padding: 6px;
  border: 1px solid var(--line); border-radius: 999px; background: var(--surface-2);
  width: fit-content; max-width: 100%; flex-wrap: wrap;
}
.mode-switch button {
  border: 0; border-radius: 999px; padding: 8px 16px; cursor: pointer;
  background: transparent; color: var(--text-2); font: inherit; font-size: var(--text-sm);
}
.mode-switch button.on { background: var(--surface); color: var(--brand-strong); box-shadow: 0 2px 10px rgb(31 41 55 / 8%); }
.mode-switch span { padding: 0 10px; color: var(--text-3); font-size: var(--text-2xs); }
.real-panel { padding: var(--sp-5); }
.real-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; }
.real-eyebrow { color: var(--brand-strong); font-size: 10px; font-weight: 700; letter-spacing: .12em; }
.real-head h2 { margin: 5px 0 0; font-family: var(--font-display); font-size: var(--text-xl); line-height: 1.3; }
.real-head p { margin: 7px 0 0; color: var(--text-2); font-size: var(--text-sm); line-height: var(--leading-relaxed); }
.real-login, .real-notice {
  margin-top: var(--sp-4); padding: 18px; border: 1px solid var(--line);
  border-left: 3px solid var(--brand); border-radius: 10px; background: var(--surface-2);
}
.real-login b, .real-notice b { font-size: var(--text-md); }
.real-login p, .real-notice p { margin: 7px 0 12px; color: var(--text-2); font-size: var(--text-sm); line-height: var(--leading-relaxed); }
.real-notice code { display: block; overflow-wrap: anywhere; color: var(--text-2); font-size: 11px; line-height: 1.6; }
.real-app-config { margin-top: var(--sp-4); padding: 16px; border: 1px solid var(--line); border-left: 3px solid var(--brand); border-radius: 10px; background: var(--surface-2); }
.real-app-heading { display: flex; align-items: flex-start; justify-content: space-between; gap: 14px; }
.real-app-heading b { font-size: var(--text-sm); line-height: 1.5; }
.real-app-heading p { margin: 5px 0 0; color: var(--text-2); font-size: var(--text-xs); line-height: var(--leading-relaxed); }
.real-app-form { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 12px; margin-top: 14px; }
.real-app-form .field { color: var(--text-2); font-size: var(--text-xs); line-height: 1.5; }
.real-app-form input { width: 100%; height: 40px; padding: 0 12px; border: 1px solid var(--line); border-radius: 8px; background: var(--surface); color: var(--text); font: inherit; font-size: var(--text-sm); }
.real-app-form input:focus-visible { outline: 2px solid var(--brand); outline-offset: 1px; }
.real-app-actions { grid-column: 1 / -1; display: flex; gap: 8px; }
.real-app-help { margin-top: 12px; color: var(--text-3); font-size: var(--text-xs); line-height: 1.7; }
.real-app-help summary { width: fit-content; cursor: pointer; color: var(--text-2); }
.real-app-help ol { margin: 10px 0; padding-left: 20px; }
.real-app-help li + li { margin-top: 5px; }
.real-app-help p { margin: 9px 0 4px; }
.real-app-help code { display: block; overflow-wrap: anywhere; color: var(--text-2); font-size: 11px; }
.real-account { display: flex; align-items: center; gap: 12px; margin-top: var(--sp-4); padding: 14px 16px; border-radius: 10px; background: var(--surface-2); }
.real-account img, .real-avatar { width: 40px; height: 40px; border-radius: 50%; object-fit: cover; flex-shrink: 0; }
.real-avatar { display: grid; place-items: center; background: var(--brand-weak); color: var(--brand-strong); font-weight: 700; }
.real-account > div { display: flex; flex-direction: column; min-width: 0; }
.real-account b { font-size: var(--text-sm); }
.real-account small { color: var(--text-3); font-size: var(--text-2xs); }
.real-account .btn { margin-left: auto; }
.real-layout { display: grid; grid-template-columns: minmax(240px, 300px) minmax(0, 1fr); gap: var(--sp-4); margin-top: var(--sp-4); }
.real-chats { border: 1px solid var(--line); border-radius: 10px; padding: 12px; max-height: 680px; overflow: auto; }
.real-stream { min-width: 0; }
.real-section-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 8px; }
.real-section-head b { font-size: var(--text-sm); }
.real-section-head a { color: #2563eb; font-size: var(--text-2xs); text-decoration: underline; text-underline-offset: 3px; }
.real-help { margin: 0 0 10px; color: var(--text-3); font-size: var(--text-2xs); line-height: 1.5; }
.real-chat { display: flex; align-items: center; gap: 9px; border-radius: 8px; padding: 7px; }
.real-chat.on { background: var(--brand-weak); }
.real-chat input { accent-color: var(--brand); flex-shrink: 0; }
.real-chat button { display: flex; flex: 1; flex-direction: column; min-width: 0; border: 0; background: transparent; color: var(--text); text-align: left; cursor: pointer; font: inherit; }
.real-chat button span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: var(--text-sm); }
.real-chat button small { margin-top: 2px; color: var(--text-3); font-size: var(--text-2xs); }
.real-sync-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }
.real-rules { display: grid; grid-template-columns: minmax(180px, 1fr) minmax(180px, 1.4fr) auto; align-items: end; gap: 10px; margin: 12px 0; padding: 12px; border-radius: 10px; background: var(--surface-2); }
.real-rules label { display: flex; flex-direction: column; gap: 6px; color: var(--text-2); font-size: var(--text-xs); }
.real-rules select, .real-rules textarea { width: 100%; border: 1px solid var(--line); border-radius: 8px; padding: 8px 10px; background: var(--surface); color: var(--text); font: inherit; font-size: var(--text-sm); }
.real-rules textarea { resize: vertical; line-height: 1.5; }
.real-sync-result { margin: 8px 0; color: var(--ok); font-size: var(--text-xs); }
.real-warning { margin: 7px 0; color: var(--warn); font-size: var(--text-xs); line-height: 1.5; }
.real-message { display: flex; align-items: flex-start; gap: 10px; padding: 13px 4px; border-bottom: 1px solid var(--line); }
.real-message img, .real-message .real-avatar { width: 32px; height: 32px; }
.real-avatar.empty { background: var(--surface-2); border: 1px solid var(--line); }
.real-message-body { min-width: 0; flex: 1; }
.real-message-meta { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.real-message-meta b { font-size: var(--text-sm); }
.real-message-meta time { padding: 2px 8px; border-radius: 999px; background: var(--surface-2); color: var(--text-3); font-size: 10px; }
.important-chip { padding: 2px 7px; border-radius: 999px; background: var(--brand-weak); color: var(--brand-strong); font-size: 10px; }
.real-message-body p { margin: 7px 0 0; white-space: pre-wrap; overflow-wrap: anywhere; color: var(--text); font-size: var(--text-sm); line-height: 1.75; }
.real-links { display: flex; flex-direction: column; gap: 4px; margin-top: 8px; }
.real-links a { color: #2563eb; font-size: var(--text-xs); text-decoration: underline; text-underline-offset: 3px; overflow-wrap: anywhere; }
.real-empty { padding: 18px 4px; color: var(--text-3); font-size: var(--text-sm); line-height: 1.6; }

@media (max-width: 960px) {
  .real-app-form { grid-template-columns: 1fr; }
  .real-app-actions { grid-column: auto; }
  .real-layout { grid-template-columns: 1fr; }
  .real-chats { max-height: 260px; }
  .real-rules { grid-template-columns: 1fr; }
}
@media (max-width: 768px) {
  .grid { grid-template-columns: 1fr; }
  .blk-hd, .sec-hd { align-items: flex-start; flex-direction: column; gap: 4px; }
  .oauth-head { flex-direction: column; gap: 7px; }
  .blk-sub { margin-left: 0; }
  .sub-row { flex-wrap: wrap; gap: 6px 12px; }
  .sub-actions { margin-left: auto; }
  .kw-editor { margin-left: 0; }
  .kw-heading { align-items: flex-start; flex-direction: column; gap: 3px; }
}
</style>
