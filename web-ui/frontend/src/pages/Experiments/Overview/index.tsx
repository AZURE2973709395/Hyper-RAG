import React, { useEffect, useState } from 'react'
import { Alert, Button, Card, Col, Empty, Row, Space, Spin, Statistic, Table, Tag, Typography, message } from 'antd'
import { useNavigate } from 'react-router-dom'
import { experimentApi, ExperimentOverview } from '../api'
import { formatDuration } from '../insights'
import { renderStatusTag } from '../status'

const { Title, Text } = Typography

const OverviewPage: React.FC = () => {
  const navigate = useNavigate()
  const [loading, setLoading] = useState(true)
  const [overview, setOverview] = useState<ExperimentOverview | null>(null)

  const loadOverview = async () => {
    setLoading(true)
    try {
      const data = await experimentApi.getOverview()
      setOverview(data)
    } catch (error: any) {
      message.error(`加载实验总览失败: ${error.message}`)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadOverview()
  }, [])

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
        <Row justify="space-between" align="middle">
          <Col>
            <Title level={3} style={{ marginBottom: 4 }}>
              实验总览
            </Title>
            <Text type="secondary">轻量级实验持续观测平台的运行入口与全局视图。</Text>
          </Col>
          <Col>
            <Space>
              <Button onClick={() => navigate('/Experiments/datasets')}>导入数据集</Button>
              <Button onClick={() => navigate('/Experiments/config-center')}>配置中心</Button>
              <Button type="primary" onClick={() => navigate('/Experiments/runs')}>
                新建运行
              </Button>
            </Space>
          </Col>
        </Row>
      </Card>

      <Row gutter={[16, 16]}>
        <Col xs={24} sm={12} lg={8} xl={4}>
          <Card>
            <Statistic title="数据集总数" value={overview?.dataset_count || 0} />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={8} xl={4}>
          <Card>
            <Statistic title="运行总数" value={overview?.run_count || 0} />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={8} xl={4}>
          <Card>
            <Statistic title="成功运行数" value={overview?.success_run_count || 0} />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={8} xl={4}>
          <Card>
            <Statistic title="失败运行数" value={overview?.failed_run_count || 0} />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={8} xl={4}>
          <Card>
            <Statistic title="待处理运行数" value={overview?.waiting_run_count || 0} />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={8} xl={4}>
          <Card>
            <Statistic title="已评估运行数" value={overview?.evaluated_run_count || 0} />
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]}>
        <Col xs={24} xl={15}>
          <Card title="最近运行" extra={<Button type="link" onClick={() => navigate('/Experiments/runs')}>查看全部</Button>}>
            {overview?.recent_runs?.length ? (
              <Table
                rowKey="run_id"
                pagination={false}
                dataSource={overview.recent_runs}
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
                    title: '状态',
                    dataIndex: 'status',
                    render: value => renderStatusTag(value)
                  },
                  {
                    title: '当前阶段',
                    dataIndex: 'current_stage_name'
                  },
                  {
                    title: '操作',
                    render: (_, record) => (
                      <Button type="link" onClick={() => navigate(`/Experiments/runs/${record.run_id}`)}>
                        查看详情
                      </Button>
                    )
                  }
                ]}
              />
            ) : (
              <Empty description="暂无运行记录" />
            )}
          </Card>
        </Col>
        <Col xs={24} xl={9}>
          <Space direction="vertical" size={16} style={{ width: '100%' }}>
            <Card title="最近评估结果">
              {overview?.dominant_best_mode ? (
                <Alert
                  style={{ marginBottom: 16 }}
                  type="success"
                  showIcon
                  message={`当前主导最佳模式：${overview.dominant_best_mode}`}
                  description={
                    overview.best_mode_distribution && Object.keys(overview.best_mode_distribution).length ? (
                      <Space wrap>
                        {Object.entries(overview.best_mode_distribution).map(([mode, count]) => (
                          <Tag key={mode} color={mode === overview.dominant_best_mode ? 'gold' : 'blue'}>
                            {`${mode}: ${count}`}
                          </Tag>
                        ))}
                      </Space>
                    ) : null
                  }
                />
              ) : null}
              {overview?.recent_results?.length ? (
                <Table
                  rowKey="run_id"
                  size="small"
                  pagination={false}
                  dataSource={overview.recent_results}
                  columns={[
                    {
                      title: '运行',
                      dataIndex: 'name'
                    },
                    {
                      title: '最佳模式',
                      dataIndex: 'best_mode_by_scoring',
                      render: value => value || '-'
                    },
                    {
                      title: '问题数',
                      dataIndex: 'question_count',
                      render: value => value || 0
                    },
                    {
                      title: '耗时',
                      dataIndex: 'total_duration_ms',
                      render: value => formatDuration(value)
                    },
                    {
                      title: '操作',
                      render: (_, record) => (
                        <Button type="link" onClick={() => navigate(`/Experiments/compare?runId=${record.run_id}`)}>
                          查看对比
                        </Button>
                      )
                    }
                  ]}
                />
              ) : (
                <Empty description="暂无评估完成的运行" />
              )}
            </Card>
            <Card title="最近失败 / 待处理">
              {overview?.recent_failures?.length ? (
                <Space direction="vertical" style={{ width: '100%' }}>
                  {overview.recent_failures.map(item => (
                    <Alert
                      key={item.run_id}
                      type="warning"
                      showIcon
                      message={item.name}
                      description={`阶段: ${item.current_stage_name || '未知'} / 状态: ${item.status}`}
                    />
                  ))}
                </Space>
              ) : (
                <Empty description="暂无失败记录" />
              )}
            </Card>
          </Space>
        </Col>
      </Row>
    </Space>
  )
}

export default OverviewPage
