<template>
  <section class="graph-canvas-shell" aria-label="家谱画布" tabindex="0" :aria-busy="isLoading || isLayingOut" @keydown="handleKeydown">
    <div ref="surfaceRef" class="graph-surface">
      <div ref="containerRef" class="graph-canvas" @pointerdown.capture="stopMotion" @wheel.capture="handleWheel"
        @touchstart.capture.stop.prevent="startTouch" @touchmove.capture.stop.prevent="moveTouch"
        @touchend.capture.stop.prevent="endTouch" @touchcancel.capture.stop="gesture = null"></div>
      <svg class="crossing-layer" aria-hidden="true">
        <g v-for="mark in crossingMarks" :key="mark.id">
          <line :x1="mark.x - mark.underX * mark.gap" :y1="mark.y - mark.underY * mark.gap" :x2="mark.x + mark.underX * mark.gap" :y2="mark.y + mark.underY * mark.gap" stroke="#faf9f4" :stroke-width="mark.lineWidth + 4" />
          <line :x1="mark.x - mark.overX * (mark.gap + 2)" :y1="mark.y - mark.overY * (mark.gap + 2)" :x2="mark.x + mark.overX * (mark.gap + 2)" :y2="mark.y + mark.overY * (mark.gap + 2)" :stroke="mark.stroke" :stroke-width="mark.lineWidth" :stroke-dasharray="mark.lineDash" />
        </g>
      </svg>
      <svg v-if="junctions.length" class="junction-layer" aria-hidden="true">
        <g v-for="point in junctions" :key="point.id" :transform="'translate(' + point.x + ' ' + point.y + ') rotate(' + (horizontal ? 90 : 0) + ')'">
          <rect x="-8" y="-5" width="16" height="10" rx="5" fill="#faf9f4" />
          <circle cx="-3" cy="0" r="5" /><circle cx="3" cy="0" r="5" />
        </g>
      </svg>
      <div v-if="personCount" class="generation-axis" :class="{ horizontal }">
        <button v-for="group in visibleGroups" :key="group.rank" :style="horizontal ? { left: group.axis + 'px' } : { top: group.axis + 'px' }"
          :aria-label="'查看' + group.label + '的 ' + group.people.length + ' 位人物'" :title="group.label + ' · ' + group.people.length + ' 人'"
          @click="emit('generation', group)">{{ group.label }}</button>
      </div>
    </div>
    <div v-if="hoverPreview" class="node-preview" :style="{ left: hoverPreview.x + 'px', top: hoverPreview.y + 'px' }" role="tooltip">
      <strong>{{ hoverPreview.title }}</strong><span v-if="hoverPreview.detail">{{ hoverPreview.detail }}</span>
    </div>

    <div class="canvas-top">
      <div class="status-card">
        <strong>{{ title }}</strong>
        <span v-if="personCount" class="canvas-stats">{{ personCount }} 人<template v-if="graph.view_mode !== 'overview'"> · {{ groups.length }} 代</template><template v-else> · {{ graph.overview_branches.branches.length }} 支</template></span>
        <span v-if="context" class="canvas-context">{{ context }}</span>
      </div>
      <div class="top-actions">
        <button class="settings-toggle" title="阅读设置" aria-label="阅读设置" @click="emit('settings')"><SlidersHorizontal :size="17" /></button>
        <div class="direction-switch" role="group" aria-label="世代阅读方向">
          <button aria-label="纵向 · 向下" title="纵向 · 向下" :aria-pressed="!horizontal" @click="emit('direction', 'vertical')"><Network :size="16" /><span>纵向</span></button>
          <button aria-label="横向 · 向右" title="横向 · 向右" :aria-pressed="horizontal" @click="emit('direction', 'horizontal')"><Network class="sideways" :size="16" /><span>横向</span></button>
        </div>
        <button v-if="miniPeople.length > 8" class="minimap-toggle" :aria-expanded="minimapOpen" :title="minimapOpen ? '收起导航' : '全图导航'"
          :aria-label="minimapOpen ? '收起导航' : '全图导航'" @click="minimapOpen = !minimapOpen"><MapIcon :size="17" /></button>
        <button :title="focused ? '退出专注阅读' : '专注阅读'" :aria-label="focused ? '退出专注阅读' : '专注阅读'" :aria-pressed="focused" @click="emit('toggleFocus')">
          <component :is="focused ? Minimize : Maximize" :size="17" />
        </button>
      </div>
    </div>

    <slot name="notice" />
    <Transition name="sheet">
      <div v-if="miniPeople.length > 8 && minimapOpen" class="minimap">
        <span>全图导航</span><small>点击定位</small>
        <svg :viewBox="miniViewBox" preserveAspectRatio="none" role="img" aria-label="家谱缩略图，点击可定位" @pointerdown="navigateMiniMap">
          <line v-for="edge in miniEdges" :key="edge.id" :x1="edge.x1" :y1="edge.y1" :x2="edge.x2" :y2="edge.y2" />
          <rect v-for="person in miniPeople" :key="person.id" :class="{ center: person.isCenter }" :x="person.x - 60" :y="person.y - 22" width="120" height="44" rx="7" />
          <rect class="mini-viewport" :x="viewportBox.x" :y="viewportBox.y" :width="viewportBox.width" :height="viewportBox.height" />
        </svg>
      </div>
    </Transition>

    <div v-if="isLoading || isLayingOut" class="canvas-state" :class="{ pending: miniPeople.length }" role="status">
      <LoaderCircle class="loading-orbit" :size="24" /><strong>{{ isLoading ? '正在读取族谱' : '正在排列人物' }}</strong>
    </div>
    <div v-else-if="renderError" class="canvas-state" role="alert">
      <strong>暂时无法绘制家谱</strong><span>{{ renderError }}</span><button @click="renderGraph">重新绘制</button>
    </div>
    <div v-else-if="!personCount" class="canvas-state empty-state">
      <img src="../../assets/family-seal.svg" alt="" width="48" height="48" />
      <strong>{{ hasPeople ? '从一位家人开始查阅' : '还没有人物档案' }}</strong>
      <span>{{ hasPeople ? '选择中心人物，向上查看祖先，向下查看后代。' : canManage ? '可以先添加一位家人，或从表格批量导入族谱。' : '请联系家族管理员录入资料。' }}</span>
      <button v-if="hasPeople || canManage" @click="emit(hasPeople ? 'chooseCenter' : 'manage')">{{ hasPeople ? '选择中心人物' : '添加或导入资料' }}</button>
    </div>

    <div v-if="personCount && !renderError" class="canvas-controls">
      <div v-if="compactLabels" class="overview-hint">概览模式 · 放大或点击人物查看</div>
      <button v-if="graph.view_mode === 'overview' && !focused" class="branches-toggle" @click="emit('settings')"><ListTree :size="16" />查找支系</button>
      <div class="canvas-tools" role="group" aria-label="图谱缩放工具">
        <button aria-label="缩小图谱" title="缩小（-）" @click="zoomBy(1 / 1.2)"><Minus :size="18" /></button>
        <button class="zoom-value" aria-label="恢复百分之百缩放" title="恢复 100%" @click="setZoom(1)">{{ zoomPercent }}%</button>
        <button aria-label="放大图谱" title="放大（+）" @click="zoomBy(1.2)"><Plus :size="18" /></button>
        <span class="tool-divider"></span>
        <button aria-label="适应视图" title="适应视图（0）" @click="fitGraph()"><Scan :size="17" /><span>适应视图</span></button>
        <button aria-label="回到中心" title="回到中心（Home）" :disabled="!centerPersonId" @click="focusCenter()"><LocateFixed :size="17" /><span>回到中心</span></button>
      </div>
    </div>

    <div v-if="personCount" class="canvas-footnote">
      <span><Mars :size="15" class="male" />男</span><span><Venus :size="15" class="female" />女</span>
      <span><i class="legend-line"></i>亲子</span><span><i class="legend-line spouse"></i>配偶 / 伴侣</span>
      <span><i class="legend-line adoptive"></i>收养 / 继亲等</span>
      <span v-if="lastLayoutData.crossings?.length" class="crossing-legend">断口处不相连</span>
      <span class="interaction-hint"><MousePointerClick :size="15" />拖动画布 · 滚轮缩放 · 点击人物看档案</span>
    </div>
  </section>
</template>

<script setup>
/** 单实例家谱画布，管理异步布局、可读缩放和导航。 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { ListTree, LoaderCircle, LocateFixed, Map as MapIcon, Mars, Maximize, Minimize, Minus, MousePointerClick, Network, Plus, Scan, SlidersHorizontal, Venus } from '@lucide/vue'
import { registerFamilyShapes } from './graphShapes'
import { fitReadingArea, generationGroups, visibleGenerations } from '../../graph/reading'
import { layoutGraph } from '../../composables/useGraphLayout'

const props = defineProps({
  graph: { type: Object, required: true },
  title: { type: String, required: true },
  context: String,
  focused: Boolean,
  hasPeople: Boolean,
  canManage: Boolean,
  isLoading: { type: Boolean, default: false },
  centerPersonId: { type: String, default: null },
  selectedPersonId: { type: String, default: null },
  direction: { type: String, default: 'vertical' }
})
const emit = defineEmits(['selectPerson', 'selectCapsule', 'toggleBranch', 'generation', 'direction', 'settings', 'toggleFocus', 'chooseCenter', 'manage', 'rendered'])
const surfaceRef = ref(null)
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
const horizontal = computed(() => props.direction === 'horizontal')
const containerRef = ref(null)
const isLayingOut = ref(false)
const renderError = ref('')
const zoomPercent = ref(100)
const compactLabels = ref(false)
const minimapOpen = ref(false)
const hoverPreview = ref(null)
const lastLayoutData = shallowRef({ nodes: [], edges: [] })
const viewportBox = ref({ x: 0, y: 0, width: 1, height: 1 })
const personCount = computed(() => props.graph.overview_branches?.totalPersonCount ?? props.graph.nodes.filter(node => node.type === 'person').length)
const miniPeople = computed(() => lastLayoutData.value.nodes.filter(node => ['person', 'branchSummary'].includes(node.nodeType)))
const groups = computed(() => props.graph.view_mode === 'overview' ? [] : generationGroups(lastLayoutData.value, props.centerPersonId))
const visibleGroups = computed(() => visibleGenerations(groups.value, viewportBox.value, viewportBox.value.zoom, horizontal.value))
const positions = computed(() => new Map(lastLayoutData.value.nodes.map(node => [node.id, node])))
const edgesById = computed(() => new Map(lastLayoutData.value.edges.map(edge => [edge.id, edge])))
const miniBounds = computed(() => {
  const nodes = miniPeople.value
  if (!nodes.length) return { x: 0, y: 0, width: 1, height: 1 }
  const x = Math.min(...nodes.map(node => node.x)) - 100
  const y = Math.min(...nodes.map(node => node.y)) - 70
  return { x, y, width: Math.max(...nodes.map(node => node.x)) - x + 100, height: Math.max(...nodes.map(node => node.y)) - y + 70 }
})
const miniViewBox = computed(() => {
  const { x, y, width, height } = miniBounds.value
  return `${x} ${y} ${width} ${height}`
})
const miniEdges = computed(() => {
  return lastLayoutData.value.edges.flatMap(edge => {
    const start = positions.value.get(edge.source)
    const end = positions.value.get(edge.target)
    return start && end ? [{ id: edge.id, x1: start.x, y1: start.y, x2: end.x, y2: end.y }] : []
  })
})
let graphInstance = null
let initialization = null
let resizeObserver = null
let disposed = false
let renderVersion = 0
let currentViewKey = ''
let hoveredNodeId = null
let labelMode = null
let layoutWorker = null
let cancelLayout = null
let applyingViewport = false
let frame = 0
let destination = null
let reveal = null
let gesture = null

// --- 关系线标记 --- //

/** 仅直接相邻的真实婚姻线绘制双环，收养、共同育儿和汇总支系都不加婚姻标记。 */
const pairCenters = computed(() => lastLayoutData.value.edges.flatMap(edge => {
  if (edge.relation !== 'spouse' || edge.segment !== 'spouse' || edge.personIds.length !== 2) return []
  const a = positions.value.get(edge.source)
  const b = positions.value.get(edge.target)
  const [first, second] = edge.personIds.map(id => positions.value.get(id))
  if (first.nodeType !== 'person' || second.nodeType !== 'person') return []
  if (first.generation !== second.generation || Math.abs((horizontal.value ? a.x - first.x : a.y - first.y)) > .01) return []
  return [{ id: edge.id, x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, length: Math.hypot(a.x - b.x, a.y - b.y) }]
}))

/** 低倍率或双环过密时只保留金色线条。 */
const junctions = computed(() => {
  const view = viewportBox.value
  if (view.zoom < .66) return []
  return pairCenters.value.filter(point => point.length * view.zoom >= 22 &&
    point.x >= view.x && point.x <= view.x + view.width && point.y >= view.y && point.y <= view.y + view.height)
    .map(point => ({ id: point.id, x: (point.x - view.x) * view.zoom, y: (point.y - view.y) * view.zoom }))
})

/** 根据当前真实视口绘制交叉断口；语义关系仍完整保存，不伪造连接结点。 */
const crossingMarks = computed(() => {
  // 实例尚未建立时也订阅视口，确保首次空结果会在初始化、缩放和平移后重算。
  const viewport = viewportBox.value
  if (!graphInstance || zoomPercent.value < 40) return []
  const nodes = positions.value
  const edges = edgesById.value
  const zoom = graphInstance.getZoom()
  // 仅为当前视口附近的交叉生成 SVG，密集图不创建成千上万个屏外断口。
  const margin = 12 / zoom
  return (lastLayoutData.value.crossings || []).filter(crossing => crossing.x >= viewport.x - margin && crossing.x <= viewport.x + viewport.width + margin && crossing.y >= viewport.y - margin && crossing.y <= viewport.y + viewport.height + margin).map(crossing => {
    const over = edges.get(crossing.overEdgeId)
    const under = edges.get(crossing.underEdgeId)
    const aboveStart = nodes.get(over.source)
    const aboveEnd = nodes.get(over.target)
    const belowStart = nodes.get(under.source)
    const belowEnd = nodes.get(under.target)
    const point = graphInstance.getCanvasByPoint(crossing.x, crossing.y)
    const overHorizontal = Math.abs(aboveStart.y - aboveEnd.y) < .01
    const underHorizontal = Math.abs(belowStart.y - belowEnd.y) < .01
    return { id: crossing.id, ...point, overX: overHorizontal ? 1 : 0, overY: overHorizontal ? 0 : 1, underX: underHorizontal ? 1 : 0, underY: underHorizontal ? 0 : 1, gap: Math.max(3, Math.min(7, crossing.gap * zoom / 2)), stroke: over.style.stroke, lineWidth: Math.max(.7, over.style.lineWidth * zoom), lineDash: over.style.lineDash?.map(length => length * zoom).join(' ') }
  })
})

// --- 实例与绘制 --- //

/** 在动态导入开始前保存 Promise，使所有渲染共享同一次初始化。 */
async function ensureGraph() {
  if (graphInstance) return graphInstance
  if (initialization) return initialization
  initialization = import('@antv/g6').then(module => {
    if (disposed || !containerRef.value) return null
    const G6 = module.default
    registerFamilyShapes(G6)
    graphInstance = new G6.Graph({
      container: containerRef.value,
      width: Math.max(containerRef.value.clientWidth, 1),
      height: Math.max(containerRef.value.clientHeight, 1),
      minZoom: 0.08,
      maxZoom: 2.5,
      animate: false,
      modes: { default: [{ type: 'drag-canvas', allowDragOnItem: false }] },
      defaultNode: { anchorPoints: [[0.5, 0], [0.5, 1], [0, 0.5], [1, 0.5]] },
      defaultEdge: { type: 'line' }
    })
    bindGraphEvents()
    resizeObserver = new ResizeObserver(resizeGraph)
    resizeObserver.observe(containerRef.value)
    exposeGraphDebugState()
    return graphInstance
  }).catch(error => { initialization = null; throw error })
  return initialization
}

/** 将图事件转换为业务选择，并同步缩放与缩略图。 */
function bindGraphEvents() {
  graphInstance.on('node:click', event => activateCard(event.item.getModel()))
  graphInstance.on('node:mouseenter', event => {
    if (event.item.getModel().nodeType === 'anchor') return
    clearHover()
    const model = event.item.getModel()
    hoveredNodeId = model.id
    graphInstance.setItemState(event.item, 'hover', true)
    if (model.nodeType === 'person' && zoomPercent.value >= 85 && model.raw.name.length <= 4) return
    const point = graphInstance.getCanvasByPoint(model.x, model.y)
    const offset = model.size[1] / 2 * graphInstance.getZoom()
    const summary = model.nodeType === 'branchSummary'
    hoverPreview.value = {
      title: model.nodeType === 'person' ? model.raw.name : model.raw.title,
      detail: summary ? '本支 ' + model.raw.personCount + ' 人 · ' + model.raw.previewNames.join('、') : model.raw.preview_names?.join('、'),
      x: Math.max(127, Math.min(graphInstance.get('width') - 127, point.x)),
      y: point.y - offset > 155 ? point.y - offset - 11 : point.y + offset + 80
    }
  })
  graphInstance.on('node:mouseleave', clearHover)
  graphInstance.on('viewportchange', () => { if (!applyingViewport) updateViewport() })
}

/** 鼠标和手指共用同一套人物、支系与分支入口动作。 */
function activateCard(model) {
  clearHover()
  if (model.nodeType === 'person') {
    const point = graphInstance.getCanvasByPoint(model.x, model.y)
    const right = point.x + model.size[0] / 2 * graphInstance.getZoom() > graphInstance.get('width') - 350
    // 正常点选不移动视野；鸟瞰时点击微缩卡片将其放大至可读尺寸。
    if (compactLabels.value) locatePerson(model.id, { withDrawer: true })
    emit('selectPerson', model.raw, right && !compactLabels.value)
  } else if (model.nodeType === 'branchCapsule') emit('selectCapsule', model.raw)
  else if (model.nodeType === 'branchSummary') emit('toggleBranch', model.id)
}

/** 仅提交最后一次异步布局，防止快速切换时被旧视图覆盖。 */
async function renderGraph() {
  const version = ++renderVersion
  gesture = null
  cancelLayout?.()
  stopMotion()
  if (props.isLoading) return
  await nextTick()
  if (disposed || !containerRef.value || version !== renderVersion) return
  renderError.value = ''
  if (!personCount.value) {
    graphInstance?.clear()
    lastLayoutData.value = { nodes: [], edges: [] }
    isLayingOut.value = false
    currentViewKey = ''
    emit('rendered', [])
    return
  }
  isLayingOut.value = true
  try {
    const data = await calculateLayout(version)
    const instance = await ensureGraph()
    if (!instance || disposed || version !== renderVersion) return
    const context = props.graph.view_context || {}
    const key = [props.graph.view_mode, props.centerPersonId, context.spouse_id, context.root_id, context.family_unit_id, context.projection_reason, props.graph.paternal_context?.ancestor_depth, props.graph.paternal_context?.side_branch_depth, props.direction, props.graph.overview_branches?.expandedBranchIds.join('|')].join(':')
    const anchorId = props.selectedPersonId || props.centerPersonId
    const oldAnchor = lastLayoutData.value.nodes.find(node => node.id === anchorId)
    const anchorPoint = oldAnchor ? instance.getCanvasByPoint(oldAnchor.x, oldAnchor.y) : null
    const sameView = key === currentViewKey
    const opened = miniPeople.value.filter(node => node.nodeType === 'branchSummary' && props.graph.overview_branches?.expandedBranchIds.includes(node.id))
    clearHover()
    lastLayoutData.value = data
    labelMode = null
    instance.changeData(data)
    currentViewKey = key
    if (!sameView) {
      fitGraph(false)
      // 大图首先提供可读中心。全景允许鸟瞰，再由名册或缩略图定位具体人物。
      if (instance.getZoom() < .65 && (props.graph.view_mode !== 'overview' || instance.get('width') < 600)) focusCenter(false)
      if (opened.length === 1 && props.graph.overview_branches.collapsedPersonCount && !props.selectedPersonId) {
        const ids = opened[0].raw.personIds
        const members = miniPeople.value.filter(node => ids.includes(node.id))
        // 先适配原图以建立正确缩放下限，再把刚展开的一支移到阅读区。
        if (members.length) {
          const target = fitReadingArea(members, instance.get('width'), instance.get('height'), horizontal.value)
          moveViewport(target)
        }
      }
      reveal?.cancel()
      if (!reducedMotion.matches) {
        reveal = surfaceRef.value.animate([{ opacity: .28, transform: 'translateY(4px)' }, { opacity: 1, transform: 'none' }], {
          duration: 260, easing: 'cubic-bezier(.2,.65,.25,1)'
        })
      }
    } else if (anchorPoint) {
      const node = data.nodes.find(item => item.id === anchorId)
      if (node) {
        const nextPoint = instance.getCanvasByPoint(node.x, node.y)
        instance.translate(anchorPoint.x - nextPoint.x, anchorPoint.y - nextPoint.y)
      }
    }
    selectNode(props.selectedPersonId)
    updateViewport()
    emit('rendered', data.nodes.filter(node => node.nodeType === 'person').map(node => node.id))
  } catch (error) {
    if (version === renderVersion) renderError.value = error.message
  } finally {
    if (version === renderVersion) isLayingOut.value = false
  }
}

/** 把大图计算移到 Worker；切图和卸载立即结束旧任务。 */
async function calculateLayout(id) {
  const options = { direction: props.direction, narrow: containerRef.value.clientWidth < 600 }
  if (props.graph.nodes.length <= 80) return layoutGraph(props.graph, options)
  return new Promise((resolve, reject) => {
    const worker = new Worker(new URL('../../graph/layout.worker.js', import.meta.url), { type: 'module' })
    layoutWorker = worker
    /** 结束本任务并释放 Worker 与取消句柄。 */
    function finish() {
      worker.terminate()
      if (layoutWorker === worker) { layoutWorker = null; cancelLayout = null }
    }
    cancelLayout = () => { finish(); reject(new Error('图谱浏览任务已切换')) }
    worker.onmessage = event => {
      finish()
      if (event.data.error) reject(new Error(event.data.error))
      else resolve(event.data.layout)
    }
    worker.onerror = event => { finish(); reject(new Error(event.message || '家谱布局计算失败')) }
    worker.postMessage({ id, graph: JSON.parse(JSON.stringify(props.graph)), options })
  })
}

// --- 视口与可读缩放 --- //

/** 当用户主动拖动、切图或缩放时中止还在执行的镜头，保留当前阅读位置。 */
function stopMotion() {
  cancelAnimationFrame(frame)
  frame = 0
  destination = null
}

/** 批量更新倍率和平移，画布、代际标尺、交叉断口在同一帧内使用同一个变换。 */
function placeViewport({ zoom, x, y }) {
  applyingViewport = true
  graphInstance.setAutoPaint(false)
  try {
    if (Math.abs(graphInstance.getZoom() - zoom) > 1e-8) graphInstance.zoomTo(zoom, { x: 0, y: 0 })
    const origin = graphInstance.getCanvasByPoint(0, 0)
    graphInstance.translate(x - origin.x, y - origin.y)
    updateViewport()
  } finally {
    graphInstance.setAutoPaint(true)
    graphInstance.paint()
    applyingViewport = false
  }
}

/** 以当前帧为起点平滑定位；缩放很大时在屏幕空间插值，避免途中飞离可见区域。 */
function moveViewport(target, duration = 260) {
  stopMotion()
  const start = { ...graphInstance.getCanvasByPoint(0, 0), zoom: graphInstance.getZoom() }
  if (!duration || reducedMotion.matches || (Math.abs(start.zoom - target.zoom) < .0001 && Math.hypot(start.x - target.x, start.y - target.y) < .5)) {
    placeViewport(target)
    return
  }
  destination = target
  const from = performance.now()
  /** 先快后慢，不回弹，也不积累上次定位的动画。 */
  function advance(now) {
    const t = Math.min(1, Math.max(0, (now - from) / duration))
    const fraction = 1 - (1 - t) ** 3
    placeViewport({
      zoom: start.zoom + (target.zoom - start.zoom) * fraction,
      x: start.x + (target.x - start.x) * fraction,
      y: start.y + (target.y - start.y) * fraction
    })
    if (t < 1) frame = requestAnimationFrame(advance)
    else stopMotion()
  }
  frame = requestAnimationFrame(advance)
}

/** 尺寸变化仅平移画面，使容器中心所对应的世界坐标和倍率保持不变。 */
function resizeGraph() {
  if (!graphInstance || !containerRef.value || disposed) return
  const { clientWidth: width, clientHeight: height } = containerRef.value
  const oldWidth = graphInstance.get('width')
  const oldHeight = graphInstance.get('height')
  if (!width || !height || (width === oldWidth && height === oldHeight)) return
  stopMotion()
  const center = graphInstance.getPointByCanvas(oldWidth / 2, oldHeight / 2)
  const zoom = graphInstance.getZoom()
  graphInstance.changeSize(width, height)
  placeViewport({ zoom, x: width / 2 - center.x * zoom, y: height / 2 - center.y * zoom })
}

/** 适配完整布局，密集图允许降至 8% 以下。 */
function fitGraph(animate = true) {
  if (!graphInstance || !lastLayoutData.value.nodes.length) return
  const { clientWidth: width, clientHeight: height } = containerRef.value
  const target = fitReadingArea(lastLayoutData.value.nodes, width, height, horizontal.value)
  graphInstance.setMinZoom(target.minZoom)
  moveViewport(target, animate ? 280 : 0)
}

/** 保持指针下的世界坐标不变，手动倍率限于当前全图下限和 250% 之间。 */
function setZoom(ratio, anchor, duration = 175) {
  if (!graphInstance) return
  const x = anchor?.x ?? graphInstance.get('width') / 2
  const y = anchor?.y ?? graphInstance.get('height') / 2
  const zoom = Math.max(graphInstance.getMinZoom(), Math.min(2.5, ratio))
  const point = graphInstance.getPointByCanvas(x, y)
  moveViewport({ zoom, x: x - point.x * zoom, y: y - point.y * zoom }, duration)
}

/** 快速连续点击以最后一次目标倍率累乘，避免吞掉尚未绘制的步骤。 */
function zoomBy(factor) {
  if (graphInstance) setZoom((destination?.zoom ?? graphInstance.getZoom()) * factor)
}

// --- 触摸与滚轮 --- //

/** 将屏幕触点换成画布坐标；双指使用中点锚定，距离决定倍率。 */
function touchPosition(touches) {
  const rect = containerRef.value.getBoundingClientRect()
  const a = touches[0]
  const b = touches[1] || a
  return {
    x: (a.clientX + b.clientX) / 2 - rect.left,
    y: (a.clientY + b.clientY) / 2 - rect.top,
    distance: Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY)
  }
}

/** 记录本轮触点和世界坐标。多指变回单指时继续平移，不能触发点击。 */
function startTouch(event) {
  if (!graphInstance) return
  stopMotion()
  const start = touchPosition(event.touches)
  gesture = {
    start, origin: graphInstance.getPointByCanvas(start.x, start.y), zoom: graphInstance.getZoom(),
    tap: event.type === 'touchstart' && event.touches.length === 1
  }
}

/** 使用手势起点的变换做绝对定位，消除逐帧累乘造成的漂移。 */
function moveTouch(event) {
  if (!gesture || !event.touches.length) return
  const { start, zoom, origin } = gesture
  const current = touchPosition(event.touches)
  if (gesture.tap && Math.hypot(current.x - start.x, current.y - start.y) < 7) return
  gesture.tap = false
  const factor = start.distance > 0 ? current.distance / start.distance : 1
  const scale = Math.max(graphInstance.getMinZoom(), Math.min(2.5, zoom * factor))
  placeViewport({ x: current.x - origin.x * scale, y: current.y - origin.y * scale, zoom: scale })
}

/** 拖动和双指操作结束时不打开档案，单击只命中当前可见卡片的实际边界。 */
function endTouch(event) {
  if (!gesture) return
  if (event.touches.length) {
    startTouch(event)
    return
  }
  const { tap, origin } = gesture
  gesture = null
  if (!tap) return
  const node = lastLayoutData.value.nodes.find(item => item.nodeType !== 'anchor' &&
    Math.abs(item.x - origin.x) <= item.size[0] / 2 && Math.abs(item.y - origin.y) <= item.size[1] / 2)
  if (node) activateCard(node)
}

/** 触控板与滚轮按实际滚动量缩放，避免细微滚动也触发固定比例跳变。 */
function handleWheel(event) {
  if (!graphInstance) return
  event.preventDefault()
  event.stopPropagation()
  const rect = containerRef.value.getBoundingClientRect()
  const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? rect.height : 1
  const delta = Math.max(-180, Math.min(180, event.deltaY * unit))
  const target = (destination?.zoom ?? graphInstance.getZoom()) * Math.exp(-delta * (event.ctrlKey ? .005 : .0015))
  setZoom(target, { x: event.clientX - rect.left, y: event.clientY - rect.top }, 105)
}

/** 定位姓名牌或包含该人物的支系摘要，给打开的档案抽屉留出可阅读的区域。 */
function locatePerson(id, { animate = true, withDrawer = false, resetZoom = false } = {}) {
  if (!graphInstance) return false
  const node = miniPeople.value.find(item => item.id === id || (item.nodeType === 'branchSummary' && item.raw.personIds.includes(id)))
  if (!node) return false
  const width = graphInstance.get('width')
  const height = graphInstance.get('height')
  const zoom = resetZoom ? 1 : Math.max(1, graphInstance.getZoom())
  const bottomDrawer = window.matchMedia('(max-width: 940px)').matches
  const x = (width - (withDrawer && !bottomDrawer ? 330 : 0)) / 2
  const y = height * (withDrawer && bottomDrawer ? .26 : .5)
  moveViewport({ zoom, x: x - node.x * zoom, y: y - node.y * zoom }, animate ? 300 : 0)
  return true
}

/** 当前切片没有中心人物时回到全图。 */
function focusCenter(animate = true) {
  if (!locatePerson(props.centerPersonId, { animate, resetZoom: true })) fitGraph(animate)
}

/** 更新导航框并切换低倍率的省略模式，平移时无需重绘所有标签。 */
function updateViewport() {
  if (!graphInstance || disposed) return
  hoverPreview.value = null
  const zoom = graphInstance.getZoom()
  zoomPercent.value = Math.max(1, Math.round(zoom * 100))
  compactLabels.value = zoom < .45
  if (labelMode !== compactLabels.value) {
    labelMode = compactLabels.value
    // 只显隐人物子图形，不改写 G6 模型中的原始姓名，也不逐个重新布局。
    for (const person of miniPeople.value) {
      if (person.nodeType !== 'person') continue
      const shapes = graphInstance.findById(person.id).getContainer().get('children')
      for (const shape of shapes) {
        if (shape.get('name') === 'card-frame' || shape.get('name') === 'center-inlay') continue
        if (labelMode) shape.hide()
        else shape.show()
      }
    }
  }
  const start = graphInstance.getPointByCanvas(0, 0)
  viewportBox.value = { ...start, width: graphInstance.get('width') / zoom, height: graphInstance.get('height') / zoom, zoom }
}

/** 将缩略图点击位置映射为主图中心，不改变当前倍率。 */
function navigateMiniMap(event) {
  if (!graphInstance) return
  const rect = event.currentTarget.getBoundingClientRect()
  const bounds = miniBounds.value
  const zoom = graphInstance.getZoom()
  const x = bounds.x + (event.clientX - rect.left) / rect.width * bounds.width
  const y = bounds.y + (event.clientY - rect.top) / rect.height * bounds.height
  moveViewport({ zoom, x: graphInstance.get('width') / 2 - x * zoom, y: graphInstance.get('height') / 2 - y * zoom })
}

/** 支持键盘缩放、适应视图、回到中心和方向平移。 */
function handleKeydown(event) {
  if (event.target !== event.currentTarget || !graphInstance || event.ctrlKey || event.metaKey) return
  const translations = { ArrowLeft: [65, 0], ArrowRight: [-65, 0], ArrowUp: [0, 65], ArrowDown: [0, -65] }
  if (translations[event.key]) {
    stopMotion()
    graphInstance.translate(...translations[event.key])
  } else if (event.key === '+' || event.key === '=') zoomBy(1.2)
  else if (event.key === '-') zoomBy(1 / 1.2)
  else if (event.key === '0') fitGraph()
  else if (event.key === 'Home') focusCenter()
  else return
  event.preventDefault()
}

// --- 选择与生命周期 --- //

/** 仅改变人物边框，不移动用户正在阅读的视野。 */
function selectNode(nodeId) {
  if (!graphInstance) return
  graphInstance.findAllByState('node', 'selected').forEach(item => graphInstance.setItemState(item, 'selected', false))
  if (nodeId) {
    const item = graphInstance.findById(nodeId)
    if (item) graphInstance.setItemState(item, 'selected', true)
  }
}

/** 清除上一个人物的悬停边框。 */
function clearHover() {
  hoverPreview.value = null
  if (!graphInstance || !hoveredNodeId) return
  const item = graphInstance.findById(hoveredNodeId)
  if (item) graphInstance.setItemState(item, 'hover', false)
  hoveredNodeId = null
}

/** 暴露只读开发诊断，供视觉巡检核对实际图谱和点击坐标。 */
function exposeGraphDebugState() {
  if (!import.meta.env.DEV) return
  window.__familyTreeGraphDebug = {
    getLayout: () => lastLayoutData.value,
    getCapsules: () => lastLayoutData.value.nodes.filter(node => node.nodeType === 'branchCapsule'),
    getState: () => ({ isAnimating: isLayingOut.value || Boolean(frame) || reveal?.playState === 'running', viewMode: props.graph.view_mode || '', direction: props.direction, rawNodeCount: props.graph.nodes.length, rawEdgeCount: props.graph.edges.length, layoutNodeCount: lastLayoutData.value.nodes.length, layoutEdgeCount: lastLayoutData.value.edges.length, crossingCount: lastLayoutData.value.crossings?.length || 0, summaryCount: lastLayoutData.value.nodes.filter(node => node.nodeType === 'branchSummary').length, totalPersonCount: personCount.value, capsuleCount: lastLayoutData.value.nodes.filter(node => node.nodeType === 'branchCapsule').length, zoom: zoomPercent.value, canvasCount: containerRef.value?.querySelectorAll('canvas').length || 0 }),
    getViewportPoint: nodeId => {
      const node = lastLayoutData.value.nodes.find(item => item.id === nodeId)
      if (!graphInstance || !node) return null
      const point = graphInstance.getCanvasByPoint(node.x, node.y)
      const rect = containerRef.value.getBoundingClientRect()
      return { x: rect.left + point.x, y: rect.top + point.y }
    }
  }
}

watch(() => [props.graph, props.isLoading, props.direction], renderGraph, { flush: 'post' })
watch(() => props.selectedPersonId, selectNode)
onMounted(renderGraph)
onBeforeUnmount(() => {
  disposed = true
  renderVersion += 1
  cancelLayout?.()
  stopMotion()
  reveal?.cancel()
  resizeObserver?.disconnect()
  graphInstance?.destroy()
  graphInstance = null
  if (import.meta.env.DEV) delete window.__familyTreeGraphDebug
})
defineExpose({ fitGraph, focusCenter, locatePerson })
</script>

<style scoped>
.graph-canvas-shell { position: relative; min-width: 0; min-height: 0; overflow: hidden; isolation: isolate; background: var(--paper); color: var(--ink); container-type: inline-size; }
.graph-canvas-shell:focus-visible { outline: 2px solid var(--green); outline-offset: -2px; }
.graph-canvas-shell::before { content: ''; position: absolute; inset: 0; pointer-events: none; background: url('../../assets/river-hills.webp') center bottom / 100% auto no-repeat; opacity: .64; mask-image: linear-gradient(to top, #000 0%, #000 19%, transparent min(56%, 35cqw)); }
.graph-surface, .graph-canvas, .crossing-layer, .junction-layer, .generation-axis { position: absolute; inset: 0; width: 100%; height: 100%; }
.graph-canvas { touch-action: none; cursor: grab; }
.graph-canvas:active { cursor: grabbing; }
.graph-canvas :deep(canvas) { display: block; }
.crossing-layer, .junction-layer, .generation-axis { pointer-events: none; overflow: hidden; }
.junction-layer circle { fill: none; stroke: #b4824a; stroke-width: 1.5; }
.junction-layer g { filter: drop-shadow(0 1px 0 #fff); }
.node-preview { position: absolute; z-index: 5; display: grid; gap: 5px; max-width: 245px; padding: 10px 14px; border: 1px solid var(--line); border-radius: 8px; color: var(--ink); background: #fffffc; box-shadow: var(--sheet-shadow); transform: translate(-50%, -100%); font-size: 14px; pointer-events: none; overflow-wrap: anywhere; }
.node-preview span { font-size: 12px; color: var(--muted); }
button { display: inline-flex; justify-content: center; align-items: center; gap: 7px; border: 0; padding: 0 10px; border-radius: 7px; font-size: 13px; min-height: 36px; color: #38584e; background: transparent; white-space: nowrap; }
button:hover:not(:disabled) { color: var(--green); background: var(--green-soft); }
button:disabled { opacity: .45; }
.generation-axis button { position: absolute; pointer-events: auto; left: 22px; transform: translateY(-50%); min-height: 32px; min-width: 48px; font: 600 14px/1 var(--serif); letter-spacing: .05em; padding: 0 7px; border-radius: 4px; color: #6f8076; }
.generation-axis:not(.horizontal) button::before { content: ''; width: 5px; height: 5px; background: #b69b70; transform: rotate(45deg); }
.generation-axis.horizontal button { top: 69px; transform: translateX(-50%); }
.canvas-top { position: absolute; top: 0; left: 0; right: 0; display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 22px 26px 18px; pointer-events: none; background: linear-gradient(var(--paper) 18%, #faf9f4ed 65%, transparent); }
.status-card { display: flex; min-width: 0; align-items: center; gap: 15px; white-space: nowrap; }
.status-card strong { font: 700 23px/1.4 var(--serif); letter-spacing: .06em; color: #1c443b; }
.canvas-stats, .canvas-context { font-size: 13px; color: var(--muted); font-variant-numeric: tabular-nums; }
.canvas-stats { padding-left: 15px; border-left: 1px solid #c8d0c7; }
.canvas-context { overflow: hidden; text-overflow: ellipsis; }
.top-actions, .direction-switch { display: flex; align-items: center; gap: 9px; }
.top-actions { pointer-events: auto; }
.top-actions > button, .direction-switch, .canvas-tools, .minimap { background: #fffffcf5; border: 1px solid #d9e0d9; box-shadow: var(--float-shadow); border-radius: 10px; }
.top-actions > button { min-height: 38px; width: 38px; padding: 0; }
.top-actions .settings-toggle, .canvas-controls .branches-toggle { display: none; }
.direction-switch { padding: 3px; gap: 2px; }
.direction-switch button { min-height: 30px; padding: 0 11px; color: var(--muted); }
.direction-switch button[aria-pressed=true], .top-actions > button[aria-expanded=true] { background: #deede5; color: var(--green); font-weight: 600; }
.sideways { transform: rotate(-90deg); }
.canvas-controls { position: absolute; display: grid; justify-items: center; gap: 8px; left: 50%; transform: translateX(-50%); bottom: 63px; pointer-events: none; }
.canvas-tools { display: flex; align-items: center; padding: 5px 7px; gap: 3px; border-radius: 13px; box-shadow: 0 6px 22px #2b493d14, 0 2px 4px #2b493d08; pointer-events: auto; }
.canvas-tools button { min-width: 36px; }
.canvas-tools button:nth-child(-n+3) { padding: 0 7px; }
.zoom-value { width: 58px; color: var(--ink); font-weight: 600; font-variant-numeric: tabular-nums; }
.tool-divider { height: 20px; width: 1px; background: #dfe5de; margin: 0 5px; }
.overview-hint { font-size: 12px; color: var(--green); background: #fffefaf0; padding: 6px 12px; border-radius: 7px; box-shadow: var(--float-shadow); }
.canvas-footnote { position: absolute; display: flex; align-items: center; gap: 20px; flex-wrap: wrap; inset: auto 0 0; min-height: 40px; padding: 9px 25px; color: #526962; background: #fffefae8; border-top: 1px solid #d4ded3aa; font-size: 12px; pointer-events: none; }
.canvas-footnote span { display: inline-flex; gap: 6px; align-items: center; }
.legend-line { display: inline-block; width: 21px; border-top: 2px solid #79968d; }
.legend-line.spouse { border-color: #b4824a; }
.legend-line.adoptive { border-top-style: dashed; }
.male { color: #307c75; }
.female { color: #b36953; }
.interaction-hint { color: var(--muted); margin-left: auto; }
.minimap { position: absolute; right: 26px; top: 68px; width: 188px; padding: 11px 12px; box-shadow: var(--sheet-shadow); font-size: 12px; }
.minimap small { float: right; color: var(--muted); }
.minimap svg { display: block; margin-top: 12px; width: 100%; height: 100px; cursor: crosshair; touch-action: none; }
.minimap line { stroke: #9fb3aa; stroke-width: 2; }
.minimap rect { fill: #b6cfc1; }
.minimap rect.center { fill: var(--green); }
.minimap .mini-viewport { fill: #175e5214; stroke: var(--green); stroke-width: 1.5; vector-effect: non-scaling-stroke; }
.canvas-state { position: absolute; inset: 80px 0 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 14px; color: var(--muted); font-size: 14px; text-align: center; padding: 25px; }
.canvas-state strong { font: 700 23px var(--serif); color: var(--ink); }
.canvas-state button { padding: 10px 20px; background: var(--green); color: white; }
.canvas-state button:hover:not(:disabled) { background: #124a41; color: #fff; }
.canvas-state.pending { inset: 72px auto auto 50%; transform: translateX(-50%); border-radius: 18px; box-shadow: var(--float-shadow); background: #fffefa; padding: 7px 14px; flex-direction: row; gap: 8px; animation: show-pending .16s .15s both; }
.canvas-state.pending strong { font: 500 13px 'Microsoft YaHei', sans-serif; }
.loading-orbit { animation: spin .9s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
@keyframes show-pending { from { opacity: 0; } to { opacity: 1; } }
@media (max-width: 940px) {
  .top-actions .settings-toggle { display: inline-flex; }
  .canvas-controls .branches-toggle { display: inline-flex; pointer-events: auto; background: #fffffcf5; border: 1px solid var(--line); box-shadow: var(--float-shadow); }
}
@container (max-width: 850px) {
  .canvas-top { padding: 16px; }
  .canvas-footnote { gap: 14px; padding-inline: 16px; }
  .canvas-footnote .interaction-hint, .canvas-context { display: none; }
  .canvas-footnote { justify-content: center; }
  .status-card { gap: 10px; }
  .status-card strong { font-size: 20px; }
  .canvas-stats { padding-left: 10px; }
  .minimap { right: 16px; top: 60px; }
}
@container (max-width: 600px) {
  .canvas-top { padding: 13px 12px 15px; gap: 4px; }
  .status-card { display: grid; gap: 2px; padding-left: 2px; }
  .canvas-stats { font-size: 12px; padding: 0; border: 0; }
  .direction-switch button span { display: none; }
  .direction-switch button { padding: 0 8px; }
  .top-actions { gap: 6px; }
  .generation-axis button { left: 6px; padding: 0 3px; gap: 4px; min-width: 42px; font-size: 12px; }
  .generation-axis.horizontal button { top: 63px; }
  .canvas-controls { bottom: 51px; }
  .canvas-tools { padding: 4px; gap: 0; }
  .canvas-tools button { min-height: 37px; padding-inline: 8px; gap: 4px; font-size: 12px; }
  .canvas-tools .zoom-value { width: 48px; }
  .canvas-footnote { min-height: 34px; font-size: 11px; gap: 9px; padding: 8px 5px; }
  .canvas-footnote span { gap: 3px; }
  .legend-line { width: 13px; }
}
@container (max-width: 420px) {
  .canvas-tools button span { display: none; }
  .canvas-tools button { min-width: 41px; }
  .canvas-footnote:has(.crossing-legend) span:nth-child(-n+2) { display: none; }
}
@container (max-width: 354px) {
  .status-card strong { font-size: 16px; }
  .top-actions { gap: 3px; }
  .top-actions > button { width: 32px; min-height: 35px; }
  .direction-switch button { padding: 0 6px; }
  .canvas-footnote { gap: 6px; }
}
@media (max-height: 520px) {
  .canvas-footnote { display: none; }
  .canvas-controls { bottom: 8px; }
  .canvas-top { padding-block: 7px; }
  .canvas-stats { display: none; }
}
</style>
