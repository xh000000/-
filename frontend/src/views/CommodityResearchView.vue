<template>
  <PageContainer title="品种研究">
    <template #actions>
      <ResearchBasket :preferred-report-id="originReport?.id" :preferred-section-id="originSection" />
      <ResearchTemplates v-if="commodity" :key="'templates-' + commodity.id" :commodity="commodity"
        :settings="templateSettings" :disabled="loading || !!indicatorError" @apply="applyTemplate" />
      <el-button v-if="commodity" @click="router.push({ name: 'researchCalendar', query: { commodity: String(commodity.id), report: route.query.report, section: route.query.section } })">研究日历</el-button>
      <el-button v-if="originReport" @click="returnToReport">返回研报章节</el-button>
      <el-button :loading="loading" :disabled="!commodity" @click="refreshResearch">刷新研究数据</el-button></template>

    <div class="commodity-picker panel">
      <label for="research-commodity">研究品种</label>
      <el-select id="research-commodity" :model-value="commodity?.id" filterable
        placeholder="选择品种" aria-label="研究品种" @change="chooseCommodity">
        <el-option-group v-for="sector in sectors" :key="sector.name" :label="sector.name">
          <el-option v-for="item in sector.items" :key="item.id" :value="item.id"
            :label="[item.name, item.code].filter(Boolean).join(' · ')" />
        </el-option-group>
      </el-select>
    </div>
    <el-empty v-if="!commodity" description="品种库暂无启用的研究品种" />
    <template v-else>
    <section class="panel workspace-section" aria-label="指标概览">
      <h2>指标概览</h2>
      <el-alert v-if="indicatorError" :title="indicatorError" type="error" :closable="false" />
      <div v-else v-loading="loading" class="market-grid">
        <article v-for="group in groups" :key="group.id" class="market-card">
          <h3>{{ group.label }}</h3>
          <el-select v-if="group.items.length > 1 || (group.items.length && !selected[group.id])" v-model="choices[group.id]" :aria-label="'选择' + group.label" filterable>
              <el-option v-for="item in group.items" :key="keyOf(item)" :value="keyOf(item)" :label="labelOf(item)" />
          </el-select>
          <template v-if="selected[group.id]">
            <strong>{{ format(selected[group.id].last_value) }} <small>{{ selected[group.id].unit }}</small></strong>
            <p class="caption">{{ labelOf(selected[group.id]) }} · {{ selected[group.id].last_date || '无日期' }}</p>
            <el-tag v-if="selected[group.id].stale" type="warning">数据滞后 {{ selected[group.id].stale_days }} 天</el-tag>
          </template>
          <p v-else-if="!loading" class="caption">{{ group.items.length ? "请选择指标" : "未找到入库的" + commodity.name + group.label + "指标" }}</p>
        </article>
      </div>
      <p v-if="!indicatorError && catalog.length" class="caption">匹配 {{ catalog.length }} 条{{ commodity.name }}指标序列。优先按指标管理里的品种绑定识别，历史未绑定指标按名称、别名或代码匹配。</p>
    </section>

    <section class="panel workspace-section" aria-label="品种分析">
      <h2>基差与季节性</h2>
      <div class="analysis-grid">
        <article class="market-card">
          <h3>现货基差</h3>
          <el-select v-model="basisDays" aria-label="基差观察区间">
            <el-option v-for="days in [30, 90, 180, 365]" :key="days" :value="days" :label="'最近 ' + days + ' 天'" />
          </el-select>
          <p class="caption">用上方现货减期货，按同日样本计算。请选择同口径报价与对应合约。</p>
          <template v-if="basis">
            <strong>{{ format(basis.latest.value) }} <small>{{ selected.spot.unit }}</small></strong>
            <p class="caption">{{ basis.latest.day }} · 近 {{ basisDays }} 天分位 {{ format(basis.percentile) }}% · {{ basis.pairs.length }} 个共同日期</p>
          </template>
          <p v-else-if="basisLoading" role="status" class="caption">正在计算基差…</p>
          <p v-else class="caption">{{ basisHint }}</p>
          <el-button :disabled="!basis" @click="openAnalysis(selected.spot, 'spread', selected.futures)">查看基差走势</el-button>
        </article>
        <article class="market-card">
          <h3>季节性</h3>
          <p class="caption">查看各年月度均值和历史同期表现，可将分析快照引用到研报。</p>
          <el-select v-model="seasonalKey" :disabled="!catalog.length" filterable placeholder="选择指标" aria-label="选择季节性指标">
            <el-option v-for="item in catalog" :key="keyOf(item)" :value="keyOf(item)" :label="labelOf(item)" />
          </el-select>
          <el-button :disabled="!seasonal" :loading="analysisLoading" @click="openAnalysis(seasonal, 'seasonality')">查看季节性</el-button>
        </article>
      </div>
    </section>

    <TermStructure :key="commodity.id" :indicators="catalog" :commodity="commodity" :today="today"
      :preferred-report-id="originReport?.id" :preferred-section-id="originSection"
      @history="({ near, far }) => openAnalysis(near, 'spread', far, 'difference')" />

    <PositionTracking :key="'positions-' + commodity.id" :indicators="catalog" :commodity="commodity" :today="today"
      :preferred-report-id="originReport?.id" :preferred-section-id="originSection" />

    <MemberPositions :key="'member-positions-' + commodity.id" :commodity="commodity" :today="today" />

    <SupplyBalance :key="'balance-' + commodity.id" :commodity="commodity" :today="today"
      :preferred-report-id="originReport?.id" :preferred-section-id="originSection" />

    <PlantMaintenance @changed="timelineVersion++" :key="'plants-' + commodity.id" :commodity="commodity" :today="today"
      :preferred-report-id="originReport?.id" :preferred-section-id="originSection" />

    <ResearchTimeline :key="'timeline-' + commodity.id" :commodity="commodity" :today="today"
      :reports="published" :viewpoints="viewpoints" :viewpoint-error="viewpointError"
      :viewpoints-loading="loading" :refresh-version="timelineVersion" @refresh-viewpoints="load" />

    <div class="analysis-grid">
      <section class="panel workspace-section">
        <div class="section-heading"><h2>最新已发布研报</h2><router-link :to="{name:'reports'}">研报中心</router-link></div>
        <ul v-if="published.length" class="research-list">
          <li v-for="item in published.slice(0, 6)" :key="item.id">
            <router-link :to="{name:'editor',params:{id:item.id},query:{mode:'view'}}">{{ item.title }}</router-link>
            <span class="caption">{{ (item.published_at || '').slice(0, 10) }}</span>
          </li>
        </ul>
        <p v-else class="caption">暂无可见的{{ commodity.name }}相关已发布研报。</p>
      </section>

      <section class="panel workspace-section">
        <div class="section-heading"><h2>待回溯观点</h2><router-link :to="{name:'viewpoints'}">观点跟踪</router-link></div>
        <el-alert v-if="viewpointError" :title="viewpointError" type="error" :closable="false" />
        <ul v-else-if="pending.length" class="research-list">
          <li v-for="item in pending" :key="item.id">
            <div><el-tag size="small">{{ item.direction || '未标注' }}</el-tag> <span>{{ item.basis || '暂无观点说明' }}</span></div>
            <span class="caption">{{ item.expire_date ? (item.expire_date <= today ? '已到期 · ' : '观察截止 · ') + item.expire_date : '未设观察截止日' }}</span>
          </li>
        </ul>
        <p v-else-if="!loading" class="caption">暂无可见的{{ commodity.name }}在途观点。</p>
      </section>
    </div>

    <IndicatorAnalysis v-if="detail" :key="detail.id" v-model="analysisVisible" :indicator="detail.indicator"
      :series="detail.series" :indicators="catalog" :range="detail.range" :initial-tab="detail.tab"
      :initial-comparison="detail.comparison" :initial-spread-mode="detail.spreadMode" :preferred-report-id="originReport?.id" :preferred-section-id="originSection" />
    </template>
  </PageContainer>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage } from 'element-plus';
import ResearchBasket from '../components/ResearchBasket.vue';
import PageContainer from '../components/PageContainer.vue';
import ResearchTimeline from '../components/ResearchTimeline.vue';
import PlantMaintenance from '../components/PlantMaintenance.vue';
import SupplyBalance from '../components/SupplyBalance.vue';
import ResearchTemplates from '../components/ResearchTemplates.vue';
import MemberPositions from '../components/MemberPositions.vue';
import PositionTracking from '../components/PositionTracking.vue';
import TermStructure from '../components/TermStructure.vue';
import IndicatorAnalysis from '../components/IndicatorAnalysis.vue';
import { api } from '../api';
import { commodities, reports } from '../store/session';
import { compareSpread } from '../utils/indicatorAnalysis';

const route = useRoute(), router = useRouter();
const originReport = computed(() => reports.value.find(item => String(item.id) === route.query.report));
const originSection = computed(() => typeof route.query.section === 'string' ? route.query.section : undefined);
function returnToReport() {
  if (!originReport.value) return;
  router.push({ name: 'editor', params: { id: originReport.value.id }, query: {
    section: originSection.value, ...(route.query.mode === 'view' ? { mode: 'view' } : {}),
  } });
}
const sectors = computed(() => {
  const nodes = new Map(commodities.value.map(item => [item.id, item]));
  const grouped = new Map();
  for (const item of commodities.value) {
    const parent = nodes.get(item.parent_id);
    if (!item.enabled || !parent?.enabled) continue;
    if (!grouped.has(parent.name)) grouped.set(parent.name, []);
    grouped.get(parent.name).push(item);
  }
  return [...grouped].map(([name, items]) => ({ name, items }));
});
const commodity = computed(() => {
  const choices = sectors.value.flatMap(sector => sector.items);
  const requested = route.query.commodity;
  return choices.find(item => String(item.id) === requested || item.name === requested)
    || choices.find(item => item.code === 'CU') || choices[0] || null;
});
function chooseCommodity(id) {
  router.replace({ name: 'commodityResearch', query: { ...route.query, commodity: String(id) } });
}
let loadRevision = 0;
let analysisRevision = 0;

const catalog = ref([]), viewpoints = ref([]), timelineVersion = ref(0);
const loading = ref(false), indicatorError = ref(''), viewpointError = ref('');
const choices = reactive({});
const seasonalKey = ref('');
const basis = ref(null), basisLoading = ref(false), basisError = ref('');
const analysisVisible = ref(false), analysisLoading = ref(false), detail = ref(null);
let sequence = 0;
const keyOf = item => JSON.stringify([item.source, item.indicator, item.unit]);
const labelOf = item => item.source + ' / ' + item.indicator;
const format = value => Number.isFinite(value) ? new Intl.NumberFormat('zh-CN', { maximumSignificantDigits: 7 }).format(value) : '—';
const isoDay = date => new Intl.DateTimeFormat('sv-SE', {timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit'}).format(date);
const today = isoDay(new Date());
const basisDays = ref(365);
const basisRange = computed(() => [isoDay(new Date(Date.now() - (basisDays.value - 1) * 86400000)), today]);
const groupDefs = [
  { id: 'spot', label: '现货', match: item => item.metric === 'spot' || /现货/.test(item.indicator) && !/价差|基差|比价|升贴水/.test(item.indicator) },
  { id: 'futures', label: '期货', match: item => ['close', 'settle'].includes(item.metric) || /期货.*价|收盘价|结算价/.test(item.indicator) },
  { id: 'inventory', label: '库存', match: item => item.metric === 'inventory' || /库存/.test(item.indicator) },
];
const groups = computed(() => groupDefs.map(group => ({
  ...group, items: catalog.value.filter(item => group.match(item) && Number.isFinite(item.last_value) &&
    (group.id !== 'futures' || !groupDefs[0].match(item) && !/价差|基差|比价|升贴水/.test(item.indicator))),
})));
const selected = computed(() => Object.fromEntries(groups.value.map(group =>
  [group.id, group.items.find(item => keyOf(item) === choices[group.id]) || null])));
const seasonal = computed(() => catalog.value.find(item => keyOf(item) === seasonalKey.value));
function indicatorSetting(item) {
  return item ? { source: item.source, indicator: item.indicator, unit: item.unit || '' } : null;
}
const templateSettings = computed(() => ({
  basis_days: basisDays.value,
  ...Object.fromEntries(groups.value.map(group => [group.id, indicatorSetting(selected.value[group.id])])),
  seasonal: indicatorSetting(seasonal.value),
}));
function applyTemplate(settings) {
  const missing = [];
  function resolve(items, saved, label) {
    if (!saved) return items.length === 1 ? keyOf(items[0]) : '';
    const match = items.find(item => item.source === saved.source && item.indicator === saved.indicator &&
      (item.unit || '') === saved.unit);
    if (!match) missing.push(label + '（' + saved.indicator + '）');
    return match ? keyOf(match) : '';
  }
  for (const group of groups.value) choices[group.id] = resolve(group.items, settings[group.id], group.label);
  seasonalKey.value = resolve(catalog.value, settings.seasonal, '季节性');
  basisDays.value = settings.basis_days;
  if (missing.length) ElMessage.warning('已载入可用设置，未找到原指标：' + missing.join('、'));
  else ElMessage.success('已载入研究模板');
}

const basisHint = computed(() => basisError.value || (selected.value.spot && selected.value.futures
  ? '缺少可计算的同日数据。' : '请先核对并选择现货和期货指标。'));
function parse(value) {
  try { return typeof value === 'string' ? JSON.parse(value) : value; } catch { return null; }
}
const published = computed(() => {
  const current = commodity.value;
  if (!current) return [];
  return reports.value.filter(item => item.status === '已发布' && (
    item.commodity === current.name || (parse(item.config_snapshot)?.sections || []).some(section =>
      (section.commodity_ids || []).some(id => Number(id) === Number(current.id)))))
    .sort((a, b) => (b.published_at || '').localeCompare(a.published_at || '') || b.id - a.id);
});
const pending = computed(() => viewpoints.value.filter(item => item.status === '在途').sort((a, b) =>
  (a.expire_date || '9999').localeCompare(b.expire_date || '9999') || b.id - a.id).slice(0, 6));

function series(item, range) {
  const query = new URLSearchParams({ source: item.source, indicator: item.indicator });
  if (range) { query.set('start', range[0]); query.set('end', range[1]); }
  return api('data/series?' + query);
}

watch([() => selected.value.spot, () => selected.value.futures, basisRange], async ([spot, futures, range], _, cleanup) => {
  let active = true;
  cleanup(() => { active = false; });
  basis.value = null; basisError.value = ''; basisLoading.value = false;
  if (!spot || !futures) return;
  if (!spot.unit || spot.unit !== futures.unit) {
    basisError.value = '现货和期货需要使用相同且明确的单位。';
    return;
  }
  basisLoading.value = true;
  try {
    const [x, y] = await Promise.all([series(spot, range), series(futures, range)]);
    if (!active) return;
    const result = compareSpread(x.points || [], y.points || [], 'basis');
    basis.value = result.latest ? result : null;
  } catch (error) {
    if (active) basisError.value = error.message || '基差计算失败';
  } finally {
    if (active) basisLoading.value = false;
  }
});

async function openAnalysis(indicator, tab, comparison, spreadMode = 'basis') {
  if (analysisLoading.value) return;
  const revision = ++analysisRevision;
  analysisLoading.value = true;
  try {
    const range = tab === 'spread' ? basisRange.value : null;
    const result = await series(indicator, range);
    if (revision !== analysisRevision) return;
    detail.value = { id: ++sequence, indicator, tab, comparison, range, series: result, spreadMode };
    analysisVisible.value = true;
  } catch (error) {
    if (revision === analysisRevision) ElMessage.error(error.message || '无法读取指标序列');
  } finally {
    if (revision === analysisRevision) analysisLoading.value = false;
  }
}

function refreshResearch() {
  timelineVersion.value++;
  return load();
}
async function load() {
  const revision = ++loadRevision;
  indicatorError.value = ''; viewpointError.value = '';
  const name = commodity.value?.name;
  loading.value = !!name;
  if (!name) return;
  const query = new URLSearchParams({ commodity: name });
  const [indicatorsResult, viewpointsResult] = await Promise.allSettled([
    api('data/indicators?' + query), api('viewpoints?' + query + '&include_history=1'),
  ]);
  if (revision !== loadRevision) return;
  if (indicatorsResult.status === 'fulfilled') {
    catalog.value = (indicatorsResult.value.indicators || [])
      .sort((a, b) => (b.last_date || '').localeCompare(a.last_date || '') || labelOf(a).localeCompare(labelOf(b)));
    for (const group of groups.value) {
      if (!group.items.some(item => keyOf(item) === choices[group.id])) {
        choices[group.id] = group.items.length === 1 ? keyOf(group.items[0]) : '';
      }
    }
    if (!seasonal.value) seasonalKey.value = catalog.value[0] ? keyOf(catalog.value[0]) : '';
  } else {
    catalog.value = [];
    indicatorError.value = indicatorsResult.reason?.message || '读取品种指标失败';
  }
  if (viewpointsResult.status === 'fulfilled') viewpoints.value = viewpointsResult.value.items || [];
  else {
    viewpoints.value = [];
    viewpointError.value = viewpointsResult.reason?.message || '读取品种观点失败';
  }
  loading.value = false;
}
watch(() => commodity.value?.id, () => {
  analysisRevision++;
  analysisLoading.value = false;
  analysisVisible.value = false;
  detail.value = null;
  catalog.value = [];
  viewpoints.value = [];
  basis.value = null;
  basisError.value = '';
  basisLoading.value = false;
  seasonalKey.value = '';
  basisDays.value = 365;
  for (const group of groupDefs) delete choices[group.id];
  load();
}, { immediate: true });
</script>

<style scoped>
.commodity-picker { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; padding: 12px 18px; margin-bottom: 16px; }
.commodity-picker .el-select { width: min(100%, 340px); }
.workspace-section { padding: 18px; margin-bottom: 16px; min-width: 0; }
h2 { margin: 0 0 12px; font-size: 17px; }
h3 { margin: 0 0 8px; font-size: 15px; }
.market-grid, .analysis-grid { display: grid; gap: 12px; grid-template-columns: repeat(2, minmax(0, 1fr)); }
.market-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.market-card { border: 1px solid var(--el-border-color-light); border-radius: 8px; padding: 12px; min-width: 0; }
.market-card strong { display: block; margin-top: 8px; font-size: 23px; }
.market-card small { font-size: 12px; }
.market-card .el-select { max-width: 330px; margin: 0 8px 6px 0; }
.section-heading { display: flex; justify-content: space-between; gap: 8px; }
.research-list { list-style: none; padding: 0; margin: 0; }
.research-list li { display: grid; gap: 4px; border-bottom: 1px solid var(--el-border-color-lighter); padding: 8px 0; overflow-wrap: anywhere; }
.research-list li:last-child { border-bottom: 0; }
@media (max-width: 720px) { .market-grid, .analysis-grid { grid-template-columns: 1fr; } }
</style>
