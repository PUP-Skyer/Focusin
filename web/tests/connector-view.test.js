import test from 'node:test'
import assert from 'node:assert/strict'
import {
  activeSubscriptionCount,
  connectorStatus,
  emptyConversationText,
  isQqMail
} from '../src/connector-view.js'

const email = {
  key: 'email',
  ready: true,
  configured: true,
  subscriptions: 1,
  accounts: [
    { account_key: 'qq-main', configured: true, host: 'imap.qq.com', username: 'me@qq.com' },
    { account_key: 'gmail-main', configured: true, host: 'imap.gmail.com', username: 'me@gmail.com' }
  ]
}

const subscriptions = [
  { channel_key: 'email', account_key: 'gmail-main', active: 1 },
  { channel_key: 'email', account_key: 'gmail-main', active: 0 }
]

test('email status counts subscriptions only for the selected account', () => {
  assert.equal(activeSubscriptionCount(email, 'qq-main', subscriptions), 0)
  assert.equal(activeSubscriptionCount(email, 'gmail-main', subscriptions), 1)
  assert.equal(connectorStatus(email, 'qq-main', subscriptions), '已连接')
  assert.equal(connectorStatus(email, 'gmail-main', subscriptions), '已连接 · 监听中')
})

test('email status is pending for a new or unconfigured account', () => {
  assert.equal(connectorStatus(email, 'new', subscriptions), '待配置')
  assert.equal(connectorStatus(email, '', subscriptions), '待配置')
  assert.equal(connectorStatus({ ...email, accounts: [] }, 'new', []), '待配置')
})

test('non-email connector status keeps the existing behavior', () => {
  assert.equal(connectorStatus({ key: 'feishu', ready: true, configured: true, subscriptions: 2 }, '', []), '已连接 · 监听中')
  assert.equal(connectorStatus({ key: 'feishu', ready: true, configured: true, subscriptions: 0 }, '', []), '已连接')
  assert.equal(connectorStatus({ key: 'feishu', ready: true, configured: false }, '', []), '待配置')
  assert.equal(connectorStatus({ key: 'qq', ready: false }, '', []), '实验预留')
})

test('QQ Mail help appears for QQ hosts and QQ or Foxmail usernames', () => {
  assert.equal(isQqMail(email, 'qq-main', {}), true)
  assert.equal(isQqMail(email, 'gmail-main', {}), false)
  assert.equal(isQqMail(email, 'new', { host: 'imap.qq.com' }), true)
  assert.equal(isQqMail(email, 'new', { username: 'me@foxmail.com' }), true)
  assert.equal(isQqMail(email, 'new', { host: 'imap.qq.com', username: '' }), true)
  assert.equal(isQqMail({ key: 'feishu' }, '', { host: 'imap.qq.com' }), false)
})

test('empty conversation guidance is channel-specific', () => {
  assert.match(emptyConversationText({ key: 'email' }), /IMAP/)
  assert.match(emptyConversationText({ key: 'feishu' }), /机器人/)
  assert.match(emptyConversationText({ key: 'wechat' }), /数据库副本/)
  assert.match(emptyConversationText({ key: 'dingtalk' }), /没有发现/)
})
