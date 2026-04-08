import React from 'react'
import { Tag } from 'antd'

const STATUS_COLOR_MAP: Record<string, string> = {
  PENDING: 'default',
  RUNNING: 'processing',
  WAITING_APPROVAL: 'warning',
  PAUSED: 'gold',
  SUCCESS: 'success',
  FAILED: 'error',
  CANCELLED: 'default',
  SKIPPED: 'default',
  created: 'default'
}

export function renderStatusTag(status?: string) {
  const safeStatus = status || 'UNKNOWN'
  return <Tag color={STATUS_COLOR_MAP[safeStatus] || 'default'}>{safeStatus}</Tag>
}
