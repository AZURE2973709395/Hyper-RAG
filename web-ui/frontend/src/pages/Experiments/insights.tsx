import React, { useMemo, useState } from 'react'
import { InfoCircleOutlined } from '@ant-design/icons'
import {
  Alert,
  Card,
  Col,
  Descriptions,
  Empty,
  InputNumber,
  Progress,
  Row,
  Select,
  Space,
  Spin,
  Statistic,
  Table,
  Tag,
  Tooltip,
  Typography,
} from 'antd'
import {
  ExperimentRunArtifact,
  ExperimentResultSnapshot,
  ExperimentResultStageProfile,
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

function getProfileModelLabel(profile?: ExperimentResultStageProfile | null) {
  return profile?.model?.model_name || '-'
}

function getProfilePromptLabel(profile?: ExperimentResultStageProfile | null) {
  if (!profile?.prompt_template) {
    return '-'
  }
  return `${profile.prompt_template.length} chars`
}

function getSnapshotDisplayLabel(snapshot: ExperimentResultSnapshot) {
  const answerModel = getProfileModelLabel(snapshot.answer_generation_profile)
  const scoringModel = getProfileModelLabel(snapshot.scoring_evaluation_profile)
  return `${snapshot.created_at || snapshot.snapshot_id} | 答案:${answerModel} / 评测:${scoringModel}`
}

type MetricHelpConfig = {
  label: string
  formula: string
  description: string
}

const DIAGNOSTIC_METRIC_HELP: Record<string, MetricHelpConfig> = {
  exact_match: {
    label: 'EM',
    formula: 'EM = 完全匹配题数 / 题目总数 × 100%',
    description: '预测答案在归一化后与某个标准答案完全一致则记为命中，衡量严格正确率。',
  },
  precision: {
    label: '精确率',
    formula: 'Precision = 重合词数 / 预测答案词数 × 100%',
    description: '表示生成答案中有多少内容与标准答案重合，值越高说明答案更少“多说”。',
  },
  recall: {
    label: '召回率',
    formula: 'Recall = 重合词数 / 标准答案词数 × 100%',
    description: '表示标准答案中的关键信息被回答覆盖了多少，值越高说明答案漏掉的信息更少。',
  },
  token_f1: {
    label: 'F1',
    formula: 'F1 = 2 × Precision × Recall / (Precision + Recall)',
    description: '综合平衡精确率与召回率，适合衡量答案与标准答案的整体词面接近程度。',
  },
  support_precision: {
    label: '支撑精确率',
    formula: '支撑精确率 = 有效证据块数 / 检索证据块总数 × 100%',
    description: '衡量检索出的文本块中有多少是真正与参考支撑上下文对齐的有效证据。',
  },
  support_recall: {
    label: '支撑召回率',
    formula: '支撑召回率 = 已覆盖支撑片段数 / 支撑片段总数 × 100%',
    description: '衡量参考支撑上下文中有多少片段被当前检索结果成功覆盖。',
  },
  support_f1: {
    label: '支撑F1',
    formula: '支撑F1 = 2 × 支撑精确率 × 支撑召回率 / (支撑精确率 + 支撑召回率)',
    description: '综合衡量证据检索的准确性与完整性，用于反映检索阶段是否真正找对了支撑证据。',
  },
  combined_answer_hit_rate: {
    label: '综合证据命中',
    formula: '命中率 = 综合命中题数 / 题目总数 × 100%',
    description: '只要实体、关系、文本三类证据的合并结果中包含标准答案，就记为命中。',
  },
  entity_answer_hit_rate: {
    label: '实体命中',
    formula: '命中率 = 实体证据命中题数 / 题目总数 × 100%',
    description: '统计检索到的实体信息中是否直接覆盖标准答案。',
  },
  relation_answer_hit_rate: {
    label: '关系命中',
    formula: '命中率 = 关系证据命中题数 / 题目总数 × 100%',
    description: '统计检索到的关系边或超边信息中是否直接覆盖标准答案。',
  },
  text_answer_hit_rate: {
    label: '文本命中',
    formula: '命中率 = 文本证据命中题数 / 题目总数 × 100%',
    description: '统计检索出的文本块内容中是否直接包含标准答案。',
  },
  avg_evidence_density: {
    label: '证据密度',
    formula: '证据密度 = (实体数 + 关系数) / 文本块数',
    description: '衡量每个文本块平均承载多少结构化证据，越高通常说明信息更集中。',
  },
  avg_context_redundancy_ratio: {
    label: '上下文冗余',
    formula: '冗余率 = 重复文本块数 / 文本块总数 × 100%',
    description: '衡量检索上下文中重复内容的比例，越高说明重复堆料越明显。',
  },
  noise_rate: {
    label: '噪声率',
    formula: '噪声率 = 无效证据块数 / 检索证据块总数 × 100%',
    description: '表示检索出的文本块中有多少与支撑上下文无关，越低越好。',
  },
  useful_context_ratio: {
    label: '有效上下文占比',
    formula: '有效上下文占比 = 有效证据块数 / 检索证据块总数 × 100%',
    description: '与噪声率互补，表示检索上下文中真正有帮助的证据比例。',
  },
  avg_answer_context_ratio: {
    label: '答案/上下文比',
    formula: '答案/上下文比 = 答案长度 / 上下文总长度 × 100%',
    description: '衡量输入了多少上下文才产出当前答案，可辅助判断检索是否过量。',
  },
  faithfulness: {
    label: '忠实性',
    formula: '忠实性 = 被证据支持的答案Token数 / 答案Token总数 × 100%',
    description: '启发式衡量答案内容有多少能够在检索证据中找到支撑，越高越好。',
  },
  hallucination_rate: {
    label: '幻觉率',
    formula: '幻觉率 = 1 - 忠实性',
    description: '启发式衡量答案中有多少内容无法被当前证据支持，越低越好。',
  },
  graph_path_hit_rate: {
    label: '图谱路径命中',
    formula: '命中率 = 同时命中实体证据与关系证据的题数 / 题目总数 × 100%',
    description: '启发式指标，表示图谱中的实体线索和关系线索是否共同覆盖了参考支撑上下文。',
  },
  minimal_support_set_coverage: {
    label: '最小支持覆盖',
    formula: '覆盖率 = 已命中的最小支持证据数 / 最小支持证据集大小 × 100%',
    description: '以问题所需的最小支撑证据集为目标，衡量系统实际覆盖了其中多少关键证据。',
  },
  minimal_support_set_hit_rate: {
    label: '最小支持命中',
    formula: '命中率 = 完整覆盖最小支持集的问题数 / 题目总数 × 100%',
    description: '只有当问题所需的最小支撑证据全部被检索到时才记为命中，适合论文主结论使用。',
  },
  key_evidence_mrr: {
    label: '关键证据 MRR',
    formula: 'MRR = 平均(1 / 首个关键证据排名) × 100%',
    description: '衡量首个关键证据是否排在前面，越高说明排序越利于 LLM 直接利用。',
  },
  key_evidence_recall_at_2: {
    label: 'R@2',
    formula: 'R@2 = 前 2 个检索结果命中的支撑片段数 / 支撑片段总数 × 100%',
    description: '衡量只看前 2 个检索文本块时，系统已经召回了多少参考支撑证据。',
  },
  key_evidence_recall_at_5: {
    label: 'R@5',
    formula: 'R@5 = 前 5 个检索结果命中的支撑片段数 / 支撑片段总数 × 100%',
    description: '衡量只看前 5 个检索文本块时，系统已经召回了多少参考支撑证据。',
  },
  key_evidence_ndcg_at_5: {
    label: '关键证据 nDCG@5',
    formula: 'nDCG@5 = DCG@5 / IDCG@5 × 100%',
    description: '衡量前 5 个检索结果中关键证据的排序质量，越高说明高价值证据越集中在前列。',
  },
  avg_context_char_count: {
    label: '平均上下文长度',
    formula: '平均上下文长度 = 上下文总字符数 / 回答总数',
    description: '统计单次回答平均消耗的上下文字符规模。',
  },
}

function renderMetricHeader(metricKey: string) {
  const config = DIAGNOSTIC_METRIC_HELP[metricKey]
  if (!config) {
    return <span>{metricKey}</span>
  }
  return (
    <Space size={4}>
      <span>{config.label}</span>
      <Tooltip
        title={
          <div style={{ maxWidth: 320 }}>
            <div style={{ fontWeight: 600, marginBottom: 6 }}>{config.label}</div>
            <div style={{ marginBottom: 6 }}>{config.formula}</div>
            <div>{config.description}</div>
          </div>
        }
      >
        <InfoCircleOutlined style={{ color: '#8c8c8c' }} />
      </Tooltip>
    </Space>
  )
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

type ExperimentLowScoreCaseRow = {
  key: string
  rank: number
  mode: string
  question_index: number
  question: string
  average_score: number
  weakest_criterion?: string | null
  weakest_score?: number
  criterion_scores?: Record<string, number>
  answer_preview?: string
  reference_preview?: string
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

type MetricTableField = {
  key: string
  source: 'automatic' | 'response'
  width?: number
  transform?: (value: unknown) => number
}

const ANSWER_MATCH_FIELDS: MetricTableField[] = [
  { key: 'exact_match', source: 'automatic', width: 96 },
  { key: 'precision', source: 'automatic', width: 110 },
  { key: 'recall', source: 'automatic', width: 110 },
  { key: 'token_f1', source: 'automatic', width: 96 },
]

const EVIDENCE_COVERAGE_FIELDS: MetricTableField[] = [
  { key: 'support_precision', source: 'automatic', width: 124 },
  { key: 'support_recall', source: 'automatic', width: 124 },
  { key: 'support_f1', source: 'automatic', width: 112 },
  { key: 'combined_answer_hit_rate', source: 'automatic', width: 120 },
  { key: 'entity_answer_hit_rate', source: 'automatic', width: 110 },
  { key: 'relation_answer_hit_rate', source: 'automatic', width: 110 },
  { key: 'text_answer_hit_rate', source: 'automatic', width: 110 },
  { key: 'graph_path_hit_rate', source: 'automatic', width: 124 },
]

const CONTEXT_QUALITY_FIELDS: MetricTableField[] = [
  { key: 'avg_evidence_density', source: 'response', width: 110 },
  {
    key: 'avg_context_redundancy_ratio',
    source: 'response',
    width: 120,
    transform: value => Number(value || 0) * 100,
  },
  { key: 'noise_rate', source: 'automatic', width: 110 },
  { key: 'useful_context_ratio', source: 'automatic', width: 136 },
  {
    key: 'avg_answer_context_ratio',
    source: 'response',
    width: 130,
    transform: value => Number(value || 0) * 100,
  },
  { key: 'faithfulness', source: 'automatic', width: 110 },
  { key: 'hallucination_rate', source: 'automatic', width: 110 },
  { key: 'avg_context_char_count', source: 'response', width: 130 },
]

const PAPER_CORE_FIELDS: MetricTableField[] = [
  { key: 'minimal_support_set_coverage', source: 'automatic', width: 132 },
  { key: 'minimal_support_set_hit_rate', source: 'automatic', width: 132 },
  { key: 'key_evidence_mrr', source: 'automatic', width: 128 },
  { key: 'key_evidence_recall_at_2', source: 'automatic', width: 96 },
  { key: 'key_evidence_recall_at_5', source: 'automatic', width: 96 },
  { key: 'key_evidence_ndcg_at_5', source: 'automatic', width: 146 },
]

const HIGHLIGHT_RETRIEVAL_FIELDS: MetricTableField[] = [
  { key: 'token_f1', source: 'automatic', width: 96 },
  { key: 'support_f1', source: 'automatic', width: 112 },
  { key: 'useful_context_ratio', source: 'automatic', width: 136 },
  { key: 'faithfulness', source: 'automatic', width: 110 },
  { key: 'graph_path_hit_rate', source: 'automatic', width: 124 },
]

function getMetricFieldValue(record: ExperimentScoringRow, field: MetricTableField) {
  const source = field.source === 'automatic' ? record.automatic_metrics : record.response_stats
  const rawValue = source?.[field.key]
  return field.transform ? field.transform(rawValue) : rawValue
}

type MetricComparisonChartProps = {
  rows: ExperimentScoringRow[]
  fields: MetricTableField[]
  caption: string
}

const MetricComparisonChart: React.FC<MetricComparisonChartProps> = ({ rows, fields, caption }) => {
  if (!rows.length || !fields.length) {
    return <Empty description="暂无指标图表" />
  }

  return (
    <div>
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
          gap: 12,
        }}
      >
        {fields.map(field => (
          <div
            key={field.key}
            style={{
              borderRadius: 16,
              padding: 14,
              border: '1px solid #e5eef9',
              background: 'linear-gradient(180deg, rgba(248,250,252,0.96) 0%, rgba(255,255,255,1) 100%)',
            }}
          >
            <div style={{ marginBottom: 12 }}>{renderMetricHeader(field.key)}</div>
            <Space direction="vertical" size={10} style={{ width: '100%' }}>
              {rows.map((row, index) => {
                const value = Number(getMetricFieldValue(row, field) || 0)
                const percent = toScorePercent(value)
                const color = getModeColor(index)
                return (
                  <div key={`${field.key}-${row.mode}`}>
                    <Space style={{ width: '100%', justifyContent: 'space-between' }}>
                      <Text strong style={{ color }}>
                        {row.mode}
                      </Text>
                      <Text>{formatNumber(value)}</Text>
                    </Space>
                    <div
                      style={{
                        marginTop: 6,
                        height: 10,
                        borderRadius: 999,
                        background: '#edf2f7',
                        overflow: 'hidden',
                      }}
                    >
                      <div
                        style={{
                          width: `${percent}%`,
                          height: '100%',
                          borderRadius: 999,
                          background: `linear-gradient(90deg, ${color} 0%, ${color}aa 100%)`,
                          boxShadow: `0 4px 12px ${color}22`,
                        }}
                      />
                    </div>
                  </div>
                )
              })}
            </Space>
          </div>
        ))}
      </div>
      <Text type="secondary" style={{ display: 'block', marginTop: 10 }}>
        {caption}
      </Text>
    </div>
  )
}

const ScoringDiagnosticsTable: React.FC<
  ScoringDiagnosticsTableProps & {
    fields: MetricTableField[]
  }
> = ({ rows, fields }) => {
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
        ...fields.map(field => ({
          title: renderMetricHeader(field.key),
          width: field.width || 120,
          render: (_: unknown, record: ExperimentScoringRow) =>
            formatNumber(getMetricFieldValue(record, field)),
        })),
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
  resultSnapshots?: ExperimentResultSnapshot[]
  currentStageProfiles?: Record<string, ExperimentResultStageProfile>
}

export const ExperimentInsightsPanels: React.FC<ExperimentInsightsPanelsProps> = ({
  loading,
  scoringSummary,
  selectionSummary,
  runSummary,
  resultSnapshots,
  currentStageProfiles,
}) => {
  const [lowScoreModeFilter, setLowScoreModeFilter] = useState<string>('ALL')
  const [lowScoreThreshold, setLowScoreThreshold] = useState<number>(100)
  const [selectedSnapshotId, setSelectedSnapshotId] = useState<string>()
  const mergedScoringSummary = scoringSummary || runSummary?.scoring_summary || null
  const mergedSelectionSummary = selectionSummary || runSummary?.selection_summary || null
  const mergedCurrentStageProfiles = currentStageProfiles || runSummary?.result_stage_profiles || {}
  const availableSnapshots = resultSnapshots || []
  const effectiveSnapshotId =
    selectedSnapshotId && availableSnapshots.some(snapshot => snapshot.snapshot_id === selectedSnapshotId)
      ? selectedSnapshotId
      : availableSnapshots[0]?.snapshot_id
  const selectedSnapshot =
    availableSnapshots.find(snapshot => snapshot.snapshot_id === effectiveSnapshotId) || null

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

  const snapshotComparisonRows = useMemo(() => {
    const snapshotScoringSummary = selectedSnapshot?.scoring_summary
    if (!mergedScoringSummary && !snapshotScoringSummary) {
      return []
    }
    const modeSet = new Set<string>([
      ...Object.keys(mergedScoringSummary?.by_mode || {}),
      ...Object.keys(snapshotScoringSummary?.by_mode || {}),
    ])
    return Array.from(modeSet)
      .sort()
      .map(mode => {
        const currentMode = mergedScoringSummary?.by_mode?.[mode]
        const snapshotMode = snapshotScoringSummary?.by_mode?.[mode]
        const currentTokenF1 = Number(
          currentMode?.automatic_metrics?.token_f1 ||
            mergedScoringSummary?.automatic_metrics?.by_mode?.[mode]?.token_f1 ||
            0
        )
        const snapshotTokenF1 = Number(
          snapshotMode?.automatic_metrics?.token_f1 ||
            snapshotScoringSummary?.automatic_metrics?.by_mode?.[mode]?.token_f1 ||
            0
        )
        const currentSupportHit = Number(
          currentMode?.automatic_metrics?.minimal_support_set_hit_rate ||
            mergedScoringSummary?.automatic_metrics?.by_mode?.[mode]?.minimal_support_set_hit_rate ||
            0
        )
        const snapshotSupportHit = Number(
          snapshotMode?.automatic_metrics?.minimal_support_set_hit_rate ||
            snapshotScoringSummary?.automatic_metrics?.by_mode?.[mode]?.minimal_support_set_hit_rate ||
            0
        )
        return {
          key: mode,
          mode,
          currentAverageScore: Number(currentMode?.average_score || 0),
          snapshotAverageScore: Number(snapshotMode?.average_score || 0),
          averageScoreDelta: Number(currentMode?.average_score || 0) - Number(snapshotMode?.average_score || 0),
          currentTokenF1,
          snapshotTokenF1,
          tokenF1Delta: currentTokenF1 - snapshotTokenF1,
          currentSupportHit,
          snapshotSupportHit,
          supportHitDelta: currentSupportHit - snapshotSupportHit,
        }
      })
  }, [mergedScoringSummary, selectedSnapshot])

  const lowScoreRows = useMemo(
    () =>
      (mergedScoringSummary?.low_score_cases || []).map(item => ({
        key: `${item.mode}-${item.question_index}-${item.rank || 0}`,
        rank: item.rank || 0,
        mode: item.mode,
        question_index: item.question_index,
        question: item.question,
        average_score: item.average_score,
        weakest_criterion: item.weakest_criterion,
        weakest_score: item.weakest_score,
        criterion_scores: item.criterion_scores || {},
        answer_preview: item.answer_preview || '',
        reference_preview: item.reference_preview || '',
      })),
    [mergedScoringSummary]
  ) as ExperimentLowScoreCaseRow[]

  const lowScoreModeOptions = useMemo(() => {
    const modes = Array.from(new Set(lowScoreRows.map(item => item.mode))).sort()
    return [
      { label: '全部模式', value: 'ALL' },
      ...modes.map(mode => ({ label: mode, value: mode })),
    ]
  }, [lowScoreRows])

  const filteredLowScoreRows = useMemo(
    () =>
      lowScoreRows.filter(item => {
        if (lowScoreModeFilter !== 'ALL' && item.mode !== lowScoreModeFilter) {
          return false
        }
        return Number(item.average_score || 0) <= Number(lowScoreThreshold || 100)
      }),
    [lowScoreModeFilter, lowScoreRows, lowScoreThreshold]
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

  const hasAnyInsight = Boolean(
    runSummary || mergedScoringSummary || mergedSelectionSummary || availableSnapshots.length
  )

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
      {availableSnapshots.length ? (
        <Card
          title="结果版本对比"
          extra={
            <Select
              style={{ minWidth: 360 }}
              value={effectiveSnapshotId}
              onChange={value => setSelectedSnapshotId(value)}
              options={availableSnapshots.map(snapshot => ({
                label: getSnapshotDisplayLabel(snapshot),
                value: snapshot.snapshot_id,
              }))}
            />
          }
        >
          {selectedSnapshot ? (
            <Space direction="vertical" size={16} style={{ width: '100%' }}>
              <Row gutter={[16, 16]}>
                <Col xs={24} xl={12}>
                  <Card size="small" title="当前结果">
                    <Descriptions bordered size="small" column={1}>
                      <Descriptions.Item label="答案生成模型">
                        {getProfileModelLabel(mergedCurrentStageProfiles['06_answer_generation'])}
                      </Descriptions.Item>
                      <Descriptions.Item label="评分评测模型">
                        {getProfileModelLabel(mergedCurrentStageProfiles['07_scoring_evaluation'])}
                      </Descriptions.Item>
                      <Descriptions.Item label="评分 Prompt">
                        {getProfilePromptLabel(mergedCurrentStageProfiles['07_scoring_evaluation'])}
                      </Descriptions.Item>
                      <Descriptions.Item label="最佳模式">
                        {mergedScoringSummary?.best_mode || '-'}
                      </Descriptions.Item>
                    </Descriptions>
                  </Card>
                </Col>
                <Col xs={24} xl={12}>
                  <Card size="small" title="历史快照">
                    <Descriptions bordered size="small" column={1}>
                      <Descriptions.Item label="归档时间">
                        {selectedSnapshot.created_at || '-'}
                      </Descriptions.Item>
                      <Descriptions.Item label="答案生成模型">
                        {getProfileModelLabel(selectedSnapshot.answer_generation_profile)}
                      </Descriptions.Item>
                      <Descriptions.Item label="评分评测模型">
                        {getProfileModelLabel(selectedSnapshot.scoring_evaluation_profile)}
                      </Descriptions.Item>
                      <Descriptions.Item label="评分 Prompt">
                        {getProfilePromptLabel(selectedSnapshot.scoring_evaluation_profile)}
                      </Descriptions.Item>
                      <Descriptions.Item label="最佳模式">
                        {selectedSnapshot.scoring_summary?.best_mode || '-'}
                      </Descriptions.Item>
                    </Descriptions>
                  </Card>
                </Col>
              </Row>

              {snapshotComparisonRows.length ? (
                <Table
                  size="small"
                  pagination={false}
                  rowKey="key"
                  dataSource={snapshotComparisonRows}
                  columns={[
                    {
                      title: '模式',
                      dataIndex: 'mode',
                    },
                    {
                      title: '当前评分',
                      dataIndex: 'currentAverageScore',
                      render: value => formatNumber(value),
                    },
                    {
                      title: '历史评分',
                      dataIndex: 'snapshotAverageScore',
                      render: value => formatNumber(value),
                    },
                    {
                      title: '评分差值',
                      dataIndex: 'averageScoreDelta',
                      render: value => (
                        <Text type={Number(value) >= 0 ? 'success' : 'danger'}>
                          {Number(value) >= 0 ? '+' : ''}
                          {formatNumber(value)}
                        </Text>
                      ),
                    },
                    {
                      title: '当前 F1',
                      dataIndex: 'currentTokenF1',
                      render: value => formatNumber(value),
                    },
                    {
                      title: '历史 F1',
                      dataIndex: 'snapshotTokenF1',
                      render: value => formatNumber(value),
                    },
                    {
                      title: '当前最小支持命中',
                      dataIndex: 'currentSupportHit',
                      render: value => `${formatNumber(value)}%`,
                    },
                    {
                      title: '历史最小支持命中',
                      dataIndex: 'snapshotSupportHit',
                      render: value => `${formatNumber(value)}%`,
                    },
                  ]}
                />
              ) : (
                <Alert
                  type="info"
                  showIcon
                  message="该历史快照暂无可对比的评分汇总"
                  description="通常说明该次归档发生在评分阶段之前，或者当时尚未生成评分摘要。"
                />
              )}
            </Space>
          ) : (
            <Empty description="暂无可对比的历史快照" />
          )}
        </Card>
      ) : null}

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
            <Card
              size="small"
              title="检索诊断与论文指标"
              style={{ marginTop: 16 }}
              extra={<Text type="secondary">已按用途拆分展示，不再堆叠在单表中</Text>}
            >
              <Row gutter={[16, 16]} style={{ marginBottom: 4 }}>
                <Col xs={24} xl={12}>
                  <Card
                    size="small"
                    type="inner"
                    title="论文核心指标图表"
                    extra={<Tag color="processing">论文重点</Tag>}
                  >
                    <MetricComparisonChart
                      rows={scoringRows}
                      fields={PAPER_CORE_FIELDS}
                      caption="聚焦“是否找到了关键证据、关键证据是否排在前面”这两个论文核心问题。"
                    />
                  </Card>
                </Col>
                <Col xs={24} xl={12}>
                  <Card size="small" type="inner" title="关键检索质量图表">
                    <MetricComparisonChart
                      rows={scoringRows}
                      fields={HIGHLIGHT_RETRIEVAL_FIELDS}
                      caption="优先展示更适合横向比较的高值更优指标，便于快速判断不同模式的整体检索质量。"
                    />
                  </Card>
                </Col>
              </Row>
              <Row gutter={[16, 16]}>
                <Col xs={24} xl={12}>
                  <Card size="small" type="inner" title="答案匹配指标">
                    <ScoringDiagnosticsTable rows={scoringRows} fields={ANSWER_MATCH_FIELDS} />
                  </Card>
                </Col>
                <Col xs={24} xl={12}>
                  <Card
                    size="small"
                    type="inner"
                    title="论文核心指标"
                    extra={<Tag color="processing">论文重点</Tag>}
                  >
                    <ScoringDiagnosticsTable rows={scoringRows} fields={PAPER_CORE_FIELDS} />
                  </Card>
                </Col>
                <Col xs={24}>
                  <Card size="small" type="inner" title="证据覆盖指标">
                    <ScoringDiagnosticsTable rows={scoringRows} fields={EVIDENCE_COVERAGE_FIELDS} />
                  </Card>
                </Col>
                <Col xs={24}>
                  <Card size="small" type="inner" title="上下文质量指标">
                    <ScoringDiagnosticsTable rows={scoringRows} fields={CONTEXT_QUALITY_FIELDS} />
                  </Card>
                </Col>
              </Row>
            </Card>
          ) : null}
          {lowScoreRows.length ? (
            <Card
              size="small"
              title="低分案例"
              style={{ marginTop: 16 }}
              extra={
                <Text type="secondary">
                  已记录 {mergedScoringSummary?.low_score_case_count || lowScoreRows.length} 条评分明细中的低分候选，按平均分升序保留前 {lowScoreRows.length} 条
                </Text>
              }
            >
              <Space wrap style={{ marginBottom: 16 }}>
                <Select
                  value={lowScoreModeFilter}
                  options={lowScoreModeOptions}
                  onChange={setLowScoreModeFilter}
                  style={{ width: 180 }}
                />
                <Space size={6}>
                  <Text type="secondary">分数阈值 ≤</Text>
                  <InputNumber
                    min={0}
                    max={100}
                    value={lowScoreThreshold}
                    onChange={value => setLowScoreThreshold(Number(value ?? 100))}
                  />
                </Space>
                <Text type="secondary">用于快速筛出最值得做误差分析的问题</Text>
              </Space>
              <Table
                size="small"
                rowKey="key"
                dataSource={filteredLowScoreRows}
                pagination={{ pageSize: 8, showSizeChanger: false }}
                scroll={{ x: 1300 }}
                columns={[
                  {
                    title: '排名',
                    dataIndex: 'rank',
                    width: 72,
                  },
                  {
                    title: '模式',
                    dataIndex: 'mode',
                    width: 110,
                    render: value => <Tag color="blue">{value}</Tag>,
                  },
                  {
                    title: '题号',
                    dataIndex: 'question_index',
                    width: 80,
                    render: value => Number(value) + 1,
                  },
                  {
                    title: '平均分',
                    dataIndex: 'average_score',
                    width: 180,
                    render: value => (
                      <Space direction="vertical" size={2} style={{ width: '100%' }}>
                        <Text strong>{formatNumber(value)}</Text>
                        <Progress
                          percent={toScorePercent(value)}
                          showInfo={false}
                          size="small"
                          strokeColor={Number(value) < 60 ? '#ff4d4f' : Number(value) < 75 ? '#faad14' : '#1677ff'}
                        />
                      </Space>
                    ),
                  },
                  {
                    title: '最弱维度',
                    width: 160,
                    render: (_, record) =>
                      record.weakest_criterion ? (
                        <Space direction="vertical" size={2}>
                          <Text>{getCriterionLabel(record.weakest_criterion)}</Text>
                          <Text type="secondary">{formatNumber(record.weakest_score)}</Text>
                        </Space>
                      ) : (
                        '-'
                      ),
                  },
                  {
                    title: '问题',
                    dataIndex: 'question',
                    width: 260,
                    render: value => (
                      <Text style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
                        {value || '-'}
                      </Text>
                    ),
                  },
                  {
                    title: '答案摘要',
                    dataIndex: 'answer_preview',
                    width: 340,
                    render: value => (
                      <Text type="secondary" style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
                        {value || '-'}
                      </Text>
                    ),
                  },
                  {
                    title: '参考证据摘要',
                    dataIndex: 'reference_preview',
                    width: 340,
                    render: value => (
                      <Text type="secondary" style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
                        {value || '-'}
                      </Text>
                    ),
                  },
                ]}
                locale={{ emptyText: '当前筛选条件下没有低分案例' }}
              />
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
