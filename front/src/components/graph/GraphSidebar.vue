<template>
  <aside class="left-rail" :class="{ 'is-open': expanded }" aria-label="家谱浏览设置" @keydown.esc="expanded = false">
    <button v-if="expanded" class="rail-mask" aria-label="关闭浏览设置" @click="expanded = false"></button>
    <div class="observer">
      <button class="center-btn" title="更换中心人物" @click="activate('openCenter')">
        <span class="portrait">
          <img v-if="center?.avatar" :src="center.avatar" alt="" />
          <template v-else>{{ center?.name.slice(0, 1) || '谱' }}</template>
        </span>
        <span class="center-name"><small>中心人物</small><strong>{{ center?.name || '未选择' }}</strong></span>
        <ArrowLeftRight :size="16" /><span class="change-text">更换</span>
      </button>
      <button class="close-settings" aria-label="收起阅读设置" @click="expanded = false"><X :size="18" /></button>
    </div>
    <nav class="view-tabs" aria-label="族谱视图">
      <h3>族谱视图</h3>
      <button v-for="view in views" :key="view.id" :aria-pressed="modelValue === view.id"
        :title="view.hint" @click="activate('selectView', view.id)">
        <component :is="view.icon" :size="18" aria-hidden="true" />
        <span>{{ view.name }}</span>
        <ChevronRight v-if="modelValue === view.id" class="current-arrow" :size="15" />
      </button>
    </nav>
    <div class="rail-options">
      <div v-if="overview" class="branch-browser">
        <h3>家族支系 <span>{{ overview.branches.length }} 支</span></h3>
        <div class="reading-switch" role="group" aria-label="全景支系展开范围">
          <button :aria-pressed="overview.expandedBranchIds.length === 0" @click="$emit('collapseAll')">收起全部</button>
          <button :aria-pressed="overview.expandedBranchIds.length === overview.branches.length" @click="$emit('expandAll')">展开全部</button>
        </div>
        <p class="branch-count">已展开 {{ overview.visiblePersonCount }} 位 · 收起 {{ overview.collapsedPersonCount }} 位</p>
        <input v-model.trim="branchQuery" type="search" aria-label="查找支系成员" placeholder="输入姓名查找支系" />
        <div class="branch-options" aria-label="家族支系列表">
          <button v-for="branch in filteredBranches" :key="branch.id" :data-branch-id="branch.id"
            :aria-expanded="overview.expandedBranchIds.includes(branch.id)" @click="$emit('toggleBranch', branch.id)">
            <component :is="overview.expandedBranchIds.includes(branch.id) ? Minus : Plus" :size="15" />
            <span>{{ branch.title.replace(/ · 家庭支系$/, '') }}</span><small>{{ branch.personCount }}人</small>
          </button>
          <p v-if="!filteredBranches.length">未找到对应支系</p>
        </div>
        <button v-if="center" class="context-button" @click="activate(centerScope ? 'selectView' : 'centerScope', 'overview')">
          <Focus :size="16" />{{ centerScope ? '查看全部家族' : '只看中心九族' }}
        </button>
      </div>
      <h3>阅读方式</h3>
      <div class="reading-switch" role="group" aria-label="家谱关系范围">
        <button :aria-pressed="!paternal" :disabled="loading" @click="$emit('changeMode', 'family')">完整家谱</button>
        <button :aria-pressed="paternal" :disabled="loading" @click="$emit('changeMode', 'paternal')">父系阅读</button>
      </div>
      <div v-if="paternal" class="depth-controls paternal-controls">
        <label>父系上溯范围<select v-model.number="paternalAncestor" :disabled="loading" @change="$emit('refresh')"><option v-for="depth in 5" :key="depth" :value="depth">{{ depth }} 代</option></select></label>
        <label>展开父系旁支<select v-model.number="paternalBranch" :disabled="loading" @change="$emit('refresh')"><option v-for="depth in [0,1,2,3]" :key="depth" :value="depth">{{ depth ? depth + ' 层' : '只看近亲' }}</option></select></label>
      </div>
      <div v-else-if="modelValue === 'mainline'" class="depth-controls">
        <label>向上追溯<select v-model.number="ancestor" :disabled="loading" @change="$emit('refresh')"><option v-for="depth in 5" :key="depth" :value="depth">{{ depth }} 代</option></select></label>
        <label>向下展开<select v-model.number="descendant" :disabled="loading" @change="$emit('refresh')"><option v-for="depth in 5" :key="depth" :value="depth">{{ depth }} 代</option></select></label>
      </div>
      <label v-else-if="modelValue !== 'overview'" class="single-depth">展示代数<select v-model.number="branch" :disabled="loading" @change="$emit('refresh')"><option v-for="depth in 6" :key="depth" :value="depth">{{ depth }} 代</option></select></label>
      <p v-if="paternal" class="reading-note">绿框标出已确认的生父主干，保留配偶和子女。<template v-if="paternalInfo">主干 {{ paternalInfo.core_person_ids.length }} 人，暂收起 {{ paternalInfo.omitted_person_count }} 人。</template></p>
      <div v-if="hasSpouse || hasFamily" class="context-actions">
        <button v-if="hasSpouse" class="context-button" @click="activate('parameters', 'spouse')">
          <HeartHandshake :size="16" /><span>{{ spouseName ? '配偶 · ' + spouseName : '选择配偶 / 伴侣' }}</span><ChevronRight :size="15" />
        </button>
        <button v-if="hasFamily" class="context-button" @click="activate('parameters', 'family')">
          <GitBranch :size="16" /><span>选择家庭分支</span><ChevronRight :size="15" />
        </button>
      </div>
    </div>
    <div class="navigation-actions">
      <button :disabled="!canBack || loading" @click="activate('back')"><History :size="16" />上一位</button>
      <button :disabled="loading" @click="activate('refresh')"><RefreshCw :size="15" />刷新家谱</button>
    </div>
  </aside>
</template>

<script setup>
/** 桌面以侧栏切图，小屏保留五个视图入口，把低频设置收进抽屉。 */
import { computed, ref } from 'vue'
import { ArrowLeftRight, ChevronRight, Focus, GitBranch, GitFork, GitMerge, HeartHandshake, History, Minus, Network, Plus, RefreshCw, Trees, X } from '@lucide/vue'
import { matchesPersonSearch } from '../../utils/personSearch'

const props = defineProps({
  modelValue: { type: String, required: true },
  center: Object,
  loading: Boolean,
  canBack: Boolean,
  hasSpouse: Boolean,
  spouseName: String,
  hasFamily: Boolean,
  paternal: Boolean,
  paternalInfo: Object,
  overview: Object,
  centerScope: Boolean,
  people: { type: Array, required: true }
})
const emit = defineEmits(['selectView', 'openCenter', 'parameters', 'back', 'refresh', 'centerScope', 'changeMode', 'toggleBranch', 'collapseAll', 'expandAll'])
const expanded = defineModel('expanded', { type: Boolean })
const ancestor = defineModel('ancestor', { type: Number })
const descendant = defineModel('descendant', { type: Number })
const branch = defineModel('branch', { type: Number })
const paternalAncestor = defineModel('paternalAncestor', { type: Number })
const paternalBranch = defineModel('paternalBranch', { type: Number })
const branchQuery = ref('')
const views = [
  { id: 'mainline', name: '本家主线', hint: '查看中心人物的祖先和后代', icon: Network },
  { id: 'inlaw', name: '姻亲谱系', hint: '查看配偶的原生家庭', icon: HeartHandshake },
  { id: 'bridge', name: '联姻桥接', hint: '查看婚姻双方的原生家庭', icon: GitMerge },
  { id: 'branch', name: '后代分支', hint: '从人物或家庭向下展开', icon: GitFork },
  { id: 'overview', name: '家族全景', hint: '查看家族支系和跨支关系', icon: Trees }
]

/** 收起的成员仍可通过姓名和拼音找到其唯一支系。 */
const filteredBranches = computed(() => {
  const branches = props.overview.branches
  if (!branchQuery.value) return branches
  const ids = new Set(props.people.filter(person => matchesPersonSearch(person, branchQuery.value)).map(person => person.id))
  return branches.filter(branch => branch.title.includes(branchQuery.value) || branch.personIds.some(id => ids.has(id)))
})

/** 导航或打开参数弹窗时，先收起窄屏设置。 */
function activate(action, arg) {
  expanded.value = false
  emit(action, arg)
}
</script>

<style scoped>
.left-rail { display: flex; flex-direction: column; min-height: 0; overflow-y: auto; scrollbar-width: thin; background: #fffefa; border-right: 1px solid var(--line); }
.rail-mask, .close-settings { display: none; }
button { display: flex; align-items: center; gap: 10px; min-width: 0; padding: 0; border: 0; background: transparent; color: #415b53; font-size: 14px; text-align: left; border-radius: 8px; }
button:not(:disabled):hover { background: #eef4ef; color: var(--green); }
button:disabled { opacity: .48; }
.observer { display: flex; margin: 22px 17px 0; }
.center-btn { width: 100%; gap: 7px; min-height: 74px; padding: 12px; background: #f0f5f0; border: 1px solid #dbe7de; border-radius: 12px; font-size: 12px; color: var(--green); }
.center-btn:hover { border-color: #9ab9aa; }
.portrait { display: grid; place-items: center; flex: none; width: 43px; height: 43px; overflow: hidden; background: #dfebe2; color: #23594c; border: 1px solid #adc8b7; outline: 1px solid #fffc; outline-offset: -4px; border-radius: 50%; font: 700 22px var(--serif); }
.portrait img { width: 100%; height: 100%; object-fit: cover; }
.center-name { flex: 1; min-width: 0; margin-left: 4px; }
.center-name small { display: block; margin-bottom: 5px; font-size: 12px; color: var(--muted); }
.center-name strong { display: block; font-size: 16px; color: var(--ink); text-overflow: ellipsis; overflow: hidden; white-space: nowrap; }
h3 { display: flex; align-items: center; justify-content: space-between; margin: 0 0 13px; color: #667871; font-size: 13px; font-weight: 500; letter-spacing: .06em; }
.view-tabs { margin: 24px 16px 0; }
.view-tabs h3 { padding-left: 10px; }
.view-tabs button { padding: 0 14px; width: 100%; min-height: 43px; margin: 3px 0; gap: 13px; font-size: 15px; }
.view-tabs button[aria-pressed=true] { color: var(--green); background: #e1eee7; font-weight: 650; }
.current-arrow, .context-button svg:last-child { margin-left: auto; }
.rail-options { margin: 17px 21px 24px; padding-top: 21px; border-top: 1px solid var(--line); }
.reading-switch { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); padding: 3px; gap: 3px; background: #eef1ec; border-radius: 9px; }
.reading-switch button { justify-content: center; min-height: 33px; color: var(--muted); border-radius: 7px; font-size: 13px; }
.reading-switch button[aria-pressed=true] { color: #fff; background: var(--green); font-weight: 500; }
.depth-controls { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 18px; }
label { display: grid; min-width: 0; gap: 8px; font-size: 13px; color: var(--muted); }
select, input { min-width: 0; width: 100%; padding: 8px; font-size: 13px; min-height: 37px; border: 1px solid #d6dfd8; background: white; color: var(--ink); border-radius: 7px; }
select { cursor: pointer; }
select:hover { border-color: #7c9f90; }
.single-depth { margin-top: 16px; grid-template-columns: 1fr 1fr; align-items: center; }
.context-actions { margin-top: 16px; }
.context-button { padding: 10px 6px; width: 100%; font-size: 13px; color: var(--green); }
.context-button span { min-width: 0; overflow-wrap: anywhere; }
.navigation-actions { display: flex; align-items: center; justify-content: space-between; gap: 4px; margin-top: auto; padding: 12px 14px; border-top: 1px solid var(--line); }
.navigation-actions button { padding: 10px 9px; gap: 6px; font-size: 13px; }
.branch-browser { border-bottom: 1px solid var(--line); margin-bottom: 17px; padding-bottom: 10px; }
.branch-count, .reading-note, .branch-options p { font-size: 12px; color: var(--muted); line-height: 1.65; }
.branch-options { display: grid; gap: 3px; max-height: 212px; overflow-y: auto; margin: 9px -4px; }
.branch-options button { padding: 9px 5px; gap: 5px; font-size: 13px; }
.branch-options button[aria-expanded=true] { color: var(--green); background: #e8f2eb; }
.branch-options span { overflow-wrap: anywhere; }
.branch-options small { flex-shrink: 0; font-size: 12px; margin-left: auto; color: #6a796f; }
@media (max-height: 840px) {
  .observer { margin-top: 14px; }
  .center-btn { min-height: 64px; padding: 9px; }
  .view-tabs { margin-top: 17px; }
  .view-tabs button { min-height: 37px; }
  h3 { margin-bottom: 8px; }
  .rail-options { margin-block: 11px 15px; padding-top: 15px; }
  .depth-controls, .context-actions { margin-top: 12px; }
  .navigation-actions { padding-block: 6px; }
}
@media (max-width: 1020px) { .change-text { display: none; } .rail-options { margin-inline: 15px; } }
@media (max-width: 940px) {
  .left-rail { display: contents; }
  .observer, .rail-options, .navigation-actions, .view-tabs h3, .view-tabs button svg { display: none; }
  .view-tabs { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); margin: 0; padding: 0 8px; background: #fffefa; border-bottom: 1px solid var(--line); }
  .view-tabs button { justify-content: center; padding: 0; font-size: clamp(12px, 3.3vw, 14px); min-height: 44px; margin: 0; border-radius: 0; }
  .view-tabs button[aria-pressed=true] { background: transparent; box-shadow: inset 0 -2px var(--green); }
  .is-open .rail-mask { display: block; position: fixed; z-index: 40; inset: 0; border-radius: 0; background: #152f2850; }
  .is-open .rail-mask:hover { background: #152f2850; }
  .is-open .observer, .is-open .rail-options, .is-open .navigation-actions { position: fixed; z-index: 41; left: 0; margin: 0; width: min(330px, 92vw); padding: 16px 20px; background: #fffefa; }
  .is-open .observer { top: 0; height: 94px; display: flex; gap: 12px; align-items: center; }
  .close-settings { display: flex; min-height: 40px; padding: 8px; }
  .is-open .rail-options { top: 94px; bottom: 76px; display: block; overflow-y: auto; }
  .is-open .navigation-actions { bottom: 0; display: flex; height: 76px; }
  .reading-switch button, .context-button { min-height: 42px; }
  .reading-switch button, .context-button, select, label { font-size: 14px; }
}
@media (max-width: 350px) { .view-tabs { padding: 0 3px; } }
</style>
