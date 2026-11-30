<script setup>
import { nextTick, onMounted, onUnmounted, ref } from 'vue'
import Mascot from './Mascot.vue'

const props = defineProps({
  themeMode: { type: String, default: 'light' },
  mood: { type: String, default: 'idle' },
  compact: Boolean
})
const emit = defineEmits(['theme', 'settings'])

const VERSION = '0.1.0'
const THEMES = [
  { key: 'light', label: '浅色', icon: 'sun' },
  { key: 'dark', label: '深色', icon: 'moon' },
  { key: 'system', label: '跟随系统', icon: 'system' }
]
const themeLabel = () => THEMES.find(item => item.key === props.themeMode)?.label || '浅色'
const open = ref(false)
const panel = ref('menu')
const modal = ref('')
const root = ref(null)
const trigger = ref(null)
const closeButton = ref(null)
const profile = ref({ name: '小聚', role: '本地优先的智能工作助手' })

function readProfile() {
  try {
    const saved = JSON.parse(localStorage.getItem('fi-profile') || '{}')
    profile.value = { ...profile.value, ...saved }
  } catch { /* 使用默认资料 */ }
}

function toggle() {
  open.value = !open.value
  if (open.value) panel.value = 'menu'
}

function closeMenu() {
  open.value = false
  panel.value = 'menu'
}

function openSettings() {
  closeMenu()
  emit('settings')
}

function selectTheme(mode) {
  emit('theme', mode)
  closeMenu()
}

function openModal(name) {
  closeMenu()
  modal.value = name
  nextTick(() => closeButton.value?.focus())
}

function closeModal() {
  modal.value = ''
  nextTick(() => trigger.value?.focus())
}

function onPointerDown(event) {
  if (open.value && !root.value?.contains(event.target)) closeMenu()
}

function onKeydown(event) {
  if ((event.ctrlKey || event.metaKey) && event.key === ',') {
    event.preventDefault()
    openSettings()
    return
  }
  if (event.key !== 'Escape') return
  if (modal.value) closeModal()
  else if (open.value) {
    closeMenu()
    trigger.value?.focus()
  }
}

onMounted(() => {
  readProfile()
  document.addEventListener('pointerdown', onPointerDown)
  document.addEventListener('keydown', onKeydown)
  window.addEventListener('fi-profile-changed', readProfile)
})
onUnmounted(() => {
  document.removeEventListener('pointerdown', onPointerDown)
  document.removeEventListener('keydown', onKeydown)
  window.removeEventListener('fi-profile-changed', readProfile)
})
</script>

<template>
  <div ref="root" class="account" :class="{ compact }">
    <button ref="trigger" class="account-trigger" type="button"
      :aria-label="compact ? '打开小聚菜单' : '小聚账户菜单'"
      :aria-expanded="open" :aria-haspopup="open ? 'menu' : undefined" @click="toggle">
      <Mascot :mood="mood" :size="compact ? 30 : 36" />
      <template v-if="!compact">
        <span class="account-copy"><b>{{ profile.name }}</b><small><i />在线 · 聚光中</small></span>
        <em class="account-more">···</em>
      </template>
    </button>

    <Transition name="menu-pop">
      <div v-if="open" class="account-menu" role="menu" aria-label="小聚菜单">
        <template v-if="panel === 'menu'">
          <div class="menu-profile">
            <Mascot mood="happy" :size="42" />
            <div class="menu-profile-copy"><b>{{ profile.name }}</b><span>{{ profile.role }}</span></div>
            <small>v{{ VERSION }}</small>
          </div>
          <div class="menu-items">
            <button type="button" role="menuitem" @click="openSettings">
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7Zm7.4 2.3 1.8-1.1-1.8-3.1-2.1.7a8 8 0 0 0-1.7-1L15.2 4h-3.6l-.4 2.3a8 8 0 0 0-1.7 1l-2.1-.7-1.8 3.1 1.8 1.1a8 8 0 0 0 0 2l-1.8 1.1 1.8 3.1 2.1-.7a8 8 0 0 0 1.7 1l.4 2.3h3.6l.4-2.3a8 8 0 0 0 1.7-1l2.1.7 1.8-3.1-1.8-1.1a8 8 0 0 0 0-2Z" /></svg>
              <span>设置</span><kbd>Ctrl ,</kbd>
            </button>
            <button type="button" role="menuitem" @click="panel = 'theme'">
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a9 9 0 1 0 0 18h1.4a1.6 1.6 0 0 0 1.1-2.7 1.6 1.6 0 0 1 1.1-2.7H18a3 3 0 0 0 3-3A9 9 0 0 0 12 3Zm-4 9.2a1.2 1.2 0 1 1 0-2.4 1.2 1.2 0 0 1 0 2.4Zm2.8-4a1.2 1.2 0 1 1 0-2.4 1.2 1.2 0 0 1 0 2.4Zm4 0a1.2 1.2 0 1 1 0-2.4 1.2 1.2 0 0 1 0 2.4Zm2.8 4a1.2 1.2 0 1 1 0-2.4 1.2 1.2 0 0 1 0 2.4Z" /></svg>
              <span>主题颜色</span><small>{{ themeLabel() }}</small><i class="chevron">›</i>
            </button>
            <button type="button" role="menuitem" @click="openModal('updates')">
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11a8 8 0 1 0-2.3 6.7M20 4v7h-7" /></svg>
              <span>更新日志</span><i class="chevron">›</i>
            </button>
            <button type="button" role="menuitem" @click="openModal('about')">
              <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9" /><path d="M12 11v6m0-10v.2" /></svg>
              <span>关于聚光</span><i class="chevron">›</i>
            </button>
          </div>
          <p class="menu-foot">聚合消息，聚焦要事。</p>
        </template>

        <div v-else class="theme-panel" role="menu" aria-label="主题颜色">
          <button class="theme-back" type="button" role="menuitem" @click="panel = 'menu'">
            <i>‹</i><span>主题颜色</span>
          </button>
          <p class="theme-hint">选择聚光的外观</p>
          <button v-for="item in THEMES" :key="item.key" class="theme-option"
            type="button" role="menuitemradio" :aria-checked="themeMode === item.key"
            @click="selectTheme(item.key)">
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path v-if="item.icon === 'sun'" d="M12 4V2m0 20v-2M4 12H2m20 0h-2M5.6 5.6 4.2 4.2m15.6 15.6-1.4-1.4m0-12.8 1.4-1.4M4.2 19.8l1.4-1.4" />
              <circle v-if="item.icon === 'sun'" cx="12" cy="12" r="4" />
              <path v-if="item.icon === 'moon'" d="M20 15.2A8.5 8.5 0 0 1 8.8 4a8.5 8.5 0 1 0 11.2 11.2Z" />
              <path v-if="item.icon === 'system'" d="M3 4h18v12H3zM8 20h8m-4-4v4" />
            </svg>
            <span>{{ item.label }}</span><b v-if="themeMode === item.key">✓</b>
          </button>
        </div>
      </div>
    </Transition>

    <Teleport to="body">
      <Transition name="modal-fade">
        <div v-if="modal" class="modal-backdrop" @click.self="closeModal">
          <section class="info-modal" role="dialog" aria-modal="true"
            :aria-label="modal === 'updates' ? '更新日志' : '关于聚光'">
            <header>
              <div v-if="modal === 'updates'" class="modal-symbol">↻</div>
              <div v-else class="modal-logo"><Mascot mood="happy" :size="42" /></div>
              <div><p>{{ modal === 'updates' ? 'WHAT’S NEW' : 'ABOUT FOCUSIN' }}</p>
                <h2>{{ modal === 'updates' ? '更新日志' : '关于聚光' }}</h2></div>
              <button ref="closeButton" class="modal-close" type="button" aria-label="关闭" @click="closeModal">×</button>
            </header>

            <div v-if="modal === 'updates'" class="updates-body">
              <div class="release-current"><span>当前安装版本</span><b>v{{ VERSION }}</b></div>
              <article class="release">
                <div class="release-title"><h3>v0.1.0</h3><span>当前版本</span></div>
                <p>聚光首个完整工作台版本，把消息、日程、事项与智能体协作聚到一起。</p>
                <ul>
                  <li>多供应商模型配置与连接测试</li>
                  <li>工作流、自动化、知识库与智能体</li>
                  <li>来源消息跳转与工具调用审计</li>
                  <li>待确认日程近 6 天优先展示</li>
                </ul>
              </article>
              <p class="update-note">更新记录展示本机当前版本；不会自动下载或安装软件。</p>
            </div>

            <div v-else class="about-body">
              <div class="about-brand"><Mascot mood="happy" :size="58" />
                <div><h3>小聚 · FocusIn</h3><span>版本 {{ VERSION }}</span></div></div>
              <p>本地优先的消息聚合、AI 分诊与 Agent 执行平台。聚合消息，聚焦要事——不是让你看更多消息，而是让你少看消息。</p>
              <div class="about-principles">
                <div><b>只读你选择的内容</b><span>仅同步已订阅会话与用户明确保存的资料。</span></div>
                <div><b>重要操作由你确认</b><span>外发只起草，工作区写入需逐次授权。</span></div>
                <div><b>证据留在本地</b><span>授权、审批与工具调用均保留审计记录。</span></div>
              </div>
              <p class="about-footer">聚光 FocusIn · 让每一条消息，都落到该去的地方。</p>
            </div>
          </section>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<style scoped>
.account { position: relative; width: 100%; }
.account-trigger {
  width: 100%; display: flex; align-items: center; gap: 10px; padding: 8px;
  border: 1px solid transparent; border-radius: 12px; background: transparent;
  color: var(--text); text-align: left; transition: background 150ms ease, border-color 150ms ease;
}
.account-trigger:hover, .account-trigger[aria-expanded="true"] {
  background: var(--surface-2); border-color: var(--line);
}
.account-copy { min-width: 0; display: flex; flex: 1; flex-direction: column; gap: 2px; }
.account-copy b { font-size: var(--text-sm); line-height: 1.35; font-weight: 700; }
.account-copy small { display: flex; align-items: center; gap: 5px; color: var(--ok); font-size: var(--text-xs); line-height: 1.35; }
.account-copy small i { width: 6px; height: 6px; border-radius: 50%; background: var(--ok); }
.account-more { margin-left: auto; color: var(--text-3); font-size: 16px; font-style: normal; letter-spacing: 1px; }
.account.compact { width: auto; }
.account.compact .account-trigger { width: 34px; height: 34px; padding: 2px; border-radius: 50%; }

.account-menu {
  position: absolute; z-index: 80; bottom: calc(100% + 10px); left: 0; width: 264px;
  padding: 7px; border: 1px solid var(--line); border-radius: 16px;
  background: var(--surface); box-shadow: var(--shadow-2); transform-origin: bottom left;
}
.account.compact .account-menu { top: calc(100% + 10px); right: 0; bottom: auto; left: auto; transform-origin: top right; }
.menu-profile { display: flex; align-items: center; gap: 10px; padding: 10px 9px 13px; border-bottom: 1px solid var(--line); }
.menu-profile-copy { min-width: 0; display: flex; flex: 1; flex-direction: column; gap: 3px; }
.menu-profile b { font-size: var(--text-base); line-height: 1.35; }
.menu-profile span { color: var(--text-3); font-size: var(--text-xs); line-height: 1.35; }
.menu-profile > small { align-self: flex-start; padding: 2px 5px; border-radius: 5px; background: var(--surface-2); color: var(--text-3); font-size: 10px; }
.menu-items { display: flex; flex-direction: column; gap: 2px; padding-top: 6px; }
.menu-items button, .theme-back, .theme-option {
  display: flex; align-items: center; gap: 10px; width: 100%; min-height: 38px; padding: 8px 10px;
  border: none; border-radius: 9px; background: transparent; color: var(--text-2);
  font: inherit; font-size: var(--text-sm); text-align: left; transition: background 150ms ease, color 150ms ease;
}
.menu-items button:hover, .theme-back:hover, .theme-option:hover { background: var(--brand-weak); color: var(--brand-strong); }
.menu-items svg, .theme-option svg {
  width: 18px; height: 18px; flex: 0 0 18px; fill: none; stroke: currentColor;
  stroke-width: 1.65; stroke-linecap: round; stroke-linejoin: round;
}
.menu-items button > span { color: var(--text); }
.menu-items kbd { margin-left: auto; color: var(--text-3); font: 10px var(--font); }
.menu-items small { margin-left: auto; color: var(--text-3); font-size: var(--text-xs); }
.chevron { margin-left: auto; color: var(--text-3); font-size: 18px; font-style: normal; line-height: 1; }
.menu-foot { margin: 6px 8px 3px; padding-top: 9px; border-top: 1px solid var(--line); color: var(--text-3); font-size: var(--text-2xs); text-align: center; }

.theme-panel { padding-top: 2px; }
.theme-back { margin-bottom: 4px; font-weight: 650; }
.theme-back i { font-size: 20px; font-style: normal; }
.theme-hint { margin: 3px 10px 7px; color: var(--text-3); font-size: var(--text-xs); }
.theme-option svg { fill: none; }
.theme-option b { margin-left: auto; color: var(--brand-strong); font-size: 14px; }
.theme-option[aria-checked="true"] { background: var(--brand-weak); color: var(--brand-strong); }

.menu-pop-enter-active, .menu-pop-leave-active { transition: opacity 150ms var(--ease-out), transform 150ms var(--ease-out); }
.menu-pop-enter-from, .menu-pop-leave-to { opacity: 0; transform: translateY(5px) scale(.98); }
.account.compact .menu-pop-enter-from, .account.compact .menu-pop-leave-to { transform: translateY(-5px) scale(.98); }
.modal-backdrop {
  position: fixed; z-index: 100; inset: 0; display: grid; place-items: center; padding: 20px;
  background: rgba(29, 28, 26, .3); backdrop-filter: blur(5px); -webkit-backdrop-filter: blur(5px);
}
.info-modal { width: min(480px, 100%); max-height: min(720px, calc(100vh - 40px)); overflow: auto; border: 1px solid var(--line); border-radius: 20px; background: var(--surface); box-shadow: var(--shadow-2); }
.info-modal > header { display: flex; align-items: center; gap: 12px; padding: 22px 24px 18px; border-bottom: 1px solid var(--line); }
.info-modal > header > div:nth-child(2) { flex: 1; }
.info-modal header p { margin: 0 0 3px; color: var(--brand-strong); font-size: 10px; font-weight: 700; letter-spacing: .13em; }
.info-modal h2 { margin: 0; font-size: var(--text-xl); line-height: 1.25; }
.modal-symbol, .modal-logo { display: grid; place-items: center; width: 46px; height: 46px; flex: 0 0 46px; overflow: hidden; border-radius: 14px; background: var(--brand-weak); color: var(--brand-strong); font-size: 24px; font-weight: 700; }
.modal-close { width: 32px; height: 32px; border: none; border-radius: 8px; background: transparent; color: var(--text-3); font-size: 22px; line-height: 1; }
.modal-close:hover { background: var(--surface-2); color: var(--text); }
.updates-body, .about-body { padding: 22px 24px 24px; }
.release-current { display: flex; align-items: center; justify-content: space-between; padding: 11px 13px; border-radius: 10px; background: var(--surface-2); color: var(--text-2); font-size: var(--text-xs); }
.release-current b { color: var(--brand-strong); font-variant-numeric: tabular-nums; }
.release { padding-top: 22px; }
.release-title { display: flex; align-items: center; gap: 9px; }
.release-title h3 { margin: 0; font-size: var(--text-lg); }
.release-title span { padding: 2px 7px; border-radius: 999px; background: var(--brand-weak); color: var(--brand-strong); font-size: var(--text-2xs); }
.release p { margin: 9px 0 12px; color: var(--text-2); font-size: var(--text-sm); line-height: var(--leading-relaxed); }
.release ul { display: grid; gap: 9px; margin: 0; padding-left: 18px; color: var(--text-2); font-size: var(--text-sm); line-height: 1.55; }
.release li::marker { color: var(--brand); }
.update-note { margin: 20px 0 0; padding-top: 14px; border-top: 1px solid var(--line); color: var(--text-3); font-size: var(--text-xs); line-height: var(--leading-snug); }
.about-brand { display: flex; align-items: center; gap: 14px; margin-bottom: 18px; }
.about-brand h3 { margin: 0 0 3px; font-size: var(--text-lg); }
.about-brand span { color: var(--text-3); font-size: var(--text-xs); }
.about-body > p { margin: 0 0 18px; color: var(--text-2); font-size: var(--text-sm); line-height: var(--leading-relaxed); }
.about-principles { display: grid; gap: 10px; }
.about-principles > div { display: flex; flex-direction: column; gap: 3px; padding: 11px 13px; border: 1px solid var(--line); border-radius: 10px; background: var(--surface-2); }
.about-principles b { font-size: var(--text-sm); }
.about-principles span { color: var(--text-3); font-size: var(--text-xs); line-height: var(--leading-snug); }
.about-body .about-footer { margin: 20px 0 0; color: var(--text-3); font-size: var(--text-xs); text-align: center; }
.modal-fade-enter-active, .modal-fade-leave-active { transition: opacity 160ms var(--ease-out); }
.modal-fade-enter-from, .modal-fade-leave-to { opacity: 0; }

@media (max-width: 760px) {
  .account-menu { width: min(264px, calc(100vw - 32px)); }
  .info-modal > header { padding: 18px; }
  .updates-body, .about-body { padding: 18px; }
}
@media (prefers-reduced-motion: reduce) {
  .account-trigger, .menu-items button, .theme-back, .theme-option { transition: none; }
}
</style>
