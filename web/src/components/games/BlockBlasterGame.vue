<script setup>
import { computed, nextTick, onMounted, onUnmounted, reactive, ref } from 'vue'

const WIDTH = 360
const HEIGHT = 520
const STORAGE_KEY = 'fi-game-blaster-best'
const LIMITS = { bullets: 24, enemies: 42, particles: 160, stars: 58 }
const ENEMY_TYPES = [
  { size: 22, points: 10, fill: '#f4d58d', edge: '#c99b48', light: '#fff0bd', core: '#8e6634' },
  { size: 28, points: 20, fill: '#ef8b23', edge: '#b85d1d', light: '#ffc171', core: '#76431f' },
  { size: 34, points: 30, fill: '#79a99a', edge: '#47786d', light: '#b4d2b9', core: '#28564f' },
]

const rootRef = ref(null)
const canvasRef = ref(null)
const primaryButton = ref(null)
const phase = ref('ready')
const score = ref(0)
const best = ref(readBest())
const lives = ref(3)
const wave = ref(1)
const destroyed = ref(0)

const keyboardHeld = reactive({ left: false, right: false, fire: false })
const pointerHeld = reactive({ left: false, right: false, fire: false })
const pointerBindings = new Map()
const bullets = []
const enemies = []
const particles = []
const stars = []
const player = { x: WIDTH / 2, y: HEIGHT - 43, w: 32, h: 34, invincible: 0 }
const palette = { brand: '#ef8b23', brandStrong: '#c96716', font: 'system-ui, sans-serif' }

let context = null
let skyGradient = null
let hazeGradient = null
let lowerGlow = null
let animationFrame = 0
let lastTime = 0
let elapsed = 0
let skyTime = 0
let waveElapsed = 0
let waveDestroyed = 0
let spawnTimer = 0.45
let fireCooldown = 0
let screenFlash = 0
let screenShake = 0
let waveBanner = 0
let waveBannerTimer = 0
let reducedMotion = false
let motionQuery = null
let themeObserver = null

const overlayTitle = {
  ready: '准备起飞',
  paused: '休息一下',
  over: '本局结束',
}
const overlayDescription = computed(() => ({
  ready: '左右移动，击落方块。别让它们越过底线。',
  paused: '进度已保留，准备好再继续这局。',
  over: `击破 ${destroyed.value} 个方块。再试一次，刷新你的最佳。`,
}))
const primaryLabel = {
  ready: '开始游戏',
  paused: '继续游戏',
  over: '再来一局',
}

function readBest() {
  try {
    const value = Number(window.localStorage.getItem(STORAGE_KEY))
    return Number.isFinite(value) && value > 0 ? Math.floor(value) : 0
  } catch {
    return 0
  }
}

function saveBest() {
  try {
    window.localStorage.setItem(STORAGE_KEY, String(best.value))
  } catch {
    return
  }
}

function random(min, max) {
  return min + Math.random() * (max - min)
}

function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value))
}

function makeStars() {
  stars.length = 0
  for (let index = 0; index < LIMITS.stars; index += 1) {
    stars.push({
      x: random(9, WIDTH - 9),
      y: random(0, HEIGHT),
      size: Math.random() < 0.16 ? 2 : 1,
      alpha: random(0.24, 0.82),
      speed: random(2, 7),
      phase: random(0, Math.PI * 2),
    })
  }
}

function buildSky() {
  if (!context) return
  skyGradient = context.createLinearGradient(0, 0, 0, HEIGHT)
  skyGradient.addColorStop(0, '#082f30')
  skyGradient.addColorStop(0.56, '#0b4b48')
  skyGradient.addColorStop(1, '#103d39')
  hazeGradient = context.createRadialGradient(286, 105, 8, 286, 105, 230)
  hazeGradient.addColorStop(0, 'rgba(239, 222, 181, 0.09)')
  hazeGradient.addColorStop(0.5, 'rgba(239, 222, 181, 0.035)')
  hazeGradient.addColorStop(1, 'rgba(239, 222, 181, 0)')
  lowerGlow = context.createRadialGradient(WIDTH / 2, HEIGHT + 28, 10, WIDTH / 2, HEIGHT + 28, 210)
  lowerGlow.addColorStop(0, 'rgba(239, 139, 35, 0.13)')
  lowerGlow.addColorStop(1, 'rgba(239, 139, 35, 0)')
}

function syncPalette() {
  if (!canvasRef.value) return
  const styles = window.getComputedStyle(canvasRef.value)
  palette.brand = styles.getPropertyValue('--brand').trim() || '#ef8b23'
  palette.brandStrong = styles.getPropertyValue('--brand-strong').trim() || '#c96716'
  palette.font = styles.getPropertyValue('--font').trim() || 'system-ui, sans-serif'
}

function onMotionPreference(event) {
  reducedMotion = event.matches
}

function clearInput() {
  keyboardHeld.left = false
  keyboardHeld.right = false
  keyboardHeld.fire = false
  pointerHeld.left = false
  pointerHeld.right = false
  pointerHeld.fire = false
  pointerBindings.clear()
}

function resetGame() {
  score.value = 0
  lives.value = 3
  wave.value = 1
  destroyed.value = 0
  elapsed = 0
  waveElapsed = 0
  waveDestroyed = 0
  spawnTimer = 0.45
  fireCooldown = 0
  screenFlash = 0
  screenShake = 0
  waveBanner = 1
  waveBannerTimer = 1.8
  player.x = WIDTH / 2
  player.y = HEIGHT - 43
  player.invincible = 1.1
  bullets.length = 0
  enemies.length = 0
  particles.length = 0
  clearInput()
}

function focusCanvas() {
  canvasRef.value?.focus({ preventScroll: true })
}

function startGame() {
  resetGame()
  phase.value = 'running'
  lastTime = performance.now()
  nextTick(focusCanvas)
}

function pauseGame() {
  if (phase.value !== 'running') return
  phase.value = 'paused'
  clearInput()
  nextTick(() => primaryButton.value?.focus({ preventScroll: true }))
}

function resumeGame() {
  if (phase.value !== 'paused') return
  phase.value = 'running'
  lastTime = performance.now()
  nextTick(focusCanvas)
}

function togglePause() {
  if (phase.value === 'running') pauseGame()
  else if (phase.value === 'paused') resumeGame()
}

function finishGame() {
  if (phase.value === 'over') return
  phase.value = 'over'
  screenFlash = 0.1
  saveBest()
  clearInput()
  nextTick(() => primaryButton.value?.focus({ preventScroll: true }))
}

function primaryAction() {
  if (phase.value === 'paused') resumeGame()
  else startGame()
}

function onVisibilityChange() {
  if (document.hidden) pauseGame()
}

function onWindowBlur() {
  clearInput()
  pauseGame()
}

function isTextInput(target) {
  return target instanceof Element && Boolean(target.closest('input, textarea, select, [contenteditable="true"], [role="textbox"]'))
}

function keyName(event) {
  const key = event.key?.toLowerCase() || ''
  if (event.code === 'ArrowLeft' || key === 'arrowleft') return 'left'
  if (event.code === 'ArrowRight' || key === 'arrowright') return 'right'
  if (event.code === 'KeyA' || key === 'a') return 'left'
  if (event.code === 'KeyD' || key === 'd') return 'right'
  if (event.code === 'Space' || key === ' ') return 'fire'
  if (event.code === 'KeyP' || key === 'p') return 'pause'
  if (event.code === 'KeyR' || key === 'r') return 'restart'
  return ''
}

function onKeyDown(event) {
  if (event.ctrlKey || event.altKey || event.metaKey || event.shiftKey || event.isComposing || isTextInput(event.target)) return
  const name = keyName(event)
  if (!name) return
  const onButton = event.target instanceof Element && Boolean(event.target.closest('button'))
  if (onButton && name === 'fire') return
  event.preventDefault()

  if (name === 'pause') {
    if (!event.repeat) togglePause()
    return
  }
  if (name === 'restart') {
    if (!event.repeat) startGame()
    return
  }
  if (name === 'left' || name === 'right') {
    if (phase.value === 'running') keyboardHeld[name] = true
    return
  }
  if (name === 'fire') {
    if (phase.value === 'ready' || phase.value === 'over') {
      if (!event.repeat) startGame()
      keyboardHeld.fire = true
      shoot()
    } else if (phase.value === 'paused') {
      if (!event.repeat) resumeGame()
      keyboardHeld.fire = true
    } else {
      keyboardHeld.fire = true
      if (!event.repeat) shoot()
    }
  }
}

function onKeyUp(event) {
  const name = keyName(event)
  if (name === 'left' || name === 'right' || name === 'fire') keyboardHeld[name] = false
}

function pressControl(control, event) {
  if (phase.value !== 'running') return
  if (event.pointerType === 'mouse' && event.button !== 0) return
  pointerBindings.set(event.pointerId, control)
  pointerHeld[control] = true
  if (control === 'fire') shoot()
  focusCanvas()
}

function releaseControl(control, event) {
  if (pointerBindings.get(event.pointerId) === control) pointerBindings.delete(event.pointerId)
  pointerHeld[control] = Array.from(pointerBindings.values()).includes(control)
}

function releaseAllPointers() {
  pointerBindings.clear()
  pointerHeld.left = false
  pointerHeld.right = false
  pointerHeld.fire = false
}

function shoot() {
  if (phase.value !== 'running' || fireCooldown > 0 || bullets.length >= LIMITS.bullets) return
  const y = player.y - player.h / 2 - 7
  bullets.push({ x: player.x, y, previousY: y, w: 4, h: 12, speed: 580 })
  fireCooldown = 0.165
}

function spawnGroup() {
  const count = Math.min(2 + Math.floor((wave.value - 1) / 3), 4, LIMITS.enemies - enemies.length)
  if (count <= 0) return
  const group = []
  for (let index = 0; index < count; index += 1) {
    const roll = Math.random()
    const type = roll < 0.5 ? 0 : roll < 0.84 ? 1 : 2
    const definition = ENEMY_TYPES[type]
    group.push({ type, size: definition.size })
  }
  const totalWidth = group.reduce((sum, enemy) => sum + enemy.size, 0) + (count - 1) * 8
  const startX = random(10, Math.max(10, WIDTH - totalWidth - 10))
  let x = startX
  const fallSpeed = Math.min(138, 43 + wave.value * 6 + elapsed * 0.28 + random(0, 12))
  for (const enemy of group) {
    enemies.push({
      x: x + enemy.size / 2,
      y: -enemy.size / 2 - random(0, 10),
      w: enemy.size,
      h: enemy.size,
      type: enemy.type,
      vy: fallSpeed * random(0.92, 1.08),
      vx: random(-8, 8),
      wobble: random(3, 9),
      wobbleSpeed: random(1.1, 2),
      seed: random(0, Math.PI * 2),
    })
    x += enemy.size + 8
  }
}

function burst(x, y, colors, amount = 14) {
  const available = LIMITS.particles - particles.length
  const count = Math.min(amount, available)
  for (let index = 0; index < count; index += 1) {
    const angle = random(0, Math.PI * 2)
    const speed = random(28, 112)
    const life = random(0.32, 0.68)
    particles.push({
      x,
      y,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed,
      size: Math.random() < 0.45 ? 3 : 2,
      life,
      maxLife: life,
      color: colors[Math.floor(Math.random() * colors.length)],
    })
  }
}

function addScore(points) {
  score.value += points
  if (score.value > best.value) {
    best.value = score.value
    saveBest()
  }
}

function advanceWave() {
  wave.value += 1
  waveElapsed = 0
  waveDestroyed = 0
  waveBanner = wave.value
  waveBannerTimer = 1.8
  spawnTimer = Math.min(spawnTimer, 0.3)
}

function destroyEnemy(index) {
  const [enemy] = enemies.splice(index, 1)
  if (!enemy) return
  const definition = ENEMY_TYPES[enemy.type]
  addScore(definition.points)
  destroyed.value += 1
  waveDestroyed += 1
  burst(enemy.x, enemy.y, [definition.fill, definition.light, definition.edge], reducedMotion ? 6 : 15)
  if (waveDestroyed >= 12) advanceWave()
}

function loseLife() {
  if (phase.value !== 'running' || player.invincible > 0) return
  lives.value = Math.max(0, lives.value - 1)
  player.invincible = 1.1
  screenFlash = 0.24
  screenShake = reducedMotion ? 0 : 0.28
  burst(player.x, player.y, ['#ef8b23', '#ffd58a', '#fff1c7'], reducedMotion ? 7 : 20)
  if (lives.value === 0) finishGame()
}

function overlaps(a, b, shrink = 0) {
  return Math.abs(a.x - b.x) < (a.w + b.w) / 2 - shrink
    && Math.abs(a.y - b.y) < (a.h + b.h) / 2 - shrink
}

function updateParticles(dt) {
  for (let index = particles.length - 1; index >= 0; index -= 1) {
    const particle = particles[index]
    particle.life -= dt
    if (particle.life <= 0 || particle.x < -24 || particle.x > WIDTH + 24 || particle.y < -24 || particle.y > HEIGHT + 24) {
      particles.splice(index, 1)
      continue
    }
    particle.x += particle.vx * dt
    particle.y += particle.vy * dt
    particle.vy += 34 * dt
    particle.vx *= Math.max(0, 1 - dt * 1.8)
  }
}

function update(dt) {
  elapsed += dt
  waveElapsed += dt
  fireCooldown = Math.max(0, fireCooldown - dt)
  player.invincible = Math.max(0, player.invincible - dt)
  screenFlash = Math.max(0, screenFlash - dt)
  screenShake = Math.max(0, screenShake - dt)
  waveBannerTimer = Math.max(0, waveBannerTimer - dt)

  const direction = Number(keyboardHeld.right || pointerHeld.right) - Number(keyboardHeld.left || pointerHeld.left)
  player.x = clamp(player.x + direction * 252 * dt, player.w / 2 + 7, WIDTH - player.w / 2 - 7)
  if (keyboardHeld.fire || pointerHeld.fire) shoot()

  spawnTimer -= dt
  if (spawnTimer <= 0) {
    spawnGroup()
    spawnTimer = Math.max(0.32, 1.05 - wave.value * 0.065 - elapsed * 0.004)
  }
  if (waveElapsed >= 20) advanceWave()

  for (let index = bullets.length - 1; index >= 0; index -= 1) {
    const bullet = bullets[index]
    bullet.previousY = bullet.y
    bullet.y -= bullet.speed * dt
    let consumed = false
    for (let enemyIndex = enemies.length - 1; enemyIndex >= 0; enemyIndex -= 1) {
      const enemy = enemies[enemyIndex]
      const left = enemy.x - enemy.w / 2 - bullet.w / 2
      const right = enemy.x + enemy.w / 2 + bullet.w / 2
      const top = enemy.y - enemy.h / 2 - bullet.h / 2
      const bottom = enemy.y + enemy.h / 2 + bullet.h / 2
      if (bullet.x >= left && bullet.x <= right && bullet.previousY >= top && bullet.y <= bottom) {
        destroyEnemy(enemyIndex)
        consumed = true
        break
      }
    }
    if (consumed || bullet.y + bullet.h / 2 < 0) bullets.splice(index, 1)
  }

  const playerBox = { x: player.x, y: player.y + 1, w: player.w * 0.76, h: player.h * 0.78 }
  for (let index = enemies.length - 1; index >= 0; index -= 1) {
    const enemy = enemies[index]
    enemy.y += enemy.vy * dt
    enemy.x += (enemy.vx + Math.sin(elapsed * enemy.wobbleSpeed + enemy.seed) * enemy.wobble) * dt
    const margin = enemy.w / 2 + 5
    if (enemy.x < margin) {
      enemy.x = margin
      enemy.vx = Math.abs(enemy.vx)
    } else if (enemy.x > WIDTH - margin) {
      enemy.x = WIDTH - margin
      enemy.vx = -Math.abs(enemy.vx)
    }
    if (enemy.y - enemy.h / 2 > HEIGHT + 4) {
      enemies.splice(index, 1)
      if (player.invincible <= 0) loseLife()
    } else if (player.invincible <= 0 && overlaps(playerBox, enemy, 2)) {
      enemies.splice(index, 1)
      const definition = ENEMY_TYPES[enemy.type]
      burst(enemy.x, enemy.y, [definition.fill, definition.light, '#ef8b23'])
      loseLife()
    }
    if (phase.value === 'over') break
  }

  updateParticles(dt)
}

function drawBackground() {
  context.fillStyle = skyGradient || '#0b4b48'
  context.fillRect(0, 0, WIDTH, HEIGHT)
  context.fillStyle = hazeGradient || 'transparent'
  context.fillRect(0, 0, WIDTH, HEIGHT)
  context.fillStyle = lowerGlow || 'transparent'
  context.fillRect(0, 0, WIDTH, HEIGHT)

  for (const star of stars) {
    const y = (star.y + skyTime * star.speed) % HEIGHT
    const shimmer = reducedMotion ? 1 : 0.82 + Math.sin(skyTime * 1.4 + star.phase) * 0.18
    context.globalAlpha = star.alpha * shimmer
    context.fillStyle = '#fff3d5'
    context.fillRect(Math.round(star.x), Math.round(y), star.size, star.size)
    if (star.size === 2 && star.alpha > 0.65) {
      context.globalAlpha *= 0.45
      context.fillRect(Math.round(star.x) - 2, Math.round(y), 6, 1)
      context.fillRect(Math.round(star.x), Math.round(y) - 2, 1, 6)
    }
  }
  context.globalAlpha = 1

  context.fillStyle = 'rgba(255, 243, 213, 0.13)'
  context.fillRect(16, HEIGHT - 15, WIDTH - 32, 1)
  context.fillRect(16, HEIGHT - 19, 1, 7)
  context.fillRect(WIDTH - 17, HEIGHT - 19, 1, 7)
}

function drawAttractBlocks() {
  const layout = [
    { x: 74, y: 104, type: 0 },
    { x: 126, y: 92, type: 1 },
    { x: 180, y: 111, type: 0 },
    { x: 234, y: 94, type: 2 },
    { x: 286, y: 108, type: 0 },
  ]
  for (const block of layout) {
    drawEnemy({ ...block, w: ENEMY_TYPES[block.type].size, h: ENEMY_TYPES[block.type].size }, 0.58)
  }
}

function drawEnemy(enemy, alpha = 1) {
  const definition = ENEMY_TYPES[enemy.type]
  const x = Math.round(enemy.x - enemy.w / 2)
  const y = Math.round(enemy.y - enemy.h / 2)
  const size = enemy.w
  context.globalAlpha = alpha
  context.fillStyle = definition.edge
  context.fillRect(x, y, size, size)
  context.fillStyle = definition.fill
  context.fillRect(x + 2, y + 2, size - 4, size - 4)
  context.fillStyle = definition.light
  context.fillRect(x + 4, y + 4, size - 8, 3)
  context.fillRect(x + 4, y + 4, 3, size - 8)
  context.fillStyle = definition.core
  const core = size >= 34 ? 7 : 5
  context.fillRect(x + Math.floor((size - core) / 2), y + Math.floor((size - core) / 2), core, core)
  context.fillStyle = definition.light
  context.fillRect(x + Math.floor((size - core) / 2), y + Math.floor((size - core) / 2), 2, 2)
  context.globalAlpha = 1
}

function drawPlayer() {
  if (phase.value === 'over' && lives.value === 0) return
  const x = Math.round(player.x)
  const y = Math.round(player.y)
  const blinking = player.invincible > 0 && Math.floor(player.invincible * 14) % 2 === 1
  context.globalAlpha = blinking ? 0.38 : 1

  const flame = reducedMotion ? 8 : 7 + Math.round(Math.sin(skyTime * 18) * 2)
  context.fillStyle = '#d96c20'
  context.fillRect(x - 4, y + 13, 8, flame)
  context.fillStyle = '#ffd272'
  context.fillRect(x - 2, y + 13, 4, Math.max(3, flame - 3))

  context.fillStyle = '#083b39'
  context.fillRect(x - 17, y + 1, 34, 13)
  context.fillRect(x - 14, y + 11, 28, 6)
  context.fillStyle = palette.brand
  context.fillRect(x - 16, y + 2, 10, 10)
  context.fillRect(x + 6, y + 2, 10, 10)
  context.fillRect(x - 12, y + 11, 7, 5)
  context.fillRect(x + 5, y + 11, 7, 5)
  context.fillStyle = '#ffd18a'
  context.fillRect(x - 14, y + 3, 5, 3)
  context.fillRect(x + 9, y + 3, 5, 3)
  context.fillStyle = '#fff0c9'
  context.fillRect(x - 5, y - 14, 10, 27)
  context.fillRect(x - 3, y - 18, 6, 6)
  context.fillStyle = palette.brand
  context.fillRect(x - 7, y + 7, 4, 9)
  context.fillRect(x + 3, y + 7, 4, 9)
  context.fillStyle = '#0b4b48'
  context.fillRect(x - 3, y - 8, 6, 8)
  context.fillStyle = '#9fc9b7'
  context.fillRect(x - 2, y - 7, 3, 3)
  context.globalAlpha = 1

  if (player.invincible > 0) {
    context.strokeStyle = 'rgba(255, 224, 153, 0.72)'
    context.lineWidth = 1
    context.strokeRect(x - 21.5, y - 22.5, 43, 47)
    context.fillStyle = '#ffe0a0'
    context.fillRect(x - 22, y - 3, 3, 3)
    context.fillRect(x + 19, y - 3, 3, 3)
  }
}

function drawBullets() {
  for (const bullet of bullets) {
    const x = Math.round(bullet.x)
    const y = Math.round(bullet.y)
    context.fillStyle = 'rgba(255, 190, 77, 0.22)'
    context.fillRect(x - 3, y - 3, 6, 16)
    context.fillStyle = '#ffd272'
    context.fillRect(x - 2, y - 6, 4, 12)
    context.fillStyle = '#fff5d9'
    context.fillRect(x - 1, y - 6, 2, 8)
  }
}

function drawParticles() {
  for (const particle of particles) {
    context.globalAlpha = Math.max(0, particle.life / particle.maxLife)
    context.fillStyle = particle.color
    context.fillRect(Math.round(particle.x), Math.round(particle.y), particle.size, particle.size)
  }
  context.globalAlpha = 1
}

function drawWaveBanner() {
  if (waveBannerTimer <= 0 || phase.value === 'ready') return
  const alpha = Math.min(1, (1.8 - waveBannerTimer) * 4, waveBannerTimer * 2)
  context.globalAlpha = alpha
  context.fillStyle = 'rgba(6, 39, 38, 0.82)'
  context.fillRect(WIDTH / 2 - 47, 35, 94, 30)
  context.strokeStyle = palette.brand
  context.strokeRect(WIDTH / 2 - 47.5, 35.5, 95, 29)
  context.fillStyle = '#fff0c9'
  context.font = `600 13px ${palette.font}`
  context.textAlign = 'center'
  context.textBaseline = 'middle'
  context.fillText(`第 ${waveBanner} 波`, WIDTH / 2, 50)
  context.textAlign = 'start'
  context.textBaseline = 'alphabetic'
  context.globalAlpha = 1
}

function draw() {
  if (!context) return
  context.setTransform(1, 0, 0, 1, 0, 0)
  context.globalAlpha = 1
  context.imageSmoothingEnabled = false
  drawBackground()
  context.save()
  if (screenShake > 0 && !reducedMotion) {
    context.translate(Math.round(random(-2, 2)), Math.round(random(-2, 2)))
  }
  if (phase.value === 'ready') drawAttractBlocks()
  else for (const enemy of enemies) drawEnemy(enemy)
  drawBullets()
  drawParticles()
  drawPlayer()
  context.restore()
  drawWaveBanner()
  if (screenFlash > 0) {
    context.fillStyle = `rgba(239, 139, 35, ${screenFlash * 0.16})`
    context.fillRect(0, 0, WIDTH, HEIGHT)
  }
}

function frame(time) {
  const dt = clamp((time - lastTime) / 1000, 0, 0.033)
  lastTime = time
  if (phase.value === 'running') {
    update(dt)
    skyTime += dt
  } else {
    skyTime += dt * (reducedMotion ? 0 : 0.3)
    screenFlash = Math.max(0, screenFlash - dt * 1.8)
    screenShake = Math.max(0, screenShake - dt * 2)
    waveBannerTimer = Math.max(0, waveBannerTimer - dt)
  }
  draw()
  animationFrame = window.requestAnimationFrame(frame)
}

onMounted(() => {
  context = canvasRef.value?.getContext('2d') || null
  makeStars()
  buildSky()
  syncPalette()
  motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)')
  reducedMotion = motionQuery.matches
  if (motionQuery.addEventListener) motionQuery.addEventListener('change', onMotionPreference)
  else motionQuery.addListener(onMotionPreference)
  themeObserver = new MutationObserver(syncPalette)
  themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'style'] })
  window.addEventListener('keydown', onKeyDown)
  window.addEventListener('keyup', onKeyUp)
  window.addEventListener('blur', onWindowBlur)
  window.addEventListener('pointerup', releaseAllPointers)
  window.addEventListener('pointercancel', releaseAllPointers)
  document.addEventListener('visibilitychange', onVisibilityChange)
  lastTime = performance.now()
  animationFrame = window.requestAnimationFrame(frame)
})

onUnmounted(() => {
  window.cancelAnimationFrame(animationFrame)
  window.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('keyup', onKeyUp)
  window.removeEventListener('blur', onWindowBlur)
  window.removeEventListener('pointerup', releaseAllPointers)
  window.removeEventListener('pointercancel', releaseAllPointers)
  document.removeEventListener('visibilitychange', onVisibilityChange)
  themeObserver?.disconnect()
  if (motionQuery?.removeEventListener) motionQuery.removeEventListener('change', onMotionPreference)
  else motionQuery?.removeListener(onMotionPreference)
  clearInput()
  bullets.length = 0
  enemies.length = 0
  particles.length = 0
  stars.length = 0
})
</script>

<template>
  <section
    ref="rootRef"
    class="arcade-game"
    data-game="blaster"
    :data-state="phase"
    :data-score="score"
    :data-best="best"
    :data-lives="lives"
    aria-label="飞机打方块小游戏"
  >
    <header class="game-hud">
      <div class="game-heading">
        <div>
          <span class="game-eyebrow">工作台小憩</span>
          <h2>飞机打方块</h2>
        </div>
        <span class="wave-badge">第 {{ wave }} 波</span>
      </div>
      <div class="scoreboard">
        <div class="stat">
          <span class="stat-label">得分</span>
          <span class="stat-value">{{ String(score).padStart(4, '0') }}</span>
        </div>
        <div class="stat">
          <span class="stat-label">最佳</span>
          <span class="stat-value">{{ String(best).padStart(4, '0') }}</span>
        </div>
        <div class="stat">
          <span class="stat-label">生命</span>
          <span class="life-group" role="img" :aria-label="`剩余 ${lives} 条生命`">
            <span
              v-for="index in 3"
              :key="index"
              class="life-shield"
              :class="{ 'is-lost': index > lives }"
              aria-hidden="true"
            />
          </span>
        </div>
      </div>
    </header>

    <div class="game-stage">
      <canvas
        ref="canvasRef"
        :tabindex="phase === 'running' ? 0 : -1"
        role="application"
        aria-label="飞机打方块游戏。左右方向键或 A、D 移动，空格发射，P 暂停，R 重新开始。"
        aria-keyshortcuts="ArrowLeft ArrowRight A D Space P R"
        width="360"
        height="520"
      >
        你的浏览器暂不支持 Canvas，请使用新版浏览器体验飞机打方块。
      </canvas>
      <div v-if="phase !== 'running'" class="game-overlay" aria-live="polite" aria-atomic="true">
        <div class="overlay-panel" :data-tone="phase">
          <span class="overlay-kicker">{{ phase === 'over' ? '稍作停顿，再来一次' : '一刻钟的轻盈时光' }}</span>
          <h3>{{ overlayTitle[phase] }}</h3>
          <p class="overlay-description">{{ overlayDescription[phase] }}</p>
          <p v-if="phase === 'over'" class="overlay-result">
            本局得分 <strong>{{ score }}</strong>
            <span aria-hidden="true">·</span>
            最佳 <strong>{{ best }}</strong>
          </p>
          <button ref="primaryButton" class="primary-button" type="button" @click="primaryAction">
            {{ primaryLabel[phase] }}
          </button>
          <p class="overlay-hint">
            <kbd>←</kbd><kbd>→</kbd> 移动
            <span aria-hidden="true">·</span>
            <kbd>Space</kbd> 发射
          </p>
        </div>
      </div>
    </div>

    <div class="game-toolbar">
      <button
        class="tool-button"
        type="button"
        :disabled="phase === 'ready' || phase === 'over'"
        @click="togglePause"
      >
        <span v-if="phase === 'paused'" class="play-symbol" aria-hidden="true" />
        <span v-else class="pause-symbol" aria-hidden="true" />
        {{ phase === 'paused' ? '继续游戏' : '暂停游戏' }}
      </button>
      <button class="tool-button" type="button" @click="startGame">
        <span class="restart-symbol" aria-hidden="true" />
        重新开始
      </button>
    </div>

    <div class="touch-controls" aria-label="触屏操作">
      <button
        class="touch-button"
        type="button"
        data-control="left"
        aria-label="左移"
        :aria-pressed="pointerHeld.left"
        :class="{ 'is-held': pointerHeld.left }"
        :disabled="phase !== 'running'"
        @pointerdown.prevent.stop="pressControl('left', $event)"
        @pointerup="releaseControl('left', $event)"
        @pointercancel="releaseControl('left', $event)"
        @pointerleave="releaseControl('left', $event)"
      >
        <span class="move-symbol move-left" aria-hidden="true" />
        左移
      </button>
      <button
        class="touch-button"
        type="button"
        data-control="right"
        aria-label="右移"
        :aria-pressed="pointerHeld.right"
        :class="{ 'is-held': pointerHeld.right }"
        :disabled="phase !== 'running'"
        @pointerdown.prevent.stop="pressControl('right', $event)"
        @pointerup="releaseControl('right', $event)"
        @pointercancel="releaseControl('right', $event)"
        @pointerleave="releaseControl('right', $event)"
      >
        <span class="move-symbol move-right" aria-hidden="true" />
        右移
      </button>
      <button
        class="touch-button touch-fire"
        type="button"
        data-control="fire"
        aria-label="发射"
        :aria-pressed="pointerHeld.fire"
        :class="{ 'is-held': pointerHeld.fire }"
        :disabled="phase !== 'running'"
        @pointerdown.prevent.stop="pressControl('fire', $event)"
        @pointerup="releaseControl('fire', $event)"
        @pointercancel="releaseControl('fire', $event)"
        @pointerleave="releaseControl('fire', $event)"
      >
        <span class="fire-symbol" aria-hidden="true" />
        发射
      </button>
    </div>

    <p class="game-help">
      <span>← → / A D 移动</span>
      <span aria-hidden="true">·</span>
      <span>Space 发射</span>
      <span aria-hidden="true">·</span>
      <span>P 暂停</span>
      <span aria-hidden="true">·</span>
      <span>R 重开</span>
    </p>
  </section>
</template>

<style scoped>
.arcade-game {
  width: min(100%, 408px);
  margin-inline: auto;
  padding: 18px;
  color: var(--text);
  font-family: var(--font);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 24px;
  box-shadow: var(--shadow-1);
  container-type: inline-size;
}
.game-hud { display: grid; gap: 14px; margin-bottom: 14px; }
.game-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.game-eyebrow {
  display: flex; align-items: center; gap: 6px; margin-bottom: 3px;
  color: var(--text-3); font-size: 10px; font-weight: 650; letter-spacing: 0.13em;
}
.game-eyebrow::before {
  width: 5px; height: 5px; content: ""; background: var(--brand); border-radius: 1px;
}
.game-heading h2 {
  margin: 0; color: var(--text); font-size: 18px; font-weight: 720;
  letter-spacing: -0.025em; line-height: 1.3;
}
.wave-badge {
  display: inline-flex; flex: 0 0 auto; align-items: center; min-height: 28px; padding: 0 11px;
  color: var(--brand-strong); font-size: 12px; font-weight: 680; font-variant-numeric: tabular-nums;
  background: var(--brand-weak); border: 1px solid color-mix(in srgb, var(--brand) 20%, transparent);
  border-radius: 999px;
}
.scoreboard {
  display: grid;
  grid-template-columns: 1fr 1fr 1.15fr;
  padding: 10px 3px;
  background: var(--surface-2);
  border: 1px solid color-mix(in srgb, var(--line) 72%, transparent);
  border-radius: 14px;
}
.stat { display: flex; min-width: 0; flex-direction: column; align-items: center; gap: 3px; }
.stat + .stat { border-left: 1px solid var(--line); }
.stat-label { color: var(--text-3); font-size: 10px; line-height: 1.3; }
.stat-value {
  color: var(--text); font-size: 18px; font-weight: 700;
  font-variant-numeric: tabular-nums; letter-spacing: 0.025em; line-height: 1.25;
}
.life-group {
  display: inline-flex; min-height: 23px; align-items: center; justify-content: center; gap: 7px;
}
.life-shield {
  position: relative;
  width: 12px;
  height: 14px;
  background: var(--ok);
  clip-path: polygon(50% 0, 100% 17%, 91% 70%, 50% 100%, 9% 70%, 0 17%);
}
.life-shield::after {
  position: absolute; top: 3px; left: 4px; width: 4px; height: 5px; content: "";
  background: var(--brand-weak);
  clip-path: polygon(50% 0, 100% 20%, 80% 80%, 50% 100%, 20% 80%, 0 20%);
}
.life-shield.is-lost { background: var(--line); }
.life-shield.is-lost::after { background: var(--surface-2); }

.game-stage {
  position: relative; isolation: isolate; width: 100%; max-width: 360px; margin-inline: auto;
  overflow: hidden; background: #0b4b48;
  border: 1px solid color-mix(in srgb, var(--brand) 24%, var(--line)); border-radius: 17px;
  box-shadow: inset 0 0 0 1px rgba(255, 246, 223, 0.05);
}
.game-stage canvas {
  display: block; width: 100%; max-width: 360px; height: auto; aspect-ratio: 9 / 13;
  image-rendering: pixelated; touch-action: none;
}
.game-stage canvas:focus-visible { outline: 2px solid var(--brand); outline-offset: -3px; }
.game-overlay {
  position: absolute; z-index: 2; inset: 0; display: grid; place-items: center; padding: 26px;
  text-align: center; background: color-mix(in srgb, var(--surface) 87%, transparent);
  backdrop-filter: blur(3px);
}
.overlay-panel {
  display: flex;
  width: 100%;
  max-width: 274px;
  flex-direction: column;
  align-items: center;
}
.overlay-kicker {
  display: inline-flex; align-items: center; gap: 8px; color: var(--brand-strong);
  font-size: 10px; font-weight: 680; letter-spacing: 0.1em;
}
.overlay-kicker::before,
.overlay-kicker::after {
  width: 15px; height: 1px; content: "";
  background: color-mix(in srgb, var(--brand) 48%, transparent);
}
.overlay-panel[data-tone="over"] .overlay-kicker { color: var(--warn); }
.overlay-panel h3 {
  margin: 13px 0 9px; color: var(--text); font-size: clamp(24px, 7cqw, 29px);
  font-weight: 740; letter-spacing: -0.04em; line-height: 1.2;
}
.overlay-description {
  max-width: 250px; margin: 0; color: var(--text-2); font-size: 13px;
  line-height: 1.85; text-wrap: balance;
}
.overlay-result {
  display: flex; align-items: center; justify-content: center; gap: 7px; margin: 14px 0 0;
  color: var(--text-2); font-size: 12px; font-variant-numeric: tabular-nums;
}
.overlay-result strong { color: var(--text); font-size: 14px; }
.overlay-result span { color: var(--text-3); }
.primary-button {
  min-width: 148px;
  min-height: 44px;
  margin-top: 22px;
  padding: 0 24px;
  color: #2b2118;
  font: inherit;
  font-size: 14px;
  font-weight: 720;
  background: var(--brand);
  border: 1px solid color-mix(in srgb, var(--brand-strong) 24%, var(--brand));
  border-radius: 999px;
  box-shadow: var(--shadow-1);
  transition: transform 160ms ease-out, background-color 160ms ease-out;
}
.primary-button:active { transform: scale(0.97); }
.overlay-hint {
  display: flex; align-items: center; justify-content: center; gap: 4px; margin: 17px 0 0;
  color: var(--text-3); font-size: 10px;
}
.overlay-hint span { margin-inline: 3px; }
kbd {
  min-width: 19px; padding: 2px 4px; color: var(--text-2); font: inherit; font-size: 9px;
  line-height: 1.2; background: var(--surface-2); border: 1px solid var(--line);
  border-radius: 4px; box-shadow: 0 1px 0 var(--line);
}

.game-toolbar {
  display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-top: 12px;
}
.tool-button {
  display: inline-flex; min-height: 36px; align-items: center; justify-content: center; gap: 7px;
  padding: 0 12px; color: var(--text-2); font: inherit; font-size: 12px; font-weight: 620;
  background: var(--surface); border: 1px solid var(--line); border-radius: 10px;
  transition: color 150ms ease-out, background-color 150ms ease-out, border-color 150ms ease-out;
}
.tool-button:disabled { cursor: default; opacity: 0.45; }
.pause-symbol {
  width: 10px; height: 12px; border-right: 3px solid currentColor; border-left: 3px solid currentColor;
}
.play-symbol {
  width: 0; height: 0; margin-inline: 1px; border-top: 6px solid transparent;
  border-bottom: 6px solid transparent; border-left: 9px solid currentColor;
}
.restart-symbol {
  position: relative; width: 13px; height: 13px; border: 1.5px solid currentColor;
  border-right-color: transparent; border-radius: 50%;
}
.restart-symbol::after {
  position: absolute; top: -2px; right: -1px; width: 0; height: 0; content: "";
  border-top: 3px solid transparent; border-bottom: 3px solid transparent;
  border-left: 4px solid currentColor; transform: rotate(28deg);
}
.touch-controls {
  display: grid;
  grid-template-columns: 1fr 1fr 1.3fr;
  gap: 8px;
  margin-top: 12px;
}
.touch-button {
  display: inline-flex;
  min-width: 0;
  min-height: 52px;
  align-items: center;
  justify-content: center;
  gap: 9px;
  padding: 0 10px;
  color: var(--text);
  font: inherit;
  font-size: 13px;
  font-weight: 680;
  background: var(--surface-2);
  border: 1px solid var(--line);
  border-radius: 14px;
  user-select: none;
  touch-action: none;
  -webkit-tap-highlight-color: transparent;
  transition: transform 100ms ease-out, background-color 100ms ease-out, border-color 100ms ease-out;
}
.touch-button:disabled { cursor: default; opacity: 0.5; }
.touch-button.is-held:not(:disabled) {
  background: var(--brand-weak); border-color: var(--brand); transform: translateY(1px);
}
.touch-fire {
  color: var(--brand-strong); background: var(--brand-weak);
  border-color: color-mix(in srgb, var(--brand) 25%, var(--line));
}
.touch-fire.is-held:not(:disabled) {
  color: #2b2118; background: var(--brand); border-color: var(--brand-strong);
}
.move-symbol {
  width: 10px; height: 10px; border-top: 2px solid currentColor; border-left: 2px solid currentColor;
}
.move-left { transform: rotate(-45deg); }
.move-right { transform: rotate(135deg); }
.fire-symbol { position: relative; width: 13px; height: 16px; }
.fire-symbol::before {
  position: absolute; top: 0; left: 4px; width: 5px; height: 16px; content: "";
  background: currentColor; clip-path: polygon(50% 0, 100% 30%, 100% 100%, 0 100%, 0 30%);
}
.fire-symbol::after {
  position: absolute; right: 0; bottom: 0; width: 4px; height: 4px; content: ""; background: currentColor;
}
.game-help {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  margin: 13px 0 0;
  color: var(--text-3);
  font-size: 10px;
  line-height: 1.5;
  text-align: center;
}
.arcade-game button:focus-visible { outline: 2px solid var(--brand-strong); outline-offset: 3px; }

@media (hover: hover) {
  .primary-button:hover { background: color-mix(in srgb, var(--brand) 86%, #fff); }
  .tool-button:hover:not(:disabled) {
    color: var(--brand-strong); background: var(--surface-2);
    border-color: color-mix(in srgb, var(--brand) 36%, var(--line));
  }
  .touch-button:hover:not(:disabled):not(.is-held) {
    border-color: color-mix(in srgb, var(--brand) 38%, var(--line));
  }
}
@media (max-width: 420px) {
  .arcade-game { padding: 14px; border-radius: 20px; }
  .game-hud { gap: 12px; margin-bottom: 12px; }
  .game-stage { border-radius: 14px; }
  .game-overlay { padding: 20px; }
  .touch-button { min-height: 50px; gap: 7px; }
  .game-help { gap: 4px; font-size: 9px; }
}
@media (max-width: 340px) {
  .game-help span:nth-child(n + 4) { display: none; }
}
@media (prefers-reduced-motion: reduce) {
  .arcade-game *,
  .arcade-game *::before,
  .arcade-game *::after {
    scroll-behavior: auto !important; animation: none !important; transition: none !important;
  }
}

</style>
