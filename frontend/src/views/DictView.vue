<template>
  <div>
    <h1 class="page-title">数据字典</h1>
    <p class="page-desc">高频重复字段与枚举字段维护在此。录入页下拉框可搜索、可直接新建词条。初始值已从新表数据验证导入。</p>
    <div class="card">
      <el-row :gutter="10" align="middle">
        <el-col :span="6">
          <el-select v-model="currentType" @change="load" style="width:100%">
            <el-option v-for="(label, key) in typeLabels" :key="key" :label="label" :value="key" />
          </el-select>
        </el-col>
        <el-col :span="6"><el-input v-model="keyword" placeholder="搜索词条" clearable @keyup.enter="load" /></el-col>
        <el-col :span="6"><el-button @click="load">查询</el-button></el-col>
        <el-col :span="6" style="text-align:right">
          <el-button @click="importDict"><el-icon><Refresh /></el-icon> 从表导入</el-button>
          <el-button type="primary" @click="addDialog = true"><el-icon><Plus /></el-icon> 新增</el-button>
        </el-col>
      </el-row>
      <el-table :data="items" v-loading="loading" style="margin-top:16px" size="small" border>
        <el-table-column prop="value" label="值" min-width="220" />
        <el-table-column prop="label" label="显示名" min-width="180" />
        <el-table-column label="备注" min-width="200">
          <template #default="{ row }">{{ row.extra?.remark || '-' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="80" align="center">
          <template #default="{ row }">
            <el-button type="danger" link size="small" @click="confirmDelete(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="addDialog" title="新增词条" width="420px">
      <el-form label-width="80px" size="small">
        <el-form-item label="值"><el-input v-model="newItem.value" /></el-form-item>
        <el-form-item label="显示名"><el-input v-model="newItem.label" placeholder="留空同值" /></el-form-item>
        <el-form-item label="备注"><el-input v-model="newItem.remark" placeholder="选填" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="addDialog = false">取消</el-button>
        <el-button type="primary" @click="confirmAdd">新增</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh, Plus } from '@element-plus/icons-vue'
import api from '../api'

const typeLabels = ref<Record<string, string>>({})
const currentType = ref('customer')
const keyword = ref('')
const items = ref<any[]>([])
const loading = ref(false)
const addDialog = ref(false)
const newItem = reactive({ value: '', label: '', remark: '' })

async function loadTypes() {
  const res = await api.get('/dict-types')
  typeLabels.value = res.data
  currentType.value = Object.keys(res.data)[0] || 'customer'
}
async function load() {
  loading.value = true
  try {
    const res = await api.get(`/dict/${currentType.value}`, { params: { keyword: keyword.value } })
    items.value = res.data
  } finally { loading.value = false }
}
async function importDict() {
  const res = await api.post('/dict/import')
  ElMessage.success(`导入完成：新增 ${res.data.added} 项，共 ${res.data.total} 项`)
  load()
}
async function confirmAdd() {
  if (!newItem.value.trim()) { ElMessage.warning('值不能为空'); return }
  const extra: Record<string, string> = {}
  if (newItem.remark.trim()) extra.remark = newItem.remark.trim()
  await api.post('/dict', { dict_type: currentType.value, value: newItem.value, label: newItem.label, extra })
  addDialog.value = false; newItem.value = ''; newItem.label = ''; newItem.remark = ''
  ElMessage.success('已新增'); load()
}

async function confirmDelete(row: any) {
  const name = row.label || row.value
  const showName = String(name).length > 20 ? String(name).slice(0, 20) + '…' : name
  try {
    await ElMessageBox.confirm(
      `确定删除字典「${typeLabels.value[currentType.value] || currentType.value}」中的词条「${showName}」吗？`,
      '删除确认', { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }
    )
  } catch { return }
  try {
    await api.delete(`/dict/item/${row.id}`)
    ElMessage.success('已删除')
    load()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '删除失败')
  }
}
onMounted(async () => { await loadTypes(); load() })
</script>

<style scoped>
</style>
