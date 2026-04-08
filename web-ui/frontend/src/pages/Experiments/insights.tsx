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
                        <Text type="secondary">{`${value.ties || 0} 平 / ${value.comparison_count || 0} 次`}</Text>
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
