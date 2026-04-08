import NotFoundPage from '@/404'
import App from '@/App'
import ErrorPage from '@/ErrorPage'
import {
  SmileFilled,
  FileAddOutlined,
  QuestionCircleOutlined,
  DeploymentUnitOutlined,
  DatabaseOutlined,
  SettingOutlined,
  ApiOutlined,
  ExperimentOutlined,
  DashboardOutlined,
  FolderOpenOutlined,
  BarsOutlined,
  BarChartOutlined
} from '@ant-design/icons'
import React, { Suspense, lazy } from 'react'
import { Navigate, Outlet } from 'react-router-dom'

const Home = lazy(() => import('@/pages/Home'))
const Files = lazy(() => import('@/pages/Hyper/Files'))
const Graph = lazy(() => import('@/pages/Hyper/Graph'))
const HyperDB = lazy(() => import('@/pages/Hyper/DB'))
const Setting = lazy(() => import('@/pages/Setting'))
const APIPage = lazy(() => import('@/pages/API'))
const ExperimentOverview = lazy(() => import('@/pages/Experiments/Overview'))
const ExperimentDatasets = lazy(() => import('@/pages/Experiments/Datasets'))
const ExperimentRuns = lazy(() => import('@/pages/Experiments/Runs'))
const ExperimentRunDetail = lazy(() => import('@/pages/Experiments/RunDetail'))
const ExperimentCompare = lazy(() => import('@/pages/Experiments/Compare'))
const ExperimentConfigCenter = lazy(() => import('@/pages/Experiments/ConfigCenter'))

const withSuspense = (node) => (
  <Suspense fallback={<div style={{ padding: 24, textAlign: 'center', color: '#6b7280' }}>Loading...</div>}>
    {node}
  </Suspense>
)

export const routers = [
  {
    path: '/',
    element: <Navigate replace to="/Hyper/chat" />
  },
  {
    path: '/',
    element: <App />,
    errorElement: <ErrorPage />,
    icon: <SmileFilled />,
    children: [
      {
        path: '/Hyper/chat',
        name: '检索问答',
        icon: <QuestionCircleOutlined />,
        // permissionObj: true,
        element: withSuspense(<Home />)
      },
      {
        path: '/Hyper/show',
        name: '超图展示',
        icon: <DeploymentUnitOutlined />,
        // permissionObj: true,
        element: withSuspense(<Graph />)
      },
      {
        path: '/Hyper/DB',
        name: 'HypergraphDB',
        icon: <DatabaseOutlined />,
        // permissionObj: true,
        element: withSuspense(<HyperDB />)
      },
      {
        path: '/Hyper/files',
        name: '文档解析',
        icon: <FileAddOutlined />,
        element: withSuspense(<Files />),
      },
      {
        path: '/API',
        name: 'API 文档',
        icon: <ApiOutlined />,
        element: withSuspense(<APIPage />),
      },
      {
        path: '/Experiments',
        name: '实验平台',
        icon: <ExperimentOutlined />,
        element: <Outlet />,
        children: [
          {
            index: true,
            hideInMenu: true,
            element: <Navigate replace to="/Experiments/overview" />
          },
          {
            path: '/Experiments/overview',
            name: '实验总览',
            icon: <DashboardOutlined />,
            element: withSuspense(<ExperimentOverview />)
          },
          {
            path: '/Experiments/datasets',
            name: '数据集管理',
            icon: <FolderOpenOutlined />,
            element: withSuspense(<ExperimentDatasets />)
          },
          {
            path: '/Experiments/runs',
            name: '运行列表',
            icon: <BarsOutlined />,
            element: withSuspense(<ExperimentRuns />)
          },
          {
            path: '/Experiments/compare',
            name: '结果对比',
            icon: <BarChartOutlined />,
            element: withSuspense(<ExperimentCompare />)
          },
          {
            path: '/Experiments/config-center',
            name: '配置中心',
            icon: <SettingOutlined />,
            element: withSuspense(<ExperimentConfigCenter />)
          },
          {
            path: '/Experiments/runs/:runId',
            name: '运行详情',
            hideInMenu: true,
            element: withSuspense(<ExperimentRunDetail />)
          }
        ]
      },
      {
        path: '/Setting',
        name: '系统设置',
        icon: <SettingOutlined />,
        // permissionObj: true,
        element: withSuspense(<Setting />)
      },
    ]
  },
  { path: '*', element: <NotFoundPage /> }
]
