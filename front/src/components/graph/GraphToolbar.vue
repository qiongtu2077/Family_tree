<template>
  <header ref="toolbar" class="graph-toolbar" @keydown.esc="closePopups">
    <div class="brand-area">
      <img src="../../assets/family-seal.svg" alt="" width="38" height="38" />
      <h1>家族谱系</h1>
    </div>
    <div class="search-wrap" :class="{ expanded: searchOpen }">
      <button class="mobile-search" aria-label="打开人物搜索" @click="focusSearch"><Search :size="20" /></button>
      <form class="search-area" role="search" @submit.prevent="$emit('search')">
        <Search :size="18" aria-hidden="true" />
        <input ref="searchInput" :value="searchKeyword" type="search" aria-label="搜索人物姓名"
          placeholder="搜索姓名、拼音或首拼" autocomplete="off" @input="$emit('update:searchKeyword', $event.target.value)"
          @keydown.down.prevent="focusResult" />
        <kbd v-if="!searchKeyword">/</kbd>
        <button class="search-button" type="submit">搜索</button>
        <button class="mobile-dismiss" type="button" aria-label="关闭人物搜索" @click="closePopups"><X :size="18" /></button>
      </form>
      <Transition name="sheet">
        <div v-if="searched" ref="results" class="search-results">
          <div class="results-heading">
            <span role="status">{{ matches.length ? '找到 ' + matches.length + ' 位家人' : '未找到匹配的家人' }}</span>
            <button aria-label="收起搜索结果" @click="closePopups"><X :size="17" /></button>
          </div>
          <div v-for="person in matches" :key="person.id" class="search-row">
            <button class="match" @click="chooseResult(person, 'focus')">
              <strong>{{ person.name }}</strong><small>{{ person.birth_date?.slice(0, 4) || '生年未录' }} · 设为中心</small>
            </button>
            <button class="locate" @click="chooseResult(person, 'inspect')">
              <LocateFixed v-if="visibleIds.has(person.id)" :size="15" />{{ visibleIds.has(person.id) ? '图中定位' : '查看档案' }}
            </button>
          </div>
          <button class="all-people" @click="openTool('openDirectory')">在人物名册中筛选 <ArrowRight :size="15" /></button>
        </div>
      </Transition>
    </div>
    <div class="toolbar-actions">
      <button class="directory" aria-label="人物名册" title="人物名册" @click="openTool('openDirectory')"><BookOpen :size="18" /><span>人物名册</span></button>
      <button class="relation-btn" aria-label="关系路径" title="关系路径" @click="openTool('openRelation')"><Route :size="18" /><span>关系路径</span></button>
      <button class="more-toggle" aria-label="更多操作" :aria-expanded="moreOpen" @click="toggleMore"><Menu :size="21" /></button>
      <div class="account-tools" :class="{ expanded: moreOpen }">
        <button v-if="isAdmin" @click="openTool('openManage')"><FolderOpen :size="17" />资料管理</button>
        <button v-if="isAdmin" @click="openTool('openRequests')"><UserRoundCheck :size="17" />账号审批</button>
        <button v-if="isAdmin" @click="openTool('openAdmin')"><Stethoscope :size="17" />管理诊断</button>
        <button class="profile" @click="openTool('openProfile')"><CircleUserRound :size="21" />我的资料</button>
        <button v-if="authEnabled" class="logout" @click="openTool('logout')"><LogOut :size="16" />退出</button>
      </div>
    </div>
  </header>
</template>

<script setup>
/** 顶栏提供全局姓名搜索、查阅工具和按角色可见的资料入口。 */
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { ArrowRight, BookOpen, CircleUserRound, FolderOpen, LocateFixed, LogOut, Menu, Route, Search, Stethoscope, UserRoundCheck, X } from '@lucide/vue'

const props = defineProps({
  searchKeyword: { type: String, default: '' },
  searched: Boolean,
  matches: { type: Array, required: true },
  visibleIds: { type: Set, required: true },
  isAdmin: Boolean,
  authEnabled: { type: Boolean, default: true }
})
const emit = defineEmits(['update:searchKeyword', 'search', 'dismiss', 'focus', 'inspect', 'openDirectory', 'openRelation', 'openProfile', 'openManage', 'openRequests', 'openAdmin', 'logout'])
const toolbar = ref(null)
const searchInput = ref(null)
const results = ref(null)
const moreOpen = ref(false)
const searchOpen = ref(false)

// --- 搜索和导航 --- //

/** 收起浮层并令还在途中的旧搜索失效。 */
function closePopups() {
  moreOpen.value = false
  searchOpen.value = false
  emit('dismiss')
}

/** 小屏幕先展开输入框，再选中已有关键词。 */
async function focusSearch() {
  moreOpen.value = false
  searchOpen.value = true
  await nextTick()
  searchInput.value.select()
}

/** 用下方向键进入结果；无结果时保留输入焦点。 */
function focusResult() {
  results.value?.querySelector('.match')?.focus()
}

/** 从搜索结果跳转，区分改变中心与仅查看人物。 */
function chooseResult(person, action) {
  emit(action, action === 'focus' ? person.id : person)
  closePopups()
}

/** 窄屏菜单和搜索不同时占用顶部空间。 */
function toggleMore() {
  const next = !moreOpen.value
  closePopups()
  moreOpen.value = next
}

/** 打开相应工具时收起菜单，让对话框得到焦点。 */
function openTool(action) {
  closePopups()
  emit(action)
}

/** 点击画布或设置区时关闭顶栏浮层。 */
function handleOutside(event) {
  if (!toolbar.value.contains(event.target) && (moreOpen.value || searchOpen.value || props.searched)) closePopups()
}

/** 输入控件及对话框内保留原有键盘行为。 */
function handleShortcut(event) {
  if (event.key !== '/' || event.ctrlKey || event.metaKey || event.altKey || event.isComposing) return
  if (event.target.closest('input, textarea, select, [contenteditable]') || document.querySelector('[aria-modal="true"]')) return
  if (!toolbar.value.offsetWidth) return
  event.preventDefault()
  focusSearch()
}

onMounted(() => {
  document.addEventListener('pointerdown', handleOutside)
  document.addEventListener('keydown', handleShortcut)
})
onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', handleOutside)
  document.removeEventListener('keydown', handleShortcut)
})
</script>

<style scoped>
.graph-toolbar { position: relative; z-index: 20; display: flex; align-items: center; height: 72px; padding-right: 22px; background: #fffefa; border-bottom: 1px solid var(--line); }
.brand-area { display: flex; align-items: center; gap: 13px; width: var(--rail-width); padding-left: 26px; flex: none; }
h1 { margin: 0; color: #173e36; font: 700 24px/1.2 var(--serif); letter-spacing: .12em; white-space: nowrap; }
button { display: inline-flex; align-items: center; justify-content: center; gap: 7px; border: 0; border-radius: 8px; background: transparent; color: #415952; padding: 9px 11px; font-size: 14px; white-space: nowrap; }
button:hover { color: var(--green); background: var(--green-soft); }
.search-wrap { position: relative; flex: 1; max-width: 406px; min-width: 208px; margin: 0 20px 0 26px; }
.search-area { display: flex; align-items: center; gap: 10px; height: 41px; padding: 0 5px 0 13px; border: 1px solid #dce3db; border-radius: 10px; background: #f7f8f4; color: var(--muted); }
.search-area:focus-within { border-color: #84aa9d; box-shadow: 0 0 0 3px #175e5210; background: white; }
input { padding: 0; min-width: 0; width: 100%; border: 0; outline: 0; background: transparent; color: var(--ink); font-size: 14px; }
input::placeholder { color: #74827d; }
kbd { border: 1px solid var(--line); padding: 1px 6px; background: #fff; border-radius: 4px; font-size: 12px; color: #6b7e76; }
.search-button { color: var(--green); font-weight: 600; font-size: 13px; padding-block: 6px; }
.toolbar-actions, .account-tools { display: flex; align-items: center; gap: 4px; }
.toolbar-actions { margin-left: auto; }
.relation-btn { background: var(--green); color: #fff; padding-inline: 15px; }
.relation-btn:hover { color: #fff; background: #104e45; }
.account-tools { margin-left: 10px; padding-left: 12px; border-left: 1px solid var(--line); }
.profile { color: var(--green); }
.logout { color: var(--seal); }
.search-results, .account-tools.expanded { box-shadow: var(--sheet-shadow); }
.search-results { position: absolute; top: calc(100% + 9px); left: 0; width: max(100%, 340px); padding: 7px; background: #fff; border: 1px solid var(--line); border-radius: 13px; max-height: min(66dvh, 510px); overflow-y: auto; }
.results-heading, .search-row { display: flex; align-items: center; justify-content: space-between; }
.results-heading { padding-left: 10px; color: var(--muted); font-size: 13px; }
.search-row { border-top: 1px solid #eef1ed; gap: 5px; }
.match { display: grid; justify-content: start; flex: 1; white-space: normal; text-align: left; min-width: 0; overflow-wrap: anywhere; }
.match small { font-size: 12px; color: var(--muted); }
.locate, .all-people { color: var(--green); font-size: 13px; }
.all-people { width: 100%; background: #f2f7f3; }
.more-toggle, .mobile-search, .mobile-dismiss { display: none; }
@media (max-width: 1350px) {
  .graph-toolbar { padding-right: 12px; }
  button { padding-inline: 8px; font-size: 13px; }
  .search-wrap { margin-inline: 18px 12px; }
  .toolbar-actions, .account-tools { gap: 1px; }
}
@media (max-width: 1190px) {
  .account-tools { display: none; }
  .account-tools.expanded { display: grid; position: absolute; top: calc(100% - 4px); right: 13px; width: 168px; background: white; border: 1px solid var(--line); border-radius: 12px; padding: 7px; }
  .account-tools button { padding: 12px 14px; justify-content: flex-start; gap: 12px; font-size: 14px; }
  .more-toggle { display: inline-flex; }
  .toolbar-actions { gap: 6px; }
}
@media (max-width: 940px) {
  .graph-toolbar { height: 62px; }
  .brand-area { padding-left: 17px; width: auto; margin-right: 10px; gap: 9px; }
  .brand-area img { width: 33px; height: 33px; }
  h1 { font-size: 21px; }
}
@media (max-width: 720px) {
  .graph-toolbar { height: 58px; padding-right: 10px; }
  .brand-area { padding-left: 14px; margin-right: auto; }
  h1 { font-size: 19px; }
  .search-wrap { margin: 0; min-width: 0; flex: none; position: static; }
  .search-area { display: none; }
  .mobile-search, .mobile-dismiss { display: inline-flex; }
  .expanded .search-area { position: absolute; display: flex; inset: 6px 10px; height: auto; z-index: 1; background: white; }
  .search-results { left: 9px; width: calc(100% - 18px); top: 100%; }
  .toolbar-actions { margin-left: 0; gap: 2px; }
  .directory span, kbd { display: none; }
  .relation-btn { padding-inline: 9px; gap: 4px; }
  .mobile-search, .more-toggle, .directory { height: 40px; width: 40px; }
}
@media (max-width: 378px) { .relation-btn span { display: none; } .relation-btn { background: transparent; color: var(--green); } }
</style>
