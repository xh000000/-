<template>
  <el-dialog v-model="visible" title="指标分析" width="min(850px, 95vw)">
    <p v-if="indicator" class="caption">{{ indicator.source }} / {{ indicator.indicator }} · {{ dateLabel }}</p>
    <el-tabs v-model="tab">
      <el-tab-pane label="相关性" name="correlation" />
      <el-tab-pane label="线性拟合" name="fit" />
      <el-tab-pane label="季节性" name="seasonality" />
      <el-tab-pane label="价差 / 基差 / 比价" name="spread" />
    </el-tabs>

    <template v-if="tab === 'seasonality'">
      <p class="caption">各年按当月有效观测取均值。历史同期均值按年等权，空值不参与计算。</p>
      <el-alert v-if="analysis.error" :title="analysis.error" type="warning" :closable="false" />
      <el-empty v-else-if="!analysis.years?.length" description="所选指标和区间暂无有效数据" />
      <template v-else>
        <p v-if="analysis.years.length === 1" class="caption">区间只有一年数据，可查看月度表现。跨年比较至少需要两年数据。</p>
        <p v-if="analysis.conflicts" class="caption">剔除 {{ analysis.conflicts }} 个数值冲突的日期。</p>
        <el-table :data="analysis.months" size="small" max-height="500">
          <el-table-column prop="month" label="月份" width="75" fixed />
          <el-table-column label="同期均值 / 年数" min-width="130">
            <template #default="{row}">{{ format(row.average) }} / {{ row.yearCount }}</template>
          </el-table-column>
          <el-table-column v-for="year in analysis.years" :key="year" :label="year" min-width="105">
            <template #default="{row}">
              {{ format(row.cells[year]?.average) }}
              <small v-if="row.cells[year]">（{{ row.cells[year].count }} 条）</small>
            </template>
          </el-table-column>
        </el-table>
      </template>
    </template>

    <template v-else>
      <el-select v-model="comparisonKey" placeholder="选择对比指标" filterable clearable aria-label="选择对比指标" class="comparison">
        <el-option v-for="item in comparisons" :key="keyOf(item)" :value="keyOf(item)" :label="labelOf(item)" />
      </el-select>
      <template v-if="tab === 'spread'">
        <el-radio-group v-model="spreadMode" class="spread-mode" aria-label="计算方式">
          <el-radio-button value="difference">价差 X − Y</el-radio-button>
          <el-radio-button value="basis">基差 现货 − 期货</el-radio-button>
          <el-radio-button value="ratio">比价 X ÷ Y</el-radio-button>
        </el-radio-group>
        <p v-if="spreadMode === 'basis'" class="caption">请用现货指标作为 X、期货指标作为 Y，并核对品种、单位和合约口径。</p>
      </template>
      <p class="caption">按同一自然日内连接，未匹配日期不填补。当前指标为 X，对比指标为 Y。</p>
      <p v-if="loading" role="status">正在读取对比指标…</p>
      <el-alert v-else-if="loadError || analysis.error" :title="loadError || analysis.error" type="warning" :closable="false" />
      <template v-else-if="tab === 'spread' && analysis.pairs">
        <AnalysisSnapshot v-if="citation" :analysis="{ ...citation, samples: [] }" />
        <el-empty v-else description="没有可计算的共同日期" />
        <p v-if="analysis.zeroCount" class="caption">跳过 {{ analysis.zeroCount }} 个分母为零的日期。</p>
      </template>
      <template v-else-if="analysis.pairs">
        <p>共同日期 {{ analysis.pairs.length }} 天 · X 有效 {{ analysis.xDays }} 天 · Y 有效 {{ analysis.yDays }} 天</p>
        <p v-if="analysis.pairs.length" class="caption">{{ analysis.pairs[0].day }} 至 {{ analysis.pairs.at(-1).day }}。</p>
        <p v-if="analysis.conflicts" class="caption">两条序列共剔除 {{ analysis.conflicts }} 条日期冲突记录。</p>
        <el-alert v-if="analysis.reason" :title="analysis.reason" type="info" :closable="false" />
        <template v-else>
          <p v-if="tab === 'correlation'"><b>Pearson r {{ format(analysis.r) }}</b></p>
          <p v-else><b>Y = {{ format(analysis.slope) }} × X {{ analysis.intercept < 0 ? '−' : '+' }} {{ format(Math.abs(analysis.intercept)) }} · R² {{ format(analysis.r2) }}</b></p>
          <svg v-if="plot" viewBox="0 0 540 220" role="img" :aria-label="tab === 'fit' ? '样本散点与拟合线' : '共同日期样本散点'">
            <path d="M40 12 V192 H520" fill="none" stroke="currentColor" />
            <line v-if="tab === 'fit'" x1="40" x2="520" :y1="plot.fitStart" :y2="plot.fitEnd" stroke="#dc692e" stroke-width="2" />
            <circle v-for="point in plot.points" :key="point.day" :cx="point.x" :cy="point.y" r="2.5" fill="#409eff" opacity=".65"><title>{{ point.day }}</title></circle>
            <text x="12" y="22" fill="currentColor">Y</text><text x="510" y="214" fill="currentColor">X</text>
          </svg>
          <p class="caption">统计使用全部共同日期。散点图最多展示 600 个样本。</p>
        </template>
      </template>
    </template>
    <template #footer>
      <div v-if="showTargets" class="target-picker">
        <el-select v-model="targetReport" placeholder="选择可编辑研报" filterable aria-label="选择研报">
          <el-option v-for="item in targets" :key="item.id" :value="item.id" :label="item.title" />
        </el-select>
        <el-select v-model="targetSection" placeholder="选择章节" aria-label="选择章节">
          <el-option v-for="item in targetSections" :key="item.id" :value="item.id" :label="[item.label, item.title].filter(Boolean).join(' ') || item.id" />
        </el-select>
        <el-button type="primary" :disabled="!targetSection || !canCite" @click="cite">插入并打开编辑器</el-button>
      </div>
      <p v-if="citation && !canCite" class="caption">引用最多保存 5000 个样本或 100 个年份，请缩小日期区间。</p>
      <el-button v-if="!showTargets" type="primary" :disabled="!canCite" @click="openTargets">引用到研报</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import AnalysisSnapshot from './AnalysisSnapshot.vue';
import { reports, user } from '../store/session';
import { analysisPlot, editableReportTargets, stageAnalysis } from '../utils/analysisCitation';
import { api } from '../api';
import { compareIndicators, compareSpread, dailyValues, monthlySeasonality } from '../utils/indicatorAnalysis';

const visible = defineModel({ type: Boolean, default: false });
const props = defineProps({ indicator: Object, series: Object, indicators: Array, range: Array, initialTab: String, initialComparison: Object, initialSpreadMode: String, preferredReportId: [String, Number], preferredSectionId: String });
const tab = ref(props.initialTab || 'correlation');
const spreadMode = ref(props.initialSpreadMode || 'difference');
const router = useRouter();
const showTargets = ref(false);
const targetReport = ref(null), targetSection = ref(null);
const targets = computed(() => editableReportTargets(reports.value, user.value?.id));
const targetSections = computed(() => targets.value.find(item => item.id === targetReport.value)?.sections || []);
watch(targetReport, () => { targetSection.value = null; }, { flush: 'sync' });
watch(visible, () => { showTargets.value = false; });

const comparisonKey = ref(props.initialComparison ? JSON.stringify([props.initialComparison.source, props.initialComparison.indicator]) : '');
const comparison = ref(null);
const loading = ref(false);
const loadError = ref('');
const keyOf = item => JSON.stringify([item.source, item.indicator]);
const labelOf = item => item.source + ' / ' + item.indicator + (item.unit ? '（' + item.unit + '）' : '');
const comparisons = computed(() => (props.indicators || []).filter(item => !props.indicator || keyOf(item) !== keyOf(props.indicator)));
const selected = computed(() => comparisons.value.find(item => keyOf(item) === comparisonKey.value));
const dateLabel = computed(() => props.range?.length === 2 ? props.range.join(' 至 ') : '全部日期');
const formatter = new Intl.NumberFormat('zh-CN', { maximumSignificantDigits: 6 });
const format = value => Number.isFinite(value) ? formatter.format(value) : '—';

watch([visible, selected, () => props.range, () => tab.value === 'seasonality'], async (_, __, cleanup) => {
  let active = true;
  cleanup(() => { active = false; });
  comparison.value = null;
  loadError.value = '';
  loading.value = false;
  if (!visible.value || !selected.value || tab.value === 'seasonality') return;
  const query = new URLSearchParams({ source: selected.value.source, indicator: selected.value.indicator });
  if (props.range?.[0]) query.set('start', props.range[0]);
  if (props.range?.[1]) query.set('end', props.range[1]);
  loading.value = true;
  try {
    const response = await api('data/series?' + query);
    if (active) comparison.value = response;
  } catch (error) {
    if (active) loadError.value = error.message || '读取对比指标失败';
  } finally {
    if (active) loading.value = false;
  }
}, { immediate: true });

const analysis = computed(() => {
  if (!visible.value || !props.series) return {};
  try {
    if (tab.value === 'seasonality') return monthlySeasonality(props.series.points || []);
    if (comparison.value && tab.value === 'spread') {
      if (!props.series.points?.length || !comparison.value.points?.length) return { pairs: [] };
      const xUnit = (props.series.unit || '').trim(), yUnit = (comparison.value.unit || '').trim();
      if (spreadMode.value !== 'ratio' && (!xUnit || xUnit !== yUnit)) {
        return { error: '价差和基差要求两条指标使用相同且明确的单位。' };
      }
      return compareSpread(props.series.points || [], comparison.value.points || [], spreadMode.value);
    }
    if (comparison.value) return compareIndicators(props.series.points || [], comparison.value.points || []);
  } catch (error) {
    return { error: error.message };
  }
  return {};
});

const citation = computed(() => {
  if (!visible.value || !props.indicator || !props.series) return null;
  const result = analysis.value;
  const xName = labelOf(props.indicator);
  const summary = ['数据来源 X：' + xName, '选择区间：' + dateLabel.value];
  if (result.conflicts) summary.push('已剔除数值冲突的日期记录：' + result.conflicts);
  if (tab.value === 'seasonality') {
    if (!result.years?.length) return null;
    const samples = [...dailyValues(props.series.points || []).values].sort(([a], [b]) => a.localeCompare(b));
    summary.push('自然月内取有效观测均值，历史同期按年等权。有效日样本：' + samples.length);
    return { title: '季节性分析', summary, samples,
      columns: ['月份', '同期均值 / 年数', ...result.years],
      rows: result.months.map(row => [row.month, format(row.average) + ' / ' + row.yearCount,
        ...result.years.map(year => row.cells[year] ? format(row.cells[year].average) + '（' + row.cells[year].count + ' 条）' : '—')]) };
  }
  if (!result.pairs?.length || !selected.value || result.reason) return null;
  const spread = tab.value === 'spread';
  const samples = result.pairs.map(row => spread ? [row.day, row.x, row.y, row.value] : [row.day, row.x, row.y]);
  summary.splice(1, 0, '数据来源 Y：' + labelOf(selected.value));
  summary.push('同日有效样本：' + samples.length + '；' + samples[0][0] + ' 至 ' + samples.at(-1)[0]);
  let title = tab.value === 'fit' ? '线性拟合' : '相关性分析';
  if (spread) {
    title = { difference: '价差', basis: '基差', ratio: '比价' }[spreadMode.value];
    const isRatio = spreadMode.value === 'ratio';
    const xUnit = (props.series.unit || '').trim(), yUnit = (comparison.value.unit || '').trim();
    const unit = isRatio ? (xUnit && xUnit === yUnit ? '无量纲' : (xUnit || '未标注') + ' / ' + (yUnit || '未标注')) : xUnit;
    summary.push((isRatio ? 'X ÷ Y' : spreadMode.value === 'basis' ? 'X（现货）− Y（期货）' : 'X − Y') +
      '；最新值 ' + format(result.latest.value) + ' ' + unit +
      '；区间历史分位 ' + format(result.percentile) + '%（小于或等于最新值的样本占比）');
    if (result.zeroCount) summary.push('已排除分母为零的日期：' + result.zeroCount);
  } else {
    summary.push('Pearson r = ' + format(result.r));
    if (tab.value === 'fit') summary.push('Y = ' + format(result.slope) + ' × X ' +
      (result.intercept < 0 ? '− ' : '+ ') + format(Math.abs(result.intercept)) + '；R² = ' + format(result.r2));
  }
  return { title, summary, samples, plot: analysisPlot(samples, spread ? 'spread' : 'scatter', tab.value === 'fit' ? result : null) };
});
const canCite = computed(() => !!citation.value && citation.value.samples.length <= 5000 && (citation.value.columns?.length || 0) <= 102);
function openTargets() {
  if (!targets.value.length) return ElMessage.warning('请先创建研报草稿，或确认你有可编辑章节。');
  const preferred = targets.value.find(item => String(item.id) === String(props.preferredReportId));
  if (preferred) {
    targetReport.value = preferred.id;
    if (preferred.sections.some(item => item.id === props.preferredSectionId)) {
      targetSection.value = props.preferredSectionId;
    }
  }
  showTargets.value = true;
}
async function cite() {
  if (!canCite.value || !targetSections.value.some(item => item.id === targetSection.value)) return;
  try {
    stageAnalysis(targetReport.value, targetSection.value, citation.value);
    await router.push({ name: 'editor', params: { id: targetReport.value }, query: { analysis: '1' } });
  } catch (error) {
    ElMessage.error(error.message || '无法打开研报编辑器');
  }
}

const plot = computed(() => {
  const { pairs, slope, intercept } = analysis.value;
  if (!Number.isFinite(slope)) return null;
  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
  for (const point of pairs) {
    minX = Math.min(minX, point.x); maxX = Math.max(maxX, point.x);
    minY = Math.min(minY, point.y); maxY = Math.max(maxY, point.y);
  }
  const start = slope * minX + intercept, end = slope * maxX + intercept;
  if (tab.value === 'fit') {
    minY = Math.min(minY, start, end); maxY = Math.max(maxY, start, end);
  }
  const x = value => 40 + (value - minX) / (maxX - minX) * 480;
  const y = value => 192 - (value - minY) / (maxY - minY) * 180;
  const step = Math.ceil(pairs.length / 600);
  return { fitStart: y(start), fitEnd: y(end), points: pairs.filter((_, i) => i % step === 0)
    .map(point => ({ day: point.day, x: x(point.x), y: y(point.y) })) };
});
</script>

<style scoped>
.target-picker { display: flex; flex-wrap: wrap; gap: 8px; }
.target-picker .el-select { flex: 1 1 180px; }
.spread-mode { margin: 10px 0; }
.comparison { width: min(100%, 420px); }
svg { display: block; width: 100%; max-height: 260px; margin-top: 12px; }
small { color: var(--el-text-color-secondary); }
</style>
