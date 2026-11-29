<template>
  <section class="panel position-panel" aria-label="持仓与仓单跟踪">
    <h2>持仓与仓单跟踪</h2>
    <div class="coverage">
      <span v-for="group in groups" :key="group.key">
        {{ group.label }} <el-tag :type="group.items.length ? 'success' : 'info'" size="small">{{ group.items.length ? group.items.length + ' 条序列' : '暂无数据' }}</el-tag>
      </span>
    </div>
    <p v-if="!available.length" class="caption">暂无可用持仓或仓单指标，请先同步或导入对应序列。</p>
    <template v-else>
      <div class="controls">
        <el-select v-model="selectedKey" filterable aria-label="跟踪指标" placeholder="选择跟踪指标">
          <el-option-group v-for="group in groups.filter(item => item.items.length)" :key="group.key" :label="group.label">
            <el-option v-for="item in group.items" :key="keyOf(item)" :value="keyOf(item)" :label="item.source + ' / ' + item.indicator" />
          </el-option-group>
        </el-select>
        <el-select v-model="windowDays" aria-label="跟踪区间">
          <el-option v-for="days in [30, 90, 365]" :key="days" :value="days" :label="'最近 ' + days + ' 天'" />
        </el-select>
      </div>
      <p v-if="loading" class="caption" role="status">正在读取数据…</p>
      <el-alert v-else-if="error" :title="error" type="warning" :closable="false" />
      <template v-else-if="snapshot">
        <AnalysisSnapshot :analysis="{ ...snapshot, samples: [] }" />
        <ResearchSnapshotCitation :snapshot="snapshot" :preferred-report-id="preferredReportId" :preferred-section-id="preferredSectionId" />
      </template>
      <p v-else class="caption">所选区间没有有效观测，可换一条序列或扩大日期范围。</p>
    </template>
    <p class="caption">变化量与上一条有效观测比较，日期可能不连续。席位净持仓仅展示已入库的净值序列。</p>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { api } from '../api';
import { analysisPlot } from '../utils/analysisCitation';
import { positionHistory, positionKind } from '../utils/positionTracking';
import AnalysisSnapshot from './AnalysisSnapshot.vue';
import ResearchSnapshotCitation from './ResearchSnapshotCitation.vue';

const props = defineProps({ indicators: Array, commodity: Object, today: String,
  preferredReportId: [Number, String], preferredSectionId: String });
const defs = [{ key: 'interest', label: '总持仓' }, { key: 'net', label: '净持仓' }, { key: 'receipts', label: '仓单' }];
const groups = computed(() => defs.map(group => ({ ...group,
  items: (props.indicators || []).filter(item => item.unit?.trim() && positionKind(item) === group.key),
})));
const available = computed(() => groups.value.flatMap(group => group.items));
const keyOf = item => JSON.stringify([item.source, item.indicator, item.unit]);
const selectedKey = ref('');
const selected = computed(() => available.value.find(item => keyOf(item) === selectedKey.value));
const windowDays = ref(90);
const result = ref(null), loading = ref(false), error = ref('');
const formatter = new Intl.NumberFormat('zh-CN', { maximumSignificantDigits: 8 });
const number = value => formatter.format(value);
const start = computed(() => new Date(Date.parse(props.today + 'T00:00:00Z') - (windowDays.value - 1) * 86400000).toISOString().slice(0, 10));

watch(available, items => {
  if (!items.some(item => keyOf(item) === selectedKey.value)) selectedKey.value = items[0] ? keyOf(items[0]) : '';
}, { immediate: true });

watch([selected, start, () => props.today], async ([item, lower, upper], _, cleanup) => {
  let active = true;
  cleanup(() => { active = false; });
  result.value = null; error.value = ''; loading.value = false;
  if (!item) return;
  loading.value = true;
  try {
    const next = new Date(Date.parse(upper + 'T00:00:00Z') + 86400000).toISOString().slice(0, 10);
    const query = new URLSearchParams({ source: item.source, indicator: item.indicator, start: lower, end: next });
    const response = await api('data/series?' + query);
    if (active) result.value = positionHistory(response.points || [], item.unit.trim(), lower, upper);
  } catch (err) {
    if (active) error.value = err.message || '读取持仓及仓单指标失败';
  } finally {
    if (active) loading.value = false;
  }
}, { immediate: true });

const snapshot = computed(() => {
  const item = selected.value, data = result.value;
  if (!item || !data?.latest) return null;
  const unit = item.unit.trim();
  const summary = [
    '数据来源：' + item.source + ' / ' + item.indicator,
    '区间：' + start.value + ' 至 ' + props.today + '；有效观测 ' + data.samples.length + ' 条。',
    '最新：' + data.latest[0] + ' · ' + number(data.latest[1]) + ' ' + unit,
  ];
  if (data.previous && Number.isFinite(data.delta)) {
    summary.push('较上一条观测（' + data.previous[0] + '）变化 ' + (data.delta > 0 ? '+' : '') + number(data.delta) + ' ' + unit + '。');
  }
  if (data.conflicts) summary.push('已排除 ' + data.conflicts + ' 个报价冲突日期。');
  const rows = data.samples.slice(-8).map(([day, value]) => [day, number(value), unit]);
  const plot = analysisPlot(data.samples.map(([day, value]) => [day, 0, 0, value]), 'term');
  return { title: (props.commodity?.name || '') + ' · ' + item.indicator.slice(0, 70), summary,
    columns: ['日期', '指标值', '单位'], rows, samples: data.samples, plot };
});
</script>

<style scoped>
.position-panel { padding: 18px; margin-bottom: 16px; }
h2 { margin: 0 0 12px; font-size: 17px; }
.coverage, .controls { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 12px; }
.controls .el-select:first-child { width: min(100%, 365px); }
.controls .el-select:last-child { width: 145px; }
</style>
