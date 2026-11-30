<script setup>
import { Handle, Position } from '@vue-flow/core'

defineProps({
  id: String,
  data: { type: Object, default: () => ({}) },
  selected: Boolean
})
</script>

<template>
  <div class="workflow-node" :class="[data.nodeType, { selected, running: data.status === 'running', done: data.status === 'done' }]">
    <Handle v-if="data.nodeType !== 'trigger'" type="target" :position="Position.Left" />
    <span class="node-glyph">{{ data.meta?.glyph }}</span>
    <span class="node-copy"><b>{{ data.title }}</b><small>{{ data.meta?.title }}</small></span>
    <span v-if="data.status === 'done'" class="node-status">✓</span>
    <Handle v-if="data.nodeType !== 'answer'" type="source" :position="Position.Right" />
  </div>
</template>

<style scoped>
.workflow-node { position: relative; width: 216px; min-height: 72px; display: flex; align-items: center; gap: 10px; padding: 12px 13px; border: 1px solid #dcd6cf; border-radius: 11px; background: #fff; color: #2b2926; box-shadow: 0 3px 10px rgb(50 40 30 / 7%); font-family: "Microsoft YaHei", system-ui, sans-serif; cursor: grab; }
.workflow-node:active { cursor: grabbing; }
.workflow-node.selected { border-color: #d97745; box-shadow: 0 0 0 3px rgb(217 119 69 / 15%), 0 5px 16px rgb(50 40 30 / 9%); }
.workflow-node.trigger { border-color: #e7b18f; background: #fffaf6; }
.workflow-node.answer { border-color: #a8cbb7; background: #f8fcf9; }
.workflow-node.done { border-color: #74a88b; }
.node-glyph { width: 34px; height: 34px; display: grid; place-items: center; flex-shrink: 0; border-radius: 9px; background: #f6eee8; color: #b85f32; font-size: 11px; font-weight: 800; }
.agent .node-glyph { background: #eee9ff; color: #7656c8; }
.answer .node-glyph { background: #e8f4ed; color: #4e8a68; }
.node-copy { min-width: 0; flex: 1; }
.node-copy b { display: block; overflow: hidden; font-size: 12px; text-overflow: ellipsis; white-space: nowrap; }
.node-copy small { display: block; margin-top: 4px; color: #8a847d; font-size: 9px; }
.node-status { width: 18px; height: 18px; display: grid; place-items: center; border-radius: 50%; background: #e8f4ed; color: #4e8a68; font-size: 10px; font-weight: 700; }
.workflow-node :deep(.vue-flow__handle) { width: 10px; height: 10px; border: 2px solid #d97745; background: #fff; }
.workflow-node :deep(.vue-flow__handle-left) { left: -5px; }
.workflow-node :deep(.vue-flow__handle-right) { right: -5px; }
</style>
