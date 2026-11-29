<template>
  <section class="panel timeline" aria-label="研究脉络">
    <header>
      <h2>研究脉络</h2>
      <el-button :loading="loading" @click="refresh">刷新脉络</el-button>
    </header>
    <div class="timeline-options">
      <el-radio-group v-model="filter" aria-label="脉络类型" size="small">
        <el-radio-button value="all">全部</el-radio-button>
        <el-radio-button v-for="[key, label] in Object.entries(labels)" :key="key" :value="key">{{ label }}</el-radio-button>
      </el-radio-group>
      <span class="caption">{{ start }} 至 {{ end }}</span>
    </div>
    <p v-if="warnings.length" class="caption" role="status">{{ warnings.join('；') }}</p>
    <p v-if="loading || viewpointsLoading" class="caption">正在加载研究脉络…</p>
    <p v-else-if="!filtered.length" class="caption">所选类型在此区间暂无可显示的记录。</p>
    <ol v-if="filtered.length" class="timeline-list">
      <li v-for="item in filtered.slice(0, limit)" :key="item.key">
        <time :datetime="item.day">{{ item.day }}</time>
        <div>
          <el-tag size="small" effect="plain">{{ labels[item.type] }}</el-tag>
          <router-link v-if="item.to" :to="item.to">{{ item.title }}</router-link>
          <a v-else-if="item.href" :href="item.href" target="_blank" rel="noopener noreferrer">{{ item.title }}</a>
          <strong v-else>{{ item.title }}</strong>
          <AddToResearchBasket :kind="labels[item.type]" :snapshot="timelineMaterial(item)" size="small" />
          <p v-if="item.detail" class="caption">{{ item.detail }}</p>
        </div>
      </li>
    </ol>
    <el-button v-if="limit < filtered.length" link type="primary" @click="limit += 15">显示更多（剩余 {{ filtered.length - limit }} 条）</el-button>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import AddToResearchBasket from './AddToResearchBasket.vue';
import { api } from '../api';

const props = defineProps({
  commodity: { type: Object, required: true },
  today: { type: String, required: true },
  reports: { type: Array, required: true },
  viewpoints: { type: Array, required: true },
  viewpointError: String,
  viewpointsLoading: Boolean,
  refreshVersion: Number,
});
const emit = defineEmits(['refresh-viewpoints']);
function refresh() {
  emit('refresh-viewpoints');
  load();
}
const labels = { report:'已发布研报', viewpoint:'已确认观点', maintenance:'装置检修', calendar:'交易所事件' };
const filter = ref('all'), limit = ref(15), loading = ref(false);
const maintenance = ref([]), officialEvents = ref([]), sourceWarnings = ref([]);
const dayOf = value => String(value || '').slice(0, 10);
const shiftedDay = days => new Date(Date.parse(props.today) + days * 86_400_000).toISOString().slice(0, 10);
const start = computed(() => shiftedDay(-89));
const end = computed(() => shiftedDay(30));
const warnings = computed(() => [
  ...sourceWarnings.value, ...(props.viewpointError ? ['观点读取失败'] : []),
]);
const reportRoute = id => ({ name:'editor', params:{ id }, query:{ mode:'view' } });
const timeline = computed(() => {
  const visibleReports = new Set(props.reports.map(row => String(row.id)));
  return [
    ...props.reports.map(row => ({
      key:'report:' + row.id, type:'report', day:dayOf(row.published_at), title:row.title, to:reportRoute(row.id),
    })),
    ...props.viewpoints.map(row => ({
      key:'viewpoint:' + row.id, type:'viewpoint', day:dayOf(row.created_at),
      title:[row.direction, row.status, row.user_name].filter(Boolean).join(' · ') || '已确认观点',
      detail:[row.basis, row.expire_date && '观察截止 ' + row.expire_date].filter(Boolean).join(' · '), to:visibleReports.has(String(row.report_id)) ? reportRoute(row.report_id) : undefined,
    })),
    ...maintenance.value.flatMap(row => [
      { key:'maintenance:' + row.id + ':start', type:'maintenance', day:row.start_date,
        title:row.facility + ' · 开始检修', detail:maintenanceDetail(row) },
      { key:'maintenance:' + row.id + ':restart', type:'maintenance', day:row.restart_date,
        title:row.facility + ' · 计划复产日', detail:maintenanceDetail(row) },
    ]),
    ...officialEvents.value.map(row => ({
      key:'calendar:' + row.id, type:'calendar', day:row.event_date, title:row.title,
      href:/^https?:\/\//i.test(row.source_url || '') ? row.source_url : undefined,
      detail:[row.exchange, row.category, row.notes].filter(Boolean).join(' · '),
    })),
  ].filter(item => item.day >= start.value && item.day <= end.value)
    .sort((a, b) => b.day.localeCompare(a.day) || a.key.localeCompare(b.key));
});
function timelineMaterial(item) {
  const summary = [
    props.commodity.name + ' · ' + item.day + ' · ' + labels[item.type],
    item.title,
    item.detail,
    item.href && '官方来源：' + item.href,
    item.to && '来源：系统研报 #' + item.to.params.id,
  ].filter(Boolean);
  return { title:item.title.slice(0, 100), summary, text:summary.join('\n') };
}
const filtered = computed(() => filter.value === 'all' ? timeline.value : timeline.value.filter(item => item.type === filter.value));
watch(filter, () => { limit.value = 15; });
function maintenanceDetail(row) {
  return [row.kind === 'confirmed' ? '已确认检修' : '计划检修', row.source, row.notes].filter(Boolean).join(' · ');
}

let request = 0;
async function load() {
  const current = ++request;
  const commodityId = String(props.commodity.id);
  const month = new Date(start.value);
  const months = [];
  while (month.toISOString().slice(0, 7) <= end.value.slice(0, 7)) {
    months.push(month.toISOString().slice(0, 7));
    month.setUTCDate(1);
    month.setUTCMonth(month.getUTCMonth() + 1);
  }
  const scoped = { commodity_id: commodityId };
  loading.value = true;
  sourceWarnings.value = [];
  maintenance.value = [];
  officialEvents.value = [];
  const [events, ...plants] = await Promise.allSettled([
    api('research-calendar?' + new URLSearchParams({ ...scoped, start:start.value, end:end.value })),
    ...months.map(period => api('plant-maintenance?' + new URLSearchParams({ ...scoped, period }))),
  ]);
  if (current !== request) return;
  if (events.status === 'fulfilled') {
    officialEvents.value = (events.value.items || []).filter(row => row.official && String(row.commodity_id) === commodityId);
    if (events.value.truncated) sourceWarnings.value.push('交易所事件结果已截断');
  } else sourceWarnings.value.push('交易所事件读取失败');
  const unique = new Map();
  plants.forEach((result, index) => {
    if (result.status === 'rejected') sourceWarnings.value.push(months[index] + ' 检修记录读取失败');
    else {
      if (result.value.truncated) sourceWarnings.value.push(months[index] + ' 检修记录已截断');
      for (const row of result.value.items || []) unique.set(row.id, row);
    }
  });
  maintenance.value = [...unique.values()];
  loading.value = false;
}
watch([() => props.commodity.id, () => props.today, () => props.refreshVersion], load, { immediate:true });
</script>

<style scoped>
.timeline { padding: 14px; }
header, .timeline-options { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }
header { justify-content: space-between; margin-bottom: 10px; }
h2 { margin: 0; font-size: 1rem; }
.timeline-list { list-style: none; margin: 12px 0; padding: 0; }
li { display: grid; grid-template-columns: 100px minmax(0, 1fr); gap: 8px; padding: 8px 0; border-bottom: 1px solid var(--el-border-color-light); }
li .el-tag { margin-right: 8px; }
li p { margin: 4px 0 0; overflow-wrap: anywhere; white-space: pre-wrap; }
time { color: var(--el-text-color-secondary); }
</style>
