<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import {
  listProviders, providerPresets, saveProvider, deleteProvider, defaultProvider, discoverModels, testModel
} from '../api.js'

const providers = ref([])
const presets = ref([])
const selectedId = ref(null)
const busy = ref('')
const notice = ref('')
const testResult = ref(null)
const draft = reactive(blank())
let noticeTimer

function blank(preset = {}) {
  return { name: '', base_url: '', api_key: '', models: [], default_model: '', is_default: false }
}
const current = computed(() => providers.value.find(item => item.id === selectedId.value) || null)
const modelsText = computed({
  get: () => (Array.isArray(draft.models) ? draft.models : []).join('\n'),
  set: value => { draft.models = value.split(/[\n,，]+/).map(item => item.trim()).filter(Boolean) }
})
const configuredCount = computed(() => providers.value.filter(item => item.has_key).length)

async function load() {
  ;[providers.value, presets.value] = await Promise.all([listProviders(), providerPresets()])
  if (!providers.value.some(item => item.id === selectedId.value)) {
    selectedId.value = (providers.value.find(item => item.is_default) || providers.value[0] || {}).id ?? null
    const item = providers.value.find(item => item.id === selectedId.value)
    if (item) select(item)
  }
}
function flash(text) {
  notice.value = text
  clearTimeout(noticeTimer)
  noticeTimer = setTimeout(() => { notice.value = '' }, 5000)
}
function select(item) {
  selectedId.value = item.id
  Object.assign(draft, { ...blank(), ...item, api_key: '', models: [...(item.models || [])] })
  testResult.value = null
}
function create(preset = {}) {
  selectedId.value = null
  Object.assign(draft, { ...blank(), name: preset.name || '', base_url: preset.base_url || '', models: [...(preset.models || [])] })
  testResult.value = null
}
async function save() {
  busy.value = 'save'
  try {
    const saved = await saveProvider({ ...draft, models: draft.models.filter(Boolean) }, selectedId.value)
    flash('供应商已保存，对话页可选择其中的模型。')
    await load()
    select(saved)
  } catch (error) { flash(error.message) }
  finally { busy.value = '' }
}
async function remove() {
  if (!current.value || busy.value) return
  if (current.value.deleteConfirm !== true) {
    current.value.deleteConfirm = true
    setTimeout(() => { if (current.value) current.value.deleteConfirm = false }, 4000)
    return
  }
  busy.value = 'delete'
  try {
    await deleteProvider(current.value.id)
    selectedId.value = null
    create()
    await load()
    flash('供应商已删除。')
  } catch (error) { flash(error.message) }
  finally { busy.value = '' }
}
async function makeDefault() {
  if (!current.value || busy.value) return
  busy.value = 'default'
  try { await defaultProvider(current.value.id); await load(); select(current.value); flash('已设为默认供应商。') }
  catch (error) { flash(error.message) }
  finally { busy.value = '' }
}
async function discover() {
  busy.value = 'discover'
  try {
    const result = await discoverModels({ base_url: draft.base_url, api_key: draft.api_key, provider_id: selectedId.value })
    draft.models = [...new Set([...draft.models, ...result.models])]
    flash(`已获取 ${result.models.length} 个模型。`)
  } catch (error) { flash(error.message) }
  finally { busy.value = '' }
}
async function test() {
  busy.value = 'test'
  testResult.value = null
  try {
    testResult.value = await testModel(draft.default_model, {
      llm_base_url: draft.base_url, llm_api_key: draft.api_key || undefined, provider_id: selectedId.value
    })
  } catch (error) { testResult.value = { ok: false, error: error.message } }
  finally { busy.value = '' }
}
onMounted(load)
</script>

<template>
  <section class="model-providers" aria-labelledby="model-provider-title">
    <header class="mp-head">
      <div><p class="eyebrow">BRING YOUR OWN MODEL</p><h3 id="model-provider-title">模型供应商</h3><p>自带 Key，连接你自己的模型。所有凭据仅保存在本机，不随演示数据分发。</p></div>
      <span class="mp-status">{{ configuredCount }} 个已配置 · {{ providers.length }} 个供应商</span>
    </header>
    <p v-if="notice" class="mp-notice" role="status">{{ notice }}</p>
    <div class="mp-layout">
      <aside class="mp-sidebar">
        <div class="mp-side-head"><b>我的供应商</b><button @click="create()">＋ 新建</button></div>
        <button v-for="item in providers" :key="item.id" class="mp-provider" :class="{ on: selectedId === item.id }" @click="select(item)">
          <span class="mp-logo">{{ item.name.slice(0, 1) }}</span><span><b>{{ item.name }}</b><small>{{ item.has_key ? 'Key 已配置' : '待填写 Key' }}</small></span><em v-if="item.is_default">默认</em>
        </button>
        <div v-if="!providers.length" class="mp-empty">还没有供应商，从右侧选择预设开始。</div>
        <div class="mp-presets"><b>快速添加</b><div><button v-for="preset in presets" :key="preset.key" :title="preset.docs" @click="create(preset)">{{ preset.name }}</button></div></div>
      </aside>
      <div class="mp-editor">
        <div class="mp-form-head"><div><h4>{{ current ? current.name : '连接新供应商' }}</h4><p>{{ current ? 'Key 留空保存时，会保留已有密钥。' : '选择预设或填写任意 OpenAI 兼容接口。' }}</p></div><span v-if="current?.is_default" class="mp-default">当前默认</span></div>
        <div class="mp-grid">
          <label><span>供应商名称</span><input v-model="draft.name" maxlength="60" placeholder="例如：我的 DeepSeek" /></label>
          <label><span>Base URL</span><input v-model="draft.base_url" maxlength="2000" placeholder="https://api.example.com/v1" /></label>
          <label class="wide"><span>API Key</span><input v-model="draft.api_key" type="password" autocomplete="off" :placeholder="current?.has_key ? '已保存密钥（输入可更换）' : 'sk-…'" /></label>
          <label><span>默认模型</span><input v-model="draft.default_model" maxlength="120" placeholder="例如：deepseek-chat" /></label>
          <label><span>设为默认</span><select v-model="draft.is_default"><option :value="false">否</option><option :value="true">是</option></select></label>
          <label class="wide"><span>可用模型 <small>每行一个；也可从接口拉取</small></span><textarea v-model="modelsText" rows="5" placeholder="deepseek-chat&#10;deepseek-reasoner" /></label>
        </div>
        <div class="mp-actions">
          <button class="btn btn-brand" :disabled="!!busy" @click="save">{{ busy === 'save' ? '保存中…' : '保存供应商' }}</button>
          <button class="btn" :disabled="!!busy" @click="discover">{{ busy === 'discover' ? '获取中…' : '获取模型列表' }}</button>
          <button class="btn" :disabled="!!busy" @click="test">{{ busy === 'test' ? '测试中…' : '测试当前模型连接' }}</button>
          <button v-if="current" class="btn" :disabled="!!busy || current.is_default" @click="makeDefault">设为默认</button>
          <button v-if="current" class="mp-delete" :disabled="!!busy" @click="remove">{{ current.deleteConfirm ? '再次点击确认删除' : '删除' }}</button>
        </div>
        <p v-if="testResult" class="mp-test" :class="{ ok: testResult.ok, bad: !testResult.ok }">{{ testResult.ok ? `连接成功 · ${testResult.model} · ${testResult.latency_ms} ms` : `连接失败：${testResult.error}` }}</p>
      </div>
    </div>
  </section>
</template>

<style scoped>
.model-providers { display: flex; flex-direction: column; gap: 15px; }
.mp-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 20px; }
.mp-head h3 { margin: 0; font-size: 22px; letter-spacing: -.025em; }.mp-head p:last-child { margin: 7px 0 0; color: var(--text-3); font-size: var(--text-xs); line-height: 1.7; }
.mp-status { flex-shrink: 0; padding: 6px 10px; border: 1px solid var(--line); border-radius: 999px; color: var(--text-3); font-size: 10px; }
.mp-notice { margin: 0; padding: 10px 13px; border-radius: 9px; background: var(--brand-weak); color: var(--brand-strong); font-size: var(--text-xs); }
.mp-layout { display: grid; grid-template-columns: 240px minmax(0, 1fr); border: 1px solid var(--line); border-radius: 14px; overflow: hidden; background: var(--surface); }
.mp-sidebar { padding: 16px; border-right: 1px solid var(--line); background: color-mix(in srgb, var(--surface-2) 60%, var(--surface)); }
.mp-side-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; }.mp-side-head b { font-size: var(--text-sm); }.mp-side-head button { border: none; background: transparent; color: var(--brand-strong); font-size: 11px; cursor: pointer; }
.mp-provider { width: 100%; display: flex; align-items: center; gap: 9px; padding: 10px; border: 1px solid transparent; border-radius: 10px; background: transparent; color: var(--text); text-align: left; cursor: pointer; }.mp-provider:hover { background: var(--surface-2); }.mp-provider.on { border-color: color-mix(in srgb, var(--brand) 25%, var(--line)); background: var(--surface); box-shadow: var(--shadow-1); }
.mp-logo { width: 30px; height: 30px; display: grid; place-items: center; flex-shrink: 0; border-radius: 9px; background: var(--brand-weak); color: var(--brand-strong); font-weight: 700; }.mp-provider > span:nth-child(2) { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 3px; }.mp-provider b { overflow: hidden; font-size: 12px; text-overflow: ellipsis; white-space: nowrap; }.mp-provider small { color: var(--text-3); font-size: 9px; }.mp-provider em { padding: 2px 5px; border-radius: 99px; background: var(--brand-weak); color: var(--brand-strong); font-size: 9px; font-style: normal; }
.mp-empty { padding: 20px 6px; color: var(--text-3); font-size: 11px; line-height: 1.7; }.mp-presets { margin-top: 22px; padding-top: 16px; border-top: 1px solid var(--line); }.mp-presets > b { font-size: 11px; }.mp-presets > div { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }.mp-presets button { padding: 5px 8px; border: 1px solid var(--line); border-radius: 999px; background: var(--surface); color: var(--text-2); font-size: 9px; cursor: pointer; }.mp-presets button:hover { border-color: var(--brand); color: var(--brand-strong); }
.mp-editor { min-width: 0; padding: 22px; }.mp-form-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; margin-bottom: 19px; }.mp-form-head h4 { margin: 0; font-size: 16px; }.mp-form-head p { margin: 5px 0 0; color: var(--text-3); font-size: 10px; }.mp-default { padding: 4px 8px; border-radius: 999px; background: var(--brand-weak); color: var(--brand-strong); font-size: 9px; }
.mp-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }.mp-grid label { display: flex; flex-direction: column; gap: 7px; min-width: 0; }.mp-grid label.wide { grid-column: 1 / -1; }.mp-grid label > span { font-size: 11px; font-weight: 600; }.mp-grid label small { color: var(--text-3); font-weight: 400; }.mp-grid input,.mp-grid select,.mp-grid textarea { width: 100%; padding: 9px 10px; border: 1px solid var(--line); border-radius: 8px; outline: none; background: var(--surface); color: var(--text); font: inherit; font-size: 12px; }.mp-grid textarea { resize: vertical; line-height: 1.65; }.mp-grid input:focus,.mp-grid select:focus,.mp-grid textarea:focus { border-color: var(--brand); box-shadow: 0 0 0 3px color-mix(in srgb, var(--brand) 8%, transparent); }
.mp-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 19px; }.mp-actions .btn { min-height: 34px; font-size: 11px; }.mp-delete { margin-left: auto; border: none; background: transparent; color: var(--warn); font-size: 10px; cursor: pointer; }.mp-test { margin: 13px 0 0; font-size: 11px; }.mp-test.ok { color: var(--ok); }.mp-test.bad { color: var(--warn); }
@media (max-width: 820px) { .mp-layout { grid-template-columns: 1fr; }.mp-sidebar { border-right: none; border-bottom: 1px solid var(--line); }.mp-grid { grid-template-columns: 1fr; }.mp-grid label.wide { grid-column: auto; }.mp-head { flex-direction: column; gap: 10px; } }
</style>
