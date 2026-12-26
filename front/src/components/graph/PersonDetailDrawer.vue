<template>
  <aside ref="drawer" class="detail-drawer" aria-label="人物详情">
    <div class="drawer-heading">
      <span><BookUser :size="17" />人物档案</span>
      <button class="close-btn" aria-label="关闭人物详情" @click="$emit('close')"><X :size="19" /></button>
    </div>
    <div class="person-identity">
      <div class="portrait" :class="{ female: person.gender === 'F' }">
        <img v-if="person.avatar" :src="person.avatar" :alt="person.name" />
        <span v-else>{{ person.name.slice(0, 1) }}</span>
      </div>
      <div class="identity-text">
        <h2>{{ person.name }}</h2>
        <p>{{ genderLabel }}<span v-if="lifeYears"> · {{ lifeYears }}</span></p>
      </div>
    </div>
    <p v-if="!inGraph" class="off-canvas">此人不在当前图中，设为中心可查看其家谱。</p>
    <div class="drawer-actions">
      <button @click="$emit('focus', person.id)"><LocateFixed :size="16" />以 TA 为中心</button>
      <button class="secondary" @click="$emit('openRelation', person)"><Route :size="16" />查询关系</button>
    </div>
    <section v-if="person.relatives?.length">
      <h3>近亲查阅</h3>
      <div class="relatives">
        <button v-for="relative in person.relatives" :key="[relative.id, relative.relation, relative.relation_kind].join(':')"
          class="relative" @click="$emit('inspect', relative)">
          <small>{{ relationLabel(relative) }}</small><strong>{{ relative.name }}</strong>
          <span v-if="relative.birth_date">{{ relative.birth_date.slice(0, 4) }}</span><ChevronRight :size="15" />
        </button>
      </div>
    </section>
    <section v-else-if="loading" class="pending" role="status">正在读取近亲和资料…</section>
    <button v-else-if="!person.relatives" @click="$emit('inspect', person)">重新读取人物资料</button>
    <section><h3>人物简介</h3><p>{{ person.biography || '暂无生平简介。' }}</p></section>
    <dl>
      <template v-for="field in fields" :key="field.id"><dt>{{ field.label }}</dt><dd>{{ person[field.id] || '未填写' }}</dd></template>
    </dl>
    <section v-if="person.photos?.length" class="family-photos">
      <h3>家庭照片</h3>
      <a v-for="photo in person.photos" :key="photo" :href="photo" target="_blank" rel="noreferrer">
        <img :src="photo" :alt="person.name + '的家庭照片'" loading="lazy" />
      </a>
    </section>
    <button v-if="person.can_edit" class="edit-profile" @click="$emit('edit', person)"><PencilLine :size="16" />编辑资料与照片</button>
  </aside>
</template>

<script setup>
/** 档案浮层独立于画布大小，查看资料不会触发重新布局。 */
import { computed, ref, watch } from 'vue'
import { BookUser, ChevronRight, LocateFixed, PencilLine, Route, X } from '@lucide/vue'

const props = defineProps({ person: { type: Object, required: true }, inGraph: Boolean, loading: Boolean })
defineEmits(['close', 'focus', 'openRelation', 'inspect', 'edit'])
const drawer = ref(null)
const fields = [{ id: 'occupation', label: '职业' }, { id: 'address', label: '居住地' }, { id: 'motto', label: '名言' }, { id: 'achievements', label: '成就' }]
const genderLabel = computed(() => ({ F: '女', M: '男', U: '性别未录入' })[props.person.gender])

/** 只展示已经记录的日期，不把缺少逝世日期当作仍在世。 */
const lifeYears = computed(() => {
  const { birth_date: birth, death_date: death, is_alive: alive } = props.person
  if (death) return (birth ? birth + ' 至 ' : '') + death + ' 逝世'
  return [birth ? birth + ' 生' : '', alive === false ? '已故' : ''].filter(Boolean).join(' · ')
})

/** 用事实中的身份区分父母、生养种类与待核实的关系。 */
function relationLabel(relative) {
  if (relative.relation === 'sibling') return '兄弟姐妹'
  if (relative.relation === 'spouse') return '配偶 / 伴侣'
  const role = relative.relation === 'child' ? '子女' : { father: '父亲', mother: '母亲', parent: '父母' }[relative.side]
  const kind = { biological: '', adoptive: '收养', step: '继亲', unknown: '类型未录' }[relative.relation_kind]
  return [role, kind, relative.certainty < 1 ? '待核实' : ''].filter(Boolean).join(' · ')
}

watch(() => props.person.id, () => { drawer.value.scrollTop = 0 })
</script>

<style scoped>
.detail-drawer { position: absolute; z-index: 8; top: 74px; right: 19px; bottom: 54px; width: 324px; min-width: 0; height: max-content; max-height: calc(100% - 128px); padding: 0 21px 20px; overflow-y: auto; overscroll-behavior: contain; border: 1px solid var(--line); border-radius: 15px; color: var(--ink); background: #fffffd; box-shadow: var(--sheet-shadow); scrollbar-width: thin; }
.drawer-heading, .person-identity, .drawer-heading span, button { display: flex; align-items: center; gap: 8px; }
.drawer-heading { position: sticky; top: 0; justify-content: space-between; min-height: 55px; background: #fffffd; font-size: 13px; color: var(--muted); }
button { justify-content: center; background: transparent; color: var(--green); border: 1px solid transparent; border-radius: 8px; font-size: 13px; padding: 9px 4px; }
button:hover { background: var(--green-soft); }
.close-btn { padding: 7px; margin-right: -6px; color: var(--muted); }
.person-identity { gap: 14px; }
.portrait { display: grid; place-items: center; flex: none; width: 60px; height: 60px; overflow: hidden; border-radius: 50%; color: var(--green); background: var(--green-soft); font: 600 29px var(--serif); }
.portrait.female { color: #a65e4a; background: #f9ede5; }
.portrait img { width: 100%; height: 100%; object-fit: cover; }
.identity-text { min-width: 0; }
h2 { margin: 0; font-size: 21px; font-weight: 650; overflow-wrap: anywhere; }
p, dd, dt, .pending { margin: 0; color: var(--muted); font-size: 13px; line-height: 1.8; white-space: pre-line; overflow-wrap: anywhere; }
.identity-text p { margin-top: 5px; font-size: 12px; }
.off-canvas { margin-top: 12px; font-size: 12px; color: var(--copper); }
.drawer-actions { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 18px; }
.drawer-actions button { background: var(--green); color: white; }
.drawer-actions button:hover { background: #10483f; }
.drawer-actions .secondary { color: var(--green); border-color: #cbddd3; background: white; }
.drawer-actions .secondary:hover { background: var(--green-soft); }
section { margin-top: 22px; }
h3 { margin: 0 0 10px; font-size: 14px; padding-left: 9px; border-left: 3px solid #b4824a; }
.relatives { display: grid; gap: 2px; }
.relative { width: 100%; padding: 8px; gap: 6px; min-height: 40px; text-align: left; }
.relative small { width: 72px; color: var(--muted); font-size: 12px; }
.relative strong { flex: 1; font-size: 14px; font-weight: 550; overflow-wrap: anywhere; }
.relative span { color: var(--muted); font-size: 12px; }
dl { display: grid; grid-template-columns: 56px 1fr; gap: 11px; margin: 16px 0 0; padding-top: 16px; border-top: 1px solid var(--line); }
dd { color: var(--ink); }
.family-photos img { width: 100%; max-height: 220px; object-fit: cover; margin-top: 8px; border-radius: 9px; }
.edit-profile { width: 100%; margin-top: 20px; border-color: var(--line); }
@media (max-width: 940px) {
  .detail-drawer { position: fixed; inset: auto 10px 10px; z-index: 35; width: auto; max-height: 54dvh; padding: 0 18px 18px; }
  .drawer-heading { min-height: 45px; }
  .portrait { width: 47px; height: 47px; font-size: 24px; }
  .drawer-actions { margin-top: 14px; }
  section { margin-top: 18px; }
}
@media (max-height: 520px) { .detail-drawer { top: 45px; bottom: auto; max-height: calc(100% - 52px); } }
</style>
