/** 计算阅读标尺和视野，全部基于实际可见卡片，与后端关系数据分离。 */
import { layoutBounds } from './familyLayout.js'

/** 将当前排版分层，代际标签只相对当前图中的中心，不推算家谱世次。 */
export function generationGroups(layout, centerId) {
  const people = layout.nodes.filter(node => node.nodeType === 'person')
  const center = people.find(node => node.id === centerId)
  const labels = { '-3': '曾祖辈', '-2': '祖辈', '-1': '父辈', 0: '同辈', 1: '子辈', 2: '孙辈', 3: '曾孙辈' }
  const groups = new Map()
  for (const person of people) {
    const rank = person.generation
    if (!groups.has(rank)) {
      const relative = center && !layout.layoutWarnings?.length
      const delta = relative ? rank - center.generation : 0
      const label = relative ? labels[delta] || (delta < 0 ? '上' : '下') + Math.abs(delta) + '代' : '第' + (rank + 1) + '层'
      groups.set(rank, { label, rank, people: [] })
    }
    groups.get(rank).people.push(person)
  }
  return [...groups.values()].sort((a, b) => a.rank - b.rank)
}

/** 以实际边界适配全图；上方保留标题，下方保留工具条，窄屏给关系图更多宽度。 */
export function fitReadingArea(nodes, width, height, horizontal) {
  const bounds = layoutBounds(nodes)
  const compact = width < 600
  const top = Math.min(height * .26, (compact ? 76 : 88) + (horizontal ? 28 : 0))
  const bottom = Math.min(height * .31, compact ? 112 : 123)
  const sides = Math.min(width * .18, compact ? 18 : 82)
  const fit = Math.min((width - sides * 2) / Math.max(1, bounds.width), (height - top - bottom) / Math.max(1, bounds.height))
  const zoom = Math.min(1.16, fit)
  return {
    zoom, minZoom: Math.min(.08, zoom * .9),
    x: width / 2 - (bounds.minX + bounds.maxX) / 2 * zoom,
    y: (height + top - bottom) / 2 - (bounds.minY + bounds.maxY) / 2 * zoom
  }
}

/** 将世界坐标转换为屏幕上的标尺位置，避开已经平移到边缘的姓名。 */
export function visibleGenerations(groups, viewport, zoom, horizontal) {
  if (zoom < .45 || groups.length < 2) return []
  const result = []
  const width = viewport.width * zoom
  const height = viewport.height * zoom
  const narrow = width < 600
  const offset = horizontal ? viewport.x : viewport.y
  for (const group of groups) {
    const first = group.people[0]
    const axis = ((horizontal ? first.x : first.y) - offset) * zoom
    if (horizontal && (axis < 40 || axis > width - 40)) continue
    if (!horizontal && (axis < 78 || axis > height - 75)) continue
    const overlapsCard = group.people.some(person => {
      const location = horizontal ? (person.y - viewport.y) * zoom : (person.x - viewport.x) * zoom
      const size = person.size[horizontal ? 1 : 0] * zoom / 2
      return location + size > (horizontal ? 61 : 0) && location - size < (horizontal ? 102 : narrow ? 55 : 79)
    })
    if (!overlapsCard) result.push({ ...group, axis })
  }
  return result
}
