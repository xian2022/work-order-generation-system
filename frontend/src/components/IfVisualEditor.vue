<template>
  <div class="ife">
    <div v-if="!isIf" class="ife-none">
      当前公式不是 IF 条件分支。切换到「条件分支」编辑前，请先用令牌编辑器构造一个以 IF 开头的公式。
      <el-button size="small" style="margin-left:8px" @click="$emit('convert')">把当前公式包成 IF(条件, 结果, 0)</el-button>
    </div>
    <template v-else>
      <div class="ife-desc">满足条件即取对应结果，自上而下判断；都不满足取「否则」。</div>
      <div class="ife-head">
        <span class="col c-no">#</span>
        <span class="col c-cond">条件（属性 运算符 值）</span>
        <span class="col c-res">结果</span>
        <span class="col c-op"></span>
      </div>
      <div v-for="(b, i) in branches" :key="i" class="ife-row">
        <span class="col c-no">{{ i + 1 }}</span>
        <div class="col c-cond cond-groups">
          <el-select v-model="b.attr" size="small" filterable placeholder="属性" class="cond-attr">
            <el-option v-for="a in attrOptions" :key="a.cell" :label="a.semantic" :value="a.cell" />
          </el-select>
          <el-select v-model="b.op" size="small" class="cond-op">
            <el-option v-for="o in cmpOps" :key="o" :label="o" :value="o" />
          </el-select>
          <el-input v-model="b.val" size="small" class="cond-val" placeholder="值" />
        </div>
        <div class="col c-res">
          <el-select v-model="b.resultType" size="small" class="res-type">
            <el-option label="数值" value="num" />
            <el-option label="属性" value="attr" />
          </el-select>
          <el-input v-if="b.resultType === 'num'" v-model="b.result" size="small" class="res-val" placeholder="结果值" />
          <el-select v-else v-model="b.result" size="small" filterable class="res-val" placeholder="属性">
            <el-option v-for="a in attrOptions" :key="a.cell" :label="a.semantic" :value="'@' + a.cell" />
          </el-select>
        </div>
        <div class="col c-op">
          <el-button link type="danger" size="small" @click="removeBranch(i)">删</el-button>
        </div>
      </div>
      <div class="ife-row else-row">
        <span class="col c-no">否则</span>
        <div class="col c-cond muted">以上条件都不满足时</div>
        <div class="col c-res">
          <el-select v-model="elseType" size="small" class="res-type">
            <el-option label="数值" value="num" />
            <el-option label="属性" value="attr" />
          </el-select>
          <el-input v-if="elseType === 'num'" v-model="elseVal" size="small" class="res-val" />
          <el-select v-else v-model="elseVal" size="small" filterable class="res-val">
            <el-option v-for="a in attrOptions" :key="a.cell" :label="a.semantic" :value="'@' + a.cell" />
          </el-select>
        </div>
        <div class="col c-op"></div>
      </div>
      <div class="ife-actions">
        <el-button size="small" @click="addBranch">+ 加分支</el-button>
        <el-button size="small" type="primary" plain @click="apply">应用到公式</el-button>
        <span class="preview mono">{{ preview }}</span>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import api from '../api'

const props = defineProps<{ expr: string; tree: any[] }>()
const emit = defineEmits<{ (e: 'update:expr', v: string): void; (e: 'convert'): void }>()

interface Branch { attr: string; op: string; val: string; resultType: string; result: string }
const cmpOps = ['<=', '>=', '<', '>', '=', '<>']
const isIf = ref(false)
const branches = ref<Branch[]>([])
const elseType = ref('num')
const elseVal = ref('0')
const attrOptions = ref<{ cell: string; semantic: string }[]>([])

const flatAttrs = computed(() => {
  const out: { cell: string; semantic: string }[] = []
  const walk = (nodes: any[]) => nodes.forEach(n => {
    if (n.leaf) out.push({ cell: n.cell, semantic: n.semantic })
    else if (n.children) walk(n.children)
  })
  walk(props.tree || [])
  return out
})
watch(flatAttrs, (v) => { attrOptions.value = v }, { immediate: true })

function parseValueToken(tokens: any[]): { type: string; value: string } {
  if (!tokens.length) return { type: 'num', value: '0' }
  if (tokens.length === 1 && tokens[0].type === 'num') return { type: 'num', value: tokens[0].value }
  if (tokens.length === 1 && tokens[0].type === 'str') return { type: 'num', value: tokens[0].value }
  if (tokens.length === 1 && tokens[0].type === 'ref') return { type: 'attr', value: '@' + tokens[0].value }
  // 复合表达式：用其左侧属性 + 值近似拆解（复杂条件请回到令牌编辑器）
  const ref = tokens.find(t => t.type === 'ref')
  const num = tokens.find(t => t.type === 'num')
  if (ref && num) return { type: 'attr', value: '@' + ref.value }
  return { type: 'num', value: '0' }
}

async function load(expr: string) {
  const res = await api.post('/formula/if-decompose', { expr })
  if (!res.data.is_if) { isIf.value = false; return }
  isIf.value = true
  branches.value = res.data.branches.map((b: any) => {
    const condTokens = b.condition || []
    const attr = condTokens.find((t: any) => t.type === 'ref')
    const op = condTokens.find((t: any) => t.type === 'op')
    const num = condTokens.find((t: any) => t.type === 'num')
    const rv = parseValueToken(b.result || [])
    return {
      attr: attr ? attr.value : (flatAttrs.value[0]?.cell || ''),
      op: op ? op.value : '<=',
      val: num ? num.value : '0',
      resultType: rv.type, result: rv.value,
    }
  })
  const ev = parseValueToken(res.data.else || [])
  elseType.value = ev.type; elseVal.value = ev.value
}
watch(() => props.expr, (v) => { if (v) load(v) }, { immediate: true })

function attrVal(v: string) { return v.startsWith('@') ? v.slice(1) : v }
const preview = computed(() => {
  const parts = branches.value.map(b => `IF(${b.attr}${b.op}${b.val},${b.resultType === 'attr' ? attrVal(b.result) : b.result},`)
  return '=' + parts.join('') + (elseType.value === 'attr' ? attrVal(elseVal.value) : elseVal.value) + ')'.repeat(parts.length || 0)
})

function addBranch() { branches.value.push({ attr: attrOptions.value[0]?.cell || '', op: '<=', val: '0', resultType: 'num', result: '0' }) }
function removeBranch(i: number) { branches.value.splice(i, 1) }
async function apply() {
  const payload = {
    branches: branches.value.map(b => ({
      condition: [
        { type: 'ref', value: b.attr },
        { type: 'op', value: b.op },
        { type: 'num', value: b.val },
      ],
      result: b.resultType === 'attr'
        ? [{ type: 'ref', value: attrVal(b.result) }]
        : [{ type: 'num', value: b.result }],
    })),
    else_tokens: elseType.value === 'attr'
      ? [{ type: 'ref', value: attrVal(elseVal.value) }]
      : [{ type: 'num', value: elseVal.value }],
  }
  const res = await api.post('/formula/if-compose', payload)
  emit('update:expr', res.data.expr)
}
</script>

<style scoped>
.ife-none { padding: 16px; color: #e6a23c; font-size: 12px; line-height: 1.8; }
.ife-desc { font-size: 12px; color: #8a94a6; margin-bottom: 10px; }
.ife-head, .ife-row { display: grid; grid-template-columns: 40px minmax(0, 1.6fr) minmax(0, 1fr) 44px; gap: 8px; align-items: center; }
.ife-head { font-size: 11px; color: #a0a9b8; padding: 0 4px 6px; }
.ife-row { padding: 6px 4px; border-top: 1px solid #eef1f6; }
.col { min-width: 0; }
.c-no { font-size: 12px; color: #8a94a6; text-align: center; }
.cond-groups { display: flex; gap: 4px; }
.cond-attr { flex: 1; min-width: 0; }
.cond-op { width: 70px; }
.cond-val { width: 80px; }
.res-type { width: 72px; }
.res-val { width: calc(100% - 80px); margin-left: 4px; }
.muted { color: #b0b8c6; font-size: 12px; }
.ife-actions { margin-top: 12px; display: flex; align-items: center; gap: 8px; }
.preview { color: #6b7688; font-size: 11px; word-break: break-all; }
</style>
