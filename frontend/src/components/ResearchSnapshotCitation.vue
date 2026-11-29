<template>
  <el-button type="primary" plain :disabled="!ready" @click="open">{{ label }}</el-button>
  <el-dialog v-model="visible" append-to-body title="引用到研报" width="min(520px, 95vw)">
    <el-form label-position="top">
      <el-form-item label="研报"><el-select v-model="reportId" filterable placeholder="选择可编辑研报">
        <el-option v-for="item in targets" :key="item.id" :value="item.id" :label="item.title" />
      </el-select></el-form-item>
      <el-form-item label="章节"><el-select v-model="sectionId" placeholder="选择章节">
        <el-option v-for="item in sections" :key="item.id" :value="item.id" :label="[item.label,item.title].filter(Boolean).join(' ') || item.id" />
      </el-select></el-form-item>
      <p v-if="target" class="caption" role="status">
        整篇研报剩余 {{ remaining }} 个组件位置，本次插入 {{ requestedCount }} 个。
        <strong v-if="requestedCount > remaining">请减少素材或更换研报。</strong>
      </p>
    </el-form>
    <template #footer><el-button type="primary" :disabled="!canInsert" :loading="submitting" @click="cite">插入并打开编辑器</el-button></template>
  </el-dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import { reports, user } from '../store/session';
import { editableReportTargets, stageAnalysis, stageAnalysisBatch, stageResearchBasket, REPORT_BLOCK_LIMIT } from '../utils/analysisCitation';

const props = defineProps({ label: { type: String, default: '引用到研报' }, snapshot: Object, snapshots: Array, materials: Array, actionReference:Object,
  preferredReportId: [Number, String], preferredSectionId: String });
const emit = defineEmits(['target']);
const requestedCount = computed(() => props.materials?.length || props.snapshots?.length || Number(Boolean(props.snapshot)));
const ready = computed(() => requestedCount.value > 0);
const router = useRouter();
const visible = ref(false), reportId = ref(null), sectionId = ref(null);
const targets = computed(() => editableReportTargets(reports.value, user.value?.id));
const target = computed(() => targets.value.find(item => item.id === reportId.value));
const sections = computed(() => target.value?.sections || []);
const remaining = computed(() => Math.max(0, REPORT_BLOCK_LIMIT - (target.value?.blockCount || 0)));
const submitting = ref(false);
const canInsert = computed(() => ready.value && !submitting.value && requestedCount.value <= remaining.value &&
  sections.value.some(item => item.id === sectionId.value));
watch(reportId, () => { sectionId.value = null; }, { flush: 'sync' });
function open() {
  if (!targets.value.length) return ElMessage.info('暂无可编辑的研报章节');
  reportId.value = targets.value.find(item => String(item.id) === String(props.preferredReportId))?.id || null;
  sectionId.value = sections.value.find(item => item.id === props.preferredSectionId)?.id || null;
  visible.value = true;
}
async function cite() {
  if (!canInsert.value) return;
  submitting.value = true;
  try {
    if (props.materials?.length) {
      stageResearchBasket(reportId.value, sectionId.value, props.materials, props.actionReference);
    } else if (props.snapshots?.length) {
      stageAnalysisBatch(reportId.value, sectionId.value, props.snapshots);
    } else {
      stageAnalysis(reportId.value, sectionId.value, props.snapshot);
    }
    emit('target', {reportId:reportId.value,sectionId:sectionId.value});
    await router.push({ name: 'editor', params: { id: reportId.value }, query: { analysis: '1' } });
  } catch (error) {
    ElMessage.error(error.message || '无法打开研报编辑器');
  } finally {
    submitting.value = false;
  }
}
</script>
