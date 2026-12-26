import { describe, expect, it } from 'vitest'
import { generationGroups, fitReadingArea, visibleGenerations } from '../graph/reading'
import { createGraphPresentation } from '../graph/graphPresentation'
import { projectOverviewBranches } from '../graph/overviewBranches'

// --- 阅读几何与辅助标尺 --- //

/** 生成中心前后各有一代的稀疏姓名牌，使用真实画布尺寸。 */
function row(id, x, y, generation) {
  return { id, x, y, generation, nodeType: 'person', size: [140, 52] }
}

describe('代际标尺与缩放位置', () => {
  const nodes = [row('c', 350, 400, 2), row('a', 250, 120, 0), row('b', 350, 260, 1), row('d', 450, 260, 1)]

  it('按相对中心代差分组，不把摘要、入口和线段计入代数', () => {
    const groups = generationGroups({ nodes: [...nodes, { nodeType: 'anchor' }] }, 'b')
    expect(groups.map(group => group.label)).toEqual(['父辈', '同辈', '子辈'])
    expect(groups[1].people.map(person => person.id)).toEqual(['b', 'd'])
    expect(generationGroups({ nodes }, 'missing')[0].label).toBe('第1层')
    expect(generationGroups({ nodes, layoutWarnings: ['循环'] }, 'b')[2].label).toBe('第3层')
    const wide = generationGroups({ nodes: [...nodes, row('p', 3, 8, 6)] }, 'p')
    expect(wide[0].label).toBe('上6代')
    expect(generationGroups({ nodes: [...nodes, row('p', 3, 8, 6)] }, 'a').at(-1).label).toBe('下6代')
  })

  it('随移动重算标尺，并在边缘卡片遮挡、低倍率、单层及屏幕外自动让位', () => {
    const groups = generationGroups({ nodes }, 'b')
    const visible = { x: 0, y: 0, width: 800, height: 660 }
    expect(visibleGenerations(groups, visible, 1, false).map(group => group.axis)).toEqual([120, 260, 400])
    expect(visibleGenerations(groups, visible, .4, false)).toEqual([])
    expect(visibleGenerations(groups.slice(1, 2), visible, 1, false)).toEqual([])
    expect(visibleGenerations(groups, { ...visible, x: 200 }, 1, false).map(group => group.rank)).toEqual([1, 2])
    expect(visibleGenerations(groups, { ...visible, y: 200 }, 1, false).map(group => group.rank)).toEqual([2])
    expect(visibleGenerations(groups, { ...visible, width: 390, y: -10 }, 1, true).map(group => group.axis)).toEqual([250, 350, 350])
    expect(visibleGenerations(groups, { ...visible, width: 390, x: 350 }, 1, true)).toEqual([])
  })

  it('保留标题与工具区，密集全图可以低于 8%，单人图不会被无限放大', () => {
    const small = fitReadingArea([nodes[0]], 390, 700, false)
    expect(small.zoom).toBe(1.16)
    expect(small.x + nodes[0].x * small.zoom).toBeCloseTo(195)
    const dense = fitReadingArea([row('first', -8000, 0, 0), row('last', 8000, 0, 0)], 1200, 700, true)
    expect(dense.zoom).toBeLessThan(.08)
    expect(dense.zoom).toBeGreaterThan(dense.minZoom)
    expect(dense.x - 8070 * dense.zoom).toBeCloseTo(82)
    const tall = fitReadingArea([row('a', 0, 0, 0), row('b', 0, 1500, 1)], 900, 680, true)
    expect(tall.y - 26 * tall.zoom).toBeCloseTo(116)
    expect(tall.y + 1526 * tall.zoom).toBeCloseTo(557)
  })
})

// --- 真实家庭的方向和交叉回归 --- //

/** 把包含排行的家庭转换为现有图谱契约。 */
function familyGraph(units) {
  const people = new Set()
  const nodes = []
  const edges = []
  for (const [code, partners, children] of units) {
    const unit = 'family:' + code
    nodes.push({ id: unit, type: 'familyUnit', family_type: 'marriage' })
    for (const parent of partners) {
      people.add(parent)
      edges.push({ id: parent + unit, source: parent, target: unit, relation: 'partner' })
    }
    for (const [index, child] of children.entries()) {
      people.add(child)
      edges.push({ id: unit + child, source: unit, target: child, relation: 'biological', metadata: { relationKind: 'biological', birthOrder: index + 1 } })
    }
  }
  for (const id of people) nodes.push({ id, type: 'person', name: id, gender: 'U' })
  return { nodes, edges, view_mode: 'mainline', center_person_id: 'me', warnings: [] }
}

describe('姓名牌布局与家庭走线', () => {
  it.each(['horizontal', 'vertical'])('换方向后仍以排行优先，两个配偶在共同伴侣的两侧 · %s', direction => {
    const graph = familyGraph([['a', ['me', 'q'], ['z', 'b', 'a']], ['b', ['me', 'w'], ['x']]])
    const result = createGraphPresentation(graph, { direction })
    const axis = direction === 'vertical' ? 'x' : 'y'
    const order = new Map(result.nodes.map(node => [node.id, node[axis]]))
    expect(order.get('z')).toBeLessThan(order.get('b'))
    expect(order.get('b')).toBeLessThan(order.get('a'))
    expect((order.get('q') - order.get('me')) * (order.get('w') - order.get('me'))).toBeLessThan(0)
    expect(result.crossings).toHaveLength(0)
  })

  it('为手机等比压窄每一个水平端口，保留姓名和旁支入口的点击高度', () => {
    const graph = familyGraph([['main', ['a', 'b'], ['me', 'sibling']], ['own', ['me', 'partner'], ['child']]])
    graph.nodes.push({ id: 'capsule', type: 'branchCapsule', title: '旁支', person_count: 8, target_view: 'overview' })
    const normal = createGraphPresentation(graph)
    const small = createGraphPresentation(graph, { narrow: true })
    const byId = new Map(normal.nodes.map(node => [node.id, node]))
    for (const node of small.nodes) {
      if (node.nodeType === 'branchCapsule') {
        expect(node.size[1]).toBeGreaterThanOrEqual(44)
        expect(node.raw.target_view).toBe('overview')
        continue
      }
      expect(node.x).toBeCloseTo(byId.get(node.id).x * 80 / 140)
      expect(node.y).toBe(byId.get(node.id).y)
      if (node.nodeType === 'person') expect(node.size).toEqual([80, 52])
    }
    expect(small.edges.map(edge => edge.id)).toEqual(normal.edges.map(edge => edge.id))
    expect(small.crossings).toEqual([])
  })

  it('姻亲两边即使上溯深度不同，其对应的同胞仍处于同一代', () => {
    const graph = familyGraph([['great', ['p1', 'p2'], ['f']], ['one', ['f', 'm'], ['me']], ['two', ['x', 'y'], ['spouse', 'sibling']], ['bridge', ['me', 'spouse'], ['child']]])
    const layout = createGraphPresentation(graph)
    const people = new Map(layout.nodes.map(n => [n.id, n]))
    expect(people.get('sibling').y).toBe(people.get('spouse').y)
    expect(people.get('f').y).toBe(people.get('x').y)
    expect(people.get('child').y).toBeGreaterThan(people.get('me').y)
  })

  it('多支汇合时区分婚姻和亲子，原生家庭归组展开后共用同胞总线', () => {
    const graph = familyGraph([['origin', ['ga', 'gb'], ['father', 'a', 'b']], ['other', ['ma', 'mb'], ['mother']], ['one', ['a', 'xx'], ['aa']], ['two', ['b', 'yy'], ['bb']], ['home', ['father', 'mother'], ['me', 'sibling']]])
    graph.view_mode = 'overview'
    const summary = projectOverviewBranches(graph)
    const collapsed = createGraphPresentation(summary)
    const cards = collapsed.nodes.filter(node => node.nodeType === 'branchSummary')
    expect(cards.every(node => node.size[1] === 80)).toBe(true)
    expect(collapsed.edges.some(edge => edge.originalRelation === 'spouse')).toBe(true)
    expect(collapsed.edges.some(edge => edge.originalRelation === 'parent')).toBe(true)
    const expanded = projectOverviewBranches(graph, [summary.overview_branches.personBranchIds.me])
    const result = createGraphPresentation(expanded)
    expect(result.edges.filter(edge => edge.familyId === 'family:home' && edge.segment === 'sibling-bus')).toHaveLength(1)
    expect(new Set(result.nodes.map(node => node.id)).size).toBe(result.nodes.length)
  })
})
