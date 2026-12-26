/** 把支系摘要和阅读方向转换为同一份可验证的二维渲染数据。 */
import { createFamilyLayout, positionBranchEntries } from './familyLayout.js'

// --- 支系摘要的布局代理 --- //

/** 以明确的摘要顶点参与排布，输出时恢复摘要身份及其真实关系证据。 */
export function createGraphPresentation(graph, { direction = 'vertical', narrow = false } = {}) {
  if (!['vertical', 'horizontal'].includes(direction)) throw new Error('不支持的家谱阅读方向：' + direction)
  const summaries = new Map(graph.nodes.filter(node => node.type === 'branchSummary').map(node => [node.id, node]))
  const proxyRelations = new Map()
  const centerId = graph.view_context?.center_person_id || graph.center_person_id
  const centerSummary = [...summaries.values()].find(node => node.personIds.includes(centerId))
  const normalized = normalizeSummaryFamilies(graph, summaries)
  const nodes = normalized.nodes.map(node => node.type === 'branchSummary' ? { id: node.id, type: 'person', name: node.title, gender: 'U' } : node)
  const usedIds = new Set(graph.nodes.map(node => node.id))
  const edges = []
  // 同一对支系可同时存在联姻、亲子事实。取已知代际作为两条平行通道的方向，
  // 避免为联姻绕到上代的背面；还原时每条线仍持有各自的原始关系和证据。
  const generationLinks = new Map(normalized.edges.filter(edge => edge.metadata?.branchLink && edge.relation === 'parent')
    .map(edge => [JSON.stringify([edge.source, edge.target].sort()), edge]))
  for (const edge of normalized.edges) {
    if (!edge.metadata?.branchLink) { edges.push(edge); continue }
    let familyId = 'presentation:branch-link:' + edge.id
    while (usedIds.has(familyId)) familyId += ':proxy'
    usedIds.add(familyId)
    proxyRelations.set(familyId, edge)
    // 每类摘要事实独占一个布局代理家庭，避免同一端点的婚姻与共同育儿相互覆盖。
    const axis = edge.relation === 'parent' ? edge : generationLinks.get(JSON.stringify([edge.source, edge.target].sort()))
    nodes.push({ id: familyId, type: 'familyUnit', family_type: axis ? 'single_parent' : edge.relation === 'spouse' ? 'marriage' : 'unknown_parent' })
    edges.push({ id: familyId + ':source', source: axis?.source || edge.source, target: familyId, relation: 'partner', metadata: edge.metadata })
    edges.push(axis
      ? { id: familyId + ':target', source: familyId, target: axis.target, relation: edge.metadata.relationKind || edge.relation, style: edge.style, metadata: edge.metadata }
      : { id: familyId + ':target', source: edge.target, target: familyId, relation: 'partner', metadata: edge.metadata })
  }
  const prepared = {
    ...graph,
    center_person_id: centerSummary?.id || centerId,
    view_context: { ...graph.view_context, center_person_id: centerSummary?.id || centerId },
    nodes, edges
  }
  const layout = createFamilyLayout(prepared, { direction })
  layout.nodes = layout.nodes.map(node => {
    const summary = summaries.get(node.id)
    if (!summary) {
      if (!graph.paternal_context?.core_person_ids.includes(node.id)) return node
      return { ...node, isPaternalCore: true, style: { ...node.style, stroke: '#2d6a54', lineWidth: 2 } }
    }
    const title = summary.title.replace(/ · (家庭支系|独立档案)$/u, '')
    const characters = Array.from(title)
    return {
      ...node, nodeType: 'branchSummary', raw: summary,
      label: (characters.length > 10 ? characters.slice(0, 9).join('') + '…' : title) + '\n' + summary.personCount + ' 位 · 点击展开',
      style: { ...node.style, fill: '#f3f8f4', stroke: node.isCenter ? '#2d6a54' : '#90afa3', radius: 8 },
      labelCfg: { style: { fill: '#234b42', fontSize: 14, fontWeight: 600, lineHeight: 19 } }
    }
  })
  layout.edges = layout.edges.map(edge => {
    const original = proxyRelations.get(edge.familyId)
    if (!original) return edge
    return {
      ...edge, relation: 'branchLink', originalRelation: original.relation, raw: original,
      metadata: original.metadata,
      style: { ...edge.style, stroke: original.relation === 'spouse' ? '#b4824a' : '#79968d', ...(original.relation === 'family' ? { lineDash: [3, 4] } : {}) }
    }
  })
  if (narrow && direction === 'vertical' && graph.view_mode !== 'overview') return narrowLayout(layout)
  const oriented = orientLayout(layout, direction)
  return summaries.size && !nodes.some(node => node.type === 'person' && !summaries.has(node.id))
    ? arrangeSummaryMap(oriented)
    : oriented
}

/** 对含摘要端点的家庭逐条保留真实成员事实，避免摘要被误当作同一个父母和子女。 */
function normalizeSummaryFamilies(graph, summaries) {
  if (!summaries.size) return graph
  const families = new Map(graph.nodes.filter(node => node.type === 'familyUnit').map(node => [node.id, { node, partners: [], children: [] }]))
  for (const edge of graph.edges) {
    if (families.has(edge.target)) families.get(edge.target).partners.push({ edge, visibleId: edge.source, personId: edge.metadata?.overview?.originalSource || edge.source, collapsed: summaries.has(edge.source) })
    if (families.has(edge.source)) families.get(edge.source).children.push({ edge, visibleId: edge.target, personId: edge.metadata?.overview?.originalTarget || edge.target, collapsed: summaries.has(edge.target) })
  }
  const partial = new Set()
  const represented = new Set()
  for (const [id, family] of families) {
    const members = [...family.partners, ...family.children]
    if (!members.some(member => member.collapsed)) continue
    // 不同真实成员投影到同一个端点时必须逐条拆开，避免合并生养类型或制造自环。
    if (!family.partners.length || new Set(members.map(member => member.visibleId)).size !== members.length) {
      partial.add(id)
      continue
    }
    // 一一对应的成员沿用真实家庭的共同干线和兄弟线，避免为两位家长分别画一棵树。
    for (const parent of family.partners) {
      for (const child of family.children) {
        represented.add(JSON.stringify([parent.personId, child.personId, child.edge.metadata?.relationKind || child.edge.relation]))
      }
      if (['marriage', 'partner'].includes(family.node.family_type)) {
        for (const other of family.partners) represented.add(JSON.stringify([parent.personId, other.personId, 'spouse']))
      }
    }
  }
  const nodes = graph.nodes.filter(node => !partial.has(node.id))
  const edges = graph.edges.filter(edge => {
    if (partial.has(edge.source) || partial.has(edge.target)) return false
    const original = edge.metadata?.overview
    if (!original || families.has(edge.source) || families.has(edge.target)) return true
    const kind = edge.relation === 'spouse' ? 'spouse' : edge.metadata.relationKind
    return !represented.has(JSON.stringify([original.originalSource, original.originalTarget, kind]))
  }).map(mappedDirectFact)
  const usedEdgeIds = new Set(graph.edges.map(edge => edge.id))
  for (const id of [...partial].sort()) {
    const family = families.get(id)
    const relation = ['marriage', 'partner'].includes(family.node.family_type) ? 'spouse' : 'family'
    for (let index = 0; index < family.partners.length; index += 1) {
      const partner = family.partners[index]
      for (const other of family.partners.slice(index + 1)) {
        const fact = familyFact(family.node, partner, other, relation, usedEdgeIds)
        if (fact) edges.push(fact)
      }
      for (const child of family.children) {
        const fact = familyFact(family.node, partner, child, 'parent', usedEdgeIds)
        if (fact) edges.push(fact)
      }
    }
    if (!family.partners.length) {
      for (let index = 0; index < family.children.length; index += 1) {
        for (const other of family.children.slice(index + 1)) {
          const fact = familyFact(family.node, family.children[index], other, 'family', usedEdgeIds)
          if (fact) edges.push(fact)
        }
      }
    }
  }
  return { nodes, edges: mergeSummaryEvidence(edges) }
}

/** 合并相同摘要端点、方向和生养类型的重复表达，保留家庭成员及直接事实的全部证据。 */
function mergeSummaryEvidence(edges) {
  const results = []
  const links = new Map()
  for (const edge of edges) {
    if (!edge.metadata?.branchLink) {
      results.push(edge)
      continue
    }
    const endpoints = [edge.source, edge.target]
    if (edge.relation !== 'parent') endpoints.sort()
    const key = JSON.stringify([endpoints, edge.relation, edge.metadata.relationKind])
    const existing = links.get(key)
    if (!existing) {
      const link = { ...edge, metadata: { ...edge.metadata } }
      results.push(link)
      links.set(key, link)
      continue
    }
    const group = existing.metadata
    for (const field of ['personIds', 'parentPersonIds', 'childPersonIds', 'familyIds', 'relationshipIds']) {
      group[field] = [...new Set([...group[field], ...edge.metadata[field]])]
    }
    for (const field of ['families', 'relationships']) {
      group[field] = [...new Map([...group[field], ...edge.metadata[field]].map(item => [item.id, item])).values()]
    }
    group.facts = [...(group.facts || []), ...(edge.metadata.facts || [])]
  }
  return results
}

/** 将跨可视顶点的家庭事实独立代理；同摘要内部事实已保存在摘要证据中，不制造外部自环。 */
function familyFact(family, start, end, relation, usedIds) {
  if (start.visibleId === end.visibleId && start.collapsed) return null
  const recordedKind = end.edge.metadata?.relationKind || end.edge.relation
  const relationKind = relation === 'parent' ? ['biological', 'adoptive', 'step', 'unknown'].includes(recordedKind) ? recordedKind : 'unknown' : null
  const records = new Map()
  for (const member of [start, end]) {
    for (const record of member.edge.metadata?.overview?.relationships || [member.edge]) records.set(record.id, record)
  }
  const relationships = [...records.values()]
  const base = 'presentation:family-fact:' + JSON.stringify([family.id, start.edge.id, end.edge.id, relation])
  let id = base
  while (usedIds.has(id)) id += ':fact'
  usedIds.add(id)
  return {
    id, source: start.visibleId, target: end.visibleId, relation,
    label: relation === 'parent' ? end.edge.label || '亲子' : relation === 'spouse' ? '配偶 / 伴侣' : '共同家庭',
    style: relation === 'parent' ? end.edge.style : relation === 'spouse' ? 'spouse' : 'solid',
    metadata: {
      branchLink: true, relationKind, familyIds: [family.id], families: [family], relationships,
      relationshipIds: relationships.map(record => record.id), personIds: [start.personId, end.personId],
      parentPersonIds: relation === 'parent' ? [start.personId] : [], childPersonIds: relation === 'parent' ? [end.personId] : [],
      facts: [{ relation, relationKind, sourcePersonId: start.personId, targetPersonId: end.personId, familyId: family.id, relationshipIds: relationships.map(record => record.id) }]
    }
  }
}

/** 保留映射到摘要的直接父母或配偶事实，避免被家庭代理按同一可视端点吞并。 */
function mappedDirectFact(edge) {
  if (edge.metadata?.branchLink || !edge.metadata?.overview || !['father', 'mother', 'parent', 'spouse'].includes(edge.relation)) return edge
  const evidence = edge.metadata.overview
  const relation = edge.relation === 'spouse' ? 'spouse' : 'parent'
  return {
    ...edge, relation,
    metadata: {
      ...edge.metadata, branchLink: true,
      relationKind: relation === 'parent' ? edge.metadata.relationKind || 'unknown' : null,
      relationships: evidence.relationships, relationshipIds: evidence.relationships.map(record => record.id),
      families: evidence.families, familyIds: evidence.families.map(family => family.id),
      personIds: [evidence.originalSource, evidence.originalTarget],
      parentPersonIds: relation === 'parent' ? [evidence.originalSource] : [],
      childPersonIds: relation === 'parent' ? [evidence.originalTarget] : []
    }
  }
}

// --- 世代方向变换 --- //

/** 全收起的全景采用竖版双姓名标签，压缩空白而不挤占中间的多条独立通道。 */
function arrangeSummaryMap(layout) {
  const horizontal = layout.direction === 'horizontal'
  const axis = horizontal ? 'x' : 'y'
  const half = horizontal ? 70 : 26
  const along = horizontal ? 1 : 80 / 52
  const across = horizontal ? 1 : 92 / 140
  const stops = new Map()

  /** 标记所有端点和卡片边界，保留不同连通分量相互错开的高度。 */
  function mark(value, delta = 0) {
    stops.set(value, (stops.get(value) || 0) + delta)
  }

  for (const node of layout.nodes) {
    mark(node[axis])
    if (node.nodeType === 'branchSummary') {
      mark(node[axis] - half, 1)
      mark(node[axis] + half, -1)
    }
  }
  for (const crossing of layout.crossings) mark(crossing[axis])
  for (const cluster of layout.clusters) {
    mark(cluster[axis])
    mark(cluster[axis] + (horizontal ? cluster.width : cluster.height))
  }
  const positions = new Map()
  let active = 0
  let previous = 0
  let cursor = 0
  for (const value of [...stops.keys()].sort((a, b) => a - b)) {
    const gap = value - previous
    cursor += active ? gap * along : Math.min(gap, horizontal ? 62 : 38)
    positions.set(value, cursor)
    active += stops.get(value)
    previous = value
  }
  const point = ({ x, y }) => horizontal ? { x: positions.get(x), y } : { x: x * across, y: positions.get(y) }
  return {
    ...layout,
    nodes: layout.nodes.map(node => ({
      ...node, ...point(node),
      size: !horizontal && node.nodeType === 'branchSummary' ? [92, 80] : node.size
    })),
    crossings: layout.crossings.map(crossing => ({ ...crossing, ...point(crossing) })),
    clusters: layout.clusters.map(cluster => {
      const start = point(cluster)
      const end = point({ x: cluster.x + cluster.width, y: cluster.y + cluster.height })
      return { ...cluster, ...start, width: end.x - start.x, height: end.y - start.y }
    })
  }
}

/** 窄屏只压缩横坐标，卡片、端口和交叉点共用同一比例，保留纵向触控面积。 */
function narrowLayout(layout) {
  const scale = 80 / 140
  const cards = []
  const entries = []
  for (const node of layout.nodes) {
    if (node.nodeType === 'branchCapsule') entries.push({ ...node, size: [166, 46] })
    else cards.push({ ...node, x: node.x * scale, size: node.nodeType === 'person' ? [80, 52] : node.size })
  }
  return {
    ...layout, direction: 'vertical',
    nodes: [...cards, ...positionBranchEntries(cards, entries)],
    crossings: layout.crossings.map(point => ({ ...point, x: point.x * scale }))
  }
}

/** 交换世代轴并按卡片长宽比缩放，保持姓名正向、人物140×52和连线端点吻合。 */
export function orientLayout(layout, direction) {
  if (direction === 'vertical') return { ...layout, direction }
  if (direction !== 'horizontal') throw new Error('不支持的家谱阅读方向：' + direction)
  const scaleX = 140 / 52
  const scaleY = 52 / 140
  const point = ({ x, y }) => ({ x: y * scaleX, y: x * scaleY })
  const cards = layout.nodes.filter(node => node.nodeType !== 'branchCapsule').map(node => {
    const size = Array.isArray(node.size) ? node.size : [node.size || 1, node.size || 1]
    return { ...node, ...point(node), size: [size[1] * scaleX, size[0] * scaleY] }
  })
  const entries = layout.nodes.filter(node => node.nodeType === 'branchCapsule')
  return {
    ...layout, direction,
    nodes: [...cards, ...positionBranchEntries(cards, entries)],
    crossings: (layout.crossings || []).map(crossing => ({ ...crossing, ...point(crossing) })),
    clusters: (layout.clusters || []).map(cluster => ({ ...cluster, ...point(cluster), width: cluster.height * scaleX, height: cluster.width * scaleY }))
  }
}
