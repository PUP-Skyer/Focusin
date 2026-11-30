<script setup>
import { computed, markRaw, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { MarkerType, VueFlow } from '@vue-flow/core'
import { Background } from '@vue-flow/background'
import { Controls } from '@vue-flow/controls'
import { MiniMap } from '@vue-flow/minimap'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'
import WorkflowCanvasNode from './WorkflowCanvasNode.vue'
import { get } from '../api.js'

const props = defineProps({
  embedded: { type: Boolean, default: false },
  workflow: { type: Object, default: null },
  templates: { type: Array, default: () => [] },
  busy: { type: String, default: '' },
  runResult: { type: Object, default: null }
})
const emit = defineEmits(['close', 'save'])

const NODE_TYPES = {
  trigger: { title: '流程开始', glyph: '▶', desc: '手动或定时启动整个流程', group: '基础节点', fixed: true, fields: [
    { key: 'mode', label: '触发方式', type: 'select', options: [['manual', '手动触发'], ['schedule', '定时触发']] }
  ] },
  agent: { title: '智能体步骤', glyph: 'AI', desc: '让智能体处理上游资料并生成结果', group: '执行步骤', fields: [
    { key: 'goal', label: '任务目标', type: 'textarea', placeholder: '描述这一步要完成什么，例如：整理资料并给出三条结论' },
    { key: 'model', label: '模型', type: 'model', placeholder: '跟随系统默认模型' },
    { key: 'reasoning_effort', label: '思考强度', type: 'select', options: [['low', '快速'], ['medium', '标准'], ['high', '深入']] }
  ] },
  messages: { title: '消息检索', glyph: '✉', desc: '只读取你手动订阅的群聊', group: '数据来源', fields: [
    { key: 'query', label: '关键词', placeholder: '留空读取重点消息' }
  ] },
  knowledge: { title: '知识检索', glyph: '▤', desc: '检索本地文档与已同步知识库', group: '数据来源', fields: [
    { key: 'query', label: '关键词', placeholder: '例如：项目资料' }
  ] },
  schedule: { title: '日程读取', glyph: '◷', desc: '读取近期日程与待确认事项', group: '数据来源', fields: [] },
  filter: { title: '条件筛选', glyph: '◇', desc: '按关键词过滤上游结果', group: '逻辑处理', fields: [
    { key: 'keyword', label: '包含关键词', placeholder: '留空则全部保留' }
  ] },
  answer: { title: '最终答案', glyph: '✓', desc: '指定最终展示给用户的结果', group: '输出节点', fixed: true, fields: [
    { key: 'title', label: '答案标题', placeholder: '例如：研究结论' }
  ] },
  summary: { title: '结果汇总', glyph: '≡', desc: '整理上游结果并保留真实来源', group: '输出节点', fields: [
    { key: 'title', label: '汇总标题', placeholder: '例如：研究结论' }
  ] },
  draft: { title: '保存草稿', glyph: '✎', desc: '只保存草稿，不自动发送', group: '输出节点', fields: [
    { key: 'title', label: '草稿标题', placeholder: '例如：回复草稿' }
  ] }
}

const form = reactive({ name: '', description: '' })
const nodes = ref([])
const edges = ref([])
const selectedId = ref('')
const libraryTab = ref('nodes')
const libraryQuery = ref('')
const libraryOpen = ref(false)
const paletteCollapsed = ref(false)
const compactLayout = ref(window.innerWidth <= 900)
const inspectorCollapsed = ref(compactLayout.value)
const validationErrors = ref([])
const dirty = ref(false)
const loading = ref(true)
const models = ref([])
const flowInstance = ref(null)
const canvasShell = ref(null)
const runPanelOpen = ref(false)
const paletteDrag = ref(null)
const dragGhost = ref({ visible: false, x: 0, y: 0, type: '' })

const selected = computed(() => nodes.value.find(node => node.id === selectedId.value) || null)
const paletteExpanded = computed(() => compactLayout.value ? libraryOpen.value : !paletteCollapsed.value)
const inspectorExpanded = computed(() => !inspectorCollapsed.value)
const selectedMeta = computed(() => selected.value ? NODE_TYPES[selected.value.data.nodeType] : null)
const nodeGroups = computed(() => {
  const query = libraryQuery.value.trim().toLowerCase()
  const groups = {}
  for (const [type, meta] of Object.entries(NODE_TYPES)) {
    if (type === 'trigger') continue
    if (query && !`${meta.title} ${meta.desc}`.toLowerCase().includes(query)) continue
    ;(groups[meta.group] ||= []).push({ type, ...meta })
  }
  return groups
})
const filteredTemplates = computed(() => {
  const query = libraryQuery.value.trim().toLowerCase()
  return props.templates.filter(item => !query || `${item.name} ${item.description}`.toLowerCase().includes(query))
})
const viewport = ref({ x: 0, y: 0, zoom: 1 })

function blankGraph() {
  return {
    name: '', description: '',
    nodes: [
      { id: 'start', type: 'trigger', title: '手动触发', config: { mode: 'manual' }, x: 80, y: 220 },
      { id: 'answer', type: 'answer', title: '最终答案', config: { title: '最终答案' }, x: 920, y: 220 }
    ],
    edges: []
  }
}

function toFlowNode(node) {
  return {
    id: node.id,
    type: 'workflow',
    position: { x: Number(node.x) || 0, y: Number(node.y) || 0 },
    data: {
      nodeType: node.type,
      meta: NODE_TYPES[node.type],
      title: node.title || NODE_TYPES[node.type]?.title || node.type,
      config: { ...(node.config || {}) },
      status: 'idle'
    }
  }
}

function toFlowEdge(edge, index) {
  return {
    id: edge.id || `edge-${edge.source}-${edge.target}-${index}`,
    source: edge.source,
    target: edge.target,
    type: 'smoothstep',
    animated: false,
    markerEnd: { type: MarkerType.ArrowClosed, color: '#d97745', width: 18, height: 18 },
    style: { stroke: '#d97745', strokeWidth: 1.8 }
  }
}

function loadGraph(graph, shouldFit = true) {
  loading.value = true
  const value = graph || blankGraph()
  form.name = value.name || ''
  form.description = value.description || ''
  nodes.value = (value.nodes || []).map(toFlowNode)
  edges.value = (value.edges || []).map(toFlowEdge)
  selectedId.value = nodes.value.find(node => node.data.nodeType === 'trigger')?.id || nodes.value[0]?.id || ''
  viewport.value = value.viewport && Number.isFinite(Number(value.viewport.zoom))
    ? { x: Number(value.viewport.x) || 0, y: Number(value.viewport.y) || 0, zoom: Math.max(0.25, Math.min(2, Number(value.viewport.zoom))) }
    : { x: 0, y: 0, zoom: 1 }
  validationErrors.value = []
  nextTick(() => {
    loading.value = false
    dirty.value = false
    if (shouldFit && flowInstance.value) {
      if (value.viewport) flowInstance.value.setViewport(viewport.value)
      else flowInstance.value.fitView({ padding: 0.22, duration: 0 })
    }
  })
}

watch(() => props.workflow, value => loadGraph(value), { immediate: true })
watch([nodes, edges, form], () => { if (!loading.value) dirty.value = true }, { deep: true })
watch(() => props.runResult, result => {
  if (!result) return
  const graphNodes = result.graph?.nodes || []
  const statusById = new Map(graphNodes.map(node => [node.id, result.steps?.find(step => step.name === node.title)?.status || 'done']))
  nodes.value.forEach(node => { node.data.status = statusById.get(node.id) || 'idle' })
  edges.value.forEach(edge => { edge.animated = true })
  runPanelOpen.value = true
})

function togglePalette() {
  if (compactLayout.value) {
    libraryOpen.value = !libraryOpen.value
    paletteCollapsed.value = !libraryOpen.value
    if (libraryOpen.value) inspectorCollapsed.value = true
    return
  }
  paletteCollapsed.value = !paletteCollapsed.value
}

function toggleInspector() {
  if (compactLayout.value) {
    inspectorCollapsed.value = false
    libraryOpen.value = false
    return
  }
  inspectorCollapsed.value = !inspectorCollapsed.value
}

function selectNode(id) {
  selectedId.value = id
  if (compactLayout.value) {
    libraryOpen.value = false
    inspectorCollapsed.value = false
  }
}

function flowPosition(clientX, clientY) {
  if (flowInstance.value?.screenToFlowCoordinate) return flowInstance.value.screenToFlowCoordinate({ x: clientX, y: clientY })
  const rect = canvasShell.value?.getBoundingClientRect()
  return { x: clientX - (rect?.left || 0), y: clientY - (rect?.top || 0) }
}

function addNodeAt(type, position) {
  const meta = NODE_TYPES[type]
  if (!meta) return
  if (meta.fixed && nodes.value.some(node => node.data.nodeType === type)) {
    selectNode(nodes.value.find(node => node.data.nodeType === type).id)
    return
  }
  if (nodes.value.length >= 24) {
    validationErrors.value = ['工作流最多支持 24 个节点。']
    return
  }
  const rect = canvasShell.value?.getBoundingClientRect()
  const fallback = flowPosition((rect?.left || 0) + (rect?.width || 800) / 2, (rect?.top || 0) + (rect?.height || 500) / 2)
  const id = `${type}-${Date.now().toString(36)}`
  const config = type === 'trigger' ? { mode: 'manual' }
    : type === 'agent' ? { goal: '', model: '', reasoning_effort: 'medium' } : {}
  nodes.value.push({
    id, type: 'workflow', position: position || { x: fallback.x - 100, y: fallback.y - 35 },
    data: { nodeType: type, meta, title: meta.title, config, status: 'idle' }
  })
  selectedId.value = id
  if (compactLayout.value) {
    libraryOpen.value = false
    inspectorCollapsed.value = false
  }
}

function addNode(type) {
  addNodeAt(type)
}

function removeNode(id) {
  const node = nodes.value.find(item => item.id === id)
  if (node && NODE_TYPES[node.data.nodeType]?.fixed) return
  nodes.value = nodes.value.filter(item => item.id !== id)
  edges.value = edges.value.filter(edge => edge.source !== id && edge.target !== id)
  if (selectedId.value === id) selectedId.value = ''
}

function startPaletteDrag(event, type) {
  if (event.button !== 0) return
  paletteDrag.value = { type, x: event.clientX, y: event.clientY, moved: false }
}

function movePaletteDrag(event) {
  if (!paletteDrag.value) return
  if (Math.hypot(event.clientX - paletteDrag.value.x, event.clientY - paletteDrag.value.y) > 6) paletteDrag.value.moved = true
  dragGhost.value = { visible: paletteDrag.value.moved, x: event.clientX, y: event.clientY, type: paletteDrag.value.type }
}

function endPaletteDrag(event) {
  if (!paletteDrag.value) return
  const drag = paletteDrag.value
  paletteDrag.value = null
  dragGhost.value.visible = false
  if (drag.moved) addNodeAt(drag.type, flowPosition(event.clientX, event.clientY))
  else addNode(drag.type)
}

function onDrop(event) {
  event.preventDefault()
  const type = event.dataTransfer?.getData('application/focusin-node')
  if (type) addNodeAt(type, flowPosition(event.clientX, event.clientY))
}

function wouldCreateCycle(source, target) {
  const adjacency = new Map()
  edges.value.forEach(edge => {
    if (!adjacency.has(edge.source)) adjacency.set(edge.source, [])
    adjacency.get(edge.source).push(edge.target)
  })
  const pending = [target]
  const seen = new Set()
  while (pending.length) {
    const current = pending.pop()
    if (current === source) return true
    if (seen.has(current)) continue
    seen.add(current)
    pending.push(...(adjacency.get(current) || []))
  }
  return false
}

function isValidConnection(connection) {
  const source = nodes.value.find(node => node.id === connection.source)
  const target = nodes.value.find(node => node.id === connection.target)
  if (!source || !target || source.id === target.id) return false
  if (source.data.nodeType === 'answer' || target.data.nodeType === 'trigger') return false
  return !wouldCreateCycle(connection.source, connection.target)
}

function onConnect(connection) {
  if (!isValidConnection(connection)) {
    validationErrors.value = ['连线会形成循环，或连接到不允许的节点。']
    return
  }
  if (edges.value.some(edge => edge.source === connection.source && edge.target === connection.target)) return
  edges.value.push(toFlowEdge(connection, edges.value.length))
}

function onNodeDragStop() {
  dirty.value = true
}

function onMoveEnd() {
  if (flowInstance.value?.getViewport) viewport.value = flowInstance.value.getViewport()
  dirty.value = true
}

function autoLayout() {
  const trigger = nodes.value.find(node => node.data.nodeType === 'trigger')
  if (!trigger) return
  const children = new Map()
  const indegree = new Map(nodes.value.map(node => [node.id, 0]))
  edges.value.forEach(edge => {
    if (!children.has(edge.source)) children.set(edge.source, [])
    children.get(edge.source).push(edge.target)
    indegree.set(edge.target, (indegree.get(edge.target) || 0) + 1)
  })
  const levels = new Map([[trigger.id, 0]])
  const queue = [trigger.id]
  while (queue.length) {
    const current = queue.shift()
    for (const child of children.get(current) || []) {
      levels.set(child, Math.max(levels.get(child) || 0, (levels.get(current) || 0) + 1))
      indegree.set(child, indegree.get(child) - 1)
      if (indegree.get(child) === 0) queue.push(child)
    }
  }
  const columns = new Map()
  nodes.value.forEach(node => {
    const level = levels.get(node.id) ?? 0
    if (!columns.has(level)) columns.set(level, [])
    columns.get(level).push(node)
  })
  columns.forEach((column, level) => {
    column.forEach((node, index) => {
      node.position = { x: 70 + level * 290, y: 70 + index * 135 + Math.max(0, (4 - column.length) * 40) }
    })
  })
  nextTick(() => flowInstance.value?.fitView({ padding: 0.2, duration: 250 }))
}

function validateGraph() {
  const errors = []
  if (!form.name.trim()) errors.push('请填写工作流名称。')
  const triggers = nodes.value.filter(node => node.data.nodeType === 'trigger')
  if (triggers.length !== 1) errors.push('工作流必须且只能有一个“流程开始”节点。')
  if (nodes.value.length > 24) errors.push('工作流最多支持 24 个节点。')
  if (!triggers.length) return errors
  const ids = new Set(nodes.value.map(node => node.id))
  if (edges.value.some(edge => !ids.has(edge.source) || !ids.has(edge.target))) errors.push('存在无效连线。')
  const reachable = new Set()
  const pending = [triggers[0].id]
  while (pending.length) {
    const current = pending.pop()
    if (reachable.has(current)) continue
    reachable.add(current)
    edges.value.filter(edge => edge.source === current).forEach(edge => pending.push(edge.target))
  }
  const unreachable = nodes.value.filter(node => !reachable.has(node.id))
  if (unreachable.length) errors.push(`还有 ${unreachable.length} 个节点未连接到流程开始：${unreachable.slice(0, 3).map(node => node.data.title).join('、')}${unreachable.length > 3 ? ' 等' : ''}。`)
  const indegree = new Map(nodes.value.map(node => [node.id, 0]))
  const children = new Map(nodes.value.map(node => [node.id, []]))
  edges.value.forEach(edge => {
    indegree.set(edge.target, (indegree.get(edge.target) || 0) + 1)
    children.get(edge.source)?.push(edge.target)
  })
  const queue = nodes.value.filter(node => indegree.get(node.id) === 0).map(node => node.id)
  let visited = 0
  while (queue.length) {
    const current = queue.shift()
    visited += 1
    for (const child of children.get(current) || []) {
      indegree.set(child, indegree.get(child) - 1)
      if (indegree.get(child) === 0) queue.push(child)
    }
  }
  if (visited !== nodes.value.length) errors.push('工作流不能包含循环连线。')
  nodes.value.filter(node => node.data.nodeType === 'answer').forEach(node => {
    const incoming = edges.value.filter(edge => edge.target === node.id)
    if (incoming.length !== 1) errors.push(`“${node.data.title}”需要且只能有一条上游连线。`)
  })
  return [...new Set(errors)]
}

function save(runAfter = false) {
  validationErrors.value = validateGraph()
  if (validationErrors.value.length) return
  const payload = {
    name: form.name.trim(), description: form.description.trim(),
    nodes: nodes.value.map(node => ({
      id: node.id, type: node.data.nodeType, title: node.data.title.trim() || NODE_TYPES[node.data.nodeType].title,
      config: { ...node.data.config }, x: Math.round(node.position.x), y: Math.round(node.position.y)
    })),
    edges: edges.value.map(edge => ({ source: edge.source, target: edge.target })),
    viewport: flowInstance.value?.getViewport ? flowInstance.value.getViewport() : viewport.value
  }
  emit('save', payload, runAfter, () => { dirty.value = false })
}

function requestClose() {
  if (props.busy) return false
  if (dirty.value && !window.confirm('工作流有未保存的修改，确定关闭吗？')) return false
  emit('close')
  return true
}
defineExpose({ requestClose })

function loadTemplate(template) {
  if (dirty.value && !window.confirm('载入模板会替换当前画布，确定继续吗？')) return
  loadGraph(template)
}

function onKeydown(event) {
  if (event.key === 'Escape') requestClose()
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
    event.preventDefault()
    save(false)
  }
}

function syncCompactLayout() {
  compactLayout.value = window.innerWidth <= 900
}

onMounted(async () => {
  syncCompactLayout()
  window.addEventListener('pointermove', movePaletteDrag)
  window.addEventListener('pointerup', endPaletteDrag)
  window.addEventListener('keydown', onKeydown)
  window.addEventListener('resize', syncCompactLayout)
  try {
    const catalog = await get('/models')
    models.value = catalog.models || []
  } catch { /* 模型列表不可用时仍可保存流程 */ }
})
onUnmounted(() => {
  window.removeEventListener('pointermove', movePaletteDrag)
  window.removeEventListener('pointerup', endPaletteDrag)
  window.removeEventListener('keydown', onKeydown)
  window.removeEventListener('resize', syncCompactLayout)
})
</script>

<template>
  <div class="builder-backdrop" :class="{ embedded }">
    <section class="workflow-builder" :class="{ embedded }" :role="embedded ? 'region' : 'dialog'" :aria-modal="embedded ? undefined : true" aria-label="工作流搭建器">
      <header class="builder-header">
        <div class="builder-title">
          <button class="icon-button" title="关闭" aria-label="关闭工作流搭建器" @click="requestClose">←</button>
          <span class="builder-mark">⬡</span>
          <div><input v-model="form.name" class="builder-name" maxlength="80" placeholder="未命名工作流" aria-label="工作流名称" /><small>工作流搭建 <i>·</i> {{ dirty ? '有未保存修改' : '已保存' }}</small></div>
        </div>
        <div class="builder-actions">
          <button class="toolbar-button panel-toggle" :class="{ active: paletteExpanded }" :title="paletteExpanded ? '收起节点库' : '展开节点库'" :aria-expanded="paletteExpanded" @click="togglePalette">▤ 节点库</button>
          <button class="toolbar-button panel-toggle" :class="{ active: inspectorExpanded }" :title="inspectorExpanded ? '收起节点设置' : '展开节点设置'" :aria-expanded="inspectorExpanded" @click="toggleInspector">⚙ 节点设置</button>
          <span class="toolbar-divider" />
          <button class="toolbar-button" :class="{ active: runPanelOpen }" @click="runPanelOpen = !runPanelOpen">运行记录</button>
          <button class="toolbar-button" @click="autoLayout">整理画布</button>
          <span class="toolbar-divider" />
          <button class="btn" :disabled="!!busy || !form.name.trim()" @click="save(false)">{{ busy === 'save' ? '保存中…' : '保存' }}</button>
          <button class="btn btn-brand" :disabled="!!busy || !form.name.trim()" @click="save(true)">{{ busy === 'save' ? '保存中…' : '保存并运行' }}</button>
        </div>
      </header>

      <div class="builder-subheader">
        <div><span class="status-dot" />本地工作流 <i>/</i> {{ form.name || '未命名工作流' }}</div>
        <p>从左侧拖入节点，连接节点右侧圆点到目标节点；所有读取沿用聚光订阅与知识权限。</p>
      </div>

      <div class="builder-body" :class="{ 'palette-collapsed': paletteCollapsed, 'inspector-collapsed': inspectorCollapsed }">
        <aside class="builder-palette" :class="{ 'mobile-open': libraryOpen }">
          <div class="palette-tabs">
            <button :class="{ active: libraryTab === 'nodes' }" @click="libraryTab = 'nodes'">节点库</button>
            <button :class="{ active: libraryTab === 'templates' }" @click="libraryTab = 'templates'">模板</button>
          </div>
          <label class="palette-search"><span>⌕</span><input v-model="libraryQuery" :placeholder="libraryTab === 'nodes' ? '搜索节点…' : '搜索模板…'" /></label>
          <div class="palette-scroll">
            <template v-if="libraryTab === 'nodes'">
              <section v-for="(items, group) in nodeGroups" :key="group" class="palette-group">
                <h3>{{ group }} <span>{{ items.length }}</span></h3>
                <button v-for="item in items" :key="item.type" class="palette-card" draggable="true"
                  @pointerdown="startPaletteDrag($event, item.type)" @dragstart="event => event.dataTransfer?.setData('application/focusin-node', item.type)">
                  <span class="palette-glyph" :class="item.type">{{ item.glyph }}</span>
                  <span><b>{{ item.title }}</b><small>{{ item.desc }}</small></span>
                  <i>＋</i>
                </button>
              </section>
              <p v-if="!Object.keys(nodeGroups).length" class="palette-empty">没有匹配的节点。</p>
            </template>
            <template v-else>
              <button v-for="template in filteredTemplates" :key="template.key" class="template-card" @click="loadTemplate(template)">
                <span>⬡</span><b>{{ template.name }}</b><small>{{ template.description }}</small><i>使用模板 →</i>
              </button>
              <p v-if="!filteredTemplates.length" class="palette-empty">没有匹配的模板。</p>
            </template>
          </div>
          <div class="palette-footer"><i />外发只起草，写入需审批</div>
        </aside>

        <main ref="canvasShell" class="builder-canvas" @dragover.prevent @drop="onDrop">
          <VueFlow ref="flowInstance" v-model:nodes="nodes" v-model:edges="edges" :node-types="{ workflow: markRaw(WorkflowCanvasNode) }"
            :default-viewport="viewport" :min-zoom="0.25" :max-zoom="2" fit-view-on-init
            :connection-line-style="{ stroke: '#d97745', strokeWidth: 2 }" @node-click="event => selectNode(event.node.id)"
            @connect="onConnect" :is-valid-connection="isValidConnection" @node-drag-stop="onNodeDragStop" @move-end="onMoveEnd">
            <Background :size="18" :gap="18" color="#d8d2cb" />
            <Controls position="bottom-left" show-interactive>
              <button class="flow-custom-control" title="整理画布" aria-label="整理画布" @click="autoLayout">⌗</button>
            </Controls>
            <MiniMap position="bottom-right" pannable zoomable :node-color="node => node.data?.nodeType === 'trigger' ? '#e58a55' : node.data?.nodeType === 'answer' ? '#5e9b7d' : '#c8c1b8'" />
          </VueFlow>

          <div v-if="!nodes.length" class="canvas-empty"><span>⬡</span><b>从左侧节点库添加第一步</b><p>点击节点，或按住拖到画布。</p></div>
          <div v-if="validationErrors.length" class="validation-panel">
            <div><b>保存前还需要处理</b><button @click="validationErrors = []">×</button></div>
            <ol><li v-for="error in validationErrors" :key="error">{{ error }}</li></ol>
          </div>
          <div v-if="runPanelOpen" class="run-panel">
            <header><div><span class="status-dot" /><b>运行记录</b><small>{{ runResult ? '最近一次运行' : '保存并运行后在这里查看步骤' }}</small></div><button @click="runPanelOpen = false">×</button></header>
            <template v-if="runResult">
              <p class="run-summary">{{ runResult.summary }}</p>
              <ol><li v-for="(step, index) in runResult.steps" :key="`${step.name}-${index}`"><span>{{ index + 1 }}</span><div><b>{{ step.name }}</b><small>{{ step.detail }}</small></div><i>完成</i></li></ol>
              <details v-if="runResult.data?.content"><summary>查看最终答案</summary><pre>{{ runResult.data.content }}</pre></details>
            </template>
            <p v-else class="run-empty">还没有运行记录。</p>
          </div>
        </main>

        <aside v-if="selected && selectedMeta" class="builder-inspector">
          <header><div><p>NODE SETTINGS</p><h3>{{ selectedMeta.title }}</h3></div><button v-if="!selectedMeta.fixed" class="text-btn danger" @click="removeNode(selected.id)">删除</button></header>
          <p class="inspector-desc">{{ selectedMeta.desc }}</p>
          <label>节点名称<input v-model="selected.data.title" maxlength="80" /></label>
          <label v-for="field in selectedMeta.fields" :key="field.key" :class="{ 'field-wide': field.type === 'textarea' }">
            {{ field.label }}
            <textarea v-if="field.type === 'textarea'" v-model="selected.data.config[field.key]" rows="7" maxlength="4000" :placeholder="field.placeholder" />
            <select v-else-if="field.type === 'select'" v-model="selected.data.config[field.key]"><option v-for="option in field.options" :key="option[0]" :value="option[0]">{{ option[1] }}</option></select>
            <select v-else-if="field.type === 'model'" v-model="selected.data.config[field.key]"><option value="">跟随系统默认模型</option><option v-for="model in models" :key="model.name" :value="model.name">{{ model.name }}</option></select>
            <input v-else v-model="selected.data.config[field.key]" maxlength="2000" :placeholder="field.placeholder" />
          </label>
          <div class="inspector-note"><b>执行边界</b><p>{{ selectedMeta.desc }}。智能体只能使用已授权工具；外发内容只起草，不代发。</p></div>
          <div v-if="selected.data.nodeType === 'trigger'" class="inspector-note"><b>加入自动化</b><p>选择“定时触发”后，可在自动化页面设置周期并绑定数字员工。</p></div>
          <div v-if="selected.data.nodeType === 'answer'" class="inspector-note"><b>最终输出</b><p>只连接一个上游节点。若有多路结果，请先通过智能体步骤或汇总节点合并。</p></div>
        </aside>
        <aside v-else class="builder-inspector inspector-empty"><span>⌗</span><b>选择一个节点</b><p>在画布上点选节点，即可配置任务目标、模型和执行参数。</p></aside>
      </div>
      <footer class="builder-statusbar"><span>{{ nodes.length }} 个节点 <i>·</i> {{ edges.length }} 条连线</span><span>Ctrl / ⌘ + S 保存 <i>·</i> 滚轮缩放 <i>·</i> 拖拽空白处平移</span></footer>
    </section>
    <div v-if="dragGhost.visible" class="palette-drag-ghost" :style="{ left: dragGhost.x + 14 + 'px', top: dragGhost.y + 14 + 'px' }">{{ NODE_TYPES[dragGhost.type]?.title }}</div>
  </div>
</template>

<style scoped>
.builder-backdrop { position: fixed; inset: 0; z-index: 100; display: grid; place-items: center; padding: 18px; background: rgb(28 24 20 / 52%); backdrop-filter: blur(7px); }
.workflow-builder { width: min(1600px, 100%); height: min(960px, 96vh); display: flex; flex-direction: column; overflow: hidden; border: 1px solid var(--line); border-radius: 16px; background: var(--surface); box-shadow: 0 28px 90px rgb(30 20 10 / 28%); }
.builder-backdrop.embedded { position: relative; inset: auto; z-index: auto; display: block; padding: 0; background: transparent; backdrop-filter: none; }.workflow-builder.embedded { width: 100%; height: clamp(620px,calc(100vh - 154px),880px); border-radius: 14px; box-shadow: var(--shadow-1); }
.builder-header { min-height: 66px; display: flex; align-items: center; justify-content: space-between; gap: 18px; padding: 10px 18px; border-bottom: 1px solid var(--line); background: var(--surface); }
.builder-title { min-width: 0; display: flex; align-items: center; gap: 10px; }.builder-title > div { min-width: 0; }.builder-mark { width: 34px; height: 34px; display: grid; place-items: center; flex-shrink: 0; border-radius: 10px; background: var(--brand); color: #fff; font-size: 18px; }.builder-name { width: min(330px, 28vw); padding: 2px 0; border: 0; outline: 0; background: transparent; color: var(--text); font: inherit; font-size: 16px; font-weight: 700; }.builder-name:focus { box-shadow: 0 1px 0 var(--brand); }.builder-title small { display: block; margin-top: 2px; color: var(--text-3); font-size: 10px; }.builder-title small i { margin: 0 5px; font-style: normal; }.icon-button { width: 30px; height: 30px; flex-shrink: 0; border: 1px solid var(--line); border-radius: 8px; background: var(--surface); color: var(--text-2); cursor: pointer; }.icon-button:hover { background: var(--surface-2); }
.builder-actions { display: flex; align-items: center; gap: 7px; }.toolbar-button { height: 32px; padding: 0 10px; border: 1px solid transparent; border-radius: 7px; background: transparent; color: var(--text-2); font-size: 11px; cursor: pointer; }.toolbar-button:hover,.toolbar-button.active { border-color: var(--line); background: var(--surface-2); color: var(--text); }.toolbar-divider { width: 1px; height: 22px; margin: 0 3px; background: var(--line); }.library-toggle { display: none; }
.builder-subheader { min-height: 36px; display: flex; align-items: center; justify-content: space-between; gap: 20px; padding: 0 20px; border-bottom: 1px solid var(--line); background: color-mix(in srgb, var(--brand-weak) 28%, var(--surface)); color: var(--text-2); font-size: 10px; }.builder-subheader > div { display: flex; align-items: center; gap: 7px; white-space: nowrap; }.builder-subheader i { color: var(--text-3); font-style: normal; }.builder-subheader p { margin: 0; overflow: hidden; color: var(--text-3); text-overflow: ellipsis; white-space: nowrap; }.status-dot { width: 6px; height: 6px; display: inline-block; flex-shrink: 0; border-radius: 50%; background: var(--ok); }
.builder-body { --palette-width: 236px; --inspector-width: 292px; position: relative; min-height: 0; flex: 1; display: grid; grid-template-columns: var(--palette-width) minmax(360px,1fr) var(--inspector-width); }
.builder-body.palette-collapsed { --palette-width: 0px; }.builder-body.inspector-collapsed { --inspector-width: 0px; }.builder-palette,.builder-inspector { min-width: 0; transition: opacity 120ms var(--ease-out); }.builder-body.palette-collapsed .builder-palette,.builder-body.inspector-collapsed .builder-inspector { visibility: hidden; border: 0; opacity: 0; pointer-events: none; }
.builder-palette { min-height: 0; display: flex; flex-direction: column; border-right: 1px solid var(--line); background: var(--surface); }.palette-tabs { display: grid; grid-template-columns: 1fr 1fr; gap: 4px; padding: 12px 12px 8px; }.palette-tabs button { height: 30px; border: 0; border-radius: 7px; background: transparent; color: var(--text-3); font-size: 11px; cursor: pointer; }.palette-tabs button.active { background: var(--brand-weak); color: var(--brand-strong); font-weight: 700; }.palette-search { height: 34px; display: flex; align-items: center; gap: 7px; margin: 0 12px 8px; padding: 0 10px; border: 1px solid var(--line); border-radius: 8px; background: var(--surface-2); color: var(--text-3); }.palette-search input { min-width: 0; flex: 1; border: 0; outline: 0; background: transparent; color: var(--text); font: inherit; font-size: 11px; }.palette-scroll { min-height: 0; flex: 1; overflow-y: auto; padding: 4px 10px 16px; scrollbar-width: thin; }.palette-group { margin-top: 14px; }.palette-group h3 { display: flex; justify-content: space-between; margin: 0 4px 7px; color: var(--text-3); font-size: 9px; font-weight: 600; letter-spacing: .06em; }.palette-group h3 span { font-variant-numeric: tabular-nums; }.palette-card { width: 100%; display: flex; align-items: center; gap: 9px; margin-bottom: 6px; padding: 9px; border: 1px solid var(--line); border-radius: 9px; background: var(--surface); color: var(--text); text-align: left; cursor: grab; transition: border-color var(--dur-1),background var(--dur-1),transform var(--dur-1); }.palette-card:hover { border-color: color-mix(in srgb,var(--brand) 55%,var(--line)); background: var(--brand-weak); transform: translateY(-1px); }.palette-card:active { cursor: grabbing; }.palette-glyph { width: 29px; height: 29px; display: grid; place-items: center; flex-shrink: 0; border-radius: 8px; background: var(--surface-2); color: var(--brand-strong); font-size: 10px; font-weight: 800; }.palette-glyph.agent { background: #eee9ff; color: #7656c8; }.palette-glyph.answer { background: #e8f4ed; color: #4e8a68; }.palette-card > span:nth-child(2) { min-width: 0; flex: 1; }.palette-card b { display: block; font-size: 11px; }.palette-card small { display: block; margin-top: 3px; overflow: hidden; color: var(--text-3); font-size: 9px; line-height: 1.4; text-overflow: ellipsis; white-space: nowrap; }.palette-card i { color: var(--brand); font-size: 13px; font-style: normal; }.template-card { width: 100%; display: flex; flex-direction: column; align-items: flex-start; margin-bottom: 8px; padding: 12px; border: 1px solid var(--line); border-radius: 10px; background: var(--surface); color: var(--text); text-align: left; cursor: pointer; }.template-card:hover { border-color: var(--brand); background: var(--brand-weak); }.template-card > span { color: var(--brand); font-size: 17px; }.template-card b { margin-top: 7px; font-size: 12px; }.template-card small { margin-top: 5px; color: var(--text-3); font-size: 10px; line-height: 1.55; }.template-card i { margin-top: 9px; color: var(--brand-strong); font-size: 9px; font-style: normal; }.palette-empty { padding: 20px 8px; color: var(--text-3); font-size: 10px; text-align: center; }.palette-footer { display: flex; align-items: center; gap: 6px; padding: 11px 14px; border-top: 1px solid var(--line); color: var(--text-3); font-size: 9px; }.palette-footer i { width: 6px; height: 6px; border-radius: 50%; background: var(--ok); }
.builder-canvas { position: relative; min-width: 0; min-height: 0; overflow: hidden; background: #f7f5f2; }.workflow-node { position: relative; width: 216px; min-height: 72px; display: flex; align-items: center; gap: 10px; padding: 12px 13px; border: 1px solid #dcd6cf; border-radius: 11px; background: #fff; color: #2b2926; box-shadow: 0 3px 10px rgb(50 40 30 / 7%); font-family: "Microsoft YaHei", system-ui, sans-serif; cursor: grab; }.workflow-node:active { cursor: grabbing; }.workflow-node.selected { border-color: #d97745; box-shadow: 0 0 0 3px rgb(217 119 69 / 15%),0 5px 16px rgb(50 40 30 / 9%); }.workflow-node.trigger { border-color: #e7b18f; background: #fffaf6; }.workflow-node.answer { border-color: #a8cbb7; background: #f8fcf9; }.workflow-node.done { border-color: #74a88b; }.node-glyph { width: 34px; height: 34px; display: grid; place-items: center; flex-shrink: 0; border-radius: 9px; background: #f6eee8; color: #b85f32; font-size: 11px; font-weight: 800; }.agent .node-glyph { background: #eee9ff; color: #7656c8; }.answer .node-glyph { background: #e8f4ed; color: #4e8a68; }.node-copy { min-width: 0; flex: 1; }.node-copy b { display: block; overflow: hidden; font-size: 12px; text-overflow: ellipsis; white-space: nowrap; }.node-copy small { display: block; margin-top: 4px; color: #8a847d; font-size: 9px; }.node-status { width: 18px; height: 18px; display: grid; place-items: center; border-radius: 50%; background: #e8f4ed; color: #4e8a68; font-size: 10px; font-weight: 700; }.workflow-node :deep(.vue-flow__handle) { width: 10px; height: 10px; border: 2px solid #d97745; background: #fff; }.workflow-node :deep(.vue-flow__handle-left) { left: -5px; }.workflow-node :deep(.vue-flow__handle-right) { right: -5px; }.flow-custom-control { width: 26px; height: 26px; display: grid; place-items: center; border: 1px solid var(--line); border-radius: 5px; background: var(--surface); color: var(--text-2); cursor: pointer; }
.builder-inspector { min-height: 0; overflow-y: auto; padding: 18px 16px; border-left: 1px solid var(--line); background: var(--surface); scrollbar-width: thin; }.builder-inspector header { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; }.builder-inspector header p { margin: 0; color: var(--text-3); font-size: 8px; letter-spacing: .12em; }.builder-inspector header h3 { margin: 5px 0 0; font-size: 17px; }.inspector-desc { margin: 10px 0 18px; color: var(--text-3); font-size: 10px; line-height: 1.6; }.builder-inspector label { display: flex; flex-direction: column; gap: 7px; margin-bottom: 14px; color: var(--text-2); font-size: 10px; font-weight: 600; }.builder-inspector input,.builder-inspector select,.builder-inspector textarea { width: 100%; padding: 9px 10px; border: 1px solid var(--line); border-radius: 8px; outline: 0; background: var(--surface); color: var(--text); font: inherit; font-weight: 400; resize: vertical; }.builder-inspector input:focus,.builder-inspector select:focus,.builder-inspector textarea:focus { border-color: var(--brand); box-shadow: 0 0 0 3px color-mix(in srgb,var(--brand) 10%,transparent); }.inspector-note { margin-top: 18px; padding: 11px 12px; border: 1px solid color-mix(in srgb,var(--brand) 12%,var(--line)); border-radius: 9px; background: color-mix(in srgb,var(--brand-weak) 42%,var(--surface)); }.inspector-note b { font-size: 10px; }.inspector-note p { margin: 5px 0 0; color: var(--text-3); font-size: 9px; line-height: 1.65; }.inspector-empty { display: flex; flex-direction: column; align-items: center; justify-content: center; color: var(--text-3); text-align: center; }.inspector-empty > span { margin-bottom: 12px; color: var(--brand); font-size: 30px; }.inspector-empty b { color: var(--text-2); font-size: 12px; }.inspector-empty p { max-width: 190px; margin: 7px 0 0; font-size: 10px; line-height: 1.6; }
.canvas-empty,.validation-panel,.run-panel { position: absolute; z-index: 5; border: 1px solid var(--line); border-radius: 12px; background: color-mix(in srgb,var(--surface) 94%,transparent); box-shadow: var(--shadow-2); backdrop-filter: blur(10px); }.canvas-empty { top: 50%; left: 50%; display: grid; place-items: center; width: 250px; padding: 26px; transform: translate(-50%,-50%); text-align: center; }.canvas-empty > span { color: var(--brand); font-size: 30px; }.canvas-empty b { margin-top: 10px; font-size: 12px; }.canvas-empty p { margin: 6px 0 0; color: var(--text-3); font-size: 10px; }.validation-panel { top: 14px; left: 14px; width: min(390px,calc(100% - 28px)); padding: 13px 14px; border-color: #e7c3a9; background: #fffaf5; }.validation-panel header,.validation-panel > div { display: flex; align-items: center; justify-content: space-between; }.validation-panel b { color: #9b512b; font-size: 11px; }.validation-panel button { border: 0; background: transparent; color: #9b512b; cursor: pointer; }.validation-panel ol { margin: 8px 0 0; padding-left: 18px; color: #7f5a43; font-size: 10px; line-height: 1.7; }.run-panel { right: 14px; bottom: 14px; width: min(410px,calc(100% - 28px)); max-height: 58%; overflow-y: auto; padding: 14px; }.run-panel header { display: flex; align-items: flex-start; justify-content: space-between; }.run-panel header > div { display: flex; align-items: center; gap: 7px; }.run-panel header b { font-size: 12px; }.run-panel header small { color: var(--text-3); font-size: 9px; }.run-panel header button { border: 0; background: transparent; color: var(--text-3); cursor: pointer; }.run-summary { margin: 12px 0; color: var(--text-2); font-size: 11px; line-height: 1.6; }.run-panel ol { margin: 0; padding: 0; list-style: none; }.run-panel li { display: flex; align-items: center; gap: 9px; padding: 8px 0; border-top: 1px solid var(--line); }.run-panel li > span { width: 21px; height: 21px; display: grid; place-items: center; flex-shrink: 0; border-radius: 50%; background: var(--brand-weak); color: var(--brand-strong); font-size: 9px; }.run-panel li > div { min-width: 0; flex: 1; }.run-panel li b { display: block; font-size: 10px; }.run-panel li small { display: block; margin-top: 2px; color: var(--text-3); font-size: 9px; }.run-panel li i { color: var(--ok); font-size: 9px; font-style: normal; }.run-panel details { margin-top: 10px; padding-top: 10px; border-top: 1px solid var(--line); }.run-panel summary { color: var(--brand-strong); font-size: 10px; cursor: pointer; }.run-panel pre { max-height: 180px; overflow: auto; margin: 9px 0 0; color: var(--text-2); font-family: inherit; font-size: 10px; line-height: 1.6; white-space: pre-wrap; }.run-empty { margin: 15px 0 3px; color: var(--text-3); font-size: 10px; }
.builder-statusbar { min-height: 28px; display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 0 16px; border-top: 1px solid var(--line); background: var(--surface); color: var(--text-3); font-size: 9px; }.builder-statusbar i { margin: 0 5px; font-style: normal; }.palette-drag-ghost { position: fixed; z-index: 200; padding: 8px 12px; border: 1px solid var(--brand); border-radius: 8px; background: var(--surface); color: var(--brand-strong); box-shadow: var(--shadow-2); font-size: 11px; pointer-events: none; }
.builder-canvas :deep(.vue-flow__controls) { box-shadow: var(--shadow-1); }.builder-canvas :deep(.vue-flow__minimap) { border: 1px solid var(--line); border-radius: 8px; overflow: hidden; background: var(--surface); }.builder-canvas :deep(.vue-flow__edge-path) { stroke-width: 1.8; }
@media (max-width: 1180px) { .builder-body { --palette-width: 210px; --inspector-width: 264px; }.builder-subheader p { display: none; }.toolbar-button { padding: 0 7px; } }
@media (max-width: 900px) { .builder-backdrop { padding: 0; }.workflow-builder { height: 100vh; border-radius: 0; }.builder-body { grid-template-columns: minmax(320px,1fr); }.builder-palette { position: absolute; top: 0; bottom: 0; left: 0; z-index: 12; width: 236px; transform: translateX(-102%); transition: transform 180ms var(--ease-out),opacity 120ms var(--ease-out); box-shadow: var(--shadow-2); }.builder-palette.mobile-open { transform: translateX(0); }.builder-inspector { position: absolute; top: 0; right: 0; bottom: 0; z-index: 11; width: 282px; transform: translateX(102%); transition: transform 180ms var(--ease-out),opacity 120ms var(--ease-out); box-shadow: var(--shadow-2); }.builder-body:not(.inspector-collapsed) .builder-inspector { transform: translateX(0); }.builder-name { width: min(260px,32vw); }.builder-statusbar span:last-child { display: none; } }
@media (max-width: 640px) { .builder-header { align-items: flex-start; flex-direction: column; gap: 8px; padding: 10px 12px; }.builder-title { width: 100%; }.builder-name { width: 55vw; }.builder-actions { width: 100%; flex-wrap: wrap; }.builder-actions .btn { flex: 1; }.builder-subheader { display: none; }.builder-inspector { width: min(300px,88vw); }.builder-statusbar { padding: 0 10px; }.toolbar-divider { display: none; } }
@media (max-width: 900px) { .workflow-builder.embedded { height: calc(100dvh - 112px); min-height: 560px; border-radius: 10px; } }
@media (max-width: 560px) { .workflow-tabs { width: 100%; }.workflow-tabs button { flex: 1; justify-content: center; padding-inline: 10px; } }
</style>
