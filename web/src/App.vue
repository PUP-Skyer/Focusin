<script setup>
import { computed, onMounted, onUnmounted, provide, ref, watch } from 'vue'
import Sidebar from './components/Sidebar.vue'
import AccountMenu from './components/AccountMenu.vue'
import Overview from './pages/Overview.vue'
import Messages from './pages/Messages.vue'
import CalendarPage from './pages/CalendarPage.vue'
import Chat from './pages/Chat.vue'
import Tasks from './pages/Tasks.vue'
import Connectors from './pages/Connectors.vue'
import Settings from './pages/Settings.vue'
import Workbench from './pages/Workbench.vue'
import SplashScreen from './components/SplashScreen.vue'
import { get } from './api.js'

const TABS = [
  { key: 'overview', label: '纵览' },
  { key: 'messages', label: '消息流' },
  { key: 'calendar', label: '日历' },
  { key: 'chat', label: '新对话' },
  { key: 'tasks', label: '事项与任务' },
  { key: 'workbench', label: '工作台' },
  { key: 'connectors', label: '渠道接入' },
  { key: 'settings', label: '设置' }
]
const navTabs = TABS.filter(item => item.key !== 'settings')
const isDemo = import.meta.env.VITE_SITES_DEMO === '1'
function tabFromUrl() {
  const requested = new URLSearchParams(window.location.search).get('tab')
  if (TABS.some(t => t.key === requested)) return requested
  const home = localStorage.getItem('fi-home')
  return TABS.some(t => t.key === home) ? home : 'overview'
}
const tab = ref(tabFromUrl())
let restoring = false
const savedTheme = localStorage.getItem('fi-theme')
const themeMode = ref(['light', 'dark', 'system'].includes(savedTheme) ? savedTheme : 'light')
const notifications = ref(localStorage.getItem('fi-notifications') !== 'off')
const fontSize = ref(['compact', 'standard', 'large'].includes(localStorage.getItem('fi-font-size'))
  ? localStorage.getItem('fi-font-size') : 'standard')
const systemTheme = window.matchMedia('(prefers-color-scheme: dark)')
const systemDark = ref(systemTheme.matches)
const theme = computed(() => themeMode.value === 'system'
  ? (systemDark.value ? 'dark' : 'light')
  : themeMode.value)
const homePage = ref(TABS.some(item => item.key === localStorage.getItem('fi-home')) ? localStorage.getItem('fi-home') : 'overview')
const returnTab = ref(tab.value === 'settings' ? homePage.value : 'overview')
const notif = ref({ n: 0, items: [] })
const mascotMood = ref('idle')
const jumpConv = ref(null) // {channel, conv, account} 跨页跳转
const forceSplash = new URLSearchParams(window.location.search).get('splash') === '1'
const showSplash = ref(forceSplash || sessionStorage.getItem('fi-splash-seen') !== '1')

function finishSplash() {
  showSplash.value = false
  sessionStorage.setItem('fi-splash-seen', '1')
}
watch(showSplash, visible => {
  document.body.style.overflow = visible ? 'hidden' : ''
}, { immediate: true })

watch(tab, next => {
  if (restoring) return
  const url = new URL(window.location.href)
  url.searchParams.set('tab', next)
  window.history.pushState({ focusinTab: next }, '', url)
})

function setTheme(mode) {
  themeMode.value = mode
  localStorage.setItem('fi-theme', mode)
}
function setHomePage(key) {
  if (!TABS.some(item => item.key === key)) return
  homePage.value = key
  localStorage.setItem('fi-home', key)
}
function setNotifications(enabled) {
  notifications.value = enabled
  localStorage.setItem('fi-notifications', enabled ? 'on' : 'off')
}
function setFontSize(size) {
  fontSize.value = size
  localStorage.setItem('fi-font-size', size)
}
function openSettings() {
  if (tab.value !== 'settings') returnTab.value = tab.value
  tab.value = 'settings'
}
function closeSettings() { tab.value = returnTab.value }
function navigate(tabKey, panel = '') {
  tab.value = tabKey
  if (panel) sessionStorage.setItem('fi-workbench-panel', panel)
}
watch(theme, value => { document.documentElement.dataset.theme = value }, { immediate: true })
watch(fontSize, value => { document.documentElement.dataset.fontSize = value }, { immediate: true })
function onSystemTheme(event) { systemDark.value = event.matches }

function go(conv) {
  jumpConv.value = { ...conv, stamp: Date.now() }
  tab.value = 'messages'
}

async function pollNotif() {
  try { notif.value = await get('/notifications') } catch { /* 服务未启动 */ }
}

const page = computed(() => ({
  overview: Overview, messages: Messages, calendar: CalendarPage,
  chat: Chat, tasks: Tasks, workbench: Workbench, connectors: Connectors, settings: Settings
}[tab.value]))

provide('gotoMessages', go)
provide('setMood', (m) => { mascotMood.value = m })
provide('goChat', () => { tab.value = 'chat' })
provide('goTab', (key) => { if (TABS.some(t => t.key === key)) tab.value = key })

onMounted(() => {
  pollNotif(); setInterval(pollNotif, 30000)
  systemTheme.addEventListener('change', onSystemTheme)
  window.addEventListener('popstate', () => {
    restoring = true
    tab.value = tabFromUrl()
    queueMicrotask(() => { restoring = false })
  })
})
onUnmounted(() => {
  systemTheme.removeEventListener('change', onSystemTheme)
  document.body.style.overflow = ''
})
</script>

<template>
  <SplashScreen v-if="showSplash" @done="finishSplash" />
  <Settings v-if="tab === 'settings'" :theme-mode="themeMode" :home-page="homePage"
    :notifications="notifications" :font-size="fontSize" :inert="showSplash" :aria-hidden="showSplash"
    @back="closeSettings" @theme="setTheme" @home="setHomePage"
    @notifications="setNotifications" @font-size="setFontSize" @navigate="navigate" />
  <div v-else class="shell" :inert="showSplash" :aria-hidden="showSplash">
    <Sidebar :tab="tab" :theme-mode="themeMode" :mood="mascotMood"
      @select="(k) => (tab = k)" @theme="setTheme" />

    <div class="main">
      <header class="topbar">
        <div class="logo-mini">聚光<span>FocusIn</span></div>
        <span v-if="isDemo" class="demo-badge">公开演示 · 示例数据</span>
        <nav class="capsules">
          <button v-for="t in navTabs" :key="t.key" class="cap"
            :class="{ on: tab === t.key }" @click="tab = t.key">
            {{ t.label }}
          </button>
        </nav>
        <div class="top-right">
          <div v-if="notifications" class="bell" :title="`${notif.n} 个日程待确认`">
            🔔<em v-if="notif.n" class="bell-n badge-pop">{{ notif.n }}</em>
          </div>
          <AccountMenu compact :theme-mode="themeMode" :mood="mascotMood"
            @theme="setTheme" @settings="openSettings" />
        </div>
      </header>

      <main class="page">
        <component :is="page" :jump="jumpConv" />
      </main>
    </div>
  </div>
</template>

<style scoped>
.shell { display: flex; height: 100%; }
.main { flex: 1; display: flex; flex-direction: column; min-width: 0; }

.topbar {
  display: flex; align-items: center; gap: 18px; min-height: 56px;
  padding: 10px clamp(16px, 2vw, 28px); background: var(--surface);
  border-bottom: 1px solid var(--line);
}
.logo-mini { font-family: var(--font-display); font-size: 15px; font-weight: 750; color: var(--brand-strong); white-space: nowrap; }
.logo-mini span { color: var(--text-3); font-weight: 500; font-size: var(--text-2xs); margin-left: 5px; letter-spacing: .01em; }
.demo-badge { flex-shrink: 0; display: inline-flex; align-items: center; height: 24px; padding: 0 10px; border-radius: 999px; background: var(--brand-weak); color: var(--brand-strong); border: 1px solid color-mix(in srgb, var(--brand) 28%, transparent); font-size: var(--text-2xs); font-weight: 650; white-space: nowrap; }

.capsules { flex: 1; min-width: 0; display: flex; gap: 4px; background: var(--surface-2); border-radius: 999px; padding: 4px; overflow-x: auto; scrollbar-width: none; }
.capsules::-webkit-scrollbar { display: none; }
.cap {
  flex-shrink: 0; border: none; background: transparent; color: var(--text-2);
  border-radius: 999px; padding: 7px 15px; font-size: var(--text-sm); line-height: 1.2;
  white-space: nowrap; transition: background var(--dur-1) var(--ease-out), color var(--dur-1) var(--ease-out), transform var(--dur-1) var(--ease-out);
}
.cap.on { background: var(--teal); color: #fff8e8; box-shadow: 0 3px 8px rgba(11, 75, 72, .18); }
.cap:not(.on):hover { color: var(--brand-strong); background: var(--brand-weak); transform: translateY(-1px); }

.top-right { margin-left: auto; display: flex; align-items: center; gap: 12px; flex-shrink: 0; }
.top-right :deep(.account.compact) { display: none; }
.bell { position: relative; cursor: default; }
.bell-n {
  position: absolute; top: -6px; right: -10px; font-style: normal;
  background: var(--warn); color: #fff; border-radius: 999px;
  font-size: var(--text-2xs); padding: 0 5px; line-height: 15px;
}
.page {
  flex: 1; overflow: auto; width: 100%; max-width: 1320px; margin: 0 auto;
  padding: calc(16px * var(--site-space, 1)) calc(24px * var(--site-space, 1));
}

@media (max-width: 1100px) {
  .logo-mini { display: none; }
  .topbar { gap: 10px; }
  .demo-badge { padding-inline: 8px; }
}
@media (max-width: 760px) {
  .shell :deep(.side) { display: none; }
  .main { width: 100%; }
  .topbar { padding-inline: 12px; }
  .top-right { gap: 6px; }
  .top-right :deep(.account.compact) { display: block; }
  .top-right .cap { padding-inline: 10px; }
  .bell { display: none; }
  .page { padding: calc(12px * var(--site-space, 1)); }
}
@media (prefers-reduced-motion: reduce) {
  .cap { transition: none; }
}
</style>
