<script setup>
import { computed, defineAsyncComponent, nextTick, onUnmounted, ref, watch } from 'vue'

const props = defineProps({
  modelValue: Boolean,
  initialGame: { type: String, default: '' },
  activity: { type: Object, default: null }
})
const emit = defineEmits(['update:modelValue'])

const games = [
  { id: 'snake', name: '贪吃蛇', en: 'SNAKE', glyph: '‹›', desc: '转弯、收集，别撞到自己', keys: '方向键 / WASD' },
  { id: 'tetris', name: '俄罗斯方块', en: 'TETRIS', glyph: '▦', desc: '旋转、填满，让行列消失', keys: '方向键 · 空格硬降' },
  { id: 'blaster', name: '飞机打方块', en: 'BLOCK BLASTER', glyph: '⌁', desc: '移动、发射，守住下方航线', keys: '左右键 · 空格发射' }
]
const gameComponents = {
  snake: defineAsyncComponent(() => import('./games/SnakeGame.vue')),
  tetris: defineAsyncComponent(() => import('./games/TetrisGame.vue')),
  blaster: defineAsyncComponent(() => import('./games/BlockBlasterGame.vue'))
}
function savedGame() {
  try { return localStorage.getItem('fi-game-choice') } catch { return '' }
}
const selected = ref(games.some(game => game.id === savedGame()) ? savedGame() : 'snake')
const dialog = ref(null)
const closeButton = ref(null)
const returnFocus = ref(null)
const currentGame = computed(() => games.find(game => game.id === selected.value))
const contextLabel = computed(() => {
  if (!props.activity) return ''
  const { date, hour, count } = props.activity
  return `${date} · ${String(hour).padStart(2, '0')}:00—${String(Number(hour) + 1).padStart(2, '0')}:00 · ${count} 次运行`
})

function rememberChoice() {
  try { localStorage.setItem('fi-game-choice', selected.value) } catch { /* 无存储权限时仍可游玩 */ }
}
function chooseGame(id) {
  if (!games.some(game => game.id === id) || id === selected.value) return
  selected.value = id
  rememberChoice()
}
function close() {
  emit('update:modelValue', false)
}
function onKeydown(event) {
  if (!props.modelValue) return
  if (event.key === 'Escape') {
    event.preventDefault()
    event.stopPropagation()
    close()
    return
  }
  if (event.key !== 'Tab') return
  const focusable = [...(dialog.value?.querySelectorAll('button:not([disabled]), [tabindex="0"]') || [])]
    .filter(element => element.offsetParent !== null)
  if (!focusable.length) return
  const first = focusable[0]
  const last = focusable.at(-1)
  if (event.shiftKey && (document.activeElement === first || !dialog.value.contains(document.activeElement))) {
    event.preventDefault()
    last.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first.focus()
  }
}
watch(() => props.modelValue, async open => {
  if (open) {
    returnFocus.value = document.activeElement
    if (props.initialGame && games.some(game => game.id === props.initialGame)) selected.value = props.initialGame
    rememberChoice()
    document.body.style.overflow = 'hidden'
    document.addEventListener('keydown', onKeydown, true)
    await nextTick()
    closeButton.value?.focus()
  } else {
    document.body.style.overflow = ''
    document.removeEventListener('keydown', onKeydown, true)
    await nextTick()
    if (returnFocus.value?.isConnected) returnFocus.value.focus()
  }
}, { immediate: true })
onUnmounted(() => {
  document.body.style.overflow = ''
  document.removeEventListener('keydown', onKeydown, true)
})
</script>

<template>
  <Teleport to="body">
    <Transition name="arcade-fade">
      <div v-if="modelValue" class="arcade-backdrop" @click.self="close">
        <section ref="dialog" class="arcade-dialog" role="dialog" aria-modal="true" aria-labelledby="arcade-title">
          <header class="arcade-head">
            <div class="arcade-brand"><span class="arcade-mark"><i /><i /><i /><i /></span><div><p>ACTIVITY BREAK</p><h2 id="arcade-title">活跃一下，再继续</h2></div></div>
            <div class="arcade-head-actions"><span>小憩模式</span><button ref="closeButton" class="arcade-close" aria-label="关闭游戏" @click="close">×</button></div>
          </header>
          <div class="arcade-context"><span class="context-dot" /><span>{{ contextLabel || '给大脑一分钟，松开紧绷的节奏' }}</span><small>游戏成绩不影响工作统计</small></div>
          <div class="arcade-tabs" role="tablist" aria-label="选择小游戏">
            <button v-for="game in games" :key="game.id" role="tab" :aria-selected="selected === game.id" :class="{ on: selected === game.id }" @click="chooseGame(game.id)">
              <span class="arcade-tab-glyph">{{ game.glyph }}</span><span><b>{{ game.name }}</b><small>{{ game.en }}</small></span>
            </button>
          </div>
          <div class="arcade-stage" role="tabpanel" :aria-label="currentGame.name">
            <component :is="gameComponents[selected]" :key="selected" />
          </div>
          <footer class="arcade-foot"><span><kbd>P</kbd> 暂停</span><span><kbd>R</kbd> 重开</span><span><kbd>Esc</kbd> 返回工作台</span><small>最高分仅保存在这台设备</small></footer>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.arcade-backdrop { position: fixed; z-index: 1200; inset: 0; display: grid; place-items: center; padding: clamp(10px,2.4vw,32px); background: rgb(24 27 24 / 52%); backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px); }
.arcade-dialog { width: min(760px,100%); max-height: calc(100dvh - clamp(20px,4.8vw,64px)); overflow: auto; overscroll-behavior: contain; border: 1px solid color-mix(in srgb,var(--brand) 16%,var(--line)); border-radius: clamp(18px,2.4vw,26px); outline: none; background: var(--surface); box-shadow: 0 30px 100px rgb(15 22 18 / 28%); }
.arcade-head { display: flex; align-items: center; justify-content: space-between; gap: 18px; padding: clamp(18px,2.5vw,26px) clamp(18px,3vw,30px) 16px; }
.arcade-brand { display: flex; align-items: center; gap: 13px; min-width: 0; }.arcade-brand > div { min-width: 0; }.arcade-brand p { margin: 0 0 4px; color: var(--brand-strong); font-size: 9px; font-weight: 750; letter-spacing: .18em; }.arcade-brand h2 { margin: 0; font-size: clamp(20px,2.8vw,27px); letter-spacing: -.04em; }
.arcade-mark { position: relative; width: 42px; height: 42px; flex: 0 0 42px; border-radius: 13px; background: var(--teal); box-shadow: inset 0 0 0 1px rgb(255 255 255 / 12%); }.arcade-mark i { position: absolute; width: 8px; height: 8px; border-radius: 2px; background: var(--brand); }.arcade-mark i:nth-child(1) { top: 9px; left: 9px; }.arcade-mark i:nth-child(2) { top: 9px; left: 19px; }.arcade-mark i:nth-child(3) { top: 19px; left: 19px; background: #f6dfab; }.arcade-mark i:nth-child(4) { top: 29px; left: 9px; background: #a6d7bd; }
.arcade-head-actions { display: flex; align-items: center; gap: 10px; }.arcade-head-actions > span { padding: 5px 9px; border: 1px solid var(--line); border-radius: 99px; color: var(--text-3); font-size: 10px; white-space: nowrap; }.arcade-close { width: 40px; height: 40px; display: grid; place-items: center; flex-shrink: 0; border: 1px solid var(--line); border-radius: 50%; background: var(--surface); color: var(--text-2); font-size: 25px; line-height: 1; transition: background var(--dur-1),color var(--dur-1),transform var(--dur-1); }.arcade-close:hover { background: var(--surface-2); color: var(--text); transform: rotate(5deg); }
.arcade-context { display: flex; align-items: center; gap: 7px; margin: 0 clamp(18px,3vw,30px) 15px; padding: 10px 12px; border-radius: 10px; background: var(--surface-2); color: var(--text-2); font-size: 11px; }.arcade-context > span:nth-child(2) { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }.arcade-context small { margin-left: auto; color: var(--text-3); font-size: 9px; white-space: nowrap; }.context-dot { width: 6px; height: 6px; flex-shrink: 0; border-radius: 50%; background: var(--ok); box-shadow: 0 0 0 3px color-mix(in srgb,var(--ok) 13%,transparent); }
.arcade-tabs { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 7px; padding: 0 clamp(18px,3vw,30px) 16px; }.arcade-tabs button { display: flex; align-items: center; gap: 9px; min-width: 0; min-height: 52px; padding: 9px 11px; border: 1px solid var(--line); border-radius: 12px; background: var(--surface); color: var(--text-2); text-align: left; transition: border-color var(--dur-1),background var(--dur-1),transform var(--dur-1); }.arcade-tabs button:hover { border-color: color-mix(in srgb,var(--brand) 40%,var(--line)); transform: translateY(-1px); }.arcade-tabs button.on { border-color: color-mix(in srgb,var(--brand) 52%,var(--line)); background: var(--brand-weak); color: var(--brand-strong); }.arcade-tab-glyph { width: 30px; height: 30px; display: grid; place-items: center; flex-shrink: 0; border-radius: 8px; background: var(--surface-2); font: 700 18px var(--font-mono); }.on .arcade-tab-glyph { background: var(--surface); }.arcade-tabs button > span:last-child { min-width: 0; }.arcade-tabs b,.arcade-tabs small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }.arcade-tabs b { font-size: 12px; }.arcade-tabs small { margin-top: 2px; color: var(--text-3); font-size: 7px; letter-spacing: .1em; }
.arcade-stage { padding: 0 clamp(18px,3vw,30px) 20px; }.arcade-stage :deep(.arcade-game) { margin: 0; }.arcade-foot { display: flex; align-items: center; gap: 14px; padding: 13px clamp(18px,3vw,30px); border-top: 1px solid var(--line); background: color-mix(in srgb,var(--surface-2) 55%,var(--surface)); color: var(--text-3); font-size: 9px; }.arcade-foot span { display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; }.arcade-foot kbd { min-width: 20px; padding: 2px 5px; border: 1px solid var(--line); border-bottom-width: 2px; border-radius: 5px; background: var(--surface); color: var(--text-2); font: 9px var(--font); text-align: center; }.arcade-foot small { margin-left: auto; font-size: 9px; }
.arcade-fade-enter-active,.arcade-fade-leave-active { transition: opacity 180ms var(--ease-out); }.arcade-fade-enter-active .arcade-dialog,.arcade-fade-leave-active .arcade-dialog { transition: transform 240ms var(--ease-out); }.arcade-fade-enter-from,.arcade-fade-leave-to { opacity: 0; }.arcade-fade-enter-from .arcade-dialog,.arcade-fade-leave-to .arcade-dialog { transform: translateY(12px) scale(.98); }
@media (max-width: 600px) { .arcade-head { align-items: flex-start; }.arcade-head-actions > span { display: none; }.arcade-context { align-items: flex-start; flex-wrap: wrap; }.arcade-context > span:nth-child(2) { flex: 1; }.arcade-context small { width: 100%; margin-left: 13px; }.arcade-tabs { gap: 5px; }.arcade-tabs button { justify-content: center; gap: 6px; padding: 8px 5px; }.arcade-tab-glyph { width: 25px; height: 25px; font-size: 15px; }.arcade-tabs b { font-size: 11px; }.arcade-tabs small { display: none; }.arcade-foot { flex-wrap: wrap; gap: 8px 12px; }.arcade-foot small { width: 100%; margin-left: 0; } }
@media (max-width: 380px) { .arcade-tab-glyph { display: none; }.arcade-brand p { letter-spacing: .12em; } }
@media (prefers-reduced-motion: reduce) { .arcade-fade-enter-active,.arcade-fade-leave-active,.arcade-fade-enter-active .arcade-dialog,.arcade-fade-leave-active .arcade-dialog { transition: none; }.arcade-tabs button,.arcade-close { transition: none; } }
</style>
