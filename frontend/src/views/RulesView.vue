<template>
  <div>
    <h1 class="page-title">规则台</h1>
    <p class="page-desc">按对象维度维护计算逻辑：每条规则说明「哪个输出属性，由哪些属性，怎么算出来」。所有规则作为一个全局版本，改动后保存为新版本生效。</p>

    <div class="card">
      <el-row :gutter="10" align="middle">
        <el-col :span="11">
          <el-tag type="primary" effect="dark">当前 v{{ version?.version_no }}</el-tag>
          <span class="tip">{{ version?.note }}</span>
        </el-col>
        <el-col :span="13" style="text-align:right">
          <el-tooltip content="下载官方公式模板（含 225 条公式与示例输入），改完公式后再导入" placement="bottom">
            <el-button @click="downloadFormulaTemplate" style="margin-right:8px">
              <el-icon><Document /></el-icon> 公式模板
            </el-button>
          </el-tooltip>
          <el-tooltip content="上传基于官方模板修改过公式的 Excel，先校验版式再解析差异、校验并升级版本" placement="bottom">
            <el-upload :auto-upload="false" :show-file-list="false" accept=".xlsx" :on-change="onRuleImportFile"
                       style="display:inline-block;margin-right:8px">
              <el-button :loading="importParsing"><el-icon><Upload /></el-icon> 导入 Excel 公式</el-button>
            </el-upload>
          </el-tooltip>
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

    <!-- Excel 公式导入预览 -->
    <el-dialog v-model="importDialog" title="导入 Excel 公式 · 差异预览" width="1060px" top="4vh">
      <template v-if="importInfo">
        <el-alert type="info" :closable="false" show-icon style="margin-bottom: 12px">
          <template #title>解析自 {{ importInfo.filename }}（基于当前 v{{ importInfo.base_version }}）</template>
          <template #default>
            仅提取当前 225 条规则格中有变化的公式，校验语法、引用与循环依赖；确认后保存为<strong>新的全局版本</strong>，历史版本完整保留。
            支持同步 Excel 中改动的系数格。
          </template>
        </el-alert>

        <div class="import-stats">
          <el-tag :type="importInfo.change_count ? 'warning' : 'info'">公式变更 {{ importInfo.change_count }} 条</el-tag>
          <el-tag v-if="importInfo.error_count" type="danger">校验未通过 {{ importInfo.error_count }} 条</el-tag>
          <el-tag v-else-if="importInfo.change_count" type="success">校验全部通过</el-tag>
          <el-tag v-if="importInfo.coeff_changes?.length" type="warning">系数变更 {{ importInfo.coeff_changes.length }} 项</el-tag>
        </div>

        <el-alert v-if="importInfo.error_count" type="error" :closable="false" show-icon
                  :title="`有 ${importInfo.error_count} 条公式未通过校验，请修正 Excel 后重新上传，暂不能升级版本`"
                  style="margin-bottom: 12px" />

        <el-table v-if="importInfo.change_count" :data="importInfo.changes" height="360" size="small" border>
          <el-table-column label="输出属性" width="190" fixed>
            <template #default="{ row }">
              <div class="out-label">{{ row.label }}</div>
              <div class="out-key">{{ row.cell }}</div>
            </template>
          </el-table-column>
          <el-table-column label="原计算逻辑（语义）" min-width="260">
            <template #default="{ row }"><div class="expr-muted">{{ row.old_semantic }}</div></template>
          </el-table-column>
          <el-table-column label="新计算逻辑（语义）" min-width="280">
            <template #default="{ row }">
              <el-tooltip :content="row.new_expr" placement="top">
                <div class="expr-new">{{ row.new_semantic }}</div>
              </el-tooltip>
            </template>
          </el-table-column>
          <el-table-column label="校验" width="180" fixed="right">
            <template #default="{ row }">
              <el-tag v-if="row.ok" size="small" type="success">通过</el-tag>
              <el-tooltip v-else :content="row.errors.join('；')" placement="top">
                <el-tag size="small" type="danger">错误</el-tag>
              </el-tooltip>
            </template>
          </el-table-column>
        </el-table>
        <el-empty v-else description="公式与当前版本一致，没有变化" :image-size="60" />

        <div v-if="importInfo.coeff_changes?.length" class="import-extra">
          <div class="extra-title">
            系数变化
            <el-checkbox v-model="syncCoeffs">一并同步到新版本</el-checkbox>
          </div>
          <el-table :data="importInfo.coeff_changes" size="small" border>
            <el-table-column prop="cell" label="单元格" width="100" />
            <el-table-column prop="label" label="系数" min-width="180" />
            <el-table-column prop="old" label="原值" width="120" />
            <el-table-column prop="new" label="新值" width="120" />
          </el-table>
        </div>

        <div v-if="importInfo.warnings?.length" class="extra-tip">
          {{ importInfo.warnings.join('；') }}
        </div>

        <div v-if="importInfo.removed?.length || importInfo.added?.length" class="extra-tip">
          检测到 {{ importInfo.removed?.length || 0 }} 个规则格在 Excel 中不再是公式、
          {{ importInfo.added?.length || 0 }} 个新增公式格；为安全起见本次不自动增删规则，仅处理已有 225 条规则格的内容变更。
        </div>

        <el-form label-width="90px" style="margin-top: 14px">
          <el-form-item label="版本备注">
            <el-input v-model="importNote" placeholder="留空则自动生成：导入 Excel 公式升级" />
          </el-form-item>
        </el-form>
      </template>
      <template #footer>
        <el-button @click="importDialog = false">取消</el-button>
        <el-button type="primary" :loading="importApplying"
                   :disabled="!importInfo || (importInfo.error_count > 0) || (!importInfo.change_count && (!importInfo.coeff_changes?.length || !syncCoeffs))"
                   @click="applyRuleImport">
          确认升级为新版本
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Clock, Coin, Document, Plus, Upload } from '@element-plus/icons-vue'
import api, { downloadBlob } from '../api'
import { saveWithDialog } from '../utils/save'
import { blobToBase64 } from '../utils/desktop'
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
const importDialog = ref(false)
const importParsing = ref(false)
const importApplying = ref(false)
const importInfo = ref<any>(null)
const importNote = ref('')
const syncCoeffs = ref(true)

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

async function downloadFormulaTemplate() {
  // 桌面版：另存为到用户指定目录
  const { handled } = await saveWithDialog('加工单公式模板.xlsx', async (path) => {
    const res = await api.get('/rules/import/template', { responseType: 'blob' })
    const b64 = await blobToBase64(res.data)
    const out = await api.post('/files/save-as', { path, content_b64: b64 })
    return out.data
  })
  if (handled) return

  try {
    const res = await api.get('/rules/import/template', { responseType: 'blob' })
    const cd = res.headers['content-disposition'] || ''
    const m = cd.match(/filename\*=UTF-8''([^;]+)/)
    const name = m ? decodeURIComponent(m[1]) : '加工单公式模板.xlsx'
    downloadBlob(res.data, name)
    ElMessage.success('已下载官方公式模板，改完公式后可点「导入 Excel 公式」')
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || e.message)
  }
}

async function onRuleImportFile(uploadFile: any) {
  importParsing.value = true
  try {
    const fd = new FormData()
    fd.append('file', uploadFile.raw)
    const res = await api.post('/rules/import/parse', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
    importInfo.value = res.data
    importNote.value = ''
    syncCoeffs.value = true
    importDialog.value = true
    if (!res.data.change_count && !res.data.coeff_changes?.length) {
      ElMessage.info('公式与当前版本一致，无需升级')
    }
  } catch (e: any) {
    const detail = e.response?.data?.detail || e.message
    if (typeof detail === 'string' && detail.includes('\n')) {
      ElMessageBox.alert(detail, 'Excel 格式校验未通过', {
        confirmButtonText: '知道了',
        customStyle: { whiteSpace: 'pre-wrap' },
      })
    } else {
      ElMessage.error(detail)
    }
  } finally {
    importParsing.value = false
  }
}

async function applyRuleImport() {
  if (!importInfo.value) return
  importApplying.value = true
  try {
    const res = await api.post('/rules/import/apply', {
      token: importInfo.value.token,
      note: importNote.value,
      sync_coeffs: syncCoeffs.value,
    })
    importDialog.value = false
    ElMessage.success(`已升级为 v${res.data.version_no}，应用 ${res.data.change_count} 条公式变更`)
    await load()
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || e.message)
  } finally {
    importApplying.value = false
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
.import-stats { display:flex; gap:8px; margin-bottom:12px; }
.expr-muted { color:#9aa3b2; font-family: ui-monospace, Menlo, Consolas, monospace; font-size:12px; line-height:1.5; }
.expr-new { color:#1f6feb; font-family: ui-monospace, Menlo, Consolas, monospace; font-size:12px; line-height:1.5; cursor:help; }
.import-extra { margin-top:14px; }
.extra-title { font-weight:600; color:#2b3446; font-size:13px; margin-bottom:8px; display:flex; align-items:center; gap:14px; }
.extra-tip { margin-top:10px; font-size:12px; color:#e6a23c; }
</style>
