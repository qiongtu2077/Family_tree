<template>
  <div class="family-graph-view" :class="{ 'focus-reading': focused }">
    <GraphToolbar v-show="!focused" :search-keyword="interactions.searchKeyword.value"
      :matches="interactions.searchResults.value" :searched="searchHasRun" :visible-ids="visibleIds"
      :is-admin="isAdmin" :auth-enabled="authEnabled"
      @update:search-keyword="changeSearch" @search="handleSearch" @dismiss="dismissSearch"
      @focus="focusPerson" @inspect="inspectPerson" @open-directory="openDirectory()"
      @open-relation="openRelationPanel" @open-admin="openAdminPanel" @open-manage="manageOpen = true"
      @open-requests="requestsOpen = true" @open-profile="openOwnProfile" @logout="$emit('logout')" />

    <main class="workspace">
      <GraphSidebar v-show="!focused || settingsOpen" v-model:expanded="settingsOpen"
        v-model:ancestor="ancestorDepth" v-model:descendant="descendantDepth" v-model:branch="branchDepth"
        v-model:paternal-ancestor="paternalAncestorDepth" v-model:paternal-branch="paternalBranchDepth"
        :model-value="interactions.selectedView.value" :center="data.centerContext.value?.person"
        :people="data.people.value" :can-back="centerHistory.length > 1" :loading="data.isLoading.value"
        :has-spouse="Boolean(spouseOptions.length)" :has-family="Boolean(familyOptions.length)"
        :spouse-name="selectedSpouseOption?.person.name" :paternal="readingMode === 'paternal'"
        :paternal-info="displayGraph.paternal_context" :overview="overviewInfo" :center-scope="overviewScope !== 'all'"
        @open-center="openCenterModal()" @select-view="requestView" @change-mode="changeReadingMode"
        @parameters="chooseParameters" @back="goBackCenter" @refresh="refreshView" @center-scope="showCenterScope"
        @expand-all="expandAllBranches" @collapse-all="collapseAllBranches" @toggle-branch="toggleOverviewBranch" />

      <FamilyGraphCanvas ref="canvasRef" :graph="displayGraph" :direction="layoutDirection"
        :title="readingMode === 'paternal' ? '父系阅读图' : currentViewLabel" :context="currentContextHint"
        :focused="focused" :is-loading="data.isLoading.value" :has-people="Boolean(data.people.value.length)" :can-manage="isAdmin"
        :center-person-id="data.centerPersonId.value" :selected-person-id="interactions.selectedPersonId.value"
        @select-person="selectPerson" @select-capsule="handleCapsuleClick" @toggle-branch="toggleOverviewBranch"
        @direction="changeDirection" @generation="openDirectory" @settings="settingsOpen = true"
        @toggle-focus="toggleFocus" @rendered="handleRendered" @choose-center="openCenterModal()" @manage="manageOpen = true">
        <template #notice>
          <div v-if="data.errorMessage.value || displayGraph.warnings.length" class="graph-notices">
            <div v-if="data.errorMessage.value" class="error-card" role="alert">
              <span>{{ data.errorMessage.value }}</span><button aria-label="关闭错误提示" @click="data.errorMessage.value = ''"><X :size="16" /></button>
            </div>
            <details v-if="displayGraph.warnings.length" class="warning-card">
              <summary>视图提示 · {{ displayGraph.warnings.length }}</summary>
              <p v-for="warning in displayGraph.warnings" :key="warning">{{ warning }}</p>
            </details>
          </div>
        </template>
      </FamilyGraphCanvas>
      <Transition name="sheet">
        <PersonDetailDrawer v-if="interactions.selectedPerson.value" :person="interactions.selectedPerson.value"
          :class="{ 'dock-left': drawerLeft }" :loading="loadingPerson" :in-graph="visibleIds.has(interactions.selectedPersonId.value)" @close="interactions.clearSelection"
          @focus="focusPerson" @inspect="inspectPerson" @open-relation="openRelationPanel" @edit="editPersonProfile" />
      </Transition>
    </main>

    <PeopleDirectory v-if="directoryOpen" :people="data.people.value" :visible-ids="visibleIds"
      :initial-keyword="directoryGroup ? '' : interactions.searchKeyword.value" :generation="directoryGroup"
      @inspect="inspectPerson" @focus="focusPerson" @close="directoryOpen = false" />
    <RelationPathPanel :open="interactions.isRelationPanelOpen.value" :people="data.people.value" :initial-person="interactions.selectedPerson.value || data.centerContext.value?.person" :query-relation="data.loadRelationPath" @inspect="inspectPerson" @close="interactions.isRelationPanelOpen.value = false" />
    <GraphIssuePanel :open="interactions.isAdminPanelOpen.value" :issues="data.issues.value" @close="interactions.isAdminPanelOpen.value = false" @refresh="loadIssues" />
    <FamilyDataManager v-if="isAdmin" :open="manageOpen" @close="manageOpen = false" @changed="refreshAfterChanges" @view="focusPerson" />
    <RegistrationRequests v-if="isAdmin" :open="requestsOpen" @close="requestsOpen = false" />
    <ProfileEditor :open="profileOpen" :current-user="currentUser" :person-id="profilePersonId" @close="profileOpen = false" @changed="refreshAfterChanges" />
    <CenterPersonModal :keyword="centerKeyword" :open="centerModalOpen" :busy="changingCenter" :error="data.errorMessage.value"
      mode="center" :options="centerCandidates" :selected-id="selectedCenterCandidate?.id || ''"
      @update:keyword="filterCenterPeople" @search="searchCenterPeople" @select="selectedCenterCandidate = $event"
      @confirm="confirmCenterPerson" @cancel="centerModalOpen = false" />
    <CenterPersonModal :open="parameterModalOpen" :mode="parameterMode" :options="parameterOptions" :selected-id="selectedParameterId" @select="selectedParameterOption = $event" @confirm="confirmParameterSelection" @cancel="parameterModalOpen = false" />
  </div>
</template>

<script setup>
/** 族谱工作区：组织五图、中心导航、查看范围和资料维护。 */
import { computed, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { X } from '@lucide/vue'
import GraphSidebar from '../components/graph/GraphSidebar.vue'
import PeopleDirectory from '../components/graph/PeopleDirectory.vue'
import GraphIssuePanel from '../components/admin/GraphIssuePanel.vue'
import FamilyDataManager from '../components/admin/FamilyDataManager.vue'
import RegistrationRequests from '../components/admin/RegistrationRequests.vue'
import ProfileEditor from '../components/ProfileEditor.vue'
import CenterPersonModal from '../components/graph/CenterPersonModal.vue'
import FamilyGraphCanvas from '../components/graph/FamilyGraphCanvas.vue'
import GraphToolbar from '../components/graph/GraphToolbar.vue'
import PersonDetailDrawer from '../components/graph/PersonDetailDrawer.vue'
import RelationPathPanel from '../components/graph/RelationPathPanel.vue'
import { useGraphData } from '../composables/useGraphData'
import { useGraphInteractions } from '../composables/useGraphInteractions'
import { getPersonDetail } from '../api/genealogy'
import { projectOverviewBranches } from '../graph/overviewBranches'
import { createPaternalProjection } from '../graph/paternalProjection'
import { matchesPersonSearch } from '../utils/personSearch'

const props = defineProps({ currentUser: { type: Object, default: null }, isAdmin: { type: Boolean, default: false }, authEnabled: { type: Boolean, default: true } })
defineEmits(['logout'])
const data = useGraphData()
const interactions = useGraphInteractions(data)
const canvasRef = ref(null)
const focused = ref(false)
const settingsOpen = ref(false)
const drawerLeft = ref(false)
const loadingPerson = ref(false)
const directoryOpen = ref(false)
const directoryGroup = shallowRef(null)
const visibleIds = shallowRef(new Set())
let pendingLocation = null
const ancestorDepth = ref(2)
const descendantDepth = ref(2)
const branchDepth = ref(3)
const overviewScope = ref('all')
const readingMode = ref('family')
const layoutDirection = ref(localStorage.getItem('familytree:layoutDirection') === 'horizontal' ? 'horizontal' : 'vertical')
const paternalAncestorDepth = ref(5)
const paternalBranchDepth = ref(0)
const depthSettings = [ancestorDepth, descendantDepth, branchDepth, paternalAncestorDepth, paternalBranchDepth]
let appliedDepths = depthSettings.map(setting => setting.value)
const expandedBranches = ref([])
const manageOpen = ref(false)
const requestsOpen = ref(false)
const profileOpen = ref(false)
const profilePersonId = ref(null)
const searchHasRun = ref(false)
const centerModalOpen = ref(false)
const centerKeyword = ref('')
const changingCenter = ref(false)
let candidateRequest = 0
const centerCandidates = ref([])
const selectedCenterCandidate = ref(null)
const centerHistory = ref([])
const parameterModalOpen = ref(false)
const parameterMode = ref('spouse')
const pendingView = ref('mainline')
const selectedParameterOption = ref(null)
const selectedSpouseOption = ref(null)
const selectedFamilyOption = ref(null)
let viewRequest = 0
let centerRequest = 0
let searchRequest = 0
let personRequest = 0
let hasOpenedPaternal = false

const labels = { mainline: '本家主线图', inlaw: '姻亲谱系图', bridge: '联姻桥接图', branch: '后代分支图', overview: '家族全景图' }
const currentViewLabel = computed(() => labels[interactions.selectedView.value])
const spouseOptions = computed(() => data.centerContext.value?.available_spouses || [])
const familyOptions = computed(() => data.centerContext.value?.available_family_units || [])
const parameterOptions = computed(() => parameterMode.value === 'family' ? familyOptions.value : spouseOptions.value)
const displayGraph = computed(() => {
  const graph = data.graph.value
  if (graph.view_mode === 'overview') return projectOverviewBranches({ ...graph, center_person_id: data.centerPersonId.value }, expandedBranches.value)
  if (readingMode.value === 'paternal' && graph.view_mode === 'mainline' && graph.nodes.some(node => node.id === data.centerPersonId.value)) {
    return createPaternalProjection(graph, data.centerPersonId.value, { sideBranchDepth: paternalBranchDepth.value, maxAncestorDepth: paternalAncestorDepth.value })
  }
  return graph
})
const overviewInfo = computed(() => displayGraph.value.overview_branches || null)
const selectedParameterId = computed(() => {
  const option = selectedParameterOption.value
  if (!option) return ''
  return parameterMode.value === 'family' ? option.family_unit_id : JSON.stringify([option.person.id, option.family_unit_id])
})
const currentContextHint = computed(() => {
  if (interactions.selectedView.value === 'overview') return overviewScope.value === 'all' ? '完整家族关系' : '中心人物亲缘范围'
  if (interactions.selectedView.value === 'inlaw' || interactions.selectedView.value === 'bridge') return selectedSpouseOption.value ? `与 ${selectedSpouseOption.value.person.name} 的家庭连接` : ''
  return displayGraph.value.hidden_relation_count ? '旁支约 ' + displayGraph.value.hidden_relation_count + ' 人' : ''
})

// --- 视图和支系 --- //

/** 进入专注模式不改变数据范围或当前倍率。 */
function toggleFocus() {
  settingsOpen.value = false
  focused.value = !focused.value
}

/** 优先关闭正在操作的内层面板，编辑框和独立模态框自行处理键盘。 */
function handleEscape(event) {
  if (event.key !== 'Escape' || event.defaultPrevented || event.isComposing || document.querySelector('[aria-modal="true"]')) return
  if (event.target.closest('input, select, textarea, .graph-toolbar')) return
  if (settingsOpen.value) settingsOpen.value = false
  else if (interactions.selectedPerson.value) interactions.clearSelection()
  else if (focused.value) toggleFocus()
}


/** 将关系范围与世代方向分开；父系首次进入时使用纵向阅读。 */
async function changeReadingMode(mode) {
  if (mode === readingMode.value) return
  const previous = readingMode.value
  const previousDirection = layoutDirection.value
  const hadOpenedPaternal = hasOpenedPaternal
  const request = viewRequest + 1
  readingMode.value = mode
  if (mode === 'paternal' && !hasOpenedPaternal) { changeDirection('vertical'); hasOpenedPaternal = true }
  const loaded = await requestView('mainline')
  if (!loaded && request === viewRequest && !centerModalOpen.value) {
    readingMode.value = previous
    hasOpenedPaternal = hadOpenedPaternal
    changeDirection(previousDirection)
  }
}

/** 保存阅读方向，横向布局仍保持姓名正向。 */
function changeDirection(direction) {
  layoutDirection.value = direction
  localStorage.setItem('familytree:layoutDirection', direction)
}

/** 每次都由原始全景投影展开或收起一个支系，不重复聚合已投影的数据。 */
function toggleOverviewBranch(branchId) {
  expandedBranches.value = expandedBranches.value.includes(branchId) ? expandedBranches.value.filter(id => id !== branchId) : [...expandedBranches.value, branchId]
  interactions.clearSelection()
}

/** 一次展开当前范围内所有人物及原始关系。 */
function expandAllBranches() { expandedBranches.value = overviewInfo.value.branches.map(branch => branch.id); interactions.clearSelection() }

/** 回到支系摘要地图，人物和家庭事实仍保存在原始图谱中。 */
function collapseAllBranches() { expandedBranches.value = []; interactions.clearSelection() }

// --- 查找、定位与中心人物 --- //

/** 编辑查询词时清除上一次搜索的候选。 */
function changeSearch(value) {
  interactions.searchKeyword.value = value
  dismissSearch()
}

/** 忽略已收起面板对应的后到响应。 */
function dismissSearch() {
  searchRequest += 1
  searchHasRun.value = false
}

/** 打开全族名册或代际标尺指定的一组真实人物。 */
function openDirectory(group = null) {
  directoryGroup.value = group
  directoryOpen.value = true
}

/** 画布布局完成后再定位刚展开的人物，避免把支系摘要当作真人。 */
function handleRendered(ids) {
  visibleIds.value = new Set(ids)
  if (pendingLocation && pendingLocation === interactions.selectedPersonId.value) {
    canvasRef.value.locatePerson(pendingLocation, { withDrawer: true })
  }
  pendingLocation = null
}

/** 名册和近亲跳转不更改浏览中心；全景只展开目标所在的支系。 */
function inspectPerson(person) {
  directoryOpen.value = false
  pendingLocation = null
  const summary = overviewInfo.value?.personBranchIds[person.id]
  if (summary && !overviewInfo.value.expandedBranchIds.includes(summary)) {
    pendingLocation = person.id
    expandedBranches.value = [...expandedBranches.value, summary]
  } else if (visibleIds.value.has(person.id)) {
    canvasRef.value.locatePerson(person.id, { withDrawer: true })
  }
  selectPerson(person)
}

/** 搜索人物并只保留最新关键词的结果。 */
async function handleSearch() {
  const request = ++searchRequest
  try {
    const results = await data.searchPeople(interactions.searchKeyword.value)
    if (request !== searchRequest) return
    interactions.searchResults.value = results
    searchHasRun.value = Boolean(interactions.searchKeyword.value.trim())
  } catch (error) { if (request === searchRequest) showError(error) }
}

/** 展示已有名册并预选当前中心人物。 */
function openCenterModal(view = 'mainline') {
  data.errorMessage.value = ''
  pendingView.value = view
  selectedCenterCandidate.value = data.centerContext.value?.person || null
  filterCenterPeople('')
  centerModalOpen.value = true
}

/** 输入时先用完整名册即时过滤，清空关键词时恢复全部可选择的人物。 */
function filterCenterPeople(value) {
  candidateRequest += 1
  centerKeyword.value = value
  centerCandidates.value = data.people.value.filter(person => matchesPersonSearch(person, value))
}

/** 显式搜索补充最新候选；保留已读名册中超出接口单页上限的匹配项。 */
async function searchCenterPeople() {
  const request = ++candidateRequest
  if (!centerKeyword.value.trim()) return
  try {
    const remote = await data.searchCenterCandidates(centerKeyword.value)
    if (request !== candidateRequest || !centerModalOpen.value) return
    const ids = new Set(remote.map(person => person.id))
    centerCandidates.value = [...remote, ...centerCandidates.value.filter(person => !ids.has(person.id))]
  } catch (error) {
    if (request === candidateRequest && centerModalOpen.value) showError(error)
  }
}

/** 确认人物后再关闭选择弹窗，保留接口失败时的可恢复入口。 */
async function confirmCenterPerson() {
  if (!selectedCenterCandidate.value || changingCenter.value) return
  const view = pendingView.value
  changingCenter.value = true
  try {
    if (await applyCenterPerson(selectedCenterCandidate.value.id)) {
      centerModalOpen.value = false
      if (view !== 'mainline') await requestView(view)
    }
  } finally {
    changingCenter.value = false
  }
}

/** 将指定人物设为中心，并保留浏览历史。 */
async function applyCenterPerson(personId, targetView = 'mainline', recordHistory = true) {
  const request = ++centerRequest
  const previousContext = data.centerContext.value
  const previousId = data.centerPersonId.value
  const previousSpouse = selectedSpouseOption.value
  const previousFamily = selectedFamilyOption.value
  const previousParameter = selectedParameterOption.value
  const context = await data.loadCenterContext(personId)
  if (request !== centerRequest) return false
  if (!context) {
    data.centerContext.value = previousContext
    data.centerPersonId.value = previousId
    return false
  }
  selectedSpouseOption.value = null
  selectedFamilyOption.value = null
  selectedParameterOption.value = null
  interactions.clearSelection()
  const targetRequest = viewRequest + 1
  const loaded = await requestView(targetView)
  if (request !== centerRequest || targetRequest !== viewRequest) return false
  if (!loaded && !parameterModalOpen.value) {
    data.centerContext.value = previousContext
    data.centerPersonId.value = previousId
    selectedSpouseOption.value = previousSpouse
    selectedFamilyOption.value = previousFamily
    selectedParameterOption.value = previousParameter
    return false
  }
  localStorage.setItem('familytree:centerPersonId', personId)
  if (recordHistory && centerHistory.value.at(-1)?.id !== personId) centerHistory.value.push(context.person)
  return loaded || parameterModalOpen.value
}

/** 从搜索或人物详情开始新的中心浏览。 */
async function focusPerson(personId) {
  directoryOpen.value = false
  pendingLocation = null
  if (await applyCenterPerson(personId)) { interactions.searchResults.value = []; searchHasRun.value = false }
}

/** 回到上一位浏览过的中心人物。 */
async function goBackCenter() {
  if (centerHistory.value.length < 2) return
  const previous = centerHistory.value.at(-2)
  if (await applyCenterPerson(previous.id, 'mainline', false)) centerHistory.value.pop()
}

// --- 五图与参数 --- //

/** 确定参数后加载视图，失败保留原有图谱与可恢复提示。 */
async function requestView(view) {
  const request = ++viewRequest
  const centerId = data.centerPersonId.value
  if (view !== 'overview' && !centerId) { openCenterModal(view); return false }
  data.errorMessage.value = ''
  if ((view === 'inlaw' || view === 'bridge') && !selectedSpouseOption.value) {
    if (spouseOptions.value.length === 1) selectedSpouseOption.value = spouseOptions.value[0]
    else if (spouseOptions.value.length) { openParameterModal('spouse', view); return false }
    else { data.errorMessage.value = '这位人物尚未录入配偶或伴侣关系。'; return false }
  }
  if (view === 'branch' && !selectedFamilyOption.value) {
    if (familyOptions.value.length === 1) selectedFamilyOption.value = familyOptions.value[0]
    else if (familyOptions.value.length > 1) { openParameterModal('family', view); return false }
  }
  let graph = null
  if (view === 'mainline') graph = readingMode.value === 'paternal'
    ? await data.loadPaternalGraph(centerId, paternalAncestorDepth.value, paternalBranchDepth.value)
    : await data.loadMainlineGraph(centerId, ancestorDepth.value, descendantDepth.value)
  else if (view === 'inlaw') graph = await data.loadInlawGraph(centerId, selectedSpouseOption.value.person.id, branchDepth.value, selectedSpouseOption.value.family_unit_id)
  else if (view === 'bridge') graph = await data.loadBridgeGraph(centerId, selectedSpouseOption.value.person.id, Math.min(branchDepth.value, 6), selectedSpouseOption.value.family_unit_id)
  else if (view === 'branch') graph = await data.loadBranchGraph(selectedFamilyOption.value ? 'familyUnit' : 'person', selectedFamilyOption.value?.family_unit_id || centerId, branchDepth.value)
  else if (view === 'overview') graph = await data.loadOverviewGraph('all', 1000)
  if (request !== viewRequest || !graph || data.errorMessage.value) return false
  if (view === 'overview') overviewScope.value = 'all'
  if (view !== 'mainline') readingMode.value = 'family'
  appliedDepths = depthSettings.map(setting => setting.value)
  interactions.selectedView.value = view
  interactions.clearSelection()
  return true
}

/** 在当前视图重新读取数据，保留已选的配偶及家庭参数。 */
async function refreshView() {
  const request = viewRequest + 1
  const loaded = interactions.selectedView.value === 'overview' && overviewScope.value !== 'all'
    ? await showCenterScope()
    : await requestView(interactions.selectedView.value)
  // 选择器先由 v-model 更新；读取失败时恢复已实际载入的范围，避免用新范围切旧源图。
  if (!loaded && request === viewRequest) depthSettings.forEach((setting, index) => { setting.value = appliedDepths[index] })
  return loaded
}

/** 已在联姻桥接中切换配偶时保留桥接视图。 */
function chooseParameters(mode) {
  if (mode === 'family') openParameterModal(mode, 'branch')
  else openParameterModal(mode, interactions.selectedView.value === 'bridge' ? 'bridge' : 'inlaw')
}

/** 按业务类型展示配偶或家庭选择器。 */
function openParameterModal(mode, view) {
  parameterMode.value = mode
  pendingView.value = view
  selectedParameterOption.value = mode === 'spouse' ? selectedSpouseOption.value : selectedFamilyOption.value
  parameterModalOpen.value = true
}

/** 应用已选参数并加载目标视图。 */
async function confirmParameterSelection() {
  if (!selectedParameterOption.value) return
  const previousSpouse = selectedSpouseOption.value
  const previousFamily = selectedFamilyOption.value
  const request = viewRequest + 1
  if (parameterMode.value === 'spouse') selectedSpouseOption.value = selectedParameterOption.value
  else selectedFamilyOption.value = selectedParameterOption.value
  parameterModalOpen.value = false
  const loaded = await requestView(pendingView.value)
  if (!loaded && request === viewRequest) {
    selectedSpouseOption.value = previousSpouse
    selectedFamilyOption.value = previousFamily
  }
}

/** 在全景中展示中心人物的亲缘范围。 */
async function showCenterScope() {
  if (!data.centerPersonId.value) { openCenterModal(); return false }
  const request = ++viewRequest
  const scope = `center:${data.centerPersonId.value}`
  const graph = await data.loadOverviewGraph(scope, 1000)
  if (request !== viewRequest || !graph || data.errorMessage.value) return false
  overviewScope.value = scope
  readingMode.value = 'family'
  interactions.selectedView.value = 'overview'
  interactions.clearSelection()
  return true
}

/** 按后端已定义的折叠入口继续探索对应分支。 */
async function handleCapsuleClick(capsule) {
  const previousMode = readingMode.value
  const previousSpouse = selectedSpouseOption.value
  const previousFamily = selectedFamilyOption.value
  const request = viewRequest + 1
  readingMode.value = 'family'
  let loaded = false
  if (capsule.target_view === 'branch' && capsule.root_family_unit_id) {
    selectedFamilyOption.value = { family_unit_id: capsule.root_family_unit_id }
    loaded = await requestView('branch')
  } else if (capsule.target_view === 'inlaw' && capsule.owner_person_id) {
    const spouse = spouseOptions.value.find(option => option.person.id === capsule.owner_person_id)
    if (spouse) {
      selectedSpouseOption.value = spouse
      loaded = await requestView('inlaw')
    } else if (capsule.root_family_unit_id) {
      // 祖先或子女的配偶并非中心人物的配偶；按胶囊明确给定的原生家庭浏览。
      selectedFamilyOption.value = { family_unit_id: capsule.root_family_unit_id }
      loaded = await requestView('branch')
    } else data.errorMessage.value = '该原生家庭缺少可浏览的家庭入口。'
  } else if (capsule.target_view === 'mainline' && capsule.owner_person_id) loaded = await applyCenterPerson(capsule.owner_person_id)
  else if (capsule.target_view === 'overview') loaded = await showCenterScope()
  else data.errorMessage.value = '该分支缺少可浏览的目标人物或家庭。'
  if (!loaded && viewRequest <= request) {
    readingMode.value = previousMode
    selectedSpouseOption.value = previousSpouse
    selectedFamilyOption.value = previousFamily
  }
}

// --- 工具面板与资料刷新 --- //

/** 先展示已读人物，再补齐照片与当前会话的编辑权限。 */
async function selectPerson(person, onLeft = false) {
  const request = ++personRequest
  drawerLeft.value = onLeft
  loadingPerson.value = true
  interactions.selectPerson(person)
  try {
    const detail = await getPersonDetail(person.id)
    if (request === personRequest && interactions.selectedPersonId.value === person.id) interactions.selectPerson({ ...person, ...detail })
  } catch (error) {
    if (request === personRequest && interactions.selectedPersonId.value === person.id) showError(error)
  } finally {
    if (request === personRequest) loadingPerson.value = false
  }
}

/** 以已验证的本人或管理员权限打开人物资料编辑。 */
function editPersonProfile(person) { profilePersonId.value = person.id; profileOpen.value = true }

/** 从导航进入当前账号绑定的个人资料。 */
function openOwnProfile() { profilePersonId.value = null; profileOpen.value = true }

/** 保持当前人物作为关系查询的起点。 */
function openRelationPanel(person = null) {
  if (person?.id) interactions.selectPerson(person)
  interactions.isRelationPanelOpen.value = true
}

/** 读取诊断失败时在工作区展示可追踪的原因。 */
async function loadIssues() {
  try { await data.loadIssues() }
  catch (error) { showError(error) }
}

/** 打开管理员图谱诊断面板。 */
async function openAdminPanel() { interactions.isAdminPanelOpen.value = true; await loadIssues() }

/** 更新资料后重建上下文，删除当前人物则回到选择入口。 */
async function refreshAfterChanges() {
  const selectedId = interactions.selectedPersonId.value
  const spouse = selectedSpouseOption.value
  const family = selectedFamilyOption.value
  const wasCenterFamily = familyOptions.value.some(option => option.family_unit_id === family?.family_unit_id)
  await data.loadPeople()
  const personId = data.centerPersonId.value
  if (!personId || !data.people.value.some(person => person.id === personId)) {
    data.centerPersonId.value = null
    data.centerContext.value = null
    data.graph.value = { nodes: [], edges: [], warnings: [], view_mode: 'mainline', view_context: null }
    interactions.clearSelection()
    if (!manageOpen.value && data.people.value.length) openCenterModal()
    return
  }
  const context = await data.loadCenterContext(personId)
  if (!context) return
  // 资料更新不应让多婚用户每次都重新选家庭，也不能换到同一伴侣的其他家庭。
  selectedSpouseOption.value = spouseOptions.value.find(option =>
    option.person.id === spouse?.person.id && option.family_unit_id === spouse.family_unit_id) || null
  selectedFamilyOption.value = wasCenterFamily
    ? familyOptions.value.find(option => option.family_unit_id === family.family_unit_id) || null
    : family
  const view = interactions.selectedView.value
  const removedRoot = (['inlaw', 'bridge'].includes(view) && !selectedSpouseOption.value) ||
    (view === 'branch' && wasCenterFamily && !selectedFamilyOption.value)
  const loaded = removedRoot ? await requestView('mainline') : await refreshView()
  const selected = data.people.value.find(person => person.id === selectedId)
  if (loaded && selected) await selectPerson(selected, drawerLeft.value)
}

/** 从已确认的接口错误结构提取可显示的错误信息。 */
function showError(error) { data.errorMessage.value = error.response?.data?.detail || error.message }

/** 加载真实名册并恢复有效中心人物，不在有绑定时弹出重复选择器。 */
onMounted(async () => {
  document.addEventListener('keydown', handleEscape)
  await data.loadPeople()
  const stored = localStorage.getItem('familytree:centerPersonId')
  const bound = props.currentUser?.person_id
  const candidate = [stored, bound].find(id => id && data.people.value.some(person => person.id === id))
  if (candidate) await applyCenterPerson(candidate)
  else if (data.people.value.length) openCenterModal()
})
onBeforeUnmount(() => document.removeEventListener('keydown', handleEscape))
</script>

<style scoped>
.family-graph-view { --rail-width: 250px; height: 100vh; height: 100dvh; min-height: 0; display: grid; grid-template-rows: auto minmax(0, 1fr); grid-template-columns: minmax(0, 1fr); background: var(--paper); }
.workspace { min-height: 0; position: relative; display: grid; grid-template-columns: var(--rail-width) minmax(0, 1fr); grid-template-rows: minmax(0, 1fr); }
.focus-reading { grid-template-rows: minmax(0, 1fr); }
.focus-reading .workspace { grid-template-columns: minmax(0, 1fr); grid-template-rows: minmax(0, 1fr); }
.focus-reading :deep(.view-tabs) { display: none; }
@media (min-width: 941px) {
  .dock-left { left: calc(var(--rail-width) + 19px); right: auto; }
  .focus-reading .dock-left { left: 19px; }
}
.graph-notices { position: absolute; left: 24px; top: 72px; max-width: min(390px, calc(100% - 48px)); display: grid; gap: 6px; font-size: 13px; line-height: 1.7; box-shadow: var(--float-shadow); }
.error-card, .warning-card { padding: 9px 13px; border: 1px solid #efd9d1; border-radius: 9px; background: #fff2ed; color: #913f30; overflow-wrap: anywhere; max-height: 38dvh; overflow-y: auto; }
.error-card { display: flex; align-items: center; gap: 8px; }
.error-card button { margin-left: auto; display: flex; border: 0; color: inherit; background: transparent; }
.warning-card { background: #fff9e9; color: #806034; border-color: #e4d2ae; }
summary { cursor: pointer; }
.warning-card p { margin-block: 5px; }
@media (max-width: 1250px) { .family-graph-view { --rail-width: 224px; } }
@media (max-width: 1020px) { .family-graph-view { --rail-width: 210px; } }
@media (max-width: 940px) {
  .workspace { grid-template-columns: minmax(0, 1fr); grid-template-rows: auto minmax(0, 1fr); }
  .graph-notices { left: 14px; max-width: calc(100% - 28px); }
}
@media (max-height: 520px) { .graph-notices { top: 48px; } }
</style>
