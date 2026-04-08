import NotFoundPage from '@/404'
import App from '@/App'
import ErrorPage from '@/ErrorPage'
import Home from '@/pages/Home'
import Files from '@/pages/Hyper/Files'
import Graph from '@/pages/Hyper/Graph'
import HyperDB from '@/pages/Hyper/DB'
import Setting from '@/pages/Setting'
import APIPage from '@/pages/API'
import ExperimentOverview from '@/pages/Experiments/Overview'
import ExperimentDatasets from '@/pages/Experiments/Datasets'
import ExperimentRuns from '@/pages/Experiments/Runs'
import ExperimentRunDetail from '@/pages/Experiments/RunDetail'
import ExperimentCompare from '@/pages/Experiments/Compare'
import ExperimentConfigCenter from '@/pages/Experiments/ConfigCenter'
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
import { Navigate, Outlet } from 'react-router-dom'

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
        element: <Home />
      },
      {
        path: '/Hyper/show',
        name: '超图展示',
        icon: <DeploymentUnitOutlined />,
        // permissionObj: true,
        element: <Graph />
      },
      {
        path: '/Hyper/DB',
        name: 'HypergraphDB',
        icon: <DatabaseOutlined />,
        // permissionObj: true,
        element: <HyperDB />
      },
      {
        path: '/Hyper/files',
        name: '文档解析',
        icon: <FileAddOutlined />,
        element: <Files />,
      },
      {
        path: '/API',
        name: 'API 文档',
        icon: <ApiOutlined />,
        element: <APIPage />,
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
            element: <ExperimentOverview />
          },
          {
            path: '/Experiments/datasets',
            name: '数据集管理',
            icon: <FolderOpenOutlined />,
            element: <ExperimentDatasets />
          },
          {
            path: '/Experiments/runs',
            name: '运行列表',
            icon: <BarsOutlined />,
            element: <ExperimentRuns />
          },
          {
            path: '/Experiments/compare',
            name: '结果对比',
            icon: <BarChartOutlined />,
            element: <ExperimentCompare />
          },
          {
            path: '/Experiments/config-center',
            name: '配置中心',
            icon: <SettingOutlined />,
            element: <ExperimentConfigCenter />
          },
          {
            path: '/Experiments/runs/:runId',
            name: '运行详情',
            hideInMenu: true,
            element: <ExperimentRunDetail />
          }
        ]
      },
      {
        path: '/Setting',
        name: '系统设置',
        icon: <SettingOutlined />,
        // permissionObj: true,
        element: <Setting />
      },
    ]
  },
  { path: '*', element: <NotFoundPage /> }
]
