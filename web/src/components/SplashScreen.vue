<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'

const emit = defineEmits(['done'])
const skipButton = ref(null)
const leaving = ref(false)
const phase = ref(0)
const phases = ['点亮小聚的灯笼', '收拢消息与日程', '准备你的专注空间']
const stars = Array.from({ length: 18 }, (_, index) => {
  const n = index + 1
  const angle = n * 20 * Math.PI / 180
  const radius = n % 3 === 0 ? 43 : n % 4 === 0 ? 25 : 34
  return {
    left: `${50 + Math.cos(angle) * radius}vw`,
    top: `${46 + Math.sin(angle) * radius}vh`,
    width: `${2 + n % 3}px`,
    height: `${2 + n % 3}px`,
    animationDelay: `${-n * 0.17}s`,
    animationDuration: `${2.4 + n % 4 * 0.3}s`
  }
})
let finishTimer
let phaseTimer
let exitTimer

function finish() {
  if (leaving.value) return
  leaving.value = true
  clearTimeout(finishTimer)
  clearInterval(phaseTimer)
  exitTimer = setTimeout(() => emit('done'), window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 80 : 520)
}

function onKeydown(event) {
  if (event.key === 'Escape' || event.key === 'Enter') finish()
  if (event.key === 'Tab') {
    event.preventDefault()
    skipButton.value?.focus({ preventScroll: true })
  }
}

onMounted(() => {
  document.addEventListener('keydown', onKeydown)
  nextTick(() => skipButton.value?.focus({ preventScroll: true }))
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (!reduced) {
    phaseTimer = setInterval(() => {
      phase.value = Math.min(phase.value + 1, phases.length - 1)
    }, 760)
    finishTimer = setTimeout(finish, 2680)
  } else {
    finishTimer = setTimeout(finish, 900)
  }
})

onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKeydown)
  clearTimeout(finishTimer)
  clearTimeout(exitTimer)
  clearInterval(phaseTimer)
})
</script>

<template>
  <section class="splash" :class="{ leaving }" role="dialog" aria-modal="true" aria-label="聚光 FocusIn 正在启动" @click="finish">
    <div class="splash-aurora" aria-hidden="true" />
    <div class="splash-grid" aria-hidden="true" />
    <div class="splash-stars" aria-hidden="true">
      <i v-for="(star, index) in stars" :key="index" :style="star" />
    </div>

    <div class="splash-content">
      <div class="splash-kicker"><i /> FOCUSIN · LOCAL FIRST</div>

      <div class="mascot-stage">
        <div class="orbit orbit-one" aria-hidden="true"><i /></div>
        <div class="orbit orbit-two" aria-hidden="true"><i /></div>
        <div class="lantern-glow" aria-hidden="true" />
        <div class="mascot-frame">
          <img src="/brand/xiaoju.jpg" alt="小聚，提着灯笼的卡通小猪" draggable="false" />
        </div>
        <span class="spark spark-one" aria-hidden="true">✦</span>
        <span class="spark spark-two" aria-hidden="true">✧</span>
        <span class="spark spark-three" aria-hidden="true">✦</span>
      </div>

      <div class="splash-brand">
        <h1>聚光<span>FocusIn</span></h1>
        <p>把分散的信息，聚成一束光。</p>
      </div>

      <div class="splash-loading">
        <div class="loading-track" aria-hidden="true"><i /></div>
        <div class="loading-copy" aria-live="polite"><span>{{ phases[phase] }}</span><b>小聚正在就位</b></div>
      </div>
    </div>

    <button ref="skipButton" class="splash-skip" type="button" @click.stop="finish">跳过开场 <kbd>Enter</kbd></button>
    <div class="splash-foot" aria-hidden="true">消息 · 日程 · 知识 · 工作流</div>
  </section>
</template>

<style scoped>
.splash {
  --ink: #062f30;
  --gold: #efc56d;
  position: fixed; z-index: 1000; inset: 0; overflow: hidden;
  display: grid; place-items: center; padding: 28px 20px 54px;
  color: #fff8e8; background: var(--ink); cursor: pointer;
  -webkit-tap-highlight-color: transparent;
}
.splash::before {
  content: ""; position: absolute; inset: 0; pointer-events: none;
  background: radial-gradient(circle at 50% 42%, transparent 0 22%, rgba(2, 19, 20, .18) 58%, rgba(1, 13, 14, .58) 100%);
}
.splash-aurora {
  position: absolute; width: min(920px, 120vw); aspect-ratio: 1.6; left: 50%; top: 45%;
  transform: translate(-50%, -50%); opacity: .8;
  background:
    radial-gradient(ellipse at 28% 58%, rgba(239, 139, 35, .2), transparent 42%),
    radial-gradient(ellipse at 70% 38%, rgba(239, 197, 109, .16), transparent 40%),
    radial-gradient(ellipse at 52% 70%, rgba(41, 151, 135, .2), transparent 52%);
  filter: blur(34px); animation: aurora-drift 7s ease-in-out infinite alternate;
}
.splash-grid {
  position: absolute; inset: 0; opacity: .14;
  background-image: linear-gradient(rgba(239, 197, 109, .14) 1px, transparent 1px), linear-gradient(90deg, rgba(239, 197, 109, .14) 1px, transparent 1px);
  background-size: 54px 54px;
  mask-image: radial-gradient(circle at center, #000, transparent 72%);
}
.splash-stars { position: absolute; inset: 0; pointer-events: none; }
.splash-stars i {
  position: absolute; border-radius: 50%; background: var(--gold); opacity: .3;
  animation: star-pulse 2.4s ease-in-out infinite;
}
.splash-content { position: relative; z-index: 2; width: min(620px, 100%); text-align: center; }
.splash-kicker {
  display: inline-flex; align-items: center; gap: 8px; margin-bottom: 22px;
  color: rgba(255, 248, 232, .58); font-size: 10px; font-weight: 650; letter-spacing: .22em;
  animation: reveal-up .6s var(--ease-out) .08s backwards;
}
.splash-kicker i { width: 6px; height: 6px; border-radius: 50%; background: #75d9b2; box-shadow: 0 0 0 4px rgba(117, 217, 178, .1); animation: live-pulse 1.4s ease-out infinite; }
.mascot-stage { position: relative; width: clamp(184px, 24vw, 246px); aspect-ratio: 1; margin: 0 auto 12px; }
.lantern-glow {
  position: absolute; inset: 12%; border-radius: 50%; filter: blur(28px);
  background: radial-gradient(circle at 68% 35%, rgba(255, 205, 105, .62), rgba(239, 139, 35, .14) 44%, transparent 72%);
  animation: lantern-breathe 2.2s ease-in-out infinite;
}
.mascot-frame {
  position: absolute; z-index: 2; inset: 9%; overflow: hidden; border-radius: 50%;
  border: 1px solid rgba(239, 197, 109, .62); background: #0b4b48;
  box-shadow: 0 0 0 7px rgba(239, 197, 109, .04), 0 24px 70px rgba(0, 0, 0, .3), inset 0 0 30px rgba(255, 211, 125, .08);
  animation: mascot-arrive 1s var(--ease-spring) .16s backwards;
}
.mascot-frame img { width: 100%; height: 100%; display: block; object-fit: cover; transform: scale(1.04); }
.orbit { position: absolute; z-index: 1; inset: 0; border-radius: 50%; border: 1px solid rgba(239, 197, 109, .16); animation: orbit-spin 12s linear infinite; }
.orbit i { position: absolute; left: 50%; top: -3px; width: 6px; height: 6px; border-radius: 50%; background: var(--gold); box-shadow: 0 0 14px rgba(239, 197, 109, .8); }
.orbit-two { inset: -7%; border-style: dashed; border-color: rgba(239, 197, 109, .1); animation-duration: 20s; animation-direction: reverse; }
.orbit-two i { width: 4px; height: 4px; top: 12%; left: 84%; }
.spark { position: absolute; z-index: 3; color: var(--gold); font-size: 19px; animation: twinkle 2s ease-in-out infinite; }
.spark-one { left: 2%; top: 28%; }
.spark-two { right: 0; top: 16%; font-size: 25px; animation-delay: .6s; }
.spark-three { right: 4%; bottom: 18%; font-size: 13px; animation-delay: 1.1s; }
.splash-brand { animation: reveal-up .72s var(--ease-out) .58s backwards; }
.splash-brand h1 {
  margin: 0; font-family: var(--font-display); font-size: clamp(42px, 6vw, 64px);
  font-weight: 800; line-height: 1.05; letter-spacing: -.06em;
  text-shadow: 0 8px 30px rgba(0, 0, 0, .2);
}
.splash-brand h1 span {
  margin-left: 13px; font-size: .54em; font-weight: 650; letter-spacing: -.035em;
  background: linear-gradient(100deg, #fff4d6, #efc56d 46%, #f3a94e 78%, #fff4d6);
  background-size: 220% 100%; -webkit-background-clip: text; background-clip: text; color: transparent;
  animation: brand-shine 3.2s ease-in-out infinite;
}
.splash-brand p { margin: 13px 0 0; color: rgba(255, 248, 232, .67); font-size: 14px; letter-spacing: .08em; }
.splash-loading { width: min(330px, 78%); margin: 30px auto 0; animation: reveal-up .6s var(--ease-out) 1s backwards; }
.loading-track { height: 2px; overflow: hidden; border-radius: 99px; background: rgba(255, 248, 232, .1); }
.loading-track i { display: block; width: 42%; height: 100%; border-radius: inherit; background: linear-gradient(90deg, transparent, #efc56d, #fff4d6, transparent); animation: loading-sweep 1.35s ease-in-out infinite; }
.loading-copy { display: flex; justify-content: space-between; gap: 16px; margin-top: 10px; color: rgba(255, 248, 232, .42); font-size: 10px; }
.loading-copy b { color: rgba(255, 248, 232, .62); font-weight: 500; }
.splash-skip {
  position: absolute; z-index: 4; right: 26px; bottom: 24px; display: inline-flex; align-items: center; gap: 9px;
  border: 1px solid rgba(255, 248, 232, .14); border-radius: 999px; padding: 8px 12px;
  background: rgba(255, 248, 232, .04); color: rgba(255, 248, 232, .58); font: inherit; font-size: 11px;
  transition: color 150ms ease, border-color 150ms ease, background 150ms ease;
}
.splash-skip:hover { color: #fff8e8; border-color: rgba(239, 197, 109, .38); background: rgba(239, 197, 109, .08); }
.splash-skip kbd { padding: 1px 5px; border: 1px solid rgba(255, 248, 232, .14); border-radius: 4px; font: 9px var(--font); }
.splash-foot { position: absolute; left: 26px; bottom: 29px; color: rgba(255, 248, 232, .26); font-size: 9px; letter-spacing: .16em; }
.splash.leaving { pointer-events: none; animation: splash-exit 520ms var(--ease-out) forwards; }
.splash.leaving .splash-content { animation: content-exit 420ms var(--ease-out) forwards; }
@keyframes reveal-up { from { opacity: 0; transform: translateY(12px); } to { opacity: 1; transform: none; } }
@keyframes mascot-arrive { from { opacity: 0; transform: translateY(24px) scale(.72) rotate(-7deg); } to { opacity: 1; transform: none; } }
@keyframes orbit-spin { to { transform: rotate(360deg); } }
@keyframes lantern-breathe { 0%, 100% { opacity: .7; transform: scale(.94); } 50% { opacity: 1; transform: scale(1.06); } }
@keyframes live-pulse { 0% { box-shadow: 0 0 0 0 rgba(117, 217, 178, .34); } 70%, 100% { box-shadow: 0 0 0 7px rgba(117, 217, 178, 0); } }
@keyframes star-pulse { 0%, 100% { opacity: .18; transform: scale(.7); } 50% { opacity: .75; transform: scale(1.3); } }
@keyframes twinkle { 0%, 100% { opacity: .3; transform: scale(.85) rotate(-8deg); } 50% { opacity: .9; transform: scale(1.12) rotate(8deg); } }
@keyframes brand-shine { 0%, 100% { background-position: 0% 50%; } 50% { background-position: 100% 50%; } }
@keyframes loading-sweep { 0% { transform: translateX(-110%); } 100% { transform: translateX(350%); } }
@keyframes aurora-drift { from { transform: translate(-52%, -50%) scale(.96); } to { transform: translate(-48%, -48%) scale(1.05); } }
@keyframes content-exit { to { opacity: 0; transform: translateY(-12px) scale(.97); filter: blur(3px); } }
@keyframes splash-exit { to { opacity: 0; visibility: hidden; } }
@media (max-width: 600px) {
  .splash { padding-bottom: 70px; }
  .splash-kicker { margin-bottom: 18px; }
  .mascot-stage { width: 190px; margin-bottom: 16px; }
  .splash-brand p { font-size: 12px; }
  .splash-loading { margin-top: 25px; }
  .splash-foot { display: none; }
  .splash-skip { right: 50%; bottom: 20px; transform: translateX(50%); }
}
@media (max-height: 700px) {
  .mascot-stage { width: 170px; margin-bottom: 6px; }
  .splash-kicker { margin-bottom: 12px; }
  .splash-loading { margin-top: 20px; }
}
@media (prefers-reduced-motion: reduce) {
  .splash *, .splash *::before, .splash *::after { animation: none !important; }
  .splash.leaving { opacity: 0; }
}
</style>
