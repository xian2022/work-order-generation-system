<template>
  <el-select
    :model-value="modelValue"
    @update:model-value="onSelect"
    filterable
    allow-create
    default-first-option
    :clearable="true"
    :placeholder="placeholder"
    style="width:100%"
    @focus="load"
    :loading="loading"
  >
    <el-option v-for="it in items" :key="it.value" :label="it.label || it.value" :value="it.value" />
    <template #footer>
      <div class="dict-foot">输入新值后回车即可创建并选中</div>
    </template>
  </el-select>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import api from '../api'

const props = defineProps<{ dictType: string; modelValue: string | number | null; placeholder?: string }>()
const emit = defineEmits<{ 'update:modelValue': [v: string | number | null] }>()
const items = ref<Array<{ value: string; label: string }>>([])
const loading = ref(false)
let loaded = false

async function load() {
  if (loaded) return
  loading.value = true
  try {
    const res = await api.get(`/dict/${props.dictType}`)
    items.value = res.data
    loaded = true
  } finally {
    loading.value = false
  }
}

// 选中或回车新建：allow-create 产生的新值不在字典里，需调用后端持久化
const INVALID = ['undefined', 'null', 'nan', 'none']
async function onSelect(val: string | number | null) {
  emit('update:modelValue', val)
  if (val === null || val === undefined || val === '') return
  const text = String(val).trim()
  if (!text) return
  // 拦截异常值（如绑定缺失时产生的 undefined），不写入字典
  if (INVALID.includes(text.toLowerCase())) {
    ElMessage.warning(`值「${text}」无效，未写入字典`)
    return
  }
  // 已存在则无需创建
  if (items.value.some(it => it.value === text)) return
  try {
    await api.post('/dict', { dict_type: props.dictType, value: text, label: text })
    if (!loaded) await load()
    else items.value.push({ value: text, label: text })
    ElMessage.success(`已新建「${text}」`)
  } catch (e: any) {
    const msg = e?.response?.data?.detail
    if (msg) ElMessage.warning(msg)
    // 后端可能因为已存在返回 400，此时刷新一次字典即可
    await load()
    loaded = false
  }
}
</script>

<style scoped>
.dict-foot { color: #9099ab; font-size: 12px; padding: 6px 12px; border-top: 1px solid #eee; }
</style>
