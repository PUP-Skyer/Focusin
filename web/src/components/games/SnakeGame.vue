<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'

const GRID_SIZE = 20
const CELL_SIZE = 24
const STORAGE_KEY = 'fi-game-snake-best'
const DIRECTIONS = {
  up: { x: 0, y: -1 },
  down: { x: 0, y: 1 },
  left: { x: -1, y: 0 },
  right: { x: 1, y: 0 }
}
const KEY_DIRECTIONS = {
  arrowup: 'up', w: 'up',
  arrowdown: 'down', s: 'down',
  arrowleft: 'left', a: 'left',
  arrowright: 'right', d: 'right'
}

const canvasRef = ref(null)
const overlayButtonRef = ref(null)
const phase = ref('ready')
const score = ref(0)
const best = ref(0)
const snake = ref([])
const food = ref(null)
const direction = ref({ ...DIRECTIONS.right })
const pauseReason = ref('manual')
const directionQueue = []

let frameId = 0
let lastFrame = 0
let accumulator = 0
let mounted = false

const level = computed(() => Math.floor(score.value / 50) + 1)
const stepDuration = computed(() => Math.max(62, 145 - (level.value - 1) * 9))
const status = computed(() => {
  if (phase.value === 'running') return { label: '游戏进行中', tone: 'running' }
  if (phase.value === 'paused') {
    const reason = pauseReason.value === 'blur' ? '窗口失焦' : pauseReason.value === 'hidden' ? '页面隐藏' : '进度保留'
    return { label: `已暂停 · ${reason}`, tone: 'paused' }
  }
  if (phase.value === 'over') return { label: '本局已结束', tone: 'over' }
  return { label: '等待开始', tone: 'ready' }
})
const overlay = computed(() => {
  if (phase.value === 'paused') {
    const description = pauseReason.value === 'blur'
      ? '窗口失焦，游戏已自动暂停。'
      : pauseReason.value === 'hidden'
        ? '页面已隐藏，游戏已自动暂停。'
        : '当前进度已保留，不会继续移动。'
    return { kicker: '游戏已暂停', title: '休息一下', description, action: '继续游戏', hint: '按空格或 P 继续' }
  }
  if (phase.value === 'over') {
    return {
      kicker: '本局结束',
      title: '游戏结束',
      description: `本局获得 ${score.value} 分，最佳成绩 ${best.value} 分。`,
      action: '再来一局',
      hint: '按 R 快速重开'
    }
  }
  return {
    kicker: '工作间隙',
    title: '来一局？',
    description: '吃掉橙色果实，避开墙壁和自己的身体。',
    action: '开始游戏',
    hint: '按空格也可以开始'
  }
})
const footerHint = computed(() => phase.value === 'paused' ? '进度已保留，随时可以继续。' : '切换窗口会自动暂停，放心离开。')

function loadBest() {
  try {
    const stored = Number(window.localStorage.getItem(STORAGE_KEY))
    if (Number.isFinite(stored) && stored > 0) best.value = Math.floor(stored)
  } catch {
    best.value = 0
  }
}

function saveBest() {
  try {
    window.localStorage.setItem(STORAGE_KEY, String(best.value))
  } catch {
    // 存储不可用时仍可正常游戏。
  }
}

function createFood() {
  const occupied = new Set(snake.value.map(segment => `${segment.x},${segment.y}`))
  const empty = []
  for (let y = 0; y < GRID_SIZE; y += 1) {
    for (let x = 0; x < GRID_SIZE; x += 1) {
      if (!occupied.has(`${x},${y}`)) empty.push({ x, y })
    }
  }
  return empty.length ? empty[Math.floor(Math.random() * empty.length)] : null
}

function resetBoard() {
  snake.value = [
    { x: 10, y: 10 },
    { x: 9, y: 10 },
    { x: 8, y: 10 }
  ]
  direction.value = { ...DIRECTIONS.right }
  directionQueue.length = 0
  score.value = 0
  food.value = createFood()
  accumulator = 0
  lastFrame = 0
}

function focusCanvas() {
  nextTick(() => {
    if (mounted && phase.value === 'running') canvasRef.value?.focus({ preventScroll: true })
  })
}

function beginRunning() {
  phase.value = 'running'
  pauseReason.value = 'manual'
  accumulator = 0
  lastFrame = 0
  focusCanvas()
}

function primaryAction() {
  if (phase.value === 'over') resetBoard()
  beginRunning()
}

function restartGame() {
  resetBoard()
  beginRunning()
}

function pauseGame(reason = 'manual') {
  if (phase.value !== 'running') return
  phase.value = 'paused'
  pauseReason.value = reason
  accumulator = 0
  lastFrame = 0
}

function togglePause() {
  if (phase.value === 'running') {
    pauseGame()
    nextTick(() => {
      if (mounted && phase.value === 'paused') overlayButtonRef.value?.focus({ preventScroll: true })
    })
  } else if (phase.value === 'paused') {
    beginRunning()
  }
}

function requestDirection(name) {
  if (phase.value !== 'running' || !DIRECTIONS[name]) return
  const next = DIRECTIONS[name]
  const basis = directionQueue.at(-1) || direction.value
  if (next.x === -basis.x && next.y === -basis.y) return
  if (next.x === basis.x && next.y === basis.y) return
  if (directionQueue.length < 2) directionQueue.push({ ...next })
}

function tick() {
  if (directionQueue.length) direction.value = directionQueue.shift()
  const head = snake.value[0]
  const next = { x: head.x + direction.value.x, y: head.y + direction.value.y }
  const eating = food.value?.x === next.x && food.value?.y === next.y
  const body = eating ? snake.value : snake.value.slice(0, -1)
  const hitWall = next.x < 0 || next.y < 0 || next.x >= GRID_SIZE || next.y >= GRID_SIZE
  const hitSelf = body.some(segment => segment.x === next.x && segment.y === next.y)

  if (hitWall || hitSelf) {
    phase.value = 'over'
    accumulator = 0
    nextTick(() => {
      if (mounted && phase.value === 'over') overlayButtonRef.value?.focus({ preventScroll: true })
    })
    return
  }

  snake.value.unshift(next)
  if (eating) {
    score.value += 10
    if (score.value > best.value) {
      best.value = score.value
      saveBest()
    }
    food.value = createFood()
  } else {
    snake.value.pop()
  }
}

function drawBoard() {
  const canvas = canvasRef.value
  const context = canvas?.getContext('2d')
  if (!canvas || !context) return
  context.imageSmoothingEnabled = false
  context.clearRect(0, 0, canvas.width, canvas.height)
  context.fillStyle = '#0b4b48'
  context.fillRect(0, 0, canvas.width, canvas.height)

  context.fillStyle = 'rgba(244, 241, 233, 0.022)'
  for (let y = 0; y < GRID_SIZE; y += 1) {
    for (let x = 0; x < GRID_SIZE; x += 1) {
      if ((x + y) % 2 === 0) context.fillRect(x * CELL_SIZE, y * CELL_SIZE, CELL_SIZE, CELL_SIZE)
    }
  }

  context.strokeStyle = 'rgba(244, 241, 233, 0.09)'
  context.lineWidth = 1
  context.beginPath()
  for (let index = 1; index < GRID_SIZE; index += 1) {
    const position = index * CELL_SIZE + 0.5
    context.moveTo(position, 0)
    context.lineTo(position, canvas.height)
    context.moveTo(0, position)
    context.lineTo(canvas.width, position)
  }
  context.stroke()

  if (food.value) drawFood(context, food.value)
  for (let index = snake.value.length - 1; index >= 0; index -= 1) {
    drawSnakeSegment(context, snake.value[index], index === 0, index)
  }
}

function drawFood(context, item) {
  const x = item.x * CELL_SIZE
  const y = item.y * CELL_SIZE
  context.fillStyle = '#c96716'
  context.fillRect(x + 5, y + 8, 14, 13)
  context.fillStyle = '#ef8b23'
  context.fillRect(x + 5, y + 6, 14, 13)
  context.fillStyle = '#fff0d8'
  context.fillRect(x + 8, y + 8, 4, 4)
  context.fillStyle = '#78b98b'
  context.fillRect(x + 12, y + 3, 6, 4)
  context.fillRect(x + 15, y + 1, 5, 4)
}

function drawSnakeSegment(context, segment, isHead, index) {
  const x = segment.x * CELL_SIZE
  const y = segment.y * CELL_SIZE
  context.fillStyle = isHead ? '#dceacb' : index % 2 ? '#91c7a5' : '#a9d7b5'
  context.fillRect(x + 2, y + 2, 20, 20)
  if (!isHead) {
    context.fillStyle = '#6da889'
    context.fillRect(x + 8, y + 8, 4, 4)
    return
  }

  context.strokeStyle = '#0b4b48'
  context.lineWidth = 2
  context.strokeRect(x + 2, y + 2, 20, 20)
  const eyes = {
    right: [[16, 6], [16, 14]],
    left: [[6, 6], [6, 14]],
    up: [[6, 6], [14, 6]],
    down: [[6, 16], [14, 16]]
  }[direction.value.x === 1 ? 'right' : direction.value.x === -1 ? 'left' : direction.value.y === -1 ? 'up' : 'down']
  context.fillStyle = '#0b4b48'
  eyes.forEach(([eyeX, eyeY]) => {
    context.fillRect(x + eyeX - 1, y + eyeY - 1, 4, 4)
    context.fillStyle = '#fff0d8'
    context.fillRect(x + eyeX, y + eyeY, 1, 1)
    context.fillStyle = '#0b4b48'
  })
}

function frame(now) {
  if (!mounted) return
  const elapsed = lastFrame ? Math.min(now - lastFrame, 250) : 0
  lastFrame = now
  if (phase.value === 'running') {
    accumulator += elapsed
    let steps = 0
    while (accumulator >= stepDuration.value && phase.value === 'running' && steps < 3) {
      accumulator -= stepDuration.value
      tick()
      steps += 1
    }
    if (steps === 3) accumulator = 0
  }
  drawBoard()
  frameId = window.requestAnimationFrame(frame)
}

function onKeyDown(event) {
  if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.key === 'Escape') return
  const target = event.target
  if (target instanceof Element && target.closest('input, textarea, select, [contenteditable]:not([contenteditable="false"])')) return
  const key = event.key.toLowerCase()
  if ((event.code === 'Space' || key === ' ') && target instanceof Element && target.closest('button')) return
  const directionName = KEY_DIRECTIONS[key]
  if (directionName) {
    event.preventDefault()
    requestDirection(directionName)
    return
  }
  if (event.code === 'Space' || key === ' ') {
    event.preventDefault()
    if (!event.repeat) {
      if (phase.value === 'running' || phase.value === 'paused') togglePause()
      else primaryAction()
    }
    return
  }
  if (key === 'p' && !event.repeat && (phase.value === 'running' || phase.value === 'paused')) {
    event.preventDefault()
    togglePause()
    return
  }
  if (key === 'r' && !event.repeat) {
    event.preventDefault()
    restartGame()
  }
}

function onVisibilityChange() {
  if (document.hidden) pauseGame('hidden')
}

function onWindowBlur() {
  pauseGame('blur')
}

onMounted(() => {
  mounted = true
  loadBest()
  resetBoard()
  drawBoard()
  window.addEventListener('keydown', onKeyDown)
  window.addEventListener('blur', onWindowBlur)
  document.addEventListener('visibilitychange', onVisibilityChange)
  frameId = window.requestAnimationFrame(frame)
})

onUnmounted(() => {
  mounted = false
  window.cancelAnimationFrame(frameId)
  window.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('blur', onWindowBlur)
  document.removeEventListener('visibilitychange', onVisibilityChange)
})
</script>

<template>
  <div class="arcade-game" data-game="snake" :data-state="phase" :data-score="score" :data-best="best">
    <header class="game-hud">
      <div class="title-lockup">
        <span class="pixel-mark" aria-hidden="true"><i></i><i></i><i></i><i></i></span>
        <div>
          <p class="game-eyebrow">工作间隙</p>
          <h2>贪吃蛇</h2>
        </div>
      </div>
      <dl class="scoreboard">
        <div class="score-item score-item-main">
          <dt>得分</dt>
          <dd>{{ score }}</dd>
        </div>
        <div class="score-item">
          <dt>最佳</dt>
          <dd>{{ best }}</dd>
        </div>
        <div class="score-item">
          <dt>速度</dt>
          <dd>{{ level }}<small>级</small></dd>
        </div>
      </dl>
    </header>

    <div class="game-layout">
      <section class="board-column" aria-label="游戏棋盘">
        <div class="board-shell">
          <canvas
            ref="canvasRef"
            width="480"
            height="480"
            :tabindex="phase === 'running' ? 0 : -1"
            role="application"
            aria-label="贪吃蛇游戏棋盘。使用方向键或 W A S D 移动，空格暂停，P 暂停或继续，R 重新开始。"
          >你的浏览器不支持 Canvas。</canvas>
          <div v-if="phase !== 'running'" class="game-overlay" aria-live="polite" aria-atomic="true">
            <div class="overlay-card">
              <span class="overlay-kicker">{{ overlay.kicker }}</span>
              <h3>{{ overlay.title }}</h3>
              <p>{{ overlay.description }}</p>
              <button
                ref="overlayButtonRef"
                type="button"
                class="game-button primary-button"
                @pointerdown.stop
                @keydown.stop
                @click.stop="primaryAction"
              >{{ overlay.action }}</button>
              <span class="overlay-hint">{{ overlay.hint }}</span>
            </div>
          </div>
        </div>
        <div class="board-caption"><span>20 × 20 棋盘</span><span>每颗果实 +10 分</span></div>
      </section>

      <aside class="control-panel" aria-label="游戏控制">
        <div class="status-line" :class="`status-${status.tone}`">
          <span class="status-dot" aria-hidden="true"></span>
          <span>{{ status.label }}</span>
        </div>
        <div class="control-heading">
          <h3>方向控制</h3>
          <p>轻点即可转向</p>
        </div>
        <div class="touch-controls" role="group" aria-label="方向控制">
          <button type="button" class="direction-button direction-up" data-control="up" aria-label="向上"
            @pointerdown.prevent.stop="requestDirection('up')" @keydown.stop @click.stop="requestDirection('up')">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6" /></svg>
          </button>
          <button type="button" class="direction-button direction-left" data-control="left" aria-label="向左"
            @pointerdown.prevent.stop="requestDirection('left')" @keydown.stop @click.stop="requestDirection('left')">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6" /></svg>
          </button>
          <button type="button" class="direction-button direction-down" data-control="down" aria-label="向下"
            @pointerdown.prevent.stop="requestDirection('down')" @keydown.stop @click.stop="requestDirection('down')">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6" /></svg>
          </button>
          <button type="button" class="direction-button direction-right" data-control="right" aria-label="向右"
            @pointerdown.prevent.stop="requestDirection('right')" @keydown.stop @click.stop="requestDirection('right')">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6" /></svg>
          </button>
        </div>
        <div class="keyboard-guide">
          <p><span>移动</span><kbd>方向键</kbd><span>或</span><kbd>WASD</kbd></p>
          <p><span>暂停</span><kbd>Space</kbd><kbd>P</kbd></p>
          <p><span>重开</span><kbd>R</kbd></p>
        </div>
      </aside>
    </div>

    <footer class="game-actions">
      <div class="action-buttons">
        <button
          type="button"
          class="game-button secondary-button"
          :disabled="phase === 'ready' || phase === 'over'"
          @pointerdown.stop
          @keydown.stop
          @click.stop="togglePause"
        >{{ phase === 'paused' ? '继续游戏' : '暂停游戏' }}</button>
        <button type="button" class="game-button secondary-button"
          @pointerdown.stop @keydown.stop @click.stop="restartGame">重新开始</button>
      </div>
      <p>{{ footerHint }}</p>
    </footer>
  </div>
</template>

<style scoped>
.arcade-game {
  width: 100%; max-width: 780px; margin: 0 auto; padding: clamp(16px, 3vw, 24px);
  box-sizing: border-box; color: var(--text); background: var(--surface);
  border: 1px solid var(--line); border-radius: 24px; box-shadow: var(--shadow-1); font-family: var(--font);
}
.game-hud {
  display: flex; align-items: center; justify-content: space-between; gap: 24px;
  padding-bottom: 18px; border-bottom: 1px solid var(--line);
}
.title-lockup { display: flex; align-items: center; gap: 12px; min-width: 0; }
.pixel-mark {
  position: relative; flex: 0 0 auto; width: 42px; height: 42px;
  border-radius: 12px; background: var(--brand-weak);
}
.pixel-mark i {
  position: absolute; width: 8px; height: 8px; border-radius: 2px; background: var(--brand-strong);
}
.pixel-mark i:nth-child(1) { left: 9px; top: 11px; }
.pixel-mark i:nth-child(2) { left: 17px; top: 11px; }
.pixel-mark i:nth-child(3) { left: 17px; top: 19px; }
.pixel-mark i:nth-child(4) { left: 25px; top: 19px; }
.game-eyebrow {
  margin: 0 0 3px; color: var(--text-3); font-size: 11px; font-weight: 650; letter-spacing: 0.12em;
}
.title-lockup h2 {
  margin: 0; font-size: clamp(20px, 3vw, 24px); line-height: 1.15; letter-spacing: -0.03em;
}
.scoreboard { display: flex; align-items: center; gap: clamp(18px, 4vw, 32px); margin: 0; }
.score-item { min-width: 44px; }
.score-item dt {
  margin-bottom: 4px; color: var(--text-3); font-size: 11px; font-weight: 600; letter-spacing: 0.08em;
}
.score-item dd {
  margin: 0; color: var(--text); font-size: 20px; font-weight: 720; line-height: 1;
  font-variant-numeric: tabular-nums;
}
.score-item-main dd { color: var(--brand-strong); font-size: 28px; }
.score-item small { margin-left: 3px; color: var(--text-3); font-size: 11px; font-weight: 600; }
.game-layout {
  display: grid; grid-template-columns: minmax(0, 480px) minmax(190px, 1fr);
  gap: 24px; align-items: start; margin-top: 20px;
}
.board-column { min-width: 0; }
.board-shell {
  position: relative; width: 100%; max-width: 480px; margin: 0 auto; overflow: hidden;
  border-radius: 16px; background: #0b4b48; box-shadow: inset 0 0 0 1px rgba(244, 241, 233, 0.14);
}
.board-shell canvas {
  display: block; width: 100%; max-width: 480px; height: auto; aspect-ratio: 1;
  image-rendering: pixelated; outline: none;
}
.board-shell canvas:focus-visible { box-shadow: inset 0 0 0 3px #fff0d8; }
.game-overlay {
  position: absolute; inset: 0; display: grid; place-items: center; padding: 20px;
  background: rgba(5, 37, 35, 0.7);
}
.overlay-card {
  width: min(100%, 300px); padding: 24px; box-sizing: border-box; text-align: center;
  background: var(--surface); border: 1px solid var(--line); border-radius: 18px; box-shadow: var(--shadow-1);
}
.overlay-kicker {
  display: inline-flex; padding: 5px 9px; color: var(--text); background: var(--brand-weak);
  border-radius: 999px; font-size: 11px; font-weight: 700; letter-spacing: 0.06em;
}
.overlay-card h3 { margin: 14px 0 8px; font-size: 24px; line-height: 1.2; letter-spacing: -0.03em; }
.overlay-card p {
  margin: 0 0 18px; color: var(--text-2); font-size: 13px; line-height: 1.7; text-wrap: pretty;
}
.overlay-hint { display: block; margin-top: 12px; color: var(--text-3); font-size: 11px; }
.board-caption {
  display: flex; justify-content: space-between; gap: 12px; max-width: 480px; margin: 10px auto 0;
  color: var(--text-3); font-size: 11px; font-variant-numeric: tabular-nums;
}
.control-panel {
  display: flex; flex-direction: column; gap: 18px; padding: 18px; box-sizing: border-box;
  background: var(--surface-2); border: 1px solid var(--line); border-radius: 18px;
}
.status-line {
  display: flex; align-items: center; gap: 8px; min-height: 20px;
  color: var(--text-2); font-size: 12px; font-weight: 650;
}
.status-dot {
  width: 7px; height: 7px; flex: 0 0 auto; border-radius: 50%; background: var(--text-3);
}
.status-running .status-dot { background: var(--ok); }
.status-paused .status-dot { background: var(--brand); }
.status-over .status-dot { background: var(--warn); }
.control-heading h3 { margin: 0 0 4px; font-size: 14px; }
.control-heading p { margin: 0; color: var(--text-3); font-size: 11px; }
.touch-controls {
  display: grid; grid-template-columns: repeat(3, 44px); grid-template-rows: repeat(2, 44px);
  gap: 8px; justify-content: center; user-select: none;
}
.direction-button {
  display: grid; place-items: center; width: 44px; height: 44px; padding: 0;
  color: var(--text); background: var(--surface); border: 1px solid var(--line); border-radius: 12px;
  box-shadow: var(--shadow-1); cursor: pointer; touch-action: manipulation;
  transition: background-color 140ms ease, border-color 140ms ease, transform 140ms ease;
}
.direction-button:hover {
  color: var(--text); background: var(--brand-weak); border-color: var(--brand);
}
.direction-button:active { transform: translateY(1px); }
.direction-button svg {
  width: 20px; height: 20px; fill: none; stroke: currentColor; stroke-width: 1.8;
  stroke-linecap: round; stroke-linejoin: round; pointer-events: none;
}
.direction-up { grid-column: 2; grid-row: 1; }
.direction-left { grid-column: 1; grid-row: 2; }
.direction-down { grid-column: 2; grid-row: 2; }
.direction-right { grid-column: 3; grid-row: 2; }
.direction-left svg { transform: rotate(-90deg); }
.direction-down svg { transform: rotate(180deg); }
.direction-right svg { transform: rotate(90deg); }
.keyboard-guide { display: grid; gap: 9px; padding-top: 16px; border-top: 1px solid var(--line); }
.keyboard-guide p {
  display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin: 0;
  color: var(--text-3); font-size: 11px;
}
.keyboard-guide p > span:first-child { min-width: 28px; margin-right: auto; color: var(--text-2); }
kbd {
  padding: 3px 6px; color: var(--text-2); background: var(--surface);
  border: 1px solid var(--line); border-bottom-width: 2px; border-radius: 5px;
  font-family: var(--font); font-size: 10px; line-height: 1;
}
.game-actions {
  display: flex; align-items: center; justify-content: space-between; gap: 16px;
  margin-top: 20px; padding-top: 18px; border-top: 1px solid var(--line);
}
.action-buttons { display: flex; flex: 0 0 auto; gap: 8px; }
.game-button {
  min-height: 44px; padding: 9px 15px; box-sizing: border-box; border-radius: 10px;
  font-family: var(--font); font-size: 13px; font-weight: 680; cursor: pointer; touch-action: manipulation;
  transition: background-color 140ms ease, border-color 140ms ease, transform 140ms ease;
}
.primary-button {
  width: 100%; min-height: 44px; color: color-mix(in srgb, var(--surface) 20%, #000);
  background: var(--brand); border: 1px solid var(--brand);
}
.primary-button:hover { background: var(--brand); border-color: var(--brand-strong); }
.secondary-button { color: var(--text); background: var(--surface-2); border: 1px solid var(--line); }
.secondary-button:hover:not(:disabled) {
  color: var(--text); background: var(--brand-weak); border-color: var(--brand);
}
.game-button:active:not(:disabled), .direction-button:active { transform: translateY(1px); }
.game-button:disabled { opacity: 0.45; cursor: not-allowed; }
.game-button:focus-visible, .direction-button:focus-visible { outline: 3px solid var(--brand-strong); outline-offset: 3px; }
.game-actions > p {
  margin: 0; color: var(--text-3); font-size: 11px; line-height: 1.5; text-align: right; text-wrap: pretty;
}
@media (max-width: 680px) {
  .game-layout { grid-template-columns: minmax(0, 1fr); gap: 16px; }
  .control-panel {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(148px, 1fr));
    align-items: center; gap: 14px 20px; padding: 16px;
  }
  .status-line { grid-column: 1 / -1; }
  .control-heading { display: none; }
  .keyboard-guide { padding-top: 0; border-top: 0; }
}
@media (max-width: 540px) {
  .arcade-game { border-radius: 20px; }
  .game-hud { flex-direction: column; align-items: stretch; gap: 16px; }
  .scoreboard { justify-content: space-between; gap: 12px; }
  .score-item { min-width: 0; }
  .game-actions { flex-direction: column; align-items: stretch; }
  .action-buttons { display: grid; grid-template-columns: 1fr 1fr; }
  .game-actions > p { text-align: center; }
}
@media (max-width: 360px) {
  .control-panel { grid-template-columns: 1fr; justify-items: center; }
  .status-line { justify-self: start; }
  .keyboard-guide { width: 100%; }
}
@media (prefers-reduced-motion: reduce) {
  .game-button, .direction-button { transition: none; }
  .game-button:active:not(:disabled), .direction-button:active { transform: none; }
}
</style>
