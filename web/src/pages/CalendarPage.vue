<script setup>
import { computed, inject, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { get, post, CH_CLASS, messageSource, openMessageSource } from '../api.js'

const gotoMessages = inject('gotoMessages')
const events = ref([])
const month = ref(new Date())
const showAllPending = ref(false)
const scheduleExpanded = ref(false)
const schedulePage = ref(0)
const schedulePaused = ref(false)
const sourceNotice = ref('')
const selectedDateKey = ref('')
const dayDialogClose = ref(null)
let sourceNoticeTimer
let loadTimer
let scheduleTimer
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches

async function load() {
  events.value = await get('/schedule')
}
onMounted(() => {
  load()
  loadTimer = setInterval(load, 15000)
  nextTick(syncScheduleCarousel)
})
onUnmounted(() => {
  clearInterval(loadTimer)
  clearInterval(scheduleTimer)
  clearTimeout(sourceNoticeTimer)
  document.removeEventListener('keydown', onDayDialogKeydown)
  document.body.style.overflow = ''
})

async function confirm(e) { await post(`/schedule/${e.id}/confirm`); load() }
async function dismiss(e) { await post(`/schedule/${e.id}/dismiss`); load() }

async function openSource(e) {
  if (e.source && messageSource(e.source).supported) {
    sourceNotice.value = await openMessageSource(e.source)
    clearTimeout(sourceNoticeTimer)
    sourceNoticeTimer = setTimeout(() => { sourceNotice.value = '' }, 5000)
    return
  }
  if (!e.source_msg_id || !e.src_channel || !e.src_conv_key) return
  gotoMessages({ channel: e.src_channel, conv: e.src_conv_key, account: e.src_account || '' })
}

function localDateKey(date) {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
}
const todayKey = localDateKey(new Date())
const sixDayEnd = new Date()
sixDayEnd.setDate(sixDayEnd.getDate() + 5)
const sixDayEndKey = localDateKey(sixDayEnd)
const pending = computed(() => events.value.filter(e => e.status === 'pending'))
const pendingGroups = computed(() => {
  const groups = new Map()
  for (const event of pending.value) {
    const key = event.start_at.slice(0, 10)
    if (!groups.has(key)) {
      const date = new Date(`${key}T00:00:00`)
      groups.set(key, {
        key,
        short: key.slice(5),
        full: `${date.getMonth() + 1}月${date.getDate()}日`,
        weekday: `周${'日一二三四五六'[date.getDay()]}`,
        near: key >= todayKey && key <= sixDayEndKey,
        items: []
      })
    }
    groups.get(key).items.push(event)
  }
  return [...groups.values()].sort((a, b) => a.key.localeCompare(b.key))
})
const visiblePendingGroups = computed(() => showAllPending.value
  ? pendingGroups.value
  : pendingGroups.value.filter(group => group.near))
const hiddenPendingCount = computed(() => pendingGroups.value
  .filter(group => !group.near)
  .reduce((total, group) => total + group.items.length, 0))
const pendingDisplayRows = computed(() => {
  const rows = []
  const halfLabel = key => Number(key.slice(8, 10)) <= 15 ? '上半月' : '下半月'
  const rangeLabel = key => `${key.slice(0, 4)}年${Number(key.slice(5, 7))}月 · ${halfLabel(key)}`
  visiblePendingGroups.value.forEach((group, index) => {
    const previous = visiblePendingGroups.value[index - 1]
    if (!previous) {
      rows.push({ type: 'divider', key: `start-${group.key}`, label: rangeLabel(group.key), month: true })
    } else if (previous.key.slice(0, 7) !== group.key.slice(0, 7)) {
      rows.push({ type: 'divider', key: `month-${group.key}`, label: rangeLabel(group.key), month: true })
    } else if (halfLabel(previous.key) !== halfLabel(group.key)) {
      rows.push({ type: 'divider', key: `half-${group.key}`, label: halfLabel(group.key), month: false })
    }
    rows.push({ type: 'group', key: group.key, group })
  })
  return rows
})
const confirmed = computed(() => events.value.filter(e => e.status === 'confirmed'))
const schedulePageSize = 6
const schedulePageCount = computed(() => Math.ceil(events.value.length / schedulePageSize))
const displayedEvents = computed(() => scheduleExpanded.value
  ? events.value
  : events.value.slice(schedulePage.value * schedulePageSize, schedulePage.value * schedulePageSize + schedulePageSize))
function advanceSchedule() {
  if (schedulePageCount.value > 1) schedulePage.value = (schedulePage.value + 1) % schedulePageCount.value
}
function shiftSchedule(delta) {
  if (schedulePageCount.value > 1) {
    schedulePage.value = (schedulePage.value + delta + schedulePageCount.value) % schedulePageCount.value
  }
}
function syncScheduleCarousel() {
  clearInterval(scheduleTimer)
  if (schedulePage.value >= schedulePageCount.value) schedulePage.value = 0
  if (scheduleExpanded.value || schedulePaused.value || reducedMotion || document.hidden || schedulePageCount.value < 2) return
  scheduleTimer = setInterval(advanceSchedule, 4000)
}
watch([scheduleExpanded, schedulePaused], syncScheduleCarousel)
watch(schedulePageCount, () => nextTick(syncScheduleCarousel))

const WD = ['一', '二', '三', '四', '五', '六', '日']
const grid = computed(() => {
  const y = month.value.getFullYear(), m = month.value.getMonth()
  const first = new Date(y, m, 1)
  const start = new Date(first)
  start.setDate(1 - ((first.getDay() + 6) % 7)) // 周一开头
  const days = []
  for (let i = 0; i < 42; i++) {
    const d = new Date(start)
    d.setDate(start.getDate() + i)
    const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
    days.push({
      d, key, out: d.getMonth() !== m,
      evs: events.value.filter(e => e.start_at.startsWith(key))
    })
  }
  return days
})

const selectedDateLabel = computed(() => {
  if (!selectedDateKey.value) return ''
  return new Date(`${selectedDateKey.value}T00:00:00`).toLocaleDateString('zh-CN', {
    year: 'numeric', month: 'long', day: 'numeric', weekday: 'long'
  })
})
const selectedDayEvents = computed(() => selectedDateKey.value
  ? events.value.filter(e => e.start_at.startsWith(selectedDateKey.value)).sort((a, b) => a.start_at.localeCompare(b.start_at))
  : [])

function openDay(day) {
  selectedDateKey.value = day.key
}
function closeDay() {
  selectedDateKey.value = ''
}
async function openDaySource(event) {
  closeDay()
  await openSource(event)
}
function onDayDialogKeydown(event) {
  if (!selectedDateKey.value) return
  if (event.key === 'Escape') {
    closeDay()
    return
  }
  if (event.key !== 'Tab') return
  const dialog = dayDialogClose.value?.closest('.day-dialog')
  const focusable = dialog ? [...dialog.querySelectorAll('button:not([disabled]), [href], [tabindex]:not([tabindex="-1"])')] : []
  if (!focusable.length) return
  const first = focusable[0]
  const last = focusable[focusable.length - 1]
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault()
    last.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first.focus()
  }
}
watch(selectedDateKey, async key => {
  document.body.style.overflow = key ? 'hidden' : ''
  if (key) {
    document.addEventListener('keydown', onDayDialogKeydown)
    await nextTick()
    dayDialogClose.value?.focus({ preventScroll: true })
  } else {
    document.removeEventListener('keydown', onDayDialogKeydown)
  }
})

function shift(n) {
  month.value = new Date(month.value.getFullYear(), month.value.getMonth() + n, 1)
}
const isToday = (k) => k === localDateKey(new Date())
</script>

<template>
  <div class="cal">
    <p v-if="sourceNotice" class="source-notice" role="status">{{ sourceNotice }}</p>
    <!-- 待确认日程：按日期聚合，悬停词条查看完整信息 -->
    <section v-if="pending.length" class="card block">
      <header class="blk-hd"><h3>待确认日程</h3>
        <span class="blk-sub">近 6 天优先 · 悬停词条查看完整信息</span>
      </header>
      <div class="day-groups">
        <template v-for="row in pendingDisplayRows" :key="row.key">
          <div v-if="row.type==='divider'" class="range-divider" :class="{month:row.month}">
            <span>{{ row.label }}</span>
          </div>
          <article v-else class="day-group">
            <div class="day-rail">
              <b>{{ row.group.short }}</b>
              <span>{{ row.group.weekday }}</span>
              <em>{{ row.group.items.length }} 条</em>
            </div>
            <div class="day-entries">
              <div v-for="e in row.group.items" :key="e.id" class="entry-row"
                :class="{ clickable: e.source_msg_id && e.src_conv_key }">
                <div class="entry-main" @click="openSource(e)">
                  <time>{{ e.start_at.slice(11, 16) }}</time>
                  <span class="c-status">待确认</span>
                  <span class="c-source">{{ e.src_channel === 'email' ? '邮件' : '群消息' }}</span>
                  <b class="entry-title" :title="e.title">{{ e.title }}</b>
                </div>
                <div class="c-acts" @click.stop @keydown.stop>
                  <button class="btn btn-brand" @click="confirm(e)">确认入库</button>
                  <button class="btn" @click="dismiss(e)">忽略</button>
                  <button v-if="e.source_msg_id && e.src_conv_key" class="btn btn-link"
                    @click.stop="openSource(e)">查看详情 ↗</button>
                </div>
                <div class="entry-popover" role="tooltip">
                  <div class="popover-meta">
                    <time>{{ row.group.full }} {{ e.start_at.slice(11, 16) }}</time>
                    <span>{{ e.src_channel === 'email' ? '邮件' : '群消息' }} · 待确认</span>
                  </div>
                  <b>{{ e.title }}</b>
                  <p v-if="e.source?.text">{{ e.source.text }}</p>
                  <button v-if="e.source_msg_id && e.src_conv_key" class="btn btn-link" @click.stop="openSource(e)">查看原文 ↗</button>
                </div>
              </div>
            </div>
          </article>
        </template>
      </div>
      <p v-if="!visiblePendingGroups.length" class="empty near-empty">近 6 天暂无待确认日程。</p>
      <button v-if="hiddenPendingCount" type="button" class="pending-toggle"
        :aria-expanded="showAllPending" @click="showAllPending=!showAllPending">
        <span>{{ showAllPending ? '收起其余日程' : `展开查看全部（剩余 ${hiddenPendingCount} 条）` }}</span>
        <i :class="{open:showAllPending}">⌄</i>
      </button>
    </section>

    <div class="cal-cols">
      <section class="card block">
        <header class="blk-hd">
          <button class="btn mini-btn" @click="shift(-1)">‹</button>
          <h3>{{ month.getFullYear() }} 年 {{ month.getMonth() + 1 }} 月</h3>
          <button class="btn mini-btn" @click="shift(1)">›</button>
        </header>
        <div class="grid">
          <span v-for="w in WD" :key="w" class="wd">{{ w }}</span>
          <button v-for="g in grid" :key="g.key" class="day"
            :class="{ out: g.out, today: isToday(g.key) }"
            :aria-label="`${g.key}，${g.evs.length} 个日程，双击查看`"
            :title="`双击查看当天日程（${g.evs.length} 条）`" aria-haspopup="dialog"
            @dblclick="openDay(g)" @keydown.enter="openDay(g)">
            {{ g.d.getDate() }}
            <i v-for="e in g.evs" :key="e.id" :title="e.title"
              :class="[e.status === 'confirmed' ? 'ev-on' : 'ev-pending']" />
          </button>
        </div>
      </section>

      <section class="card block schedule-list-block"
        @mouseenter="schedulePaused=true" @mouseleave="schedulePaused=false"
        @focusin="schedulePaused=true" @focusout="schedulePaused=false">
        <header class="blk-hd"><h3>日程清单</h3>
          <span class="blk-sub">{{ confirmed.length }} 个已确认 · {{ scheduleExpanded ? '全部日程' : reducedMotion ? '减少动态效果 · 手动翻页' : schedulePaused ? '轮播已暂停' : '自动轮播 · 悬停暂停' }}</span>
        </header>
        <ul :key="scheduleExpanded ? 'all' : schedulePage" class="evs schedule-page" aria-live="off">
          <li v-for="e in displayedEvents" :key="e.id" :class="{ clickable: e.source_msg_id && e.src_conv_key }"
            @click="openSource(e)">
            <span :class="['ch-dot', CH_CLASS[e.src_channel || 'feishu']]"></span>
            <div class="e-body">
              <b>{{ e.start_at.slice(5, 16) }}</b>
              <span class="e-title" :title="e.title">{{ e.title }}</span>
              <em v-if="e.status === 'pending'">待确认</em>
              <span v-if="e.source_msg_id && e.src_conv_key" class="e-arrow">↗</span>
            </div>
          </li>
        </ul>
        <div v-if="!scheduleExpanded && schedulePageCount > 1" class="carousel-controls">
          <button type="button" aria-label="上一页日程" @click="shiftSchedule(-1)">‹</button>
          <span>{{ schedulePage + 1 }} / {{ schedulePageCount }}</span>
          <button type="button" aria-label="下一页日程" @click="shiftSchedule(1)">›</button>
        </div>
        <button v-if="schedulePageCount > 1" type="button" class="pending-toggle"
          :aria-expanded="scheduleExpanded" @click="scheduleExpanded=!scheduleExpanded">
          <span>{{ scheduleExpanded ? '收起日程清单' : `展开查看全部（共 ${events.length} 条）` }}</span>
          <i :class="{open:scheduleExpanded}">⌄</i>
        </button>
        <p v-if="!events.length" class="empty">还没有日程，去消息流页「模拟新消息入站」试试。</p>
      </section>
    </div>

    <div v-if="selectedDateKey" class="day-dialog-backdrop" @click.self="closeDay">
      <section class="day-dialog" role="dialog" aria-modal="true" aria-labelledby="day-dialog-title">
        <header>
          <div><p class="eyebrow">当日日程</p><h3 id="day-dialog-title">{{ selectedDateLabel }}</h3></div>
          <button ref="dayDialogClose" class="day-dialog-close" type="button" aria-label="关闭日程详情" @click="closeDay">×</button>
        </header>
        <p class="day-dialog-count">共 {{ selectedDayEvents.length }} 个日程</p>
        <ul v-if="selectedDayEvents.length" class="day-dialog-list">
          <li v-for="e in selectedDayEvents" :key="e.id">
            <time>{{ e.start_at.slice(11, 16) }}</time>
            <div><b>{{ e.title }}</b><small>{{ e.src_channel === 'email' ? '邮件' : '群消息' }} · {{ e.status === 'confirmed' ? '已确认' : '待确认' }}</small></div>
            <button v-if="e.source || (e.source_msg_id && e.src_conv_key)" class="btn btn-link" type="button" @click="openDaySource(e)">查看来源 ↗</button>
          </li>
        </ul>
        <p v-else class="empty day-dialog-empty">当天暂无日程。</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.block { padding: var(--sp-5); margin-bottom: var(--sp-4); }
.source-notice {
  margin: 0 0 var(--sp-3); padding: 10px 12px; border: 1px solid var(--line);
  border-left: 3px solid var(--brand); border-radius: 8px;
  background: var(--surface-2); color: var(--text-2); font-size: var(--text-xs); line-height: var(--leading-snug);
}
.blk-hd { display: flex; align-items: baseline; gap: var(--sp-3); margin-bottom: var(--sp-4); }
.blk-hd h3 { margin: 0; font-family: var(--font-display); font-size: var(--text-lg); font-weight: 700; letter-spacing: -0.015em; }
.blk-sub { font-size: var(--text-xs); line-height: var(--leading-snug); color: var(--text-3); margin-left: auto; }
.mini-btn { padding: 0 10px; font-size: var(--text-xs); }

.day-groups { display: flex; flex-direction: column; gap: var(--sp-3); }
.range-divider {
  display: flex; align-items: center; gap: 10px; margin: 2px 0;
  color: var(--text-3); font-size: var(--text-2xs); line-height: 1.4; white-space: nowrap;
}
.range-divider::before, .range-divider::after {
  content: ''; flex: 1; height: 0; border-top: 1px dashed color-mix(in srgb, var(--line) 78%, transparent);
}
.range-divider span { padding: 0 4px; background: var(--surface); }
.range-divider.month { color: var(--text-2); font-weight: 600; }
.range-divider.month::before, .range-divider.month::after {
  border-top-color: color-mix(in srgb, var(--line) 62%, var(--text-3));
}
.pending-toggle {
  width: 100%; display: flex; align-items: center; justify-content: center; gap: 8px;
  margin-top: var(--sp-3); padding: 10px 14px; border: 1px solid var(--line); border-radius: 10px;
  background: var(--surface-2); color: var(--text-2); font: inherit; font-size: var(--text-xs); cursor: pointer;
  transition: background 150ms ease, color 150ms ease;
}
.pending-toggle:hover { background: var(--brand-weak); color: var(--brand-strong); }
.carousel-controls { display: flex; align-items: center; justify-content: center; gap: 12px; margin-top: var(--sp-3); }
.carousel-controls button { width: 28px; height: 28px; display: grid; place-items: center; border: 1px solid var(--line); border-radius: 50%; background: var(--surface); color: var(--text-2); font: inherit; font-size: 18px; line-height: 1; }
.carousel-controls button:hover { border-color: var(--brand); background: var(--brand-weak); color: var(--brand-strong); }
.carousel-controls span { min-width: 34px; color: var(--text-3); font-size: var(--text-2xs); text-align: center; font-variant-numeric: tabular-nums; }
.schedule-page { animation: schedule-page-in 280ms var(--ease-out); }
@keyframes schedule-page-in { from { opacity: .35; transform: translateY(5px); } to { opacity: 1; transform: translateY(0); } }
.pending-toggle i { font-style: normal; transition: transform 150ms ease; }
.pending-toggle i.open { transform: rotate(180deg); }
.near-empty { margin: 0; padding: 12px; text-align: center; }
.day-group {
  display: grid; grid-template-columns: 92px minmax(0, 1fr);
  border: 1px solid var(--line); border-radius: 14px; background: var(--surface-2); overflow: visible;
}
.day-rail {
  display: flex; flex-direction: column; align-items: center; justify-content: flex-start; gap: 4px;
  padding: 18px 8px; border-right: 1px solid var(--line); background: color-mix(in srgb, var(--surface) 55%, transparent);
  border-radius: 14px 0 0 14px;
}
.day-rail b { color: var(--brand-strong); font-family: var(--font-display); font-size: 22px; line-height: 1.1; letter-spacing: -.04em; font-variant-numeric: tabular-nums; }
.day-rail span { color: var(--text-2); font-size: var(--text-xs); }
.day-rail em { margin-top: 6px; padding: 2px 7px; border-radius: 999px; background: var(--brand-weak); color: var(--brand-strong); font-size: 10px; font-style: normal; }
.day-entries { min-width: 0; }
.entry-row { position: relative; display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 14px; padding: 12px 14px; border-radius: 10px; transition: background 150ms ease; }
.entry-row + .entry-row { border-top: 1px solid var(--line); }
.entry-row:hover, .entry-row:focus-within { z-index: 5; background: var(--surface); }
.entry-row.clickable { cursor: pointer; }
.entry-main { display: flex; align-items: center; gap: 9px; min-width: 0; }
.entry-main time { flex: 0 0 38px; color: var(--text-3); font-size: var(--text-xs); font-weight: 600; font-variant-numeric: tabular-nums; }
.c-status {
  flex-shrink: 0; display: inline-flex; align-items: center; min-height: 22px; padding: 0 8px;
  border-radius: 999px; background: var(--brand-weak); color: var(--brand-strong);
  font-size: var(--text-2xs); font-weight: 650;
}
.c-source { flex-shrink: 0; font-size: var(--text-2xs); line-height: 1.35; color: var(--text-3); }
.entry-title {
  min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  font-size: var(--text-sm); line-height: 1.5; font-weight: 650; color: var(--text);
}
.c-acts { display: flex; align-items: center; gap: 6px; margin-top: 0; }
.c-acts .btn { min-height: 28px; padding: 0 10px; font-size: var(--text-2xs); white-space: nowrap; }
.btn-link { padding-inline: 2px; color: var(--brand-strong); background: transparent; border-color: transparent; }
.btn-link:hover { background: transparent; color: var(--brand); }
.entry-popover {
  position: absolute; z-index: 20; top: calc(100% + 6px); right: 14px; width: min(440px, calc(100vw - 48px));
  padding: 14px; border: 1px solid var(--line); border-radius: 12px;
  background: color-mix(in srgb, var(--surface) 96%, transparent); box-shadow: 0 16px 40px rgba(20, 32, 28, .16);
  opacity: 0; visibility: hidden; transform: translateY(-3px); pointer-events: none;
  transition: opacity 120ms ease, transform 120ms ease, visibility 120ms ease;
}
.entry-row:hover .entry-popover, .entry-row:focus-within .entry-popover {
  opacity: 1; visibility: visible; transform: translateY(0); pointer-events: auto;
}
.popover-meta { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 7px; color: var(--text-3); font-size: var(--text-2xs); }
.popover-meta time { color: var(--brand-strong); font-weight: 650; font-variant-numeric: tabular-nums; }
.entry-popover > b { display: block; margin-bottom: 7px; font-size: var(--text-sm); line-height: 1.55; overflow-wrap: anywhere; }
.entry-popover p {
  max-height: 168px; overflow: auto; margin: 0 0 10px; color: var(--text-2);
  font-size: var(--text-xs); line-height: 1.7; white-space: pre-wrap; overflow-wrap: anywhere;
}
.entry-popover .btn-link { min-height: 24px; font-size: var(--text-xs); }

.cal-cols { display: grid; grid-template-columns: 1.2fr 1fr; gap: 16px; }
.grid { display: grid; grid-template-columns: repeat(7, 1fr); gap: 4px; }
.wd { text-align: center; font-size: var(--text-xs); line-height: 1.35; color: var(--text-3); padding: 5px 0; }
.day { border: none; background: var(--surface-2); border-radius: 8px; aspect-ratio: 1;
  font-size: var(--text-sm); line-height: 1.2; color: var(--text); display: flex; flex-direction: column; align-items: center;
  padding-top: 5px; gap: 3px; position: relative; cursor: pointer;
  transition: background 150ms ease, transform 150ms ease, box-shadow 150ms ease; }
.day:hover { background: var(--brand-weak); transform: translateY(-1px); box-shadow: 0 4px 12px rgba(11,75,72,.08); }
.day:focus-visible { outline: 2px solid var(--brand); outline-offset: 2px; }
.day.out { color: var(--text-3); background: transparent; }
.day.out:hover { background: var(--surface-2); }
.day.today { outline: 2px solid var(--brand); }
.day i { width: 5px; height: 5px; border-radius: 50%; }
.ev-on { background: var(--brand); }
.ev-pending { background: var(--text-3); }

.day-dialog-backdrop {
  position: fixed; inset: 0; z-index: 120; display: grid; place-items: center; padding: 20px;
  background: rgba(9, 31, 30, .38); backdrop-filter: blur(6px); animation: day-dialog-fade 160ms ease-out;
}
.day-dialog {
  width: min(620px, 100%); max-height: min(680px, calc(100vh - 40px)); overflow: auto;
  padding: 22px; border: 1px solid var(--line); border-radius: 20px; background: var(--surface);
  box-shadow: var(--shadow-2); animation: day-dialog-in 220ms var(--ease-out);
}
.day-dialog > header { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; }
.day-dialog .eyebrow { margin: 0 0 6px; color: var(--brand-strong); font-size: var(--text-2xs); font-weight: 700; letter-spacing: .08em; }
.day-dialog h3 { margin: 0; font-family: var(--font-display); font-size: 20px; line-height: 1.35; letter-spacing: -.02em; }
.day-dialog-close {
  flex: 0 0 32px; width: 32px; height: 32px; display: grid; place-items: center;
  border: 1px solid var(--line); border-radius: 50%; background: var(--surface-2);
  color: var(--text-2); font-size: 21px; line-height: 1; cursor: pointer;
}
.day-dialog-close:hover { background: var(--brand-weak); color: var(--brand-strong); }
.day-dialog-count { margin: 10px 0 14px; color: var(--text-3); font-size: var(--text-xs); }
.day-dialog-list { list-style: none; margin: 0; padding: 0; }
.day-dialog-list li { display: flex; align-items: center; gap: 12px; padding: 13px 0; border-top: 1px solid var(--line); }
.day-dialog-list time { flex: 0 0 42px; color: var(--text-3); font-size: var(--text-xs); font-weight: 650; font-variant-numeric: tabular-nums; }
.day-dialog-list li > div { min-width: 0; flex: 1; display: flex; flex-direction: column; gap: 4px; }
.day-dialog-list b { overflow-wrap: anywhere; font-size: var(--text-sm); line-height: 1.5; }
.day-dialog-list small { color: var(--text-3); font-size: var(--text-2xs); line-height: 1.4; }
.day-dialog-list .btn-link { flex-shrink: 0; }
.day-dialog-empty { margin: 0; padding: 28px 0; text-align: center; }
@keyframes day-dialog-fade { from { opacity: 0; } to { opacity: 1; } }
@keyframes day-dialog-in { from { opacity: 0; transform: translateY(8px) scale(.98); } to { opacity: 1; transform: none; } }

.evs { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
.evs li { display: flex; gap: 10px; align-items: center; padding: 10px 8px; border-radius: 8px; }
.evs li.clickable { cursor: pointer; }
.evs li.clickable:hover { background: var(--surface-2); }
.e-body { min-width: 0; flex: 1; display: flex; align-items: center; gap: 8px; }
.e-body b { flex: 0 0 auto; font-size: var(--text-xs); line-height: 1.35; color: var(--text-3); font-weight: 600; font-variant-numeric: tabular-nums; }
.e-title { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: var(--text-sm); line-height: 1.4; }
.e-body em { flex: 0 0 auto; font-style: normal; font-size: var(--text-2xs); color: var(--brand-strong); }
.e-arrow { flex: 0 0 auto; margin-left: auto; color: var(--text-3); font-size: var(--text-xs); }
.empty { color: var(--text-3); font-size: var(--text-xs); line-height: var(--leading-normal); }

@media (prefers-reduced-motion: reduce) {
  .schedule-page, .day-dialog-backdrop, .day-dialog { animation: none; }
  .day { transition: none; }
}
@media (max-width: 720px) {
  .day-group { grid-template-columns: 64px minmax(0, 1fr); }
  .day-rail { padding: 14px 4px; }
  .day-rail b { font-size: 18px; }
  .entry-row { grid-template-columns: minmax(0, 1fr); gap: 9px; padding: 11px 12px; }
  .entry-main { flex-wrap: wrap; gap: 6px; }
  .entry-title { flex-basis: 100%; }
  .c-acts { padding-left: 44px; flex-wrap: wrap; }
  .entry-popover { right: 8px; width: min(390px, calc(100vw - 96px)); }
  .day-dialog-backdrop { padding: 12px; }
  .day-dialog { max-height: calc(100vh - 24px); padding: 18px; border-radius: 16px; }
  .day-dialog-list li { align-items: flex-start; flex-wrap: wrap; gap: 8px 10px; }
  .day-dialog-list li > div { flex-basis: calc(100% - 52px); }
  .day-dialog-list .btn-link { margin-left: 52px; }
}

@media (prefers-reduced-motion: reduce) {
  .entry-row, .entry-popover { transition: none; }
}
</style>
