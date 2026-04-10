import React, { useEffect, useMemo, useState } from 'react'
import {
  Alert,
  Button,
  Card,
  Form,
  Input,
  InputNumber,
  Modal,
  Select,
  Space,
  Spin,
  Table,
  Tag,
  Tooltip,
  Typography,
  message
} from 'antd'
import { useNavigate } from 'react-router-dom'
import {
  ConfigCenterDefaults,
  EmbeddingProfile,
  experimentApi,
  ExperimentDataset,
  ExperimentRun,
  ExperimentTemplate,
  LLMProfile,
  PromptProfile
} from '../api'
import { renderStatusTag } from '../status'

const { Title, Text } = Typography

const RunsPage: React.FC = () => {
  const navigate = useNavigate()
  const [form] = Form.useForm()
  const [loading, setLoading] = useState(true)
  const [creating, setCreating] = useState(false)
  const [modalOpen, setModalOpen] = useState(false)
  const [runs, setRuns] = useState<ExperimentRun[]>([])
  const [datasets, setDatasets] = useState<ExperimentDataset[]>([])
  const [templates, setTemplates] = useState<ExperimentTemplate[]>([])
  const [llmProfiles, setLlmProfiles] = useState<LLMProfile[]>([])
  const [embeddingProfiles, setEmbeddingProfiles] = useState<EmbeddingProfile[]>([])
  const [promptProfiles, setPromptProfiles] = useState<PromptProfile[]>([])
  const [configDefaults, setConfigDefaults] = useState<ConfigCenterDefaults | null>(null)

  const datasetOptions = useMemo(
    () =>
      datasets.map(dataset => ({
        label: `${dataset.name} (${dataset.mode} / ${dataset.file_count} files)`,
        value: dataset.dataset_id
      })),
    [datasets]
  )

  const templateOptions = useMemo(
    () =>
      templates.map(template => ({
        label: template.name,
        value: template.template_id
      })),
    [templates]
  )

  const llmOptions = useMemo(
    () =>
      llmProfiles.map(profile => ({
        label: profile.name,
        value: profile.llm_profile_id
      })),
    [llmProfiles]
  )

  const embeddingOptions = useMemo(
    () =>
      embeddingProfiles.map(profile => ({
        label: profile.name,
        value: profile.embedding_profile_id
      })),
    [embeddingProfiles]
  )

  const getPromptOptions = (family: string) =>
    promptProfiles
      .filter(profile => profile.target_family === family)
      .map(profile => ({
        label: profile.name,
        value: profile.prompt_profile_id
      }))

  const loadData = async () => {
    setLoading(true)
    try {
      const [runList, datasetList, templateList, llmList, embeddingList, promptList, defaults] = await Promise.all([
        experimentApi.getRuns(),
        experimentApi.getDatasets(),
        experimentApi.getTemplates(),
        experimentApi.getLLMProfiles(),
        experimentApi.getEmbeddingProfiles(),
        experimentApi.getPromptProfiles(),
        experimentApi.getConfigDefaults()
      ])
      setRuns(runList)
      setDatasets(datasetList)
      setTemplates(templateList)
      setLlmProfiles(llmList)
      setEmbeddingProfiles(embeddingList)
      setPromptProfiles(promptList)
      setConfigDefaults(defaults)
    } catch (error: any) {
      message.error(`加载运行列表失败: ${error.message}`)
    } finally {
      setLoading(false)
    }
  }

  const handleStartRun = async (runId: string) => {
    try {
      await experimentApi.startRun(runId)
      message.success('运行已启动')
      await loadData()
    } catch (error: any) {
      message.error(`启动运行失败: ${error.message}`)
    }
  }

  const handleContinueBatch = async (runId: string) => {
    try {
      await experimentApi.continueRunBatch(runId)
      message.success('已继续执行一个批次')
      await loadData()
    } catch (error: any) {
      message.error(`继续运行失败: ${error.message}`)
    }
  }

  const handleContinueAll = async (runId: string) => {
    try {
      await experimentApi.continueRunAll(runId)
      message.success('已继续执行当前阶段剩余批次')
      await loadData()
    } catch (error: any) {
      message.error(`继续运行失败: ${error.message}`)
    }
  }

  useEffect(() => {
    loadData()
  }, [])

  const openCreateModal = () => {
    form.resetFields()
    form.setFieldsValue({
      template_id: 'paper_reproduce',
      build_batch_size: 10,
      question_stage: 2,
      question_target_count: 20,
      question_batch_size: 5,
      answer_modes: ['llm', 'naive', 'graph', 'hyper'],
      response_batch_size: 5,
      auto_continue: false,
      llm_profile_id: configDefaults?.default_llm_profile_id || undefined,
      embedding_profile_id: configDefaults?.default_embedding_profile_id || undefined,
      prompt_bindings: configDefaults?.default_prompt_bindings || {}
    })
    setModalOpen(true)
  }

  const handleCreateRun = async () => {
    try {
      const values = await form.validateFields()
      setCreating(true)
        const result = await experimentApi.createRun({
          dataset_id: values.dataset_id,
          template_id: values.template_id,
          name: values.name,
          base_profile_selection: {
            llm_profile_id: values.llm_profile_id,
            embedding_profile_id: values.embedding_profile_id,
            prompt_bindings: values.prompt_bindings || {}
          },
          config_snapshot: {
            build_batch_size: values.build_batch_size,
            question_stage: values.question_stage,
            question_target_count: values.question_target_count,
            question_batch_size: values.question_batch_size,
            answer_modes: values.answer_modes,
            response_batch_size: values.response_batch_size,
            auto_continue: values.auto_continue
          }
        })
      message.success('运行创建成功')
      setModalOpen(false)
      form.resetFields()
      await loadData()
      navigate(`/Experiments/runs/${result.data.run_id}`)
    } catch (error: any) {
      if (error?.errorFields) {
        return
      }
      message.error(`创建运行失败: ${error.message}`)
    } finally {
      setCreating(false)
    }
  }

  return (
    <Space direction="vertical" size={16} style={{ width: '100%', padding: 16 }}>
      <Card>
        <Space direction="vertical" size={4}>
          <Title level={3} style={{ marginBottom: 0 }}>
            运行列表
          </Title>
          <Text type="secondary">查看实验运行实例，后续在这里串联执行状态、日志、工件和恢复能力。</Text>
        </Space>
        <div style={{ marginTop: 16 }}>
          <Space>
            <Button onClick={() => loadData()}>刷新</Button>
            <Button onClick={() => navigate('/Experiments/config-center')}>配置中心</Button>
            <Button type="primary" onClick={() => openCreateModal()}>
              新建运行
            </Button>
          </Space>
        </div>
      </Card>

      <Card title="运行列表">
        {loading ? (
          <div style={{ display: 'flex', justifyContent: 'center', padding: 120 }}>
            <Spin size="large" />
          </div>
        ) : (
          <Table
            rowKey="run_id"
            dataSource={runs}
            columns={[
              {
                title: '运行名称',
                dataIndex: 'name'
              },
              {
                title: '数据集',
                dataIndex: 'dataset_name'
              },
              {
                title: '模板',
                dataIndex: 'template_name'
              },
              {
                title: '当前阶段',
                dataIndex: 'current_stage_name',
                render: value => value || '-'
              },
              {
                title: '状态',
                dataIndex: 'status',
                render: value => renderStatusTag(value)
              },
              {
                title: '创建时间',
                dataIndex: 'created_at'
              },
              {
                title: '操作',
                render: (_, record) => (
                  <Space>
                    <Button type="link" onClick={() => navigate(`/Experiments/runs/${record.run_id}`)}>
                      详情
                    </Button>
                    {record.status === 'SUCCESS' ? (
                      <Button type="link" onClick={() => navigate(`/Experiments/compare?runId=${record.run_id}`)}>
                        对比
                      </Button>
                    ) : null}
                    {record.status === 'PENDING' ? (
                      <Tooltip title={record.dataset_file_count ? '' : '请先为该数据集上传文件'}>
                        <Button
                          type="link"
                          disabled={!record.dataset_file_count}
                          onClick={() => handleStartRun(record.run_id)}
                        >
                          启动
                        </Button>
                      </Tooltip>
                    ) : null}
                    {record.status === 'FAILED' ? (
                      <Tooltip title={record.dataset_file_count ? '' : '请先为该数据集上传文件'}>
                        <Button
                          type="link"
                          disabled={!record.dataset_file_count}
                          onClick={() => handleStartRun(record.run_id)}
                        >
                          重试
                        </Button>
                      </Tooltip>
                    ) : null}
                    {record.status === 'WAITING_APPROVAL' || record.status === 'PAUSED' ? (
                      <Button type="link" onClick={() => handleContinueBatch(record.run_id)}>
                        继续批次
                      </Button>
                    ) : null}
                    {record.status === 'WAITING_APPROVAL' || record.status === 'PAUSED' ? (
                      <Button type="link" onClick={() => handleContinueAll(record.run_id)}>
                        继续全部
                      </Button>
                    ) : null}
                    <Tag color={record.dataset_file_count ? 'blue' : 'red'}>
                      {record.dataset_file_count || 0} files
                    </Tag>
                    <Tag>{record.summary?.total_stages || 0} stages</Tag>
                  </Space>
                )
              }
            ]}
            locale={{ emptyText: '暂无运行记录' }}
          />
        )}
      </Card>

      <Modal
        title="新建运行"
        open={modalOpen}
        confirmLoading={creating}
        onCancel={() => setModalOpen(false)}
        onOk={handleCreateRun}
        width={720}
        destroyOnClose
      >
        <Form
          form={form}
          layout="vertical"
        >
          <Form.Item label="运行名称" name="name" rules={[{ required: true, message: '请输入运行名称' }]}>
            <Input placeholder="例如：Neurology 2-stage baseline run" />
          </Form.Item>
          <Form.Item label="数据集" name="dataset_id" rules={[{ required: true, message: '请选择数据集' }]}>
            <Select options={datasetOptions} placeholder="请选择数据集" />
          </Form.Item>
          <Form.Item label="模板" name="template_id" rules={[{ required: true, message: '请选择模板' }]}>
            <Select options={templateOptions} placeholder="请选择实验模板" />
          </Form.Item>
          <Alert
            style={{ marginBottom: 16 }}
            showIcon
            type="info"
            message="基础配置资产"
            description="这里选择的是实验基准配置。创建运行时，后端会复制为 run 级快照，后续阶段仍可在运行详情中继续调整。"
          />
          <Form.Item label="基础 LLM 配置" name="llm_profile_id">
            <Select allowClear options={llmOptions} placeholder="请选择基础 LLM 配置" />
          </Form.Item>
          <Form.Item label="基础 Embedding 配置" name="embedding_profile_id">
            <Select allowClear options={embeddingOptions} placeholder="请选择基础 Embedding 配置" />
          </Form.Item>
          <Form.Item label="知识库构建 Prompt" name={['prompt_bindings', '04_knowledge_build']}>
            <Select allowClear options={getPromptOptions('hyperrag_insert')} placeholder="请选择知识库构建 Prompt" />
          </Form.Item>
          <Form.Item label="问题生成 Prompt" name={['prompt_bindings', '05_question_generation']}>
            <Select
              allowClear
              options={getPromptOptions('experiment_question_generation')}
              placeholder="请选择问题生成 Prompt"
            />
          </Form.Item>
          <Form.Item label="回答生成 Prompt" name={['prompt_bindings', '06_answer_generation']}>
            <Select allowClear options={getPromptOptions('hyperrag_query')} placeholder="请选择回答生成 Prompt" />
          </Form.Item>
          <Form.Item label="评分评估 Prompt" name={['prompt_bindings', '07_scoring_evaluation']}>
            <Select
              allowClear
              options={getPromptOptions('experiment_scoring_evaluation')}
              placeholder="请选择评分评估 Prompt"
            />
          </Form.Item>
          <Form.Item label="选择评估 Prompt" name={['prompt_bindings', '08_selection_evaluation']}>
            <Select
              allowClear
              options={getPromptOptions('experiment_selection_evaluation')}
              placeholder="请选择选择评估 Prompt"
            />
          </Form.Item>
          <Form.Item label="知识库批次大小" name="build_batch_size">
            <InputNumber min={1} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item label="问题阶段数" name="question_stage">
            <Select
              options={[
                { label: '1-stage', value: 1 },
                { label: '2-stage', value: 2 },
                { label: '3-stage', value: 3 }
              ]}
            />
          </Form.Item>
          <Form.Item label="目标问题数" name="question_target_count">
            <InputNumber min={1} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item label="问题批次大小" name="question_batch_size">
            <InputNumber min={1} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item label="回答模式" name="answer_modes">
            <Select
              mode="multiple"
              options={[
                { label: 'LLM', value: 'llm' },
                { label: 'Naive', value: 'naive' },
                { label: 'Graph', value: 'graph' },
                { label: 'Hyper-RAG', value: 'hyper' },
                { label: 'Hyper-RAG-Lite', value: 'hyper-lite' }
              ]}
            />
          </Form.Item>
          <Form.Item label="回答批次大小" name="response_batch_size">
            <InputNumber min={1} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item label="自动继续" name="auto_continue">
            <Select
              options={[
                { label: '否，手动继续', value: false },
                { label: '是，自动继续', value: true }
              ]}
            />
          </Form.Item>
        </Form>
      </Modal>
    </Space>
  )
}

export default RunsPage
