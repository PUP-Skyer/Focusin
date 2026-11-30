import test from 'node:test'
import assert from 'node:assert/strict'
import { isQqExportFile, qqImportFeedback } from '../src/qq-import-view.js'

test('accepts only official txt and mht exports', () => {
  assert.equal(isQqExportFile({ name: '聊天记录.txt' }), true)
  assert.equal(isQqExportFile({ name: '聊天记录.MHT' }), true)
  assert.equal(isQqExportFile({ name: '聊天记录.bak' }), false)
  assert.equal(isQqExportFile(null), false)
})

test('formats import result with new and duplicate counts', () => {
  assert.equal(qqImportFeedback({ total: 3, new: 2, duplicates: 1, attachments: 1 }),
    '已导入 2 条新消息 · 跳过 1 条重复 · 提取 1 个附件')
})

test('rejects a real file larger than 50 MiB', () => {
  assert.equal(isQqExportFile({ name: '聊天记录.txt', size: 51 * 1024 * 1024 }), false)
  assert.equal(isQqExportFile({ name: '聊天记录.txt', size: 49 * 1024 * 1024 }), true)
})
