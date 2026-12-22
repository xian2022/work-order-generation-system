/**
 * 录入字段格式校验（与后端 input_validation 规则一致）。
 *
 * 数值型字段（valueType === 'number'）只允许数字、小数点与正负号，
 * 出现字母等内容时提示并阻止继续输入；文本型字段不做限制。
 */

// 整数 / 小数，可带正负号
const NUM_PATTERN = /^[+-]?(\d+(\.\d*)?|\.\d+)$/

export interface ValidatableField {
  key: string
  label: string
  group: string
  valueType?: string
}

export function isBlank(value: any): boolean {
  return value === null || value === undefined || (typeof value === 'string' && !value.trim())
}

export function isNumeric(value: any): boolean {
  if (typeof value === 'number') return Number.isFinite(value)
  if (typeof value === 'boolean') return false
  return NUM_PATTERN.test(String(value).trim())
}

/** 过滤掉数值字段里的非法字符（字母、中文、百分号等） */
export function sanitizeNumber(value: any): string {
  return String(value ?? '').replace(/[^\d.\-+]/g, '')
}

/** 返回错误提示；null 表示通过 */
export function checkFieldValue(field: ValidatableField, value: any): string | null {
  if (isBlank(value)) return null
  if (field.valueType !== 'number') return null
  if (isNumeric(value)) return null
  return `「${field.label}」应为数值，不能输入字母等内容`
}
