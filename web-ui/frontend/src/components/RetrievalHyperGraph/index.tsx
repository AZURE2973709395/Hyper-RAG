import React, { useMemo } from 'react'
import { Graphin } from '@antv/graphin'
import { useTranslation } from 'react-i18next'

const colors = [
  '#F6BD16',
  '#00C9C9',
  '#F08F56',
  '#D580FF',
  '#FF3D00',
  '#16f69c',
  '#004ac9',
  '#f056d1',
  '#a680ff',
  '#c8ff00'
]

//  colors 加深
const entityTypeColors = {
  PERSON: '#00C9C9',
  CONCEPT: '#a68fff',
  ORGANIZATION: '#F08F56',
  LOCATION: '#16f69c',
  EVENT: '#004ac9',
  PRODUCT: '#f056d1'
}

const MAX_GRAPH_EDGES = 16
const GRAPH_VIEWBOX_WIDTH = 960
const GRAPH_VIEWBOX_HEIGHT = 640

function shortenLabel(value, maxLength = 18) {
  const text = String(value || '')
  if (text.length <= maxLength) {
    return text
  }
  return `${text.slice(0, maxLength - 1)}…`
}

function normalizeEdgeMembers(edge) {
  if (Array.isArray(edge?.entity_set)) {
    return edge.entity_set.map(value => String(value)).filter(Boolean)
  }
  if (Array.isArray(edge?.id_set)) {
    return edge.id_set.map(value => String(value)).filter(Boolean)
  }
  if (typeof edge?.entity_set === 'string') {
    return edge.entity_set
      .split('|#|')
      .map(value => String(value))
      .filter(Boolean)
  }
  if (typeof edge?.id_set === 'string') {
    return edge.id_set
      .split('|#|')
      .map(value => String(value))
      .filter(Boolean)
  }
  return []
}

const RetrievalHyperGraph = ({
  entities = [],
  hyperedges = [],
  height = '300px',
  width = '100%',
  showTooltip = true,
  containerStyle = {},
  graphId = 'retrieval-hypergraph',
  mode = 'hyper' // 新增mode参数，默认为hyper模式
}) => {
  const { t } = useTranslation()
  const edgesName = mode === 'hyper' ? t('retrieval.hyperedge_count') : t('retrieval.edge_count')
  // 转换数据格式为HyperGraph组件需要的格式
  const convertedData = useMemo(() => {
    // 如果没有数据，返回空
    if (!entities.length && !hyperedges.length) {
      return null
    }

    const vertices = {}
    const edges = {}
    const graphEdges = mode === 'graph' ? hyperedges.slice(0, MAX_GRAPH_EDGES) : hyperedges
    const graphEntityNames =
      mode === 'graph'
        ? new Set(
            graphEdges.flatMap(edge => {
              if (Array.isArray(edge.entity_set)) {
                return edge.entity_set.map(value => String(value))
              }
              if (Array.isArray(edge.id_set)) {
                return edge.id_set.map(value => String(value))
              }
              if (typeof edge.entity_set === 'string') {
                return edge.entity_set.split('|#|').map(value => String(value))
              }
              if (typeof edge.id_set === 'string') {
                return edge.id_set.split('|#|').map(value => String(value))
              }
              return []
            })
          )
        : null

    // 处理实体数据
    entities.forEach(entity => {
      const entityName = String(entity.entity_name || entity.name || `Entity_${Math.random()}`)
      if (graphEntityNames && graphEntityNames.size > 0 && !graphEntityNames.has(entityName)) {
        return
      }
      vertices[entityName] = {
        ...entity,
        entity_type: String(entity.entity_type || t('retrieval.unknown')),
        description: String(entity.description || ''),
        label: String(entity.entity_name || entity.name || '')
      }
    })

    // 处理超边数据
    graphEdges.forEach((edge, index) => {
      // 构建超边的键名，使用|#|分隔实体
      let edgeKey
      if (Array.isArray(edge.entity_set)) {
        edgeKey = edge.entity_set.map(e => String(e)).join('|#|')
      } else if (typeof edge.entity_set === 'string') {
        edgeKey = edge.entity_set
      } else if (edge.id_set) {
        // 如果没有entity_set但有id_set，使用id_set
        edgeKey = Array.isArray(edge.id_set)
          ? edge.id_set.map(e => String(e)).join('|#|')
          : String(edge.id_set)
      } else {
        edgeKey = `edge_${index}`
      }

      // 确保超边中的实体也在vertices中
      const entityNames = edgeKey.split('|#|')
      entityNames.forEach(entityName => {
        if (!vertices[entityName]) {
          vertices[entityName] = {
            entity_type: t('retrieval.unknown'),
            description: `${t('retrieval.entity_from_hyperedge')}: ${entityName}`
          }
        }
      })

      edges[edgeKey] = {
        keywords: String(edge.keywords || edge.description || ''),
        description: String(edge.description || ''),
        weight: edge.weight || 1,
        ...edge
      }
    })

    return { vertices, edges, graphEdgeCount: graphEdges.length }
  }, [entities, hyperedges, mode, t])

  const graphPreview = useMemo(() => {
    if (mode !== 'graph' || !convertedData) {
      return null
    }

    const vertexMap = convertedData.vertices || {}
    const rawEdges = Object.entries(convertedData.edges || {})
      .map(([edgeKey, edge], index) => {
        const members = normalizeEdgeMembers(edge)
        if (members.length < 2) {
          return null
        }
        const [source, target] = members
        return {
          id: `${edgeKey}-${index}`,
          source,
          target,
          description: String(edge.description || ''),
          keywords: String(edge.keywords || ''),
          weight: Number(edge.weight || 1),
          rank: Number(edge.rank || 0)
        }
      })
      .filter(Boolean)

    if (!rawEdges.length) {
      return {
        nodes: [],
        edges: [],
        shownEdgeCount: 0
      }
    }

    const uniqueEdges = new Map()
    rawEdges.forEach(edge => {
      const pairKey = [edge.source, edge.target].sort().join('::')
      const existing = uniqueEdges.get(pairKey)
      if (!existing || edge.weight > existing.weight) {
        uniqueEdges.set(pairKey, edge)
      }
    })

    const edges = Array.from(uniqueEdges.values()).slice(0, MAX_GRAPH_EDGES)
    const degrees = {}
    edges.forEach(edge => {
      degrees[edge.source] = (degrees[edge.source] || 0) + 1
      degrees[edge.target] = (degrees[edge.target] || 0) + 1
    })

    const nodeNames = Array.from(
      new Set(edges.flatMap(edge => [edge.source, edge.target]).filter(Boolean))
    )
    const sortedNodeNames = nodeNames.sort((left, right) => {
      const degreeGap = (degrees[right] || 0) - (degrees[left] || 0)
      if (degreeGap !== 0) {
        return degreeGap
      }
      return left.localeCompare(right)
    })

    const innerCount =
      sortedNodeNames.length <= 2 ? sortedNodeNames.length : Math.min(3, Math.max(1, Math.ceil(sortedNodeNames.length / 5)))
    const innerNodes = sortedNodeNames.slice(0, innerCount)
    const outerNodes = sortedNodeNames.slice(innerCount)
    const positions = {}
    const centerX = GRAPH_VIEWBOX_WIDTH / 2
    const centerY = GRAPH_VIEWBOX_HEIGHT / 2

    if (innerNodes.length === 1) {
      positions[innerNodes[0]] = { x: centerX, y: centerY }
    } else {
      const innerRadius = 95
      innerNodes.forEach((name, index) => {
        const angle = (-Math.PI / 2) + (index * Math.PI * 2) / innerNodes.length
        positions[name] = {
          x: centerX + innerRadius * Math.cos(angle),
          y: centerY + innerRadius * Math.sin(angle)
        }
      })
    }

    const outerRadius = Math.min(GRAPH_VIEWBOX_WIDTH, GRAPH_VIEWBOX_HEIGHT) * 0.34
    outerNodes.forEach((name, index) => {
      const angle = (-Math.PI / 2) + (index * Math.PI * 2) / Math.max(outerNodes.length, 1)
      positions[name] = {
        x: centerX + outerRadius * Math.cos(angle),
        y: centerY + outerRadius * Math.sin(angle)
      }
    })

    const maxWeight = Math.max(...edges.map(edge => edge.weight || 1), 1)
    const nodes = sortedNodeNames.map(name => {
      const entity = vertexMap[name] || {}
      return {
        id: name,
        label: shortenLabel(name, 20),
        fullLabel: name,
        entityType: String(entity.entity_type || t('retrieval.unknown')),
        description: String(entity.description || ''),
        degree: degrees[name] || 0,
        x: positions[name]?.x || centerX,
        y: positions[name]?.y || centerY,
        size: 18 + Math.min((degrees[name] || 0) * 4, 18),
        fill: entityTypeColors[String(entity.entity_type || '')] || '#8566CC'
      }
    })

    return {
      shownEdgeCount: edges.length,
      edges: edges.map(edge => ({
        ...edge,
        strokeWidth: 1.5 + ((edge.weight || 1) / maxWeight) * 4
      })),
      nodes
    }
  }, [convertedData, mode, t])

  const options = useMemo(() => {
    const hyperData = {
      nodes: [],
      edges: []
    }
    const plugins = []

    if (convertedData) {
      // 添加顶点
      for (const key in convertedData.vertices) {
        hyperData.nodes.push({
          ...convertedData.vertices[key],
          id: key,
          label: String(key) // 确保label是字符串
        })
      }

      if (mode === 'graph') {
        // graph模式：设置标准边格式，不使用plugins
        const edgeKeys = Object.keys(convertedData.edges)
        for (let i = 0; i < edgeKeys.length; i++) {
          const key = edgeKeys[i]
          const nodes = key.split('|#|')

          // 为每对节点创建边
          for (let j = 0; j < nodes.length; j++) {
            for (let k = j + 1; k < nodes.length; k++) {
              hyperData.edges.push({
                id: `${key}-${j}-${k}-${i}`,
                source: nodes[j],
                target: nodes[k],
                ...convertedData.edges[key]
              })
            }
          }
        }
      } else {
        // hyper模式：使用原有的bubble-sets插件
        // 创建样式函数
        const createStyle = baseColor => ({
          fill: baseColor,
          stroke: baseColor,
          labelFill: '#fff',
          labelPadding: 2,
          labelBackgroundFill: baseColor,
          labelBackgroundRadius: 5,
          labelPlacement: 'center',
          labelAutoRotate: false,
          // bubblesets配置
          maxRoutingIterations: 100,
          maxMarchingIterations: 20,
          pixelGroup: 4,
          edgeR0: 10,
          edgeR1: 60,
          nodeR0: 15,
          nodeR1: 50,
          morphBuffer: 10,
          threshold: 4,
          memberInfluenceFactor: 1,
          edgeInfluenceFactor: 4,
          nonMemberInfluenceFactor: -0.8,
          virtualEdges: true
        })

        // 添加超边
        const edgeKeys = Object.keys(convertedData.edges)
        for (let i = 0; i < edgeKeys.length; i++) {
          const key = edgeKeys[i]
          const edge = convertedData.edges[key]
          const nodes = key.split('|#|')

          plugins.push({
            key: `bubble-sets-${key}`,
            type: 'bubble-sets',
            members: nodes,
            // labelText: String(edge.keywords || ''), // 确保labelText是字符串
            ...createStyle(colors[i % colors.length])
          })
        }
      }

      // 添加tooltip插件
      if (showTooltip) {
        plugins.push({
          type: 'tooltip',
          getContent: (e, items) => {
            let result = ''
            items.forEach(item => {
              result += `<h4>${String(item.id)}</h4>`
              if (item.entity_type) {
                result += `<p><strong>${t('retrieval.entity_type')}:</strong> ${String(
                  item.entity_type
                )}</p>`
              }
              if (item.description) {
                const desc = String(item.description)
                result += `<p><strong>${t('retrieval.description')}:</strong> ${desc
                  .split('<SEP>')
                  .slice(0, 2)
                  .join('; ')}</p>`
              }
            })
            return result
          }
        })
      }
    }

    return {
      autoResize: true,
      data: hyperData,
      node: {
        palette: { field: 'cluster' },
        style: {
          size: mode === 'graph' ? 20 : 25,
          labelText: d => d.id,
          fill: d => {
            // 根据entity_type设置不同颜色
            if (d.entity_type) {
              return entityTypeColors[d.entity_type] || '#8566CC'
            }
            // 默认颜色
            return '#8566CC'
          }
        }
      },
      edge: {
        style: {
          stroke: '#a68fff', // 边的颜色
          lineWidth: 3
        }
      },
      animate: false,
      behaviors: ['zoom-canvas', 'drag-canvas', 'drag-element'],
      autoFit: { type: 'view' as const },
      layout: {
        type: 'force-atlas2',
        // clustering: true,
        preventOverlap: true,
        // nodeClusterBy: 'entity_type',
        kr: mode === 'graph' ? 5 : 80,
        gravity: 20,
        linkDistance: 10
      },
      plugins: mode === 'graph' ? (showTooltip ? plugins : []) : plugins
    }
  }, [convertedData, showTooltip, mode, t])

  // 如果没有数据，不显示组件
  if (!convertedData || (!entities.length && !hyperedges.length)) {
    return null
  }

  if (mode === 'graph') {
    return (
      <div style={{ height, width, ...containerStyle }}>
        <div
          style={{
            marginBottom: '8px',
            fontSize: '14px',
            color: '#666',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center'
          }}
        >
          <span>
            {t('retrieval.title')} - {mode}
          </span>
          <span style={{ fontSize: '12px' }}>
            {edgesName}: {hyperedges.length}
            {hyperedges.length > (graphPreview?.shownEdgeCount || 0)
              ? ` (显示前 ${graphPreview?.shownEdgeCount || 0} 条)`
              : ''}
          </span>
        </div>
        <div
          style={{
            width: '100%',
            height: 'calc(100% - 30px)',
            border: '1px solid #e0e0e0',
            borderRadius: '6px',
            background:
              'radial-gradient(circle at top, rgba(166, 143, 255, 0.16), rgba(255, 255, 255, 0.96) 55%)',
            overflow: 'hidden'
          }}
        >
          <svg
            viewBox={`0 0 ${GRAPH_VIEWBOX_WIDTH} ${GRAPH_VIEWBOX_HEIGHT}`}
            width="100%"
            height="100%"
            preserveAspectRatio="xMidYMid meet"
          >
            <g opacity="0.18">
              <circle
                cx={GRAPH_VIEWBOX_WIDTH / 2}
                cy={GRAPH_VIEWBOX_HEIGHT / 2}
                r={110}
                fill="none"
                stroke="#b79cff"
                strokeDasharray="8 8"
              />
              <circle
                cx={GRAPH_VIEWBOX_WIDTH / 2}
                cy={GRAPH_VIEWBOX_HEIGHT / 2}
                r={Math.min(GRAPH_VIEWBOX_WIDTH, GRAPH_VIEWBOX_HEIGHT) * 0.34}
                fill="none"
                stroke="#d4c4ff"
                strokeDasharray="8 8"
              />
            </g>

            {graphPreview?.edges.map(edge => {
              const source = graphPreview.nodes.find(node => node.id === edge.source)
              const target = graphPreview.nodes.find(node => node.id === edge.target)
              if (!source || !target) {
                return null
              }
              return (
                <g key={edge.id}>
                  <title>{`${edge.source} -> ${edge.target}${edge.description ? `\n${edge.description}` : ''}`}</title>
                  <line
                    x1={source.x}
                    y1={source.y}
                    x2={target.x}
                    y2={target.y}
                    stroke="#8d6bff"
                    strokeOpacity="0.52"
                    strokeWidth={edge.strokeWidth}
                    strokeLinecap="round"
                  />
                </g>
              )
            })}

            {graphPreview?.nodes.map(node => (
              <g key={node.id} transform={`translate(${node.x}, ${node.y})`}>
                <title>{`${node.fullLabel}${node.description ? `\n${node.description}` : ''}`}</title>
                <circle
                  r={node.size}
                  fill={node.fill}
                  fillOpacity="0.92"
                  stroke="#ffffff"
                  strokeWidth="3"
                />
                <text
                  y={node.size + 22}
                  textAnchor="middle"
                  fontSize="18"
                  fill="#2f215f"
                  fontWeight="600"
                >
                  {node.label}
                </text>
                <text
                  y={node.size + 42}
                  textAnchor="middle"
                  fontSize="13"
                  fill="#7c6aa8"
                >
                  {`${node.entityType} · ${node.degree}`}
                </text>
              </g>
            ))}
          </svg>
        </div>
      </div>
    )
  }

  return (
    <div style={{ height, width, ...containerStyle }}>
      <div
        style={{
          marginBottom: '8px',
          fontSize: '14px',
          color: '#666',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center'
        }}
      >
        <span>
          {t('retrieval.title')} - {mode}
        </span>
        <span style={{ fontSize: '12px' }}>
          {edgesName}: {hyperedges.length}
          {mode === 'graph' && hyperedges.length > (convertedData?.graphEdgeCount || 0)
            ? ` (显示前 ${convertedData?.graphEdgeCount || 0} 条)`
            : ''}
        </span>
      </div>
      <Graphin
        options={options}
        id={graphId}
        style={{
          width: '100%',
          height: 'calc(100% - 30px)',
          border: '1px solid #e0e0e0',
          borderRadius: '6px'
        }}
      />
    </div>
  )
}

export default RetrievalHyperGraph
