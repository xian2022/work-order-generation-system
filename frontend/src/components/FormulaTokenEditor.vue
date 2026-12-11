<template>
  <div class="fte">
    <div class="fte-grid">
      <!-- 左：属性树 -->
      <div class="fte-tree">
        <div class="fte-label">可选属性（点击插入到光标处）</div>
        <el-input v-model="treeFilter" size="small" placeholder="搜索属性名" clearable class="fte-search" />
        <el-tree
          :data="filteredTree" :props="treeProps" node-key="id" :height="300"
          :default-expanded-keys="expandedKeys" :filter-node-method="filterNode"
          ref="treeRef" @node-click="onNodeClick" highlight-current
        >
          <template #default="{ data }">
            <span class="tree-node">
              <span class="tn-label">{{ data.label }}</span>
              <span v-if="data.leaf" class="tn-value" :title="data.semantic">
                {{ data.value !== null && data.value !== undefined && data.value !== '' ? data.value : '—' }}
              </span>
              <el-tooltip v-if="data.leaf" :content="data.semantic" placement="top">
                <span class="tn-path">{{ shortSemantic(data.semantic) }}</span>
              </el-tooltip>
            </span>
          </template>
        </el-tree>
      </div>

      <!-- 右：公式编辑 -->
      <div class="fte-main">
        <div class="fte-label">公式（语义令牌 · 点击令牌可删除）</div>
        <div class="expr-strip" :class="{ invalid: !validState }" @click.self="caretEnd">
          <template v-for="(t, i) in tokens" :key="i">
            <span v-if="t.type === 'ref'" class="tok ref" :class="'k-' + (t.refKind || 'input')"
              @click="removeAt(i)" :title="'单元格 ' + t.value + (t.unit ? ' · ' + t.unit : '')">
              {{ t.display || t.semantic }}<span v-if="t.unit" class="tok-unit">{{ t.unit }}</span>
            </span>
            <span v-else-if="t.type === 'func'" class="tok func" @click="removeAt(i)" :title="'函数 ' + t.value">{{ t.value }}</span>
            <span v-else-if="t.type === 'op'" class="tok op" @click="removeAt(i)">{{ displayOp(t.value) }}</span>
            <span v-else-if="t.type === 'num'" class="tok num" @click="removeAt(i)">{{ t.value }}</span>
            <span v-else-if="t.type === 'str'" class="tok str" @click="removeAt(i)">"{{ t.value }}"</span>
            <span v-else class="tok sym" @click="removeAt(i)">{{ t.value }}</span>
          </template>
          <span v-if="!tokens.length" class="expr-empty">从左侧属性树点选，或用下方按钮插入</span>
        </div>

        <div class="toolbar">
          <el-button size="small" v-for="op in ops" :key="op.v" @click="appendOp(op.v)">{{ op.t }}</el-button>
          <el-divider direction="vertical" />
          <el-input-number v-model="numInput" size="small" :controls="false" placeholder="数字"
            style="width:80px" @keyup.enter="appendNum" />
          <el-button size="small" @click="appendNum">插入数字</el-button>
          <el-divider direction="vertical" />
          <el-button size="small" v-for="f in funcs" :key="f" @click="appendFunc(f)">{{ f }}</el-button>
          <el-divider direction="vertical" />
          <el-button size="small" @click="appendToken('lparen', '(')">(</el-button>
          <el-button size="small" @click="appendToken('rparen', ')')">)</el-button>
          <el-button size="small" @click="appendToken('comma', ',')">,</el-button>
          <el-divider direction="vertical" />
          <el-button size="small" type="danger" plain @click="tokens = []">清空</el-button>
          <el-button size="small" @click="undo" :disabled="!history.length">撤销</el-button>
        </div>

        <div class="raw-row">
          <span class="raw-tag">存储公式</span>
          <code class="raw-expr">{{ cellExpr }}</code>
        </div>

        <el-alert v-if="validateMsg" :title="validateMsg" :type="validState ? 'success' : 'error'"
          :closable="false" show-icon class="val-alert" />

        <!-- 试算 -->
        <div class="trial">
          <div class="trial-head">
            <span>公式试算（给标签赋值验证）</span>
            <el-button size="small" type="primary" plain @click="runValidate">校验公式</el-button>
            <el-button size="small" type="primary" @click="runTrial" :disabled="!validState">试算</el-button>
          </div>
          <div v-if="trialRefs.length" class="trial-block">
            <div class="trial-sublabel">入参（公式引用的属性）</div>
            <div class="trial-grid">
              <div v-for="r in trialRefs" :key="r.value" class="trial-item">
                <span class="ti-label" :title="r.semantic">{{ r.semantic }}</span>
                <el-input v-model="trialValues[r.value]" size="small" class="ti-input" />
              </div>
            </div>
          </div>
          <div v-else class="muted trial-hint">校验通过后会列出公式引用的属性，在这里赋值试算。</div>
          <div v-if="trialResult" class="trial-block">
            <div class="trial-sublabel">结果</div>
            <div v-if="trialResult.ok" class="trial-result">
              <span class="res-name">{{ outputLabel || ('单元格 ' + cell) }}</span>
              <span class="res-eq">=</span>
              <b class="res-value">{{ fmt(trialResult.value) }}</b>
              <span v-if="formulaChanged" class="delta">原公式结果 {{ fmt(trialResult.before) }}</span>
            </div>
            <div v-else class="trial-result err">{{ trialResult.errors?.join('；') }}</div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import api from '../api'

const props = defineProps<{ cell: string; expr: string; outputLabel?: string }>()
const emit = defineEmits<{ (e: 'update:expr', v: string): void }>()
const originalExpr = ref('')

interface Tok { type: string; value: string; display?: string; semantic?: string; refKind?: string; unit?: string; defaultValue?: any; [k: string]: any }
const tokens = ref<Tok[]>([])
const history = ref<Tok[][]>([])
const tree = ref<any[]>([])
const treeFilter = ref('')
const treeRef = ref<any>(null)
const treeProps = { children: 'children', label: 'label' }
const expandedKeys = ref<string[]>([])
const numInput = ref<number | undefined>(undefined)
const validState = ref(false)
const validateMsg = ref('')
const trialRefs = ref<Tok[]>([])
const trialValues = ref<Record<string, any>>({})
const trialResult = ref<any>(null)

const ops = [
  { v: '+', t: '+' }, { v: '-', t: '−' }, { v: '*', t: '×' }, { v: '/', t: '÷' },
  { v: '^', t: '^' }, { v: '<=', t: '≤' }, { v: '>=', t: '≥' }, { v: '<>', t: '≠' }, { v: '=', t: '=' },
]
const funcs = ['IF', 'ABS', 'ROUND', 'MAX', 'MIN', 'SUM']

const filteredTree = computed(() => tree.value)
watch(treeFilter, (v) => treeRef.value?.filter(v))

function filterNode(value: string, data: any) {
  if (!value) return true
  return (data.label || '').includes(value) || (data.semantic || '').includes(value)
}
function shortSemantic(s: string) { return s && s.length > 22 ? s.slice(0, 22) + '…' : (s || '') }
function displayOp(v: string) { return ({ '*': '×', '/': '÷', '-': '−', '<=': '≤', '>=': '≥', '<>': '≠' } as any)[v] || v }
function fmt(v: any) { return v === null || v === undefined ? '—' : (typeof v === 'number' ? Math.round(v * 1e6) / 1e6 : v) }
const formulaChanged = computed(() => cellExpr.value.replace(/\s/g, '') !== originalExpr.value.replace(/\s/g, ''))

const cellExpr = computed(() => {
  const body = tokens.value.map((t) => {
    if (t.type === 'ref') return t.value
    if (t.type === 'lparen') return '('
    if (t.type === 'rparen') return ')'
    if (t.type === 'comma') return ','
    if (t.type === 'str') return `"${t.value}"`
    return t.value
  }).join('')
  return '=' + body
})

function snapshot() { history.value.push(tokens.value.map((t) => ({ ...t }))) }
function undo() { const prev = history.value.pop(); if (prev) tokens.value = prev }
function resetValidation() { validState.value = false; validateMsg.value = ''; trialResult.value = null }
function caretEnd() { /* 简化：始终追加到末尾 */ }

function appendToken(type: string, value: string) {
  snapshot()
  tokens.value.push({ type, value })
  emitUpdate(); resetValidation()
}
function appendOp(v: string) { appendToken('op', v) }
function appendNum() {
  if (numInput.value === undefined || numInput.value === null) return
  appendToken('num', String(numInput.value))
  numInput.value = undefined
}
function appendFunc(f: string) {
  snapshot()
  tokens.value.push({ type: 'func', value: f }, { type: 'lparen', value: '(' }, { type: 'rparen', value: ')' })
  emitUpdate(); resetValidation()
}
function removeAt(i: number) { snapshot(); tokens.value.splice(i, 1); emitUpdate(); resetValidation() }
function onNodeClick(data: any) {
  if (!data.leaf) return
  snapshot()
  tokens.value.push({
    type: 'ref', value: data.cell, display: data.semantic, semantic: data.semantic,
    refKind: data.kind, unit: data.unit || '', defaultValue: data.value,
  })
  emitUpdate(); resetValidation()
}
function emitUpdate() { emit('update:expr', cellExpr.value) }

async function loadTokens(expr: string) {
  const res = await api.post('/formula/parse', { expr })
  tokens.value = res.data.tokens
  if (!originalExpr.value) originalExpr.value = expr
}
async function runValidate() {
  const res = await api.post('/formula/validate', { cell: props.cell, expr: cellExpr.value })
  validState.value = res.data.ok
  validateMsg.value = res.data.ok ? `校验通过 · 引用 ${res.data.refs.length} 个属性` : res.data.errors.join('；')
  if (res.data.ok) {
    const seen = new Set<string>()
    trialRefs.value = (res.data.tokens || []).filter((t: Tok) => {
      if (t.type !== 'ref' || t.refKind === 'static' || seen.has(t.value)) return false
      seen.add(t.value); return true
    })
    const vals: Record<string, any> = {}
    for (const r of trialRefs.value) vals[r.value] = r.defaultValue ?? ''
    trialValues.value = vals
    trialResult.value = null
  } else {
    trialRefs.value = []
  }
}
async function runTrial() {
  const res = await api.post('/formula/trial', { cell: props.cell, expr: cellExpr.value, values: trialValues.value })
  trialResult.value = res.data
}

onMounted(async () => {
  const res = await api.get('/formula/tree')
  tree.value = res.data.groups
  expandedKeys.value = res.data.groups.map((g: any) => g.id)
    .concat((res.data.groups || []).flatMap((r: any) => (r.children || []).map((g: any) => g.id)))
  await loadTokens(props.expr)
})
watch(() => props.expr, (v) => { if (v && v !== cellExpr.value) loadTokens(v) })
</script>

<style scoped>
.fte-grid { display: grid; grid-template-columns: 280px minmax(0, 1fr); gap: 16px; }
.fte-label { font-size: 12px; color: #8a94a6; margin-bottom: 8px; }
.fte-search { margin-bottom: 8px; }
.tree-node { display: flex; align-items: center; gap: 6px; width: 100%; font-size: 12px; min-width: 0; }
.tn-label { flex: 0 0 auto; }
.tn-value { color: #2b7bd8; font-size: 11px; max-width: 70px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tn-path { margin-left: auto; color: #b0b8c6; font-size: 10px; max-width: 70px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.expr-strip { min-height: 56px; padding: 10px; background: #f6f8fc; border: 1px solid #e5eaf2; border-radius: 8px;
  display: flex; flex-wrap: wrap; align-items: center; gap: 5px; line-height: 2; cursor: text; }
.expr-strip.invalid { border-color: #f0c2c2; }
.expr-empty { color: #b0b8c6; font-size: 12px; }
.tok { display: inline-flex; align-items: center; gap: 3px; padding: 2px 8px; border-radius: 6px; font-size: 12px;
  cursor: pointer; user-select: none; border: 1px solid transparent; line-height: 1.6; }
.tok:hover { filter: brightness(.94); text-decoration: line-through; }
.tok.ref.k-input { background: #e8f3ff; color: #2b7bd8; border-color: #c5e0ff; }
.tok.ref.k-output { background: #eaf7ee; color: #2f9e5f; border-color: #bfe6cd; }
.tok.ref.k-coefficient { background: #fff2e0; color: #d98a1f; border-color: #f5d9a8; }
.tok.ref.k-static, .tok.ref.k-unknown { background: #f2f0f8; color: #8a72b8; border-color: #ddd5ef; }
.tok-unit { font-size: 10px; opacity: .7; }
.tok.func { background: #fde8ec; color: #d0556b; font-weight: 600; }
.tok.op, .tok.sym { background: #eef1f6; color: #5a6a85; }
.tok.num { background: #f5f7fa; color: #3b4658; }
.tok.str { background: #f2f0f8; color: #8a72b8; }
.toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 4px; margin-top: 10px; }
.toolbar :deep(.el-divider--vertical) { margin: 0 4px; }
.raw-row { display: flex; align-items: center; gap: 8px; margin-top: 10px; font-size: 11px; }
.raw-tag { color: #a0a9b8; }
.raw-expr { font-family: ui-monospace, Menlo, Consolas, monospace; color: #6b7688; word-break: break-all; }
.val-alert { margin-top: 10px; }
.trial { margin-top: 14px; border-top: 1px solid #eef1f6; padding-top: 12px; }
.trial-head { display: flex; align-items: center; gap: 8px; font-size: 12px; font-weight: 600; color: #2b3446; }
.trial-head span { margin-right: auto; }
.trial-block { margin-top: 10px; }
.trial-sublabel { font-size: 11px; color: #a0a9b8; margin-bottom: 6px; }
.trial-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.trial-item { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.ti-label { font-size: 11px; color: #6b7688; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ti-input { width: 100%; }
.muted { color: #b0b8c6; font-size: 12px; }
.trial-hint { margin-top: 10px; }
.trial-result { padding: 9px 12px; border-radius: 6px; font-size: 13px;
  background: #eaf7ee; color: #2f9e5f; display: flex; gap: 8px; align-items: baseline; flex-wrap: wrap; }
.trial-result.err { background: #fdecec; color: #c0392b; }
.trial-result .res-name { font-weight: 600; }
.trial-result .res-eq { color: #8a94a6; }
.trial-result .res-value { font-size: 15px; }
.trial-result .delta { color: #8a94a6; font-size: 12px; margin-left: 12px; }
</style>
