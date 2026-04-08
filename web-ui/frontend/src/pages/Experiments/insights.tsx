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
  }, [mergedScoringSummary])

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
                  title: CRITERIA_LABEL_MAP[criterion] || criterion,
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
