export function activeSubscriptionCount(c, accountId, subscriptions) {
  return subscriptions.filter(s => s.channel_key === c.key && s.active
    && (c.key !== 'email' || (s.account_key || '') === (accountId || ''))).length
}

export function connectorStatus(c, accountId, subscriptions) {
  if (!c.ready) return '实验预留'
  const configured = c.key === 'email'
    ? c.accounts?.some(a => a.account_key === accountId && a.configured)
    : c.configured
  if (!configured) return '待配置'
  const count = c.key === 'email'
    ? activeSubscriptionCount(c, accountId, subscriptions)
    : c.subscriptions
  return count ? '已连接 · 监听中' : '已连接'
}

export function isQqMail(c, accountId, fields = {}) {
  if (c.key !== 'email') return false
  const account = c.accounts?.find(a => a.account_key === accountId)
  const host = String(fields.host || account?.host || '').toLowerCase()
  const username = String(fields.username || account?.username || '').toLowerCase()
  return host.includes('qq.com') || host.includes('foxmail.com')
    || username.endsWith('@qq.com') || username.endsWith('@foxmail.com')
}

export function emptyConversationText(c) {
  if (c.key === 'wechat') return '没有发现会话，请检查数据库副本与密钥文件'
  if (c.key === 'email') return '没有发现可监听文件夹。请确认邮箱已开启 IMAP，并点击“刷新列表”。'
  if (c.key === 'feishu') return '没有发现会话（飞书需先把机器人拉进群）'
  return '没有发现可监听的会话。'
}
