/**
 * 桌面端（PyInstaller + pywebview 打包版）能力桥接。
 *
 * 打包版里页面跑在 pywebview 窗口内，浏览器式的 <a download> 下载既不落盘、
 * 用户也看不到文件去了哪里，所以桌面版统一改为：
 *   弹系统「另存为」对话框 → 用户自己选目录 → 后端直接写到该路径 → 回显完整路径。
 *
 * 开发模式（浏览器打开 5173）没有 window.pywebview，走原有的浏览器下载。
 */
export interface SavePathResult {
  ok: boolean
  path: string
  cancelled: boolean
  error: string
}

export interface DesktopApi {
  choose_save_path(defaultName: string, defaultDir: string): Promise<SavePathResult>
  open_folder(path: string): Promise<boolean>
  reveal_file(path: string): Promise<boolean>
}

declare global {
  interface Window {
    pywebview?: { api?: DesktopApi }
  }
}

let cached: DesktopApi | null | undefined = undefined

/** 是否运行在桌面打包版中 */
export function isDesktop(): boolean {
  return !!(window as any).pywebview?.api
}

/**
 * 获取桌面桥接对象；pywebview 是页面加载后才注入的，需要等 pywebviewready 事件
 * 或轮询就绪。返回 null 表示当前是浏览器环境。
 */
export async function getDesktopApi(timeout = 8000): Promise<DesktopApi | null> {
  if (cached !== undefined) return cached
  const ready = () => (window as any).pywebview?.api as DesktopApi | undefined

  const api = ready()
  if (api) {
    cached = api
    return cached
  }

  cached = await new Promise<DesktopApi | null>((resolve) => {
    let settled = false
    const done = (v: DesktopApi | null) => {
      if (settled) return
      settled = true
      resolve(v)
    }
    window.addEventListener('pywebviewready', () => done(ready() ?? null), { once: true })
    const timer = window.setInterval(() => {
      const a = ready()
      if (a) {
        window.clearInterval(timer)
        done(a)
      }
    }, 200)
    window.setTimeout(() => {
      window.clearInterval(timer)
      done(ready() ?? null)
    }, timeout)
  })
  return cached
}

/** 记住上次使用的目录，下次「另存为」以此为默认位置 */
export const LAST_DIR_KEY = 'jiagongdan.lastSaveDir'

export function rememberDir(folder: string) {
  try {
    if (folder) localStorage.setItem(LAST_DIR_KEY, folder)
  } catch {
    /* 忽略隐私模式下的存储失败 */
  }
}

export function lastDir(): string {
  try {
    return localStorage.getItem(LAST_DIR_KEY) || ''
  } catch {
    return ''
  }
}

/** 生成带时间戳的默认文件名，如 加工单_20261222_2315.xlsx */
export function stampedName(prefix: string, ext = 'xlsx'): string {
  const d = new Date()
  const p = (n: number) => String(n).padStart(2, '0')
  return `${prefix}_${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}_${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}.${ext}`
}

/** Blob 转 base64（用于把已下载的内容交给后端写到指定路径） */
export async function blobToBase64(blob: Blob): Promise<string> {
  const buf = await blob.arrayBuffer()
  const bytes = new Uint8Array(buf)
  let binary = ''
  const chunk = 0x8000
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk))
  }
  return btoa(binary)
}
