import React, { useMemo, useState } from 'react'
import { Alert, Button, Card, Col, Collapse, Empty, List, Modal, Row, Space, Spin, Statistic, Tag, Typography } from 'antd'
import RetrievalHyperGraph from '@/components/RetrievalHyperGraph'
import RetrievalInfo from '@/components/RetrievalInfo'
import { ExperimentResponseRecord, ExperimentRunArtifact } from './api'

const { Paragraph, Text } = Typography

export const CONTENT_ARTIFACT_IDS = {
  questions: '05_questions.json',
  questionRefs: '05_questions_ref.json',
} as const

function answerToText(result: unknown) {
  if (result && typeof result === 'object' && !Array.isArray(result)) {
    const record = result as Record<string, unknown>
    for (const key of ['response', 'answer', 'content', 'result']) {
      const value = record[key]
      if (value) {
        return String(value)
      }
    }
    return JSON.stringify(record, null, 2)
  }

  if (result === null || result === undefined) {
    return ''
  }

  return String(result)
}

type RetrievalEntity = Record<string, unknown>
type RetrievalEdge = Record<string, unknown>
type RetrievalTextUnit = Record<string, unknown>

type ExperimentAnswerDetail = {
  answer: string
  entities: RetrievalEntity[]
  hyperedges: RetrievalEdge[]
  textUnits: RetrievalTextUnit[]
  visualMode: 'graph' | 'hyper'
}

type GraphPreviewState = {
  title: string
  entities: RetrievalEntity[]
  hyperedges: RetrievalEdge[]
  visualMode: 'graph' | 'hyper'
  graphId: string
}

function toRecord(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    return null
  }
  return value as Record<string, unknown>
}

function normalizeEntities(value: unknown): RetrievalEntity[] {
  if (!Array.isArray(value)) {
    return []
  }
  return value
    .map(item => {
      if (typeof item === 'string') {
        return {
          entity_name: item,
          entity_type: 'UNKNOWN',
        }
      }
      return toRecord(item)
    })
    .filter((item): item is RetrievalEntity => Boolean(item))
}

function normalizeHyperedges(value: unknown): RetrievalEdge[] {
  if (!Array.isArray(value)) {
    return []
  }
  return value
    .map(item => {
      if (typeof item === 'string') {
        return { entity_set: item }
      }
      if (Array.isArray(item)) {
        return { entity_set: item.map(entry => String(entry)) }
      }
      return toRecord(item)
    })
    .filter((item): item is RetrievalEdge => Boolean(item))
}

function normalizeTextUnits(value: unknown): RetrievalTextUnit[] {
  if (typeof value === 'string') {
    return [{ content: value }]
  }
  if (!Array.isArray(value)) {
    return []
  }
  return value
    .map(item => {
      if (typeof item === 'string') {
        return { content: item }
      }
      const record = toRecord(item)
      if (!record) {
        return null
      }
      if (!record.content) {
        return {
          ...record,
          content: String(record.text || record.chunk || record.document || JSON.stringify(record)),
        }
      }
      return record
    })
    .filter((item): item is RetrievalTextUnit => Boolean(item))
}

function pickFirstField(record: Record<string, unknown> | null, keys: string[]) {
  if (!record) {
    return undefined
  }
  for (const key of keys) {
    const value = record[key]
    if (value !== undefined && value !== null) {
      return value
    }
  }
  return undefined
}

function toAnswerDetail(result: unknown, mode: string): ExperimentAnswerDetail {
  const record = toRecord(result)
  const entities = normalizeEntities(pickFirstField(record, ['entities', 'nodes', 'entity_list']))
  const hyperedges = normalizeHyperedges(
    pickFirstField(record, ['hyperedges', 'relationships', 'relations', 'edges'])
  )
  const textUnits = normalizeTextUnits(
    pickFirstField(record, ['text_units', 'textUnits', 'contexts', 'context', 'chunks', 'documents'])
  )
  const normalizedMode = mode.toLowerCase()

  return {
    answer: answerToText(result),
    entities,
    hyperedges,
    textUnits,
    visualMode: normalizedMode.includes('graph') && !normalizedMode.includes('hyper') ? 'graph' : 'hyper',
  }
}

export function getResponseArtifactIds(artifacts?: ExperimentRunArtifact[]) {
  return (artifacts || [])
    .filter(
      artifact =>
        artifact.artifact_id.startsWith('06_responses_') && artifact.artifact_id.endsWith('.json')
    )
    .map(artifact => artifact.artifact_id)
    .sort()
}

export function hasGeneratedContentArtifacts(artifacts?: ExperimentRunArtifact[]) {
  return Boolean(
    artifacts?.some(
      artifact =>
        artifact.artifact_id === CONTENT_ARTIFACT_IDS.questions ||
        artifact.artifact_id === CONTENT_ARTIFACT_IDS.questionRefs ||
        artifact.artifact_id.startsWith('06_responses_')
    )
  )
}

type ExperimentGeneratedContentPanelsProps = {
  loading?: boolean
  questions?: string[] | null
  questionRefs?: string[] | null
  responsesByMode?: Record<string, ExperimentResponseRecord[]> | null
}

export const ExperimentGeneratedContentPanels: React.FC<ExperimentGeneratedContentPanelsProps> = ({
  loading,
  questions,
  questionRefs,
  responsesByMode,
}) => {
  const [graphPreview, setGraphPreview] = useState<GraphPreviewState | null>(null)
  const responseModes = useMemo(
    () => Object.keys(responsesByMode || {}).sort(),
    [responsesByMode]
  )

  const questionItems = useMemo(() => {
    const responseLookup: Record<number, Record<string, ExperimentAnswerDetail>> = {}

    Object.entries(responsesByMode || {}).forEach(([mode, records]) => {
      records.forEach(record => {
        const questionIndex = Number(record.question_index)
        if (!responseLookup[questionIndex]) {
          responseLookup[questionIndex] = {}
        }
        responseLookup[questionIndex][mode] = toAnswerDetail(record.result, mode)
      })
    })

    return (questions || []).map((question, index) => ({
      key: index,
      index,
      question,
      reference: questionRefs?.[index] || '',
      answers: responseLookup[index] || {},
    }))
  }, [questionRefs, questions, responsesByMode])

  if (!questionItems.length && !responseModes.length) {
    return loading ? (
      <div style={{ display: 'flex', justifyContent: 'center', padding: '48px 0' }}>
        <Spin />
      </div>
    ) : (
      <Empty description="当前运行还没有可展示的问题和回答产物" />
    )
  }

  return (
    <Space direction="vertical" size={16} style={{ width: '100%' }}>
      <Card title="问题生成">
        <Row gutter={[16, 16]}>
          <Col xs={24} sm={8}>
            <Statistic title="问题数" value={questionItems.length} />
          </Col>
          <Col xs={24} sm={8}>
            <Statistic title="参考片段数" value={(questionRefs || []).filter(Boolean).length} />
          </Col>
          <Col xs={24} sm={8}>
            <Statistic title="回答模式数" value={responseModes.length} />
          </Col>
        </Row>
        {questionItems.length ? (
          <List
            style={{ marginTop: 16 }}
            bordered
            pagination={{ pageSize: 6, size: 'small' }}
            dataSource={questionItems}
            renderItem={item => (
              <List.Item>
                <Space direction="vertical" size={8} style={{ width: '100%' }}>
                  <Space>
                    <Tag color="blue">{`Q${item.index + 1}`}</Tag>
                    <Text type="secondary">{`question_index = ${item.index}`}</Text>
                  </Space>
                  <Paragraph style={{ marginBottom: 0 }}>{item.question}</Paragraph>
                  {item.reference ? (
                    <Alert
                      type="info"
                      showIcon
                      message="题目参考上下文"
                      description={
                        <Paragraph
                          style={{ marginBottom: 0, whiteSpace: 'pre-wrap' }}
                          ellipsis={{ rows: 4, expandable: true }}
                        >
                          {item.reference}
                        </Paragraph>
                      }
                    />
                  ) : null}
                </Space>
              </List.Item>
            )}
          />
        ) : (
          <Empty description="暂无问题产物" />
        )}
      </Card>

      <Card title="回答对比">
        {questionItems.length && responseModes.length ? (
          <List
            pagination={{ pageSize: 3, size: 'small' }}
            dataSource={questionItems}
            renderItem={item => (
              <List.Item>
                <Card
                  size="small"
                  style={{ width: '100%' }}
                  title={
                    <Space>
                      <Tag color="purple">{`Q${item.index + 1}`}</Tag>
                      <Text strong>{item.question}</Text>
                    </Space>
                  }
                >
                  {item.reference ? (
                    <Alert
                      style={{ marginBottom: 16 }}
                      type="info"
                      showIcon
                      message="题目参考上下文"
                      description={
                        <Paragraph
                          style={{ marginBottom: 0, whiteSpace: 'pre-wrap' }}
                          ellipsis={{ rows: 4, expandable: true }}
                        >
                          {item.reference}
                        </Paragraph>
                      }
                    />
                  ) : null}
                  <Row gutter={[16, 16]}>
                    {responseModes.map(mode => (
                      <Col key={mode} xs={24} md={responseModes.length > 1 ? 12 : 24} xl={8}>
                        {(() => {
                          const answerDetail = item.answers[mode]
                          const hasRetrievalDetails = Boolean(
                            answerDetail?.entities.length ||
                              answerDetail?.hyperedges.length ||
                              answerDetail?.textUnits.length
                          )
                          const edgeLabel = answerDetail?.visualMode === 'graph' ? '关系边' : '超边'

                          return (
                        <Card
                          size="small"
                          title={
                            <Space>
                              <Text strong>{mode}</Text>
                              {answerDetail ? <Tag color="success">已生成</Tag> : <Tag>缺失</Tag>}
                            </Space>
                          }
                        >
                          {hasRetrievalDetails ? (
                            <Space wrap size={[8, 8]} style={{ marginBottom: 12 }}>
                              <Tag color="blue">{`实体 ${answerDetail.entities.length}`}</Tag>
                              <Tag color="green">{`${edgeLabel} ${answerDetail.hyperedges.length}`}</Tag>
                              <Tag color="purple">{`片段 ${answerDetail.textUnits.length}`}</Tag>
                            </Space>
                          ) : null}
                          <Paragraph
                            style={{ marginBottom: 0, whiteSpace: 'pre-wrap' }}
                            ellipsis={{ rows: 8, expandable: true }}
                          >
                            {answerDetail?.answer || '当前问题尚未生成该模式回答。'}
                          </Paragraph>
                          {hasRetrievalDetails ? (
                            <>
                              <RetrievalInfo
                                entities={answerDetail.entities}
                                hyperedges={answerDetail.hyperedges}
                                textUnits={answerDetail.textUnits}
                                mode={answerDetail.visualMode}
                              />
                              {(answerDetail.entities.length || answerDetail.hyperedges.length) ? (
                                <Collapse
                                  style={{ marginTop: 12 }}
                                  size="small"
                                  items={[
                                    {
                                      key: `${mode}-graph`,
                                      label: '关系结构图',
                                      children: (
                                        <Space direction="vertical" size={12} style={{ width: '100%' }}>
                                          <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
                                            <Button
                                              size="small"
                                              type="primary"
                                              onClick={() =>
                                                setGraphPreview({
                                                  title: `Q${item.index + 1} / ${mode} / 关系结构图`,
                                                  entities: answerDetail.entities,
                                                  hyperedges: answerDetail.hyperedges,
                                                  visualMode: answerDetail.visualMode,
                                                  graphId: `experiment-retrieval-modal-${mode}-${item.index}`,
                                                })
                                              }
                                            >
                                              放大查看
                                            </Button>
                                          </div>
                                          <RetrievalHyperGraph
                                            entities={answerDetail.entities}
                                            hyperedges={answerDetail.hyperedges}
                                            height="320px"
                                            mode={answerDetail.visualMode}
                                            graphId={`experiment-retrieval-${mode}-${item.index}`}
                                          />
                                        </Space>
                                      ),
                                    },
                                  ]}
                                />
                              ) : null}
                            </>
                          ) : null}
                        </Card>
                          )
                        })()}
                      </Col>
                    ))}
                  </Row>
                </Card>
              </List.Item>
            )}
          />
        ) : (
          <Empty description="暂无回答产物" />
        )}
      </Card>
      <Modal
        open={Boolean(graphPreview)}
        title={graphPreview?.title || '关系结构图'}
        onCancel={() => setGraphPreview(null)}
        footer={null}
        width="88vw"
        style={{ top: 24 }}
        destroyOnClose
      >
        {graphPreview ? (
          <div style={{ height: '72vh' }}>
            <RetrievalHyperGraph
              entities={graphPreview.entities}
              hyperedges={graphPreview.hyperedges}
              height="100%"
              mode={graphPreview.visualMode}
              graphId={graphPreview.graphId}
            />
          </div>
        ) : null}
      </Modal>
    </Space>
  )
}
