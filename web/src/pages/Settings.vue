<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import ModelProviders from '../components/ModelProviders.vue'
import Mascot from '../components/Mascot.vue'
import { get, post } from '../api.js'

const props = defineProps({
  themeMode: { type: String, default: 'light' },
  homePage: { type: String, default: 'overview' },
  notifications: { type: Boolean, default: true },
  fontSize: { type: String, default: 'standard' }
})
const emit = defineEmits(['back', 'theme', 'home', 'notifications', 'font-size', 'navigate'])

const VERSION = '0.1.0'
const navGroups = [
  { label: '个人', items: [
    { key: 'profile', label: '个人资料', icon: 'user' },
    { key: 'general', label: '常规', icon: 'settings' },
    { key: 'appearance', label: '外观', icon: 'palette' },
    { key: 'models', label: '模型', icon: 'sparkles' }
  ] },
  { label: '工作空间', items: [
    { key: 'agents', label: '智能体与员工', icon: 'bot' },
    { key: 'tasks', label: '任务与自动化', icon: 'activity' },
    { key: 'permissions', label: '工作区与权限', icon: 'shield' },
    { key: 'shortcuts', label: '快捷操作', icon: 'command' }
  ] },
  { label: '数据与连接', items: [
    { key: 'data', label: '数据与隐私', icon: 'database' },
    { key: 'integrations', label: '扩展与渠道', icon: 'grid' },
    { key: 'about', label: '关于聚光', icon: 'info' }
  ] }
]
const icons = {
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  settings: '<path d="M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7Zm7.4 2.3 1.8-1.1-1.8-3.1-2.1.7a8 8 0 0 0-1.7-1L15.2 4h-3.6l-.4 2.3a8 8 0 0 0-1.7 1l-2.1-.7-1.8 3.1 1.8 1.1a8 8 0 0 0 0 2l-1.8 1.1 1.8 3.1 2.1-.7a8 8 0 0 0 1.7 1l.4 2.3h3.6l.4-2.3a8 8 0 0 0 1.7-1l2.1.7 1.8-3.1-1.8-1.1a8 8 0 0 0 0-2Z"/>',
  palette: '<path d="M12 3a9 9 0 1 0 0 18h1.4a1.6 1.6 0 0 0 1.1-2.7 1.6 1.6 0 0 1 1.1-2.7H18a3 3 0 0 0 3-3A9 9 0 0 0 12 3Z"/><circle cx="7.5" cy="11" r=".8"/><circle cx="10" cy="7" r=".8"/><circle cx="15" cy="7.5" r=".8"/>',
  sparkles: '<path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3Zm7 12 .8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15Z"/>',
  bot: '<rect x="4" y="7" width="16" height="13" rx="4"/><path d="M12 3v4M8 12v2m8-2v2m-7 4h6"/>',
  activity: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
  shield: '<path d="m12 3 8 3v6c0 5-3.4 8-8 9-4.6-1-8-4-8-9V6l8-3Z"/><path d="m8.5 12 2.3 2.3 4.7-4.7"/>',
  command: '<path d="M9 7V5a2 2 0 1 0-2 2h10a2 2 0 1 0-2-2v14a2 2 0 1 0 2-2H7a2 2 0 1 0 2 2V7Z"/>',
  database: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v7c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12v7c0 1.7 3.6 3 8 3s8-1.3 8-3v-7"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10v.2"/>',
  search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
  chevron: '<path d="m9 18 6-6-6-6"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>',
  moon: '<path d="M20 15.2A8.5 8.5 0 0 1 8.8 4a8.5 8.5 0 1 0 11.2 11.2Z"/>',
  monitor: '<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8m-4-4v4"/>'
}
const active = ref('profile')
const query = ref('')
const audit = ref([])
const msg = ref('')
const busy = ref(false)
const profile = ref({ name: '小聚', role: '本地优先的智能工作助手' })
const themes = [
  { key: 'light', label: '浅色', icon: 'sun' },
  { key: 'dark', label: '深色', icon: 'moon' },
  { key: 'system', label: '跟随系统', icon: 'monitor' }
]
const pages = [
  { key: 'overview', label: '纵览' }, { key: 'messages', label: '消息流' },
  { key: 'calendar', label: '日历' }, { key: 'chat', label: '新对话' },
  { key: 'tasks', label: '事项与任务' }, { key: 'workbench', label: '工作台' },
  { key: 'connectors', label: '渠道接入' }
]
const filteredGroups = computed(() => navGroups.map(group => ({
  ...group,
  items: group.items.filter(item => !query.value.trim() || item.label.includes(query.value.trim()))
})).filter(group => group.items.length))
const pageTitle = computed(() => navGroups.flatMap(group => group.items).find(item => item.key === active.value)?.label || '设置')
const isMac = /Mac|iPhone|iPad/.test(navigator.platform)
const shortcutKey = isMac ? '⌘' : 'Ctrl'

function readProfile() {
  try { profile.value = { ...profile.value, ...JSON.parse(localStorage.getItem('fi-profile') || '{}') } } catch { /* 使用默认资料 */ }
}
function saveProfile() {
  profile.value.name = profile.value.name.trim() || '小聚'
  localStorage.setItem('fi-profile', JSON.stringify(profile.value))
  window.dispatchEvent(new Event('fi-profile-changed'))
  msg.value = '个人资料已保存在本机'
}
function selectPanel(key) { active.value = key; msg.value = '' }
function navigate(tab, panel = '') {
  emit('navigate', tab, panel)
}
async function loadAudit() { audit.value = await get('/audit') }
async function reseed() {
  if (!window.confirm('重置演示数据集会覆盖当前演示消息、日程与待办。真实渠道数据不会被重置，是否继续？')) return
  busy.value = true
  try {
    await post('/seed')
    msg.value = '演示数据集已重置'
    await loadAudit()
  } catch (error) { msg.value = error.message }
  finally { busy.value = false }
}
function exportPreferences() {
  const data = {
    profile: profile.value,
    preferences: { theme: props.themeMode, homePage: props.homePage, notifications: props.notifications, fontSize: props.fontSize },
    exported_at: new Date().toISOString()
  }
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'focusin-preferences.json'
  link.click()
  URL.revokeObjectURL(url)
  msg.value = '偏好设置已导出；消息与模型密钥不包含在此文件中'
}
function clearPreferences() {
  if (!window.confirm('恢复默认外观、首页与资料设置？不会删除消息、知识库或模型配置。')) return
  localStorage.removeItem('fi-profile')
  localStorage.removeItem('fi-home')
  localStorage.removeItem('fi-font-size')
  emit('theme', 'light')
  emit('home', 'overview')
  emit('font-size', 'standard')
  readProfile()
  profile.value = { name: '小聚', role: '本地优先的智能工作助手' }
  saveProfile()
  msg.value = '偏好设置已恢复默认'
}
watch(active, key => { if (key === 'data' || key === 'permissions') loadAudit().catch(() => {}) })
watch(query, value => {
  const match = filteredGroups.value.flatMap(group => group.items)[0]
  if (value.trim() && match) active.value = match.key
})
onMounted(() => {
  readProfile()
  if (active.value === 'data' || active.value === 'permissions') loadAudit().catch(() => {})
})
</script>

<template>
  <div class="settings-page">
    <aside class="settings-sidebar">
      <button class="back-link" type="button" @click="emit('back')"><span>←</span>返回应用</button>
      <label class="settings-search"><svg viewBox="0 0 24 24" v-html="icons.search" /><input v-model="query" placeholder="搜索设置…" aria-label="搜索设置" /></label>
      <nav aria-label="设置分类">
        <section v-for="group in filteredGroups" :key="group.label">
          <p>{{ group.label }}</p>
          <button v-for="item in group.items" :key="item.key" type="button" :class="{ active: active === item.key }" @click="selectPanel(item.key)">
            <svg viewBox="0 0 24 24" v-html="icons[item.icon]" /><span>{{ item.label }}</span>
          </button>
        </section>
        <p v-if="!filteredGroups.length" class="no-result">没有匹配的设置</p>
      </nav>
      <div class="local-badge"><i />本地运行 · 数据留在本机</div>
    </aside>

    <main class="settings-main">
      <header class="settings-header"><div><p>FOCUSIN SETTINGS</p><h1>{{ pageTitle }}</h1></div><span v-if="msg" class="save-note">{{ msg }}</span></header>
      <div class="settings-content">
        <section v-if="active === 'profile'" class="profile-panel">
          <div class="profile-dots" />
          <div class="profile-identity"><div class="profile-avatar"><Mascot mood="happy" :size="66" /></div><div><h2>{{ profile.name }}</h2><p>{{ profile.role }}</p><span>本地账户 · 聚光工作空间</span></div><button class="btn btn-brand" @click="saveProfile">保存资料</button></div>
          <div class="profile-form"><label>显示名称<input v-model="profile.name" maxlength="32" placeholder="你的名称" /></label><label>个人简介<textarea v-model="profile.role" maxlength="120" rows="3" placeholder="你希望小聚如何协助你？" /></label></div>
          <div class="privacy-strip"><b>你的资料只保存在这台设备</b><span>聚光不要求注册云端账户，也不会上传你的消息、文件或模型密钥。</span></div>
        </section>

        <section v-else-if="active === 'general'" class="settings-card">
          <div class="setting-row"><div><b>启动时进入</b><p>打开聚光后默认显示的工作页面。</p></div><select :value="props.homePage" @change="emit('home', $event.target.value)"><option v-for="page in pages" :key="page.key" :value="page.key">{{ page.label }}</option></select></div>
          <div class="setting-row"><div><b>消息提醒</b><p>在顶栏显示待确认日程提醒。</p></div><button class="switch" :class="{ on: props.notifications }" role="switch" :aria-checked="props.notifications" @click="emit('notifications', !props.notifications)"><span /></button></div>
          <div class="setting-row"><div><b>界面字号</b><p>调整应用正文与控件的显示密度。</p></div><div class="segmented"><button v-for="size in [{key:'compact',label:'紧凑'},{key:'standard',label:'标准'},{key:'large',label:'大字'}]" :key="size.key" :class="{on:props.fontSize===size.key}" @click="emit('font-size',size.key)">{{ size.label }}</button></div></div>
          <div class="setting-row"><div><b>语音输入</b><p>在新对话输入框中点击麦克风即可使用浏览器语音识别。</p></div><button class="btn" @click="emit('back'); emit('navigate','chat')">前往新对话</button></div>
        </section>

        <section v-else-if="active === 'appearance'" class="settings-card">
          <div class="section-intro"><h2>选择聚光的外观</h2><p>主题偏好会立即生效，并保存在本机。</p></div>
          <div class="theme-grid"><button v-for="theme in themes" :key="theme.key" :class="{on:props.themeMode===theme.key}" @click="emit('theme',theme.key)"><div :class="['theme-preview',theme.key]"><i /><i /><i /></div><span><svg viewBox="0 0 24 24" v-html="icons[theme.icon]" />{{ theme.label }}</span><b v-if="props.themeMode===theme.key"><svg viewBox="0 0 24 24" v-html="icons.check" /></b></button></div>
        </section>

        <section v-else-if="active === 'models'" class="model-panel"><div class="section-intro"><h2>模型供应商</h2><p>使用你自己的 API Key 连接模型。密钥仅保存在本地，不会上传到聚光云端。</p></div><ModelProviders /></section>

        <section v-else-if="active === 'agents'" class="settings-card">
          <div class="section-intro"><h2>智能体与数字员工</h2><p>配置角色、提示词、工作流和运行记录。</p></div>
          <button class="nav-card" @click="navigate('workbench','agents')"><span class="nav-icon"><svg viewBox="0 0 24 24" v-html="icons.bot" /></span><div><b>智能体</b><p>创建和运行可复用的智能体配置。</p></div><svg viewBox="0 0 24 24" v-html="icons.chevron" /></button>
          <button class="nav-card" @click="navigate('workbench','employees')"><span class="nav-icon"><svg viewBox="0 0 24 24" v-html="icons.user" /></span><div><b>数字员工</b><p>以卡片管理角色、工作流、日程与外部应用。</p></div><svg viewBox="0 0 24 24" v-html="icons.chevron" /></button>
        </section>

        <section v-else-if="active === 'tasks'" class="settings-card">
          <div class="section-intro"><h2>任务、工作流与自动化</h2><p>查看执行状态，调整计划，或立即运行已配置的自动化。</p></div>
          <button class="nav-card" @click="navigate('tasks')"><span class="nav-icon"><svg viewBox="0 0 24 24" v-html="icons.activity" /></span><div><b>事项与任务</b><p>跟进待办、授权中的计划和等待验收的工作。</p></div><svg viewBox="0 0 24 24" v-html="icons.chevron" /></button>
          <button class="nav-card" @click="navigate('workbench','automations')"><span class="nav-icon"><svg viewBox="0 0 24 24" v-html="icons.settings" /></span><div><b>工作流与自动化</b><p>搭建节点流程，安排定时执行并查看运行历史。</p></div><svg viewBox="0 0 24 24" v-html="icons.chevron" /></button>
        </section>

        <section v-else-if="active === 'permissions'" class="settings-card">
          <div class="section-intro"><h2>权限与安全边界</h2><p>聚光默认只读，敏感操作需要你的明确授权。</p></div>
          <div class="permission-list"><div><b>已订阅会话</b><p>仅检索你手动选择监听的群聊与邮件。</p><button class="btn" @click="navigate('connectors')">管理渠道</button></div><div><b>本地工作区</b><p>默认只读；写入操作逐次审批。</p><button class="btn" @click="navigate('workbench','workspaces')">管理工作区</button></div><div><b>外发动作</b><p>只生成草稿，不会代发邮件或消息。</p><span class="safe-tag">始终启用</span></div></div>
          <div class="audit-head"><h3>最近工具调用</h3><button class="text-btn" @click="navigate('workbench','audit')">完整审计 →</button></div>
          <div v-if="audit.length" class="audit-list"><div v-for="item in audit.slice(0,6)" :key="item.id"><span>{{ item.ts }}</span><b>{{ item.tool }}</b><em>{{ item.risk }}</em></div></div><p v-else class="empty">暂无工具调用记录。</p>
        </section>

        <section v-else-if="active === 'shortcuts'" class="settings-card">
          <div class="section-intro"><h2>快捷操作</h2><p>减少鼠标操作，快速回到重要工作。</p></div>
          <div class="shortcut-list"><div><span>打开设置</span><kbd>{{ shortcutKey }} + ,</kbd></div><div><span>关闭弹窗或菜单</span><kbd>Esc</kbd></div><div><span>切换设置分类</span><kbd>Tab</kbd></div><div><span>确认按钮或发送消息</span><kbd>Enter</kbd></div></div>
          <div class="quick-grid"><button v-for="page in pages" :key="page.key" @click="navigate(page.key)">{{ page.label }}<span>→</span></button></div>
        </section>

        <section v-else-if="active === 'data'" class="settings-card">
          <div class="section-intro"><h2>数据与隐私</h2><p>管理本机偏好、演示数据与工具审计。</p></div>
          <div class="setting-row"><div><b>导出偏好设置</b><p>下载个人资料与外观偏好，不包含消息、文件或 API Key。</p></div><button class="btn" @click="exportPreferences">导出 JSON</button></div>
          <div class="setting-row"><div><b>恢复默认偏好</b><p>重置外观、首页和个人资料，不删除业务数据。</p></div><button class="btn" @click="clearPreferences">恢复默认</button></div>
          <div class="setting-row"><div><b>演示数据集</b><p>恢复演示消息、日程与待办，不影响已连接的真实渠道。</p></div><button class="btn" :disabled="busy" @click="reseed">{{ busy ? '重置中…' : '重置演示数据' }}</button></div>
          <div class="audit-head"><h3>最近工具调用</h3><button class="text-btn" @click="navigate('workbench','audit')">完整审计 →</button></div>
          <div v-if="audit.length" class="audit-list"><div v-for="item in audit.slice(0,6)" :key="item.id"><span>{{ item.ts }}</span><b>{{ item.tool }}</b><em>{{ item.risk }}</em></div></div><p v-else class="empty">暂无工具调用记录。</p>
        </section>

        <section v-else-if="active === 'integrations'" class="settings-card">
          <div class="section-intro"><h2>扩展与渠道</h2><p>连接消息平台、外部知识库和智能体应用。</p></div>
          <button class="nav-card" @click="navigate('connectors')"><span class="nav-icon"><svg viewBox="0 0 24 24" v-html="icons.grid" /></span><div><b>渠道接入</b><p>管理飞书、邮箱与订阅会话。</p></div><svg viewBox="0 0 24 24" v-html="icons.chevron" /></button>
          <button class="nav-card" @click="navigate('workbench','extensions')"><span class="nav-icon"><svg viewBox="0 0 24 24" v-html="icons.sparkles" /></span><div><b>扩展应用</b><p>Trae、DeepSeek Harness、Figma、WorkBuddy、Kimi 与豆包。</p></div><svg viewBox="0 0 24 24" v-html="icons.chevron" /></button>
          <button class="nav-card" @click="navigate('workbench','knowledge')"><span class="nav-icon"><svg viewBox="0 0 24 24" v-html="icons.database" /></span><div><b>知识库</b><p>管理本地文档、Obsidian 与 Ima 知识源。</p></div><svg viewBox="0 0 24 24" v-html="icons.chevron" /></button>
        </section>

        <section v-else class="about-panel">
          <div class="about-brand"><Mascot mood="happy" :size="72" /><div><p>ABOUT FOCUSIN</p><h2>聚光 FocusIn</h2><span>版本 {{ VERSION }}</span></div></div>
          <p class="about-desc">本地优先的消息聚合、AI 分诊与智能体工作平台。聚合消息，聚焦要事。</p>
          <div class="about-principles"><div><b>只读你选择的内容</b><span>仅同步已订阅会话与明确保存的资料。</span></div><div><b>重要操作由你确认</b><span>外发只起草，工作区写入逐次审批。</span></div><div><b>证据留在本地</b><span>授权、审批与工具调用均保留审计记录。</span></div></div>
          <div class="release-note"><b>v0.1.0 · 当前版本</b><p>多供应商模型、工作流搭建、自动化历史、数字员工、外部知识库与六个官方扩展图标。</p></div>
        </section>
      </div>
    </main>
  </div>
</template>

<style scoped>
.settings-page { min-height: 100%; display: grid; grid-template-columns: 248px minmax(0,1fr); background: var(--bg); }
.settings-sidebar { position: sticky; top: 0; height: 100vh; display: flex; flex-direction: column; padding: 24px 16px 18px; border-right: 1px solid var(--line); background: color-mix(in srgb,var(--brand-weak) 48%,var(--surface)); }
.back-link { display: flex; align-items: center; gap: 9px; width: fit-content; margin: 0 8px 22px; padding: 6px 2px; border: 0; background: transparent; color: var(--text-2); font: inherit; font-size: 13px; cursor: pointer; }.back-link span { font-size: 20px; }.back-link:hover { color: var(--brand-strong); }
.settings-search { display: flex; align-items: center; gap: 8px; margin: 0 4px 20px; padding: 9px 12px; border: 1px solid var(--line); border-radius: 10px; background: var(--surface); }.settings-search svg { width: 16px; height: 16px; flex: 0 0 16px; fill: none; stroke: var(--text-3); stroke-width: 1.8; stroke-linecap: round; }.settings-search input { width: 100%; min-width: 0; border: 0; outline: 0; background: transparent; color: var(--text); font: inherit; font-size: 12px; }
.settings-sidebar nav { flex: 1; overflow-y: auto; scrollbar-width: thin; }.settings-sidebar nav section { margin-bottom: 19px; }.settings-sidebar nav section > p { margin: 0 10px 7px; color: var(--text-3); font-size: 10px; font-weight: 650; letter-spacing: .06em; }.settings-sidebar nav button { width: 100%; display: flex; align-items: center; gap: 11px; padding: 9px 11px; border: 0; border-radius: 9px; background: transparent; color: var(--text-2); font: inherit; font-size: 13px; text-align: left; cursor: pointer; }.settings-sidebar nav button svg { width: 17px; height: 17px; fill: none; stroke: currentColor; stroke-width: 1.65; stroke-linecap: round; stroke-linejoin: round; }.settings-sidebar nav button:hover { background: color-mix(in srgb,var(--surface) 65%,transparent); }.settings-sidebar nav button.active { background: var(--surface); color: var(--brand-strong); font-weight: 650; box-shadow: var(--shadow-1); }.no-result { padding: 10px; color: var(--text-3); font-size: 12px; }
.local-badge { display: flex; align-items: center; gap: 7px; padding: 13px 9px 0; border-top: 1px solid var(--line); color: var(--text-3); font-size: 10px; }.local-badge i { width: 6px; height: 6px; border-radius: 50%; background: var(--ok); }
.settings-main { min-width: 0; padding: 40px clamp(28px,5vw,76px) 70px; }.settings-header { display: flex; align-items: flex-end; justify-content: space-between; gap: 20px; max-width: 920px; margin: 0 auto 26px; }.settings-header p { margin: 0 0 7px; color: var(--brand-strong); font-size: 10px; font-weight: 700; letter-spacing: .14em; }.settings-header h1 { margin: 0; font-size: clamp(25px,3vw,32px); letter-spacing: -.035em; }.save-note { max-width: 45%; color: var(--ok); font-size: 11px; line-height: 1.5; text-align: right; }.settings-content { max-width: 920px; margin: 0 auto; }
.profile-panel,.settings-card,.about-panel { padding: clamp(22px,3vw,32px); border: 1px solid var(--line); border-radius: 18px; background: var(--surface); box-shadow: var(--shadow-1); }.profile-panel { position: relative; overflow: hidden; }.profile-dots { position: absolute; inset: 0 0 auto; height: 116px; opacity: .35; background-image: radial-gradient(var(--brand) .7px,transparent .7px); background-size: 13px 13px; mask-image: linear-gradient(to bottom,#000,transparent); pointer-events: none; }.profile-identity { position: relative; display: flex; align-items: center; gap: 20px; padding: 8px 0 28px; border-bottom: 1px solid var(--line); }.profile-avatar { width: 82px; height: 82px; display: grid; place-items: center; flex: 0 0 82px; border: 4px solid var(--surface); border-radius: 50%; background: var(--brand-weak); box-shadow: 0 0 0 1px var(--line); }.profile-identity > div:nth-child(2) { flex: 1; }.profile-identity h2 { margin: 0 0 5px; font-size: 24px; letter-spacing: -.02em; }.profile-identity p { margin: 0 0 6px; color: var(--text-2); font-size: 13px; }.profile-identity span { color: var(--text-3); font-size: 11px; }.profile-form { display: grid; grid-template-columns: 1fr 1.5fr; gap: 18px; padding: 25px 0; }.profile-form label { display: flex; flex-direction: column; gap: 8px; color: var(--text-2); font-size: 12px; }.profile-form input,.profile-form textarea { width: 100%; padding: 11px 12px; border: 1px solid var(--line); border-radius: 9px; outline: 0; background: var(--surface-2); color: var(--text); font: inherit; font-size: 13px; line-height: 1.5; resize: vertical; }.profile-form input:focus,.profile-form textarea:focus { border-color: var(--brand); }.privacy-strip { display: flex; flex-direction: column; gap: 4px; padding: 14px 16px; border-radius: 10px; background: var(--brand-weak); }.privacy-strip b { color: var(--brand-strong); font-size: 12px; }.privacy-strip span { color: var(--text-2); font-size: 11px; line-height: 1.6; }
.section-intro { margin-bottom: 24px; }.section-intro h2 { margin: 0 0 7px; font-size: 18px; }.section-intro p { margin: 0; color: var(--text-3); font-size: 12px; line-height: 1.7; }.setting-row { display: flex; align-items: center; justify-content: space-between; gap: 28px; padding: 19px 0; border-top: 1px solid var(--line); }.setting-row:first-of-type { border-top: 0; }.setting-row > div:first-child { flex: 1; }.setting-row b { font-size: 13px; }.setting-row p { margin: 5px 0 0; color: var(--text-3); font-size: 11px; line-height: 1.6; }.setting-row select { max-width: 180px; padding: 9px 30px 9px 11px; border: 1px solid var(--line); border-radius: 8px; background: var(--surface-2); color: var(--text); font: inherit; font-size: 12px; }.switch { width: 42px; height: 24px; flex: 0 0 42px; padding: 3px; border: 0; border-radius: 99px; background: var(--line); cursor: pointer; transition: background 160ms ease; }.switch span { display: block; width: 18px; height: 18px; border-radius: 50%; background: #fff; box-shadow: 0 1px 3px rgba(0,0,0,.16); transition: transform 160ms ease; }.switch.on { background: var(--brand); }.switch.on span { transform: translateX(18px); }.segmented { display: flex; padding: 3px; border: 1px solid var(--line); border-radius: 9px; background: var(--surface-2); }.segmented button { padding: 6px 10px; border: 0; border-radius: 6px; background: transparent; color: var(--text-3); font: inherit; font-size: 11px; cursor: pointer; }.segmented button.on { background: var(--surface); color: var(--brand-strong); box-shadow: var(--shadow-1); }
.theme-grid { display: grid; grid-template-columns: repeat(3,1fr); gap: 16px; }.theme-grid > button { position: relative; padding: 8px 8px 12px; border: 1px solid var(--line); border-radius: 12px; background: var(--surface-2); color: var(--text); font: inherit; cursor: pointer; }.theme-grid > button.on { border-color: var(--brand); box-shadow: 0 0 0 2px var(--brand-weak); }.theme-preview { height: 104px; display: flex; flex-direction: column; gap: 7px; padding: 14px; border-radius: 7px; background: #f7f5f1; }.theme-preview i { display: block; height: 8px; border-radius: 4px; background: #e4ded5; }.theme-preview i:first-child { width: 45%; background: #e98642; }.theme-preview i:last-child { width: 70%; }.theme-preview.dark { background: #25231f; }.theme-preview.dark i { background: #45413a; }.theme-preview.dark i:first-child { background: #e98642; }.theme-preview.system { background: linear-gradient(120deg,#f7f5f1 50%,#25231f 50%); }.theme-preview.system i { background: #bbb2a6; }.theme-grid > button > span { display: flex; align-items: center; gap: 7px; padding: 12px 4px 0; font-size: 12px; }.theme-grid > button > span svg { width: 15px; height: 15px; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; }.theme-grid > button > b { position: absolute; right: 12px; bottom: 12px; color: var(--brand-strong); }.theme-grid > button > b svg { width: 17px; height: 17px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
.model-panel { padding: clamp(22px,3vw,32px); border: 1px solid var(--line); border-radius: 18px; background: var(--surface); box-shadow: var(--shadow-1); }.model-panel :deep(.model-providers) { margin-top: 24px; }.model-panel :deep(.mp-head) { display: none; }
.nav-card { width: 100%; display: flex; align-items: center; gap: 14px; padding: 17px 4px; border: 0; border-top: 1px solid var(--line); background: transparent; color: var(--text); font: inherit; text-align: left; cursor: pointer; }.nav-card:hover b { color: var(--brand-strong); }.nav-icon { width: 38px; height: 38px; display: grid; place-items: center; flex: 0 0 38px; border-radius: 10px; background: var(--brand-weak); color: var(--brand-strong); }.nav-icon svg { width: 19px; height: 19px; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; }.nav-card > div { flex: 1; }.nav-card b { font-size: 13px; }.nav-card p { margin: 4px 0 0; color: var(--text-3); font-size: 11px; line-height: 1.5; }.nav-card > svg { width: 17px; height: 17px; fill: none; stroke: var(--text-3); stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
.permission-list { display: grid; gap: 10px; }.permission-list > div { display: grid; grid-template-columns: 1fr auto; gap: 4px 16px; padding: 14px 16px; border: 1px solid var(--line); border-radius: 10px; background: var(--surface-2); }.permission-list b { font-size: 12px; }.permission-list p { grid-column: 1; margin: 0; color: var(--text-3); font-size: 11px; line-height: 1.5; }.permission-list .btn,.safe-tag { grid-column: 2; grid-row: 1 / 3; align-self: center; }.safe-tag { padding: 4px 8px; border-radius: 99px; background: #e3f5ee; color: var(--ok); font-size: 10px; }.audit-head { display: flex; align-items: center; justify-content: space-between; margin-top: 26px; padding-top: 20px; border-top: 1px solid var(--line); }.audit-head h3 { margin: 0; font-size: 14px; }.audit-list { margin-top: 10px; }.audit-list > div { display: grid; grid-template-columns: 120px 1fr auto; gap: 12px; padding: 10px 2px; border-top: 1px solid var(--line); font-size: 11px; }.audit-list span { color: var(--text-3); }.audit-list em { color: var(--brand-strong); font-style: normal; }.empty { color: var(--text-3); font-size: 12px; }
.shortcut-list > div { display: flex; align-items: center; justify-content: space-between; padding: 14px 2px; border-top: 1px solid var(--line); font-size: 13px; }.shortcut-list kbd { padding: 5px 9px; border: 1px solid var(--line); border-bottom-width: 2px; border-radius: 6px; background: var(--surface-2); color: var(--text-2); font: 11px var(--font); }.quick-grid { display: grid; grid-template-columns: repeat(3,1fr); gap: 9px; margin-top: 25px; }.quick-grid button { display: flex; justify-content: space-between; padding: 11px 12px; border: 1px solid var(--line); border-radius: 9px; background: var(--surface-2); color: var(--text-2); font: inherit; font-size: 12px; cursor: pointer; }.quick-grid button:hover { border-color: var(--brand); color: var(--brand-strong); }
.about-brand { display: flex; align-items: center; gap: 20px; }.about-brand p { margin: 0 0 5px; color: var(--brand-strong); font-size: 10px; font-weight: 700; letter-spacing: .14em; }.about-brand h2 { margin: 0 0 5px; font-size: 27px; }.about-brand span { color: var(--text-3); font-size: 12px; }.about-desc { margin: 24px 0; color: var(--text-2); font-size: 14px; line-height: 1.8; }.about-principles { display: grid; grid-template-columns: repeat(3,1fr); gap: 12px; }.about-principles > div { display: flex; flex-direction: column; gap: 7px; padding: 15px; border-radius: 10px; background: var(--surface-2); }.about-principles b { font-size: 12px; }.about-principles span { color: var(--text-3); font-size: 11px; line-height: 1.6; }.release-note { margin-top: 22px; padding-top: 20px; border-top: 1px solid var(--line); }.release-note b { font-size: 12px; }.release-note p { margin: 7px 0 0; color: var(--text-3); font-size: 11px; line-height: 1.7; }
.btn { display: inline-flex; align-items: center; justify-content: center; min-height: 34px; padding: 7px 13px; border: 1px solid var(--line); border-radius: 8px; background: var(--surface); color: var(--text-2); font: inherit; font-size: 12px; white-space: nowrap; cursor: pointer; }.btn:hover { border-color: var(--brand); color: var(--brand-strong); }.btn:disabled { opacity: .55; cursor: wait; }.btn-brand { border-color: var(--brand); background: var(--brand); color: #fff; }.btn-brand:hover { background: var(--brand-strong); color: #fff; }.text-btn { border: 0; background: transparent; color: var(--brand-strong); font: inherit; font-size: 11px; cursor: pointer; }
@media (max-width: 900px) { .settings-page { grid-template-columns: 210px minmax(0,1fr); }.settings-main { padding: 28px 22px 50px; }.profile-form,.about-principles { grid-template-columns: 1fr; }.theme-grid { gap: 9px; }.quick-grid { grid-template-columns: 1fr 1fr; } }
@media (max-width: 680px) { .settings-page { display: block; }.settings-sidebar { position: static; width: 100%; height: auto; padding: 14px; border-right: 0; border-bottom: 1px solid var(--line); }.back-link { margin-bottom: 12px; }.settings-search { margin-bottom: 10px; }.settings-sidebar nav { display: flex; gap: 6px; overflow-x: auto; }.settings-sidebar nav section { display: flex; gap: 5px; margin: 0; }.settings-sidebar nav section > p,.local-badge { display: none; }.settings-sidebar nav button { width: auto; flex: 0 0 auto; padding: 7px 10px; }.settings-sidebar nav button svg { width: 15px; height: 15px; }.settings-main { padding: 22px 14px 40px; }.settings-header { align-items: flex-start; flex-direction: column; gap: 8px; }.save-note { max-width: 100%; text-align: left; }.profile-identity { align-items: flex-start; flex-wrap: wrap; }.profile-identity .btn { margin-left: 102px; }.setting-row { align-items: flex-start; flex-direction: column; gap: 12px; }.setting-row select { max-width: 100%; width: 100%; }.theme-grid { grid-template-columns: 1fr; }.theme-preview { height: 76px; }.permission-list > div { grid-template-columns: 1fr; }.permission-list .btn,.safe-tag { grid-column: 1; grid-row: auto; justify-self: start; }.audit-list > div { grid-template-columns: 1fr auto; }.audit-list span { grid-column: 1 / -1; }.quick-grid { grid-template-columns: 1fr 1fr; } }
@media (prefers-reduced-motion: reduce) { .switch,.switch span { transition: none; } }
</style>
