<template>
  <div class="indicator-page">
    <PageContainer title="指标查询">
      <template #actions>
      <ResearchBasket />
        <el-button @click="router.push({ name: 'weeklyCharts' })">周报看板</el-button>
        <el-button @click="router.push({ name: 'data' })">去数据源管理</el-button>
        <el-button :loading="loading" @click="load">刷新</el-button>
      </template>

    <div class="panel ind-filter">
      <div class="indicator-topics">
        <el-radio-group v-model="topic" aria-label="指标专题">
          <el-radio-button v-for="item in TOPICS" :key="item.key" :value="item.key">{{ item.label }}</el-radio-button>
        </el-radio-group>
      </div>
      <div class="row indicator-filters">
        <el-select v-model="selectedSources" multiple clearable filterable collapse-tags collapse-tags-tooltip
          placeholder="全部来源" aria-label="选择数据来源，可多选" class="source-select">
          <el-option v-for="item in sources" :key="item.key" :label="item.name" :value="item.key" />
        </el-select>
        <el-select v-model="commodityName" clearable filterable placeholder="全部品种" aria-label="筛选品种" class="short-filter">
          <el-option v-for="item in commodityOptions" :key="item.id" :label="[item.name, item.code].filter(Boolean).join(' · ')" :value="item.name" />
        </el-select>
        <el-select v-model="metric" clearable placeholder="全部指标类型" aria-label="筛选指标类型" class="short-filter">
          <el-option v-for="[value, label] in Object.entries(METRIC_LABELS)" :key="value" :value="value" :label="label" />
        </el-select>
        <el-input v-model="keyword" placeholder="搜索指标名、来源或单位" clearable class="indicator-search" />
        <el-button @click="resetFilters">重置</el-button>
        <span class="tiny result-summary">{{ selectedSourceName }} · {{ filtered.length }} 个指标 · {{ totalPoints.toLocaleString() }} 个数据点</span>
      </div>
    </div>

    <div class="indicator-workspace">
      <section class="panel indicator-overview" aria-label="指标速览">
        <div class="overview-header">
          <h3>指标速览</h3>
          <span class="caption">勾选 2–4 条指标对比 · 较上期以有效观测为准</span>
        </div>
        <el-table :data="filtered" :row-key="indicatorKey" :row-class-name="overviewRowClass"
          :empty-text="emptyMessage" max-height="310" size="small" v-loading="loading"
          :default-sort="{ prop: 'last_date', order: 'descending' }" @row-click="select">
          <el-table-column label="对比" width="60" align="center">
            <template #default="{row}">
              <span @click.stop>
                <input type="checkbox" :checked="comparison.some(item => indicatorKey(item) === indicatorKey(row))"
                  :disabled="comparison.length >= 4 && !comparison.some(item => indicatorKey(item) === indicatorKey(row))"
                  :aria-label="'对比 ' + row.indicator + ' · ' + row.source"
                  @change="toggleComparison(row, $event.target.checked)" />
              </span>
            </template>
          </el-table-column>
          <el-table-column prop="indicator" label="指标" sortable min-width="200" show-overflow-tooltip>
            <template #default="{row}">
              <el-button link type="primary" :aria-pressed="isActive(row)" @click.stop="select(row)">{{ row.indicator }}</el-button>
            </template>
          </el-table-column>
          <el-table-column prop="source" label="来源" sortable min-width="110" show-overflow-tooltip />
          <el-table-column prop="last_value" label="最新值" sortable min-width="95" align="right">
            <template #default="{row}"><b class="ind-num">{{ formatNumber(row.last_value) }}</b></template>
          </el-table-column>
          <el-table-column prop="last_change" label="较上期" sortable min-width="100" align="right">
            <template #default="{row}">
              <span :class="changeTone(row.last_change)" :title="row.previous_date ? '上期：' + row.previous_date : ''">{{ signed(row.last_change) }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="last_change_pct" label="变化幅度" sortable min-width="105" align="right">
            <template #default="{row}"><span :class="changeTone(row.last_change_pct)">{{ signed(row.last_change_pct, '%') }}</span></template>
          </el-table-column>
          <el-table-column prop="unit" label="单位" min-width="80" show-overflow-tooltip />
          <el-table-column prop="last_date" label="数据日期" sortable min-width="150">
            <template #default="{row}">
              {{ row.latestLabel || '—' }}
              <el-tag v-if="row.stale" size="small" type="warning" effect="plain">滞后</el-tag>
            </template>
          </el-table-column>
        </el-table>
      </section>

      <IndicatorComparison v-if="comparison.length" :items="comparison"
        @save-weekly="saveWeekly"
        @remove="item => toggleComparison(item, false)" @clear="comparison = []" />
      <div class="panel ind-detail">
        <template v-if="current && filtered.length">
          <div class="ind-detail-head">
            <div class="grow">
              <h3 class="ellipsis" :title="current.indicator">{{ current.indicator }}</h3>
              <p class="caption">
                {{ current.source }} · 单位 {{ current.unit || '—' }}
                <span v-if="current.metric_label"> · {{ current.metric_label }}</span>
              </p>
            </div>
            <el-date-picker
              v-model="range"
              type="daterange"
              value-format="YYYY-MM-DD"
              unlink-panels
              start-placeholder="开始日期"
              end-placeholder="结束日期"
              range-separator="至"
              style="width: 250px"
              @change="loadSeries"
            />
          </div>

          <div class="indicator-actions">
            <el-button v-for="days in [30, 90, 365]" :key="days" size="small" @click="setQuickRange(days)">近 {{ days }} 天</el-button>
            <el-button v-if="range" size="small" @click="setQuickRange()">全部日期</el-button>
            <el-button type="primary" plain :disabled="!series || seriesLoading" @click="analysisVisible = true">指标分析</el-button>
          </div>

          <el-tabs v-model="detailTab" class="indicator-detail-tabs">
            <el-tab-pane label="走势" name="trend" />
            <el-tab-pane label="明细" name="data" />
            <el-tab-pane label="口径" name="definition" />
          </el-tabs>
          <div v-if="detailTab === 'trend'" v-loading="seriesLoading">
          <div class="ind-stat">
            <div v-for="cell in statCells" :key="cell.label">
              <span>{{ cell.label }}</span>
              <b :class="cell.tone || ''">{{ cell.value }}</b>
            </div>
          </div>

          <div class="ind-chart">
            <svg
              v-if="chart"
              :viewBox="`0 0 ${chart.w} ${chart.h}`"
              preserveAspectRatio="none"
              role="img"
              :aria-label="`${current.indicator} 走势`"
            >
              <defs>
                <linearGradient :id="gradientId" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stop-color="#409EFF" stop-opacity="0.22" />
                  <stop offset="100%" stop-color="#409EFF" stop-opacity="0" />
                </linearGradient>
              </defs>
              <line
                v-for="tick in chart.ticks"
                :key="tick.y"
                :x1="0"
                :x2="chart.w"
                :y1="tick.y"
                :y2="tick.y"
                stroke="var(--el-border-color-lighter)"
                stroke-width="1"
                vector-effect="non-scaling-stroke"
              />
              <path :d="chart.area" :fill="`url(#${gradientId})`" />
              <path
                :d="chart.line"
                fill="none"
                stroke="#409EFF"
                stroke-width="1.6"
                stroke-linejoin="round"
                stroke-linecap="round"
                vector-effect="non-scaling-stroke"
              />
              <circle
                v-for="point in chart.points"
                :key="point.date"
                :cx="point.x"
                :cy="point.y"
                r="6"
                fill="transparent" class="trend-point" @click="openPoint(point.date)"
              >
                <title>{{ point.date }}：{{ point.value }}</title>
              </circle>
            </svg>
            <p v-else class="caption ind-chart-empty">
              {{ series && series.points.length === 1 ? '只有 1 个数据点，暂不绘制走势' : '所选区间内没有数据' }}
            </p>
            <div v-if="chart" class="ind-axis">
              <span>{{ chart.first }}</span>
              <span class="tiny">最高 {{ chart.max }} · 最低 {{ chart.min }}</span>
              <span>{{ chart.last }}</span>
            </div>
          </div>

          </div>
          <div v-else-if="detailTab === 'data'" v-loading="seriesLoading">
          <p v-if="pointDate" class="caption">当前定位：{{ pointDate }} <el-button link type="primary" @click="pointDate = ''">查看全部明细</el-button></p>
          <el-table :data="detailRows" empty-text="所选区间内没有数据" size="small" max-height="300">
            <el-table-column prop="date" label="日期" width="120" />
            <el-table-column label="数值" width="140" align="right">
              <template #default="{ row }">
                <b class="ind-num">{{ formatNumber(row.value) }}</b>
              </template>
            </el-table-column>
            <el-table-column label="较上期" width="128" align="right">
              <template #default="{ row }">
                <span v-if="row.delta !== null" class="ind-chg" :class="row.delta >= 0 ? 'up' : 'down'">
                  {{ row.delta >= 0 ? '+' : '' }}{{ formatNumber(row.delta) }}
                </span>
                <span v-else class="tiny">—</span>
              </template>
            </el-table-column>
            <el-table-column prop="uploaded_by" label="导入人" min-width="96" />
          </el-table>
          </div>
          <dl v-else class="indicator-definition">
            <dt>来源</dt><dd>{{ current.source || '—' }}</dd>
            <dt>单位</dt><dd>{{ current.unit || '未登记' }}</dd>
            <dt>数据覆盖</dt><dd>{{ current.first_date || '—' }} 至 {{ current.last_date || '—' }} · {{ current.points }} 条</dd>
            <dt>变化量</dt><dd>最新观测减上一条有效观测。观测不一定连续，基准为零时不计算变化幅度。</dd>
          </dl>
        </template>
        <div v-else class="ind-placeholder">
          <p class="caption">
            {{ emptyMessage }}
          </p>
        </div>
      </div>
    </div>
    <IndicatorAnalysis v-model="analysisVisible" :indicator="current" :series="series" :indicators="indicators" :range="range" />
    </PageContainer>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { commodities } from '../store/session';
import { ElMessage } from 'element-plus';
import IndicatorComparison from '../components/IndicatorComparison.vue';
import IndicatorAnalysis from '../components/IndicatorAnalysis.vue';
import ResearchBasket from '../components/ResearchBasket.vue';
import PageContainer from '../components/PageContainer.vue';
import { api } from '../api';
import { useWeeklyChartStorage } from '../utils/weeklyChartStorage';
import { chartSeriesKey as indicatorKey } from '../utils/weeklyChartGroup';

const METRIC_LABELS = {
  close: '收盘价', settle: '结算价', volume: '成交量', open_interest: '持仓量',
  spot: '现货价', inventory: '库存', index_close: '收盘点位',
};
const TOPICS = [
  { key: 'all', label: '全部指标' },
  { key: 'price', label: '价格与价差', metrics: ['close', 'settle', 'spot', 'index_close'], text: /报价|价格|基差|价差|比价|点位/ },
  { key: 'inventory', label: '库存与仓单', metrics: ['inventory'], text: /库存|仓单/ },
  { key: 'positions', label: '成交与持仓', metrics: ['volume', 'open_interest'], text: /成交量|成交额|持仓|净多|净空/ },
];
const GRADIENT_ID = 'ind-area-gradient';

const route = useRoute(), router = useRouter();
const indicators = ref([]);
const commodityName = ref(typeof route.query.commodity === 'string' ? route.query.commodity : '');
const metric = ref('');
const topic = ref('all');
const commodityOptions = computed(() => {
  const parents = new Set(commodities.value.filter(item => item.enabled && !item.parent_id).map(item => item.id));
  return commodities.value.filter(item => item.enabled && parents.has(item.parent_id));
});
const sources = ref([]);
const loading = ref(false);
const seriesLoading = ref(false);
const selectedSources = ref(typeof route.query.source === 'string' && route.query.source ? [route.query.source] : []);
const keyword = ref('');
const current = ref(null);
const series = ref(null);
const range = ref(null);
const analysisVisible = ref(false);
const detailTab = ref('trend');
const pointDate = ref('');
const comparison = ref([]);
const { weeklyGroups } = useWeeklyChartStorage();
const savingWeekly = ref(false);
async function saveWeekly(group) {
  if (savingWeekly.value) return;
  if (weeklyGroups.value.some(item => item.name === group.name)) return ElMessage.warning('已有同名图表组');
  const entry = { ...group, id: crypto.randomUUID() };
  savingWeekly.value = true;
  try {
    await api('weekly-boards', { ...entry, shared:false });
    ElMessage.success('已保存图表组和本期数据基准');
    router.push({ name: 'weeklyCharts', query: { group: entry.id } });
  } catch(error) { ElMessage.error(error.message || '看板保存失败'); }
  finally { savingWeekly.value = false; }
}

function toggleComparison(item, checked) {
  if (!checked) {
    comparison.value = comparison.value.filter(entry => indicatorKey(entry) !== indicatorKey(item));
  } else if (comparison.value.length < 4) {
    comparison.value = [...comparison.value, item];
  } else {
    ElMessage.info('最多对比 4 条指标，请先移除一条');
  }
}
const overviewRowClass = ({ row }) => isActive(row) ? 'active-indicator' : '';
const changeTone = value => value > 0 ? 'up' : value < 0 ? 'down' : '';
const signed = (value, suffix = '') => Number.isFinite(value) ? (value > 0 ? '+' : '') + formatNumber(value) + suffix : '—';
function openPoint(date) { pointDate.value = date; detailTab.value = 'data'; }


const gradientId = GRADIENT_ID;

const filtered = computed(() => {
  const selectedTopic = TOPICS.find(item => item.key === topic.value);
  const words = keyword.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  return indicators.value.filter(item => {
    if (selectedSources.value.length && !selectedSources.value.includes(item.source_key)) return false;
    if (metric.value && item.metric !== metric.value) return false;
    if (selectedTopic?.metrics && !selectedTopic.metrics.includes(item.metric) &&
        !selectedTopic.text.test(item.indicator || '')) return false;
    const search = [item.indicator, item.source, item.unit].join(' ').toLowerCase();
    if (!words.every(word => search.includes(word))) return false;
    return true;
  });
});

const emptyMessage = computed(() => loading.value ? '正在加载指标…'
  : keyword.value.trim() || metric.value || commodityName.value || selectedSources.value.length || topic.value !== 'all'
    ? '当前条件没有匹配指标。可清除筛选，或检查该来源是否已入库。'
    : '暂无入库指标，请先在「数据录入」导入或同步数据。');
function resetFilters() {
  keyword.value = '';
  metric.value = '';
  topic.value = 'all';
  selectedSources.value = [];
  commodityName.value = '';
}
const selectedSourceName = computed(() => !selectedSources.value.length ? '全部来源'
  : sources.value.filter(item => selectedSources.value.includes(item.key)).map(item => item.name).join('、'));
watch(filtered, rows => {
  if (rows.some(isActive)) return;
  if (rows.length) select(rows[0]);
  else { current.value = null; series.value = null; }
});

const totalPoints = computed(() => filtered.value.reduce((sum, item) => sum + item.points, 0));

const tableRows = computed(() => {
  const points = series.value?.points || [];
  return points.map((point, index) => ({
    ...point,
    delta: index && point.value !== null && points[index - 1].value !== null
      ? point.value - points[index - 1].value
      : null,
  })).slice().reverse();
});

const detailRows = computed(() => pointDate.value ? tableRows.value.filter(item => item.date === pointDate.value) : tableRows.value);

const statCells = computed(() => {
  const stats = series.value?.stats;
  if (!stats) return [];
  const pct = stats.change_pct;
  const tone = pct === null || pct === undefined ? '' : pct >= 0 ? 'up' : 'down';
  return [
    { label: '最新值', value: formatNumber(stats.last_value) },
    { label: '最新日期', value: stats.last_date || '—' },
    { label: '区间涨跌', value: pct === null || pct === undefined ? '—' : `${pct >= 0 ? '+' : ''}${pct}%`, tone },
    { label: '均值', value: formatNumber(stats.avg_value) },
    { label: '最高', value: formatNumber(stats.max_value) },
    { label: '最低', value: formatNumber(stats.min_value) },
  ];
});

const chart = computed(() => {
  const points = (series.value?.points || []).filter(p => p.value !== null);
  if (points.length < 2) return null;
  const w = 720;
  const h = 180;
  const padX = 6;
  const padY = 14;
  const values = points.map(p => p.value);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || Math.abs(max) || 1;
  const step = (w - padX * 2) / (points.length - 1);
  const coords = points.map((point, index) => ({
    date: point.date,
    value: point.value,
    x: padX + step * index,
    y: padY + (h - padY * 2) * (1 - (point.value - min) / span),
  }));
  const line = coords.map((c, i) => `${i ? 'L' : 'M'}${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(' ');
  return {
    w, h, points: coords,
    line,
    area: `${line} L${coords[coords.length - 1].x.toFixed(1)},${h} L${coords[0].x.toFixed(1)},${h} Z`,
    ticks: [0.25, 0.5, 0.75].map(ratio => ({ y: padY + (h - padY * 2) * ratio })),
    min: formatNumber(min),
    max: formatNumber(max),
    first: coords[0].date,
    last: coords[coords.length - 1].date,
  };
});

function formatNumber(value) {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  const abs = Math.abs(value);
  const digits = abs >= 1000 ? 0 : abs >= 10 ? 2 : 4;
  return Number(value).toLocaleString('zh-CN', {
    minimumFractionDigits: 0, maximumFractionDigits: digits,
  });
}

function isActive(item) {
  return current.value?.source === item.source && current.value?.indicator === item.indicator && current.value?.unit === item.unit;
}

let catalogRequest = 0;
async function load() {
  const requestId = ++catalogRequest;
  const name = commodityName.value;
  loading.value = true;
  try {
    const query = name ? '?' + new URLSearchParams({ commodity: name }) : '';
    const result = await api('data/indicators' + query);
    if (requestId !== catalogRequest) return;
    sources.value = result.sources || [];
    selectedSources.value = selectedSources.value.filter(key => sources.value.some(item => item.key === key));
    indicators.value = (result.indicators || []).map(item => ({
      ...item,
      source_key: sources.value.find(s => s.name === item.source || s.key === item.source)?.key || '',
      metric_label: METRIC_LABELS[item.metric] || '',
      latestLabel: item.last_date?.slice(0, 10),
    }));
    const still = filtered.value.find(isActive);
    if (still) {
      current.value = still;
      await loadSeries();
    } else if (filtered.value.length) select(filtered.value[0]);
    else { current.value = null; series.value = null; }
  } catch (error) {
    if (requestId === catalogRequest) {
      indicators.value = [];
      ElMessage.error(error.message || '读取指标目录失败');
    }
  } finally {
    if (requestId === catalogRequest) loading.value = false;
  }
}
watch(commodityName, () => {
  indicators.value = [];
  current.value = null;
  series.value = null;
  range.value = null;
  load();
});
watch(() => route.query.commodity, value => { commodityName.value = typeof value === 'string' ? value : ''; });
watch(() => route.query.source, value => { selectedSources.value = typeof value === 'string' && value ? [value] : []; });

function setQuickRange(days) {
  if (!days) range.value = null;
  else {
    const end = current.value?.latestLabel;
    const timestamp = Date.parse(end + 'T00:00:00Z');
    if (!Number.isFinite(timestamp)) return;
    range.value = [new Date(timestamp - (days - 1) * 86400000).toISOString().slice(0, 10), end];
  }
  loadSeries();
}

function select(item) {
  detailTab.value = 'trend';
  pointDate.value = '';
  series.value = null;
  current.value = item;
  range.value = null;
  loadSeries();
}

let seriesRequest = 0;
async function loadSeries() {
  pointDate.value = '';
  const requestId = ++seriesRequest;
  if (!current.value) return;
  const requested = current.value;
  seriesLoading.value = true;
  try {
    const query = new URLSearchParams({
      source: current.value.source,
      indicator: current.value.indicator,
    });
    if (range.value?.[0]) query.set('start', range.value[0]);
    if (range.value?.[1]) query.set('end', range.value[1]);
    const result = await api(`data/series?${query.toString()}`);
    if (requestId === seriesRequest && current.value === requested) series.value = result;
  } catch (error) {
    if (requestId === seriesRequest && current.value === requested) {
      series.value = null;
      ElMessage.error(error.message || '读取指标序列失败');
    }
  } finally {
    if (requestId === seriesRequest) seriesLoading.value = false;
  }
}

onMounted(load);
</script>

<style scoped>
.indicator-topics { margin-bottom: 10px; overflow-x: auto; }
.indicator-topics .el-radio-group { flex-wrap: nowrap; }
.indicator-workspace { display: grid; gap: 14px; }
.indicator-overview { min-width: 0; padding: 0; overflow: hidden; }
.overview-header { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 10px 14px; }
.overview-header h3 { margin: 0; font-size: 14px; }
.indicator-overview :deep(.el-table__row) { cursor: pointer; }
.indicator-overview :deep(.active-indicator > td.el-table__cell) { background: var(--el-color-primary-light-9); }
.indicator-definition { display: grid; grid-template-columns: max-content 1fr; gap: 10px 16px; margin: 10px 0; }
.indicator-definition dt { color: var(--el-text-color-secondary); }
.indicator-definition dd { margin: 0; overflow-wrap: anywhere; }
.trend-point { cursor: pointer; }
.indicator-filters, .indicator-actions { flex-wrap: wrap; gap: 8px; }
.indicator-actions { display: flex; margin: 10px 0; }
.indicator-actions .el-button { margin-left: 0; }
.short-filter { width: 145px; max-width: 100%; }
.source-select { width: 260px; max-width: 100%; }
.indicator-search { width: 300px; max-width: 100%; }
.result-summary { margin-left: auto; }
@media (max-width: 640px) { .result-summary { width: 100%; margin-left: 0; } }
</style>
