/** 族谱专用画布图形。所有辅助图案都不拦截 G6 点击和拖动。 */
const SERIF = '"STSong", "Songti SC", "Noto Serif SC", "SimSun", serif'
const SANS = '"Microsoft YaHei", "PingFang SC", sans-serif'

// --- 姓名牌和入口 --- //

/** 按汉字宽度估计混排长度，避免长姓名侵占隔壁人物，档案始终保留原名。 */
function fitText(text, units) {
  let width = 0
  let result = ''
  for (const char of text) {
    width += /[\u0020-\u007e]/u.test(char) ? .59 : 1
    if (width > units) return Array.from(result).slice(0, -1).join('') + '…'
    result += char
  }
  return result
}

/** 与图例相同的性别符号，未录入时以中性的空心圆表示。 */
function drawGender(group, gender, x, center) {
  const ink = center ? '#f7e1b2' : ({ M: '#307c75', F: '#b36953' }[gender] || '#768783')
  const fill = center ? '#ffffff19' : ({ M: '#e6f2ef', F: '#fbede5' }[gender] || '#edf0ec')
  const symbol = { stroke: ink, lineWidth: 1.55, lineCap: 'round', lineJoin: 'round' }
  group.addShape('circle', { name: 'gender-disc', capture: false, attrs: { x, y: 0, r: 12, fill } })
  const dx = gender === 'M' ? -1.7 : 0
  const dy = gender === 'M' ? 1.7 : gender === 'F' ? -2.2 : 0
  group.addShape('circle', { name: 'gender-ring', capture: false, attrs: { x: x + dx, y: dy, r: 4, ...symbol } })
  if (gender !== 'M' && gender !== 'F') return
  const path = gender === 'M'
    ? [['M', x + 1.2, -1.2], ['L', x + 5.7, -5.7], ['M', x + 1.5, -5.7], ['L', x + 5.7, -5.7], ['L', x + 5.7, -1.5]]
    : [['M', x, 1.8], ['L', x, 6.8], ['M', x - 2.8, 4.5], ['L', x + 2.8, 4.5]]
  group.addShape('path', { name: 'gender-stem', capture: false, attrs: { path, ...symbol } })
}

/** 依照人物、支系摘要和旁支入口三种语义排版，绝不把家庭本身画成人。 */
function drawCard(model, group) {
  const [width, height] = model.size
  const key = group.addShape('rect', {
    name: 'card-frame',
    attrs: {
      x: -width / 2, y: -height / 2, width, height, ...model.style, cursor: 'pointer',
      shadowColor: '#23463817', shadowBlur: 7, shadowOffsetY: 2
    }
  })
  const label = { ...model.labelCfg.style, textAlign: 'center', textBaseline: 'middle', fontFamily: SANS }
  if (model.nodeType === 'person') {
    if (model.isCenter) {
      group.addShape('rect', {
        name: 'center-inlay', capture: false,
        attrs: { x: -width / 2 + 4, y: -height / 2 + 4, width: width - 8, height: height - 8, stroke: '#d8bd86', lineWidth: .9, radius: 5 }
      })
    }
    if (model.label) {
      const length = Array.from(model.label).length
      const narrow = width < 100
      const size = narrow && length > 3 ? 15 : length <= 4 ? label.fontSize : length === 5 ? 16 : 14
      const withIcon = !narrow && length <= 5
      const iconX = -Math.max(28, length * size / 2 + 4)
      if (withIcon) drawGender(group, model.raw.gender, iconX, model.isCenter)
      group.addShape('text', {
        name: 'person-name', capture: false,
        attrs: { ...label, x: withIcon ? 16 : 0, y: .5, text: fitText(model.label, (withIcon ? 86 : width - 12) / size), fontFamily: SERIF, fontSize: size, fontWeight: 700 }
      })
    }
  } else if (model.nodeType === 'branchSummary') {
    const [title, count] = model.label.split('\n')
    const stacked = height > 55
    const names = stacked ? title.split(' · ') : [title]
    const titles = names.slice(0, 2)
    for (const [index, text] of titles.entries()) {
      group.addShape('text', {
        name: 'branch-title-' + index, capture: false,
        attrs: { ...label, text: fitText(text, stacked ? 5 : 8.6), x: 0, y: titles.length > 1 ? -21 + index * 20 : -9, fontSize: stacked ? 15 : 14 }
      })
    }
    group.addShape('text', { name: 'branch-count', capture: false, attrs: {
      ...label, text: stacked ? count.replace('点击展开', '展开') : count,
      x: 0, y: stacked ? 22 : 10, fill: '#4e7369', fontSize: 12, fontWeight: 400
    } })
  } else {
    const owner = model.ownerName
    const title = owner ? owner + '·' + model.raw.relation_to_center : model.label
    const arrow = width / 2 - 21
    const compact = width < 200
    const count = owner ? model.raw.person_count + '人' : ''
    const text = compact && owner ? fitText(title, 10.6) : fitText(title, owner ? 10.6 : 13) + (count ? '  ' + count : '')
    group.addShape('text', { name: 'branch-entry', capture: false, attrs: { ...label, text, x: -7, y: compact && owner ? -8 : .5, fontSize: compact ? 12 : 13 } })
    if (compact && owner) group.addShape('text', { name: 'entry-count', capture: false, attrs: { ...label, text: count, fontSize: 11, x: -6, y: 9 } })
    group.addShape('path', {
      name: 'entry-arrow', capture: false,
      attrs: { path: [['M', arrow, -4], ['L', arrow + 4, 0], ['L', arrow, 4]], lineWidth: 1.5, stroke: '#4c786d', lineCap: 'round' }
    })
  }
  return key
}

/** 选中优先于悬停，仅改变外边框，退出状态时恢复原来的中心、父系或普通描边。 */
function setCardState(name, active, item) {
  const selected = item.hasState('selected')
  const hovered = item.hasState('hover')
  const { style } = item.getModel()
  item.getKeyShape().attr({
    stroke: selected ? '#bc5239' : hovered ? '#277364' : style.stroke,
    lineWidth: selected ? 3 : hovered ? 2.3 : style.lineWidth
  })
}

/** 在动态加载 G6 后注册姓名牌，在 Worker 中仍只生成可序列化的布局数据。 */
export function registerFamilyShapes(G6) {
  G6.registerNode('family-card', { draw: drawCard, setState: setCardState })
}
