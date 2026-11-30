<script setup>
const props = defineProps({
  mood: { type: String, default: 'idle' },
  size: { type: Number, default: 40 }
})

const LABEL = {
  idle: '小聚正在待命',
  working: '小聚正在工作',
  waiting: '小聚等待确认',
  happy: '小聚很开心',
  error: '小聚遇到问题'
}
</script>

<template>
  <div class="mascot" :class="[`mood-${mood}`, { breathe: mood === 'idle', pulse: mood === 'working' }]"
    :style="{ width: size + 'px', height: size + 'px' }" role="img" :aria-label="LABEL[mood] || LABEL.idle">
    <img src="/brand/xiaoju.jpg" alt="" draggable="false" />
    <i v-if="mood === 'working'" class="status-dot" aria-hidden="true" />
    <i v-else-if="mood === 'waiting'" class="status-dot waiting" aria-hidden="true" />
    <i v-else-if="mood === 'error'" class="status-dot error" aria-hidden="true" />
  </div>
</template>

<style scoped>
.mascot {
  position: relative; flex: 0 0 auto; aspect-ratio: 1; overflow: hidden; border-radius: 50%;
  background: #0b4b48; box-shadow: 0 0 0 1px rgba(202, 157, 72, .32), 0 5px 14px rgba(9, 49, 47, .16);
  user-select: none; isolation: isolate;
}
.mascot::after {
  content: ""; position: absolute; inset: 0; z-index: 1; pointer-events: none;
  background: linear-gradient(145deg, rgba(255, 255, 255, .2), transparent 34%, transparent 72%, rgba(3, 31, 30, .18));
}
.mascot img { width: 100%; height: 100%; display: block; object-fit: cover; transform: scale(1.04); }
.breathe { animation: mascot-breathe 3.8s ease-in-out infinite; }
.pulse { animation: mascot-work 1.4s ease-in-out infinite; }
.status-dot {
  position: absolute; z-index: 2; right: 3%; bottom: 5%; width: 16%; height: 16%;
  min-width: 6px; min-height: 6px; border-radius: 50%; background: #55d59a;
  border: 2px solid var(--surface); box-shadow: 0 0 0 3px rgba(85, 213, 154, .16);
}
.status-dot.waiting { background: #f3bd55; box-shadow: 0 0 0 3px rgba(243, 189, 85, .16); }
.status-dot.error { background: #ef7469; box-shadow: 0 0 0 3px rgba(239, 116, 105, .16); }
@keyframes mascot-breathe {
  0%, 100% { transform: translateY(0) rotate(-.5deg); }
  50% { transform: translateY(-2px) rotate(.5deg); }
}
@keyframes mascot-work {
  0%, 100% { transform: scale(1); box-shadow: 0 0 0 1px rgba(202, 157, 72, .32), 0 5px 14px rgba(9, 49, 47, .16); }
  50% { transform: scale(1.035); box-shadow: 0 0 0 3px rgba(239, 139, 35, .16), 0 7px 18px rgba(9, 49, 47, .2); }
}
@media (prefers-reduced-motion: reduce) {
  .breathe, .pulse { animation: none; }
}
</style>
