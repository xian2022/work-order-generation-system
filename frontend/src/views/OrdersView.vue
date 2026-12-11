<template>
  <div>
    <h1 class="page-title">单据中心</h1>
    <p class="page-desc">保存的加工单可查询、查看、复制、重算、导出。单据固化了当时的规则版本与系数快照。</p>
    <div class="card">
      <el-row :gutter="10" align="middle">
        <el-col :span="8">
          <el-input v-model="keyword" placeholder="按单号/客户/项目/合同/型号搜索" clearable @keyup.enter="load" />
        </el-col>
        <el-col :span="6"><el-button type="primary" @click="load">查询</el-button></el-col>
      </el-row>
      <el-table :data="items" v-loading="loading" style="margin-top:16px" size="small" border>
        <el-table-column prop="order_no" label="单据编号" width="150" />
        <el-table-column prop="customer" label="客户" min-width="130" />
        <el-table-column prop="project" label="项目" min-width="140" />
        <el-table-column prop="contract_no" label="合同编号" width="130" />
        <el-table-column prop="product_model" label="产品型号" width="110" />
        <el-table-column prop="source" label="来源" width="80">
          <template #default="{ row }"><el-tag size="small" :type="row.source === 'import' ? 'warning' : 'info'">{{ row.source === 'import' ? '导入' : '手工' }}</el-tag></template>
        </el-table-column>
        <el-table-column prop="version" label="版本" width="70" />
        <el-table-column prop="created_at" label="创建时间" width="160" />
        <el-table-column label="操作" width="260" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="view(row)">查看</el-button>
            <el-button link type="primary" @click="recompute(row)">重算</el-button>
            <el-button link @click="copyToCalc(row)">载入录入</el-button>
            <el-button link type="danger" @click="del(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination
        v-model:current-page="page" v-model:page-size="size" :total="total"
        layout="total, prev, pager, next" @current-change="load" style="margin-top:14px;justify-content:flex-end"
      />
    </div>

    <el-dialog v-model="viewDialog" title="单据详情" width="900px">
      <div v-if="detail">
        <el-descriptions :column="3" border size="small" style="margin-bottom:16px">
          <el-descriptions-item label="单号">{{ detail.order_no }}</el-descriptions-item>
          <el-descriptions-item label="来源">{{ detail.source }}</el-descriptions-item>
          <el-descriptions-item label="规则版本">v{{ detail.version }}</el-descriptions-item>
          <el-descriptions-item label="备注">{{ detail.note }}</el-descriptions-item>
        </el-descriptions>
        <el-tabs>
          <el-tab-pane label="计算结果">
            <el-table :data="Object.entries(detail.outputs || {}).map(([k,v])=>({cell:k,value:v}))" height="440" size="small" border>
              <el-table-column prop="cell" label="单元格" width="100" />
              <el-table-column prop="value" label="值" min-width="160" />
            </el-table>
          </el-tab-pane>
          <el-tab-pane label="输入数据">
            <el-table :data="Object.entries(detail.inputs || {}).map(([k,v])=>({cell:k,value:String(v)}))" height="440" size="small" border>
              <el-table-column prop="cell" label="单元格" width="100" />
              <el-table-column prop="value" label="值" min-width="160" />
            </el-table>
          </el-tab-pane>
        </el-tabs>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../api'

const router = useRouter()
const keyword = ref('')
const page = ref(1); const size = ref(20); const total = ref(0)
const items = ref<any[]>([])
const loading = ref(false)
const viewDialog = ref(false)
const detail = ref<any>(null)

async function load() {
  loading.value = true
  try {
    const res = await api.get('/orders', { params: { keyword: keyword.value, page: page.value, size: size.value } })
    items.value = res.data.items; total.value = res.data.total
  } finally { loading.value = false }
}
onMounted(load)

async function view(row: any) {
  const res = await api.get(`/orders/${row.id}`)
  detail.value = res.data; viewDialog.value = true
}
async function recompute(row: any) {
  await api.post(`/orders/${row.id}/recompute`)
  ElMessage.success('已用当前版本重算'); load()
}
function copyToCalc(row: any) {
  sessionStorage.setItem('load_order_id', String(row.id))
  router.push('/calc')
}
async function del(row: any) {
  await ElMessageBox.confirm(`确定删除单据 ${row.order_no}？（软删除）`, '提示', { type: 'warning' })
  await api.delete(`/orders/${row.id}`)
  ElMessage.success('已删除'); load()
}
</script>
