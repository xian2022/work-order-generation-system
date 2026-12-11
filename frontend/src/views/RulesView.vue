<template>
  <div>
    <h1 class="page-title">规则台</h1>
    <p class="page-desc">按对象维度维护计算逻辑：每条规则说明「哪个输出属性，由哪些属性，怎么算出来」。所有规则作为一个全局版本，改动后保存为新版本生效。</p>

    <div class="card">
      <el-row :gutter="10" align="middle">
        <el-col :span="14">
          <el-tag type="primary" effect="dark">当前 v{{ version?.version_no }}</el-tag>
          <span class="tip">{{ version?.note }}</span>
        </el-col>
        <el-col :span="10" style="text-align:right">
          <el-button @click="goFormulaVersions"><el-icon><Clock /></el-icon> 公式版本</el-button>
          <el-button @click="goCoeffVersions"><el-icon><Coin /></el-icon> 系数版本</el-button>
          <el-button type="primary" @click="saveNewVersion"><el-icon><Plus /></el-icon> 保存为新版本</el-button>
        </el-col>
      </el-row>
    </div>

    <div class="card">
      <div class="section-head">
        <span>对象规则列表（{{ filteredRules.length }} 条）</span>
        <div class="head-tools">
          <el-select v-model="kindFilter" size="small" style="width:130px" placeholder="全部类型" clearable>
            <el-option label="直接引用" value="直接引用" />
            <el-option label="条件判断" value="条件判断" />
            <el-option label="公式计算" value="公式计算" />
          </el-select>
          <el-input v-model="filter" placeholder="筛选属性名/计算逻辑" clearable size="small" style="width:230px" />
        </div>
      </div>
      <el-table :data="filteredRules" height="620" size="small" border row-key="cell">
        <el-table-column label="输出属性" width="210" fixed>
          <template #default="{ row }">
            <div class="out-label">{{ row.output.label }}<span v-if="row.output.unit" class="unit"> ({{ row.output.unit }})</span></div>
            <div class="out-key">{{ row.output.section }} · {{ row.output.key }}</div>
          </template>
        </el-table-column>
        <el-table-column label="类型" width="92">
          <template #default="{ row }">
            <el-tag size="small" :type="kindType(row.kind)">{{ row.kind }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="依赖的属性（对象字段）" min-width="300">
          <template #default="{ row }">
            <div class="deps-wrap">
              <el-tooltip v-for="d in row.deps" :key="d.cell" placement="top" :content="d.key">
                <span class="dep-chip" :class="'dep-' + d.kind">{{ d.label }}</span>
              </el-tooltip>
              <span v-if="!row.deps.length" class="muted">—</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="计算逻辑（语义化）" min-width="420">
          <template #default="{ row }">
            <div class="expr" @click="openEdit(row)">
              <span v-if="row.kind === '直接引用'" class="expr-direct">← {{ row.expr_semantic }}</span>
              <span v-else>{{ row.expr_semantic }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="编辑" width="70" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openEdit(row)">编辑</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <!-- 编辑公式弹窗：令牌化语义编辑器 -->
    <el-dialog v-model="editDialog" :title="`编辑规则 · ${editRow?.output?.label || ''}`" width="1080px" top="4vh">
      <template v-if="editRow">
        <div class="edit-meta">
          <div><b>输出属性：</b>{{ editRow.output.section }} · {{ editRow.output.label }}</div>
          <div class="muted">存储单元格 {{ editRow.cell }}（内部使用，界面按对象维度展示）</div>
        </div>
        <el-tabs v-model="editMode" class="edit-tabs">
          <el-tab-pane label="令牌编辑（通用）" name="token">
            <FormulaTokenEditor :key="editRow.cell" :cell="editRow.cell" :expr="editExpr" :output-label="outputName(editRow)" @update:expr="onExprUpdate" />
          </el-tab-pane>
          <el-tab-pane label="IF 可视化分支" name="if">
            <div style="display:flex;gap:8px;align-items:center;margin-bottom:8px;font-size:12px;color:#8a94a6">
              当前公式：<code class="mono-inline">{{ editExpr }}</code>
            </div>
            <IfVisualEditor :expr="editExpr" :tree="formulaTree" @update:expr="onExprUpdate" @convert="wrapAsIf" />
          </el-tab-pane>
        </el-tabs>
      </template>
      <template #footer>
        <el-button @click="editDialog = false">取消</el-button>
        <el-button type="primary" @click="applyEdit">应用修改</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Clock, Coin, Plus } from '@element-plus/icons-vue'
import api from '../api'
import FormulaTokenEditor from '../components/FormulaTokenEditor.vue'
import IfVisualEditor from '../components/IfVisualEditor.vue'

const router = useRouter()
const version = ref<any>(null)
const rules = ref<any[]>([])
const editedRules = ref<any[]>([])
const filter = ref('')
const kindFilter = ref('')
const editDialog = ref(false)
const editRow = ref<any>(null)
const editExpr = ref('')
const dirty = ref(false)
const editMode = ref('token')
const formulaTree = ref<any[]>([])

const filteredRules = computed(() => {
  let list = editedRules.value
  if (kindFilter.value) list = list.filter(r => r.kind === kindFilter.value)
  if (filter.value) {
    const kw = filter.value.toLowerCase()
    list = list.filter(r =>
      (r.output?.label || '').toLowerCase().includes(kw) ||
      (r.expr_semantic || '').toLowerCase().includes(kw) ||
      (r.expr || '').toLowerCase().includes(kw) ||
      r.deps?.some((d: any) => (d.label || '').toLowerCase().includes(kw))
    )
  }
  return list
})

function kindType(k: string) {
  return k === '直接引用' ? 'info' : k === '条件判断' ? 'warning' : 'success'
}

async function load() {
  try { formulaTree.value = (await api.get('/formula/tree')).data.groups } catch { /* ignore */ }
  const v = await api.get('/versions/current')
  version.value = v.data
  const ov = await api.get('/rules/object-view')
  rules.value = ov.data.rules
  // 语义视图与可编辑规则按 cell 对齐
  const exprMap = new Map(v.data.rules.map((r: any) => [r.cell, r.expr]))
  editedRules.value = ov.data.rules.map((r: any) => ({ ...r, expr: exprMap.get(r.cell) || r.expr }))
  dirty.value = false
}
onMounted(load)

function openEdit(row: any) {
  editRow.value = row
  editExpr.value = row.expr
  editMode.value = row.kind === '条件判断' ? 'if' : 'token'
  editDialog.value = true
}

function onExprUpdate(v: string) { editExpr.value = v }
function outputName(row: any) { return row?.output?.label || row?.output?.key || '' }

function wrapAsIf() {
  // 把当前公式包成 IF(当前公式>0, 当前公式, 0) 的初始结构，供可视化继续编辑
  editExpr.value = `=IF(${editExpr.value.replace(/^=/, '')}>0,1,0)`
}

async function applyEdit() {
  if (!editRow.value) return
  // 保存前先做一次服务端校验，校验通过才应用
  try {
    const res = await api.post('/formula/validate', { cell: editRow.value.cell, expr: editExpr.value })
    if (!res.data.ok) {
      ElMessage.error('公式校验未通过：' + res.data.errors.join('；'))
      return
    }
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || '校验请求失败')
    return
  }
  const target = editedRules.value.find(r => r.cell === editRow.value.cell)
  if (!target) return
  target.expr = editExpr.value
  try {
    const parsed = await api.post('/formula/parse', { expr: editExpr.value })
    target.expr_semantic = parsed.data.semantic
    target.deps = (parsed.data.tokens || [])
      .filter((t: any) => t.type === 'ref' && t.value !== editRow.value.cell)
      .map((t: any) => ({ cell: t.value, label: t.display || t.value, kind: t.refKind || 'unknown', key: t.semantic || t.value }))
  } catch { /* 语义展示失败不影响保存 */ }
  dirty.value = true
  dirty.value = true
  editDialog.value = false
  ElMessage.success('已修改（未保存），点「保存为新版本」生效')
}

async function saveNewVersion() {
  try {
    // 规则台改的是 expr，组装成后端期望的 {cell, expr, deps, label} 结构
    const rulesRaw = editedRules.value.map(r => ({
      cell: r.cell,
      expr: r.expr,
      deps: (r.deps || []).map((d: any) => d.cell),
      label: r.output?.label || '',
    }))
    await api.post('/versions', { rules: rulesRaw, coeffs: version.value.coeffs, note: `对象规则编辑 ${new Date().toLocaleString('zh-CN')}` })
    ElMessage.success('已保存为新版本，并设为当前')
    load()
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || e.message)
  }
}

function goFormulaVersions() { router.push('/formula-versions') }
function goCoeffVersions() { router.push('/coeff-versions') }
</script>

<style scoped>
.tip { color: #8a94a6; font-size: 13px; margin-left: 12px; }
.section-head { display:flex;justify-content:space-between;align-items:center;font-weight:600;color:#2b3446;margin-bottom:14px; }
.head-tools { display:flex;gap:8px; }
.out-label { color:#2b3446; font-weight:600; font-size:13px; }
.out-label .unit { font-weight:400; color:#9aa3b2; font-size:11px; }
.out-key { color:#a0a9b8; font-size:11px; margin-top:2px; }
.deps-wrap { display:flex;flex-wrap:wrap;gap:4px; }
.dep-chip { display:inline-block;padding:1px 7px;border-radius:10px;font-size:11px;line-height:18px;background:#eef2f8;color:#5a6a85; }
.dep-input { background:#e8f3ff;color:#2b7bd8; }
.dep-output { background:#eaf7ee;color:#2f9e5f; }
.dep-coefficient { background:#fff2e0;color:#d98a1f; }
.dep-constant { background:#f2f0f8;color:#8a72b8; }
.expr { font-family: ui-monospace, Menlo, Consolas, monospace; font-size:12px; color:#3b4658; cursor:pointer; line-height:1.5; }
.expr:hover { color:#2b7bd8; }
.expr-direct { color:#8a94a6; }
.muted { color:#b0b8c6; }
.edit-meta { line-height:1.9; font-size:13px; }
.semantic-box { background:#f6f8fc;border:1px solid #e5eaf2;border-radius:6px;padding:12px;font-size:13px;line-height:1.7;color:#3b4658;word-break:break-all; }
.edit-tip { color:#e6a23c;font-size:12px;margin-top:10px; }
.mono-inline { font-family: ui-monospace, Menlo, Consolas, monospace; color:#6b7688; }
.edit-tabs :deep(.el-tabs__content) { overflow: visible; }
</style>
