<template>
  <div>
    <h1 class="page-title">系数版本管理</h1>
    <p class="page-desc">系数随全局版本一起管理。查看各版本系数快照、对比差异；修改当前系数后保存为新版本才生效。</p>

    <el-row :gutter="16">
      <el-col :span="8">
        <div class="card">
          <div class="section-head"><span>版本列表（{{ versions.length }}）</span></div>
          <el-timeline>
            <el-timeline-item v-for="v in versions" :key="v.id" :type="v.is_current ? 'success' : 'primary'"
              :timestamp="v.created_at" placement="top">
              <div class="ver-item" :class="{ current: v.is_current }" @click="select(v)">
                <div class="ver-no">v{{ v.version_no }}
                  <el-tag v-if="v.is_current" size="small" type="success" effect="dark">当前</el-tag>
                </div>
                <div class="ver-note">{{ v.note }}</div>
              </div>
            </el-timeline-item>
          </el-timeline>
        </div>
      </el-col>

      <el-col :span="16">
        <div class="card" v-if="detail">
          <div class="section-head">
            <span>v{{ detail.version_no }} 系数快照</span>
            <div class="head-tools">
              <el-select v-model="compareId" size="small" style="width:150px" placeholder="与…对比" clearable>
                <el-option v-for="v in versions" :key="v.id" :label="`v${v.version_no}`" :value="v.id" />
              </el-select>
              <el-button v-if="detail.is_current" type="primary" size="small" @click="openEdit">编辑系数</el-button>
            </div>
          </div>

          <!-- 差异 -->
          <el-table v-if="compareId && diff.coeff_diffs.length" :data="diff.coeff_diffs" size="small" border>
            <el-table-column prop="key" label="系数" width="160" />
            <el-table-column prop="a" label="本版本" />
            <el-table-column prop="b" label="对比版本" />
          </el-table>
          <el-alert v-else-if="compareId" title="两版本系数无差异" type="success" />

          <!-- 系数表 -->
          <el-table v-if="!compareId" :data="coeffRows" size="small" border>
            <el-table-column prop="key" label="系数标识" width="140">
              <template #default="{ row }"><span class="mono">{{ row.key }}</span></template>
            </el-table-column>
            <el-table-column prop="label" label="名称" min-width="180" />
            <el-table-column prop="value" label="当前值" width="140">
              <template #default="{ row }"><b class="val">{{ row.value }}</b></template>
            </el-table-column>
          </el-table>
        </div>
        <div class="card" v-else><el-empty description="点击左侧版本查看系数" /></div>
      </el-col>
    </el-row>

    <!-- 编辑系数弹窗 -->
    <el-dialog v-model="editDialog" title="编辑当前系数" width="520px">
      <p class="page-desc">修改后点「保存为新版本」生效。密度表与固定系数分开维护，当前计算使用固定系数。</p>
      <el-form label-position="left" label-width="150px" size="small">
        <el-form-item v-for="row in editRows" :key="row.key" :label="row.label">
          <el-input-number v-model="row.value" :precision="7" :step="0.01" controls-position="right" style="width:170px" />
          <span class="mono key-tag">{{ row.key }}</span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editDialog = false">取消</el-button>
        <el-button type="primary" @click="saveCoeffs">保存为新版本</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../api'

const versions = ref<any[]>([])
const detail = ref<any>(null)
const compareId = ref<number | null>(null)
const diff = ref<any>({ coeff_diffs: [] })
const editDialog = ref(false)
const editRows = ref<any[]>([])

const LABELS: Record<string, string> = {
  BC43: '高密度密度系数', BE43: '电缆纸密度系数', BF43: '代尼松密度系数',
  BG43: '网格带密度系数', BH43: '耐热纸密度系数',
}

const coeffRows = computed(() => {
  if (!detail.value) return []
  const co = detail.value.coeffs?.coefficients || {}
  const labels = detail.value.coeffs?.coeff_labels || {}
  return Object.entries(co).map(([key, value]) => ({ key, value, label: labels[key] || LABELS[key] || key }))
})

async function load() {
  versions.value = (await api.get('/versions')).data
  if (versions.value.length) await select(versions.value[0])
}
onMounted(load)

async function select(v: any) {
  compareId.value = null
  detail.value = (await api.get(`/versions/${v.id}`)).data
}

watch(compareId, async (id) => {
  if (!id || !detail.value) { diff.value = { coeff_diffs: [] }; return }
  diff.value = (await api.post(`/versions/compare?a=${detail.value.id}&b=${id}`)).data
})

function openEdit() {
  editRows.value = coeffRows.value.map(r => ({ ...r }))
  editDialog.value = true
}

async function saveCoeffs() {
  try {
    const note = await ElMessageBox.prompt('版本说明', '保存系数新版本', {
      inputValue: `调整系数 ${new Date().toLocaleString('zh-CN')}`,
    }).then(r => r.value).catch(() => null)
    if (note === null) return
    const coeffs = JSON.parse(JSON.stringify(detail.value.coeffs))
    for (const row of editRows.value) coeffs.coefficients[row.key] = row.value
    await api.post('/versions', { rules: detail.value.rules, coeffs, note })
    ElMessage.success('已保存为新版本')
    editDialog.value = false
    load()
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || e.message)
  }
}
</script>

<style scoped>
.section-head { display:flex;justify-content:space-between;align-items:center;font-weight:600;color:#2b3446;margin-bottom:14px; }
.head-tools { display:flex;gap:8px; }
.ver-item { padding:8px 10px;border-radius:6px;cursor:pointer;border:1px solid transparent; }
.ver-item:hover { background:#f2f6ff; }
.ver-item.current { background:#eaf7ee;border-color:#b7e4c7; }
.ver-no { font-weight:600;color:#2b3446;display:flex;align-items:center;gap:8px; }
.ver-note { font-size:12px;color:#8a94a6;margin-top:4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:230px; }
.mono { font-family: ui-monospace, Menlo, Consolas, monospace; font-size:12px; color:#5a6a85; }
.val { color:#2b3446; }
.key-tag { margin-left:8px;color:#b8c0cc; }
</style>
