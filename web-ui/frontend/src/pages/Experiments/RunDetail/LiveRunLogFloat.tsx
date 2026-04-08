import React, { useEffect, useMemo, useRef, useState } from 'react'
import { Badge, Button, FloatButton, Space, Tag, Typography } from 'antd'
import { ClearOutlined, CloseOutlined, CodeOutlined } from '@ant-design/icons'
import { SERVER_URL } from '@/utils'

const { Text } = Typography

const ACTIVE_RUN_STATUSES = new Set(['RUNNING', 'WAITING_APPROVAL', 'PAUSED'])
const FALLBACK_LOGGERS = new Set([
  'experiment_runner',
  'root',
  'hyper_rag',
  'nano-vectordb',
  'uvicorn.access',
  'uvicorn.error'
])
const MAX_LOG_LINES = 300

type LiveLogPayload = {
  type?: string
  level?: string
  message?: string
  timestamp?: number
  logger_name?: string
  run_id?: string | null
  stage_id?: string | null
}

type LiveLogEntry = {
  id: string
  timeLabel: string
  level: string
  loggerName: string
  message: string
  runId?: string | null
  stageId?: string | null
}

type LiveRunLogFloatProps = {
  runId?: string
  runStatus?: string | null
  sessionKey?: number
  refreshing?: boolean
  actionLoading?: boolean
  canContinueBatch?: boolean
  onRefresh?: () => void
  onContinueBatch?: () => void
}

function formatTimestamp(timestamp?: number) {
  if (!timestamp) {
    return '--:--:--'
  }
  const date = new Date(timestamp * 1000)
  if (Number.isNaN(date.getTime())) {
    return '--:--:--'
  }
  return date.toLocaleTimeString('zh-CN', { hour12: false })
}

function resolveLevelColor(level: string) {
  if (level === 'ERROR') {
    return '#ff7875'
  }
  if (level === 'WARNING') {
    return '#ffd666'
  }
  if (level === 'DEBUG') {
    return '#91caff'
  }
  return '#d9f7be'
}

function shouldDisplayLog(payload: LiveLogPayload, runId?: string, runStatus?: string | null) {
  if (!payload.message || !runId) {
    return false
  }

  if (payload.run_id === runId) {
    return true
  }

  if (payload.message.includes(runId)) {
    return true
  }

  if (ACTIVE_RUN_STATUSES.has(runStatus || '') && FALLBACK_LOGGERS.has(payload.logger_name || '')) {
    return true
  }

  return false
}

const LiveRunLogFloat: React.FC<LiveRunLogFloatProps> = ({
  runId,
  runStatus,
  sessionKey = 0,
  refreshing = false,
  actionLoading = false,
  canContinueBatch = false,
  onRefresh,
  onContinueBatch,
}) => {
  const [open, setOpen] = useState(false)
  const [connected, setConnected] = useState(false)
  const [logs, setLogs] = useState<LiveLogEntry[]>([])
  const [unreadCount, setUnreadCount] = useState(0)
  const wsRef = useRef<WebSocket | null>(null)
  const reconnectTimerRef = useRef<number | null>(null)
  const logsEndRef = useRef<HTMLDivElement | null>(null)
  const openRef = useRef(open)
  const runStatusRef = useRef(runStatus)

  useEffect(() => {
    openRef.current = open
    if (open) {
      setUnreadCount(0)
    }
  }, [open])

  useEffect(() => {
    runStatusRef.current = runStatus
  }, [runStatus])

  useEffect(() => {
    setLogs([])
    setUnreadCount(0)
  }, [runId])

  useEffect(() => {
    if (sessionKey > 0) {
      setLogs([])
      setUnreadCount(0)
      setOpen(true)
    }
  }, [sessionKey])

  useEffect(() => {
    if (!runId) {
      return undefined
    }

    let destroyed = false

    const connectWebSocket = () => {
      const wsUrl = SERVER_URL.replace(/^http/, 'ws') + '/ws'
      const socket = new WebSocket(wsUrl)
      wsRef.current = socket

      socket.onopen = () => {
        if (!destroyed) {
          setConnected(true)
        }
      }

      socket.onmessage = event => {
        try {
          const payload = JSON.parse(event.data) as LiveLogPayload
          if (!['log', 'console'].includes(payload.type || '')) {
            return
          }
          if (!shouldDisplayLog(payload, runId, runStatusRef.current)) {
            return
          }

          const entry: LiveLogEntry = {
            id: `${Date.now()}_${Math.random().toString(36).slice(2)}`,
            timeLabel: formatTimestamp(payload.timestamp),
            level: payload.level || 'INFO',
            loggerName: payload.logger_name || payload.type || 'log',
            message: payload.message || '',
            runId: payload.run_id,
            stageId: payload.stage_id,
          }

          setLogs(previous => [...previous.slice(-(MAX_LOG_LINES - 1)), entry])
          if (!openRef.current) {
            setUnreadCount(previous => previous + 1)
          }
        } catch (error) {
          console.error('解析实验实时日志失败:', error)
        }
      }

      socket.onerror = () => {
        if (!destroyed) {
          setConnected(false)
        }
      }

      socket.onclose = () => {
        if (destroyed) {
          return
        }
        setConnected(false)
        reconnectTimerRef.current = window.setTimeout(connectWebSocket, 3000)
      }
    }

    connectWebSocket()

    return () => {
      destroyed = true
      setConnected(false)
      if (reconnectTimerRef.current !== null) {
        window.clearTimeout(reconnectTimerRef.current)
      }
      if (wsRef.current) {
        wsRef.current.close()
        wsRef.current = null
      }
    }
  }, [runId])

  useEffect(() => {
    if (!open || !logs.length) {
      return
    }
    logsEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [logs, open])

  const unreadBadge = useMemo(() => {
    if (!unreadCount) {
      return undefined
    }
    return unreadCount > 99 ? '99+' : unreadCount
  }, [unreadCount])

  return (
    <>
      {open ? (
        <div
          style={{
            position: 'fixed',
            right: 24,
            bottom: 96,
            width: 680,
            maxWidth: 'calc(100vw - 32px)',
            zIndex: 1001,
            background: '#06080d',
            border: '1px solid rgba(90, 98, 116, 0.7)',
            borderRadius: 16,
            boxShadow: '0 18px 48px rgba(0, 0, 0, 0.32)',
            overflow: 'hidden'
          }}
        >
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              padding: '12px 14px',
              borderBottom: '1px solid rgba(90, 98, 116, 0.5)',
              background:
                'linear-gradient(135deg, rgba(23, 28, 40, 0.95) 0%, rgba(10, 14, 22, 0.92) 100%)'
            }}
          >
            <Space direction="vertical" size={2}>
              <Space size={8}>
                <Badge color={connected ? '#52c41a' : '#faad14'} />
                <Text style={{ color: '#f5f5f5', fontWeight: 600 }}>实时日志</Text>
                <Tag color={connected ? 'success' : 'warning'} style={{ marginInlineEnd: 0 }}>
                  {connected ? '已连接' : '重连中'}
                </Tag>
              </Space>
              <Text style={{ color: '#8c98ad', fontSize: 12 }}>
                运行：{runId}，仅保留最近 {MAX_LOG_LINES} 条
              </Text>
            </Space>
            <Space>
              <Button size="small" icon={<CloseOutlined />} onClick={() => setOpen(false)}>
                收起
              </Button>
            </Space>
          </div>

          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: 12,
              padding: '12px 14px',
              borderBottom: '1px solid rgba(90, 98, 116, 0.3)',
              background: 'rgba(8, 12, 18, 0.96)'
            }}
          >
            <Space wrap>
              <Button type="primary" loading={refreshing} onClick={onRefresh}>
                刷新运行
              </Button>
              <Button
                type="primary"
                loading={actionLoading}
                disabled={!canContinueBatch}
                onClick={onContinueBatch}
                style={{
                  background: canContinueBatch ? '#fa8c16' : undefined,
                  borderColor: canContinueBatch ? '#fa8c16' : undefined,
                  boxShadow: canContinueBatch ? '0 0 0 1px rgba(250, 140, 22, 0.15)' : undefined,
                }}
              >
                继续下一批
              </Button>
            </Space>
            <Button
              size="small"
              icon={<ClearOutlined />}
              onClick={() => {
                setLogs([])
                setUnreadCount(0)
              }}
            >
              清空日志
            </Button>
          </div>

          <div
            style={{
              maxHeight: 420,
              overflowY: 'auto',
              padding: '12px 14px',
              background:
                'radial-gradient(circle at top left, rgba(24, 32, 46, 0.42), transparent 36%), #05070a'
            }}
          >
            {logs.length ? (
              logs.map(log => (
                <div
                  key={log.id}
                  style={{
                    display: 'flex',
                    gap: 10,
                    padding: '4px 0',
                    color: '#f5f5f5',
                    fontSize: 12,
                    lineHeight: 1.65,
                    fontFamily:
                      '"SFMono-Regular", "JetBrains Mono", Consolas, "Liberation Mono", Menlo, monospace',
                    borderBottom: '1px solid rgba(55, 65, 81, 0.24)'
                  }}
                >
                  <span style={{ flexShrink: 0, color: '#7f8a9b' }}>{log.timeLabel}</span>
                  <span style={{ flexShrink: 0, color: resolveLevelColor(log.level), minWidth: 52 }}>
                    {log.level}
                  </span>
                  <span style={{ flexShrink: 0, color: '#8cb4ff' }}>{log.loggerName}</span>
                  {log.stageId ? (
                    <span style={{ flexShrink: 0, color: '#b37feb' }}>{log.stageId}</span>
                  ) : null}
                  <span style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word', flex: 1 }}>{log.message}</span>
                </div>
              ))
            ) : (
              <div style={{ padding: '36px 0', textAlign: 'center', color: '#7f8a9b', fontSize: 12 }}>
                当前还没有捕获到新的实时日志
              </div>
            )}
            <div ref={logsEndRef} />
          </div>
        </div>
      ) : null}

      <FloatButton
        icon={<CodeOutlined />}
        tooltip={<div>实时日志</div>}
        badge={unreadBadge ? { count: unreadBadge, color: '#1677ff' } : undefined}
        onClick={() => setOpen(true)}
      />
    </>
  )
}

export default LiveRunLogFloat
