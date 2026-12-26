/** 独立的正交通道索引与交叉分析，所有坐标均使用最终布局坐标。 */
const EPSILON = 0.01
export const CHANNEL_GAP = 6
const CARD_GAP = 18

// --- 通道占用和空闲轨道 --- //

/** 创建人物障碍物与已占线段索引；人物使用现有 G6 卡片尺寸。 */
export function createRoutingChannels(people) {
  return {
    people: people.map(person => ({ x: person.x, y: person.y, width: person.size[0], height: person.size[1] })),
    horizontal: [], vertical: []
  }
}

/** 登记一段真实关系或预留的人物端口；同家庭可以在自身接头上会合。 */
export function reserveRouteSegment(channels, start, end, familyId, reservation = 'route') {
  if (Math.abs(start.x - end.x) < EPSILON && Math.abs(start.y - end.y) < EPSILON) return
  const vertical = Math.abs(start.x - end.x) < EPSILON
  channels[vertical ? 'vertical' : 'horizontal'].push({
    familyId, reservation, coordinate: vertical ? start.x : start.y,
    min: vertical ? Math.min(start.y, end.y) : Math.min(start.x, end.x),
    max: vertical ? Math.max(start.y, end.y) : Math.max(start.x, end.x)
  })
}

/** 判断两个开区间是否有真实长度的重合，端点相接不占用一整段轨道。 */
function overlaps(minA, maxA, minB, maxB) {
  return Math.min(maxA, maxB) - Math.max(minA, minB) > EPSILON
}

/** 在相邻障碍的边界寻找可用位置，按坐标扫描而不是对每个候选重复检查全部障碍。 */
function nearestTrack(desired, barriers, candidates, lower, upper) {
  barriers.sort((a, b) => a.left - b.left)
  candidates.sort((a, b) => a - b)
  let index = 0
  let occupiedUntil = -Infinity
  let best
  for (const value of candidates) {
    if (value < lower || value > upper) continue
    // 边界相接可用，只有真正进入开区间的坐标才算被占用。
    while (index < barriers.length && barriers[index].left < value - EPSILON) {
      occupiedUntil = Math.max(occupiedUntil, barriers[index].right)
      index += 1
    }
    if (value < occupiedUntil - EPSILON) continue
    if (best === undefined || Math.abs(value - desired) < Math.abs(best - desired)) best = value
    if (value >= desired) break
  }
  return best
}

/** 在人物和其他家庭的垂直通道之间选择最近空白列。 */
export function findFreeColumn(channels, familyId, desired, fromY, toY) {
  const min = Math.min(fromY, toY)
  const max = Math.max(fromY, toY)
  // 常见情况是直达。先检查期望列本身，避免为无冲突的引线建立和排序候选集。
  if (!channels.people.some(p => Math.abs(desired - p.x) < p.width / 2 + CARD_GAP - EPSILON &&
      overlaps(min, max, p.y - p.height / 2, p.y + p.height / 2)) &&
      !channels.vertical.some(s => Math.abs(desired - s.coordinate) < CHANNEL_GAP - EPSILON &&
      s.familyId !== familyId && overlaps(min, max, s.min, s.max))) return desired

  const barriers = []
  for (const person of channels.people) {
    if (!overlaps(min, max, person.y - person.height / 2, person.y + person.height / 2)) continue
    const clearance = person.width / 2 + CARD_GAP
    barriers.push({ left: person.x - clearance, right: person.x + clearance })
  }
  for (const segment of channels.vertical) {
    if (segment.familyId === familyId || !overlaps(min, max, segment.min, segment.max)) continue
    barriers.push({ left: segment.coordinate - CHANNEL_GAP, right: segment.coordinate + CHANNEL_GAP })
  }
  // 垂直通道没有左右边界，最外一对端点一定可达。
  const candidates = []
  for (const barrier of barriers) candidates.push(barrier.left, barrier.right)
  return nearestTrack(desired, barriers, candidates, -Infinity, Infinity)
}

/** 在代际空白带内选择横向轨道，避开已被其他家庭占用的重叠区间。 */
export function findFreeRow(channels, familyId, desired, fromX, toX, { minY = -Infinity, maxY = Infinity } = {}) {
  const min = Math.min(fromX, toX)
  const max = Math.max(fromX, toX)
  if (desired >= minY && desired <= maxY &&
      !channels.people.some(p => Math.abs(desired - p.y) < p.height / 2 - EPSILON &&
      overlaps(min, max, p.x - p.width / 2, p.x + p.width / 2)) &&
      !channels.horizontal.some(s => Math.abs(desired - s.coordinate) < CHANNEL_GAP - EPSILON &&
      s.familyId !== familyId && overlaps(min, max, s.min, s.max))) return desired

  const barriers = []
  const candidates = []
  for (const person of channels.people) {
    if (!overlaps(min, max, person.x - person.width / 2, person.x + person.width / 2)) continue
    const top = person.y - person.height / 2
    const bottom = person.y + person.height / 2
    barriers.push({ left: top, right: bottom })
    candidates.push(top - CARD_GAP, bottom + CARD_GAP)
  }
  for (const segment of channels.horizontal) {
    if (segment.familyId === familyId || !overlaps(min, max, segment.min, segment.max)) continue
    const top = segment.coordinate - CHANNEL_GAP
    const bottom = segment.coordinate + CHANNEL_GAP
    barriers.push({ left: top, right: bottom })
    candidates.push(top, bottom)
  }
  if (Number.isFinite(minY)) candidates.push(minY)
  if (Number.isFinite(maxY)) candidates.push(maxY)
  const row = nearestTrack(desired, barriers, candidates, minY, maxY)
  if (row === undefined) throw new Error('无法在指定人物边界外分配水平通道')
  return row
}

// --- 交叉与真实关系接点 --- //

/** 判断交点是否为两个家庭共同人物卡片上的真实关系端点。 */
function isSharedPersonPort(point, first, second, people) {
  if (Math.min(Math.abs(point.y - first.minY), Math.abs(point.y - first.maxY)) > EPSILON ||
    Math.min(Math.abs(point.x - second.minX), Math.abs(point.x - second.maxX)) > EPSILON) return false
  return people.some(person => {
    if (!first.edge.personIds.includes(person.id) || !second.edge.personIds.includes(person.id)) return false
    const dx = Math.abs(point.x - person.x)
    const dy = Math.abs(point.y - person.y)
    return (Math.abs(dx - person.size[0] / 2) < EPSILON && dy <= person.size[1] / 2 + EPSILON) ||
      (Math.abs(dy - person.size[1] / 2) < EPSILON && dx <= person.size[0] / 2 + EPSILON)
  })
}

/** 分析异家庭的正交交叉；垂直线跨过水平线，同家庭真实接头不产生断口。 */
export function analyzeCrossings(layout) {
  const positions = new Map(layout.nodes.map(node => [node.id, node]))
  const people = layout.nodes.filter(node => node.nodeType === 'person')
  const horizontal = []
  const vertical = []
  for (const edge of layout.edges) {
    const start = positions.get(edge.source)
    const end = positions.get(edge.target)
    if (Math.abs(start.x - end.x) < EPSILON) vertical.push({ edge, x: start.x, minY: Math.min(start.y, end.y), maxY: Math.max(start.y, end.y) })
    else horizontal.push({ edge, y: start.y, minX: Math.min(start.x, end.x), maxX: Math.max(start.x, end.x) })
  }
  horizontal.sort((a, b) => a.minX - b.minX || a.edge.id.localeCompare(b.edge.id))
  vertical.sort((a, b) => a.x - b.x || a.edge.id.localeCompare(b.edge.id))
  const crossings = []
  let active = []
  let next = 0
  // 横向扫描只检查覆盖当前列的水平线，避免对全部线段做笛卡尔积比较。
  for (const over of vertical) {
    while (next < horizontal.length && horizontal[next].minX <= over.x + EPSILON) active.push(horizontal[next++])
    active = active.filter(under => under.maxX >= over.x - EPSILON)
    for (const under of active) {
      if (over.edge.familyId === under.edge.familyId || under.y < over.minY - EPSILON || under.y > over.maxY + EPSILON) continue
      const point = { x: over.x, y: under.y }
      if (isSharedPersonPort(point, over, under, people)) continue
      crossings.push({
        id: 'crossing:' + over.edge.id + ':' + under.edge.id,
        ...point, overEdgeId: over.edge.id, underEdgeId: under.edge.id,
        overRouteId: over.edge.routeId, underRouteId: under.edge.routeId,
        overFamilyId: over.edge.familyId, underFamilyId: under.edge.familyId, gap: 8
      })
    }
  }
  return crossings
}
