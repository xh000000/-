<template>
  <section class="panel term-section" aria-label="期限结构与跨期价差">
    <h2>期限结构与跨期价差</h2>
    <p v-if="!groups.length" class="caption">暂无可识别的分合约收盘价或结算价。请入库带合约代码的指标，例如「CU2612收盘价」。</p>
    <template v-else>
      <div class="term-controls">
        <el-select v-model="groupKey" aria-label="曲线数据口径">
          <el-option v-for="item in groups" :key="item.key" :value="item.key" :label="item.label" />
        </el-select>
        <el-date-picker v-model="day" type="date" value-format="YYYY-MM-DD" :clearable="false"
          aria-label="曲线交易日" :disabled-date="disableFuture" />
      </div>
      <p class="caption">按交割月份排列，只取所选交易日的报价。同一曲线使用相同来源、价格类型和单位。</p>
      <p v-if="loading" role="status" class="caption">正在读取合约报价…</p>
      <el-alert v-else-if="error" :title="error" type="warning" :closable="false" />
      <template v-else>
        <AnalysisSnapshot v-if="snapshot" :analysis="{ ...snapshot, samples: [] }" />
        <p v-else class="caption">该日不足两个交割月份的有效报价，暂不能绘制曲线。</p>
        <p v-if="missing.length" class="caption">缺少或报价冲突：{{ missing.join('、') }}。</p>
        <div v-if="snapshot" class="term-controls">
          <el-select v-model="nearMonth" aria-label="近月合约">
            <el-option v-for="row in curve.slice(0, -1)" :key="row.month" :value="row.month" :label="row.contract.contract" />
          </el-select>
          <el-select v-model="farMonth" aria-label="远月合约">
            <el-option v-for="row in farChoices" :key="row.month" :value="row.month" :label="row.contract.contract" />
          </el-select>
          <strong v-if="Number.isFinite(spread)">近月 − 远月：{{ display(spread) }} {{ group.unit }}</strong>
          <el-button v-if="far" @click="emit('history', { near: near.contract, far: far.contract })">查看跨期价差历史</el-button>
          <ResearchSnapshotCitation label="引用曲线到研报" :snapshot="snapshot"
            :preferred-report-id="preferredReportId" :preferred-section-id="preferredSectionId" />
        </div>
      </template>
    </template>

  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { api } from '../api';
import { analysisPlot } from '../utils/analysisCitation';
import { contractSeries, curveOn, maturityOn } from '../utils/termStructure';
import ResearchSnapshotCitation from './ResearchSnapshotCitation.vue';
import AnalysisSnapshot from './AnalysisSnapshot.vue';

const props = defineProps({ indicators: Array, commodity: Object, today: String, preferredReportId: [Number, String], preferredSectionId: String });
const emit = defineEmits(['history']);
const groups = computed(() => {
  const byKey = new Map();
  for (const row of contractSeries(props.indicators || [], props.commodity?.code)) {
    const key = JSON.stringify([row.source, row.metric, row.unit, row.prefix]);
    if (!byKey.has(key)) {
      const label = [row.source, row.prefix, row.metric === 'close' ? '收盘价' : '结算价', row.unit].join(' / ');
      byKey.set(key, { key, label, rows: [], unit: row.unit });
    }
    byKey.get(key).rows.push(row);
  }
  return [...byKey.values()].filter(item => new Set(item.rows.map(row => row.contract)).size >= 2);
});
const groupKey = ref(''), day = ref('');
const group = computed(() => groups.value.find(item => item.key === groupKey.value));
const curve = ref([]), missing = ref([]), loading = ref(false), error = ref('');
const nearMonth = ref(''), farMonth = ref('');
const near = computed(() => curve.value.find(row => row.month === nearMonth.value));
const farChoices = computed(() => near.value ? curve.value.filter(row => row.month > near.value.month) : []);
const far = computed(() => farChoices.value.find(row => row.month === farMonth.value));
const spread = computed(() => near.value && far.value ? near.value.price - far.value.price : null);
const display = number => Number(number.toPrecision(8)).toLocaleString('zh-CN');
const disableFuture = date => date.getTime() > Date.parse(props.today + 'T23:59:59+08:00');
watch(groups, rows => {
  if (!rows.some(item => item.key === groupKey.value)) groupKey.value = rows[0]?.key || '';
}, { immediate: true });
watch(groupKey, () => {
  const dates = (group.value?.rows || []).map(row => row.last_date?.slice(0, 10))
    .filter(date => /^\d{4}-\d{2}-\d{2}$/.test(date) && date <= props.today);
  day.value = dates.sort().at(-1) || props.today;
}, { immediate: true });
watch(nearMonth, () => {
  if (!farChoices.value.some(row => row.month === farMonth.value)) farMonth.value = farChoices.value[0]?.month || '';
}, { flush: 'sync' });

watch([group, day], async ([selected, tradeDay], _, cleanup) => {
  let active = true;
  cleanup(() => { active = false; });
  curve.value = []; missing.value = []; error.value = ''; loading.value = false;
  if (!selected || !tradeDay) return;
  const monthGroups = new Map();
  for (const row of selected.rows) {
    const month = maturityOn(row.delivery, tradeDay);
    if (!month) continue;
    if (!monthGroups.has(month)) monthGroups.set(month, []);
    monthGroups.get(month).push(row);
  }
  const rows = [...monthGroups.values()].filter(items => items.length === 1).map(([row]) => row);
  const duplicates = [...monthGroups.values()].filter(items => items.length > 1).flat().map(row => row.contract);
  if (!rows.length) { missing.value = duplicates; return; }
  const next = new Date(Date.parse(tradeDay + 'T00:00:00Z') + 86400000).toISOString().slice(0, 10);
  loading.value = true;
  try {
    // A bounded fan-out keeps the page responsive when an exchange lists many contracts.
    const quotes = [];
    const failed = [];
    for (let index = 0; index < rows.length && active; index += 6) {
      const batch = rows.slice(index, index + 6);
      const results = await Promise.allSettled(batch.map(async contract => {
        const query = new URLSearchParams({ source: contract.source, indicator: contract.indicator, start: tradeDay, end: next });
        const response = await api('data/series?' + query);
        return { contract, points: (response.points || []).filter(point => (point.unit || '').trim() === selected.unit) };
      }));
      results.forEach((result, i) => {
        if (result.status === 'fulfilled') quotes.push(result.value);
        else failed.push(batch[i].contract);
      });
    }
    if (!active) return;
    if (!quotes.length && failed.length) { error.value = '合约行情读取失败，请切换日期或刷新重试。'; return; }
    const result = curveOn(quotes, tradeDay);
    curve.value = result.rows;
    missing.value = [...new Set([...duplicates, ...failed, ...result.missing])];
    nearMonth.value = curve.value[0]?.month || '';
    farMonth.value = curve.value[1]?.month || '';
  } finally {
    if (active) loading.value = false;
  }
}, { immediate: true });

const snapshot = computed(() => {
  if (!group.value || curve.value.length < 2) return null;
  const data = curve.value.map(row => [row.month + '-01', row.price]);
  const plot = analysisPlot(data.map(([month, price]) => [month, 0, 0, price]), 'term');
  const summary = [
    '数据来源：' + group.value.label + '；交易日 ' + day.value + '；按交割月份排序，共 ' + data.length + ' 个合约。',
    '曲线仅使用所选日实际报价；缺失或冲突报价不补录。',
  ];
  if (near.value && far.value && Number.isFinite(spread.value)) {
    summary.push('跨期价差 ' + near.value.contract.contract + ' − ' + far.value.contract.contract + ' = ' + display(spread.value) + ' ' + group.value.unit);
  }
  if (missing.value.length) summary.push('缺少或报价冲突：' + missing.value.join('、'));
  return { title: (props.commodity?.name || '') + '期货期限结构', summary, samples: data, plot,
    columns: ['交割月份', '合约', '价格', '原始指标'],
    rows: curve.value.map(row => [row.month, row.contract.contract, display(row.price) + ' ' + group.value.unit, row.contract.indicator.slice(0, 120)]) };
});

</script>

<style scoped>
.term-section { padding: 18px; margin-bottom: 16px; }
h2 { margin: 0 0 12px; font-size: 17px; }
.term-controls { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin: 8px 0; }
.term-controls .el-select { width: min(100%, 300px); }
</style>
