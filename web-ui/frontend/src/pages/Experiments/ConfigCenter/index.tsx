import React, { useEffect, useMemo, useState } from 'react'
import {
  Alert,
  Button,
  Card,
  Empty,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Select,
  Space,
  Spin,
  Table,
  Tabs,
  Tag,
  Typography,
  message
} from 'antd'
import { JsonView, collapseAllNested, defaultStyles } from 'react-json-view-lite'
import 'react-json-view-lite/dist/index.css'
import {
  ConfigCenterDefaults,
  EmbeddingProfile,
  experimentApi,
  LLMProfile,
  PromptProfile
} from '../api'

const { Title, Text, Paragraph } = Typography
const { TextArea } = Input

type ConfigKind = 'llm' | 'embedding' | 'prompt'

type ModalState = {
  open: boolean
  kind: ConfigKind
  mode: 'create' | 'edit'
  record?: LLMProfile | EmbeddingProfile | PromptProfile | null
}

type PromptTestState = {
  open: boolean
  record: PromptProfile | null
  result: Record<string, unknown> | null
}

const PROMPT_BINDING_FIELDS = [
  { key: 'hyperrag_insert', label: '文件嵌入默认 Prompt', family: 'hyperrag_insert' },
  { key: 'hyperrag_query', label: '检索问答默认 Prompt', family: 'hyperrag_query' },
  { key: '04_knowledge_build', label: '知识库构建 Prompt', family: 'hyperrag_insert' },
  { key: '05_question_generation', label: '问题生成 Prompt', family: 'experiment_question_generation' },
  { key: '06_answer_generation', label: '回答生成 Prompt', family: 'hyperrag_query' },
  { key: '07_scoring_evaluation', label: '评分评估 Prompt', family: 'experiment_scoring_evaluation' },
  { key: '08_selection_evaluation', label: '选择评估 Prompt', family: 'experiment_selection_evaluation' },
  { key: 'chat_llm_system', label: 'LLM 对话默认 Prompt', family: 'chat_llm_system' }
]

const hasRenderableConfigValue = (value: unknown): boolean => {
  if (value === null || value === undefined) {
    return false
  }
  if (typeof value === 'string') {
    return value.trim().length > 0
  }
  if (Array.isArray(value)) {
    return value.length > 0
  }
  if (typeof value === 'object') {
    return Object.keys(value as Record<string, unknown>).length > 0
  }
  return true
}

const normalizeJsonData = (data: unknown): Record<string, unknown> => {
  if (Array.isArray(data)) {
    return { items: data }
  }
  if (data && typeof data === 'object') {
    return data as Record<string, unknown>
  }
  return { value: data }
}

type JsonViewerBlockProps = {
  data?: unknown
  emptyText?: string
  maxHeight?: number
}

const JsonViewerBlock: React.FC<JsonViewerBlockProps> = ({
  data,
  emptyText = '暂无 JSON 数据',
  maxHeight = 360,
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

const ConfigCenterPage: React.FC = () => {
  const [defaultsForm] = Form.useForm()
  const [modalForm] = Form.useForm()
  const [promptTestForm] = Form.useForm()
  const [loading, setLoading] = useState(true)
  const [savingDefaults, setSavingDefaults] = useState(false)
  const [modalState, setModalState] = useState<ModalState>({
    open: false,
    kind: 'llm',
    mode: 'create',
    record: null
  })
  const [savingModal, setSavingModal] = useState(false)
  const [testingPrompt, setTestingPrompt] = useState(false)
  const [activeTab, setActiveTab] = useState<ConfigKind>('llm')
  const [llmProfiles, setLlmProfiles] = useState<LLMProfile[]>([])
  const [embeddingProfiles, setEmbeddingProfiles] = useState<EmbeddingProfile[]>([])
  const [promptProfiles, setPromptProfiles] = useState<PromptProfile[]>([])
  const [defaults, setDefaults] = useState<ConfigCenterDefaults | null>(null)
  const [promptTestState, setPromptTestState] = useState<PromptTestState>({
    open: false,
    record: null,
    result: null
  })

  const loadData = async () => {
    setLoading(true)
    try {
      const [llms, embeddings, prompts, defaultsData] = await Promise.all([
        experimentApi.getLLMProfiles(),
        experimentApi.getEmbeddingProfiles(),
        experimentApi.getPromptProfiles(),
        experimentApi.getConfigDefaults()
      ])
      setLlmProfiles(llms)
      setEmbeddingProfiles(embeddings)
      setPromptProfiles(prompts)
      setDefaults(defaultsData)
      defaultsForm.setFieldsValue({
        default_llm_profile_id: defaultsData.default_llm_profile_id || undefined,
        default_embedding_profile_id: defaultsData.default_embedding_profile_id || undefined,
        default_prompt_bindings: defaultsData.default_prompt_bindings || {}
      })
    } catch (error: any) {
      message.error(`加载配置中心失败: ${error.message}`)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadData()
  }, [])

  const llmOptions = useMemo(
    () =>
      llmProfiles.map(item => ({
        label: item.name,
        value: item.llm_profile_id
      })),
    [llmProfiles]
  )

  const embeddingOptions = useMemo(
    () =>
      embeddingProfiles.map(item => ({
        label: item.name,
        value: item.embedding_profile_id
      })),
    [embeddingProfiles]
  )

  const promptOptionsByFamily = (family: string) =>
    promptProfiles
      .filter(item => item.target_family === family)
      .map(item => ({
        label: item.name,
        value: item.prompt_profile_id
      }))

  const openCreateModal = (kind: ConfigKind) => {
    setModalState({
      open: true,
      kind,
      mode: 'create',
      record: null
    })
    modalForm.resetFields()
    if (kind === 'prompt') {
      modalForm.setFieldsValue({
        profile_type: 'single_template',
        target_family: 'experiment_question_generation',
        template_map_text: '{\n  "rag_response": "..." \n}'
      })
    }
  }

  const openEditModal = (kind: ConfigKind, record: LLMProfile | EmbeddingProfile | PromptProfile) => {
    setModalState({
      open: true,
      kind,
      mode: 'edit',
      record
    })
    modalForm.resetFields()
    if (kind === 'llm') {
      const item = record as LLMProfile
      modalForm.setFieldsValue(item)
      return
    }
    if (kind === 'embedding') {
      const item = record as EmbeddingProfile
      modalForm.setFieldsValue(item)
      return
    }
    const item = record as PromptProfile
    modalForm.setFieldsValue({
      ...item,
      template_map_text: JSON.stringify(item.template_map || {}, null, 2)
    })
  }

  const handleDelete = async (kind: ConfigKind, profileId: string) => {
    try {
      if (kind === 'llm') {
        await experimentApi.deleteLLMProfile(profileId)
      } else if (kind === 'embedding') {
        await experimentApi.deleteEmbeddingProfile(profileId)
      } else {
        await experimentApi.deletePromptProfile(profileId)
      }
      message.success('配置已删除')
      await loadData()
    } catch (error: any) {
      message.error(`删除失败: ${error.message}`)
    }
  }

  const openPromptTestModal = (record: PromptProfile) => {
    const defaultVariables = (record.variables || []).reduce<Record<string, unknown>>((acc, item) => {
      acc[item.name] = item.default ?? ''
      return acc
    }, {})
    promptTestForm.setFieldsValue({
      prompt_key: record.profile_type === 'bundle' ? record.target_keys?.[0] || undefined : undefined,
      variables_text: JSON.stringify(defaultVariables, null, 2)
    })
    setPromptTestState({
      open: true,
      record,
      result: null
    })
  }

  const closePromptTestModal = () => {
    setPromptTestState({
      open: false,
      record: null,
      result: null
    })
    promptTestForm.resetFields()
  }

  const handleTestPrompt = async () => {
    if (!promptTestState.record) {
      return
    }
    try {
      const values = await promptTestForm.validateFields()
      let variables = {}
      try {
        variables = values.variables_text ? JSON.parse(values.variables_text) : {}
      } catch (error) {
        message.error('变量 JSON 解析失败，请检查格式')
        return
      }
      setTestingPrompt(true)
      const result = await experimentApi.testPromptProfile(promptTestState.record.prompt_profile_id, {
        variables,
        prompt_key: values.prompt_key || undefined
      })
      setPromptTestState(prev => ({
        ...prev,
        result: result.data
      }))
      message.success('Prompt 试跑完成')
    } catch (error: any) {
      if (error?.errorFields) {
        return
      }
      message.error(`Prompt 试跑失败: ${error.message}`)
    } finally {
      setTestingPrompt(false)
    }
  }

  const handleSaveDefaults = async () => {
    try {
      const values = await defaultsForm.validateFields()
      setSavingDefaults(true)
      const payload = {
        default_llm_profile_id: values.default_llm_profile_id,
        default_embedding_profile_id: values.default_embedding_profile_id,
        default_prompt_bindings: values.default_prompt_bindings || {}
      }
      await experimentApi.updateConfigDefaults(payload)
      message.success('默认绑定已保存')
      await loadData()
    } catch (error: any) {
      if (error?.errorFields) {
        return
      }
      message.error(`保存默认绑定失败: ${error.message}`)
    } finally {
      setSavingDefaults(false)
    }
  }

  const handleSubmitModal = async () => {
    try {
      const values = await modalForm.validateFields()
      setSavingModal(true)

      if (modalState.kind === 'llm') {
        const payload = {
          name: values.name,
          description: values.description,
          provider: values.provider,
          model_name: values.model_name,
          base_url: values.base_url,
          max_tokens: values.max_tokens,
          temperature: values.temperature
        }
        if (modalState.mode === 'create') {
          await experimentApi.createLLMProfile(values.llm_profile_id, payload)
        } else if (modalState.record) {
          await experimentApi.updateLLMProfile((modalState.record as LLMProfile).llm_profile_id, payload)
        }
      } else if (modalState.kind === 'embedding') {
        const payload = {
          name: values.name,
          description: values.description,
          provider: values.provider,
          model_name: values.model_name,
          base_url: values.base_url,
          embedding_dim: values.embedding_dim
        }
        if (modalState.mode === 'create') {
          await experimentApi.createEmbeddingProfile(values.embedding_profile_id, payload)
        } else if (modalState.record) {
          await experimentApi.updateEmbeddingProfile(
            (modalState.record as EmbeddingProfile).embedding_profile_id,
            payload
          )
        }
      } else {
        const payload: Record<string, unknown> = {
          name: values.name,
          description: values.description,
          profile_type: values.profile_type,
          target_family: values.target_family
        }
        if (values.profile_type === 'single_template') {
          payload.template = values.template
          payload.target_keys = [values.prompt_target_key || values.target_family]
        } else {
          payload.template_map = JSON.parse(values.template_map_text || '{}')
          payload.target_keys = Object.keys(payload.template_map as Record<string, string>)
        }

        if (modalState.mode === 'create') {
          await experimentApi.createPromptProfile(values.prompt_profile_id, payload)
        } else if (modalState.record) {
          await experimentApi.updatePromptProfile(
            (modalState.record as PromptProfile).prompt_profile_id,
            payload
          )
        }
      }

      message.success('配置已保存')
      setModalState(prev => ({ ...prev, open: false, record: null }))
      modalForm.resetFields()
      await loadData()
    } catch (error: any) {
      if (error?.errorFields) {
        return
      }
      message.error(`保存失败: ${error.message}`)
    } finally {
      setSavingModal(false)
    }
  }

  const renderReadonlyTag = (record: { is_builtin?: boolean; readonly?: boolean }) => (
    <Space size={4}>
      {record.is_builtin ? <Tag color="gold">内置</Tag> : null}
      {record.readonly ? <Tag color="red">只读</Tag> : null}
    </Space>
  )

  if (loading) {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', paddingTop: 120 }}>
        <Spin size="large" />
      </div>
    )
  }

  return (
    <Space direction="vertical" size={16} style={{ width: '100%', padding: 16 }}>
      <Card>
        <Space direction="vertical" size={4}>
          <Title level={3} style={{ marginBottom: 0 }}>
            配置中心
          </Title>
          <Text type="secondary">统一管理实验平台、对话页、文件嵌入页共用的 LLM / Embedding / Prompt 配置资产。</Text>
        </Space>
      </Card>

      <Card title="默认绑定">
        <Alert
          showIcon
          type="info"
          style={{ marginBottom: 16 }}
          message="默认绑定用于新建运行与后续页面默认值。实际运行时会复制为快照，不会直接引用配置资产。"
        />
        <Form form={defaultsForm} layout="vertical">
          <Space direction="vertical" style={{ width: '100%' }} size={12}>
            <Form.Item label="默认 LLM 配置" name="default_llm_profile_id">
              <Select allowClear options={llmOptions} placeholder="请选择默认 LLM 配置" />
            </Form.Item>
            <Form.Item label="默认 Embedding 配置" name="default_embedding_profile_id">
              <Select allowClear options={embeddingOptions} placeholder="请选择默认 Embedding 配置" />
            </Form.Item>
            {PROMPT_BINDING_FIELDS.map(item => (
              <Form.Item
                key={item.key}
                label={item.label}
                name={['default_prompt_bindings', item.key]}
              >
                <Select
                  allowClear
                  options={promptOptionsByFamily(item.family)}
                  placeholder={`请选择${item.label}`}
                />
              </Form.Item>
            ))}
            <Button type="primary" loading={savingDefaults} onClick={handleSaveDefaults}>
              保存默认绑定
            </Button>
          </Space>
        </Form>
      </Card>

      <Card
        title="配置资产"
        extra={
          <Space>
            <Button onClick={() => openCreateModal(activeTab)}>新建当前类型配置</Button>
            <Button onClick={loadData}>刷新</Button>
          </Space>
        }
      >
        <Tabs
          activeKey={activeTab}
          onChange={key => setActiveTab(key as ConfigKind)}
          items={[
            {
              key: 'llm',
              label: `LLM 配置 (${llmProfiles.length})`,
              children: (
                <Table
                  rowKey="llm_profile_id"
                  dataSource={llmProfiles}
                  pagination={false}
                  columns={[
                    { title: '名称', dataIndex: 'name' },
                    { title: '模型', dataIndex: 'model_name' },
                    { title: 'Base URL', dataIndex: 'base_url' },
                    { title: 'Max Tokens', dataIndex: 'max_tokens' },
                    { title: 'Temperature', dataIndex: 'temperature' },
                    {
                      title: '状态',
                      render: (_, record) => renderReadonlyTag(record)
                    },
                    {
                      title: '操作',
                      render: (_, record) => (
                        <Space>
                          <Button type="link" onClick={() => openEditModal('llm', record)}>
                            编辑
                          </Button>
                          <Popconfirm
                            title="确认删除这个 LLM 配置？"
                            onConfirm={() => handleDelete('llm', record.llm_profile_id)}
                            disabled={!!record.readonly}
                          >
                            <Button type="link" danger disabled={!!record.readonly}>
                              删除
                            </Button>
                          </Popconfirm>
                        </Space>
                      )
                    }
                  ]}
                />
              )
            },
            {
              key: 'embedding',
              label: `Embedding 配置 (${embeddingProfiles.length})`,
              children: (
                <Table
                  rowKey="embedding_profile_id"
                  dataSource={embeddingProfiles}
                  pagination={false}
                  columns={[
                    { title: '名称', dataIndex: 'name' },
                    { title: '模型', dataIndex: 'model_name' },
                    { title: 'Base URL', dataIndex: 'base_url' },
                    { title: '向量维度', dataIndex: 'embedding_dim' },
                    {
                      title: '状态',
                      render: (_, record) => renderReadonlyTag(record)
                    },
                    {
                      title: '操作',
                      render: (_, record) => (
                        <Space>
                          <Button type="link" onClick={() => openEditModal('embedding', record)}>
                            编辑
                          </Button>
                          <Popconfirm
                            title="确认删除这个 Embedding 配置？"
                            onConfirm={() => handleDelete('embedding', record.embedding_profile_id)}
                            disabled={!!record.readonly}
                          >
                            <Button type="link" danger disabled={!!record.readonly}>
                              删除
                            </Button>
                          </Popconfirm>
                        </Space>
                      )
                    }
                  ]}
                />
              )
            },
            {
              key: 'prompt',
              label: `Prompt 配置 (${promptProfiles.length})`,
              children: (
                <Table
                  rowKey="prompt_profile_id"
                  dataSource={promptProfiles}
                  pagination={false}
                  columns={[
                    { title: '名称', dataIndex: 'name' },
                    { title: '类型', dataIndex: 'profile_type' },
                    { title: '目标族', dataIndex: 'target_family' },
                    {
                      title: 'Keys',
                      render: (_, record) => record.target_keys?.length || 0
                    },
                    {
                      title: '变量数',
                      render: (_, record) => record.variables?.length || 0
                    },
                    {
                      title: '状态',
                      render: (_, record) => renderReadonlyTag(record)
                    },
                    {
                      title: '操作',
                      render: (_, record) => (
                        <Space>
                          <Button type="link" onClick={() => openEditModal('prompt', record)}>
                            编辑
                          </Button>
                          <Button type="link" onClick={() => openPromptTestModal(record)}>
                            试跑
                          </Button>
                          <Popconfirm
                            title="确认删除这个 Prompt 配置？"
                            onConfirm={() => handleDelete('prompt', record.prompt_profile_id)}
                            disabled={!!record.readonly}
                          >
                            <Button type="link" danger disabled={!!record.readonly}>
                              删除
                            </Button>
                          </Popconfirm>
                        </Space>
                      )
                    }
                  ]}
                  expandable={{
                    expandedRowRender: record => (
                      <Space direction="vertical" style={{ width: '100%' }} size={8}>
                        <Paragraph style={{ marginBottom: 0 }}>
                          {record.description || '暂无描述'}
                        </Paragraph>
                        {record.profile_type === 'single_template'
                          ? (
                            <div
                              style={{
                                border: '1px solid #e5e7eb',
                                borderRadius: 12,
                                background: '#fbfcfe',
                                padding: 12,
                                whiteSpace: 'pre-wrap'
                              }}
                            >
                              {record.template || ''}
                            </div>
                            )
                          : <JsonViewerBlock data={record.template_map} emptyText="暂无模板映射" />}
                        <JsonViewerBlock data={record.variables} emptyText="未识别到变量" maxHeight={220} />
                      </Space>
                    )
                  }}
                />
              )
            }
          ]}
        />
      </Card>

      <Modal
        open={modalState.open}
        onCancel={() => setModalState(prev => ({ ...prev, open: false, record: null }))}
        onOk={handleSubmitModal}
        confirmLoading={savingModal}
        destroyOnClose
        width={760}
        title={`${modalState.mode === 'create' ? '新建' : '编辑'}${
          modalState.kind === 'llm' ? 'LLM' : modalState.kind === 'embedding' ? 'Embedding' : 'Prompt'
        }配置`}
      >
        <Form form={modalForm} layout="vertical">
          {modalState.mode === 'create' ? (
            <Form.Item
              label="配置 ID"
              name={
                modalState.kind === 'llm'
                  ? 'llm_profile_id'
                  : modalState.kind === 'embedding'
                    ? 'embedding_profile_id'
                    : 'prompt_profile_id'
              }
            >
              <Input placeholder="可选，不填则后端根据名称生成" />
            </Form.Item>
          ) : null}

          <Form.Item label="名称" name="name" rules={[{ required: true, message: '请输入名称' }]}>
            <Input />
          </Form.Item>
          <Form.Item label="描述" name="description">
            <TextArea rows={3} />
          </Form.Item>

          {modalState.kind === 'llm' ? (
            <>
              <Form.Item label="Provider" name="provider" initialValue="openai">
                <Input />
              </Form.Item>
              <Form.Item label="模型名称" name="model_name" rules={[{ required: true, message: '请输入模型名称' }]}>
                <Input />
              </Form.Item>
              <Form.Item label="Base URL" name="base_url" rules={[{ required: true, message: '请输入 Base URL' }]}>
                <Input />
              </Form.Item>
              <Form.Item label="Max Tokens" name="max_tokens" initialValue={2000}>
                <InputNumber min={1} style={{ width: '100%' }} />
              </Form.Item>
              <Form.Item label="Temperature" name="temperature" initialValue={0.7}>
                <InputNumber min={0} max={2} step={0.1} style={{ width: '100%' }} />
              </Form.Item>
            </>
          ) : null}

          {modalState.kind === 'embedding' ? (
            <>
              <Form.Item label="Provider" name="provider" initialValue="openai-compatible">
                <Input />
              </Form.Item>
              <Form.Item label="模型名称" name="model_name" rules={[{ required: true, message: '请输入模型名称' }]}>
                <Input />
              </Form.Item>
              <Form.Item label="Base URL" name="base_url" rules={[{ required: true, message: '请输入 Base URL' }]}>
                <Input />
              </Form.Item>
              <Form.Item label="向量维度" name="embedding_dim" initialValue={1024}>
                <InputNumber min={1} style={{ width: '100%' }} />
              </Form.Item>
            </>
          ) : null}

          {modalState.kind === 'prompt' ? (
            <>
              <Form.Item label="Prompt 类型" name="profile_type" rules={[{ required: true, message: '请选择 Prompt 类型' }]}>
                <Select
                  options={[
                    { label: '单模板', value: 'single_template' },
                    { label: 'Bundle', value: 'bundle' }
                  ]}
                />
              </Form.Item>
              <Form.Item label="目标族" name="target_family" rules={[{ required: true, message: '请选择目标族' }]}>
                <Select
                  options={[
                    { label: '问题生成', value: 'experiment_question_generation' },
                    { label: '评分评估', value: 'experiment_scoring_evaluation' },
                    { label: '选择评估', value: 'experiment_selection_evaluation' },
                    { label: 'HyperRAG 构建', value: 'hyperrag_insert' },
                    { label: 'HyperRAG 查询', value: 'hyperrag_query' },
                    { label: 'LLM 对话 System Prompt', value: 'chat_llm_system' }
                  ]}
                />
              </Form.Item>
              <Form.Item shouldUpdate noStyle>
                {() => {
                  const profileType = modalForm.getFieldValue('profile_type')
                  return profileType === 'single_template' ? (
                    <>
                      <Form.Item label="模板内容" name="template" rules={[{ required: true, message: '请输入模板内容' }]}>
                        <TextArea rows={14} />
                      </Form.Item>
                      <Form.Item label="目标 Key" name="prompt_target_key">
                        <Input placeholder="例如 05_question_generation" />
                      </Form.Item>
                    </>
                  ) : (
                    <Form.Item
                      label="Template Map JSON"
                      name="template_map_text"
                      rules={[{ required: true, message: '请输入 Template Map JSON' }]}
                    >
                      <TextArea rows={14} />
                    </Form.Item>
                  )
                }}
              </Form.Item>
            </>
          ) : null}
        </Form>
      </Modal>

      <Modal
        open={promptTestState.open}
        onCancel={closePromptTestModal}
        onOk={handleTestPrompt}
        okText="开始试跑"
        confirmLoading={testingPrompt}
        width={860}
        destroyOnClose
        title={`Prompt 试跑${promptTestState.record ? ` · ${promptTestState.record.name}` : ''}`}
      >
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          <Alert
            showIcon
            type="info"
            message="这里调用的是后端 Prompt 测试接口，不会触发真实实验运行。"
          />
          <Form form={promptTestForm} layout="vertical">
            {promptTestState.record?.profile_type === 'bundle' ? (
              <Form.Item label="Prompt Key" name="prompt_key">
                <Select
                  allowClear
                  options={(promptTestState.record?.target_keys || []).map(item => ({
                    label: item,
                    value: item
                  }))}
                  placeholder="可选，指定 bundle 内某个 key"
                />
              </Form.Item>
            ) : null}
            <Form.Item
              label="变量 JSON"
              name="variables_text"
              rules={[{ required: true, message: '请输入变量 JSON' }]}
            >
              <TextArea rows={10} placeholder={'{\n  "context": "示例上下文"\n}'} />
            </Form.Item>
          </Form>
          <Card size="small" title="试跑结果">
            <JsonViewerBlock data={promptTestState.result} emptyText="尚未执行试跑" maxHeight={320} />
          </Card>
        </Space>
      </Modal>
    </Space>
  )
}

export default ConfigCenterPage
