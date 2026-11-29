<template>
  <el-dialog v-model="visible" title="供需情景测算" width="min(700px, 95vw)">
    <p><strong>{{ commodity }} · {{ baseline.period }} · {{ baseline.kind === 'actual' ? '实际值基准' : '预测值基准' }}</strong>（{{ baseline.unit }}）</p>
    <p class="caption">按原平衡表单位输入增减量。留空按 0 处理。测算只用于比较假设，不修改原记录。</p>
    <el-form label-position="top" class="scenario-inputs">
      <el-form-item v-for="[key, label] in SUPPLY_FIELDS" :key="key" :label="label + '调整量'">
        <el-input v-model="adjustments[key]" inputmode="decimal" maxlength="20" placeholder="例如 +10 或 -5" />
      </el-form-item>
    </el-form>
    <el-form-item label="情景说明">
      <el-input v-model="notes" type="textarea" :rows="2" maxlength="280" placeholder="例如：假设进口减少 5 万吨，其他条件不变" />
    </el-form-item>
    <el-alert v-if="calculation.error" :title="calculation.error" type="error" :closable="false" />
    <template v-else>
      <el-alert v-if="calculation.negative" title="情景推算的期末库存为负，可能存在供给缺口，请核对假设和统计口径。" type="warning" :closable="false" />
      <AnalysisSnapshot :analysis="{ ...snapshot, samples: [] }" />
    </template>
    <template #footer>
      <el-button @click="visible = false">关闭</el-button>
      <ResearchSnapshotCitation :snapshot="snapshot" :preferred-report-id="preferredReportId" :preferred-section-id="preferredSectionId" />
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue';
import AnalysisSnapshot from './AnalysisSnapshot.vue';
import ResearchSnapshotCitation from './ResearchSnapshotCitation.vue';
import { calculateSupplyScenario, SUPPLY_FIELDS } from '../utils/supplyScenario';

const visible = defineModel({ type: Boolean, default: false });
const props = defineProps({ baseline: { type: Object, required: true }, commodity: { type: String, required: true },
  preferredReportId: [Number, String], preferredSectionId: String });
const adjustments = reactive({});
const notes = ref('');
watch(visible, value => {
  if (!value) return;
  Object.assign(adjustments, Object.fromEntries(SUPPLY_FIELDS.map(([key]) => [key, ''])));
  notes.value = '';
}, { immediate: true });
const calculation = computed(() => {
  try { return calculateSupplyScenario(props.baseline, adjustments); }
  catch (error) { return { error: error.message }; }
});
const snapshot = computed(() => {
  const result = calculation.value;
  if (result.error) return null;
  const row = props.baseline;
  const summary = [
    '基准：' + row.period + ' · ' + (row.kind === 'actual' ? '实际值' : '预测值') + ' · v' + row.revision + ' · 单位 ' + row.unit,
    '数据来源：' + row.source + (row.notes ? '；基准口径：' + row.notes : ''),
    '情景期末库存 ' + result.projected + ' ' + row.unit + '，较基准推算期末变化 ' + result.change + ' ' + row.unit + '。',
    '使用期初库存＋产量＋进口－消费－出口计算；与登记期末库存分开比较。',
  ];
  if (notes.value.trim()) summary.push('情景说明：' + notes.value.trim());
  if (result.negative) summary.push('情景推算库存为负，须核对供给缺口和统计口径。');
  return { title: props.commodity + '供需情景测算', summary, samples: [[row.period + '-01', result.sampleValue]],
    columns: ['项目', '基准', '调整量', '情景'],
    rows: [...result.rows.map(item => [item.label, item.baseline, item.change, item.projected]),
      ['推算期末库存', result.baseline, result.change, result.projected]],
  };
});
</script>

<style scoped>
.scenario-inputs { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 0 12px; }
</style>
