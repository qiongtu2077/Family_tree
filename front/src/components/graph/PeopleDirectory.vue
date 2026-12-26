<template>
  <dialog ref="dialog" aria-labelledby="directory-title" aria-modal="true" @cancel.prevent="$emit('close')" @click.self="$emit('close')">
    <section>
      <header>
        <div><h2 id="directory-title">人物名册</h2><small aria-live="polite">{{ results.length }} / {{ people.length }} 人</small></div>
        <button class="icon" aria-label="关闭人物名册" @click="$emit('close')"><X :size="19" /></button>
      </header>
      <div class="directory-search">
        <Search :size="19" />
        <input v-model="keyword" type="search" autofocus aria-label="检索家族档案" placeholder="姓名、拼音、生年、职业、居住地或生平" />
      </div>
      <div class="filters">
        <select v-model="scope" aria-label="查阅范围">
          <option value="all">全族名册</option><option value="graph">当前图中</option>
          <option v-if="generation" value="group">{{ generation.label }}</option>
        </select>
        <select v-model="gender" aria-label="性别"><option value="">全部性别</option><option value="M">男</option><option value="F">女</option><option value="U">未录性别</option></select>
        <select v-model="life" aria-label="在世情况"><option value="">全部状态</option><option value="alive">在世</option><option value="deceased">已故</option></select>
        <select v-model="sort" aria-label="排序方式"><option value="name">按姓名</option><option value="birth">按生年</option></select>
        <button @click="reset">重置</button>
      </div>
      <ul v-if="results.length" ref="list">
        <li v-for="person in pagePeople" :key="person.id">
          <button class="person" @click="$emit('inspect', person)">
            <span class="portrait" :class="person.gender"><img v-if="person.avatar" :src="person.avatar" loading="lazy" alt="" /><template v-else>{{ person.name.slice(0, 1) }}</template></span>
            <span class="info"><strong>{{ person.name }}</strong><small>{{ [genderText[person.gender], person.birth_date ? person.birth_date.slice(0, 4) + ' 年生' : '生年未录', person.occupation, person.address, person.is_alive ? '' : '已故'].filter(Boolean).join(' · ') }}</small></span>
          </button>
          <button class="inspect" @click="$emit('inspect', person)">{{ visibleIds.has(person.id) ? '图中定位' : '查看档案' }}</button>
          <button class="focus" @click="$emit('focus', person.id)">设为中心</button>
        </li>
      </ul>
      <div v-else class="no-results"><BookOpen :size="32" /><strong>没有符合条件的人物</strong><button @click="reset">清空筛选条件</button></div>
      <footer v-if="results.length">
        <span>第 {{ page }} / {{ pageCount }} 页</span>
        <button :disabled="page === 1" @click="page--"><ChevronLeft :size="15" />上一页</button>
        <button :disabled="page === pageCount" @click="page++">下一页<ChevronRight :size="15" /></button>
      </footer>
    </section>
  </dialog>
</template>

<script setup>
/** 以当前账号已经读取的完整名册提供筛选、档案预览和图中定位。 */
import { computed, onMounted, ref, watch } from 'vue'
import { BookOpen, ChevronLeft, ChevronRight, Search, X } from '@lucide/vue'
import { filterDirectory } from '../../utils/personSearch'

const props = defineProps({
  people: { type: Array, required: true },
  visibleIds: { type: Set, required: true },
  generation: Object,
  initialKeyword: { type: String, default: '' }
})
defineEmits(['close', 'inspect', 'focus'])
const genderText = { M: '男', F: '女', U: '性别未录' }
const pageSize = 30
const dialog = ref(null)
const list = ref(null)
const keyword = ref(props.initialKeyword)
const gender = ref('')
const life = ref('')
const scope = ref(props.generation ? 'group' : 'all')
const sort = ref('name')
const page = ref(1)
const groupIds = computed(() => new Set(props.generation?.people.map(person => person.id)))
const results = computed(() => filterDirectory(props.people, {
  keyword: keyword.value, gender: gender.value, life: life.value, sort: sort.value,
  ids: scope.value === 'group' ? groupIds.value : scope.value === 'graph' ? props.visibleIds : null
}))
const pageCount = computed(() => Math.ceil(results.value.length / pageSize))
const pagePeople = computed(() => results.value.slice((page.value - 1) * pageSize, page.value * pageSize))

/** 恢复整本名册，解除代际和当前视图的限制。 */
function reset() {
  keyword.value = ''
  gender.value = ''
  life.value = ''
  scope.value = 'all'
  sort.value = 'name'
}

watch(results, () => { page.value = 1 })
watch(pagePeople, () => { if (list.value) list.value.scrollTop = 0 })
onMounted(() => dialog.value.showModal())
</script>

<style scoped>
dialog { width: min(720px, calc(100vw - 30px)); max-width: none; max-height: none; padding: 0; color: var(--ink); background: white; border: 1px solid var(--line); border-radius: 18px; box-shadow: var(--sheet-shadow); }
dialog[open] { animation: appear .24s ease-out; }
dialog::backdrop { background: #172e2857; backdrop-filter: blur(4px); }
section { display: flex; flex-direction: column; height: min(740px, calc(100dvh - 52px)); padding: 24px 26px 14px; }
header, header div, .filters, .directory-search, li, button, footer { display: flex; align-items: center; gap: 9px; }
header { justify-content: space-between; margin-bottom: 20px; }
h2 { margin: 0 6px 0 0; font: 700 24px var(--serif); letter-spacing: .06em; }
small, footer { font-size: 13px; color: var(--muted); }
button, select { min-height: 36px; padding: 7px 10px; border: 1px solid var(--line); color: var(--ink); background: white; border-radius: 8px; font-size: 13px; }
button { justify-content: center; gap: 5px; color: var(--green); white-space: nowrap; }
button:disabled { opacity: .4; }
button:hover:not(:disabled) { background: var(--green-soft); }
.directory-search { background: #f8faf7; border: 1px solid #ccdcd2; border-radius: 10px; padding-inline: 12px; color: var(--muted); }
.directory-search:focus-within { border-color: var(--green); }
input { min-width: 0; width: 100%; padding: 12px 0; font-size: 14px; border: none; background: transparent; outline: 0; color: var(--ink); }
.filters { padding: 13px 0 16px; border-bottom: 1px solid var(--line); }
select { min-width: 0; flex: 1; }
ul { overflow: auto; flex: 1; padding: 0 5px; margin: 0 -5px; }
li { gap: 6px; padding: 9px 0; border-bottom: 1px solid #ecf0eb; }
.person { flex: 1; min-width: 0; justify-content: flex-start; gap: 14px; border: none; text-align: left; white-space: normal; padding: 5px 7px; }
.portrait { flex: none; width: 40px; height: 40px; border-radius: 50%; display: grid; place-items: center; color: var(--green); background: var(--green-soft); font: 600 19px var(--serif); overflow: hidden; }
.portrait.F { color: #a7624e; background: #f9ede4; }
.portrait img { width: 100%; height: 100%; object-fit: cover; }
.info { min-width: 0; display: grid; gap: 6px; overflow-wrap: anywhere; }
.info strong { color: var(--ink); font-size: 15px; }
.info small { font-size: 12px; }
.inspect { border-color: transparent; }
.no-results { flex: 1; display: grid; gap: 14px; place-content: center; justify-items: center; color: var(--muted); }
footer { justify-content: flex-end; padding-top: 12px; }
footer span { margin-right: auto; }
@keyframes appear { from { opacity: 0; transform: translateY(10px); } }
@media (max-width: 580px) {
  section { height: calc(100dvh - 34px); padding: 16px; }
  header { margin-bottom: 12px; }
  h2 { font-size: 21px; }
  .filters { display: grid; gap: 6px; grid-template-columns: 1fr 1fr auto; }
  .filters button { grid-column: 3; grid-row: 1 / 3; height: 100%; }
  .person { padding-left: 0; gap: 8px; }
  .portrait { display: none; }
  .focus, .inspect { font-size: 12px; padding: 6px; }
  .directory-search { padding-inline: 8px; }
  input { font-size: 13px; }
}
</style>
