import React, { useMemo } from 'react'
import {
  Alert,
  Card,
  Col,
  Empty,
  Progress,
  Row,
  Space,
  Spin,
  Statistic,
  Table,
  Tag,
  Typography,
} from 'antd'
import {
  ExperimentRunArtifact,
  ExperimentRunSummary,
  ExperimentScoringSummary,
  ExperimentSelectionSummary,
} from './api'
import { renderStatusTag } from './status'

const { Text } = Typography

const CRITERIA_LABEL_MAP: Record<string, string> = {
  Comprehensiveness: '完整性',
  Diversity: '多样性',
  Empowerment: '启发性',
  Logical: '逻辑性',
  Readability: '可读性',
  Accuracy: '准确性',
  Relevance: '相关性',
  Coherence: '连贯性',
  Clarity: '清晰度',
  Flexibility: '灵活性',
}

const MODE_COLOR_PALETTE = ['#1677ff', '#13c2c2', '#722ed1', '#fa8c16', '#52c41a', '#eb2f96']

export const SUMMARY_ARTIFACT_IDS = {
  scoring: '07_scoring_summary.json',
  selection: '08_selection_summary.json',
  run: '09_run_summary.json',
} as const

function formatNumber(value?: number | null) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return '-'
  }
  return Number(value).toFixed(Number.isInteger(Number(value)) ? 0 : 2)
}

export function formatDuration(ms?: number | null) {
  const safeMs = Number(ms || 0)
  if (!safeMs) {
    return '0 ms'
  }
  if (safeMs < 1000) {
    return `${safeMs} ms`
  }
  if (safeMs < 60_000) {
    return `${(safeMs / 1000).toFixed(2)} s`
  }
  const minutes = Math.floor(safeMs / 60_000)
  const seconds = ((safeMs % 60_000) / 1000).toFixed(1)
  return `${minutes} min ${seconds} s`
}

function toScorePercent(score?: number | null) {
  const safeScore = Number(score || 0)
  return Math.max(0, Math.min(100, safeScore))
}

function getModeColor(index: number) {
  return MODE_COLOR_PALETTE[index % MODE_COLOR_PALETTE.length]
}

function getCriterionLabel(criterion: string) {
  return CRITERIA_LABEL_MAP[criterion] || criterion
}

export function getSummaryArtifactId(
  artifacts: ExperimentRunArtifact[] | undefined,
  artifactId: string
) {
  return artifacts?.some(artifact => artifact.artifact_id === artifactId) ? artifactId : null
}

export function hasInsightArtifacts(artifacts?: ExperimentRunArtifact[]) {
  return Boolean(
    getSummaryArtifactId(artifacts, SUMMARY_ARTIFACT_IDS.scoring) ||
      getSummaryArtifactId(artifacts, SUMMARY_ARTIFACT_IDS.selection) ||
      getSummaryArtifactId(artifacts, SUMMARY_ARTIFACT_IDS.run)
  )
}

type ExperimentScoringRow = {
  key: string
  mode: string
  rank: number | string
  average_score: number
  scored_item_count: number
  criterion_averages: Record<string, number>
  automatic_metrics: Record<string, number>
  response_stats: Record<string, number>
}

type SelectionRankedRow = {
  key: string
  mode: string
  wins: number
  losses: number
  ties: number
  comparison_count: number
  win_rate: number
  non_tie_win_rate: number
  tie_rate: number
  net_win_rate: number
  elo_score: number
}

type ScoringBarChartProps = {
  rows: ExperimentScoringRow[]
  bestMode?: string | null
}

const ScoringBarChart: React.FC<ScoringBarChartProps> = ({ rows, bestMode }) => {
  const chartHeight = 220

  if (!rows.length) {
    return <Empty description="暂无评分结果" />
  }

  return (
    <div>
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: '42px minmax(0, 1fr)',
          gap: 12,
        }}
      >
        <div
          style={{
            height: chartHeight,
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'space-between',
            alignItems: 'flex-end',
            color: '#8c8c8c',
            fontSize: 12,
            paddingBottom: 32,
          }}
        >
          {[100, 75, 50, 25, 0].map(value => (
            <span key={value}>{value}</span>
          ))}
        </div>
        <div>
          <div
            style={{
              position: 'relative',
              height: chartHeight,
              padding: '8px 12px 32px',
              borderRadius: 16,
              background:
                'linear-gradient(180deg, rgba(22,119,255,0.06) 0%, rgba(22,119,255,0.01) 100%)',
              border: '1px solid #e5eef9',
              overflow: 'hidden',
            }}
          >
            {[0, 25, 50, 75, 100].map(value => (
              <div
                key={value}
                style={{
                  position: 'absolute',
                  left: 12,
                  right: 12,
                  bottom: 32 + value * ((chartHeight - 40) / 100),
                  borderTop: value === 0 ? '1.5px solid #cbd5e1' : '1px dashed #dbe6f3',
                }}
              />
            ))}

            <div
              style={{
                position: 'relative',
                zIndex: 1,
                height: '100%',
                display: 'flex',
                alignItems: 'flex-end',
                gap: 16,
              }}
            >
              {rows.map((row, index) => {
                const percent = Math.max(8, toScorePercent(row.average_score))
                const color = getModeColor(index)
                return (
                  <div
                    key={row.mode}
                    style={{
                      flex: 1,
                      minWidth: 0,
                      display: 'flex',
                      flexDirection: 'column',
                      alignItems: 'center',
                      justifyContent: 'flex-end',
                      gap: 8,
                    }}
                  >
                    <Text strong style={{ color }}>
                      {formatNumber(row.average_score)}
                    </Text>
                    <div
                      style={{
                        width: '100%',
                        maxWidth: 62,
                        height: `${percent}%`,
                        minHeight: 18,
                        borderRadius: '16px 16px 8px 8px',
                        background: `linear-gradient(180deg, ${color} 0%, rgba(255,255,255,0.14) 100%)`,
                        boxShadow: `0 10px 24px ${color}33`,
                        border: `1px solid ${color}`,
                      }}
                    />
                    <div style={{ textAlign: 'center' }}>
                      <Text strong>{row.mode}</Text>
                      <div style={{ marginTop: 2 }}>
                        {bestMode === row.mode ? <Tag color="gold">Best</Tag> : null}
                      </div>
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        {`${row.scored_item_count} 条`}
                      </Text>
                    </div>
                  </div>
                )
              })}
            </div>
          </div>
        </div>
      </div>
      <Text type="secondary" style={{ display: 'block', marginTop: 10 }}>
        柱高表示各模式平均分，满分按 100 计算。
      </Text>
    </div>
  )
}

type ScoringRadarChartProps = {
  criteria: string[]
  rows: ExperimentScoringRow[]
}

const ScoringRadarChart: React.FC<ScoringRadarChartProps> = ({ criteria, rows }) => {
  const chartSize = 360
  const center = chartSize / 2
  const radius = 114
  const levels = [20, 40, 60, 80, 100]

  const geometry = useMemo(() => {
    if (criteria.length < 3 || !rows.length) {
      return null
    }

    const angleStep = (Math.PI * 2) / criteria.length
    const axisPoints = criteria.map((criterion, index) => {
      const angle = -Math.PI / 2 + index * angleStep
      const outerX = center + Math.cos(angle) * radius
      const outerY = center + Math.sin(angle) * radius
      const labelX = center + Math.cos(angle) * (radius + 28)
      const labelY = center + Math.sin(angle) * (radius + 28)

      return {
        criterion,
        angle,
        outerX,
        outerY,
        labelX,
        labelY,
      }
    })

    const gridPolygons = levels.map(level => {
      const r = radius * (level / 100)
      return axisPoints
        .map(point => `${center + Math.cos(point.angle) * r},${center + Math.sin(point.angle) * r}`)
        .join(' ')
    })

    const datasets = rows.map((row, index) => {
      const color = getModeColor(index)
      const points = axisPoints.map(point => {
        const rawValue = Number(row.criterion_averages?.[point.criterion] || 0)
        const value = Math.max(0, Math.min(100, rawValue))
        const r = radius * (value / 100)
        return {
          x: center + Math.cos(point.angle) * r,
          y: center + Math.sin(point.angle) * r,
          value,
        }
      })

      return {
        mode: row.mode,
        color,
        polygon: points.map(point => `${point.x},${point.y}`).join(' '),
        points,
      }
    })

    return {
      axisPoints,
      gridPolygons,
      datasets,
    }
  }, [center, criteria, radius, rows])

  if (!geometry) {
    return <Empty description="评分维度不足，暂时无法生成雷达图" />
  }

  return (
    <div>
      <div
        style={{
          borderRadius: 16,
          border: '1px solid #e5eef9',
          background: 'linear-gradient(180deg, rgba(19,194,194,0.05) 0%, rgba(19,194,194,0.01) 100%)',
          padding: 12,
        }}
      >
        <svg viewBox={`0 0 ${chartSize} ${chartSize}`} width="100%" role="img" aria-label="多维评分雷达图">
          {geometry.gridPolygons.map((polygon, index) => (
            <polygon
              key={levels[index]}
              points={polygon}
              fill={index % 2 === 0 ? '#f8fbff' : '#ffffff'}
              stroke="#dbe6f3"
              strokeWidth={1}
            />
          ))}

          {geometry.axisPoints.map(point => (
            <g key={point.criterion}>
              <line x1={center} y1={center} x2={point.outerX} y2={point.outerY} stroke="#dbe6f3" strokeWidth={1} />
              <text
                x={point.labelX}
                y={point.labelY}
                fontSize="12"
                fill="#475569"
                textAnchor={point.labelX > center + 8 ? 'start' : point.labelX < center - 8 ? 'end' : 'middle'}
                dominantBaseline={point.labelY > center + 8 ? 'hanging' : point.labelY < center - 8 ? 'auto' : 'middle'}
              >
                {getCriterionLabel(point.criterion)}
              </text>
            </g>
          ))}

          {levels.map(level => (
            <text
              key={level}
              x={center}
              y={center - radius * (level / 100) - 4}
              fontSize="10"
              fill="#94a3b8"
              textAnchor="middle"
            >
              {level}
            </text>
          ))}

          {geometry.datasets.map(dataset => (
            <g key={dataset.mode}>
              <polygon
                points={dataset.polygon}
                fill={dataset.color}
                fillOpacity={0.12}
                stroke={dataset.color}
                strokeWidth={2}
              />
              {dataset.points.map((point, index) => (
                <circle
                  key={`${dataset.mode}-${criteria[index]}`}
                  cx={point.x}
                  cy={point.y}
                  r={4}
                  fill={dataset.color}
                  stroke="#ffffff"
                  strokeWidth={1.5}
                />
              ))}
            </g>
          ))}
        </svg>
      </div>

      <Space wrap size={[8, 8]} style={{ marginTop: 12 }}>
        {geometry.datasets.map(dataset => (
          <Tag
            key={dataset.mode}
            style={{
              borderColor: `${dataset.color}55`,
              color: dataset.color,
              background: `${dataset.color}12`,
            }}
          >
            {dataset.mode}
          </Tag>
        ))}
      </Space>

      <Text type="secondary" style={{ display: 'block', marginTop: 10 }}>
        当前基于 {criteria.length} 个评分维度绘制，自动兼容 5 维、6 维及更多维度。
      </Text>
    </div>
  )
}

type ScoringDiagnosticsTableProps = {
  rows: ExperimentScoringRow[]
}

const ScoringDiagnosticsTable: React.FC<ScoringDiagnosticsTableProps> = ({ rows }) => {
  if (!rows.length) {
    return <Empty description="暂无检索诊断结果" />
  }

  return (
    <Table
      size="small"
      pagination={false}
      rowKey="mode"
      dataSource={rows}
      scroll={{ x: 'max-content' }}
      columns={[
        {
          title: '模式',
          dataIndex: 'mode',
          fixed: 'left',
          width: 120,
          render: value => <Text strong>{value}</Text>,
        },
        {
          title: 'EM',
          width: 96,
          render: (_, record) => formatNumber(record.automatic_metrics?.exact_match),
        },
        {
          title: 'F1',
          width: 96,
          render: (_, record) => formatNumber(record.automatic_metrics?.token_f1),
        },
        {
          title: '综合证据命中',
          width: 120,
          render: (_, record) => formatNumber(record.automatic_metrics?.combined_answer_hit_rate),
        },
        {
          title: '实体命中',
          width: 110,
          render: (_, record) => formatNumber(record.automatic_metrics?.entity_answer_hit_rate),
        },
        {
          title: '关系命中',
          width: 110,
          render: (_, record) => formatNumber(record.automatic_metrics?.relation_answer_hit_rate),
        },
        {
          title: '文本命中',
          width: 110,
          render: (_, record) => formatNumber(record.automatic_metrics?.text_answer_hit_rate),
        },
        {
          title: '证据密度',
          width: 110,
          render: (_, record) => formatNumber(record.response_stats?.avg_evidence_density),
        },
        {
          title: '上下文冗余',
          width: 120,
          render: (_, record) => formatNumber(Number(record.response_stats?.avg_context_redundancy_ratio || 0) * 100),
        },
        {
          title: '答案/上下文比',
          width: 130,
          render: (_, record) => formatNumber(Number(record.response_stats?.avg_answer_context_ratio || 0) * 100),
        },
        {
          title: '平均上下文长度',
          width: 130,
          render: (_, record) => formatNumber(record.response_stats?.avg_context_char_count),
        },
      ]}
    />
  )
}

type SelectionLeaderboardProps = {
  rows: SelectionRankedRow[]
  bestMode?: string | null
}

const SelectionLeaderboard: React.FC<SelectionLeaderboardProps> = ({ rows, bestMode }) => {
  if (!rows.length) {
    return <Empty description="暂无选择评估结果" />
  }

  return (
    <Row gutter={[16, 16]}>
      {rows.map((row, index) => {
        const color = getModeColor(index)
        return (
          <Col key={row.mode} xs={24} md={12} xl={8}>
            <div
              style={{
                height: '100%',
                borderRadius: 18,
                padding: 16,
                background: `linear-gradient(180deg, ${color}14 0%, rgba(255,255,255,0.95) 100%)`,
                border: `1px solid ${color}44`,
                boxShadow: `0 8px 24px ${color}18`,
              }}
            >
              <Space align="start" style={{ width: '100%', justifyContent: 'space-between' }}>
                <div>
                  <Space>
                    <Tag color={bestMode === row.mode ? 'gold' : 'blue'}>{`#${index + 1}`}</Tag>
                    <Text strong style={{ fontSize: 16 }}>
                      {row.mode}
                    </Text>
                    {bestMode === row.mode ? <Tag color="gold">Best</Tag> : null}
                  </Space>
                  <div style={{ marginTop: 10 }}>
                    <Text type="secondary">Elo</Text>
                    <div style={{ fontSize: 28, fontWeight: 700, color }}>{formatNumber(row.elo_score)}</div>
                  </div>
                </div>
                <div style={{ textAlign: 'right' }}>
                  <div>
                    <Text type="secondary">胜率</Text>
                    <div style={{ fontWeight: 700 }}>{`${formatNumber(row.win_rate)}%`}</div>
                  </div>
                  <div style={{ marginTop: 12 }}>
                    <Text type="secondary">净胜率</Text>
                    <div style={{ fontWeight: 700 }}>{`${formatNumber(row.net_win_rate)}%`}</div>
                  </div>
                </div>
              </Space>
              <div style={{ marginTop: 14 }}>
                <Progress percent={toScorePercent(row.win_rate)} showInfo={false} strokeColor={color} />
              </div>
              <Space wrap size={[8, 8]} style={{ marginTop: 12 }}>
                <Tag>{`${row.wins} 胜`}</Tag>
                <Tag>{`${row.losses} 负`}</Tag>
                <Tag>{`${row.ties} 平`}</Tag>
                <Tag>{`${row.comparison_count} 场`}</Tag>
              </Space>
            </div>
          </Col>
        )
      })}
    </Row>
  )
}

type SelectionHeatmapProps = {
  modes: string[]
  matrix: Record<string, Record<string, any>>
}

const SelectionHeatmap: React.FC<SelectionHeatmapProps> = ({ modes, matrix }) => {
  if (modes.length < 2) {
    return <Empty description="模式数量不足，暂时无法生成热力图" />
  }

  const gridTemplateColumns = `120px repeat(${modes.length}, minmax(96px, 1fr))`

  return (
    <div>
      <div
        style={{
          display: 'grid',
          gridTemplateColumns,
          border: '1px solid #e5eef9',
          borderRadius: 16,
          overflow: 'hidden',
        }}
      >
        <div style={{ padding: 12, background: '#f8fbff', borderRight: '1px solid #e5eef9' }} />
        {modes.map(mode => (
          <div
            key={`head-${mode}`}
            style={{
              padding: 12,
              background: '#f8fbff',
              borderLeft: '1px solid #e5eef9',
              fontWeight: 600,
              textAlign: 'center',
            }}
          >
            {mode}
          </div>
        ))}

        {modes.map(rowMode => (
          <React.Fragment key={rowMode}>
            <div
              style={{
                padding: 12,
                background: '#f8fbff',
                borderTop: '1px solid #e5eef9',
                borderRight: '1px solid #e5eef9',
                fontWeight: 600,
              }}
            >
              {rowMode}
            </div>
            {modes.map(colMode => {
              if (rowMode === colMode) {
                return (
                  <div
                    key={`${rowMode}-${colMode}`}
                    style={{
                      padding: 12,
                      borderTop: '1px solid #e5eef9',
                      borderLeft: '1px solid #e5eef9',
                      background: '#fafafa',
                      textAlign: 'center',
                      color: '#94a3b8',
                    }}
                  >
                    -
                  </div>
                )
              }
              const cell = matrix?.[rowMode]?.[colMode]
              const winRate = Number(cell?.win_rate || 0)
              const opacity = Math.max(0.12, winRate / 100)
              return (
                <div
                  key={`${rowMode}-${colMode}`}
                  style={{
                    padding: 12,
                    borderTop: '1px solid #e5eef9',
                    borderLeft: '1px solid #e5eef9',
                    background: `rgba(22, 119, 255, ${opacity})`,
                    color: winRate >= 65 ? '#ffffff' : '#0f172a',
                    textAlign: 'center',
                  }}
                >
                  <div style={{ fontWeight: 700 }}>{`${formatNumber(winRate)}%`}</div>
                  <div style={{ fontSize: 12 }}>{`${cell?.wins || 0} / ${cell?.comparison_count || 0}`}</div>
                </div>
              )
            })}
          </React.Fragment>
        ))}
      </div>
      <Text type="secondary" style={{ display: 'block', marginTop: 10 }}>
        单元格表示行模式对列模式的胜率，颜色越深代表优势越明显。
      </Text>
    </div>
  )
}

type SelectionPairStackedChartProps = {
  rows: Array<Record<string, any>>
}

const SelectionPairStackedChart: React.FC<SelectionPairStackedChartProps> = ({ rows }) => {
  if (!rows.length) {
    return <Empty description="暂无可比较的模式对" />
  }

  return (
    <Space direction="vertical" size={12} style={{ width: '100%' }}>
      {rows.map((row, index) => {
        const total = Math.max(Number(row.comparison_count || 0), 1)
        const aWins = Number(row.winner_counts?.[row.mode_a] || 0)
        const bWins = Number(row.winner_counts?.[row.mode_b] || 0)
        const ties = Number(row.winner_counts?.tie || 0)
        return (
          <div key={row.key}>
            <Space style={{ width: '100%', justifyContent: 'space-between' }}>
              <Text strong>{`${row.mode_a} vs ${row.mode_b}`}</Text>
              <Text type="secondary">{`${row.comparison_count || 0} 次`}</Text>
            </Space>
            <div
              style={{
                display: 'flex',
                width: '100%',
                height: 18,
                marginTop: 8,
                overflow: 'hidden',
                borderRadius: 999,
                background: '#eef2ff',
              }}
            >
              <div style={{ width: `${(aWins / total) * 100}%`, background: getModeColor(index) }} />
              <div style={{ width: `${(ties / total) * 100}%`, background: '#cbd5e1' }} />
              <div style={{ width: `${(bWins / total) * 100}%`, background: getModeColor(index + 1) }} />
            </div>
            <Space wrap size={[8, 8]} style={{ marginTop: 8 }}>
              <Tag color="blue">{`${row.mode_a} ${aWins}`}</Tag>
              <Tag>{`平局 ${ties}`}</Tag>
              <Tag color="purple">{`${row.mode_b} ${bWins}`}</Tag>
            </Space>
          </div>
        )
      })}
    </Space>
  )
}

type SelectionCriterionBreakdownProps = {
  rows: Array<{
    criterion: string
    counts: Record<string, number>
  }>
  modes: string[]
}

const SelectionCriterionBreakdown: React.FC<SelectionCriterionBreakdownProps> = ({ rows, modes }) => {
  if (!rows.length) {
    return <Empty description="暂无维度级胜负数据" />
  }

  const maxCount = Math.max(
    ...rows.flatMap(row => modes.map(mode => Number(row.counts?.[mode] || 0))),
    1
  )

  return (
    <Space direction="vertical" size={14} style={{ width: '100%' }}>
      {rows.map(row => (
        <div key={row.criterion}>
          <Text strong>{getCriterionLabel(row.criterion)}</Text>
          <div style={{ marginTop: 8, display: 'grid', gap: 8 }}>
            {modes.map((mode, index) => {
              const value = Number(row.counts?.[mode] || 0)
              return (
                <div key={`${row.criterion}-${mode}`} style={{ display: 'grid', gridTemplateColumns: '88px 1fr 48px', gap: 10, alignItems: 'center' }}>
                  <Text type="secondary">{mode}</Text>
                  <div style={{ height: 10, borderRadius: 999, background: '#eef2ff', overflow: 'hidden' }}>
                    <div
                      style={{
                        width: `${(value / maxCount) * 100}%`,
                        height: '100%',
                        borderRadius: 999,
                        background: getModeColor(index),
                      }}
                    />
                  </div>
                  <Text>{value}</Text>
                </div>
              )
            })}
          </div>
        </div>
      ))}
    </Space>
  )
}

type ExperimentInsightsPanelsProps = {
  loading?: boolean
  scoringSummary?: ExperimentScoringSummary | null
  selectionSummary?: ExperimentSelectionSummary | null
  runSummary?: ExperimentRunSummary | null
}

export const ExperimentInsightsPanels: React.FC<ExperimentInsightsPanelsProps> = ({
  loading,
  scoringSummary,
  selectionSummary,
  runSummary,
}) => {
  const mergedScoringSummary = scoringSummary || runSummary?.scoring_summary || null
  const mergedSelectionSummary = selectionSummary || runSummary?.selection_summary || null

  const scoringCriteria = useMemo(() => {
    const criteria = new Set<string>()
    Object.values(mergedScoringSummary?.by_mode || {}).forEach(item => {
      Object.keys(item?.criterion_averages || {}).forEach(key => criteria.add(key))
    })
    return Array.from(criteria)
  }, [mergedScoringSummary])

  const scoringRows = useMemo(() => {
    const rankedModes = mergedScoringSummary?.ranked_modes || []
    const rankMap = new Map(rankedModes.map((item, index) => [item.mode, index + 1]))
    return Object.entries(mergedScoringSummary?.by_mode || {})
      .map(([mode, summary]) => ({
        key: mode,
        mode,
        rank: rankMap.get(mode) || '-',
        average_score: summary.average_score || 0,
        scored_item_count: summary.scored_item_count || 0,
        criterion_averages: summary.criterion_averages || {},
        automatic_metrics:
          summary.automatic_metrics ||
          mergedScoringSummary?.automatic_metrics?.by_mode?.[mode] ||
          {},
        response_stats:
          summary.response_stats ||
          mergedScoringSummary?.response_stats?.[mode] ||
          {},
      }))
      .sort((left, right) => Number(right.average_score || 0) - Number(left.average_score || 0))
  }, [mergedScoringSummary]) as ExperimentScoringRow[]

  const scoringTotalItems = useMemo(
    () =>
      scoringRows.reduce(
        (total, item) => total + Number(item.scored_item_count || 0),
        0
      ),
    [scoringRows]
  )

  const selectionModes = useMemo(() => {
    const modes = new Set<string>()
    Object.keys(mergedSelectionSummary?.winner_matrix || {}).forEach(mode => modes.add(mode))
    ;(mergedSelectionSummary?.pairs || []).forEach(pair => {
      modes.add(pair.mode_a)
      modes.add(pair.mode_b)
    })
    return Array.from(modes).sort()
  }, [mergedSelectionSummary])

  const selectionPairRows = useMemo(
    () =>
      (mergedSelectionSummary?.pairs || []).map(pair => ({
        key: `${pair.mode_a}-${pair.mode_b}`,
        ...pair,
      })),
    [mergedSelectionSummary]
  )

  const selectionRankedRows = useMemo(
    () =>
      (
        ((mergedSelectionSummary?.ranked_modes as SelectionRankedRow[] | undefined) ||
          Object.values(mergedSelectionSummary?.mode_stats || {})) as SelectionRankedRow[]
      ).sort(
        (left, right) =>
          Number(right.elo_score || 0) - Number(left.elo_score || 0) ||
          Number(right.win_rate || 0) - Number(left.win_rate || 0)
      ),
    [mergedSelectionSummary]
  )

  const selectionTotalComparisons = useMemo(
    () =>
      selectionPairRows.reduce(
        (total, item) => total + Number(item.comparison_count || 0),
        0
      ),
    [selectionPairRows]
  )

  const selectionMatrixRows = useMemo(
    () =>
      selectionModes.map(mode => {
        const row: Record<string, any> = { key: mode, mode }
        selectionModes.forEach(targetMode => {
          row[targetMode] =
            mode === targetMode
              ? null
              : mergedSelectionSummary?.winner_matrix?.[mode]?.[targetMode] || null
        })
        return row
      }),
    [mergedSelectionSummary, selectionModes]
  )

  const selectionCriterionRows = useMemo(
    () =>
      Object.values(mergedSelectionSummary?.criterion_summary || {}).map(item => ({
        criterion: item?.criterion || '',
        counts: item?.winner_counts || {},
      })),
    [mergedSelectionSummary]
  )

  const hasAnyInsight = Boolean(runSummary || mergedScoringSummary || mergedSelectionSummary)

  if (!hasAnyInsight) {
    return loading ? (
      <div style={{ display: 'flex', justifyContent: 'center', padding: '48px 0' }}>
        <Spin />
      </div>
    ) : (
      <Empty description="当前运行还没有可展示的评估结果" />
    )
  }

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      {runSummary ? (
        <Card
          title="运行汇总"
          extra={runSummary.generated_at ? <Text type="secondary">{runSummary.generated_at}</Text> : null}
        >
          <Row gutter={[16, 16]}>
            <Col xs={24} sm={12} xl={6}>
              <Statistic title="问题数" value={runSummary.question_count || 0} />
            </Col>
            <Col xs={24} sm={12} xl={6}>
              <Statistic title="回答模式数" value={runSummary.answer_mode_count || 0} />
            </Col>
            <Col xs={24} sm={12} xl={6}>
              <Statistic
                title="最佳模式"
                value={runSummary.best_mode_by_scoring || 'N/A'}
              />
            </Col>
            <Col xs={24} sm={12} xl={6}>
              <Statistic
                title="总耗时"
                value={formatDuration(runSummary.totals?.duration_ms)}
              />
            </Col>
          </Row>
          {(runSummary.stage_overview || []).length ? (
            <Table
              style={{ marginTop: 16 }}
              size="small"
              pagination={false}
              rowKey="stage_id"
              dataSource={runSummary.stage_overview}
              columns={[
                {
                  title: '阶段',
                  dataIndex: 'stage_name',
                },
                {
                  title: '状态',
                  dataIndex: 'status',
                  render: value => renderStatusTag(value),
                },
                {
                  title: '批次进度',
                  render: (_, record) =>
                    record.batch_total ? `${record.batch_done || 0} / ${record.batch_total}` : '-',
                },
                {
                  title: '耗时',
                  dataIndex: 'duration_ms',
                  render: value => formatDuration(value),
                },
              ]}
            />
          ) : null}
        </Card>
      ) : null}

      {mergedScoringSummary ? (
        <Card
          title="评分评估"
          extra={
            mergedScoringSummary.generated_at ? (
              <Text type="secondary">{mergedScoringSummary.generated_at}</Text>
            ) : null
          }
        >
          <Row gutter={[16, 16]}>
            <Col xs={24} sm={12} xl={8}>
              <Statistic title="最佳模式" value={mergedScoringSummary.best_mode || 'N/A'} />
            </Col>
            <Col xs={24} sm={12} xl={8}>
              <Statistic title="参与模式数" value={mergedScoringSummary.mode_count || scoringRows.length} />
            </Col>
            <Col xs={24} sm={12} xl={8}>
              <Statistic title="累计评分条目" value={scoringTotalItems} />
            </Col>
          </Row>
          {scoringRows.length ? (
            <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
              <Col xs={24} xl={10}>
                <Card size="small" title="模式平均分柱状图">
                  <ScoringBarChart rows={scoringRows} bestMode={mergedScoringSummary.best_mode} />
                </Card>
              </Col>
              <Col xs={24} xl={14}>
                <Card
                  size="small"
                  title={`多维评分雷达图${scoringCriteria.length ? ` · ${scoringCriteria.length} 维` : ''}`}
                >
                  <ScoringRadarChart criteria={scoringCriteria} rows={scoringRows} />
                </Card>
              </Col>
            </Row>
          ) : null}
          {scoringRows.length ? (
            <Table
              style={{ marginTop: 16 }}
              size="small"
              pagination={false}
              rowKey="mode"
              dataSource={scoringRows}
              scroll={{ x: 'max-content' }}
              columns={[
                {
                  title: '排名',
                  dataIndex: 'rank',
                  width: 72,
                },
                {
                  title: '模式',
                  dataIndex: 'mode',
                  width: 140,
                  render: value => (
                    <Space>
                      <Text strong>{value}</Text>
                      {mergedScoringSummary.best_mode === value ? <Tag color="gold">Best</Tag> : null}
                    </Space>
                  ),
                },
                {
                  title: '平均分',
                  dataIndex: 'average_score',
                  width: 260,
                  render: value => (
                    <Space direction="vertical" size={2} style={{ width: '100%' }}>
                      <Text strong>{formatNumber(value)}</Text>
                      <Progress
                        percent={toScorePercent(value)}
                        showInfo={false}
                        size="small"
                        strokeColor="#1677ff"
                      />
                    </Space>
                  ),
                },
                {
                  title: '评分样本数',
                  dataIndex: 'scored_item_count',
                  width: 120,
                },
                ...scoringCriteria.map(criterion => ({
                  title: getCriterionLabel(criterion),
                  dataIndex: ['criterion_averages', criterion],
                  width: 120,
                  render: value => formatNumber(value),
                })),
              ]}
            />
          ) : (
            <Empty description="暂无评分结果" />
          )}
          {scoringRows.length ? (
            <Card size="small" title="检索诊断" style={{ marginTop: 16 }}>
              <ScoringDiagnosticsTable rows={scoringRows} />
            </Card>
          ) : null}
        </Card>
      ) : null}

      {mergedSelectionSummary ? (
        <Card
          title="选择评估"
          extra={
            mergedSelectionSummary.generated_at ? (
              <Text type="secondary">{mergedSelectionSummary.generated_at}</Text>
            ) : null
          }
        >
          {mergedSelectionSummary.note ? (
            <Alert
              style={{ marginBottom: 16 }}
              type="info"
              showIcon
              message={mergedSelectionSummary.note}
            />
          ) : null}
          <Row gutter={[16, 16]}>
            <Col xs={24} sm={12} xl={8}>
              <Statistic
                title="对比模式数"
                value={mergedSelectionSummary.mode_count || selectionModes.length}
              />
            </Col>
            <Col xs={24} sm={12} xl={8}>
              <Statistic
                title="模式对数量"
                value={mergedSelectionSummary.comparison_pair_count || selectionPairRows.length}
              />
            </Col>
            <Col xs={24} sm={12} xl={8}>
              <Statistic title="总对比次数" value={selectionTotalComparisons} />
            </Col>
          </Row>

          {selectionRankedRows.length ? (
            <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
              <Col xs={24}>
                <Card size="small" title="模式排行榜">
                  <SelectionLeaderboard
                    rows={selectionRankedRows}
                    bestMode={mergedSelectionSummary.best_mode}
                  />
                </Card>
              </Col>
            </Row>
          ) : null}

          {selectionModes.length > 1 ? (
            <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
              <Col xs={24} xl={12}>
                <Card size="small" title="胜率热力图">
                  <SelectionHeatmap
                    modes={selectionModes}
                    matrix={mergedSelectionSummary.winner_matrix || {}}
                  />
                </Card>
              </Col>
              <Col xs={24} xl={12}>
                <Card size="small" title="模式对胜负分布">
                  <SelectionPairStackedChart rows={selectionPairRows} />
                </Card>
              </Col>
            </Row>
          ) : null}

          {selectionCriterionRows.length ? (
            <Card size="small" title="维度胜场分布" style={{ marginTop: 16 }}>
              <SelectionCriterionBreakdown rows={selectionCriterionRows} modes={selectionModes} />
            </Card>
          ) : null}

          {selectionPairRows.length ? (
            <Table
              style={{ marginTop: 16 }}
              size="small"
              pagination={false}
              rowKey="key"
              dataSource={selectionPairRows}
              columns={[
                {
                  title: '模式 A',
                  dataIndex: 'mode_a',
                },
                {
                  title: '模式 B',
                  dataIndex: 'mode_b',
                },
                {
                  title: '比较次数',
                  dataIndex: 'comparison_count',
                  render: value => value || 0,
                },
                {
                  title: 'A 胜率',
                  render: (_, record) => `${formatNumber(record.mode_a_win_rate)}%`,
                },
                {
                  title: 'B 胜率',
                  render: (_, record) => `${formatNumber(record.mode_b_win_rate)}%`,
                },
                {
                  title: 'A 胜',
                  render: (_, record) => record.winner_counts?.[record.mode_a] || 0,
                },
                {
                  title: 'B 胜',
                  render: (_, record) => record.winner_counts?.[record.mode_b] || 0,
                },
                {
                  title: '平局',
                  render: (_, record) => record.winner_counts?.tie || 0,
                },
              ]}
            />
          ) : null}

          {selectionModes.length > 1 ? (
            <Table
              style={{ marginTop: 16 }}
              size="small"
              pagination={false}
              rowKey="key"
              dataSource={selectionMatrixRows}
              scroll={{ x: 'max-content' }}
              columns={[
                {
                  title: '胜负矩阵',
                  dataIndex: 'mode',
                  fixed: 'left',
                  width: 140,
                  render: value => <Text strong>{value}</Text>,
                },
                ...selectionModes.map(mode => ({
                  title: mode,
                  dataIndex: mode,
                  width: 180,
                  render: (value: any, record: Record<string, any>) => {
                    if (record.mode === mode) {
                      return <Text type="secondary">当前模式</Text>
                    }
                    if (!value) {
                      return '-'
                    }
                    return (
                      <Space direction="vertical" size={0}>
                        <Text>{`${value.wins || 0} 胜 / ${value.losses || 0} 负`}</Text>
                        <Text type="secondary">
                          {`${formatNumber(value.win_rate)}% 胜率 / ${value.ties || 0} 平`}
                        </Text>
                      </Space>
                    )
                  },
                })),
              ]}
            />
          ) : null}
        </Card>
      ) : null}
    </Space>
  )
}
