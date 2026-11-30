import { uploadQqExport } from './api.js'

export { uploadQqExport }

export const MAX_QQ_EXPORT_SIZE = 50 * 1024 * 1024

export function qqExportRejection(file) {
  if (!file || typeof file.name !== 'string') return 'invalid'
  if (!/\.(txt|mht)$/i.test(file.name)) return 'extension'
  const withinSize = Number.isFinite(file.size) ? file.size <= MAX_QQ_EXPORT_SIZE : true
  return withinSize ? '' : 'size'
}

export function isQqExportFile(file) {
  return qqExportRejection(file) === ''
}

export function qqImportFeedback(result) {
  return `已导入 ${result.new} 条新消息 · 跳过 ${result.duplicates} 条重复 · 提取 ${result.attachments} 个附件`
}
