<template>
  <el-button v-if="!embedded" @click="open">研报素材篮（{{ entries.length }}）</el-button>
  <component :is="embedded ? 'section' : ElDrawer" v-bind="containerProps">
    <p v-if="!entries.length" class="caption">可从周报图表、异动、研究脉络或会员持仓加入素材。</p>
    <template v-else>
      <p class="caption">勾选要插入的素材。研报按下方顺序插入 {{ selectedMaterials.length }} 项，插入后请保存草稿。</p>
      <el-checkbox v-model="allSelected" :indeterminate="selection.length > 0 && selection.length < entries.length">全选</el-checkbox>
      <ul class="basket-list">
        <li v-for="(item, index) in entries" :key="item.id">
          <div class="basket-heading">
            <el-checkbox :model-value="selection.includes(item.id)" @change="checked => toggle(item.id, checked)">
              {{ item.snapshot.title }}
            </el-checkbox>
            <el-tag size="small" effect="plain">{{ item.kind }}</el-tag>
            <el-button link :aria-expanded="previewId === item.id" @click="previewId = previewId === item.id ? '' : item.id">
              {{ previewId === item.id ? '收起明细' : '预览明细' }}
            </el-button>
            <el-button link :disabled="index === 0" :aria-label="'上移 ' + item.snapshot.title" @click="moveItem(item.id, -1)">上移</el-button>
            <el-button link :disabled="index === entries.length - 1" :aria-label="'下移 ' + item.snapshot.title" @click="moveItem(item.id, 1)">下移</el-button>
            <el-button link @click="removeItem(item.id)">移除</el-button>
          </div>
          <p v-for="(line, lineIndex) in item.snapshot.summary" :key="lineIndex" class="caption">{{ line }}</p>
          <div v-if="previewId === item.id" class="basket-preview">
            <p v-if="typeof item.snapshot.text === 'string'" class="basket-text">{{ item.snapshot.text }}</p>
            <AnalysisSnapshot v-else :analysis="{ ...item.snapshot, summary: [] }" />
          </div>
        </li>
      </ul>
      <ResearchSnapshotCitation label="将所选素材插入研报" :materials="selectedMaterials" @target="target => emit('target',target)" :action-reference="actionReference"
        :preferred-report-id="preferredReportId" :preferred-section-id="preferredSectionId" />
    </template>
  </component>
</template>

<script setup>
import { computed, ref } from 'vue';
import { ElDrawer, ElMessage } from 'element-plus';
import { useResearchBasket } from '../utils/researchBasket';
import AnalysisSnapshot from './AnalysisSnapshot.vue';
import ResearchSnapshotCitation from './ResearchSnapshotCitation.vue';

const emit = defineEmits(['target']);
const props = defineProps({ embedded:Boolean, actionReference:Object, preferredReportId:[Number, String], preferredSectionId:String });
const { entries, remove, move } = useResearchBasket();
const visible = ref(false), selection = ref([]), previewId = ref('');
const allSelected = computed({
  get: () => entries.value.length > 0 && entries.value.every(item => selection.value.includes(item.id)),
  set: checked => { selection.value = checked ? entries.value.map(item => item.id) : []; },
});
const containerProps = computed(() => props.embedded ? { 'aria-label':'素材列表' } : {
  modelValue: visible.value,
  'onUpdate:modelValue': value => { visible.value = value; },
  appendToBody:true, title:'研报素材篮', size:'min(620px, 95vw)',
});
if (props.embedded) allSelected.value = true;
const selectedMaterials = computed(() => entries.value.filter(item => selection.value.includes(item.id)).map(({ snapshot }) =>
  typeof snapshot.text === 'string'
    ? { type:'text', title:snapshot.title, text:snapshot.text }
    : { type:'analysis', title:snapshot.title, analysis:snapshot }
));
function open() {
  allSelected.value = true;
  visible.value = true;
}
function toggle(id, checked) {
  selection.value = checked ? [...new Set([...selection.value, id])] : selection.value.filter(value => value !== id);
}
function moveItem(id, offset) {
  try {
    move(id, offset);
  } catch {
    ElMessage.error('无法保存素材顺序');
  }
}
function removeItem(id) {
  try {
    remove(id);
    toggle(id, false);
    if (previewId.value === id) previewId.value = '';
  } catch {
    ElMessage.error('无法移除素材');
  }
}
</script>

<style scoped>
.basket-list { list-style: none; padding: 0; }
.basket-list li { padding: 8px 0; border-bottom: 1px solid var(--el-border-color-light); }
.basket-list p { margin: 4px 0; overflow-wrap: anywhere; }
.basket-preview { margin-top: 8px; padding: 8px; border: 1px solid var(--el-border-color-light); }
.basket-text { white-space: pre-wrap; }
.basket-heading { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.basket-heading :deep(.el-checkbox) { max-width: 100%; height: auto; white-space: normal; margin-right: 0; }
</style>
