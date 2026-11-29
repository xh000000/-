<template>
  <div class="research-workbench">
    <PageContainer title="工作台">
    <template #actions>
      <el-button :icon="Refresh" :loading="loading" @click="refreshWorkbench">刷新待办</el-button>
      <el-button v-if="canCreate" type="primary" :icon="Plus" @click="dialogVisible = true">新建研报</el-button>
    </template>

    <div class="dashboard-flow" :class="{'without-sidebar': !showBoards && !recent.length && !recentBoards.length, 'density-compact': compactMode}">
      <div class="workbench-intro"><div><p class="eyebrow">RESEARCH DESK</p><h1>从今天的研究开始</h1><p class="intro-copy">审批进度、研究提醒与关注数据，集中处理。</p></div><div class="desk-status"><span class="desk-date">{{ deskDate }}</span><small role="status">{{ loading ? '正在刷新…' : lastLoaded ? '最近读取 ' + lastLoaded + (hasErrors ? ' · 部分失败' : '') : '尚未读取' }}</small></div></div>
      <nav class="priority-strip" aria-label="重点待办">
        <button v-for="metric in priorityMetrics" :key="metric.key" type="button" :disabled="metric.value === null" :aria-pressed="activeTask === metric.key" @click="selectFilter(metric.key)">
          <span>{{ metric.label }}</span><strong>{{ metric.value === null ? '—' : metric.value }}</strong><small v-if="metric.value === null">{{ loading ? '读取中' : '读取失败' }}</small>
        </button>
      </nav>
      <section class="task-section primary-tasks" aria-label="需要处理">
        <div class="section-head">
          <div><h2>需要处理 <span class="section-count">{{ filteredTasks.length }}</span></h2><p class="section-caption">{{ activeFilterLabel }} · 按处理优先级排列</p></div>
          <nav class="task-filters" aria-label="筛选待办">
            <button v-for="tab in taskTabs" :key="tab.key" type="button"
              :aria-pressed="activeTask === tab.key" @click="selectFilter(tab.key)">{{ tab.label }}</button>
          </nav>
        </div>
        <div class="task-toolbar"><el-input v-model="taskSearch" clearable :prefix-icon="Search" aria-label="搜索待办" placeholder="搜索标题、品种或提醒内容" /><button type="button" class="density-toggle" :aria-pressed="compactMode" @click="toggleDensity">紧凑显示</button></div>
        <div v-if="activeTask !== 'all' || taskSearch.trim()" class="filter-summary"><span>正在查看：{{ activeFilterLabel }}{{ taskSearch.trim() ? ' · 关键词：' + taskSearch.trim() : '' }}</span><button type="button" @click="resetFilters">查看全部待办</button></div>
        <p v-if="hasErrors" class="inline-status" role="status">{{ [reportsError,boardsError,viewpointError].filter(Boolean).join(' · ') }}</p>
        <div v-if="!filteredTasks.length" class="empty-state"><el-icon><Document /></el-icon><strong>{{ loading ? '正在读取待办…' : hasErrors ? '待办读取不完整' : taskSearch.trim() ? '没有匹配的待办' : activeTask === 'all' ? '当前没有待办' : '当前筛选下没有待办' }}</strong><p>{{ hasErrors ? '请刷新重试，或进入对应模块查看。' : taskSearch.trim() ? '试试其他关键词，或清空搜索查看。' : '新的审批、数据异常和到期观点会显示在这里。' }}</p></div>
        <ul v-else class="work-list">
          <li v-for="task in filteredTasks.slice(0, taskLimit)" :key="task.key">
            <button type="button" class="work-row" @click="router.push(task.to)">
              <span class="work-icon" :class="'tone-' + task.tone"><el-icon><component :is="task.icon" /></el-icon></span>
              <span class="work-description"><strong>{{ task.title }}</strong><small>{{ task.reason }}</small></span>
              <span class="work-action">{{ task.action }} <el-icon><ArrowRight /></el-icon></span>
            </button>
          </li>
        </ul>
        <div v-if="filteredTasks.length" class="list-footer"><span>已显示 {{ Math.min(taskLimit, filteredTasks.length) }} / {{ filteredTasks.length }} 项</span><button v-if="filteredTasks.length > taskLimit" type="button" class="show-more" @click="taskLimit += 6">再显示 6 项</button><button v-else-if="taskLimit > 6" type="button" class="show-more" @click="taskLimit = 6">收起列表</button></div>
      </section>

      <aside v-if="showBoards || recent.length || recentBoards.length" class="research-sidebar" aria-label="研究侧栏">
        <section v-if="showBoards" class="task-section continuation focus-section" aria-label="我的关注">
        <div class="section-head"><h2>我的关注</h2><button type="button" class="show-more" :aria-expanded="managingPins" @click="managingPins = !managingPins">{{ managingPins ? '收起管理' : '管理关注' }}</button></div>
        <div v-if="managingPins" class="pin-options">
          <p class="inline-status">最多关注 4 个看板，偏好保存在当前浏览器。数据来自最近取数回执。</p>
          <label v-for="board in boards" :key="board.id"><input type="checkbox" :checked="pinnedIds.includes(board.id)" :disabled="!pinnedIds.includes(board.id) && pinnedIds.length >= 4" @change="togglePin(board.id)" />{{ board.name }}</label>
        </div>
        <div v-if="!pinnedBoards.length && !loading && !boardsError" class="focus-empty"><span class="focus-symbol"><el-icon><DataLine /></el-icon></span><strong>把常用看板放在手边</strong><p>关注后，在这里查看最近取数的数据、日期和来源。</p><el-button v-if="boards.length" size="small" @click="managingPins = true">选择关注看板</el-button><router-link v-else :to="{name:'weeklyCharts'}" class="section-link create-board-link">前往创建研究看板 <el-icon><ArrowRight /></el-icon></router-link></div>
        <p v-else-if="!pinnedBoards.length" class="inline-status">{{ loading ? '正在读取关注看板…' : '看板读取失败，请刷新重试。' }}</p>
        <p v-else-if="!quietPinnedBoards.length" class="inline-status">关注看板的提醒已合并到上方待办。</p>
        <div class="focus-boards">
          <article v-for="board in quietPinnedBoards" :key="board.id" class="focus-board">
            <router-link class="focus-board-head" :to="boardRoute(board.id, board.run)"><strong>{{ board.name }}</strong><el-icon><ArrowRight /></el-icon></router-link>
            <div v-for="(item,index) in (board.run?.series || []).slice(0,3)" :key="index" class="observation">
              <div class="observation-main"><span>{{ item.indicator }}</span><strong>{{ sampleValue(item) }}<small v-if="sampleValue(item) !== '—'">{{ item.unit }}</small></strong></div>
              <div class="observation-meta"><span>{{ item.source || '来源未标注' }}</span><time>{{ sampleDate(item) }}</time></div>
            </div>
            <p v-if="!board.run?.series?.length" class="inline-status">尚无有效取数数据</p>
            <router-link v-if="board.run?.series?.length > 3" :to="boardRoute(board.id,board.run)" class="remaining-series">另有 {{ board.run.series.length - 3 }} 项指标，查看全部</router-link>
          </article>
        </div>
      </section>
        <section v-if="recent.length || recentBoards.length" class="task-section continuation resume-section" aria-label="继续研究">
        <div class="section-head"><div><h2>继续研究</h2></div>
          <router-link v-if="access('研报中心')" :to="{name:'reports'}" class="section-link">查看全部研报</router-link>
        </div>
        <ul class="work-list">
          <li v-for="item in recent" :key="'report-' + item.id">
            <button type="button" class="work-row compact" @click="openTask(item)">
              <span class="work-description"><strong>{{ item.title }}</strong><small>{{ item.status }} · 可继续编辑</small></span>
              <span class="work-action">{{ editable(item) ? '继续编辑' : '查看研报' }} <el-icon><ArrowRight /></el-icon></span>
            </button>
          </li>
          <li v-for="run in recentBoards" :key="'run-' + run.id">
            <router-link class="work-row compact" :to="boardRoute(run.board_id, run)">
              <span class="work-description"><strong>{{ run.name }}</strong><small>{{ formatRunDate(run.executed_at) }}</small></span>
              <span class="work-action">查看取数 <el-icon><ArrowRight /></el-icon></span>
            </router-link>
          </li>
        </ul>
      </section>
      </aside>
    </div>

    <NewReportDialog v-model="dialogVisible" @created="createdReport" />
    </PageContainer>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue';
import { Aim, ArrowRight, DataLine, Document, Plus, Refresh, Search } from '@element-plus/icons-vue';
import { useRouter } from 'vue-router';
import { createdReportRoute } from '../utils/reportCreation';
import PageContainer from '../components/PageContainer.vue';
import NewReportDialog from '../components/NewReportDialog.vue';
import { reports, user, refresh } from '../store/session';
import { api } from '../api';
import { sortReports } from '../utils/format';

const router = useRouter();
const createdReport = (id, options) => router.push(createdReportRoute(id, options));
const dialogVisible = ref(false);

const canCreate = computed(() => ['admin', 'researcher'].includes(user.value.role));
const access = permission => user.value.role === 'admin' || (user.value.menus || []).some(item => item === '*' || item === permission);
const showBoards = computed(() => access('数据中心'));
const showViewpoints = computed(() => access('研报中心'));
const reviewActions = ['退回','通过','发布'];
const actionable = item => (item.allowed_actions || []).some(action => reviewActions.includes(action));
const editable = item => item.can_edit && ['草稿','已退回'].includes(item.status);
const reportTasks = computed(() => sortReports(reports.value).filter(item => actionable(item) || (editable(item) && item.status === '已退回'))
  .sort((a,b) => Number(actionable(b) || b.status === '已退回') - Number(actionable(a) || a.status === '已退回')));
const openTask = item => editable(item) ? editReport(item.id) : openReport(item.id);
const boards = ref([]), runs = ref([]), points = ref([]), candidates = ref(null), loading = ref(false);
const boardsError = ref(''), viewpointError = ref(''), reportsError = ref('');
const hasErrors = computed(() => Boolean(boardsError.value || viewpointError.value || reportsError.value));
const lastLoaded = ref('');
const taskSearch = ref(''), compactMode = ref(false);
function toggleDensity() {
  compactMode.value = !compactMode.value;
  try { localStorage.setItem('dashboard.density.v1.' + user.value.id,compactMode.value ? 'compact' : 'comfortable'); } catch { /* 保留本次显示设置 */ }
}
watch(() => user.value.id,() => {
  taskSearch.value = ''; reportsError.value = ''; lastLoaded.value = '';
  try { compactMode.value = localStorage.getItem('dashboard.density.v1.' + user.value.id) === 'compact'; } catch { compactMode.value = false; }
},{immediate:true});
watch(taskSearch,() => { taskLimit.value = 6; });
const recordsReady = ref(false), boardsReady = ref(false);
const pinnedIds = ref([]), managingPins = ref(false);
const pinKey = () => 'dashboard.pins.v1.' + user.value.id;
function readPins() {
  try { const saved = JSON.parse(localStorage.getItem(pinKey()) || '[]'); pinnedIds.value = Array.isArray(saved) ? saved.slice(0,4) : []; } catch { pinnedIds.value = []; }
}
function togglePin(id) {
  pinnedIds.value = pinnedIds.value.includes(id) ? pinnedIds.value.filter(value => value !== id) : [...pinnedIds.value,id].slice(0,4);
  try { localStorage.setItem(pinKey(),JSON.stringify(pinnedIds.value)); } catch { /* 本次会话仍可使用关注 */ }
}
watch(() => user.value.id,readPins,{immediate:true});
function latestSample(item) {
  return (item.samples || []).reduce((latest, sample) => !latest || sample[0] > latest[0] ? sample : latest, null);
}
function sampleValue(item) {
  const sample = latestSample(item);
  return item.error || !sample ? '—' : new Intl.NumberFormat('zh-CN',{maximumFractionDigits:4}).format(sample[1]);
}
function sampleDate(item) { return item.error ? '读取失败' : latestSample(item)?.[0] || '尚未取数'; }
const deskDate = new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',month:'long',day:'numeric',weekday:'long'}).format(new Date());
const shanghaiDay = () => new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai'}).format(new Date());
function dateOffset(day, delta) {
  const value = new Date(day + 'T00:00:00Z');
  value.setUTCDate(value.getUTCDate() + delta);
  return value.toISOString().slice(0,10);
}
const boardTasks = computed(() => {
  const today = shanghaiDay();
  const weekday = new Date(today + 'T00:00:00Z').getUTCDay();
  const weekStart = dateOffset(today,-((weekday + 6) % 7)) + 'T00:00:00+08:00';
  const latestRuns = new Map();
  for (const run of runs.value) if (!latestRuns.has(run.board_id) || Number(run.id) > Number(latestRuns.get(run.board_id).id)) latestRuns.set(run.board_id, run);
  return boards.value.flatMap(board => {
    const run = latestRuns.get(board.id);
    const stale = !board.last_run_at || Date.parse(board.last_run_at) < Date.parse(weekStart);
    const counts = (run?.series || []).reduce((summary,item) => {
      summary.hits += (item.hits || []).length;
      if (item.error) summary.errors++;
      else if (!item.count || item.missing || item.conflicts) summary.missing++;
      return summary;
    }, {hits:0,errors:0,missing:0});
    const label = [stale && '本周尚未取数', counts.hits && counts.hits + ' 项异动', counts.missing && counts.missing + ' 条缺项或冲突',
      counts.errors && counts.errors + ' 条读取失败'].filter(Boolean).join(' · ');
    return label ? [{id:board.id,name:board.name,label,run,errors:counts.errors}] : [];
  });
});
const duePoints = computed(() => {
  const next = dateOffset(shanghaiDay(),7);
  return points.value.filter(row => row.status === '在途' && row.expire_date && row.expire_date <= next)
    .sort((a,b) => a.expire_date.localeCompare(b.expire_date));
});
const boardRoute = (id, run) => ({name:'weeklyCharts',query:{group:id,...(run ? {run:String(run.id)} : {})}});
const reportRoute = item => ({name:'editor',params:{id:item.id},...(editable(item) ? {} : {query:{mode:'view'}})});
const formatRunDate = date => date ? new Intl.DateTimeFormat('zh-CN',{
  timeZone:'Asia/Shanghai',month:'numeric', day:'numeric', hour:'2-digit',minute:'2-digit',
}).format(new Date(date)) : '已保存取数回执';
const activeTask = ref('all'), taskLimit = ref(6);
function selectFilter(key) { activeTask.value = key; taskLimit.value = 6; }
function resetFilters() { taskSearch.value = ''; selectFilter('all'); }
const taskTabs = computed(() => [
  {key:'all',label:'全部'}, {key:'reports',label:'研报'},
  ...(showBoards.value ? [{key:'boards',label:'看板'}] : []),
  ...(showViewpoints.value ? [{key:'viewpoints',label:'观点'}] : []),
]);
watch(taskTabs, tabs => {
  if (!tabs.some(tab => tab.key === activeTask.value) && !priorityMetrics.value.some(metric => metric.key === activeTask.value)) selectFilter('all');
});
const tasks = computed(() => {
  const today = shanghaiDay();
  const priority = [
    ...reportTasks.value.map(item => ({
      key:'report-'+item.id, approval:actionable(item), kind:'reports', icon:Document, title:item.title,
      reason:actionable(item) ? '轮到你处理 · '+item.status : item.status,
      tone:item.status === '已退回' ? 'urgent' : actionable(item) ? 'attention' : 'neutral',
      rank:item.status === '已退回' ? 0 : actionable(item) ? 1 : 6,
      action:actionable(item) ? '打开处理' : '继续编辑', to:reportRoute(item),
    })),
    ...(showBoards.value ? boardTasks.value.map(item => ({
      key:'board-'+item.id, failed:item.errors > 0, kind:'boards', icon:DataLine, title:item.name, reason:item.label,
      rank:item.run ? (item.label.includes('读取失败') ? 2 : 4) : 7, tone:item.run ? 'attention' : 'neutral',
      action:item.run ? '查看回执' : '打开看板', to:boardRoute(item.id,item.run),
    })) : []),
    ...(showViewpoints.value ? duePoints.value.map(item => ({
      key:'point-'+item.id, overdue:item.expire_date <= today, kind:'viewpoints', icon:Aim, title:item.commodity+' · '+(item.direction || '观点'),
      reason:(item.expire_date <= today ? '已到期' : '即将到期')+' · '+item.expire_date,
      rank:item.expire_date <= today ? 3 : 5, tone:'attention', action:'查看观点',
      to:{name:'viewpoints',query:{tab:'records',point:String(item.id)}},
    })) : []),
  ];
  if (showViewpoints.value && candidates.value > 0) priority.push({
    key:'viewpoint-candidates',kind:'viewpoints',icon:Aim,title:'可确认的候选观点',
    reason:candidates.value+' 条待确认',rank:5,tone:'attention',action:'核对候选',
    to:{name:'viewpoints',query:{tab:'candidates'}},
  });
  return priority.sort((a,b) => a.rank-b.rank);
});
const filteredTasks = computed(() => tasks.value.filter(task => (activeTask.value === 'all' || task.kind === activeTask.value ||
  (activeTask.value === 'approvals' && task.approval) || (activeTask.value === 'failed' && task.failed) || (activeTask.value === 'overdue' && task.overdue)) && (!taskSearch.value.trim() || (task.title + ' ' + task.reason).toLocaleLowerCase().includes(taskSearch.value.trim().toLocaleLowerCase()))));
const priorityMetrics = computed(() => [
  {key:'approvals',label:'待审批',value:reportsError.value ? null : tasks.value.filter(task => task.approval).length},
  ...(showBoards.value ? [{key:'failed',label:'取数失败看板',value:boardsReady.value ? tasks.value.filter(task => task.failed).length : null}] : []),
  ...(showViewpoints.value ? [{key:'overdue',label:'已到期观点',value:recordsReady.value ? tasks.value.filter(task => task.overdue).length : null}] : []),
]);
const activeFilterLabel = computed(() => [...taskTabs.value,...priorityMetrics.value].find(item => item.key === activeTask.value)?.label || '全部');
const latestRuns = computed(() => {
  const latest = new Map();
  for (const run of runs.value) if (!latest.has(run.board_id) || Number(run.id) > Number(latest.get(run.board_id).id)) latest.set(run.board_id,run);
  return [...latest.values()].sort((a,b) => Number(b.id) - Number(a.id));
});
const pinnedBoards = computed(() => showBoards.value ? boards.value.filter(board => pinnedIds.value.includes(board.id)).map(board => ({...board,run:latestRuns.value.find(run => run.board_id === board.id)})) : []);
const taskKeys = computed(() => new Set(tasks.value.map(task => task.key)));
const quietPinnedBoards = computed(() => pinnedBoards.value.filter(board => !taskKeys.value.has('board-'+board.id)));
const recentBoards = computed(() => showBoards.value ? latestRuns.value.filter(run => boards.value.some(board => board.id === run.board_id) && !taskKeys.value.has('board-'+run.board_id) && !pinnedIds.value.includes(run.board_id)).slice(0,2) : []);
let request = 0;
async function loadTasks() {
  const id = ++request, today = shanghaiDay();
  boards.value = []; runs.value = []; points.value = []; candidates.value = null;
  boardsError.value = ''; viewpointError.value = ''; loading.value = true; boardsReady.value = false; recordsReady.value = false;
  const [boardList, history, records, pending] = await Promise.allSettled([
    showBoards.value ? api('weekly-boards') : null,
    showBoards.value ? api('weekly-boards/runs') : null,
    showViewpoints.value ? api('viewpoints?mine=1&read_only=1') : null,
    showViewpoints.value ? api('viewpoints/candidates?' + new URLSearchParams({start_date:dateOffset(today,-29),end_date:today})) : null,
  ]);
  if (id !== request) return;
  boardsReady.value = boardList.status === 'fulfilled' && history.status === 'fulfilled';
  recordsReady.value = records.status === 'fulfilled';
  if (boardList.status === 'fulfilled') boards.value = boardList.value?.items || [];
  if (history.status === 'fulfilled') runs.value = history.value?.items || [];
  if (boardList.status === 'rejected' || history.status === 'rejected') boardsError.value = '部分看板记录读取失败，可进入看板重试。';
  if (records.status === 'fulfilled') points.value = records.value?.items || [];
  if (pending.status === 'fulfilled') candidates.value = (pending.value?.items || []).filter(row => row.status === '待确认' && row.can_confirm).length;
  if (records.status === 'rejected' || pending.status === 'rejected') viewpointError.value = '部分观点提醒读取失败，可进入观点跟踪重试。';
  lastLoaded.value = new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false}).format(new Date());
  loading.value = false;
}
async function refreshWorkbench() {
  if (loading.value) return;
  loading.value = true; reportsError.value = '';
  try { await refresh(); } catch { reportsError.value = '研报状态刷新失败，当前展示上次读取的状态。'; }
  await loadTasks();
}
onMounted(loadTasks);
watch(() => [user.value.id,showBoards.value,showViewpoints.value],loadTasks);

const recent = computed(() => sortReports(reports.value).filter(item => editable(item) && !taskKeys.value.has('report-'+item.id)).slice(0, 3));

/* 与研报中心一致：点标题进只读详情，点「编辑」才进编辑态。 */
const openReport = id => router.push({ name: 'editor', params: { id }, query: { mode: 'view' } });
const editReport = id => router.push({ name: 'editor', params: { id } });
</script>


<style scoped>
.desk-status { display:flex; flex-direction:column; align-items:flex-end; gap:6px; }
.desk-status small { font-size:11px; color:var(--el-text-color-secondary); }
.task-toolbar { display:flex; align-items:center; gap:12px; padding:12px 22px; border-bottom:1px solid var(--el-border-color-lighter); }
.task-toolbar .el-input { flex:1; max-width:380px; }
.density-toggle { border:1px solid var(--el-border-color-light); border-radius:5px; padding:6px 9px; background:var(--el-bg-color); color:var(--el-text-color-secondary); font:inherit; font-size:11px; cursor:pointer; white-space:nowrap; margin-left:auto; }
.density-toggle[aria-pressed="true"] { color:var(--desk-blue); border-color:var(--desk-blue); background:var(--el-color-primary-light-9); }
.density-compact .work-row { min-height:55px; padding-top:9px; padding-bottom:9px; }
.density-compact .work-icon { height:30px; width:30px; font-size:15px; border-radius:7px; }
.density-compact .work-description small { margin-top:2px; }
.density-compact .observation { padding:6px 0; }
.research-workbench { --desk-blue:#255ad3; width:100%; min-width:0; }
.filter-summary { display:flex; align-items:center; justify-content:space-between; gap:12px; padding:10px 22px; background:var(--el-color-primary-light-9); font-size:12px; color:var(--desk-blue); }
.filter-summary button { border:0; background:none; color:inherit; cursor:pointer; font:inherit; text-decoration:underline; text-underline-offset:3px; }
.list-footer { display:flex; align-items:center; justify-content:space-between; padding:12px 22px; border-top:1px solid var(--el-border-color-lighter); color:var(--el-text-color-secondary); font-size:11px; }
.list-footer .show-more { margin:0; padding:0; }
.focus-boards { padding:0 20px; }
.focus-board { padding:16px 0; }
.focus-board + .focus-board { border-top:1px solid var(--el-border-color-light); }
.focus-board-head { display:flex; justify-content:space-between; gap:12px; color:var(--el-text-color-primary); text-decoration:none; font-size:13px; align-items:center; margin-bottom:8px; }
.focus-board-head .el-icon { color:var(--el-text-color-secondary); }
.focus-board-head:hover { color:var(--desk-blue); }
.observation { padding:10px 0; }
.observation-main,.observation-meta { display:flex; justify-content:space-between; gap:12px; }
.observation-main { align-items:baseline; font-size:12px; color:var(--el-text-color-regular); }
.observation-main > span { overflow-wrap:anywhere; }
.observation-main strong { flex:none; font-size:17px; font-weight:600; font-variant-numeric:tabular-nums; color:var(--el-text-color-primary); }
.observation-main small { font-size:10px; font-weight:400; color:var(--el-text-color-secondary); margin-left:4px; }
.observation-meta { margin-top:5px; color:var(--el-text-color-secondary); font-size:10px; line-height:1.6; }
.observation-meta span { overflow-wrap:anywhere; }
.observation-meta time { flex:none; font-variant-numeric:tabular-nums; }
.remaining-series { display:block; font-size:11px; color:var(--desk-blue); text-decoration:none; padding-top:7px; }
.create-board-link { display:inline-flex; align-items:center; gap:6px; margin-top:16px; }
.priority-strip button:disabled { cursor:default; opacity:.65; }
button:focus-visible, a:focus-visible { outline:2px solid var(--desk-blue); outline-offset:3px; }
.research-workbench :deep(.page-container__card) { background:transparent; border:0; }
.research-workbench :deep(.page-container__head) { padding:0 0 18px; border:0; min-height:38px; }
.research-workbench :deep(.page-container__head h2) { font-size:18px; font-weight:650; }
.research-workbench :deep(.page-container__body) { padding:0; }
.dashboard-flow { display:grid; grid-template-columns:minmax(0,1fr) 340px; gap:20px; width:100%; margin:0 auto; }
.workbench-intro { grid-column:1/-1; display:flex; justify-content:space-between; align-items:center; padding:6px 0 4px; }
.eyebrow { margin:0 0 8px; font-size:10px; letter-spacing:2px; color:var(--desk-blue); font-weight:700; }
.workbench-intro h1 { margin:0; font-size:26px; letter-spacing:-.6px; line-height:1.4; color:var(--el-text-color-primary); }
.intro-copy { margin:7px 0 0; font-size:13px; color:var(--el-text-color-secondary); }
.desk-date { align-self:flex-end; padding-bottom:4px; color:var(--el-text-color-secondary); font-size:12px; }
.priority-strip { grid-column:1/-1; display:flex; gap:16px; }
.priority-strip button { flex:1; position:relative; display:flex; align-items:center; gap:12px; padding:20px 22px; text-align:left; border:1px solid var(--el-border-color-light); border-radius:10px; background:var(--el-bg-color); color:var(--el-text-color-regular); cursor:pointer; transition:box-shadow .18s,border-color .18s; }
.priority-strip button:hover { border-color:var(--desk-blue); box-shadow:0 4px 14px #1e3a6b0a; }
.priority-strip button[aria-pressed="true"] { border-color:var(--desk-blue); background:var(--el-color-primary-light-9); }
.priority-strip button::before { content:''; width:4px; height:28px; background:#527ee0; border-radius:4px; margin-right:2px; }
.priority-strip button:nth-child(2)::before { background:#e4a04a; }
.priority-strip button:nth-child(3)::before { background:#b47b92; }
.priority-strip strong { margin-left:auto; font-size:32px; line-height:1; font-weight:650; font-variant-numeric:tabular-nums; color:var(--el-text-color-primary); }
.priority-strip small { font-size:11px; }
.task-section { align-self:start; min-width:0; border:1px solid var(--el-border-color-light); background:var(--el-bg-color); border-radius:10px; overflow:hidden; }
.primary-tasks { grid-column:1; }
.research-sidebar { grid-column:2; min-width:0; display:flex; flex-direction:column; gap:20px; }
.research-sidebar .task-section { align-self:stretch; }
.without-sidebar { grid-template-columns:minmax(0,1fr); }

.section-head { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; padding:19px 22px 16px; border-bottom:1px solid var(--el-border-color-lighter); }
.section-head h2 { margin:0; font-size:16px; line-height:1.5; font-weight:650; display:flex; align-items:center; gap:9px; }
.section-count { display:inline-flex; align-items:center; justify-content:center; min-width:23px; height:21px; padding:0 5px; border-radius:5px; background:var(--el-fill-color-light); color:var(--el-text-color-secondary); font-size:11px; }
.section-caption { font-size:11px; color:var(--el-text-color-secondary); margin:4px 0 0; }
.section-link, .work-action { color:var(--desk-blue); font-size:12px; text-decoration:none; }
.task-filters { display:flex; gap:3px; padding:3px; background:var(--el-fill-color-light); border-radius:7px; }
.task-filters button, .show-more { font:inherit; font-size:12px; border:0; background:none; cursor:pointer; padding:6px 10px; color:var(--el-text-color-secondary); border-radius:5px; }
.task-filters button[aria-pressed="true"] { color:var(--desk-blue); background:var(--el-bg-color); box-shadow:0 1px 4px #14234210; }
.work-list { padding:0 20px; margin:0; list-style:none; }
.work-list li + li { border-top:1px solid var(--el-border-color-lighter); }
.work-row { display:flex; width:100%; gap:14px; align-items:center; min-height:80px; padding:15px 2px; border:0; background:none; color:var(--el-text-color-primary); text-decoration:none; text-align:left; font:inherit; cursor:pointer; }
.work-row:hover, .work-row:focus-visible { background:var(--el-fill-color-light); border-radius:6px; }
.work-icon { display:grid; place-items:center; height:38px; width:38px; flex:none; border-radius:10px; background:var(--el-fill-color-light); color:var(--el-text-color-regular); font-size:18px; }
.tone-urgent { color:#be5261; background:#fbf0f2; }
.tone-attention { color:#b48030; background:#fbf5e9; }
.work-description { flex:1; min-width:0; overflow-wrap:anywhere; }
.work-description strong, .work-description small { display:block; }
.work-description strong { font-size:14px; font-weight:600; line-height:1.5; }
.work-description small { color:var(--el-text-color-secondary); font-size:12px; margin-top:5px; line-height:1.6; }
.work-action { display:inline-flex; align-items:center; gap:5px; flex:none; }
.compact { min-height:72px; gap:8px; }
.continuation .work-action { font-size:11px; }
.continuation .section-head { padding:16px 20px; }
.continuation .work-description strong { font-size:13px; }
.inline-status { margin:12px 22px; font-size:12px; color:var(--el-text-color-secondary); line-height:1.7; }
.show-more { display:block; margin:8px auto; color:var(--desk-blue); }
.section-head .show-more { margin:0; padding:0; }
.empty-state { padding:55px 24px; text-align:center; }
.empty-state > .el-icon { display:grid; place-items:center; margin:0 auto 15px; width:48px; height:48px; border-radius:14px; background:var(--el-fill-color-light); color:#8f9db3; font-size:23px; }
.empty-state strong, .focus-empty strong { display:block; font-size:14px; font-weight:600; }
.empty-state p, .focus-empty p { color:var(--el-text-color-secondary); font-size:12px; line-height:1.8; margin:8px 0 0; }
.focus-empty { padding:26px 24px 28px; }
.focus-symbol { display:grid; place-items:center; width:36px; height:36px; background:var(--el-color-primary-light-9); color:var(--desk-blue); border-radius:10px; font-size:20px; margin-bottom:14px; }
.focus-empty .el-button { margin-top:18px; }
.pin-options { padding:0 20px 12px; border-bottom:1px solid var(--el-border-color-lighter); }
.pin-options .inline-status { margin:12px 0; }
.pin-options label { display:flex; align-items:center; gap:7px; margin:8px 0; font-size:12px; }
@media(min-width:1600px) { .dashboard-flow { grid-template-columns:minmax(0,1fr) 380px; } .without-sidebar { grid-template-columns:minmax(0,1fr); } }
@media(max-width:1100px) { .dashboard-flow { grid-template-columns:minmax(0,1fr); } .primary-tasks,.research-sidebar { grid-column:1; } }
@media(max-width:600px) { .priority-strip { gap:6px; } .priority-strip button { flex-wrap:wrap; padding:12px; gap:6px; font-size:11px; } .priority-strip button::before { display:none; } .priority-strip strong { font-size:25px; } .workbench-intro h1 { font-size:22px; } .desk-date { display:none; } .section-head { padding:16px; } .work-list { padding:0 14px; } .work-action { font-size:11px; } }
</style>
