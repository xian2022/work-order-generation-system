/**
 * 「另存为」统一流程（桌面打包版）。
 *
 * 桌面版不依赖浏览器下载：先弹系统保存对话框让用户自己挑目录，
 * 再由后端把文件直接写到该路径，最后回显完整路径并提供「打开所在文件夹」。
 */
import { ElMessage, ElMessageBox, ElLoading } from 'element-plus'
import http from '../api'
import { getDesktopApi, lastDir, rememberDir, type SavePathResult } from './desktop'

export interface SavedFile {
  path: string
  folder: string
  name: string
}

export interface SaveOutcome {
  /** true = 已在桌面版处理（成功或用户取消），调用方不要再走浏览器下载 */
  handled: boolean
  saved: SavedFile | null
}

export async function saveWithDialog(
  defaultName: string,
  writer: (path: string) => Promise<SavedFile>,
): Promise<SaveOutcome> {
  const api = await getDesktopApi()
  if (!api) return { handled: false, saved: null }

  let res: SavePathResult
  const loading = ElLoading.service({ text: '正在打开保存对话框…', lock: true })
  try {
    res = await api.choose_save_path(defaultName, lastDir())
  } catch (e: any) {
    res = { ok: false, path: '', cancelled: false, error: e?.message || '无法打开保存对话框' }
  } finally {
    loading.close()
  }
  if (!res || !res.ok) {
    if (res?.cancelled) {
      ElMessage.info('已取消保存')
      return { handled: true, saved: null }
    }
    // 保存对话框不可用：退回到程序默认目录，但先问清楚
    let fallbackDir = ''
    try {
      const d = await http.get('/export/default-dir')
      fallbackDir = d.data?.dir || ''
    } catch {
      /* 取不到默认目录时不再兜底 */
    }
    if (!fallbackDir) {
      ElMessage.error(res?.error || '无法打开保存对话框')
      return { handled: true, saved: null }
    }
    try {
      await ElMessageBox.confirm(
        `保存对话框暂时不可用（${res?.error || '未知原因'}）。\n是否改为保存到程序默认目录：\n${fallbackDir}`,
        '改用默认目录',
        { confirmButtonText: '保存到这里', cancelButtonText: '取消', type: 'warning' },
      )
    } catch {
      return { handled: true, saved: null }
    }
    const sep = fallbackDir.includes('\\') ? '\\' : '/'
    res = { ok: true, path: `${fallbackDir}${sep}${defaultName}`, cancelled: false, error: '' }
  }

  try {
    const saved = await writer(res.path)
    rememberDir(saved.folder)
    try {
      await ElMessageBox.alert(`文件已保存到：\n${saved.path}`, '保存成功', {
        type: 'success',
        confirmButtonText: '打开所在文件夹',
        cancelButtonText: '关闭',
        showCancelButton: true,
        distinguishCancelAndClose: true,
        customClass: 'save-ok-box',
      })
      await api.open_folder(saved.folder)
    } catch {
      /* 用户点「关闭」 */
    }
    return { handled: true, saved }
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || e?.message || '保存失败')
    return { handled: true, saved: null }
  }
}
