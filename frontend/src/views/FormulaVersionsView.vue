<template>
  <div>
    <h1 class="page-title">公式版本管理</h1>
    <p class="page-desc">所有公式为全局单一版本。查看任意历史版本的规则，对比两个版本的差异，必要时回滚（回滚会复制为新版本，保持版本链完整）。</p>

    <el-row :gutter="16">
      <el-col :span="7">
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

      <el-col :span="17">
        <div class="card" v-if="detail">
          <div class="section-head">
            <span>版本 v{{ detail.version_no }} 的规则（{{ detail.rules.length }} 条）</span>
            <div class="head-tools">
              <el-select v-model="compareId" size="small" style="width:150px" placeholder="与…对比" clearable>
                <el-option v-for="v in versions" :key="v.id" :label="`v${v.version_no}`" :value="v.id" />
              </el-select>
              <el-button v-if="!detail.is_current" size="small" type="warning" @click="rollback">回滚到此版本</el-button>
            </div>
          </div>

          <!-- 差异视图 -->
          <div v-if="compareId">
            <el-alert :title="`公式差异 ${diff.rule_diffs.length} 条 · 系数差异 ${diff.coeff_diffs.length} 项`"
              :type="diff.rule_diffs.length || diff.coeff_diffs.length ? 'warning' : 'success'" style="margin-bottom:12px" />
            <el-table v-if="diff.rule_diffs.length" :data="diff.rule_diffs" size="small" border height="300">
              <el-table-column prop="cell" label="输出格" width="85" />
              <el-table-column label="本版本公式（语义）" min-width="300">
                <template #default="{ row }">
                  <div class="sem-expr">{{ row.a_semantic || row.a }}</div>
                  <div class="mono raw">{{ row.a }}</div>
                </template>
              </el-table-column>
              <el-table-column label="对比版本公式（语义）" min-width="300">
                <template #default="{ row }">
                  <div class="sem-expr">{{ row.b_semantic || row.b }}</div>
                  <div class="mono raw">{{ row.b }}</div>
                </template>
              </el-table-column>
            </el-table>
            <div v-if="diff.coeff_diffs.length" class="coeff-diff">
              <div v-for="d in diff.coeff_diffs" :key="d.key" class="mono">{{ d.key }}: {{ d.a }} → {{ d.b }}</div>
            </div>
          </div>

          <!-- 规则列表 -->
          <el-table v-else :data="detail.rules" height="560" size="small" border>
            <el-table-column prop="cell" label="存储格" width="80" fixed />
            <el-table-column label="输出属性" width="150">
              <template #default="{ row }">{{ semLabel(row.cell) }}</template>
            </el-table-column>
            <el-table-column label="公式（语义）" min-width="480">
              <template #default="{ row }">
                <div class="sem-expr">{{ row.semantic || row.expr }}</div>
                <div class="mono raw">{{ row.expr }}</div>
              </template>
            </el-table-column>
          </el-table>
        </div>
        <div class="card" v-else>
          <el-empty description="点击左侧版本查看规则" />
        </div>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { ref, watch, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../api'

const router = useRouter()
const versions = ref<any[]>([])
const detail = ref<any>(null)
const outputLabels = ref<Record<string, string>>({})
const compareId = ref<number | null>(null)
const diff = ref<any>({ rule_diffs: [], coeff_diffs: [] })

async function load() {
  versions.value = (await api.get('/versions')).data
  const om = (await api.get('/output-fields')).data
  outputLabels.value = Object.fromEntries(om.map((x: any) => [x.cell, x.label]))
  if (versions.value.length) await select(versions.value[0])
}
onMounted(load)

function semLabel(cell: string) { return outputLabels.value[cell] || cell }

async function select(v: any) {
  compareId.value = null
  detail.value = (await api.get(`/versions/${v.id}`)).data
}

watch(compareId, async (id) => {
  if (!id || !detail.value) { diff.value = { rule_diffs: [], coeff_diffs: [] }; return }
  const res = await api.post(`/versions/compare?a=${detail.value.id}&b=${id}`)
  diff.value = res.data
})

async function rollback() {
  await ElMessageBox.confirm(`回滚到 v${detail.value.version_no}？将复制为一个新版本并设为当前。`, '提示', { type: 'warning' })
  await api.post(`/versions/${detail.value.id}/rollback`)
  ElMessage.success('已回滚')
  load()
}
</script>

<style scoped>
.section-head { display:flex;justify-content:space-between;align-items:center;font-weight:600;color:#2b3446;margin-bottom:14px; }
.head-tools { display:flex;gap:8px; }
.ver-item { padding:8px 10px;border-radius:6px;cursor:pointer;border:1px solid transparent; }
.ver-item:hover { background:#f2f6ff; }
.ver-item.current { background:#eaf7ee;border-color:#b7e4c7; }
.ver-no { font-weight:600;color:#2b3446;display:flex;align-items:center;gap:8px; }
.ver-note { font-size:12px;color:#8a94a6;margin-top:4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:220px; }
.mono { font-family: ui-monospace, Menlo, Consolas, monospace; font-size:12px; color:#3b4658; }
.sem-expr { font-size:12px; color:#2b7bd8; line-height:1.5; word-break:break-all; }
.mono.raw { color:#b0b8c6; font-size:10px; margin-top:2px; }
.coeff-diff { margin-top:12px;padding:10px 14px;background:#fff8ec;border-radius:6px;font-size:12px;line-height:1.8; }
</style>
