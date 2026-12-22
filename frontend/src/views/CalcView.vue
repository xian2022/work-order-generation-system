<template>
  <div>
    <h1 class="page-title">录入与计算</h1>
    <p class="page-desc">填写数据源字段，后端按当前规则版本计算加工单。结果为业务含义展示，可导出 Excel 或保存为单据。</p>

    <div class="card toolbar">
      <el-button type="primary" @click="doCalculate" :loading="calculating">
        <el-icon><Cpu /></el-icon> 计算
      </el-button>
      <el-button @click="doPreview" :disabled="!hasResult">
        <el-icon><View /></el-icon> 预览 Excel
      </el-button>
      <el-tooltip content="桌面版会弹出保存对话框，自己选保存目录；保存后会显示文件完整路径" placement="bottom">
        <el-button @click="doExport" :disabled="!hasResult">
          <el-icon><Upload /></el-icon> 导出 Excel
        </el-button>
      </el-tooltip>
      <el-button @click="saveDialog = true">
        <el-icon><Select /></el-icon> 保存单据
      </el-button>
      <el-divider direction="vertical" />
      <el-tooltip content="回填历史数据：先校验是否官方模板版式，再读取右侧 AI:BI 的 129 个人工输入格，覆盖当前录入并自动重算" placement="bottom">
        <el-upload :auto-upload="false" :show-file-list="false" accept=".xlsx" :on-change="onImportFile">
          <el-button><el-icon><Download /></el-icon> 导入数据源</el-button>
        </el-upload>
      </el-tooltip>
      <el-tooltip content="下载官方同版式空白录入模板（含 225 条公式），桌面版可自选保存目录" placement="bottom">
        <el-button @click="downloadInputTemplate">
          <el-icon><Document /></el-icon> 录入模板
        </el-button>
      </el-tooltip>
      <el-button v-if="backup" @click="undoImport" type="warning" plain>
        <el-icon><RefreshLeft /></el-icon> 撤销导入
      </el-button>
      <span class="ver-tip">当前规则版本：v{{ currentVersion }}</span>
    </div>

    <!-- 数据源录入 -->
    <div class="card block">
      <div class="section-head">
        <span>数据源录入</span>
        <el-input v-model="fieldFilter" placeholder="搜索字段名称" clearable size="small" style="width: 220px" />
      </div>
      <el-collapse v-model="openGroups">
        <el-collapse-item v-for="g in groupedFields" :key="g.name" :name="g.name">
          <template #title>
            <span class="group-title">{{ g.name }} <el-tag size="small" type="info">{{ g.total }} 项</el-tag></span>
          </template>
          <div v-for="sub in g.sections" :key="sub.name" class="sub-section">
            <div v-if="sub.name" class="sub-title">{{ sub.name }} <span class="sub-count">{{ sub.fields.length }} 项</span></div>
            <el-row :gutter="12" class="field-grid">
              <el-col v-for="f in sub.fields" :key="f.cell" :xs="24" :sm="12" :md="8"
                      :lg="f.multiline ? 12 : 6" :xl="f.multiline ? 8 : 4">
                <div class="field-item" :class="{ wide: f.multiline }" :data-field-cell="f.cell">
                  <div class="field-label">{{ f.label }}</div>
                  <DictSelect
                    v-if="f.dictType"
                    :dict-type="f.dictType"
                    v-model="form[f.group][f.label]"
                    :placeholder="'请输入' + f.label"
                  />
                  <el-input
                    v-else-if="f.multiline"
                    v-model="form[f.group][f.label]"
                    type="textarea"
                    :rows="3"
                    :placeholder="'请输入' + f.label"
                  />
                  <el-input
                    v-else
                    v-model="form[f.group][f.label]"
                    :placeholder="(f.valueType === 'number' ? '请输入数值：' : '请输入') + f.label"
                    :error="!!fieldErrors[f.key]"
                    clearable
                    @input="onFieldInput(f)"
                  />
                  <div v-if="fieldErrors[f.key]" class="field-error">{{ fieldErrors[f.key] }}</div>
                </div>
              </el-col>
            </el-row>
          </div>
        </el-collapse-item>
      </el-collapse>
    </div>

    <!-- 计算结果 -->
    <div class="card block">
      <div class="section-head">
        <span>计算结果</span>
        <span>
          <el-tag v-if="hasResult" type="success" style="margin-right: 10px">{{ resultCount }} 项</el-tag>
          <el-input v-model="resultFilter" placeholder="筛选结果名称/数值" clearable size="small" style="width: 220px" />
        </span>
      </div>
      <div v-if="!hasResult" class="empty-result">
        <el-empty description="点击「计算」查看结果" :image-size="80" />
      </div>
      <div v-else>
        <div v-for="sec in resultSections" :key="sec.name" class="result-section">
          <div class="result-section-title">{{ sec.name }} <span class="result-count">{{ sec.items.length }} 项</span></div>
          <el-row :gutter="12" class="field-grid">
            <el-col v-for="item in sec.items" :key="item.cell" :xs="24" :sm="12" :md="8" :lg="6" :xl="4">
              <div class="result-item">
                <div class="result-label">{{ item.label }}</div>
                <div class="result-value">
                  {{ formatVal(item.value) }}
                  <span v-if="item.unit" class="result-unit">{{ item.unit }}</span>
                </div>
              </div>
            </el-col>
          </el-row>
        </div>
      </div>
    </div>

    <!-- Excel 在线预览 -->
    <el-dialog v-model="previewDialog" title="加工单预览" width="92%" top="2vh" class="preview-dialog">
      <div v-if="previewLoading" class="preview-loading">正在生成预览…</div>
      <div v-html="previewHtml" />
    </el-dialog>

    <!-- 导入预览 -->
    <el-dialog v-model="importDialog" title="数据源导入预览" width="760px">
      <el-alert type="info" :closable="false" show-icon style="margin-bottom: 12px">
        <template #title>这是「历史数据回填」，不是导入本系统导出的成品单</template>
        <template #default>
          上传前会先校验 Excel 是否符合官方模板版式（表头、公式格、输入格、系数格）。校验通过后，
          只读取右侧 AI:BI 的 129 个人工输入格，按单元格位置匹配，不读取公式与计算结果。
          确认后会<strong>备份当前录入并覆盖</strong>，然后自动重新计算，可随时点「撤销导入」恢复。
          本系统导出的成品加工单不含输入区，不能用于导入。
        </template>
      </el-alert>
      <div class="import-head">
        <span>文件：{{ importFilename }}</span>
        <span>识别到 {{ importInputs.length }} / {{ importTotal }} 项</span>
        <el-button link type="primary" @click="downloadInputTemplate">下载空白录入模板</el-button>
      </div>
      <el-table :data="importPreviewRows" height="320" size="small" border>
        <el-table-column prop="group" label="分组" width="110" />
        <el-table-column prop="label" label="字段" width="180" />
        <el-table-column prop="value" label="导入值" min-width="220" />
      </el-table>
      <template #footer>
        <el-button @click="importDialog = false">取消</el-button>
        <el-button type="primary" @click="confirmImport">确认覆盖导入</el-button>
      </template>
    </el-dialog>

    <!-- 保存单据 -->
    <el-dialog v-model="saveDialog" title="保存为单据" width="480px">
      <el-form label-width="90px" size="small">
        <el-form-item label="客户"><el-input v-model="saveMeta.customer" /></el-form-item>
        <el-form-item label="项目"><el-input v-model="saveMeta.project" /></el-form-item>
        <el-form-item label="合同编号"><el-input v-model="saveMeta.contract_no" /></el-form-item>
        <el-form-item label="产品型号"><el-input v-model="saveMeta.product_model" /></el-form-item>
        <el-form-item label="变压器型号"><el-input v-model="saveMeta.transformer_model" /></el-form-item>
        <el-form-item label="备注"><el-input v-model="saveMeta.note" type="textarea" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="saveDialog = false">取消</el-button>
        <el-button type="primary" @click="confirmSave">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Cpu, Document, Download, Select, Upload, RefreshLeft, View } from '@element-plus/icons-vue'
import api, { downloadBlob } from '../api'
import { saveWithDialog } from '../utils/save'
import { blobToBase64, stampedName } from '../utils/desktop'
import { checkFieldValue, sanitizeNumber } from '../utils/validation'
import DictSelect from '../components/DictSelect.vue'

interface Field {
  key: string; cell: string; label: string; group: string; subgroup?: string
  dictType: string | null; value: any; numberFormat: string; multiline?: boolean
  valueType?: string
}
interface OutputField {
  cell: string; key: string; label: string; section: string; unit: string; value: any
}

const fields = ref<Field[]>([])
const form = reactive<Record<string, Record<string, any>>>({})
const fieldErrors = reactive<Record<string, string>>({})   // key -> 错误提示
const openGroups = ref<string[]>([])
const fieldFilter = ref('')
const resultFilter = ref('')

const calculating = ref(false)
const results = ref<Record<string, any>>({})          // cell -> value，供导出使用
const display = ref<OutputField[]>([])
const currentVersion = ref(1)
const cellToField = ref<Record<string, Field>>({})

const previewDialog = ref(false)
const previewHtml = ref('')
const previewLoading = ref(false)

const backup = ref<Record<string, Record<string, any>> | null>(null)
const importDialog = ref(false)
const importInputs = ref<Record<string, any>>({})
const importFilename = ref('')
const importTotal = ref(129)

const saveDialog = ref(false)
const saveMeta = reactive({ customer: '', project: '', contract_no: '', product_model: '', transformer_model: '', note: '' })

const hasResult = computed(() => Object.keys(results.value).length > 0)
const resultCount = computed(() => display.value.length)

const filteredFields = computed(() => {
  if (!fieldFilter.value) return fields.value
  const kw = fieldFilter.value.toLowerCase()
  return fields.value.filter(f => f.label.toLowerCase().includes(kw) || f.group.toLowerCase().includes(kw))
})

const groupedFields = computed(() => {
  const order: string[] = []
  const map: Record<string, Field[]> = {}
  for (const f of filteredFields.value) {
    if (!map[f.group]) { map[f.group] = []; order.push(f.group) }
    map[f.group].push(f)
  }
  return order.map(name => {
    const fields = map[name]
    const subOrder: string[] = []
    const subMap: Record<string, Field[]> = {}
    for (const f of fields) {
      const sub = f.subgroup || ''
      if (!subMap[sub]) { subMap[sub] = []; subOrder.push(sub) }
      subMap[sub].push(f)
    }
    return {
      name,
      total: fields.length,
      sections: subOrder.map(sub => ({ name: sub, fields: subMap[sub] })),
    }
  })
})

const importPreviewRows = computed(() =>
  Object.entries(importInputs.value).map(([cell, value]) => {
    const f = cellToField.value[cell]
    return { group: f?.group || '其他', label: f?.label || cell, value: String(value) }
  })
)

const resultSections = computed(() => {
  const order: string[] = []
  const map: Record<string, OutputField[]> = {}
  for (const it of display.value) {
    if (resultFilter.value) {
      const kw = resultFilter.value.toLowerCase()
      if (!it.label.toLowerCase().includes(kw) && !String(it.value ?? '').toLowerCase().includes(kw)) continue
    }
    if (!map[it.section]) { map[it.section] = []; order.push(it.section) }
    map[it.section].push(it)
  }
  return order.map(name => ({ name, items: map[name] }))
})

function formatVal(v: any) {
  if (v === null || v === undefined || v === '') return ''
  if (typeof v === 'number') return Number(v.toPrecision(12)).toString()
  return String(v)
}

function fillForm(data: Record<string, any>, isCellMap = false) {
  for (const group of Object.keys(form)) {
    for (const k of Object.keys(form[group])) form[group][k] = ''
  }
  if (isCellMap) {
    for (const [cell, val] of Object.entries(data)) {
      const f = cellToField.value[cell]
      if (f) form[f.group][f.label] = val
    }
  } else {
    for (const [group, obj] of Object.entries(data)) {
      if (!form[group]) form[group] = {}
      if (obj && typeof obj === 'object') {
        for (const [k, val] of Object.entries(obj)) form[group][k] = val
      }
    }
  }
}

function snapshot(): Record<string, Record<string, any>> {
  return JSON.parse(JSON.stringify(form))
}

onMounted(async () => {
  const fs = await api.get('/fields')
  fields.value = fs.data
  const cellMap: Record<string, Field> = {}
  for (const f of fs.data) {
    cellMap[f.cell] = f
    if (!form[f.group]) { form[f.group] = {}; openGroups.value.push(f.group) }
    form[f.group][f.label] = f.value ?? ''
  }
  cellToField.value = cellMap
  try {
    const v = await api.get('/versions/current')
    currentVersion.value = v.data.version_no
  } catch (e) { /* ignore */ }

  const loadId = sessionStorage.getItem('load_order_id')
  if (loadId) {
    sessionStorage.removeItem('load_order_id')
    try {
      const res = await api.get(`/orders/${loadId}`)
      const data = res.data.inputs || {}
      const firstVal = Object.values(data)[0]
      fillForm(data, !(firstVal && typeof firstVal === 'object'))
      saveMeta.customer = res.data.customer || ''
      saveMeta.project = res.data.project || ''
      ElMessage.success(`已载入单据 ${res.data.order_no}，可修改后另存`)
    } catch (e: any) {
      ElMessage.error(e.response?.data?.detail || e.message)
    }
  }
})

async function doCalculate() {
  const errs = validateForm()
  if (errs.length) {
    ElMessage.warning(`有 ${errs.length} 个字段格式不正确，例如：${errs[0]}`)
    focusFirstError()
    return
  }
  calculating.value = true
  try {
    const res = await api.post('/calculate', { inputs: form, with_trace: true })
    results.value = res.data.values
    display.value = res.data.display || []
    ElMessage.success(`计算完成，共 ${res.data.count} 项`)
  } catch (e: any) {
    const detail = e.response?.data?.detail
    const errs2 = e.response?.data?.errors
    if (Array.isArray(errs2) && errs2.length) {
      applyServerErrors(errs2)
      ElMessage.warning(`${detail}，例如：${errs2[0].message}`)
    } else {
      ElMessage.error(detail || e.message)
    }
  } finally {
    calculating.value = false
  }
}

/** 数值字段输入：过滤掉字母等非法字符并给出提示（3 秒内不重复提示） */
const warnAt = new Map<string, number>()
function onFieldInput(f: Field) {
  if (f.valueType !== 'number' || f.dictType) return
  const raw = form[f.group]?.[f.label]
  const cleaned = sanitizeNumber(raw)
  if (cleaned !== String(raw ?? '')) {
    form[f.group][f.label] = cleaned
    const now = Date.now()
    if (now - (warnAt.get(f.key) || 0) > 3000) {
      warnAt.set(f.key, now)
      ElMessage.warning(`「${f.label}」只能输入数字，已自动过滤非法字符`)
    }
  }
  const msg = checkFieldValue(f, form[f.group]?.[f.label])
  if (msg) fieldErrors[f.key] = msg
  else delete fieldErrors[f.key]
}

/** 校验全部录入字段，返回错误清单 */
function validateForm(): string[] {
  const errs: string[] = []
  for (const f of fields.value) {
    const msg = checkFieldValue(f, form[f.group]?.[f.label])
    if (msg) {
      fieldErrors[f.key] = msg
      errs.push(`「${f.label}」${msg.replace(/^「[^」]*」/, '')}`)
    } else if (fieldErrors[f.key]) {
      delete fieldErrors[f.key]
    }
  }
  return errs
}

/** 把后端返回的错误写回字段上 */
function applyServerErrors(errors: any[]) {
  for (const e of errors) {
    const f = fields.value.find(x => x.key === e.key || x.cell === e.cell)
    if (f) fieldErrors[f.key] = e.message
  }
}

/** 滚动定位到第一个出错的字段 */
function focusFirstError() {
  const first = fields.value.find(f => fieldErrors[f.key])
  if (!first) return
  const el = document.querySelector(`[data-field-cell="${first.cell}"]`)
  el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

async function doExport() {
  // 桌面版：弹「另存为」对话框，用户自己选保存目录，后端直接写到该路径
  const { handled } = await saveWithDialog(stampedName('加工单'), async (path) => {
    const res = await api.post('/export/save-as', { values: results.value, inputs: form, path })
    return res.data
  })
  if (handled) return

  // 浏览器版：走浏览器下载
  try {
    const res = await api.post('/export', { values: results.value, inputs: form, filename: '' }, { responseType: 'blob' })
    const cd = res.headers['content-disposition'] || ''
    const m = cd.match(/filename="?([^";]+)"?/)
    const name = m ? decodeURIComponent(m[1]) : '加工单.xlsx'
    downloadBlob(res.data, name)
    ElMessage.success('已导出 Excel，文件在浏览器的默认下载目录')
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || e.message)
  }
}

async function doPreview() {
  previewDialog.value = true
  previewLoading.value = true
  try {
    const res = await api.post('/preview', { values: results.value, inputs: form }, { responseType: 'text' })
    previewHtml.value = typeof res.data === 'string' ? res.data : String(res.data)
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || e.message)
    previewHtml.value = '<div class="preview-loading">预览生成失败</div>'
  } finally {
    previewLoading.value = false
  }
}

async function downloadInputTemplate() {
  // 桌面版：另存为到用户指定目录
  const { handled } = await saveWithDialog('加工单录入模板.xlsx', async (path) => {
    const res = await api.get('/import/template', { responseType: 'blob' })
    const b64 = await blobToBase64(res.data)
    const out = await api.post('/files/save-as', { path, content_b64: b64 })
    return out.data
  })
  if (handled) return

  try {
    const res = await api.get('/import/template', { responseType: 'blob' })
    const cd = res.headers['content-disposition'] || ''
    const m = cd.match(/filename\*=UTF-8''([^;]+)/)
    const name = m ? decodeURIComponent(m[1]) : '加工单录入模板.xlsx'
    downloadBlob(res.data, name)
    ElMessage.success('已下载录入模板，填写后可点「导入数据源」回填')
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || e.message)
  }
}

async function onImportFile(uploadFile: any) {
  try {
    const fd = new FormData()
    fd.append('file', uploadFile.raw)
    const res = await api.post('/import/parse', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
    importFilename.value = res.data.filename || ''
    importTotal.value = res.data.total ?? 129
    if (!res.data.count) {
      ElMessage.warning(res.data.message || '未识别到录入项，请确认使用同版式的计算单文件')
      return
    }
    importInputs.value = res.data.inputs
    importDialog.value = true
  } catch (e: any) {
    const detail = e.response?.data?.detail || e.message
    if (typeof detail === 'string' && detail.includes('\n')) {
      ElMessageBox.alert(detail, '导入校验未通过', {
        confirmButtonText: '知道了',
        customStyle: { whiteSpace: 'pre-wrap' },
      })
    } else {
      ElMessage.error(detail)
    }
  }
}

async function confirmImport() {
  backup.value = snapshot()
  fillForm(importInputs.value, true)
  importDialog.value = false
  await doCalculate()
  ElMessage.success(`已覆盖导入 ${Object.keys(importInputs.value).length} 项，可撤销`)
}

function undoImport() {
  if (!backup.value) return
  fillForm(backup.value, false)
  backup.value = null
  results.value = {}
  display.value = []
  ElMessage.success('已撤销导入，恢复录入前数据')
}

async function confirmSave() {
  try {
    const res = await api.post('/orders', { inputs: snapshot(), ...saveMeta })
    saveDialog.value = false
    ElMessage.success(`已保存：${res.data.order_no}`)
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || e.message)
  }
}
</script>

<style scoped>
.toolbar { margin-bottom: 16px; }
.block { margin-bottom: 16px; }
.ver-tip { color: #8a94a6; font-size: 13px; margin-left: 12px; }
.import-head { display: flex; align-items: center; gap: 16px; font-size: 12px; color: #6b7280; margin-bottom: 8px; }
.import-head .el-button { margin-left: auto; }
.section-head { display: flex; justify-content: space-between; align-items: center; font-weight: 600; color: #2b3446; margin-bottom: 14px; }
.group-title { font-weight: 600; }
.sub-section { margin-bottom: 8px; }
.sub-section:last-child { margin-bottom: 0; }
.sub-title { font-size: 13px; font-weight: 600; color: #409eff; border-left: 3px solid #409eff; padding-left: 8px; margin: 8px 0 2px; }
.sub-count { font-size: 11px; font-weight: 400; color: #9aa3b2; margin-left: 6px; }
.field-grid { margin-top: 4px; }
.field-item { padding: 6px 0; }
.field-label { font-size: 12px; color: #6b7280; margin-bottom: 5px; line-height: 1.3; }
.field-error { font-size: 12px; color: #f56c6c; margin-top: 4px; line-height: 1.3; }
.empty-result { padding: 40px 0; }
.result-section { margin-bottom: 18px; }
.result-section-title { font-weight: 600; color: #2b3446; border-left: 3px solid #409eff; padding-left: 8px; margin-bottom: 8px; }
.result-count { font-size: 12px; font-weight: 400; color: #9aa3b2; margin-left: 8px; }
.result-item { background: #f7f8fa; border: 1px solid #eceef2; border-radius: 4px; padding: 8px 10px; }
.result-label { font-size: 12px; color: #6b7280; margin-bottom: 4px; }
.result-value { font-size: 14px; font-weight: 600; color: #1f6feb; word-break: break-all; }
.result-unit { font-size: 11px; font-weight: 400; color: #9aa3b2; margin-left: 4px; }
.preview-loading { padding: 40px; text-align: center; color: #8a94a6; }
</style>
<style>
.preview-dialog .el-dialog__body { padding: 4px 10px 12px; overflow: auto; max-height: 82vh; }
</style>
