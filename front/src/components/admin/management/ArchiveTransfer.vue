<template>
  <section class="transfer" aria-labelledby="transfer-title">
    <div class="section-heading">
      <div><h3 id="transfer-title">导入族谱资料</h3><p>先检查，再确认。按编号新增，保留已有资料。</p></div>
      <button :disabled="busy" @click="download('export')"><Download :size="16" />导出当前族谱</button>
    </div>
    <div class="transfer-grid">
      <div class="instructions">
        <h4>准备表格</h4>
        <p>第一次整理时，填写人物编号和姓名即可。父母和配偶用编号关联，可以先填子女。</p>
        <button :disabled="busy" @click="download('template')"><FileSpreadsheet :size="17" />下载 Excel 模板</button>
        <button :disabled="busy" @click="download('people')"><FileText :size="17" />下载 CSV 模板</button>
        <h4>如何填写关系</h4>
        <p>同名成员使用不同编号。配偶编号只需一方填写，多位用顿号分隔。共同育儿不会自动建立婚姻。</p>
        <p>多段婚姻、生育与收养并存时，用 Excel 的家庭和家庭成员表。独立的亲缘记录单独填写。</p>
        <details class="transfer-help">
          <summary>从其他族谱软件迁移</summary>
          <p>选择 UTF-8 编码的 GEDCOM 5.5.1 或 7.0 文件。导入人物和家庭的基础资料，需有双向成员引用。附件和来源不导入。</p>
          <p>没有明确婚姻事件时不推断配偶。7.0 的出生家庭不能直接确认生育关系。请在预览中核对提示。</p>
        </details>
        <p>导出的工作簿包含档案文本、家庭和关系。账号、头像和照片不随表格导出。</p>
      </div>
      <div class="file-flow" :aria-busy="busy">
        <div v-if="saved" class="import-complete" role="status">
          <CircleCheckBig :size="38" />
          <h4>导入完成</h4>
          <p>已新增 {{ saved.counts.people }} 位人物、{{ saved.counts.families }} 个家庭、{{ saved.counts.members }} 条成员记录和 {{ saved.counts.relations }} 条独立关系。</p>
          <button v-if="saved.first_person_id" class="accept" :disabled="busy" @click="$emit('view', saved.first_person_id)">查看新成员家谱 <ArrowRight :size="16" /></button>
          <button :disabled="busy" @click="clearFile">继续导入</button>
        </div>
        <template v-else>
          <input ref="input" type="file" hidden accept=".xlsx,.csv,.ged" aria-label="选择族谱文件" :disabled="busy" @change="checkFile($event.target.files[0])" />
          <button v-if="!file" class="dropzone" :class="{ dragging }" :disabled="busy" @click="input.click()"
            @dragover.prevent="dragging = true" @dragleave.prevent="dragging = false" @drop.prevent="dropFile">
            <UploadCloud :size="32" /><strong>选择文件或拖到这里</strong>
            <span>Excel · UTF-8 CSV · GEDCOM (.ged)</span>
            <span>最多 5 MiB，合计 10,000 行</span>
          </button>
          <div v-else class="file-name">
            <FileSpreadsheet :size="20" /><strong>{{ file.name }}</strong>
            <button :disabled="busy" @click="clearFile"><X :size="15" />更换文件</button>
          </div>
          <p v-if="busy" role="status" class="operation">{{ status }}</p>
          <template v-if="preview">
            <dl>
              <div v-for="(label, key) in countLabels" :key="key"><dt>{{ label }}</dt><dd>{{ preview.counts[key] }}</dd></div>
            </dl>
            <details v-if="preview.error_count" class="issues invalid" open>
              <summary role="alert">有 {{ preview.error_count }} 处错误，尚未写入</summary>
              <ul><li v-for="(message, index) in preview.errors" :key="index">{{ message }}</li></ul>
              <small v-if="preview.error_count > preview.errors.length">仅列出前 100 处，请修正后重新检查。</small>
            </details>
            <details v-if="preview.warning_count" class="issues" open>
              <summary>有 {{ preview.warning_count }} 条提示，请核对</summary>
              <ul><li v-for="(message, index) in preview.warnings" :key="index">{{ message }}</li></ul>
            </details>
            <h4>内容预览 <small v-if="preview.total > preview.preview.length">前 100 项，共 {{ preview.total }} 项</small></h4>
            <div class="preview-rows" tabindex="0" aria-label="导入内容预览">
              <div v-for="(row, index) in preview.preview" :key="index"><small>{{ row.location }}</small><span>{{ row.description }}</span></div>
            </div>
            <div class="confirm-actions">
              <button :disabled="busy" @click="clearFile">取消</button>
              <button class="accept" :disabled="busy || preview.error_count > 0" @click="confirmImport">确认导入</button>
            </div>
          </template>
        </template>
        <div v-if="error" class="issues invalid" role="alert">
          {{ error }}
          <button v-if="file && !busy" @click="checkFile(file)">重新预览</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
/** 模板下载、只读预览、单次确认和成功后的家谱入口。 */
import { computed, ref, shallowRef, watch } from 'vue'
import { ArrowRight, CircleCheckBig, Download, FileSpreadsheet, FileText, UploadCloud, X } from '@lucide/vue'
import { downloadArchive, importArchive, managementErrorMessage, previewArchive } from '../../../api/management'

const emit = defineEmits(['busy', 'saved', 'view'])
const countLabels = { people: '新增人物', families: '新增家庭', members: '成员记录', relations: '独立关系' }
const input = ref(null)
const file = shallowRef(null)
const preview = shallowRef(null)
const saved = shallowRef(null)
const dragging = ref(false)
const error = ref('')
const status = ref('')
const busy = computed(() => Boolean(status.value))
watch(busy, value => emit('busy', value), { flush: 'sync' })

// --- 文件与预览 --- //

/** 通过管理接口下载工作簿，下载失败不会清空已经核对的文件。 */
async function download(kind) {
  status.value = '正在生成表格…'
  error.value = ''
  try {
    await downloadArchive(kind)
  } catch (failure) {
    error.value = managementErrorMessage(failure)
  } finally {
    status.value = ''
  }
}

/** 放弃本次预览，允许用相同文件名重新选择修正后的表格。 */
function clearFile() {
  file.value = null
  preview.value = null
  saved.value = null
  error.value = ''
  if (input.value) input.value.value = ''
}

/** 只接收单个拖入的文件，以免多选时静默丢弃文件。 */
function dropFile(event) {
  dragging.value = false
  if (event.dataTransfer.files.length !== 1) {
    error.value = '请一次拖入一份表格'
    return
  }
  checkFile(event.dataTransfer.files[0])
}

/** 读取服务端预览，用户确认前不写入任何族谱资料。 */
async function checkFile(selected) {
  if (!selected || busy.value) return
  clearFile()
  if (!/\.(xlsx|csv|ged)$/i.test(selected.name) || !selected.size || selected.size > 5 * 1024 * 1024) {
    error.value = '请选择非空的 Excel、CSV 或 GEDCOM 文件，大小不超过 5 MiB'
    return
  }
  file.value = selected
  status.value = '正在检查编号、日期和亲缘关系…'
  try {
    preview.value = await previewArchive(selected)
  } catch (failure) {
    error.value = managementErrorMessage(failure)
  } finally {
    status.value = ''
  }
}

// --- 用户确认 --- //

/** 只提交已通过校验的原始文件。发生冲突或超时后必须重新核对，禁止重复点击。 */
async function confirmImport() {
  if (busy.value || !preview.value || preview.value.error_count) return
  status.value = '正在保存整批资料…'
  error.value = ''
  try {
    saved.value = await importArchive(file.value, preview.value.revision)
    file.value = null
    emit('saved')
  } catch (failure) {
    error.value = failure.response ? managementErrorMessage(failure) : '连接中断，请先刷新资料，核对是否已经导入。'
  } finally {
    preview.value = null
    status.value = ''
  }
}
</script>

<style scoped>
.transfer { max-width: 100%; padding: 28px; color: var(--ink); }
.section-heading, button, .file-name, .confirm-actions { display: flex; align-items: center; gap: 8px; }
.section-heading { justify-content: space-between; gap: 16px; margin-bottom: 25px; }
.transfer h3 { font-size: 21px; }
h4 { margin: 0 0 10px; font-size: 15px; }
h4 small { margin-left: 5px; font-size: 12px; font-weight: 400; color: var(--muted); }
p, .dropzone span { margin: 7px 0 0; color: var(--muted); font-size: 13px; line-height: 1.8; }
button { padding: 10px 13px; justify-content: center; color: var(--green); font-size: 13px; border: 1px solid #cbdcd3; border-radius: 8px; background: white; white-space: nowrap; }
button:hover:not(:disabled) { background: #edf5ef; border-color: #94b5a6; }
.transfer-grid { display: grid; grid-template-columns: 290px minmax(0, 1fr); gap: 32px; }
.instructions { padding: 21px; background: #f5f7f3; border-radius: 12px; }
.instructions p { margin-bottom: 13px; }
.instructions button { width: 100%; margin-top: 9px; }
.instructions h4:not(:first-child) { margin-top: 24px; }
.transfer-help { margin: 14px 0; font-size: 13px; color: var(--green); }
.file-flow { min-width: 0; }
.dropzone { display: flex; align-items: center; flex-direction: column; justify-content: center; width: 100%; min-height: 238px; padding: 20px 8px; gap: 9px; background: #fcfdfa; border: 1px dashed #97b3a3; border-radius: 13px; }
.dropzone.dragging { background: var(--green-soft); border-color: var(--green); }
.dropzone svg { margin-bottom: 7px; }
.dropzone strong { font-size: 16px; }
.dropzone span { margin: 0; line-height: 1.4; }
.file-name { justify-content: space-between; color: var(--green); }
.file-name strong { margin-right: auto; font-size: 14px; overflow-wrap: anywhere; }
.file-name button { font-size: 12px; }
dl { display: grid; grid-template-columns: repeat(4, 1fr); padding: 15px 0; margin: 15px 0; background: #f4f7f3; border-radius: 10px; }
dl div { display: flex; flex-direction: column-reverse; text-align: center; border-right: 1px solid var(--line); }
dl div:last-child { border: 0; }
dt { font-size: 12px; color: var(--muted); }
dd { font-size: 20px; margin: 0 0 4px; }
.preview-rows { max-height: 202px; overflow-y: auto; border: 1px solid var(--line); border-radius: 9px; }
.preview-rows > div { display: grid; grid-template-columns: 126px 1fr; gap: 8px; padding: 10px; line-height: 1.6; font-size: 13px; overflow-wrap: anywhere; }
.preview-rows > div + div { border-top: 1px solid #edf0ec; }
.preview-rows small { color: var(--muted); font-size: 12px; }
.issues { border-radius: 9px; background: #fbf5e3; color: #805928; margin-block: 12px; padding: 12px; font-size: 13px; line-height: 1.6; overflow-wrap: anywhere; }
.invalid { background: #fff1eb; color: #98402f; }
.issues button { margin-top: 10px; }
summary { cursor: pointer; font-weight: 600; }
ul { max-height: 145px; overflow: auto; padding-left: 19px; margin-bottom: 0; }
li { padding-block: 3px; }
.confirm-actions { position: sticky; bottom: 0; justify-content: flex-end; padding: 13px 0; background: #fffffff7; }
.accept { background: var(--green); color: #fff; border-color: var(--green); padding-inline: 20px; }
.accept:hover:not(:disabled) { background: #12483f; }
.import-complete { display: grid; align-content: center; justify-items: center; padding: 35px 16px; text-align: center; gap: 14px; }
.import-complete h4, .import-complete p { margin: 0; }
.import-complete svg { color: var(--green); }
.import-complete button svg { color: inherit; }
@media (max-width: 850px) {
  .transfer { padding: 18px; }
  .transfer-grid { grid-template-columns: minmax(0, 1fr); gap: 16px; }
  .file-flow { grid-row: 1; }
  .section-heading { flex-wrap: wrap; margin-bottom: 14px; }
  .instructions { padding: 14px; }
  .dropzone { min-height: 168px; }
  .preview-rows > div { display: flex; flex-direction: column; gap: 3px; }
}
</style>
