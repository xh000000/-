<template>
  <section class="panel comparison" aria-label="多指标对比">
    <div class="compare-controls">
      <h3>{{ weeklyGroup ? weeklyGroup.name : '多指标对比' }}</h3>
      <el-button v-if="!weeklyGroup" link @click="$emit('clear')">清空</el-button>
      <AddToResearchBasket :kind="weeklyGroup ? '周报图表' : '指标图表'" label="图表加入素材篮" :snapshots="snapshots" />
      <ResearchSnapshotCitation label="整组引用到研报" :snapshots="snapshots" />
    </div>
    <div class="compare-controls">
      <el-tag v-for="(item, index) in items" :key="index" :closable="!weeklyGroup" @close="$emit('remove', item)">
        {{ item.indicator }} · {{ item.source }}{{ (item.data_nature === 'sample' || isSampleSource(item.source)) ? '（模拟／样例）' : '' }}{{ item.unit ? ' · ' + item.unit : '' }}
      </el-tag>
    </div>
    <p v-if="items.length < 2" class="caption">再勾选至少一个指标即可对比。</p>
    <template v-else>
      <div v-if="!runReceipt" class="compare-controls">
        <el-date-picker v-model="customRange" type="daterange" value-format="YYYY-MM-DD"
          start-placeholder="开始日期" end-placeholder="结束日期" range-separator="至" unlink-panels />
        <el-button v-for="days in chartLookbacks" :key="days" size="small"
          :type="!customRange && lookback === days ? 'primary' : ''"
          @click="customRange = null; lookback = days">近 {{ days }} 天</el-button>
        <span class="caption">{{ dateRange.join(' 至 ') }}{{ customRange ? '' : '（截至所选指标最新日期）' }}</span>
      </div>
      <p v-if="runReceipt" class="caption" role="status">固定回执快照 #{{ runReceipt.id }} · {{ runReceipt.range.join(' 至 ') }}。图表、异常和引用均使用本次快照；重新读取请使用页面的「读取已入库数据」。</p>
      <form v-if="!weeklyGroup" class="compare-controls" @submit.prevent="saveWeekly">
        <input v-model.trim="weeklyName" maxlength="60" aria-label="图表组名称" placeholder="例如：铜周报">
        <el-button native-type="submit" :disabled="!weeklyName || !baseline || !!customRange">保存为周报图表组</el-button>
        <span v-if="customRange" class="caption">保存图表组前请选择滚动日期区间。</span>
      </form>
      <div v-loading="loading">
        <p v-if="rangeError" role="alert">{{ rangeError }}</p>
        <template v-if="!loading && !rangeError">
          <p v-if="result.some(item => item.error)" class="caption">全部所选指标有数据后可整组引用。可调整日期区间或移除无数据指标。</p>
          <section v-if="weeklyGroup && preview.length" class="weekly-preview" aria-label="换周更新预览">
            <div class="compare-controls">
              <h4>换周更新预览</h4>
              <el-button v-if="weeklyGroup.can_edit !== false" :disabled="!baseline || !!customRange || lookback !== weeklyGroup.lookback"
                @click="$emit('update-weekly', baseline)">保存本期为下次基准</el-button>
            </div>
            <p class="caption">上期基准 {{ weeklyGroup.baseline.range.join(' 至 ') }}。仅比较重叠日期的历史数值。未配置发布频率，无法据此判定应更新日期或整体完整率。</p>
            <table>
              <thead><tr><th>指标／来源</th><th>基准最新日期</th><th>当前最新日期</th><th>变化</th></tr></thead>
              <tbody>
                <tr v-for="item in preview" :key="item.index">
                  <td>{{ item.indicator }} · {{ item.source }}</td>
                  <td>{{ item.oldLatest || '—' }}</td><td>{{ item.latest || '—' }}</td>
                  <td>{{ item.status }}
                    <details v-if="item.revised.length">
                      <summary>查看修订值</summary>
                      <ul><li v-for="[day, value] in item.revised" :key="day">{{ day }}：{{ format(value) }} → {{ format(item.values.get(day)) }}</li></ul>
                    </details>
                  </td>
                </tr>
              </tbody>
            </table>
          </section>
          <section v-if="weeklyGroup" class="weekly-preview" aria-label="本期异动">
            <div class="compare-controls">
              <h4>本期异动</h4>
              <AddToResearchBasket kind="本期异动" label="异动加入素材篮" :snapshots="anomalySnapshots" />
              <ResearchSnapshotCitation label="引用异动到研报" :snapshots="anomalySnapshots" />
            </div>
            <p class="caption">检查基准之后新增的观测，与同指标上一有效观测比较。区间规则只记录从阈值边界内越界的观测，前值为零时跳过百分比规则。</p>
            <p class="caption">本次检查 {{ result.length }} 条指标 · 命中 {{ anomalyRows.length }} 项 · {{ result.filter(item => item.error).length }} 条指标缺项或读取失败</p>
            <p v-if="anomalyUnavailable.length" class="caption">无法检查：{{ anomalyUnavailable.join('、') }}（取数失败、缺少基准或连续观测不足）</p>
            <details v-if="weeklyGroup.can_edit !== false">
              <summary>设置异动规则</summary>
              <form @submit.prevent="saveRules">
                <table>
                  <thead><tr><th>指标／单位</th><th>下限</th><th>上限</th><th>变化幅度（%）</th></tr></thead>
                  <tbody><tr v-for="(item, index) in items" :key="chartSeriesKey(item)">
                    <td>{{ item.indicator }} · {{ item.source }} · {{ item.unit || '—' }}</td>
                    <td v-for="field in ruleFields" :key="field.key">
                      <input v-model="ruleInputs[index][field.key]" type="number" step="any"
                        :aria-label="item.indicator + ' ' + field.label" placeholder="留空关闭">
                    </td>
                  </tr></tbody>
                </table>
                <p v-if="ruleError" role="alert">{{ ruleError }}</p>
                <el-button native-type="submit" size="small">保存异动规则</el-button>
              </form>
            </details>
            <p v-if="!hasRules" class="caption">设置至少一条规则即可检查。</p>
            <p v-else-if="!anomalyRows.length" class="caption">可检查的新增观测暂无命中。</p>
            <div v-else class="anomaly-results">
              <table>
                <thead><tr><th>指标／来源</th><th>上一观测</th><th>触发观测</th><th>变化幅度</th><th>命中规则</th></tr></thead>
                <tbody><tr v-for="hit in anomalyRows" :key="hit.index + ':' + hit.day">
                  <td>{{ hit.indicator }} · {{ hit.source }}{{ isSampleSource(hit.source) ? '（模拟／样例）' : '' }} · {{ hit.unit || '—' }}</td>
                  <td>{{ hit.priorDay }} · {{ format(hit.priorValue) }}</td>
                  <td>{{ hit.day }} · {{ format(hit.value) }}</td>
                  <td>{{ Number.isFinite(hit.percent) ? format(hit.percent) + '%' : '—' }}</td>
                  <td>{{ hit.reasons.join('、') }}</td>
                </tr></tbody>
              </table>
            </div>
          </section>
          <div v-if="dates.length" class="compare-controls">
            <label for="comparison-date">观测日期</label>
            <select id="comparison-date" v-model="activeDate">
              <option v-for="day in dates" :key="day" :value="day">{{ day }}</option>
            </select>
            <span class="caption">移动鼠标可联动各图。缺失观测显示为「—」。</span>
          </div>
          <figure v-for="group in groups" :key="group.key">
            <figcaption>{{ group.label }} · {{ format(group.low) }} 至 {{ format(group.high) }}</figcaption>
            <svg viewBox="0 0 720 150" role="img" :aria-label="group.label + '时序图'" @pointermove="pickDate">
              <line v-for="y in [12, 75, 138]" :key="y" x1="12" x2="708" :y1="y" :y2="y" class="gridline" />
              <line v-if="activeDate" :x1="x(activeDate)" :x2="x(activeDate)" y1="12" y2="138" class="cursorline" />
              <g v-for="item in group.series" :key="item.index" :stroke="item.color">
                <polyline :points="item.line" fill="none" stroke-width="2" />
                <circle v-if="item.values.has(activeDate) || item.samples.length === 1"
                  :cx="x(item.values.has(activeDate) ? activeDate : item.samples[0][0])"
                  :cy="group.y(item.values.get(activeDate) ?? item.samples[0][1])" r="4" :fill="item.color" />
              </g>
            </svg>
          </figure>
          <table v-if="result.length">
            <thead><tr><th>指标／来源</th><th>单位</th><th>{{ activeDate || '观测值' }}</th><th>区间覆盖</th></tr></thead>
            <tbody><tr v-for="item in result" :key="item.index">
              <td><span :style="{ color: item.color }" aria-hidden="true">●</span> {{ item.indicator }} · {{ item.source }}</td>
              <td>{{ item.unit || '—' }}</td>
              <td>{{ format(item.values.get(activeDate)) }}</td>
              <td>{{ item.error || item.samples.length + ' 个观测日' }}{{ item.conflicts ? ' · 排除 ' + item.conflicts + ' 个冲突日' : '' }}</td>
            </tr></tbody>
          </table>
          <el-button v-if="!runReceipt && result.some(item => item.failed)" link type="primary" @click="retry++">重试取数</el-button>
        </template>
      </div>
    </template>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { api } from '../api';
import { analysisPlot } from '../utils/analysisCitation';
import { chartSeriesKey, chartLookbacks, isSampleSource, weeklyChanges, weeklyAnomalies } from '../utils/weeklyChartGroup';
import { dailyValues } from '../utils/indicatorAnalysis';
import AddToResearchBasket from './AddToResearchBasket.vue';
import ResearchSnapshotCitation from './ResearchSnapshotCitation.vue';

const props = defineProps({ items: { type: Array, required: true }, weeklyGroup: Object, runReceipt:Object });
const emit = defineEmits(['remove', 'clear', 'save-weekly', 'update-weekly', 'update-rules']);
const colors = ['#2676cb', '#bc5322', '#16816c', '#8356c7'];
const customRange = ref(null), lookback = ref(props.weeklyGroup?.lookback || 90), retry = ref(0);
const ruleFields = [{ key:'min', label:'下限' }, { key:'max', label:'上限' }, { key:'percent', label:'变化幅度' }];
const ruleInputs = ref(props.items.map(item => ({ ...props.weeklyGroup?.rules?.[chartSeriesKey(item)] })));
const ruleError = ref('');
function saveRules() {
  const rules = {};
  ruleError.value = '';
  for (const [index, item] of props.items.entries()) {
    const rule = {};
    for (const { key } of ruleFields) {
      const value = ruleInputs.value[index]?.[key];
      if (value !== undefined && value !== '') rule[key] = Number(value);
    }
    if (Object.values(rule).some(value => !Number.isFinite(value)) ||
        (rule.min !== undefined && rule.max !== undefined && rule.min >= rule.max) ||
        (rule.percent !== undefined && rule.percent <= 0)) {
      ruleError.value = item.indicator + '：下限须小于上限，变化幅度须大于 0。';
      return;
    }
    if (Object.keys(rule).length) rules[chartSeriesKey(item)] = rule;
  }
  emit('update-rules', rules);
}
const weeklyName = ref('');
const result = ref([]), activeDate = ref(''), loading = ref(false);
const format = value => value === undefined ? '—' : value.toLocaleString('zh-CN', { maximumFractionDigits: 6 });
const dayMs = 86_400_000;
const dateRange = computed(() => {
  if (props.runReceipt) return props.runReceipt.range;
  if (customRange.value?.length === 2) return customRange.value;
  const end = props.items.map(item => Date.parse(String(item.last_date || '').slice(0, 10)))
    .filter(Number.isFinite).reduce((latest, date) => Math.max(latest, date), -Infinity);
  const last = Number.isFinite(end) ? end : Date.now();
  return [last - (lookback.value - 1) * dayMs, last].map(date => new Date(date).toISOString().slice(0, 10));
});
const rangeError = computed(() => {
  const [start, end] = dateRange.value.map(Date.parse);
  return end - start >= 5000 * dayMs ? '单次对比最多覆盖 5,000 个自然日，请缩小日期区间。' : '';
});

async function loadSeries(item, index, start, end) {
  const unit = String(item.unit || '').trim();
  const row = { ...item, unit, index, color: colors[index], values: new Map(), samples: [] };
  if (item.unavailable) return { ...row, error: '指标已不在目录中' };
  try {
    const followingDay = new Date(Date.parse(end) + dayMs).toISOString().slice(0, 10);
    const query = new URLSearchParams({ source: item.source, indicator: item.indicator, start, end: followingDay });
    const { points } = await api('data/series?' + query);
    const selected = points.filter(point => String(point.unit || '').trim() === unit &&
      String(point.date).slice(0, 10) >= start && String(point.date).slice(0, 10) <= end);
    const { values, conflicts } = dailyValues(selected.map(point => ({ ...point, unit })));
    const samples = [...values].sort(([a], [b]) => a.localeCompare(b));
    return { ...row, values, samples, conflicts, error: samples.length ? '' : '区间内无有效观测' };
  } catch {
    return { ...row, failed: true, error: '读取失败' };
  }
}

const dates = computed(() => [...new Set(result.value.flatMap(item => item.samples.map(([day]) => day)))].sort());
watch([() => props.items, dateRange, retry], async ([items, [start, end]], _, onCleanup) => {
  let cancelled = false;
  onCleanup(() => { cancelled = true; });
  result.value = [];
  activeDate.value = '';
  loading.value = items.length >= 2 && !rangeError.value;
  if (!loading.value) return;
  const rows = props.runReceipt && start === props.runReceipt.range[0] && end === props.runReceipt.range[1]
    ? items.map((item,index) => ({...item,index,color:colors[index],values:new Map(item.samples),
        error:item.error || (item.samples.length ? '' : '区间内无有效观测'),failed:Boolean(item.error)}))
    : await Promise.all(items.map((item, index) => loadSeries(item, index, start, end)));
  if (cancelled) return;
  result.value = rows;
  activeDate.value = dates.value.at(-1) || '';
  loading.value = false;
}, { immediate: true });

function x(day) {
  const [start, end] = dateRange.value.map(Date.parse);
  return start === end ? 360 : 12 + (Date.parse(day) - start) / (end - start) * 696;
}
function pickDate(event) {
  const svg = event.currentTarget;
  const transform = svg.getScreenCTM();
  if (!transform || !dates.value.length) return;
  const point = svg.createSVGPoint();
  point.x = event.clientX;
  point.y = event.clientY;
  const position = point.matrixTransform(transform.inverse()).x;
  activeDate.value = dates.value.reduce((best, day) => Math.abs(x(day) - position) < Math.abs(x(best) - position) ? day : best);
}
const groups = computed(() => {
  const grouped = new Map();
  for (const item of result.value.filter(item => item.samples.length)) {
    const key = item.unit && props.weeklyGroup?.layout !== 'individual' ? 'unit:' + item.unit : 'series:' + item.index;
    if (!grouped.has(key)) grouped.set(key, { key, label: item.unit || '未标注单位 · ' + item.indicator, series: [] });
    grouped.get(key).series.push(item);
  }
  return [...grouped.values()].map(group => {
    const values = group.series.flatMap(item => [...item.values.values()]);
    const low = Math.min(...values), high = Math.max(...values);
    const y = value => high === low ? 75 : 138 - (value - low) / (high - low) * 126;
    const series = group.series.map(item => ({
      ...item, line: item.samples.map(([day, value]) => x(day) + ',' + y(value)).join(' '),
    }));
    return { ...group, series, low, high, y };
  });
});
const allAvailable = computed(() => !loading.value && result.value.length >= 2 && result.value.every(item => !item.error));
const baseline = computed(() => allAvailable.value ? {
  range: dateRange.value,
  series: result.value.map(item => ({ key: chartSeriesKey(item), samples: item.samples })),
} : null);
const priorSeries = computed(() => new Map(
  (props.weeklyGroup?.baseline.series || []).map(item => [item.key, item])));
const rules = computed(() => props.weeklyGroup?.rules || {});
const hasRules = computed(() => Object.keys(rules.value).length > 0);
const anomalyGroups = computed(() => result.value.flatMap(item => {
  const key = chartSeriesKey(item);
  const hits = weeklyAnomalies(item, priorSeries.value.get(key), rules.value[key]);
  return hits.length ? [{ item, hits }] : [];
}));
const anomalyUnavailable = computed(() => result.value.filter(item => {
  const key = chartSeriesKey(item);
  const cutoff = priorSeries.value.get(key)?.samples.at(-1)?.[0];
  return rules.value[key] && (item.error || !cutoff || (item.samples[0]?.[0] > cutoff && item.samples.length < 2));
}).map(item => item.indicator));
const anomalyRows = computed(() => anomalyGroups.value.flatMap(({ item, hits }) =>
  hits.map(hit => ({ ...hit, index:item.index, indicator:item.indicator, source:item.source, unit:item.unit }))
).sort((a, b) => b.day.localeCompare(a.day)));
const anomalySnapshots = computed(() => anomalyGroups.value.map(({ item, hits }) => ({
  title: ('本期异动 · ' + item.indicator).slice(0, 100),
  summary: [
    '周报图表组 · ' + props.weeklyGroup.name,
    '来源：' + item.source + ((item.data_nature === 'sample' || isSampleSource(item.source)) ? '（模拟／样例）' : '') + ' · 单位：' + (item.unit || '未标注'),
    ...(props.runReceipt ? ['固定回执：#' + props.runReceipt.id + ' · 读取时间：' + props.runReceipt.executed_at] : []),
    '数据性质：' + (item.data_nature === 'sample' || isSampleSource(item.source) ? '模拟／样例' : '未核验'),
    '比较基准：' + priorSeries.value.get(chartSeriesKey(item)).samples.at(-1)[0] + ' · 命中 ' + hits.length + ' 条，明细最多显示最近 40 条。',
  ],
  samples: hits.slice().reverse().map(hit => [hit.day, hit.value]),
  columns: ['上一日期', '上一值', '触发日期', '触发值', '命中规则'],
  rows: hits.slice(0, 40).map(hit => [hit.priorDay, String(hit.priorValue), hit.day, String(hit.value), hit.reasons.join('、')]),
})));
const preview = computed(() => {
  if (!props.weeklyGroup) return [];
  const today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date());
  return result.value.map(item => ({ ...item, ...weeklyChanges(priorSeries.value.get(chartSeriesKey(item)), item, dateRange.value, today) }));
});
function saveWeekly() {
  if (!weeklyName.value || !baseline.value || customRange.value) return;
  const series = result.value.map(({ source, indicator, unit }) => ({ source, indicator, unit }));
  emit('save-weekly', { name: weeklyName.value, series, lookback: lookback.value, baseline: baseline.value });
}
const snapshots = computed(() => {
  if (!allAvailable.value) return [];
  return result.value.map(item => ({
    title: item.indicator.slice(0, 100),
    summary: [
      (props.weeklyGroup ? '周报图表组 · ' + props.weeklyGroup.name : '多指标对比') + ' · ' + dateRange.value.join(' 至 '),
      '指标：' + item.indicator + ' · 来源：' + item.source + ((item.data_nature === 'sample' || isSampleSource(item.source)) ? '（模拟／样例）' : '') + ' · 单位：' + (item.unit || '未标注'),
      ...(props.runReceipt ? ['固定回执：#' + props.runReceipt.id + ' · 读取时间：' + props.runReceipt.executed_at] : []),
      '数据性质：' + (item.data_nature === 'sample' || isSampleSource(item.source) ? '模拟／样例' : '未核验，不等同于官方认证数据'),
      '有效观测日：' + item.samples.length + ' · 同日冲突排除：' + item.conflicts + ' · 缺失值未填补',
    ],
    samples: item.samples,
    columns: ['观测日期', '观测值'],
    rows: item.samples.slice(-5).reverse().map(([day, value]) => [day, String(value)]),
    plot: analysisPlot(item.samples.map(([day, value]) => [day, 0, 0, value]), 'term'),
  }));
});
</script>

<style scoped>
.comparison { min-width: 0; overflow-x: auto; padding: 14px; }
.compare-controls { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
.compare-controls h3 { margin: 0 auto 0 0; }
.weekly-preview { margin: 12px 0; }
.anomaly-results { max-height: 300px; overflow: auto; }
.weekly-preview input { width: 115px; }
.weekly-preview h4 { margin: 0; }
figure { margin: 12px 0; }
svg { display: block; width: 100%; max-height: 210px; }
.gridline { stroke: var(--el-border-color); }
.cursorline { stroke: var(--el-text-color-secondary); stroke-dasharray: 4 4; }
table { width: 100%; border-collapse: collapse; }
th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--el-border-color); }
</style>
