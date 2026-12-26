<template>
  <dialog v-if="open" ref="dialog" class="center-dialog" aria-modal="true" :aria-label="title"
    @click.self="cancel" @cancel.prevent="cancel">
    <section class="center-modal">
      <header>
        <h2>{{ title }}</h2>
        <p>{{ description }}</p>
      </header>
      <form v-if="mode === 'center'" class="search-box" @submit.prevent="$emit('search')">
        <input :value="keyword" autofocus type="search" placeholder="输入姓名搜索中心人物" aria-label="输入姓名搜索中心人物"
          title="支持中文、全拼或首拼" @input="$emit('update:keyword', $event.target.value)" />
        <button type="submit">搜索</button>
      </form>
      <p v-if="error" class="center-error" role="alert">{{ error }}</p>
      <div ref="list" class="option-list" :class="{ grid: mode === 'center' }">
        <p v-if="!normalizedOptions.length" class="empty-options">{{ mode === 'center' ? '没有找到匹配人物，请尝试其他姓名或拼音。' : '当前没有可用选项。' }}</p>
        <button v-for="option in normalizedOptions.slice(0, limit)" :key="option.key"
          class="option-card" :aria-pressed="option.key === selectedId"
          data-testid="graph-option-card" :data-option-id="option.id" :data-option-mode="mode" :disabled="busy"
          @click="$emit('select', option.raw)">
          <span class="avatar" :class="{ female: option.gender === 'F' }">
            <img v-if="option.avatar" :src="option.avatar" alt="" loading="lazy" />
            <template v-else>{{ option.name.slice(0, 1) }}</template>
          </span>
          <span class="option-main"><strong>{{ option.name }}</strong><small>{{ option.meta }}</small></span>
          <CircleCheck v-if="option.key === selectedId" :size="18" class="check" />
        </button>
        <button v-if="limit < normalizedOptions.length" class="load-more" @click="limit += 40">继续显示 · 还有 {{ normalizedOptions.length - limit }} 项</button>
      </div>
      <footer>
        <span v-if="selected">已选 <b>{{ selected.name }}</b></span>
        <button class="ghost" :disabled="busy" @click="cancel">取消</button>
        <button class="primary" :disabled="!selected || busy" @click="$emit('confirm')">{{ busy ? '正在打开…' : '确认' }}</button>
      </footer>
    </section>
  </dialog>
</template>

<script setup>
/** 用原生模态框管理焦点；以人物及家庭编号区分同名人物和多段家庭关系。 */
import { computed, nextTick, ref, watch } from 'vue'
import { CircleCheck } from '@lucide/vue'

const props = defineProps({
  open: Boolean, busy: Boolean, error: String,
  mode: { type: String, default: 'center' },
  keyword: { type: String, default: '' },
  options: { type: Array, default: () => [] },
  selectedId: { type: String, default: '' }
})
const emit = defineEmits(['update:keyword', 'search', 'select', 'confirm', 'cancel'])
const dialog = ref(null)
const list = ref(null)
const limit = ref(40)
const title = computed(() => ({
  center: '选择中心人物', spouse: '选择配偶或伴侣', family: '选择要展开的家庭单元'
})[props.mode])
const description = computed(() => ({
  center: '用姓名、拼音或首拼查找家人，之后可以随时更换。',
  spouse: '选择一段伴侣关系，查阅对应的姻亲和联姻家庭。',
  family: '以选中的家庭为起点，向下查阅后代。'
})[props.mode])
const familyNames = { marriage: '婚姻家庭', partner: '伴侣家庭', single_parent: '单亲家庭', unknown_parent: '未知父母家庭', adoptive: '收养家庭' }

/** 显示家庭成员与子女数量，人物搜索使用出生年月、职业辅助辨认。 */
const normalizedOptions = computed(() => props.options.map(option => {
  if (props.mode === 'family') {
    return {
      id: option.family_unit_id, key: option.family_unit_id, raw: option,
      name: option.spouse_names.join(' · ') || option.label,
      meta: [familyNames[option.family_type], option.child_count + ' 位子女', option.family_unit_id].join(' · ')
    }
  }
  const spouse = props.mode === 'spouse'
  const person = spouse ? option.person : option
  const meta = spouse
    ? [option.child_count + ' 位子女', option.family_unit_id || '独立配偶记录']
    : [person.birth_date ? person.birth_date.slice(0, 4) + ' 年生' : '生年未录', person.occupation, person.address]
  return {
    id: person.id, key: spouse ? JSON.stringify([person.id, option.family_unit_id]) : person.id,
    name: person.name, gender: person.gender, avatar: person.avatar, meta: meta.filter(Boolean).join(' · '), raw: option
  }
}))
const selected = computed(() => normalizedOptions.value.find(option => option.key === props.selectedId))

/** 读取中心资料期间禁止重复提交或半途关闭。 */
function cancel() {
  if (!props.busy) emit('cancel')
}

watch(() => props.open, async open => {
  if (!open) return
  limit.value = 40
  await nextTick()
  dialog.value?.showModal()
})
watch(() => props.keyword, () => {
  limit.value = 40
  if (list.value) list.value.scrollTop = 0
})
</script>

<style scoped>
.center-dialog { width: min(640px, calc(100vw - 32px)); max-width: none; max-height: none; border: 0; padding: 0; border-radius: 17px; color: var(--ink); background: white; box-shadow: var(--sheet-shadow); }
.center-dialog[open] { animation: appear .23s ease-out; }
.center-dialog::backdrop { background: #102b2559; backdrop-filter: blur(4px); }
.center-modal { display: flex; flex-direction: column; gap: 18px; max-height: calc(100dvh - 38px); padding: 0 24px 20px; }
header { margin-inline: -24px; padding: 26px 26px 21px; background: linear-gradient(90deg,#fbfaf4 20%, #fbfaf4cd 66%,#fbfaf444), url('../../assets/river-hills.webp') center bottom / cover; border-bottom: 1px solid var(--line); }
h2 { margin: 0; font: 700 25px/1.4 var(--serif); letter-spacing: .06em; }
p { margin: 9px 0 0; color: #526961; font-size: 13px; line-height: 1.7; }
.center-error { background: #fff2eb; color: var(--danger); padding: 8px 12px; margin: 0; border-radius: 8px; }
.search-box { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 8px; }
input, button { font-size: 14px; min-height: 40px; border: 1px solid var(--line); border-radius: 9px; }
input { padding: 10px 13px; background: #fafbf8; color: var(--ink); min-width: 0; }
button { padding: 9px 20px; background: white; color: var(--green); }
.search-box button, .primary { color: #fff; background: var(--green); border-color: var(--green); }
button:disabled { opacity: .5; }
.option-list { min-height: 0; max-height: 370px; overflow-y: auto; display: grid; align-content: start; gap: 8px; padding: 3px; }
.option-list.grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.option-card { display: flex; gap: 10px; align-items: center; min-width: 0; padding: 12px; color: var(--ink); text-align: left; }
.option-card:hover { background: #f5f9f6; }
.option-card[aria-pressed=true] { background: var(--green-soft); border-color: #5f9983; }
.avatar { display: grid; place-items: center; width: 39px; height: 39px; border-radius: 50%; overflow: hidden; background: #e6f0e9; color: var(--green); font: 600 18px var(--serif); flex-shrink: 0; }
.avatar.female { background: #f8ebe2; color: #9d5b44; }
.avatar img { width: 100%; height: 100%; object-fit: cover; }
.option-main { display: grid; gap: 5px; min-width: 0; overflow-wrap: anywhere; }
.option-main strong { font-weight: 600; }
.option-main small { color: var(--muted); line-height: 1.5; font-size: 12px; }
.grid .option-main small { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.check { margin-left: auto; color: var(--green); }
.load-more, .empty-options { grid-column: 1/-1; text-align: center; }
.load-more { border: none; }
footer { display: flex; align-items: center; justify-content: flex-end; gap: 10px; padding-top: 14px; border-top: 1px solid var(--line); }
footer span { color: var(--muted); font-size: 13px; margin-right: auto; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
footer b { color: var(--ink); margin-left: 3px; }
@keyframes appear { from { opacity: 0; transform: translateY(8px); } }
@media (max-width: 570px) {
  .center-modal { padding: 0 15px 14px; gap: 12px; }
  header { margin-inline: -15px; padding: 18px; }
  .option-list.grid { grid-template-columns: 1fr; }
  h2 { font-size: 22px; }
  button { padding-inline: 14px; }
}
@media (max-height: 520px) { header { padding-block: 10px; } header p { display: none; } .center-modal { gap: 8px; } footer { padding-top: 6px; } }
</style>
