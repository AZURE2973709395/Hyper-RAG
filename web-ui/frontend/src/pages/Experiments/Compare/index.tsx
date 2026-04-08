import React, { useEffect, useMemo, useState } from 'react'
import {
  Alert,
  Button,
  Card,
  Col,
  Descriptions,
  Empty,
  Row,
  Select,
  Space,
  Spin,
  Statistic,
  Typography,
  message,
} from 'antd'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  experimentApi,
  ExperimentResponseRecord,
  ExperimentRun,
  ExperimentRunSummary,
  ExperimentScoringSummary,
  ExperimentSelectionSummary,
} from '../api'
import {
  CONTENT_ARTIFACT_IDS,
  ExperimentGeneratedContentPanels,
  getResponseArtifactIds,
} from '../content'
import {
  ExperimentInsightsPanels,
  SUMMARY_ARTIFACT_IDS,
  formatDuration,
  getSummaryArtifactId,
  hasInsightArtifacts,
} from '../insights'
import { renderStatusTag } from '../status'

const { Title, Text } = Typography

const ComparePage: React.FC = () => {
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const currentQueryRunId = searchParams.get('runId') || undefined
  const [loading, setLoading] = useState(true)
  const [detailLoading, setDetailLoading] = useState(false)
  const [insightLoading, setInsightLoading] = useState(false)
  const [runs, setRuns] = useState<ExperimentRun[]>([])
  const [selectedRunId, setSelectedRunId] = useState<string | undefined>(searchParams.get('runId') || undefined)
  const [selectedRun, setSelectedRun] = useState<ExperimentRun | null>(null)
  const [scoringSummary, setScoringSummary] = useState<ExperimentScoringSummary | null>(null)
  const [selectionSummary, setSelectionSummary] = useState<ExperimentSelectionSummary | null>(null)
  const [runSummary, setRunSummary] = useState<ExperimentRunSummary | null>(null)
  const [questions, setQuestions] = useState<string[] | null>(null)
  const [questionRefs, setQuestionRefs] = useState<string[] | null>(null)
  const [responsesByMode, setResponsesByMode] = useState<Record<string, ExperimentResponseRecord[]> | null>(null)

  const loadRuns = async () => {
    setLoading(true)
    try {
      const runList = await experimentApi.getRuns()
      setRuns(runList)

      const requestedRunId = currentQueryRunId || selectedRunId
      const nextRunId =
        requestedRunId && runList.some(run => run.run_id === requestedRunId)
          ? requestedRunId
          : runList.find(run => run.status === 'SUCCESS')?.run_id || runList[0]?.run_id

      setSelectedRunId(nextRunId)
    } catch (error: any) {
      message.error(`加载运行列表失败: ${error.message}`)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadRuns()
  }, [])

  useEffect(() => {
    if (!selectedRunId) {
      setSelectedRun(null)
      setScoringSummary(null)
      setSelectionSummary(null)
      setRunSummary(null)
      setQuestions(null)
      setQuestionRefs(null)
      setResponsesByMode(null)
      return undefined
    }

    if (selectedRunId !== currentQueryRunId) {
      setSearchParams({ runId: selectedRunId }, { replace: true })
    }

    let cancelled = false
    setDetailLoading(true)

    const loadRunDetail = async () => {
      try {
        const run = await experimentApi.getRun(selectedRunId)
        if (cancelled) {
          return
        }
        setSelectedRun(run)
        setDetailLoading(false)

        const scoringArtifactId = getSummaryArtifactId(run.artifacts, SUMMARY_ARTIFACT_IDS.scoring)
        const selectionArtifactId = getSummaryArtifactId(run.artifacts, SUMMARY_ARTIFACT_IDS.selection)
        const runArtifactId = getSummaryArtifactId(run.artifacts, SUMMARY_ARTIFACT_IDS.run)
        const questionArtifactId = getSummaryArtifactId(run.artifacts, CONTENT_ARTIFACT_IDS.questions)
        const questionRefArtifactId = getSummaryArtifactId(run.artifacts, CONTENT_ARTIFACT_IDS.questionRefs)
        const responseArtifactIds = getResponseArtifactIds(run.artifacts)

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
          setQuestions(null)
          setQuestionRefs(null)
          setResponsesByMode(null)
          setInsightLoading(false)
          return
        }

        setInsightLoading(true)

        const loadArtifact = async (artifactId: string | null) => {
          if (!artifactId) {
            return null
          }
          try {
            return await experimentApi.getRunArtifactPreview(selectedRunId, artifactId)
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
      } catch (error: any) {
        if (!cancelled) {
          setDetailLoading(false)
          setInsightLoading(false)
          message.error(`加载运行详情失败: ${error.message}`)
        }
      }
    }

    loadRunDetail().catch(() => {
      if (!cancelled) {
        setDetailLoading(false)
        setInsightLoading(false)
      }
    })

    return () => {
      cancelled = true
    }
  }, [currentQueryRunId, selectedRunId, setSearchParams])

  const runOptions = useMemo(
    () =>
      runs.map(run => ({
        label: `${run.name} | ${run.dataset_name} | ${run.status}`,
        value: run.run_id,
      })),
    [runs]
  )

  const selectedRunHasInsights = useMemo(
    () => hasInsightArtifacts(selectedRun?.artifacts),
    [selectedRun?.artifacts]
  )

  if (loading) {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', paddingTop: 120 }}>
        <Spin size="large" />
      </div>
    )
  }

  if (!runs.length) {
    return (
      <Space direction="vertical" size={16} style={{ width: '100%', padding: 16 }}>
        <Card>
          <Title level={3} style={{ marginBottom: 4 }}>
            结果对比
          </Title>
          <Text type="secondary">按运行查看评分评估、选择评估与模式对比结果。</Text>
        </Card>
        <Empty description="当前还没有可选择的运行记录" />
      </Space>
    )
  }

  return (
    <Space direction="vertical" size={16} style={{ width: '100%', padding: 16 }}>
      <Card>
        <Row justify="space-between" align="middle" gutter={[16, 16]}>
          <Col xs={24} xl={16}>
            <Space direction="vertical" size={4} style={{ width: '100%' }}>
              <Title level={3} style={{ marginBottom: 0 }}>
                结果对比
              </Title>
              <Text type="secondary">聚焦单次运行内不同回答模式的评估与胜负结果，后续可继续扩展跨运行对比。</Text>
              <Select
                style={{ width: '100%', maxWidth: 640 }}
                placeholder="选择一个运行"
                value={selectedRunId}
                options={runOptions}
                onChange={value => setSelectedRunId(value)}
                showSearch
                optionFilterProp="label"
              />
            </Space>
          </Col>
          <Col xs={24} xl={8}>
            <Space>
              <Button onClick={() => loadRuns()}>刷新运行列表</Button>
              {selectedRun ? (
                <Button onClick={() => navigate(`/Experiments/runs/${selectedRun.run_id}`)}>
                  查看运行详情
                </Button>
              ) : null}
            </Space>
          </Col>
        </Row>
      </Card>

      {detailLoading ? (
        <div style={{ display: 'flex', justifyContent: 'center', padding: '80px 0' }}>
          <Spin size="large" />
        </div>
      ) : selectedRun ? (
        <>
          <Card title="运行快照">
            <Row gutter={[16, 16]}>
              <Col xs={24} lg={10}>
                <Descriptions bordered size="small" column={1}>
                  <Descriptions.Item label="运行名称">{selectedRun.name}</Descriptions.Item>
                  <Descriptions.Item label="运行状态">
                    {renderStatusTag(selectedRun.status)}
                  </Descriptions.Item>
                  <Descriptions.Item label="数据集">{selectedRun.dataset_name}</Descriptions.Item>
                  <Descriptions.Item label="模板">{selectedRun.template_name}</Descriptions.Item>
                  <Descriptions.Item label="当前阶段">
                    {selectedRun.current_stage_name || '-'}
                  </Descriptions.Item>
                </Descriptions>
              </Col>
              <Col xs={24} lg={14}>
                <Row gutter={[16, 16]}>
                  <Col xs={24} sm={12} xl={8}>
                    <Card size="small">
                      <Statistic title="总阶段数" value={selectedRun.summary?.total_stages || 0} />
                    </Card>
                  </Col>
                  <Col xs={24} sm={12} xl={8}>
                    <Card size="small">
                      <Statistic title="已完成阶段" value={selectedRun.summary?.completed_stages || 0} />
                    </Card>
                  </Col>
                  <Col xs={24} sm={12} xl={8}>
                    <Card size="small">
                      <Statistic title="数据文件数" value={selectedRun.dataset_file_count || 0} />
                    </Card>
                  </Col>
                  <Col xs={24} sm={12} xl={8}>
                    <Card size="small">
                      <Statistic
                        title="问题数"
                        value={runSummary?.question_count || 0}
                      />
                    </Card>
                  </Col>
                  <Col xs={24} sm={12} xl={8}>
                    <Card size="small">
                      <Statistic
                        title="最佳模式"
                        value={runSummary?.best_mode_by_scoring || scoringSummary?.best_mode || 'N/A'}
                      />
                    </Card>
                  </Col>
                  <Col xs={24} sm={12} xl={8}>
                    <Card size="small">
                      <Statistic
                        title="总耗时"
                        value={formatDuration(runSummary?.totals?.duration_ms)}
                      />
                    </Card>
                  </Col>
                </Row>
              </Col>
            </Row>
          </Card>

          {!selectedRunHasInsights ? (
            <Alert
              type="info"
              showIcon
              message="该运行还没有评估汇总产物"
              description="请先让运行继续执行到评分评估、选择评估或结果汇总阶段，再回到本页查看结果对比。"
            />
          ) : null}

          <ExperimentInsightsPanels
            loading={insightLoading}
            scoringSummary={scoringSummary}
            selectionSummary={selectionSummary}
            runSummary={runSummary}
          />

          <ExperimentGeneratedContentPanels
            loading={insightLoading}
            questions={questions}
            questionRefs={questionRefs}
            responsesByMode={responsesByMode}
          />
        </>
      ) : (
        <Empty description="未找到对应运行" />
      )}
    </Space>
  )
}

export default ComparePage
