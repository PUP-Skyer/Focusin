<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'

const COLS = 10
const ROWS = 20
const CELL = 30
const BEST_KEY = 'fi-game-tetris-best'
const TYPES = ['I', 'O', 'T', 'S', 'Z', 'J', 'L']
const NAMES = { I: '一字形', O: '方形', T: 'T 形', S: 'S 形', Z: 'Z 形', J: 'J 形', L: 'L 形' }
const COLORS = {
  I: '#9ed9c2',
  O: '#f1c75b',
  T: '#ef8b23',
  S: '#78b89b',
  Z: '#d9755b',
  J: '#83aec7',
  L: '#dca052',
}
const SHAPES = {
  I: [[0, 0, 0, 0], [1, 1, 1, 1], [0, 0, 0, 0], [0, 0, 0, 0]],
  O: [[1, 1], [1, 1]],
  T: [[0, 1, 0], [1, 1, 1], [0, 0, 0]],
  S: [[0, 1, 1], [1, 1, 0], [0, 0, 0]],
  Z: [[1, 1, 0], [0, 1, 1], [0, 0, 0]],
  J: [[1, 0, 0], [1, 1, 1], [0, 0, 0]],
  L: [[0, 0, 1], [1, 1, 1], [0, 0, 0]],
}
const LINE_SCORES = [0, 100, 300, 500, 800]

const boardCanvas = ref(null)
const phase = ref('ready')
const score = ref(0)
const lines = ref(0)
const best = ref(readBest())
const nextType = ref('')
const board = ref(emptyBoard())
const current = ref(null)
const level = computed(() => Math.floor(lines.value / 10) + 1)
const dropInterval = computed(() => Math.max(85, Math.round(850 * Math.pow(0.82, level.value - 1))))
const phaseLabel = computed(() => ({ ready: '待开始', running: '进行中', paused: '已暂停', over: '已结束' })[phase.value])
const nextLabel = computed(() => nextType.value ? `下一个：${NAMES[nextType.value]}` : '下一个：等待开始')
const nextCells = computed(() => {
  const cells = Array.from({ length: 16 }, () => ({ filled: false, color: 'transparent' }))
  if (!nextType.value) return cells
  const shape = SHAPES[nextType.value]
  const offsetX = Math.round((4 - shape[0].length) / 2)
  const offsetY = Math.round((4 - shape.length) / 2)
  shape.forEach((row, y) => row.forEach((value, x) => {
    if (value) cells[(y + offsetY) * 4 + x + offsetX] = { filled: true, color: COLORS[nextType.value] }
  }))
  return cells
})
const overlayCopy = computed(() => ({
  ready: { eyebrow: '片刻专注', title: '把空隙填满', text: '移动、旋转、叠齐，让整行消失。', button: '开始游戏' },
  paused: { eyebrow: '节奏稍停', title: '棋盘会等你回来', text: '已保留当前进度，准备好再继续。', button: '继续游戏' },
  over: { eyebrow: '本局结束', title: '休息一下，再试一次', text: `本局 ${score.value} 分，消除 ${lines.value} 行。`, button: '再来一局' },
})[phase.value] || { eyebrow: '', title: '', text: '', button: '开始游戏' })

let bag = []
let rafId = 0
let lastTime = 0
let dropElapsed = 0

function emptyBoard() {
  return Array.from({ length: ROWS }, () => Array(COLS).fill(null))
}

function readBest() {
  try {
    const value = Number(localStorage.getItem(BEST_KEY))
    return Number.isFinite(value) && value > 0 ? Math.floor(value) : 0
  } catch {
    return 0
  }
}

function saveBest() {
  try {
    localStorage.setItem(BEST_KEY, String(best.value))
  } catch {
    return
  }
}

function updateBest() {
  if (score.value > best.value) best.value = score.value
}

function takeFromBag() {
  if (!bag.length) {
    bag = [...TYPES]
    for (let index = bag.length - 1; index > 0; index -= 1) {
      const target = Math.floor(Math.random() * (index + 1))
      ;[bag[index], bag[target]] = [bag[target], bag[index]]
    }
  }
  return bag.pop()
}

function makePiece(type) {
  const matrix = SHAPES[type].map(row => [...row])
  return { type, matrix, x: Math.floor((COLS - matrix[0].length) / 2), y: 0 }
}

function collides(matrix, x, y) {
  for (let row = 0; row < matrix.length; row += 1) {
    for (let col = 0; col < matrix[row].length; col += 1) {
      if (!matrix[row][col]) continue
      const boardX = x + col
      const boardY = y + row
      if (boardX < 0 || boardX >= COLS || boardY >= ROWS) return true
      if (boardY >= 0 && board.value[boardY][boardX]) return true
    }
  }
  return false
}

function drawTile(context, x, y, color, alpha = 1) {
  if (x < 0 || y < 0 || x >= COLS || y >= ROWS) return
  const left = x * CELL + 2
  const top = y * CELL + 2
  const size = CELL - 4
  context.save()
  context.globalAlpha = alpha
  context.fillStyle = color
  context.fillRect(left, top, size, size)
  context.fillStyle = 'rgb(255 255 255 / 24%)'
  context.fillRect(left + 2, top + 2, size - 4, 3)
  context.fillRect(left + 2, top + 2, 3, size - 5)
  context.fillStyle = 'rgb(11 75 72 / 18%)'
  context.fillRect(left + 2, top + size - 4, size - 4, 3)
  context.restore()
}

function drawGhost(context, ghostY) {
  if (!current.value || ghostY === current.value.y) return
  context.save()
  context.globalAlpha = 0.5
  current.value.matrix.forEach((row, rowIndex) => row.forEach((value, colIndex) => {
    if (!value) return
    const x = current.value.x + colIndex
    const y = ghostY + rowIndex
    if (x < 0 || y < 0 || x >= COLS || y >= ROWS) return
    context.fillStyle = 'rgb(255 255 255 / 12%)'
    context.fillRect(x * CELL + 3, y * CELL + 3, CELL - 6, CELL - 6)
    context.strokeStyle = COLORS[current.value.type]
    context.lineWidth = 1.5
    context.strokeRect(x * CELL + 3.5, y * CELL + 3.5, CELL - 7, CELL - 7)
  }))
  context.restore()
}

function boardCells(piece) {
  const cells = []
  piece.matrix.forEach((row, y) => row.forEach((value, x) => {
    if (value) cells.push({ x: piece.x + x, y: piece.y + y })
  }))
  return cells
}

function draw() {
  const canvas = boardCanvas.value
  if (!canvas) return
  const context = canvas.getContext('2d')
  if (!context) return
  context.fillStyle = '#0b4b48'
  context.fillRect(0, 0, canvas.width, canvas.height)
  context.beginPath()
  context.strokeStyle = 'rgb(239 248 240 / 8%)'
  context.lineWidth = 1
  for (let x = 0; x <= COLS; x += 1) {
    context.moveTo(x * CELL + 0.5, 0)
    context.lineTo(x * CELL + 0.5, ROWS * CELL)
  }
  for (let y = 0; y <= ROWS; y += 1) {
    context.moveTo(0, y * CELL + 0.5)
    context.lineTo(COLS * CELL, y * CELL + 0.5)
  }
  context.stroke()
  board.value.forEach((row, y) => row.forEach((type, x) => {
    if (type) drawTile(context, x, y, COLORS[type], 0.88)
  }))
  if (current.value) {
    let ghostY = current.value.y
    while (!collides(current.value.matrix, current.value.x, ghostY + 1)) ghostY += 1
    drawGhost(context, ghostY)
    boardCells(current.value).forEach(({ x, y }) => drawTile(context, x, y, COLORS[current.value.type]))
  }
}

function spawnPiece() {
  current.value = makePiece(nextType.value)
  nextType.value = takeFromBag()
  dropElapsed = 0
  if (collides(current.value.matrix, current.value.x, current.value.y)) finishGame()
}

function lockPiece() {
  if (!current.value) return
  const cells = boardCells(current.value)
  if (cells.some(({ y }) => y < 0)) {
    finishGame()
    return
  }
  cells.forEach(({ x, y }) => {
    if (y >= 0 && y < ROWS && x >= 0 && x < COLS) board.value[y][x] = current.value.type
  })
  const remaining = board.value.filter(row => row.some(cell => !cell))
  const cleared = ROWS - remaining.length
  if (cleared) {
    score.value += LINE_SCORES[cleared] * level.value
    lines.value += cleared
    board.value = [...remaining, ...Array.from({ length: cleared }, () => Array(COLS).fill(null))]
  }
  updateBest()
  saveBest()
  spawnPiece()
  draw()
}

function finishGame() {
  phase.value = 'over'
  current.value = null
  stopLoop()
  updateBest()
  saveBest()
  draw()
}

function move(direction) {
  if (phase.value !== 'running' || !current.value) return
  if (collides(current.value.matrix, current.value.x + direction, current.value.y)) return
  current.value.x += direction
  draw()
}

function rotate() {
  if (phase.value !== 'running' || !current.value) return
  const matrix = current.value.matrix[0].map((_, index) => current.value.matrix.map(row => row[index]).reverse())
  for (const kick of [0, -1, 1, -2, 2]) {
    if (!collides(matrix, current.value.x + kick, current.value.y)) {
      current.value.matrix = matrix
      current.value.x += kick
      draw()
      return
    }
  }
}

function stepDown(manual = false) {
  if (phase.value !== 'running' || !current.value) return false
  if (collides(current.value.matrix, current.value.x, current.value.y + 1)) {
    lockPiece()
    return true
  }
  current.value.y += 1
  if (manual) {
    score.value += 1
    updateBest()
    dropElapsed = 0
  }
  draw()
  return false
}

function hardDrop() {
  if (phase.value !== 'running' || !current.value) return
  let distance = 0
  while (!collides(current.value.matrix, current.value.x, current.value.y + 1)) {
    current.value.y += 1
    distance += 1
  }
  score.value += distance * 2
  lockPiece()
}

function control(action) {
  if (action === 'left') move(-1)
  else if (action === 'right') move(1)
  else if (action === 'rotate') rotate()
  else if (action === 'down') stepDown(true)
  else if (action === 'drop') hardDrop()
}

function onControlClick(event, action) {
  if (event.detail === 0) control(action)
}

function frame(now) {
  if (phase.value !== 'running') {
    rafId = 0
    return
  }
  const elapsed = lastTime ? Math.min(Math.max(now - lastTime, 0), 100) : 0
  lastTime = now
  dropElapsed += elapsed
  while (dropElapsed >= dropInterval.value && phase.value === 'running') {
    dropElapsed -= dropInterval.value
    if (stepDown(false)) break
  }
  draw()
  if (phase.value === 'running') rafId = requestAnimationFrame(frame)
  else rafId = 0
}

function startLoop() {
  stopLoop()
  lastTime = 0
  dropElapsed = 0
  if (phase.value === 'running') rafId = requestAnimationFrame(frame)
}

function stopLoop() {
  if (rafId) cancelAnimationFrame(rafId)
  rafId = 0
  lastTime = 0
}

function focusBoard() {
  nextTick(() => boardCanvas.value?.focus({ preventScroll: true }))
}

function startGame() {
  updateBest()
  saveBest()
  board.value = emptyBoard()
  bag = []
  current.value = null
  nextType.value = takeFromBag()
  score.value = 0
  lines.value = 0
  phase.value = 'running'
  spawnPiece()
  startLoop()
  draw()
  focusBoard()
}

function pauseGame() {
  if (phase.value !== 'running') return
  phase.value = 'paused'
  stopLoop()
  updateBest()
  saveBest()
  draw()
}

function resumeGame() {
  if (phase.value !== 'paused') return
  phase.value = 'running'
  startLoop()
  draw()
  focusBoard()
}

function togglePause() {
  if (phase.value === 'running') pauseGame()
  else if (phase.value === 'paused') resumeGame()
}

function primaryAction() {
  if (phase.value === 'paused') resumeGame()
  else startGame()
}

function autoPause() {
  if (phase.value === 'running') pauseGame()
}

function onVisibilityChange() {
  if (document.hidden) autoPause()
}

function onKeydown(event) {
  if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey || event.isComposing) return
  const target = event.target
  if (target instanceof HTMLElement && target.closest('input, textarea, select, [contenteditable="true"]')) return
  const key = event.key.toLowerCase()
  if ((key === ' ' || key === 'spacebar') && target instanceof HTMLElement && target.closest('button')) return
  const handled = ['arrowleft', 'arrowright', 'arrowup', 'arrowdown', 'a', 'd', 'w', 'x', 's', ' ', 'spacebar', 'p', 'r']
  if (!handled.includes(key)) return
  event.preventDefault()
  if (event.repeat && ['arrowup', 'w', 'x', ' ', 'spacebar', 'p', 'r'].includes(key)) return
  if (key === 'r') {
    startGame()
    return
  }
  if (phase.value === 'ready' || phase.value === 'over') {
    if (key === 'p' || key === ' ' || key === 'spacebar') startGame()
    return
  }
  if (key === 'p') {
    togglePause()
    return
  }
  if (phase.value !== 'running') return
  if (key === 'arrowleft' || key === 'a') move(-1)
  else if (key === 'arrowright' || key === 'd') move(1)
  else if (key === 'arrowup' || key === 'w' || key === 'x') rotate()
  else if (key === 'arrowdown' || key === 's') stepDown(true)
  else if (key === ' ' || key === 'spacebar') hardDrop()
}

onMounted(() => {
  draw()
  window.addEventListener('keydown', onKeydown)
  window.addEventListener('blur', autoPause)
  document.addEventListener('visibilitychange', onVisibilityChange)
})

onUnmounted(() => {
  stopLoop()
  updateBest()
  saveBest()
  window.removeEventListener('keydown', onKeydown)
  window.removeEventListener('blur', autoPause)
  document.removeEventListener('visibilitychange', onVisibilityChange)
})
</script>

<template>
  <section
    class="arcade-game"
    data-game="tetris"
    :data-state="phase"
    :data-score="score"
    :data-best="best"
    :data-lines="lines"
    aria-labelledby="tetris-title"
  >
    <header class="game-hud">
      <div class="hud-title">
        <span class="game-mark" aria-hidden="true"><i /><i /><i /><i /></span>
        <div>
          <h1 id="tetris-title">俄罗斯方块</h1>
          <p :class="['phase-label', phase]"><span aria-hidden="true" />{{ phaseLabel }}</p>
        </div>
      </div>
      <dl class="hud-stats">
        <div><dt>得分</dt><dd>{{ score.toLocaleString('zh-CN') }}</dd></div>
        <div><dt>最佳</dt><dd>{{ best.toLocaleString('zh-CN') }}</dd></div>
        <div><dt>消除行数</dt><dd>{{ lines }}</dd></div>
        <div><dt>等级</dt><dd>{{ level }}</dd></div>
      </dl>
    </header>

    <div class="game-layout">
      <div class="board-frame">
        <canvas
          ref="boardCanvas"
          class="game-board"
          width="300"
          height="600"
          :tabindex="phase === 'running' ? 0 : -1"
          role="application"
          aria-label="俄罗斯方块游戏棋盘，10 列 20 行。方向键移动，空格硬降，P 暂停。"
        />
        <div v-if="phase !== 'running'" class="game-overlay" role="status" aria-live="polite" aria-atomic="true">
          <div class="overlay-card">
            <p class="overlay-eyebrow"><span aria-hidden="true" />{{ overlayCopy.eyebrow }}</p>
            <h2>{{ overlayCopy.title }}</h2>
            <p class="overlay-text">{{ overlayCopy.text }}</p>
            <button class="primary-button" type="button" @click="primaryAction">{{ overlayCopy.button }}</button>
            <small v-if="phase === 'ready'">填满一行即可消除 · 每 10 行升一级</small>
          </div>
        </div>
      </div>

      <aside class="game-side" aria-label="游戏信息与操作">
        <section class="next-panel" aria-labelledby="next-title">
          <div class="side-heading"><h2 id="next-title">下一个</h2><span>NEXT</span></div>
          <div class="next-preview" role="img" :aria-label="nextLabel">
            <span
              v-for="(cell, index) in nextCells"
              :key="index"
              class="preview-cell"
              :class="{ filled: cell.filled }"
              :style="cell.filled ? { '--piece-color': cell.color } : undefined"
              aria-hidden="true"
            />
          </div>
        </section>

        <section class="play-guide" aria-labelledby="guide-title">
          <h2 id="guide-title">操作提示</h2>
          <dl>
            <div><dt>移动</dt><dd><kbd>←</kbd><kbd>→</kbd></dd></div>
            <div><dt>旋转</dt><dd><kbd>↑</kbd></dd></div>
            <div><dt>软降</dt><dd><kbd>↓</kbd></dd></div>
            <div><dt>硬降</dt><dd><kbd>Space</kbd></dd></div>
            <div><dt>暂停</dt><dd><kbd>P</kbd></dd></div>
            <div><dt>重开</dt><dd><kbd>R</kbd></dd></div>
          </dl>
        </section>

        <div class="side-actions">
          <button class="secondary-button" type="button" :disabled="phase !== 'running' && phase !== 'paused'" @click="togglePause">
            {{ phase === 'paused' ? '继续游戏' : '暂停游戏' }}
          </button>
          <button class="secondary-button" type="button" @click="startGame">重新开始</button>
        </div>
      </aside>
    </div>

    <div class="touch-controls" role="group" aria-label="触控游戏操作">
      <button type="button" data-control="left" aria-label="左移" :disabled="phase !== 'running'" @pointerdown.prevent="control('left')" @click="onControlClick($event, 'left')">
        <span class="control-glyph" aria-hidden="true">←</span><span>左移</span>
      </button>
      <button type="button" data-control="right" aria-label="右移" :disabled="phase !== 'running'" @pointerdown.prevent="control('right')" @click="onControlClick($event, 'right')">
        <span class="control-glyph" aria-hidden="true">→</span><span>右移</span>
      </button>
      <button type="button" data-control="rotate" aria-label="顺时针旋转" :disabled="phase !== 'running'" @pointerdown.prevent="control('rotate')" @click="onControlClick($event, 'rotate')">
        <span class="control-glyph" aria-hidden="true">↻</span><span>旋转</span>
      </button>
      <button type="button" data-control="down" aria-label="软降" :disabled="phase !== 'running'" @pointerdown.prevent="control('down')" @click="onControlClick($event, 'down')">
        <span class="control-glyph" aria-hidden="true">↓</span><span>软降</span>
      </button>
      <button type="button" data-control="drop" aria-label="直接落下" :disabled="phase !== 'running'" @pointerdown.prevent="control('drop')" @click="onControlClick($event, 'drop')">
        <span class="control-glyph" aria-hidden="true">⇊</span><span>落下</span>
      </button>
    </div>
  </section>
</template>

<style scoped>
.arcade-game {
  width: 100%;
  max-width: 640px;
  margin-inline: auto;
  color: var(--text);
  font-family: var(--font);
}
.game-hud {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  margin-bottom: 16px;
}
.hud-title {
  display: flex;
  align-items: center;
  gap: 11px;
  min-width: 0;
}
.game-mark {
  position: relative;
  width: 42px;
  height: 42px;
  flex: 0 0 42px;
  border-radius: 13px;
  background: #0b4b48;
  box-shadow: var(--shadow-1);
}
.game-mark i {
  position: absolute;
  width: 9px;
  height: 9px;
  border-radius: 2px;
  background: var(--brand);
}
.game-mark i:nth-child(1) { top: 9px; left: 9px; }
.game-mark i:nth-child(2) { top: 9px; left: 19px; }
.game-mark i:nth-child(3) { top: 19px; left: 19px; background: #f1c75b; }
.game-mark i:nth-child(4) { top: 19px; left: 9px; background: #9ed9c2; }
.hud-title h1 {
  margin: 0;
  font-size: clamp(17px, 2.6vw, 21px);
  line-height: 1.25;
  letter-spacing: -0.03em;
}
.phase-label {
  display: flex;
  align-items: center;
  gap: 5px;
  margin: 4px 0 0;
  color: var(--text-3);
  font-size: 10px;
  line-height: 1.2;
}
.phase-label > span {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--text-3);
}
.phase-label.running { color: var(--ok); }
.phase-label.running > span { background: var(--ok); }
.phase-label.paused { color: var(--brand-strong); }
.phase-label.paused > span { background: var(--brand); }
.phase-label.over { color: var(--warn); }
.phase-label.over > span { background: var(--warn); }
.hud-stats {
  display: grid;
  grid-template-columns: repeat(4, minmax(54px, 1fr));
  flex: 1;
  max-width: 390px;
  margin: 0;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: var(--surface-2);
}
.hud-stats > div {
  min-width: 0;
  padding: 9px 11px 8px;
  text-align: center;
}
.hud-stats > div + div { border-left: 1px solid var(--line); }
.hud-stats dt {
  overflow: hidden;
  color: var(--text-3);
  font-size: 9px;
  line-height: 1.2;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.hud-stats dd {
  margin: 4px 0 0;
  color: var(--text);
  font-size: 16px;
  font-weight: 750;
  line-height: 1.1;
  font-variant-numeric: tabular-nums;
}
.game-layout {
  --board-height: clamp(360px, calc(100dvh - 300px), 600px);
  --board-width: calc(var(--board-height) / 2 + 12px);
  display: grid;
  grid-template-columns: minmax(0, var(--board-width)) minmax(150px, 1fr);
  align-items: start;
  justify-content: center;
  gap: 16px;
}
.board-frame {
  position: relative;
  width: 100%;
  max-width: 312px;
  padding: 6px;
  overflow: hidden;
  border: 1px solid rgb(255 255 255 / 12%);
  border-radius: 17px;
  background: #0b4b48;
  box-shadow: var(--shadow-1), 0 12px 30px rgb(11 75 72 / 12%);
}
.game-board {
  display: block;
  width: 100%;
  max-width: 300px;
  height: auto;
  margin-inline: auto;
  aspect-ratio: 1 / 2;
  border-radius: 10px;
  image-rendering: pixelated;
  touch-action: manipulation;
}
.game-board:focus { outline: none; }
.game-board:focus-visible { outline: 3px solid var(--brand); outline-offset: 4px; }
.game-overlay {
  position: absolute; z-index: 2; inset: 6px; display: grid; place-items: center;
  padding: 16px; border-radius: 10px; text-align: center;
  background: color-mix(in srgb, var(--surface) 90%, transparent); backdrop-filter: blur(2px);
}
.overlay-card { width: 100%; max-width: 230px; }
.overlay-eyebrow {
  display: inline-flex; align-items: center; gap: 6px; margin: 0 0 12px;
  color: var(--brand-strong); font-size: 10px; font-weight: 750; letter-spacing: 0.12em;
}
.overlay-eyebrow > span { width: 7px; height: 7px; border-radius: 2px; background: var(--brand); }
.overlay-card h2 {
  margin: 0; font-size: clamp(18px, 4vw, 23px); line-height: 1.3;
  letter-spacing: -0.04em; text-wrap: balance;
}
.overlay-text {
  margin: 10px 0 18px; color: var(--text-2); font-size: 12px;
  line-height: 1.7; text-wrap: pretty;
}
.overlay-card small {
  display: block; margin-top: 12px; color: var(--text-3); font-size: 9px; line-height: 1.6;
}
.primary-button,
.secondary-button {
  min-height: 44px; border: 1px solid transparent; border-radius: 11px;
  font: inherit; font-weight: 700; cursor: pointer; -webkit-tap-highlight-color: transparent;
  transition: background 150ms ease, border-color 150ms ease, color 150ms ease, transform 150ms ease;
}
.primary-button {
  width: 100%; padding: 10px 16px; background: var(--brand); color: #fffefa;
  box-shadow: 0 3px 0 color-mix(in srgb, var(--brand-strong) 75%, #7b3d10); font-size: 13px;
}
.primary-button:hover { background: var(--brand-strong); }
.primary-button:active { transform: translateY(2px); box-shadow: none; }
.secondary-button {
  width: 100%; padding: 9px 12px; border-color: var(--line);
  background: var(--surface); color: var(--text-2); font-size: 12px;
}
.secondary-button:hover:not(:disabled) {
  border-color: color-mix(in srgb, var(--brand) 50%, var(--line));
  background: var(--brand-weak); color: var(--brand-strong);
}
.secondary-button:disabled { opacity: 0.45; cursor: not-allowed; }
.primary-button:focus-visible,
.secondary-button:focus-visible,
.touch-controls button:focus-visible { outline: 3px solid var(--brand); outline-offset: 3px; }
.game-side { display: flex; flex-direction: column; gap: 12px; min-width: 0; }
.next-panel,
.play-guide {
  padding: 14px; border: 1px solid var(--line); border-radius: 15px; background: var(--surface-2);
}
.side-heading { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }
.side-heading h2,
.play-guide h2 { margin: 0; color: var(--text-2); font-size: 11px; font-weight: 700; }
.side-heading > span { color: var(--text-3); font-size: 8px; letter-spacing: 0.12em; }
.next-preview {
  display: grid; grid-template-columns: repeat(4, 1fr); gap: 3px;
  width: 96px; max-width: 100%; margin: 13px auto 2px; padding: 8px;
  border-radius: 10px; background: #0b4b48;
}
.preview-cell { aspect-ratio: 1; border-radius: 3px; background: rgb(255 255 255 / 5%); }
.preview-cell.filled {
  background: var(--piece-color);
  box-shadow: inset 0 2px 0 rgb(255 255 255 / 24%), inset 0 -2px 0 rgb(11 75 72 / 16%);
}
.play-guide dl { display: grid; gap: 8px; margin: 13px 0 0; }
.play-guide dl > div { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.play-guide dt { color: var(--text-3); font-size: 10px; }
.play-guide dd { display: flex; gap: 3px; margin: 0; }
.play-guide kbd {
  display: grid; min-width: 22px; min-height: 22px; place-items: center; padding: 2px 5px;
  border: 1px solid var(--line); border-bottom-width: 2px; border-radius: 5px;
  background: var(--surface); color: var(--text-2); font: 9px var(--font);
}
.side-actions { display: grid; gap: 8px; }
.touch-controls {
  display: grid; grid-template-columns: repeat(5, minmax(44px, 1fr));
  gap: 8px; max-width: 520px; margin: 16px auto 0;
}
.touch-controls button {
  display: flex; min-width: 0; min-height: 52px; align-items: center; justify-content: center;
  gap: 6px; padding: 7px 5px; border: 1px solid var(--line); border-radius: 12px;
  background: var(--surface); color: var(--text-2); font: 700 11px var(--font);
  cursor: pointer; touch-action: manipulation; user-select: none; -webkit-tap-highlight-color: transparent;
  transition: background 150ms ease, border-color 150ms ease, color 150ms ease, transform 150ms ease;
}
.touch-controls button:hover:not(:disabled) {
  border-color: color-mix(in srgb, var(--brand) 45%, var(--line));
  background: var(--brand-weak);
  color: var(--brand-strong);
}
.touch-controls button:active:not(:disabled) { transform: translateY(1px); }
.touch-controls button:disabled { opacity: 0.45; cursor: not-allowed; }
.control-glyph { color: var(--brand-strong); font-size: 18px; font-weight: 500; line-height: 1; }
@media (max-width: 560px) {
  .game-hud { display: block; margin-bottom: 12px; }
  .hud-title { justify-content: space-between; }
  .hud-title > div { margin-right: auto; }
  .game-mark { width: 38px; height: 38px; flex-basis: 38px; border-radius: 11px; }
  .game-mark i { width: 8px; height: 8px; }
  .game-mark i:nth-child(1) { top: 8px; left: 8px; }
  .game-mark i:nth-child(2) { top: 8px; left: 17px; }
  .game-mark i:nth-child(3) { top: 17px; left: 17px; }
  .game-mark i:nth-child(4) { top: 17px; left: 8px; }
  .phase-label { padding: 5px 8px; border: 1px solid var(--line); border-radius: 99px; background: var(--surface-2); }
  .hud-stats { max-width: none; margin-top: 10px; }
  .hud-stats > div { padding: 7px 6px; }
  .hud-stats dd { font-size: 15px; }
  .game-layout {
    --board-height: clamp(300px, calc(100dvh - 385px), 540px);
    grid-template-columns: minmax(0, min(var(--board-width), calc(100% - 102px))) minmax(92px, 1fr);
    gap: 10px;
  }
  .board-frame { max-width: none; border-radius: 14px; }
  .game-side { gap: 9px; }
  .next-panel { padding: 11px 9px; border-radius: 12px; }
  .side-heading > span { display: none; }
  .next-preview { width: 84px; gap: 2px; padding: 6px; }
  .play-guide { display: none; }
  .secondary-button { padding-inline: 6px; font-size: 11px; }
  .game-overlay { padding: 11px; }
  .overlay-eyebrow { margin-bottom: 9px; font-size: 9px; }
  .overlay-text { margin: 8px 0 14px; font-size: 11px; }
  .overlay-card small { margin-top: 10px; font-size: 8px; }
  .touch-controls { gap: 6px; margin-top: 12px; }
  .touch-controls button { min-height: 50px; flex-direction: column; gap: 4px; border-radius: 10px; font-size: 10px; }
}
@media (max-width: 350px) {
  .hud-stats dt { font-size: 8px; }
  .next-panel { padding-inline: 6px; }
  .next-preview { width: 70px; }
  .touch-controls button { padding-inline: 2px; }
}
@media (prefers-reduced-motion: reduce) {
  .primary-button,
  .secondary-button,
  .touch-controls button { transition: none; }
}
</style>
