<script setup>
import { computed, inject, onMounted, onUnmounted, ref } from 'vue'
import Mascot from '../components/Mascot.vue'
import ChannelIcon from '../components/ChannelIcon.vue'
import {
  listTodos, createTodo, updateTodo, deleteTodo,
  listWorkTasks, workTaskDetail, authorizeWorkTask, reviewWorkTask, cancelWorkTask,
  pendingApprovals, decideApproval, openMessageSource, messageSource
} from '../api.js'


const gotoMessages = inject('gotoMessages')
const todos = ref([])
const todoTotal = ref(0)
const todoOpenCount = ref(0)
const todoLoadingMore = ref(false)
const TODO_PAGE_SIZE = 100
const tasks = ref([])
const selected = ref(null)
const approvals = ref([])
const filter = ref('open')
const todoText = ref('')
const quadrant = ref('')
const editingId = ref(null)
const editingText = ref('')
const loading = ref(true)
const submitting = ref(false)
const busy = ref('')
const notice = ref('')
const sourceNotice = ref('')
const reviewNote = ref('')
let pollTimer
let noticeTimer
let sourceTimer

const QUADRANTS = [
  { value: '', label: '不分组' },
  { value: 'important_urgent', label: '重要且紧急' },
  { value: 'important_not_urgent', label: '重要不紧急' },
  { value: 'not_important_urgent', label: '紧急不重要' },
  { value: 'not_important_not_urgent', label: '不重要不紧急' }
]
const STATUS = {
  awaiting_authorization: { label: '等待授权', tone: 'waiting' },
  running: { label: '执行中', tone: 'running' },
  waiting_approval: { label: '等待操作审批', tone: 'waiting' },
  review: { label: '等待验收', tone: 'review' },
  completed: { label: '已完成', tone: 'completed' },
  cancelled: { label: '已取消', tone: 'muted' },
  failed: { label: '执行失败', tone: 'failed' }
}
const STEP_STATUS = {
  pending: '待执行', running: '执行中', done: '已完成', failed: '未完成', skipped: '已跳过'
}
const EVENT_LABELS = {
  agent_start: '开始执行', status: '阶段更新', round_start: '开始新一轮',
  thinking: '分析判断', plan: '执行计划', tool_start: '调用工具', tool_end: '工具结果',
  approval: '请求审批', approval_resolved: '审批结果', error: '执行异常', done: '本步完成',
  step_started: '开始步骤', step_completed: '步骤完成', step_failed: '步骤失败',
  authorized: '用户授权', cancelled: '用户取消', reviewed: '用户验收',
  context_loaded: '加载任务上下文', task_review: '等待验收', task_failed: '任务失败'
}
const TOOL_LABELS = {
  search_messages: '检索消息', list_schedule: '读取日程', create_schedule: '创建日程',
  update_schedule: '修改日程', delete_schedule: '忽略日程', save_draft: '保存草稿',
  list_workspace: '查看工作区', read_workspace_file: '读取文件',
  write_workspace_file: '写入文件', read_attachment: '读取附件', create_plan: '保存计划',
  search_knowledge: '检索知识库'
}

const openCount = computed(() => todoOpenCount.value)
const todoHasMore = computed(() => todos.value.length < todoTotal.value)
const activeTasks = computed(() => tasks.value.filter(t => ['running', 'waiting_approval'].includes(t.status)).length)
const waitingCount = computed(() => tasks.value.filter(t => ['awaiting_authorization', 'review'].includes(t.status)).length)
const selectedSteps = computed(() => selected.value?.steps || [])
const completedSteps = computed(() => selectedSteps.value.filter(s => s.status === 'done').length)
const progress = computed(() => selectedSteps.value.length
  ? Math.round(completedSteps.value / selectedSteps.value.length * 100) : 0)
const selectedStatus = computed(() => STATUS[selected.value?.status] || STATUS.awaiting_authorization)

function showNotice(text) {
  notice.value = text
  clearTimeout(noticeTimer)
  noticeTimer = setTimeout(() => { notice.value = '' }, 5000)
}
function excerpt(text, limit = 100) {
  const value = String(text || '').replace(/\s+/g, ' ').trim()
  return value.length > limit ? `${value.slice(0, limit)}…` : value
}
function eventPayload(event) {
  if (!event) return {}
  if (typeof event.payload === 'object') return event.payload
  try { return JSON.parse(event.payload || '{}') } catch { return { text: event.payload || '' } }
}
function eventSummary(event) {
  const payload = eventPayload(event)
  if (event.type === 'tool_start') return `${TOOL_LABELS[payload.name] || payload.name || '工具'}${payload.args?.path ? ` · ${payload.args.path}` : ''}`
  if (event.type === 'tool_end') return payload.result ? excerpt(payload.result, 150) : (payload.ok ? '执行成功' : '执行未完成')
  if (event.type === 'approval') return `${TOOL_LABELS[payload.tool] || payload.tool || '操作'}等待确认`
  if (event.type === 'approval_resolved') return payload.decision === 'approve' ? '已批准' : '未批准'
  if (event.type === 'context_loaded') return `${payload.source_available ? '已读取来源消息' : '来源消息不可用'} · ${payload.attachment_count || 0} 个附件`
  return excerpt(payload.text || payload.message || payload.phase || payload.title || payload.decision || '', 150)
}
function approvalSummary(item) {
  const args = item.args || {}
  const name = TOOL_LABELS[item.tool] || item.tool
  return `${name}${args.path ? ` · ${args.path}` : args.title ? ` · ${args.title}` : ''}`
}
function sourceLabel(source) {
  return source ? `${source.conv_title || '来源消息'} · ${source.sender || '未知发送人'}` : ''
}
function fileSize(bytes) {
  const size = Number(bytes) || 0
  return size < 1024 * 1024 ? `${Math.max(1, Math.round(size / 1024))} KB` : `${(size / 1024 / 1024).toFixed(1)} MB`
}
async function openSource(source) {
  if (!source) return
  try {
    const supported = messageSource(source).supported
    sourceNotice.value = await openMessageSource(source)
    if (!supported && source.conv_key) gotoMessages({ channel: source.channel_key, conv: source.conv_key, account: source.account_key || '' })
  } catch { sourceNotice.value = '无法打开原平台，请稍后重试' }
  clearTimeout(sourceTimer)
  sourceTimer = setTimeout(() => { sourceNotice.value = '' }, 5000)
}

async function load() {
  const [todoPage, taskRows, pending] = await Promise.all([
    listTodos(filter.value, Math.max(TODO_PAGE_SIZE, todos.value.length)), listWorkTasks(), pendingApprovals()
  ])
  todos.value = todoPage.items
  todoTotal.value = todoPage.total
  todoOpenCount.value = todoPage.openCount
  tasks.value = taskRows
  approvals.value = pending
  if (!selected.value) {
    const candidate = taskRows.find(t => ['awaiting_authorization', 'running', 'waiting_approval', 'review', 'failed'].includes(t.status)) || taskRows[0]
    if (candidate) selected.value = await workTaskDetail(candidate.id)
  } else {
    const id = selected.value.id
    const detail = await workTaskDetail(id)
    selected.value = detail
    if (detail.status === 'completed' || detail.status === 'cancelled') reviewNote.value = ''
  }
}
async function refresh(quiet = false) {
  if (!quiet) loading.value = true
  try { await load() } catch (e) { showNotice(`读取事项与任务失败：${e.message}`) }
  finally { loading.value = false }
}
async function setTodoFilter(value) {
  if (filter.value === value) return
  filter.value = value
  todos.value = []
  todoTotal.value = 0
  await refresh()
}
async function loadMoreTodos() {
  if (todoLoadingMore.value || !todoHasMore.value) return
  todoLoadingMore.value = true
  try {
    const page = await listTodos(filter.value, TODO_PAGE_SIZE, todos.value.length)
    todos.value.push(...page.items)
    todoTotal.value = page.total
    todoOpenCount.value = page.openCount
  } catch (e) { showNotice(`加载更多事项失败：${e.message}`) }
  finally { todoLoadingMore.value = false }
}
async function selectTask(task) {
  busy.value = `select:${task.id}`
  try { selected.value = await workTaskDetail(task.id) } catch (e) { showNotice(e.message) }
  finally { busy.value = '' }
}
async function addTodo() {
  const text = todoText.value.trim()
  if (!text || submitting.value) return
  submitting.value = true
  try {
    await createTodo(text, quadrant.value)
    todoText.value = ''
    quadrant.value = ''
    filter.value = 'open'
    await load()
  } catch (e) { showNotice(`添加失败：${e.message}`) }
  finally { submitting.value = false }
}
async function toggleTodo(todo) {
  busy.value = `todo:${todo.id}`
  try { await updateTodo(todo.id, { done: todo.done ? 0 : 1 }); await load() }
  catch (e) { showNotice(e.message) } finally { busy.value = '' }
}
function editTodo(todo) {
  editingId.value = todo.id
  editingText.value = todo.text
}
async function saveTodo(todo) {
  const text = editingText.value.trim()
  if (!text) return showNotice('事项内容不能为空')
  busy.value = `todo:${todo.id}`
  try {
    await updateTodo(todo.id, { text, quadrant: todo.quadrant || '' })
    editingId.value = null
    await load()
  } catch (e) { showNotice(e.message) } finally { busy.value = '' }
}
async function removeTodo(todo) {
  if (todo.deleteConfirm !== true) { todo.deleteConfirm = true; return }
  busy.value = `todo:${todo.id}`
  try { await deleteTodo(todo.id); await load() }
  catch (e) { showNotice(e.message) } finally { busy.value = '' }
}
async function taskAction(action) {
  if (!selected.value || busy.value) return
  busy.value = action
  try {
    if (action === 'authorize') await authorizeWorkTask(selected.value.id)
    if (action === 'cancel') await cancelWorkTask(selected.value.id)
    if (action === 'accept') await reviewWorkTask(selected.value.id, 'accept', reviewNote.value.trim())
    if (action === 'rework') await reviewWorkTask(selected.value.id, 'rework', reviewNote.value.trim())
    await load()
  } catch (e) { showNotice(`操作失败：${e.message}`) }
  finally { busy.value = '' }
}
async function decide(item, decision) {
  busy.value = `approval:${item.id}`
  try { await decideApproval(item.id, decision); await load() }
  catch (e) { showNotice(`审批失败：${e.message}`) } finally { busy.value = '' }
}
function goChat() {
  const url = new URL(window.location.href)
  url.searchParams.set('tab', 'chat')
  window.history.pushState({}, '', url)
  window.dispatchEvent(new PopStateEvent('popstate'))
}

onMounted(async () => {
  await refresh()
  pollTimer = setInterval(() => {
    if (activeTasks.value || approvals.value.length || selected.value?.status === 'running') refresh(true)
  }, 3000)
})
onUnmounted(() => {
  clearInterval(pollTimer)
  clearTimeout(noticeTimer)
  clearTimeout(sourceTimer)
})
</script>

<template>
  <div class="workbench">
    <header class="work-head">
      <div class="work-title">
        <div class="work-mark"><Mascot mood="idle" :size="42" /></div>
        <div><p class="eyebrow">FOCUSIN TASKS</p><h1>事项与任务</h1><p>留住自己的待办，也让小聚按授权计划把事做完。</p></div>
      </div>
      <div class="work-summary" aria-label="工作台概况">
        <span><b>{{ openCount }}</b>待办</span><i /><span><b>{{ activeTasks }}</b>执行中</span><i /><span><b>{{ waitingCount }}</b>待处理</span>
      </div>
    </header>

    <p v-if="notice" class="work-notice" role="status">{{ notice }}</p>
    <p v-if="sourceNotice" class="work-notice source-notice" role="status">{{ sourceNotice }}</p>

    <section v-if="approvals.length" class="approval-strip" aria-labelledby="approval-title">
      <div class="approval-strip-head"><span class="approval-signal">!</span><div><h2 id="approval-title">{{ approvals.length }} 项操作等待审批</h2><p>授权计划不等于批准每一步写操作；以下操作仍未执行。</p></div></div>
      <div v-for="item in approvals" :key="item.id" class="approval-item">
        <div><b>{{ approvalSummary(item) }}</b><small>{{ item.risk === 'sensitive' ? '敏感操作' : '需确认操作' }} · {{ item.created_at }}</small></div>
        <button class="btn" :disabled="!!busy" @click="decide(item, 'deny')">拒绝</button>
        <button class="btn btn-brand" :disabled="!!busy" @click="decide(item, 'approve')">批准</button>
      </div>
    </section>

    <div class="ledger-grid">
      <section class="ledger todo-ledger" aria-labelledby="todo-title">
        <header class="ledger-head"><div><span class="ledger-index">01</span><h2 id="todo-title">我的事项</h2></div><span class="count-pill">{{ openCount }} 项待办</span></header>
        <p class="ledger-desc">记下自己要处理的事，不因收集消息而打乱节奏。</p>
        <form class="todo-form" @submit.prevent="addTodo">
          <input v-model="todoText" maxlength="300" placeholder="添加一件需要处理的事…" aria-label="新事项内容" />
          <div class="todo-form-foot">
            <select v-model="quadrant" aria-label="事项象限"><option v-for="q in QUADRANTS" :key="q.value" :value="q.value">{{ q.label }}</option></select>
            <button class="btn btn-primary" type="submit" :disabled="!todoText.trim() || submitting">{{ submitting ? '添加中…' : '添加事项' }}</button>
          </div>
        </form>
        <div class="filter-tabs" aria-label="事项筛选">
          <button v-for="f in [{key:'open',label:'待完成'},{key:'done',label:'已完成'},{key:'all',label:'全部'}]" :key="f.key" :class="{on:filter===f.key}" @click="setTodoFilter(f.key)">{{ f.label }}</button>
        </div>
        <div v-if="loading" class="ledger-empty"><i class="spinner" />正在整理事项…</div>
        <div v-else-if="!todos.length" class="ledger-empty">
          <span class="empty-glyph">✓</span><b>{{ filter === 'done' ? '还没有完成的事项' : '现在没有待办' }}</b><p>{{ filter === 'done' ? '完成一项后，会在这里留下记录。' : '从上方添加，或让小聚从消息中帮你提炼。' }}</p>
        </div>
        <div v-else class="todo-list">
          <article v-for="todo in todos" :key="todo.id" class="todo-item" :class="{done:todo.done}">
            <button class="todo-check" :aria-label="todo.done ? '标记为待完成' : '标记为已完成'" :disabled="!!busy" @click="toggleTodo(todo)"><span v-if="todo.done">✓</span></button>
            <div class="todo-copy">
              <template v-if="editingId === todo.id"><input v-model="editingText" maxlength="300" aria-label="编辑事项" @keydown.enter.prevent="saveTodo(todo)" @keydown.esc="editingId=null" /></template>
              <p v-else>{{ todo.text }}</p>
              <div class="todo-meta"><span v-if="todo.quadrant">{{ QUADRANTS.find(q => q.value === todo.quadrant)?.label }}</span><time>{{ todo.created_at?.slice(5, 16) }}</time></div>
              <button v-if="todo.source" class="todo-source" @click="openSource(todo.source)"><ChannelIcon :channel="todo.source.channel_key" /><span>{{ sourceLabel(todo.source) }}</span><i>↗</i></button>
            </div>
            <div class="todo-actions">
              <button v-if="editingId === todo.id" title="保存" @click="saveTodo(todo)">✓</button>
              <button v-else title="编辑" @click="editTodo(todo)">✎</button>
              <button class="danger" :title="todo.deleteConfirm ? '再次点击确认删除' : '删除'" @click="removeTodo(todo)">×</button>
            </div>
          </article>
        </div>
        <button v-if="todoHasMore && !loading" class="btn todo-more" :disabled="todoLoadingMore" @click="loadMoreTodos">
          {{ todoLoadingMore ? '加载中…' : `加载更多（已显示 ${todos.length} / ${todoTotal}）` }}
        </button>
      </section>

      <section class="ledger task-ledger" aria-labelledby="task-title">
        <header class="ledger-head"><div><span class="ledger-index">02</span><h2 id="task-title">协作任务</h2></div><button class="refresh-btn" :disabled="loading" @click="refresh()">↻ 刷新</button></header>
        <p class="ledger-desc">计划先保存、由你授权；每一步完成后，验收结果再结束。</p>
        <div v-if="loading" class="ledger-empty"><i class="spinner" />正在读取任务…</div>
        <div v-else-if="!tasks.length" class="task-empty">
          <span class="empty-plan"><i /><i /><i /></span><h3>把下一步交给小聚</h3><p>在新对话中说“帮我制定一个计划”，小聚会保存步骤并等待你的授权。</p><button class="btn btn-primary" @click="goChat">去新对话 <span>→</span></button>
        </div>
        <div v-else class="task-workspace">
          <div class="task-list" aria-label="协作任务列表">
            <button v-for="task in tasks" :key="task.id" class="task-list-item" :class="{on:selected?.id===task.id}" @click="selectTask(task)">
              <span class="task-state-dot" :class="STATUS[task.status]?.tone" /><span class="task-list-copy"><b>{{ task.title }}</b><small><span :class="STATUS[task.status]?.tone">{{ STATUS[task.status]?.label || task.status }}</span><time>{{ task.updated_at?.slice(5, 16) }}</time></small></span><span class="task-chevron">›</span>
            </button>
          </div>

          <article v-if="selected" class="task-detail">
            <div class="detail-top"><span class="status-pill" :class="selectedStatus.tone"><i />{{ selectedStatus.label }}</span><span class="task-id">计划 #{{ selected.id }}</span></div>
            <h2>{{ selected.title }}</h2><p class="task-goal">{{ selected.goal }}</p>
            <div v-if="selected.source" class="task-source"><ChannelIcon :channel="selected.source.channel_key" /><button @click="openSource(selected.source)"><b>{{ sourceLabel(selected.source) }}</b><span>查看原消息 ↗</span></button></div>
            <div v-else-if="selected.source_msg_id" class="context-note">关联来源消息当前未订阅或不可用，执行时不会读取其内容。</div>
            <div v-if="selected.attachments?.length" class="task-attachments"><span>执行材料</span><div v-for="file in selected.attachments" :key="file.id"><i>{{ file.kind === 'folder' ? '▤' : '▢' }}</i><p><b>{{ file.relative_path }}</b><small>{{ fileSize(file.size) }}</small></p></div></div>
            <div v-else-if="selected.attachment_ids?.length" class="context-note">关联附件已不属于当前会话或不可用，执行时不会读取其内容。</div>
            <div class="task-progress"><div><span>执行进度</span><b>{{ completedSteps }} / {{ selectedSteps.length }} 步</b></div><div class="progress-track"><span :style="{width:progress+'%'}" /></div></div>

            <ol class="step-list">
              <li v-for="(step, index) in selectedSteps" :key="step.id || index" :class="step.status">
                <span class="step-node"><i v-if="step.status==='running'" class="spinner" /><template v-else>{{ step.status==='done' ? '✓' : index + 1 }}</template></span>
                <div class="step-copy"><b>{{ step.title }}</b><p>{{ step.instruction }}</p><small>{{ STEP_STATUS[step.status] || '待执行' }}</small><details v-if="step.result"><summary>查看本步结果</summary><p class="step-result">{{ step.result }}</p></details></div>
              </li>
            </ol>

            <div v-if="selected.result" class="task-result"><h3>执行结果</h3><p>{{ selected.result }}</p></div>
            <details v-if="selected.events?.length" class="evidence"><summary><span>执行记录</span><b>{{ selected.events.length }} 条</b><i>⌄</i></summary><div class="event-list"><div v-for="event in selected.events" :key="event.id"><time>{{ event.created_at?.slice(11, 16) }}</time><span>{{ EVENT_LABELS[event.type] || event.type }}</span><p>{{ eventSummary(event) }}</p></div></div></details>

            <div v-if="selected.status === 'awaiting_authorization' || selected.status === 'failed'" class="authorize-box">
              <span class="authorize-icon">↗</span><div><b>{{ selected.status === 'failed' ? '重新授权并执行' : '授权小聚开始执行' }}</b><p>只执行以上已保存步骤；涉及文件写入等操作时，仍会逐次征求你的确认。</p></div>
              <button class="btn btn-brand" :disabled="!!busy" @click="taskAction('authorize')">{{ busy === 'authorize' ? '正在启动…' : '开始执行' }}</button>
            </div>
            <div v-if="selected.status === 'running' || selected.status === 'waiting_approval'" class="running-note"><i class="spinner" /><span>{{ selected.status === 'waiting_approval' ? '正在等待操作审批，其余步骤暂不继续。' : '小聚正在按步骤执行，你可以离开页面，进度会自动保存。' }}</span></div>
            <div v-if="selected.status === 'review'" class="review-box"><h3>检查结果，完成验收</h3><p>小聚已完成可执行步骤。确认结果符合预期后，这项协作任务才会结束。</p><textarea v-model="reviewNote" maxlength="500" placeholder="可选：补充验收意见或修改要求" /><div><button class="btn" :disabled="!!busy" @click="taskAction('rework')">需要修改</button><button class="btn btn-brand" :disabled="!!busy" @click="taskAction('accept')">验收完成</button></div></div>
            <div v-if="!['completed','cancelled'].includes(selected.status)" class="detail-foot"><span>外发内容只起草，不代发</span><button :disabled="!!busy" @click="taskAction('cancel')">取消任务</button></div>
          </article>
          <div v-else class="detail-placeholder"><Mascot mood="idle" :size="36" /><p>选择一项计划，查看步骤与执行证据。</p></div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.workbench { --wb-line: color-mix(in srgb, var(--line) 82%, transparent); }
.work-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 24px; margin-bottom: 22px; }
.work-title { display: flex; align-items: center; gap: 14px; }
.work-mark { width: 58px; height: 58px; display: grid; place-items: center; flex-shrink: 0; border: 1px solid var(--line); border-radius: 18px; background: var(--surface); box-shadow: var(--shadow-1); }
.eyebrow { margin: 0 0 4px; color: var(--brand-strong); font-size: 10px; font-weight: 700; letter-spacing: .12em; }
.work-title h1 { margin: 0; font-size: 27px; font-weight: 750; letter-spacing: -.035em; }
.work-title p:last-child { margin: 5px 0 0; color: var(--text-2); font-size: var(--text-sm); }
.work-summary { display: flex; align-items: center; gap: 18px; padding: 11px 16px; border: 1px solid var(--line); border-radius: 999px; background: color-mix(in srgb, var(--surface) 84%, transparent); backdrop-filter: blur(12px); }
.work-summary span { display: flex; align-items: baseline; gap: 6px; color: var(--text-3); font-size: var(--text-xs); white-space: nowrap; }
.work-summary b { color: var(--text); font-size: 18px; font-variant-numeric: tabular-nums; }
.work-summary i { width: 1px; height: 17px; background: var(--line); }
.work-notice { margin: 0 0 14px; padding: 11px 14px; border: 1px solid color-mix(in srgb, var(--brand) 22%, var(--line)); border-radius: 10px; background: var(--brand-weak); color: var(--brand-strong); font-size: var(--text-xs); }
.source-notice { background: var(--surface); color: var(--text-2); }
.approval-strip { margin-bottom: 18px; padding: 16px 18px; border: 1px solid color-mix(in srgb, var(--warn) 22%, var(--line)); border-radius: var(--radius); background: color-mix(in srgb, var(--warn) 4%, var(--surface)); }
.approval-strip-head { display: flex; align-items: center; gap: 11px; margin-bottom: 10px; }
.approval-signal { width: 30px; height: 30px; display: grid; place-items: center; flex-shrink: 0; border-radius: 50%; background: color-mix(in srgb, var(--warn) 10%, var(--surface)); color: var(--warn); font-weight: 700; }
.approval-strip h2 { margin: 0; font-size: 14px; }.approval-strip p { margin: 3px 0 0; color: var(--text-3); font-size: var(--text-xs); }
.approval-item { display: flex; align-items: center; gap: 8px; padding: 10px 0; border-top: 1px solid color-mix(in srgb, var(--warn) 10%, var(--line)); }
.approval-item > div { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
.approval-item b { overflow: hidden; font-size: var(--text-xs); text-overflow: ellipsis; white-space: nowrap; }.approval-item small { color: var(--text-3); font-size: 10px; }
.ledger-grid { display: grid; grid-template-columns: minmax(290px, .82fr) minmax(500px, 1.55fr); gap: 18px; align-items: start; }
.ledger { min-width: 0; padding: 20px; border: 1px solid var(--line); border-radius: 16px; background: var(--surface); box-shadow: var(--shadow-1); }
.ledger-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.ledger-head > div { display: flex; align-items: center; gap: 9px; }.ledger-index { color: var(--brand-strong); font-family: var(--font-mono); font-size: 10px; }
.ledger h2 { margin: 0; font-size: 18px; letter-spacing: -.02em; }.count-pill { padding: 4px 9px; border-radius: 999px; background: var(--surface-2); color: var(--text-3); font-size: 10px; }
.ledger-desc { margin: 8px 0 17px; color: var(--text-3); font-size: var(--text-xs); line-height: 1.65; }
.todo-form { padding: 11px; border: 1px solid var(--line); border-radius: 12px; background: var(--surface-2); }
.todo-form:focus-within { border-color: color-mix(in srgb, var(--brand) 50%, var(--line)); box-shadow: 0 0 0 3px color-mix(in srgb, var(--brand) 7%, transparent); }
.todo-form > input { width: 100%; padding: 4px 3px 9px; border: none; outline: none; background: transparent; font-size: var(--text-sm); }
.todo-form > input::placeholder { color: var(--text-3); }.todo-form-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.todo-form select { min-width: 0; max-width: 145px; height: 32px; border: none; outline: none; background: transparent; color: var(--text-3); font-size: 10px; }.todo-form .btn { height: 32px; padding-inline: 14px; font-size: 11px; }
.filter-tabs { display: flex; gap: 3px; margin: 15px 0 8px; padding-bottom: 10px; border-bottom: 1px solid var(--wb-line); }
.filter-tabs button { padding: 5px 10px; border: none; border-radius: 999px; background: transparent; color: var(--text-3); font-size: 11px; }.filter-tabs button.on { background: var(--brand-weak); color: var(--brand-strong); font-weight: 600; }
.todo-list { display: flex; flex-direction: column; }.todo-item { display: flex; align-items: flex-start; gap: 10px; padding: 13px 2px; border-bottom: 1px solid var(--wb-line); }
.todo-more { width: 100%; margin-top: 12px; min-height: 32px; font-size: var(--text-xs); }
.todo-item:last-child { border-bottom: none; }.todo-check { width: 19px; height: 19px; display: grid; place-items: center; flex-shrink: 0; margin-top: 2px; padding: 0; border: 1.5px solid color-mix(in srgb, var(--text-3) 55%, var(--line)); border-radius: 6px; background: var(--surface); color: #fff; font-size: 11px; }
.todo-item.done .todo-check { border-color: var(--ok); background: var(--ok); }.todo-copy { flex: 1; min-width: 0; }.todo-copy > p { margin: 0; font-size: var(--text-sm); line-height: 1.65; overflow-wrap: anywhere; }.todo-item.done .todo-copy > p { color: var(--text-3); text-decoration: line-through; }
.todo-copy > input { width: 100%; padding: 5px 7px; border: 1px solid var(--brand); border-radius: 6px; outline: none; background: var(--surface); font-size: var(--text-sm); }
.todo-meta { display: flex; align-items: center; gap: 8px; margin-top: 5px; color: var(--text-3); font-size: 10px; }.todo-meta span { color: var(--brand-strong); }
.todo-source { max-width: 100%; display: flex; align-items: center; gap: 6px; margin-top: 8px; padding: 3px 6px 3px 3px; border: none; border-radius: 7px; background: var(--surface-2); color: var(--text-2); text-align: left; }
.todo-source :deep(.chic) { width: 18px; height: 18px; border-radius: 5px; box-shadow: none; }.todo-source :deep(svg) { width: 11px; height: 11px; }.todo-source span { min-width: 0; overflow: hidden; font-size: 9px; text-overflow: ellipsis; white-space: nowrap; }.todo-source i { color: var(--text-3); font-style: normal; font-size: 10px; }
.todo-actions { display: flex; gap: 1px; opacity: 0; transition: opacity var(--dur-1); }.todo-item:hover .todo-actions, .todo-item:focus-within .todo-actions { opacity: 1; }
.todo-actions button { width: 25px; height: 25px; padding: 0; border: none; border-radius: 6px; background: transparent; color: var(--text-3); font-size: 13px; }.todo-actions button:hover { background: var(--surface-2); color: var(--text); }.todo-actions .danger:hover { background: color-mix(in srgb, var(--warn) 8%, var(--surface)); color: var(--warn); }
.ledger-empty { min-height: 190px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 9px; color: var(--text-3); font-size: var(--text-xs); text-align: center; }.ledger-empty b { color: var(--text-2); font-size: var(--text-sm); }.ledger-empty p { max-width: 260px; margin: 0; font-size: 11px; }
.empty-glyph { width: 38px; height: 38px; display: grid; place-items: center; border-radius: 50%; background: color-mix(in srgb, var(--ok) 9%, var(--surface)); color: var(--ok); }
.refresh-btn { padding: 5px 9px; border: none; border-radius: 999px; background: transparent; color: var(--text-3); font-size: 10px; }.refresh-btn:hover { background: var(--surface-2); color: var(--text); }
.task-empty { min-height: 300px; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; }.task-empty h3 { margin: 16px 0 6px; font-size: 16px; }.task-empty p { max-width: 320px; margin: 0 0 18px; color: var(--text-3); font-size: var(--text-xs); line-height: 1.7; }
.empty-plan { width: 52px; display: flex; flex-direction: column; gap: 5px; }.empty-plan i { height: 5px; border-radius: 99px; background: var(--brand-weak); }.empty-plan i:nth-child(2) { width: 78%; background: color-mix(in srgb, var(--brand) 38%, var(--surface)); }.empty-plan i:nth-child(3) { width: 55%; }
.task-workspace { display: grid; grid-template-columns: minmax(155px, .62fr) minmax(280px, 1.4fr); min-height: 410px; margin: 0 -6px; }
.task-list { display: flex; flex-direction: column; gap: 4px; padding-right: 12px; border-right: 1px solid var(--wb-line); }.task-list-item { display: flex; align-items: center; gap: 8px; width: 100%; min-height: 61px; padding: 9px; border: 1px solid transparent; border-radius: 10px; background: transparent; color: var(--text); text-align: left; }
.task-list-item:hover { background: var(--surface-2); }.task-list-item.on { border-color: color-mix(in srgb, var(--brand) 22%, var(--line)); background: color-mix(in srgb, var(--brand-weak) 48%, var(--surface)); }.task-state-dot { width: 7px; height: 7px; flex-shrink: 0; border-radius: 50%; background: var(--text-3); }
.task-state-dot.running, .task-state-dot.waiting, .task-state-dot.review { background: var(--brand); box-shadow: 0 0 0 3px color-mix(in srgb, var(--brand) 10%, transparent); }.task-state-dot.completed { background: var(--ok); }.task-state-dot.failed { background: var(--warn); }
.task-list-copy { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 5px; }.task-list-copy b { overflow: hidden; font-size: 11px; font-weight: 600; text-overflow: ellipsis; white-space: nowrap; }.task-list-copy small { display: flex; justify-content: space-between; gap: 5px; color: var(--text-3); font-size: 9px; }.task-list-copy small span { color: var(--brand-strong); }.task-list-copy small .completed { color: var(--ok); }.task-list-copy small .failed { color: var(--warn); }.task-list-copy time { font-variant-numeric: tabular-nums; }.task-chevron { color: var(--text-3); }
.task-detail { min-width: 0; padding: 3px 8px 3px 18px; }.detail-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }.status-pill { display: inline-flex; align-items: center; gap: 6px; padding: 4px 9px; border-radius: 999px; background: var(--surface-2); color: var(--text-2); font-size: 10px; font-weight: 600; }.status-pill i { width: 5px; height: 5px; border-radius: 50%; background: currentColor; }.status-pill.running, .status-pill.waiting, .status-pill.review { background: var(--brand-weak); color: var(--brand-strong); }.status-pill.completed { background: color-mix(in srgb, var(--ok) 10%, var(--surface)); color: var(--ok); }.status-pill.failed { background: color-mix(in srgb, var(--warn) 8%, var(--surface)); color: var(--warn); }.task-id { color: var(--text-3); font-size: 9px; }
.task-detail > h2 { margin: 14px 0 7px; font-size: 19px; letter-spacing: -.02em; }.task-goal { margin: 0; color: var(--text-2); font-size: var(--text-xs); line-height: 1.7; white-space: pre-wrap; }.task-source { display: flex; align-items: center; gap: 7px; margin-top: 12px; padding: 7px; border-radius: 9px; background: var(--surface-2); }.task-source :deep(.chic) { width: 25px; height: 25px; border-radius: 7px; box-shadow: none; }.task-source :deep(svg) { width: 14px; height: 14px; }.task-source button { flex: 1; min-width: 0; display: flex; align-items: center; justify-content: space-between; gap: 8px; border: none; background: transparent; text-align: left; }.task-source b { min-width: 0; overflow: hidden; font-size: 10px; text-overflow: ellipsis; white-space: nowrap; }.task-source span { flex-shrink: 0; color: var(--brand-strong); font-size: 9px; }
.task-progress { margin: 17px 0; }.task-progress > div:first-child { display: flex; justify-content: space-between; margin-bottom: 7px; color: var(--text-3); font-size: 10px; }.task-progress b { color: var(--text-2); font-variant-numeric: tabular-nums; }.progress-track { height: 5px; overflow: hidden; border-radius: 99px; background: var(--surface-2); }.progress-track span { display: block; height: 100%; border-radius: inherit; background: var(--brand); transition: width var(--dur-2) var(--ease-out); }
.step-list { display: flex; flex-direction: column; margin: 0; padding: 0; list-style: none; }.step-list li { position: relative; display: flex; gap: 11px; padding-bottom: 16px; }.step-list li:not(:last-child)::before { content: ''; position: absolute; left: 10px; top: 23px; bottom: 0; width: 1px; background: var(--line); }.step-node { position: relative; z-index: 1; width: 21px; height: 21px; display: grid; place-items: center; flex-shrink: 0; border: 1px solid var(--line); border-radius: 50%; background: var(--surface); color: var(--text-3); font-size: 9px; }.step-list .done .step-node { border-color: var(--ok); background: var(--ok); color: #fff; }.step-list .running .step-node, .step-list .failed .step-node { border-color: var(--brand); color: var(--brand); }.step-list .failed .step-node { border-color: var(--warn); color: var(--warn); }
.step-copy { min-width: 0; flex: 1; }.step-copy > b { font-size: var(--text-xs); }.step-copy > p { margin: 3px 0; color: var(--text-3); font-size: 10px; line-height: 1.55; white-space: pre-wrap; }.step-copy > small { color: var(--text-3); font-size: 9px; }.step-list .done > .step-copy > small { color: var(--ok); }.step-list .running > .step-copy > small { color: var(--brand-strong); }.step-list .failed > .step-copy > small { color: var(--warn); }
.context-note { margin: 10px 0; color: var(--text-3); font-size: 10px; line-height: 1.6; }
.task-attachments { margin: 12px 0; }.task-attachments > span { color: var(--text-3); font-size: 10px; }.task-attachments > div { display: flex; align-items: center; gap: 8px; margin-top: 7px; padding: 8px 9px; border-radius: 8px; background: var(--surface-2); }.task-attachments i { color: var(--brand-strong); font-style: normal; }.task-attachments p { min-width: 0; display: flex; flex: 1; align-items: center; justify-content: space-between; gap: 10px; margin: 0; }.task-attachments b { min-width: 0; overflow: hidden; color: var(--text-2); font-size: 10px; font-weight: 500; text-overflow: ellipsis; white-space: nowrap; }.task-attachments small { flex-shrink: 0; color: var(--text-3); font-size: 9px; }
.step-copy details { margin-top: 5px; }.step-copy summary { color: var(--brand-strong); font-size: 9px; cursor: pointer; }.step-result { margin: 6px 0 0; padding: 9px; border-radius: 7px; background: var(--surface-2); color: var(--text-2); font-size: 10px; line-height: 1.65; white-space: pre-wrap; }
.task-result { margin: 4px 0 15px; padding: 13px; border-radius: 10px; background: color-mix(in srgb, var(--ok) 5%, var(--surface-2)); }.task-result h3 { margin: 0 0 7px; font-size: 12px; }.task-result p { max-height: 260px; margin: 0; overflow: auto; color: var(--text-2); font-size: 11px; line-height: 1.75; white-space: pre-wrap; overflow-wrap: anywhere; }
.evidence { margin: 12px 0; border-top: 1px solid var(--wb-line); border-bottom: 1px solid var(--wb-line); }.evidence summary { display: flex; align-items: center; gap: 8px; padding: 11px 0; color: var(--text-2); font-size: 10px; cursor: pointer; list-style: none; }.evidence summary b { color: var(--text-3); font-size: 9px; font-weight: 400; }.evidence summary i { margin-left: auto; font-style: normal; }.evidence[open] summary i { transform: rotate(180deg); }.event-list { max-height: 240px; overflow: auto; padding-bottom: 8px; }.event-list > div { display: grid; grid-template-columns: 36px 64px 1fr; gap: 6px; padding: 5px 0; font-size: 9px; }.event-list time { color: var(--text-3); font-variant-numeric: tabular-nums; }.event-list span { color: var(--brand-strong); }.event-list p { margin: 0; color: var(--text-3); overflow-wrap: anywhere; }
.authorize-box { display: flex; align-items: center; gap: 10px; margin-top: 14px; padding: 12px; border: 1px solid color-mix(in srgb, var(--brand) 20%, var(--line)); border-radius: 11px; background: var(--brand-weak); }.authorize-icon { width: 28px; height: 28px; display: grid; place-items: center; flex-shrink: 0; border-radius: 50%; background: var(--surface); color: var(--brand-strong); }.authorize-box > div { flex: 1; }.authorize-box b { font-size: 11px; }.authorize-box p { margin: 3px 0 0; color: var(--text-2); font-size: 9px; line-height: 1.5; }.authorize-box .btn { flex-shrink: 0; height: 32px; padding-inline: 12px; font-size: 10px; }
.running-note { display: flex; align-items: center; gap: 8px; margin-top: 14px; padding: 11px; border-radius: 9px; background: var(--surface-2); color: var(--text-2); font-size: 10px; line-height: 1.5; }.spinner { width: 14px; height: 14px; display: inline-block; flex-shrink: 0; border: 1.5px solid color-mix(in srgb, var(--brand) 22%, transparent); border-top-color: var(--brand); border-radius: 50%; animation: spin .8s linear infinite; }
.review-box { margin-top: 14px; padding: 13px; border: 1px solid color-mix(in srgb, var(--brand) 22%, var(--line)); border-radius: 11px; background: color-mix(in srgb, var(--brand-weak) 45%, var(--surface)); }.review-box h3 { margin: 0; font-size: 12px; }.review-box p { margin: 5px 0 10px; color: var(--text-2); font-size: 10px; line-height: 1.6; }.review-box textarea { width: 100%; min-height: 62px; padding: 8px; resize: vertical; border: 1px solid var(--line); border-radius: 8px; outline: none; background: var(--surface); font-size: 10px; }.review-box textarea:focus { border-color: var(--brand); }.review-box > div { display: flex; justify-content: flex-end; gap: 7px; margin-top: 9px; }.review-box .btn { height: 31px; font-size: 10px; }
.detail-foot { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-top: 15px; padding-top: 11px; border-top: 1px solid var(--wb-line); color: var(--text-3); font-size: 9px; }.detail-foot button { padding: 3px 0; border: none; background: transparent; color: var(--text-3); font-size: 9px; }.detail-foot button:hover { color: var(--warn); }.detail-placeholder { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px; padding: 30px; color: var(--text-3); font-size: 10px; text-align: center; }
@keyframes spin { to { transform: rotate(360deg); } }
@media (max-width: 1180px) { .ledger-grid { grid-template-columns: minmax(270px, .8fr) minmax(420px, 1.3fr); }.task-workspace { grid-template-columns: 1fr; }.task-list { flex-direction: row; padding: 0 0 10px; overflow-x: auto; border-right: none; border-bottom: 1px solid var(--wb-line); }.task-list-item { min-width: 165px; }.task-detail { padding: 16px 2px 2px; } }
@media (max-width: 900px) { .work-head { align-items: flex-start; }.work-summary { gap: 10px; padding: 9px 12px; }.work-summary b { font-size: 15px; }.ledger-grid { grid-template-columns: 1fr; }.task-workspace { grid-template-columns: minmax(155px, .62fr) minmax(280px, 1.4fr); }.task-list { flex-direction: column; padding: 0 12px 0 0; overflow: visible; border-right: 1px solid var(--wb-line); border-bottom: none; }.task-list-item { min-width: 0; }.task-detail { padding: 3px 4px 3px 18px; } }
@media (max-width: 620px) { .work-head { flex-direction: column; gap: 14px; }.work-summary { width: 100%; justify-content: space-around; }.work-title p:last-child { max-width: 270px; }.ledger { padding: 16px; }.task-workspace { grid-template-columns: 1fr; }.task-list { flex-direction: row; padding: 0 0 10px; overflow-x: auto; border-right: none; border-bottom: 1px solid var(--wb-line); }.task-list-item { min-width: 165px; }.task-detail { padding: 16px 2px 2px; }.todo-actions { opacity: 1; }.authorize-box { flex-wrap: wrap; }.authorize-box .btn { width: 100%; }.approval-item { flex-wrap: wrap; }.approval-item > div { flex-basis: 100%; }.event-list > div { grid-template-columns: 36px 1fr; }.event-list p { grid-column: 2; } }
@media (prefers-reduced-motion: reduce) { .spinner { animation-duration: 2s; }.progress-track span, .todo-actions { transition: none; } }
</style>
