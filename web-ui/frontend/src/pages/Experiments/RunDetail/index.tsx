import React, { useEffect, useMemo, useState } from 'react'
import { QuestionCircleOutlined } from '@ant-design/icons'
import {
  Alert,
  Button,
  Card,
  Col,
  Collapse,
  Descriptions,
  Empty,
  Form,
  Input,
  InputNumber,
  List,
  Modal,
  Progress,
  Row,
  Select,
  Space,
  Spin,
  Statistic,
  Steps,
  Switch,
  Tabs,
  Tag,
  Tooltip,
  Typography,
  message
} from 'antd'
import { useNavigate, useParams } from 'react-router-dom'
import { JsonView, collapseAllNested, defaultStyles } from 'react-json-view-lite'
import 'react-json-view-lite/dist/index.css'
import {
  experimentApi,
  ExperimentArtifactPreview,
  ExperimentResponseRecord,
  ExperimentRun,
  ExperimentRunSummary,
  ExperimentScoringSummary,
  ExperimentSelectionSummary,
  ExperimentStage,
  ExperimentStageConfig,
} from '../api'
import {
  CONTENT_ARTIFACT_IDS,
  ExperimentGeneratedContentPanels,
  getResponseArtifactIds,
} from '../content'
import {
  ExperimentInsightsPanels,
  SUMMARY_ARTIFACT_IDS,
  getSummaryArtifactId,
  hasInsightArtifacts,
} from '../insights'
import { renderStatusTag } from '../status'
import LiveRunLogFloat from './LiveRunLogFloat'
import RunKnowledgeGraph from './RunKnowledgeGraph'

const { Title, Text } = Typography
const { TextArea } = Input

const stepsStatusMap: Record<string, 'wait' | 'process' | 'finish' | 'error'> = {
  PENDING: 'wait',
  RUNNING: 'process',
  WAITING_APPROVAL: 'process',
  PAUSED: 'process',
  SUCCESS: 'finish',
  FAILED: 'error',
  CANCELLED: 'error',
  SKIPPED: 'wait'
}

const stageStatusAccentMap: Record<string, { bg: string; border: string; text: string; dot: string }> = {
  PENDING: { bg: '#f5f5f5', border: '#d9d9d9', text: '#595959', dot: '#bfbfbf' },
  RUNNING: { bg: '#fff7e6', border: '#ffd591', text: '#d46b08', dot: '#fa8c16' },
  WAITING_APPROVAL: { bg: '#fff7e6', border: '#ffd591', text: '#d46b08', dot: '#fa8c16' },
  PAUSED: { bg: '#fff1f0', border: '#ffa39e', text: '#cf1322', dot: '#ff4d4f' },
  SUCCESS: { bg: '#f6ffed', border: '#b7eb8f', text: '#389e0d', dot: '#52c41a' },
  FAILED: { bg: '#fff1f0', border: '#ffa39e', text: '#cf1322', dot: '#ff4d4f' },
  CANCELLED: { bg: '#fff1f0', border: '#ffa39e', text: '#cf1322', dot: '#ff4d4f' },
  SKIPPED: { bg: '#fafafa', border: '#d9d9d9', text: '#8c8c8c', dot: '#d9d9d9' },
}

const CONFIG_FIELD_LABELS: Record<string, string> = {
  batch_size: '批次大小',
  chunk_token_size: 'Chunk 大小',
  chunk_overlap_token_size: 'Chunk 重叠',
  question_stage: '问题阶段数',
  question_target_count: '目标问题数',
  reference_window_size: '参考窗口大小',
  answer_modes: '回答模式',
  model_name: '模型名称',
  base_url: 'Base URL',
  max_tokens: '最大 Tokens',
  temperature: '温度',
  embedding_dim: '向量维度',
  top_k: 'Top K',
  max_token_for_text_unit: '文本上下文 Token 上限',
  max_token_for_entity_context: '实体上下文 Token 上限',
  max_token_for_relation_context: '关系上下文 Token 上限',
  only_need_context: '仅返回上下文',
  response_type: '回答类型',
}

const ANSWER_MODE_OPTIONS = [
  { label: 'llm', value: 'llm' },
  { label: 'naive', value: 'naive' },
  { label: 'graph', value: 'graph' },
  { label: 'hyper', value: 'hyper' },
  { label: 'hyper-lite', value: 'hyper-lite' },
]

const QUESTION_STAGE_OPTIONS = [
  { label: '1 段问题', value: 1 },
  { label: '2 段问题', value: 2 },
  { label: '3 段问题', value: 3 },
]

const STAGE_GUIDE_MAP: Record<
  string,
  {
    goal: string
    inputs: string[]
    outputs: string[]
  }
> = {
  '01_dataset_import': {
    goal: '校验当前运行绑定的数据集与原始文件是否可用，并为后续阶段建立运行目录与基础状态。',
    inputs: ['已上传的数据集文件', '运行配置快照', '运行目录初始化参数'],
    outputs: ['导入校验结果', '运行工作目录', '阶段状态与初始化日志'],
  },
  '02_normalization': {
    goal: '把原始数据统一整理成平台内部可处理的规范格式，抽取上下文、问题和参考答案等结构。',
    inputs: ['原始 JSONL 或导入文件', '数据集 schema 识别规则'],
    outputs: ['规范化后的 context 记录', 'eval sample 样本', 'schema 统计结果'],
  },
  '03_context_dedup': {
    goal: '对规范化后的上下文进行去重，减少重复知识进入知识库构建阶段。',
    inputs: ['规范化后的 context 记录'],
    outputs: ['去重后的唯一上下文集合', '上下文数量统计', '去重阶段日志'],
  },
  '04_knowledge_build': {
    goal: '将去重上下文分批写入 Hyper-RAG 知识库，完成分块、向量化、实体抽取、关系构建与超图写入。',
    inputs: ['去重后的上下文文本', 'Embedding 配置', '知识抽取 Prompt / LLM 配置', '分块与批处理参数'],
    outputs: ['文本块向量库', '实体向量库', '关系向量库', '超图/知识库文件', '知识构建统计指标'],
  },
  '05_question_generation': {
    goal: '基于参考上下文或样本内容自动生成实验问题，形成可用于回答与评估的题目集合。',
    inputs: ['参考上下文', '问题生成 Prompt', '问题阶段数与批处理参数', 'LLM 配置'],
    outputs: ['生成的问题列表', '问题阶段产物', '问题生成日志与批次进度'],
  },
  '06_answer_generation': {
    goal: '针对每个问题按不同回答模式执行检索与生成，得到答案及其对应的检索证据。',
    inputs: ['问题列表', '已构建知识库', '回答模式配置', 'Query 参数', 'LLM 配置'],
    outputs: ['llm / naive / graph / hyper 回答结果', '检索到的实体/关系/文本块', '回答阶段工件与日志'],
  },
  '07_scoring_evaluation': {
    goal: '对生成回答做单答案评分，并结合参考答案与参考证据计算自动化指标。',
    inputs: ['问题与参考答案', '各模式生成回答', '评分 Prompt', '自动指标计算规则'],
    outputs: ['评分明细', '自动指标汇总', '低分案例', '评分阶段日志'],
  },
  '08_selection_evaluation': {
    goal: '对多个回答模式进行两两比较，给出偏好选择与解释，用于观察回答层面的相对优劣。',
    inputs: ['多模式回答结果', '选择评估 Prompt', 'pairwise 对比规则'],
    outputs: ['选择评估结果', '胜负统计', '偏好解释文本', '选择评估阶段日志'],
  },
  '09_result_summary': {
    goal: '汇总整条流水线的阶段产物、评分结果与选择结果，形成最终运行报告。',
    inputs: ['所有前序阶段工件', '评分汇总结果', '选择评估结果', '运行元数据'],
    outputs: ['运行摘要', '结果总览', '阶段概览', '最终报告工件'],
  },
}

function getConfigFieldLabel(key: string) {
  return CONFIG_FIELD_LABELS[key] || key
}

function getStageGuide(stageId?: string | null) {
  return (stageId && STAGE_GUIDE_MAP[stageId]) || null
}

function formatConfigValue(value: unknown) {
  if (typeof value === 'boolean') {
    return value ? '是' : '否'
  }
  if (Array.isArray(value)) {
    return value.length ? value.map(item => String(item)).join(', ') : '-'
  }
  if (value === null || value === undefined || value === '') {
    return '-'
  }
  if (typeof value === 'object') {
    return JSON.stringify(value)
  }
  return String(value)
}

function cloneConfigValue<T>(value: T): T {
  if (!value) {
    return {} as T
  }
  return JSON.parse(JSON.stringify(value)) as T
}

function hasRenderableConfigValue(value: unknown) {
  if (value === null || value === undefined) {
    return false
  }
  if (Array.isArray(value)) {
    return value.length > 0
  }
  if (typeof value === 'object') {
    return Object.keys(value as Record<string, unknown>).length > 0
  }
  return true
}

function normalizeJsonData(data: unknown) {
  if (Array.isArray(data)) {
    return data
  }
  if (data && typeof data === 'object') {
    return data as Record<string, unknown>
  }
  return { value: data }
}

function getArtifactTypeLabel(artifactId: string) {
  const suffix = artifactId.split('.').pop()?.toLowerCase()
  if (suffix === 'json') {
    return 'JSON'
  }
  if (suffix === 'jsonl') {
    return 'JSONL'
  }
  if (suffix === 'txt' || suffix === 'log') {
    return 'TEXT'
  }
  return suffix?.toUpperCase() || 'FILE'
}

function renderArtifactPreviewContent(preview?: ExperimentArtifactPreview | null) {
  if (!preview) {
    return <Empty description="暂无可预览内容" image={Empty.PRESENTED_IMAGE_SIMPLE} />
  }

  if (preview.content_type === 'text') {
    return (
      <pre
        style={{
          margin: 0,
          padding: 16,
          maxHeight: 420,
          overflow: 'auto',
          background: '#f7f8fa',
          borderRadius: 8,
          whiteSpace: 'pre-wrap',
          wordBreak: 'break-word'
        }}
      >
        {String(preview.content || '')}
      </pre>
    )
  }

  if (Array.isArray(preview.content) && preview.content.every(item => typeof item === 'string')) {
    const items = preview.content as string[]
    return items.length ? (
      <List
        size="small"
        bordered
        dataSource={items.slice(0, 50)}
        renderItem={(item, index) => (
          <List.Item>
            <Space align="start">
              <Tag color="blue">{index + 1}</Tag>
              <Text style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{item}</Text>
            </Space>
          </List.Item>
        )}
      />
    ) : (
      <Empty description="数组内容为空" image={Empty.PRESENTED_IMAGE_SIMPLE} />
    )
  }

  return (
    <JsonViewerBlock
      data={preview.content}
      emptyText="暂无可渲染的结构化内容"
      maxHeight={460}
    />
  )
}

function renderStageGuideTooltip(stage?: ExperimentStage | null) {
  const guide = getStageGuide(stage?.stage_id)
  if (!guide) {
    return '当前阶段暂无说明'
  }
  return (
    <div style={{ maxWidth: 360 }}>
      <div style={{ fontWeight: 700, marginBottom: 8 }}>{stage?.stage_name || '阶段说明'}</div>
      <div style={{ marginBottom: 10 }}>
        <div style={{ fontWeight: 600, marginBottom: 4 }}>主要任务</div>
        <div style={{ color: '#d9d9d9' }}>{guide.goal}</div>
      </div>
      <div style={{ marginBottom: 10 }}>
        <div style={{ fontWeight: 600, marginBottom: 4 }}>输入</div>
        {guide.inputs.map(item => (
          <div key={item} style={{ color: '#d9d9d9' }}>
            • {item}
          </div>
        ))}
      </div>
      <div>
        <div style={{ fontWeight: 600, marginBottom: 4 }}>输出</div>
        {guide.outputs.map(item => (
          <div key={item} style={{ color: '#d9d9d9' }}>
            • {item}
          </div>
        ))}
      </div>
    </div>
  )
}

type JsonViewerBlockProps = {
  data?: unknown
  emptyText?: string
  maxHeight?: number
}

const JsonViewerBlock: React.FC<JsonViewerBlockProps> = ({
  data,
  emptyText = '暂无 JSON 数据',
  maxHeight = 420,
}) => {
  if (!hasRenderableConfigValue(data)) {
    return <Empty description={emptyText} image={Empty.PRESENTED_IMAGE_SIMPLE} />
  }

  return (
    <div
      style={{
        border: '1px solid #e5e7eb',
        borderRadius: 12,
        background: '#fbfcfe',
        padding: 12,
        maxHeight,
        overflow: 'auto',
      }}
    >
      <JsonView
        data={normalizeJsonData(data)}
        shouldExpandNode={collapseAllNested}
        style={defaultStyles}
        clickToExpandNode
      />
    </div>
  )
}

const RunDetailPage: React.FC = () => {
  const navigate = useNavigate()
  const { runId } = useParams()
  const [configForm] = Form.useForm()
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [run, setRun] = useState<ExperimentRun | null>(null)
  const [actionLoading, setActionLoading] = useState(false)
  const [previewLoading, setPreviewLoading] = useState(false)
  const [previewOpen, setPreviewOpen] = useState(false)
  const [artifactPreview, setArtifactPreview] = useState<ExperimentArtifactPreview | null>(null)
  const [insightLoading, setInsightLoading] = useState(false)
  const [scoringSummary, setScoringSummary] = useState<ExperimentScoringSummary | null>(null)
  const [selectionSummary, setSelectionSummary] = useState<ExperimentSelectionSummary | null>(null)
  const [runSummary, setRunSummary] = useState<ExperimentRunSummary | null>(null)
  const [contentLoading, setContentLoading] = useState(false)
  const [questions, setQuestions] = useState<string[] | null>(null)
  const [questionRefs, setQuestionRefs] = useState<string[] | null>(null)
  const [responsesByMode, setResponsesByMode] = useState<Record<string, ExperimentResponseRecord[]> | null>(null)
  const [stageArtifactPreviewMap, setStageArtifactPreviewMap] = useState<Record<string, ExperimentArtifactPreview | null>>({})
  const [stageArtifactLoadingMap, setStageArtifactLoadingMap] = useState<Record<string, boolean>>({})
  const [stageArtifactErrorMap, setStageArtifactErrorMap] = useState<Record<string, string>>({})
  const [expandedStageArtifactKeys, setExpandedStageArtifactKeys] = useState<string[]>([])
  const [liveLogSessionKey, setLiveLogSessionKey] = useState(0)
  const [selectedStageId, setSelectedStageId] = useState<string | null>(null)
  const [configModalOpen, setConfigModalOpen] = useState(false)
  const [configSaving, setConfigSaving] = useState(false)
  const [editingStageId, setEditingStageId] = useState<string | null>(null)

  const loadRun = async (options?: { silent?: boolean }) => {
    if (!runId) {
      return
    }
    if (options?.silent) {
      setRefreshing(true)
    } else {
      setLoading(true)
    }
    try {
      const data = await experimentApi.getRun(runId)
      setRun(data)
    } catch (error: any) {
      message.error(`加载运行详情失败: ${error.message}`)
    } finally {
      if (options?.silent) {
        setRefreshing(false)
      } else {
        setLoading(false)
      }
    }
  }

  useEffect(() => {
    loadRun()
  }, [runId])

  useEffect(() => {
    if (!runId || run?.status !== 'RUNNING') {
      return undefined
    }

    const timer = window.setTimeout(async () => {
      try {
        const data = await experimentApi.getRun(runId)
        setRun(data)
      } catch {
        // Ignore transient polling errors and keep the current snapshot.
      }
    }, 3000)

    return () => window.clearTimeout(timer)
  }, [runId, run?.status, run?.current_stage, run?.logs?.length])

  const artifactSignature = useMemo(
    () => (run?.artifacts || []).map(artifact => artifact.artifact_id).sort().join('|'),
    [run?.artifacts]
  )

  useEffect(() => {
    if (!run?.stages?.length) {
      setSelectedStageId(null)
      return
    }

    const hasSelected = selectedStageId && run.stages.some(stage => stage.stage_id === selectedStageId)
    if (hasSelected) {
      return
    }

    setSelectedStageId(run.current_stage || run.stages[0]?.stage_id || null)
  }, [run?.current_stage, run?.stages, selectedStageId])

  useEffect(() => {
    setStageArtifactPreviewMap({})
    setStageArtifactLoadingMap({})
    setStageArtifactErrorMap({})
    setExpandedStageArtifactKeys([])
  }, [runId, artifactSignature])

  useEffect(() => {
    if (!runId) {
      return undefined
    }

    const scoringArtifactId = getSummaryArtifactId(run?.artifacts, SUMMARY_ARTIFACT_IDS.scoring)
    const selectionArtifactId = getSummaryArtifactId(run?.artifacts, SUMMARY_ARTIFACT_IDS.selection)
    const runArtifactId = getSummaryArtifactId(run?.artifacts, SUMMARY_ARTIFACT_IDS.run)
    const questionArtifactId = getSummaryArtifactId(run?.artifacts, CONTENT_ARTIFACT_IDS.questions)
    const questionRefArtifactId = getSummaryArtifactId(run?.artifacts, CONTENT_ARTIFACT_IDS.questionRefs)
    const responseArtifactIds = getResponseArtifactIds(run?.artifacts)

    if (
      !scoringArtifactId &&
      !selectionArtifactId &&
      !runArtifactId &&
      !questionArtifactId &&
      !questionRefArtifactId &&
      !responseArtifactIds.length
    ) {
      setScoringSummary(null)
      setSelectionSummary(null)
      setRunSummary(null)
      setInsightLoading(false)
      setQuestions(null)
      setQuestionRefs(null)
      setResponsesByMode(null)
      setContentLoading(false)
      return undefined
    }

    let cancelled = false
    setInsightLoading(true)
    setContentLoading(true)

    const loadInsights = async () => {
      const loadArtifact = async (artifactId: string | null) => {
        if (!artifactId) {
          return null
        }
        try {
          return await experimentApi.getRunArtifactPreview(runId, artifactId)
        } catch {
          return null
        }
      }

      const [scoringPreview, selectionPreview, runPreview, questionsPreview, refsPreview, ...responsePreviews] = await Promise.all([
        loadArtifact(scoringArtifactId),
        loadArtifact(selectionArtifactId),
        loadArtifact(runArtifactId),
        loadArtifact(questionArtifactId),
        loadArtifact(questionRefArtifactId),
        ...responseArtifactIds.map(artifactId => loadArtifact(artifactId)),
      ])

      if (cancelled) {
        return
      }

      setScoringSummary((scoringPreview?.content as ExperimentScoringSummary) || null)
      setSelectionSummary((selectionPreview?.content as ExperimentSelectionSummary) || null)
      setRunSummary((runPreview?.content as ExperimentRunSummary) || null)
      setQuestions((questionsPreview?.content as string[]) || null)
      setQuestionRefs((refsPreview?.content as string[]) || null)
      setResponsesByMode(
        responsePreviews.reduce((accumulator, preview, index) => {
          const artifactId = responseArtifactIds[index]
          if (!artifactId || !preview?.content) {
            return accumulator
          }
          const mode = artifactId.replace('06_responses_', '').replace('.json', '')
          accumulator[mode] = (preview.content as ExperimentResponseRecord[]) || []
          return accumulator
        }, {} as Record<string, ExperimentResponseRecord[]>)
      )
      setInsightLoading(false)
      setContentLoading(false)
    }

    loadInsights().catch(() => {
      if (!cancelled) {
        setInsightLoading(false)
        setContentLoading(false)
      }
    })

    return () => {
      cancelled = true
    }
  }, [artifactSignature, runId])

  const handleAction = async (action: 'start' | 'pause' | 'continue-batch' | 'continue-all') => {
    if (!runId) {
      return
    }
    if (action !== 'pause') {
      setLiveLogSessionKey(previous => previous + 1)
    }
    setActionLoading(true)
    try {
      if (action === 'start') {
        await experimentApi.startRun(runId)
        message.success('运行已启动')
      } else if (action === 'pause') {
        await experimentApi.pauseRun(runId)
        message.success('已请求暂停')
      } else if (action === 'continue-batch') {
        await experimentApi.continueRunBatch(runId)
        message.success('已继续执行一个批次')
      } else if (action === 'continue-all') {
        await experimentApi.continueRunAll(runId)
        message.success('已继续执行当前阶段剩余批次')
      }
      await loadRun({ silent: true })
    } catch (error: any) {
      message.error(`操作失败: ${error.message}`)
    } finally {
      setActionLoading(false)
    }
  }

  const handleRerunFromStage = (stage: ExperimentStage) => {
    if (!runId) {
      return
    }
    Modal.confirm({
      title: `从“${stage.stage_name}”开始重跑`,
      content:
        '系统会清空当前阶段及其后续阶段的当前结果并重新执行；若这些阶段已有回答或评测结果，重跑前会自动归档成历史快照，便于和新结果对比。',
      okText: '确认重跑',
      okButtonProps: { danger: true },
      cancelText: '取消',
      onOk: async () => {
        setActionLoading(true)
        setLiveLogSessionKey(previous => previous + 1)
        try {
          await experimentApi.rerunFromStage(runId, stage.stage_id, 'continue_all')
          message.success(`已从 ${stage.stage_name} 重新启动`)
          await loadRun({ silent: true })
        } catch (error: any) {
          message.error(`阶段重跑失败: ${error.message}`)
        } finally {
          setActionLoading(false)
        }
      }
    })
  }

  const handlePreviewArtifact = async (artifactId: string) => {
    if (!runId) {
      return
    }
    setPreviewLoading(true)
    setPreviewOpen(true)
    setArtifactPreview(null)
    try {
      const data = await experimentApi.getRunArtifactPreview(runId, artifactId)
      setArtifactPreview(data)
    } catch (error: any) {
      setPreviewOpen(false)
      message.error(`加载工件预览失败: ${error.message}`)
    } finally {
      setPreviewLoading(false)
    }
  }

  const handleLoadStageArtifactPreview = async (artifactId: string) => {
    if (!runId || stageArtifactLoadingMap[artifactId] || stageArtifactPreviewMap[artifactId]) {
      return
    }

    setStageArtifactLoadingMap(previous => ({ ...previous, [artifactId]: true }))
    setStageArtifactErrorMap(previous => {
      if (!previous[artifactId]) {
        return previous
      }
      const next = { ...previous }
      delete next[artifactId]
      return next
    })

    try {
      const data = await experimentApi.getRunArtifactPreview(runId, artifactId)
      setStageArtifactPreviewMap(previous => ({ ...previous, [artifactId]: data }))
    } catch (error: any) {
      setStageArtifactErrorMap(previous => ({
        ...previous,
        [artifactId]: error.message || '加载阶段工件失败'
      }))
    } finally {
      setStageArtifactLoadingMap(previous => ({ ...previous, [artifactId]: false }))
    }
  }

  const currentStepIndex = useMemo(() => {
    if (!run?.stages?.length || !run.current_stage) {
      return 0
    }
    const index = run.stages.findIndex(stage => stage.stage_id === run.current_stage)
    return index >= 0 ? index : 0
  }, [run])

  const selectedStepIndex = useMemo(() => {
    if (!run?.stages?.length || !selectedStageId) {
      return currentStepIndex
    }
    const index = run.stages.findIndex(stage => stage.stage_id === selectedStageId)
    return index >= 0 ? index : currentStepIndex
  }, [currentStepIndex, run?.stages, selectedStageId])

  const selectedStage = useMemo(() => {
    if (!run?.stages?.length) {
      return null
    }
    return (
      run.stages.find(stage => stage.stage_id === selectedStageId) ||
      run.stages.find(stage => stage.stage_id === run.current_stage) ||
      run.stages[0]
    )
  }, [run, selectedStageId])

  const runArtifactsById = useMemo(
    () =>
      (run?.artifacts || []).reduce((accumulator, artifact) => {
        accumulator[artifact.artifact_id] = artifact
        return accumulator
      }, {} as Record<string, (typeof run.artifacts)[number]>),
    [run?.artifacts]
  )

  const selectedStageArtifacts = useMemo(
    () =>
      (selectedStage?.artifact_ids || []).map(artifactId => ({
        artifactId,
        artifact: runArtifactsById[artifactId] || null,
      })),
    [runArtifactsById, selectedStage?.artifact_ids]
  )

  const editingStage = useMemo(() => {
    if (!run?.stages?.length || !editingStageId) {
      return null
    }
    return run.stages.find(stage => stage.stage_id === editingStageId) || null
  }, [editingStageId, run?.stages])

  const canContinueBatch = run?.status === 'WAITING_APPROVAL' || run?.status === 'PAUSED'

  const canCompare = useMemo(() => hasInsightArtifacts(run?.artifacts), [run?.artifacts])

  const selectedStageConfig: ExperimentStageConfig = selectedStage?.config || {}
  const stageConfigOverviewSections = useMemo(
    () =>
      [
        { key: 'params', title: '阶段参数', data: selectedStageConfig.params },
        { key: 'model', title: '阶段模型配置', data: selectedStageConfig.model },
        { key: 'embedding', title: '阶段 Embedding 配置', data: selectedStageConfig.embedding },
        { key: 'query', title: '检索与回答参数', data: selectedStageConfig.query },
      ].filter(section => hasRenderableConfigValue(section.data)),
    [selectedStageConfig]
  )

  const renderConfigDescriptions = (
    source?: Record<string, unknown> | null,
    column: number = 2
  ) => {
    const entries = Object.entries(source || {})
    if (!entries.length) {
      return <Empty description="当前阶段没有这部分配置" image={Empty.PRESENTED_IMAGE_SIMPLE} />
    }
    return (
      <Descriptions bordered size="small" column={column}>
        {entries.map(([key, value]) => (
          <Descriptions.Item key={key} label={getConfigFieldLabel(key)}>
            {formatConfigValue(value)}
          </Descriptions.Item>
        ))}
      </Descriptions>
    )
  }

  const renderStageArtifactPanel = () => {
    if (!selectedStage) {
      return null
    }

    if (!selectedStageArtifacts.length) {
      return (
        <Card title="阶段产物">
          <Empty description="当前阶段还没有产出可展示的工件" image={Empty.PRESENTED_IMAGE_SIMPLE} />
        </Card>
      )
    }

    return (
      <Card
        title={
          <Space wrap>
            <span>阶段产物</span>
            <Tag color="blue">{selectedStageArtifacts.length} 个</Tag>
            <Text type="secondary">点击条目后在当前阶段下内联加载</Text>
          </Space>
        }
      >
        <Collapse
          activeKey={expandedStageArtifactKeys}
          onChange={keys => {
            const nextKeys = (Array.isArray(keys) ? keys : [keys]).map(key => String(key))
            setExpandedStageArtifactKeys(nextKeys)
            nextKeys.forEach(key => {
              if (!stageArtifactPreviewMap[key] && !stageArtifactLoadingMap[key]) {
                handleLoadStageArtifactPreview(key)
              }
            })
          }}
          items={selectedStageArtifacts.map(({ artifactId, artifact }) => ({
            key: artifactId,
            label: (
              <Space wrap>
                <Text strong>{artifactId}</Text>
                <Tag>{getArtifactTypeLabel(artifactId)}</Tag>
                {artifact ? <Tag color="geekblue">{artifact.size_bytes} bytes</Tag> : null}
              </Space>
            ),
            extra: (
              <Button
                type="link"
                size="small"
                onClick={event => {
                  event.stopPropagation()
                  handlePreviewArtifact(artifactId)
                }}
              >
                弹窗预览
              </Button>
            ),
            children: stageArtifactLoadingMap[artifactId] ? (
              <div style={{ display: 'flex', justifyContent: 'center', padding: '36px 0' }}>
                <Spin />
              </div>
            ) : stageArtifactErrorMap[artifactId] ? (
              <Alert
                type="warning"
                showIcon
                message="阶段产物加载失败"
                description={stageArtifactErrorMap[artifactId]}
              />
            ) : (
              <Space direction="vertical" size={12} style={{ width: '100%' }}>
                {artifact?.path ? (
                  <Descriptions bordered size="small" column={1}>
                    <Descriptions.Item label="路径">{artifact.path}</Descriptions.Item>
                    <Descriptions.Item label="大小">{artifact.size_bytes} bytes</Descriptions.Item>
                  </Descriptions>
                ) : null}
                {stageArtifactPreviewMap[artifactId] ? (
                  renderArtifactPreviewContent(stageArtifactPreviewMap[artifactId])
                ) : (
                  <Alert
                    type="info"
                    showIcon
                    message="点击展开后按需加载"
                    description="当前只对已展开的阶段工件读取内容，避免一次性加载全部大文件。"
                  />
                )}
              </Space>
            )
          }))}
        />
      </Card>
    )
  }

  const renderPromptBlock = (prompt?: string) => {
    if (!prompt) {
      return <Empty description="当前阶段未配置 Prompt 模板" image={Empty.PRESENTED_IMAGE_SIMPLE} />
    }
    return (
      <pre
        style={{
          margin: 0,
          padding: 16,
          maxHeight: 360,
          overflow: 'auto',
          background: '#0f172a',
          color: '#e2e8f0',
          borderRadius: 12,
          whiteSpace: 'pre-wrap',
          wordBreak: 'break-word',
          fontSize: 12,
          lineHeight: 1.7,
          fontFamily:
            '"SFMono-Regular", "JetBrains Mono", Consolas, "Liberation Mono", Menlo, monospace',
        }}
      >
        {prompt}
      </pre>
    )
  }

  const openStageConfigEditor = (stage: ExperimentStage) => {
    setEditingStageId(stage.stage_id)
    configForm.resetFields()
    configForm.setFieldsValue(cloneConfigValue(stage.config || {}))
    setConfigModalOpen(true)
  }

  const closeStageConfigEditor = () => {
    setConfigModalOpen(false)
    setEditingStageId(null)
    configForm.resetFields()
  }

  const handleSaveStageConfig = async () => {
    if (!runId || !editingStageId) {
      return
    }

    try {
      const values = await configForm.validateFields()
      setConfigSaving(true)
      const response = await experimentApi.updateRunStageConfig(runId, editingStageId, values)
      setRun(response.data)
      message.success('阶段配置已保存')
      closeStageConfigEditor()
    } catch (error: any) {
      if (error?.errorFields) {
        return
      }
      message.error(`保存阶段配置失败: ${error.message}`)
    } finally {
      setConfigSaving(false)
    }
  }

  const renderModelConfigForm = () => (
    <Row gutter={16}>
      <Col xs={24} md={12}>
        <Form.Item label="模型名称" name={['model', 'model_name']}>
          <Input placeholder="例如 qwen-plus / gpt-4o-mini" />
        </Form.Item>
      </Col>
      <Col xs={24} md={12}>
        <Form.Item label="Base URL" name={['model', 'base_url']}>
          <Input placeholder="例如 https://api.openai.com/v1" />
        </Form.Item>
      </Col>
      <Col xs={24} md={12}>
        <Form.Item label="最大 Tokens" name={['model', 'max_tokens']}>
          <InputNumber min={1} style={{ width: '100%' }} />
        </Form.Item>
      </Col>
      <Col xs={24} md={12}>
        <Form.Item label="温度" name={['model', 'temperature']}>
          <InputNumber min={0} max={2} step={0.1} style={{ width: '100%' }} />
        </Form.Item>
      </Col>
    </Row>
  )

  const renderEmbeddingConfigForm = () => (
    <Row gutter={16}>
      <Col xs={24} md={12}>
        <Form.Item label="Embedding 模型" name={['embedding', 'model_name']}>
          <Input placeholder="例如 text-embedding-v3" />
        </Form.Item>
      </Col>
      <Col xs={24} md={12}>
        <Form.Item label="Base URL" name={['embedding', 'base_url']}>
          <Input placeholder="例如 https://dashscope.aliyuncs.com/compatible-mode/v1" />
        </Form.Item>
      </Col>
      <Col xs={24} md={12}>
        <Form.Item label="向量维度" name={['embedding', 'embedding_dim']}>
          <InputNumber min={1} style={{ width: '100%' }} />
        </Form.Item>
      </Col>
    </Row>
  )

  const renderStageConfigForm = (stageId?: string | null) => {
    if (!stageId) {
      return null
    }

    if (stageId === '04_knowledge_build') {
      return (
        <>
          <Card size="small" title="批次与切块参数" style={{ marginBottom: 16 }}>
            <Row gutter={16}>
              <Col xs={24} md={8}>
                <Form.Item label="批次大小" name={['params', 'batch_size']}>
                  <InputNumber min={1} style={{ width: '100%' }} />
                </Form.Item>
              </Col>
              <Col xs={24} md={8}>
                <Form.Item label="Chunk 大小" name={['params', 'chunk_token_size']}>
                  <InputNumber min={50} style={{ width: '100%' }} />
                </Form.Item>
              </Col>
              <Col xs={24} md={8}>
                <Form.Item label="Chunk 重叠" name={['params', 'chunk_overlap_token_size']}>
                  <InputNumber min={0} style={{ width: '100%' }} />
                </Form.Item>
              </Col>
            </Row>
          </Card>
          <Card size="small" title="模型配置" style={{ marginBottom: 16 }}>
            {renderModelConfigForm()}
          </Card>
          <Card size="small" title="Embedding 配置">
            {renderEmbeddingConfigForm()}
          </Card>
        </>
      )
    }

    if (stageId === '05_question_generation') {
      return (
        <>
          <Card size="small" title="问题生成参数" style={{ marginBottom: 16 }}>
            <Row gutter={16}>
              <Col xs={24} md={6}>
                <Form.Item label="问题阶段数" name={['params', 'question_stage']}>
                  <Select options={QUESTION_STAGE_OPTIONS} />
                </Form.Item>
              </Col>
              <Col xs={24} md={6}>
                <Form.Item label="目标问题数" name={['params', 'question_target_count']}>
                  <InputNumber min={1} style={{ width: '100%' }} />
                </Form.Item>
              </Col>
              <Col xs={24} md={6}>
                <Form.Item label="批次大小" name={['params', 'batch_size']}>
                  <InputNumber min={1} style={{ width: '100%' }} />
                </Form.Item>
              </Col>
              <Col xs={24} md={6}>
                <Form.Item label="参考窗口大小" name={['params', 'reference_window_size']}>
                  <InputNumber min={1} style={{ width: '100%' }} />
                </Form.Item>
              </Col>
            </Row>
          </Card>
          <Card size="small" title="模型配置" style={{ marginBottom: 16 }}>
            {renderModelConfigForm()}
          </Card>
          <Card size="small" title="Prompt 模板">
            <Form.Item
              name="prompt_template"
              style={{ marginBottom: 0 }}
              rules={[{ required: true, message: '请输入 Prompt 模板' }]}
            >
              <TextArea rows={14} />
            </Form.Item>
          </Card>
        </>
      )
    }

    if (stageId === '06_answer_generation') {
      return (
        <>
          <Card size="small" title="回答生成参数" style={{ marginBottom: 16 }}>
            <Row gutter={16}>
              <Col xs={24} md={12}>
                <Form.Item label="批次大小" name={['params', 'batch_size']}>
                  <InputNumber min={1} style={{ width: '100%' }} />
                </Form.Item>
              </Col>
              <Col xs={24} md={12}>
                <Form.Item
                  label="回答模式"
                  name={['params', 'answer_modes']}
                  rules={[{ required: true, message: '请至少选择一种回答模式' }]}
                >
                  <Select mode="multiple" options={ANSWER_MODE_OPTIONS} />
                </Form.Item>
              </Col>
            </Row>
          </Card>
          <Card size="small" title="模型配置" style={{ marginBottom: 16 }}>
            {renderModelConfigForm()}
          </Card>
          <Card size="small" title="检索与回答参数">
            <Row gutter={16}>
              <Col xs={24} md={8}>
                <Form.Item label="Top K" name={['query', 'top_k']}>
                  <InputNumber min={1} style={{ width: '100%' }} />
                </Form.Item>
              </Col>
              <Col xs={24} md={8}>
                <Form.Item label="文本上下文 Token 上限" name={['query', 'max_token_for_text_unit']}>
                  <InputNumber min={1} style={{ width: '100%' }} />
                </Form.Item>
              </Col>
              <Col xs={24} md={8}>
                <Form.Item label="实体上下文 Token 上限" name={['query', 'max_token_for_entity_context']}>
                  <InputNumber min={1} style={{ width: '100%' }} />
                </Form.Item>
              </Col>
              <Col xs={24} md={8}>
                <Form.Item label="关系上下文 Token 上限" name={['query', 'max_token_for_relation_context']}>
                  <InputNumber min={1} style={{ width: '100%' }} />
                </Form.Item>
              </Col>
              <Col xs={24} md={8}>
                <Form.Item label="回答类型" name={['query', 'response_type']}>
                  <Input placeholder="例如 Multiple Paragraphs" />
                </Form.Item>
              </Col>
              <Col xs={24} md={8}>
                <Form.Item label="仅返回上下文" name={['query', 'only_need_context']} valuePropName="checked">
                  <Switch />
                </Form.Item>
              </Col>
            </Row>
          </Card>
        </>
      )
    }

    if (stageId === '07_scoring_evaluation' || stageId === '08_selection_evaluation') {
      return (
        <>
          <Card size="small" title="评估批次参数" style={{ marginBottom: 16 }}>
            <Row gutter={16}>
              <Col xs={24} md={12}>
                <Form.Item label="批次大小" name={['params', 'batch_size']}>
                  <InputNumber min={1} style={{ width: '100%' }} />
                </Form.Item>
              </Col>
            </Row>
          </Card>
          <Card size="small" title="模型配置" style={{ marginBottom: 16 }}>
            {renderModelConfigForm()}
          </Card>
          <Card size="small" title="Prompt 模板">
            <Form.Item
              name="prompt_template"
              style={{ marginBottom: 0 }}
              rules={[{ required: true, message: '请输入 Prompt 模板' }]}
            >
              <TextArea rows={14} />
            </Form.Item>
          </Card>
        </>
      )
    }

    return (
      <Alert
        type="info"
        showIcon
        message="当前阶段暂无可编辑配置"
        description="这个阶段主要是自动处理或结果汇总，当前版本不提供额外配置项。"
      />
    )
  }

  if (loading) {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', paddingTop: 120 }}>
        <Spin size="large" />
      </div>
    )
  }

  if (!run) {
    return <Empty description="未找到运行详情" />
  }

  const stageStepItems = (run.stages || []).map((stage, index) => {
    const palette = stageStatusAccentMap[stage.status] || stageStatusAccentMap.PENDING
    const isCurrentPipelineStage = stage.stage_id === run.current_stage
    const isSelectedStage = stage.stage_id === selectedStage?.stage_id

    const titleStyles: React.CSSProperties = isCurrentPipelineStage
      ? {
          color: '#d46b08',
          fontWeight: 700,
          padding: '6px 10px',
          borderRadius: 10,
          background: 'linear-gradient(135deg, #fff1b8 0%, #ffd591 100%)',
          boxShadow: '0 8px 18px rgba(250, 140, 22, 0.18)'
        }
      : isSelectedStage
        ? {
            color: '#0958d9',
            fontWeight: 600,
            padding: '6px 10px',
            borderRadius: 10,
            background: '#e6f4ff',
            boxShadow: 'inset 0 0 0 1px #91caff'
          }
        : {
            color: palette.text,
            fontWeight: stage.status === 'SUCCESS' ? 600 : 500
          }

    return {
      title: (
        <span
          style={{
            ...titleStyles,
            display: 'inline-block',
            maxWidth: '100%',
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            whiteSpace: 'nowrap',
            verticalAlign: 'middle',
          }}
        >
          {stage.stage_name}
        </span>
      ),
      description: (
        <span
          style={{
            color: isCurrentPipelineStage ? '#ad6800' : isSelectedStage ? '#1677ff' : '#8c8c8c',
            fontWeight: isCurrentPipelineStage || isSelectedStage ? 600 : 400
          }}
        >
          {stage.mapped_step}
        </span>
      ),
      status: stepsStatusMap[stage.status] || 'wait',
      icon: (
        <div style={{ position: 'relative', width: 34, height: 34 }}>
          <span
            style={{
              width: 28,
              height: 28,
              borderRadius: 999,
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontSize: 12,
              fontWeight: 700,
              color: isCurrentPipelineStage ? '#fff' : palette.text,
              background: isCurrentPipelineStage
                ? 'linear-gradient(135deg, #fa8c16 0%, #fa541c 100%)'
                : palette.bg,
              border: `1px solid ${isCurrentPipelineStage ? '#fa8c16' : palette.border}`,
              boxShadow: isCurrentPipelineStage ? '0 10px 18px rgba(250, 140, 22, 0.28)' : 'none'
            }}
          >
            {index + 1}
          </span>
          <Tooltip title={renderStageGuideTooltip(stage)} placement="top">
            <span
              style={{
                position: 'absolute',
                right: 0,
                top: -1,
                width: 14,
                height: 14,
                borderRadius: 999,
                display: 'inline-flex',
                alignItems: 'center',
                justifyContent: 'center',
                cursor: 'help',
                color: '#fff',
                background: isCurrentPipelineStage ? '#fa8c16' : '#1677ff',
                border: '1px solid #fff',
                boxShadow: '0 2px 6px rgba(0, 0, 0, 0.15)',
              }}
            >
              <QuestionCircleOutlined style={{ fontSize: 9 }} />
            </span>
          </Tooltip>
        </div>
      )
    }
  })

  return (
    <Space direction="vertical" size={16} style={{ width: '100%', padding: 16 }}>
      <Card>
        <Row justify="space-between" align="middle">
          <Col>
            <Space direction="vertical" size={4}>
              <Space>
                <Button onClick={() => navigate('/Experiments/runs')}>返回运行列表</Button>
                {renderStatusTag(run.status)}
              </Space>
              <Title level={3} style={{ marginBottom: 0 }}>
                {run.name}
              </Title>
              <Text type="secondary">
                数据集：{run.dataset_name} / 模板：{run.template_name} / 当前阶段：{run.current_stage_name || '-'}
              </Text>
              <Text type="secondary">
                数据集状态：{run.dataset_status || '-'} / 文件数：{run.dataset_file_count || 0} / 来源类型：
                {run.dataset_source_type || '-'}
              </Text>
            </Space>
          </Col>
          <Col>
            <Space>
              <Button loading={refreshing} onClick={() => loadRun({ silent: true })}>
                刷新
              </Button>
              {canCompare ? (
                <Button onClick={() => navigate(`/Experiments/compare?runId=${run.run_id}`)}>
                  查看结果对比
                </Button>
              ) : null}
              {run.status === 'PENDING' || run.status === 'FAILED' ? (
                <Button
                  type="primary"
                  loading={actionLoading}
                  disabled={!run.dataset_file_count}
                  onClick={() => handleAction('start')}
                >
                  {run.status === 'FAILED' ? '重试运行' : '启动运行'}
                </Button>
              ) : null}
              {run.status === 'RUNNING' ? (
                <Button loading={actionLoading} onClick={() => handleAction('pause')}>
                  暂停
                </Button>
              ) : null}
              {(run.status === 'WAITING_APPROVAL' || run.status === 'PAUSED') ? (
                <Button loading={actionLoading} onClick={() => handleAction('continue-batch')}>
                  继续下一批
                </Button>
              ) : null}
              {(run.status === 'WAITING_APPROVAL' || run.status === 'PAUSED') ? (
                <Button loading={actionLoading} onClick={() => handleAction('continue-all')}>
                  继续全部
                </Button>
              ) : null}
            </Space>
          </Col>
        </Row>
      </Card>

      {run.dataset_file_count === 0 ? (
        <Alert
          type="warning"
          showIcon
          message="该运行关联的数据集还没有上传文件"
          description="请先回到数据集管理页上传原始文件，再启动或重试当前运行。后端现在会在启动前拦截这种情况，避免第一个阶段直接失败。"
        />
      ) : null}

      <Tabs
        items={[
          {
            key: 'stages',
            label: '阶段详情',
            children: (
              <Space direction="vertical" size={16} style={{ width: '100%' }}>
                <Card title="流水线阶段">
                  <Steps
                    current={selectedStepIndex}
                    responsive
                    onChange={nextIndex => {
                      const nextStage = run.stages?.[nextIndex]
                      if (nextStage) {
                        setSelectedStageId(nextStage.stage_id)
                      }
                    }}
                    items={stageStepItems}
                  />
                  {selectedStage ? (
                    <Space style={{ marginTop: 16 }} wrap>
                      <Text type="secondary">点击上方阶段切换详情</Text>
                      <Tag color="blue">当前查看：{selectedStage.stage_name}</Tag>
                      {renderStatusTag(selectedStage.status)}
                    </Space>
                  ) : null}
                </Card>
                <Collapse
                  items={[
                    {
                      key: 'run-summary',
                      label: '运行摘要',
                      children: (
                        <Descriptions column={1} bordered size="small">
                          <Descriptions.Item label="运行 ID">{run.run_id}</Descriptions.Item>
                          <Descriptions.Item label="状态">{renderStatusTag(run.status)}</Descriptions.Item>
                          <Descriptions.Item label="当前阶段">{run.current_stage_name || '-'}</Descriptions.Item>
                          <Descriptions.Item label="创建时间">{run.created_at}</Descriptions.Item>
                          <Descriptions.Item label="开始时间">{run.started_at || '-'}</Descriptions.Item>
                          <Descriptions.Item label="结束时间">{run.ended_at || '-'}</Descriptions.Item>
                        </Descriptions>
                      )
                    },
                    {
                      key: 'config-snapshot',
                      label: '当前配置快照',
                      children: (
                        <JsonViewerBlock
                          data={run.config_snapshot}
                          emptyText="当前运行尚未配置详细参数"
                          maxHeight={360}
                        />
                      )
                    }
                  ]}
                />
                {selectedStage ? (
                  <Space direction="vertical" size={16} style={{ width: '100%' }}>
                    <Card
                      key={selectedStage.stage_id}
                      title={
                        <Space>
                          <span>{selectedStage.stage_name}</span>
                          {renderStatusTag(selectedStage.status)}
                          {selectedStage.batchable ? <Tag color="purple">Batched</Tag> : null}
                        </Space>
                      }
                      extra={
                        selectedStage.allow_rerun ? (
                          <Button danger loading={actionLoading} onClick={() => handleRerunFromStage(selectedStage)}>
                            从当前阶段重跑
                          </Button>
                        ) : null
                      }
                    >
                      {getStageGuide(selectedStage.stage_id) ? (
                        <Card
                          size="small"
                          style={{
                            marginBottom: 16,
                            borderRadius: 12,
                            background: '#fafcff',
                            border: '1px solid #d6e4ff',
                          }}
                          bodyStyle={{ padding: 14 }}
                        >
                          <Space direction="vertical" size={10} style={{ width: '100%' }}>
                            <Space size={8} wrap>
                              <Text strong>阶段说明</Text>
                              <Tooltip title={renderStageGuideTooltip(selectedStage)} placement="topLeft">
                                <QuestionCircleOutlined style={{ color: '#1677ff', cursor: 'help' }} />
                              </Tooltip>
                            </Space>
                            <Descriptions column={1} size="small" bordered>
                              <Descriptions.Item label="主要任务">
                                {getStageGuide(selectedStage.stage_id)?.goal}
                              </Descriptions.Item>
                              <Descriptions.Item label="输入">
                                {(getStageGuide(selectedStage.stage_id)?.inputs || []).join(' / ')}
                              </Descriptions.Item>
                              <Descriptions.Item label="输出">
                                {(getStageGuide(selectedStage.stage_id)?.outputs || []).join(' / ')}
                              </Descriptions.Item>
                            </Descriptions>
                          </Space>
                        </Card>
                      ) : null}
                      <Row gutter={[16, 16]}>
                        <Col xs={24} md={8}>
                          <Statistic title="进度" value={selectedStage.progress || 0} suffix="%" />
                        </Col>
                        <Col xs={24} md={8}>
                          <Statistic
                            title="批次"
                            value={`${selectedStage.batch_done || 0} / ${selectedStage.batch_total || 0}`}
                          />
                        </Col>
                        <Col xs={24} md={8}>
                          <Statistic title="耗时(ms)" value={selectedStage.duration_ms || 0} />
                        </Col>
                      </Row>
                      <div style={{ marginTop: 16 }}>
                        <Progress percent={selectedStage.progress || 0} />
                      </div>
                      {selectedStage.error_message ? (
                        <Alert style={{ marginTop: 16 }} type="error" message={selectedStage.error_message} />
                      ) : null}
                      {selectedStage.checkpoint_path ? (
                        <Alert
                          style={{ marginTop: 16 }}
                          type="info"
                          message={`Checkpoint: ${selectedStage.checkpoint_path}`}
                        />
                      ) : null}
                      {Object.keys(selectedStage.metrics || {}).length ? (
                        <Descriptions bordered size="small" column={2} style={{ marginTop: 16 }}>
                          {Object.entries(selectedStage.metrics).map(([key, value]) => (
                            <Descriptions.Item key={key} label={getConfigFieldLabel(key)}>
                              {typeof value === 'object' ? JSON.stringify(value) : String(value)}
                            </Descriptions.Item>
                          ))}
                        </Descriptions>
                      ) : null}
                    </Card>

                    {renderStageArtifactPanel()}

                    {selectedStage.stage_id === '04_knowledge_build' ? (
                      <RunKnowledgeGraph runId={run.run_id} stageStatus={selectedStage.status} />
                    ) : null}

                    <Card
                      title={
                        <Row justify="space-between" align="middle" gutter={[12, 12]}>
                          <Col>
                            <Space wrap>
                              <span>阶段配置</span>
                              <Tag color="blue">{selectedStage.config_edit_scope || 'locked'}</Tag>
                              {selectedStage.config?.model?.model_name ? (
                                <Tag color="gold">{selectedStage.config.model.model_name}</Tag>
                              ) : null}
                              {selectedStage.config?.embedding?.model_name ? (
                                <Tag color="cyan">{selectedStage.config.embedding.model_name}</Tag>
                              ) : null}
                            </Space>
                          </Col>
                          <Col>
                            <Tooltip title={selectedStage.config_editable ? '' : selectedStage.config_lock_reason || '当前阶段配置不可编辑'}>
                              <Button
                                type="primary"
                                onClick={() => openStageConfigEditor(selectedStage)}
                                disabled={!selectedStage.config_editable}
                              >
                                编辑阶段配置
                              </Button>
                            </Tooltip>
                          </Col>
                        </Row>
                      }
                    >
                      {selectedStage.config_lock_reason ? (
                        <Alert
                          style={{ marginBottom: 16 }}
                          type={selectedStage.config_editable ? 'info' : 'warning'}
                          showIcon
                          message={
                            selectedStage.config_editable
                              ? '当前阶段配置可编辑'
                              : '当前阶段配置已锁定'
                          }
                          description={selectedStage.config_lock_reason}
                        />
                      ) : null}

                      <Tabs
                        defaultActiveKey="overview"
                        items={[
                          {
                            key: 'overview',
                            label: '结构化概览',
                            children: stageConfigOverviewSections.length ? (
                              <Row gutter={[16, 16]}>
                                {stageConfigOverviewSections.map(section => (
                                  <Col xs={24} xl={12} key={section.key}>
                                    <Card size="small" title={section.title}>
                                      {renderConfigDescriptions(section.data as Record<string, unknown>, 1)}
                                    </Card>
                                  </Col>
                                ))}
                              </Row>
                            ) : (
                              <Empty
                                description="当前阶段没有可结构化展示的配置"
                                image={Empty.PRESENTED_IMAGE_SIMPLE}
                              />
                            ),
                          },
                          {
                            key: 'prompt',
                            label: `Prompt 模板${
                              selectedStageConfig.prompt_template
                                ? ` (${selectedStageConfig.prompt_template.length} chars)`
                                : ''
                            }`,
                            children: renderPromptBlock(selectedStageConfig.prompt_template),
                          },
                          {
                            key: 'json',
                            label: 'Stage Config JSON',
                            children: (
                              <JsonViewerBlock
                                data={selectedStageConfig}
                                emptyText="当前阶段还没有可展示的 stage_config"
                                maxHeight={420}
                              />
                            ),
                          },
                          {
                            key: 'runtime-defaults',
                            label: '运行默认值',
                            children: (
                              <JsonViewerBlock
                                data={run.resolved_runtime_settings}
                                emptyText="当前运行没有解析到默认配置"
                                maxHeight={420}
                              />
                            ),
                          },
                        ]}
                      />
                    </Card>
                  </Space>
                ) : (
                  <Empty description="暂无可展示的阶段详情" />
                )}
              </Space>
            )
          },
          {
            key: 'outputs',
            label: '问题与回答',
            children: (
              <ExperimentGeneratedContentPanels
                loading={contentLoading}
                questions={questions}
                questionRefs={questionRefs}
                responsesByMode={responsesByMode}
              />
            )
          },
          {
            key: 'analysis',
            label: '结果分析',
            children: (
              <ExperimentInsightsPanels
                loading={insightLoading}
                scoringSummary={scoringSummary}
                selectionSummary={selectionSummary}
                runSummary={runSummary}
                resultSnapshots={run.result_snapshots}
                currentStageProfiles={run.result_stage_profiles}
              />
            )
          },
          {
            key: 'artifacts',
            label: '工件列表',
            children: run.artifacts?.length ? (
              <List
                bordered
                dataSource={run.artifacts}
                renderItem={artifact => (
                  <List.Item>
                    <Space direction="vertical" size={0}>
                      <Text>{artifact.name}</Text>
                      <Text type="secondary">{artifact.path}</Text>
                    </Space>
                    <Space>
                      <Tag>{artifact.size_bytes} bytes</Tag>
                      <Button type="link" onClick={() => handlePreviewArtifact(artifact.artifact_id)}>
                        预览
                      </Button>
                    </Space>
                  </List.Item>
                )}
              />
            ) : (
              <Empty description="当前运行还没有工件产物" />
            )
          },
          {
            key: 'logs',
            label: '运行日志',
            children: run.logs?.length ? (
              <List
                bordered
                dataSource={run.logs}
                renderItem={log => (
                  <List.Item>
                    <Space direction="vertical" size={0} style={{ width: '100%' }}>
                      <Space>
                        <Tag>{log.level}</Tag>
                        {log.stage_id ? <Tag color="blue">{log.stage_id}</Tag> : null}
                        <Text type="secondary">{log.timestamp}</Text>
                      </Space>
                      <Text>{log.message}</Text>
                    </Space>
                  </List.Item>
                )}
              />
            ) : (
              <Empty description="当前运行还没有日志" />
            )
          }
        ]}
      />

      <Modal
        title={editingStage ? `编辑阶段配置: ${editingStage.stage_name}` : '编辑阶段配置'}
        open={configModalOpen}
        onCancel={closeStageConfigEditor}
        onOk={handleSaveStageConfig}
        confirmLoading={configSaving}
        width={980}
        destroyOnClose
      >
        {editingStage ? (
          <Space direction="vertical" size={16} style={{ width: '100%' }}>
            <Alert
              type={editingStage.config_edit_scope === 'limited' ? 'warning' : 'info'}
              showIcon
              message={
                editingStage.config_edit_scope === 'limited'
                  ? '当前仅支持有限编辑'
                  : '当前阶段支持完整编辑'
              }
              description={
                editingStage.config_lock_reason ||
                '保存后将写入当前 run 的冻结配置，后续运行将按该阶段配置执行。'
              }
            />
            <Form form={configForm} layout="vertical">
              {renderStageConfigForm(editingStage.stage_id)}
            </Form>
          </Space>
        ) : (
          <Empty description="未找到可编辑的阶段" />
        )}
      </Modal>

      <Modal
        title={artifactPreview?.name || '工件预览'}
        open={previewOpen}
        onCancel={() => {
          setPreviewOpen(false)
          setArtifactPreview(null)
        }}
        footer={null}
        width={860}
      >
        {previewLoading ? (
          <div style={{ display: 'flex', justifyContent: 'center', padding: '48px 0' }}>
            <Spin />
          </div>
        ) : artifactPreview ? (
          <Space direction="vertical" size={12} style={{ width: '100%' }}>
            <Descriptions bordered size="small" column={1}>
              <Descriptions.Item label="类型">{artifactPreview.content_type}</Descriptions.Item>
              <Descriptions.Item label="路径">{artifactPreview.path}</Descriptions.Item>
              <Descriptions.Item label="大小">{artifactPreview.size_bytes} bytes</Descriptions.Item>
            </Descriptions>
            {renderArtifactPreviewContent(artifactPreview)}
          </Space>
        ) : (
          <Empty description="暂无可预览内容" />
        )}
      </Modal>
      <LiveRunLogFloat
        runId={run.run_id}
        runStatus={run.status}
        sessionKey={liveLogSessionKey}
        refreshing={refreshing}
        actionLoading={actionLoading}
        canContinueBatch={canContinueBatch}
        onRefresh={() => loadRun({ silent: true })}
        onContinueBatch={() => handleAction('continue-batch')}
      />
    </Space>
  )
}

export default RunDetailPage
