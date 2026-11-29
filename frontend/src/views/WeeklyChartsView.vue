<template>
  <PageContainer title="周报看板">
    <template #actions>
      <ResearchBasket />
      <el-button @click="historyVisible = !historyVisible">{{ historyVisible ? '收起历史记录' : '查询历史记录' }}</el-button>
      <el-button :loading="boardsLoading" @click="refreshBoards">刷新服务端看板</el-button>
      <el-button type="primary" @click="router.push({ name: 'indicators' })">去指标查询创建</el-button>
    </template>
    <p class="data-explanation">本页读取系统已入库的指标，不触发 Wind、同花顺或交易所同步。外部同步请到数据源管理；读取时间与观测日期分别展示，入库时间暂未记录。</p>
    <p v-if="resultNotice" role="status" class="result-notice">{{ resultNotice }}</p>
    <p v-if="boardsError" role="alert" class="caption">{{ boardsError }}</p>
    <ul v-if="boards.length" class="board-list" aria-label="周报看板列表">
      <li v-for="board in boards" :key="board.id">
        <div><strong>{{ board.name }}</strong>
          <p class="caption">{{ board.shared ? '部门共享' : board.revision ? '仅本人' : '本机旧看板' }}
            · {{ board.last_run_at ? '最近取数 ' + new Date(board.last_run_at).toLocaleString('zh-CN') : '暂无本人取数记录' }}</p>
        </div>
        <el-button size="small" :disabled="weeklyLoading || boardSaving" @click="selectAndRun(board.id)">读取已入库数据</el-button>
      </li>
    </ul>
      <section v-if="boards.length" class="panel weekly-groups" aria-label="已保存的周报图表组">
        <el-select v-model="weeklyId" :disabled="weeklyLoading" placeholder="选择图表组" aria-label="选择周报图表组">
          <el-option v-for="group in boards" :key="group.id" :label="group.name + (group.shared ? ' · 部门共享' : group.revision ? ' · 服务端' : ' · 本机')" :value="group.id" />
        </el-select>

        <el-button :disabled="!weeklyId || weeklyLoading || selectedBoard?.can_edit === false" @click="removeWeekly">移除图表组</el-button>
        <el-button v-if="selectedBoard && !selectedBoard.revision" :loading="boardSaving" @click="storeBoard(selectedBoard, false)">保存到服务端</el-button>
        <el-button v-if="selectedBoard && canShare && selectedBoard.can_edit !== false" :loading="boardSaving"
          @click="storeBoard(selectedBoard, !selectedBoard.shared)">{{ selectedBoard.shared ? '取消部门共享' : '共享给本部门' }}</el-button>
      </section>
    <el-empty v-else description="还没有周报图表组。可到指标查询勾选指标后保存。" />
    <section v-if="selectedBoard?.revision && selectedBoard.can_edit && !boardSaving && !weeklyLoading" class="panel weekly-groups">
      <strong>当前看板配置（保存后需重新读取）</strong>
      <label>图表布局
        <select :value="selectedBoard.layout || 'overlay'" @change="event => changeSetting('layout', event.target.value)">
          <option value="overlay">同单位叠加</option><option value="individual">逐指标分图</option>
        </select>
      </label>
      <label>前两条指标公式
        <select :value="selectedBoard.formula || ''" @change="event => changeSetting('formula', event.target.value)">
          <option value="">关闭</option><option value="difference">差值（同单位）</option><option value="ratio">比值</option>
        </select>
      </label>
    </section>
    <section v-if="historyVisible" class="panel history-panel" aria-label="取数历史">
      <h3>取数历史</h3>
      <form class="weekly-groups" @submit.prevent="queryHistory">
        <el-select v-model="historyBoard" clearable placeholder="全部看板" aria-label="历史看板筛选"><el-option v-for="board in remoteBoards" :key="board.id" :label="board.name" :value="board.id" /></el-select>
        <el-date-picker v-model="historyRange" type="daterange" value-format="YYYY-MM-DD" start-placeholder="读取开始日期" end-placeholder="读取结束日期" />
        <el-button native-type="submit" :loading="historyLoading">查询</el-button><el-button @click="resetHistory">重置</el-button>
      </form>
      <p v-if="historyError" role="alert">{{ historyError }}</p>
      <ul class="history-list"><li v-for="run in history" :key="run.id"><el-button link :disabled="weeklyLoading || boardSaving" @click="openRun(run)">{{ run.name }} · #{{ run.id }} · {{ localTime(run.executed_at) }}</el-button><span>版本 {{ run.revision }} · {{ run.series.reduce((sum,item) => sum + item.hits.length, 0) }} 项异动</span></li></ul>
      <p v-if="!historyLoading && !historyError && !history.length" class="caption">当前条件下暂无历史记录。</p>
      <div class="history-pagination"><span>共 {{ historyTotal }} 条</span><el-button :disabled="historyLoading || !historyOffset" @click="pageHistory(-1)">上一页</el-button><el-button :disabled="historyLoading || historyOffset + history.length >= historyTotal" @click="pageHistory(1)">下一页</el-button></div>
    </section>
    <div v-if="runReceipt" class="receipt-header"><div><strong>{{ historicalMode ? '历史回执 · 只读快照' : '本次读取结果 · 固定快照' }}</strong><p class="caption">#{{ runReceipt.id }} · 看板版本 {{ runReceipt.revision }} · 读取时间 {{ localTime(runReceipt.executed_at) }} · {{ runReceipt.range.join(' 至 ') }}</p></div><el-button :disabled="weeklyLoading || boardSaving || !selectedBoard?.revision" @click="loadWeekly">按当前配置重新读取</el-button></div>
    <section v-if="runReceipt" class="panel quality-panel" aria-label="异常与缺项">
      <strong>数据核查</strong><p class="caption">基准缺失只表示基准中原有的记录现在缺少或冲突，不代表整体完整率。发布频率、应发布日与数据性质未经完整核验。</p>
      <div class="quality-table"><table><thead><tr><th>指标 / 来源</th><th>有效观测 / 最新日期</th><th>基准对比</th><th>数据性质与可追溯信息</th></tr></thead><tbody>
        <tr v-for="item in runReceipt.series" :key="indicatorKey(item)"><td>{{ item.indicator }}<small>{{ item.source }} · {{ item.unit || '未标注单位' }}</small></td>
          <td>{{ item.error || (item.count + ' 个观测日') }}<small>{{ item.latest || '暂无观测日期' }} · 发布频率未配置</small></td>
          <td>异动 {{ item.hits.length }} · 修订 {{ item.revised }}<template v-if="!item.error"> · 基准缺失 {{ item.missing }} · 冲突日 {{ item.conflicts }}</template><details v-if="item.missing_dates?.length || item.conflict_dates?.length"><summary>查看日期</summary><p>基准缺失：{{ item.missing_dates?.join('、') || '无' }}</p><p>冲突排除：{{ item.conflict_dates?.join('、') || '无' }}</p></details></td>
          <td>{{ item.data_nature === 'sample' || isSampleSource(item.source) ? '模拟／样例' : '未核验' }}<small>入库标记：{{ item.ingestion_labels?.join('、') || '未记录' }}</small><small>完整率：未知 · 入库时间：未记录</small></td></tr>
      </tbody></table></div>
    </section>
    <div v-if="runReceipt?.formula" class="panel weekly-groups">
      <strong>前两条指标{{ runReceipt.formula === 'ratio' ? '比值' : '差值' }}（同一回执）</strong>
      <span v-if="!runReceipt.computed.length">无可计算的同日记录</span>
      <span v-for="[day, value] in runReceipt.computed.slice(-5)" :key="day">{{ day }} · {{ Number(value.toPrecision(8)) }}</span>
    </div>
    <IndicatorComparison v-if="activeWeekly && comparison.length" :key="weeklyRun" :items="comparison"
      :weekly-group="activeWeekly" :run-receipt="runReceipt" @update-weekly="updateWeekly" @update-rules="updateRules" />
  </PageContainer>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage, ElMessageBox } from 'element-plus';
import ResearchBasket from '../components/ResearchBasket.vue';
import PageContainer from '../components/PageContainer.vue';
import IndicatorComparison from '../components/IndicatorComparison.vue';
import { useWeeklyChartStorage } from '../utils/weeklyChartStorage';
import { chartSeriesKey as indicatorKey, isSampleSource } from '../utils/weeklyChartGroup';
import { api } from '../api';
import { localTime } from '../utils/format';

const route = useRoute(), router = useRouter();
const { weeklyGroups, weeklyStorageKey, writeWeekly } = useWeeklyChartStorage();
const history = ref([]), historyLoading = ref(false), runReceipt = ref(null);
const historyVisible = ref(false), historyBoard = ref(''), historyRange = ref(null), historyError = ref('');
const historyTotal = ref(0), historyOffset = ref(0), historyLimit = 10;
const historicalMode = ref(false), resultNotice = ref('');
let historyRequest = 0;
async function loadHistory() {
  const request = ++historyRequest, key = weeklyStorageKey.value;
  historyLoading.value = true; historyError.value = '';
  const query = new URLSearchParams({limit:String(historyLimit),offset:String(historyOffset.value)});
  if (historyBoard.value) query.set('board_id',historyBoard.value);
  if (historyRange.value?.length === 2) { query.set('start_date',historyRange.value[0]); query.set('end_date',historyRange.value[1]); }
  try {
    const result = await api('weekly-boards/runs?' + query);
    if (key !== weeklyStorageKey.value || request !== historyRequest) return;
    history.value = result.items || []; historyTotal.value = result.total ?? history.value.length;
  } catch (err) { if (key === weeklyStorageKey.value && request === historyRequest) { history.value = []; historyTotal.value = 0; historyError.value = err.message || '读取取数记录失败'; } }
  finally { if (request === historyRequest) historyLoading.value = false; }
}
function queryHistory() { historyOffset.value = 0; loadHistory(); }
function resetHistory() { historyBoard.value = ''; historyRange.value = null; queryHistory(); }
function pageHistory(delta) { historyOffset.value = Math.max(0,historyOffset.value + delta * historyLimit); loadHistory(); }
watch(historyVisible, value => { if (value) queryHistory(); });
async function loadLinkedRun(id) {
  const key = weeklyStorageKey.value;
  try {
    const {items = []} = await api('weekly-boards/runs?' + new URLSearchParams({run_id:String(id)}));
    if (key !== weeklyStorageKey.value) return;
    if (items[0]) await openRun(items[0]);
    else resultNotice.value = '历史回执不存在或当前账号无权访问。';
  } catch (error) { if (key === weeklyStorageKey.value) resultNotice.value = error.message || '无法读取指定回执'; }
}
async function openRun(run) {
  const key = weeklyStorageKey.value;
  if (weeklyLoading.value || boardSaving.value) return;
  const board = boards.value.find(item => item.id === run.board_id);
  if (!board) return;
  weeklyId.value = board.id;
  await nextTick();
  if (weeklyId.value === board.id && key === weeklyStorageKey.value) { historicalMode.value = true; activateRun({...board,...run.settings,name:run.name,can_edit:false}, run); }
}
function activateRun(board, run) {
  resultNotice.value = '';
  runReceipt.value = run;
  comparison.value = run.series;
  activeWeekly.value = board;
  weeklyRun.value++;
}
function changeSetting(field,value) {
  if (selectedBoard.value) storeBoard({...selectedBoard.value,[field]:value},selectedBoard.value.shared);
}
const remoteBoards = ref([]), canShare = ref(false), boardsLoading = ref(false), boardSaving = ref(false), boardsError = ref('');
const boards = computed(() => [...remoteBoards.value,
  ...weeklyGroups.value.filter(board => !remoteBoards.value.some(item => item.id === board.id))]);
async function refreshBoards() {
  const key = weeklyStorageKey.value;
  boardsLoading.value = true;
  boardsError.value = '';
  try {
    const result = await api('weekly-boards');
    if (key !== weeklyStorageKey.value) return;
    remoteBoards.value = result.items || [];
    if (activeWeekly.value) {
      const current = remoteBoards.value.find(board => board.id === activeWeekly.value.id);
      if (!current || (!historicalMode.value && current.revision !== activeWeekly.value.revision)) {
        clearComparison(); resultNotice.value = '看板已变更或不可访问，请选择看板重新读取。';
      }
    }
    canShare.value = Boolean(result.can_share);
  } catch (error) {
    if (key === weeklyStorageKey.value) boardsError.value = error.message || '服务端图表组读取失败';
  } finally {
    boardsLoading.value = false;
  }
}
const weeklyId = ref(''), comparison = ref([]), activeWeekly = ref(null), weeklyRun = ref(0), weeklyLoading = ref(false);
const selectedBoard = computed(() => boards.value.find(item => item.id === weeklyId.value));
watch([weeklyStorageKey, () => route.query.group], ([, id]) => {
  clearComparison();
  weeklyId.value = boards.value.find(group => group.id === id)?.id || '';
}, { immediate: true });
watch(() => route.query.run, id => { if (id && remoteBoards.value.length) loadLinkedRun(id); });
watch(weeklyId, () => { clearComparison(); resultNotice.value = ''; });
watch(remoteBoards, () => {
  if (!weeklyId.value && boards.value.some(item => item.id === route.query.group)) weeklyId.value = route.query.group;
});
watch(weeklyStorageKey, () => { historyRequest++; history.value = []; historyOffset.value = 0; historyTotal.value = 0; historyBoard.value = ''; historyRange.value = null; historyError.value = ''; historyVisible.value = false; historyLoading.value = false; remoteBoards.value = []; canShare.value = false; refreshBoards(); });
onMounted(async () => {
  await refreshBoards();
  if (route.query.run) await loadLinkedRun(route.query.run);
});

async function storeBoard(board, shared) {
  if (boardSaving.value || board.can_edit === false) return;
  const key = weeklyStorageKey.value;
  boardSaving.value = true;
  try {
    const saved = await api('weekly-boards', { ...board, shared });
    if (key !== weeklyStorageKey.value) return;
    const index = remoteBoards.value.findIndex(item => item.id === saved.id);
    if (index < 0) remoteBoards.value.push(saved);
    else remoteBoards.value.splice(index, 1, saved);
    if (activeWeekly.value?.id === saved.id) { clearComparison(); resultNotice.value = '配置已更新，请重新读取以生成对应版本的结果。'; }
    if (weeklyGroups.value.some(item => item.id === saved.id)) writeWeekly(weeklyGroups.value.filter(item => item.id !== saved.id));
    ElMessage.success(shared ? '已共享给本部门' : '已保存到服务端');
    return true;
  } catch (error) {
    ElMessage.error(error.message || '保存服务端图表组失败');
  } finally {
    boardSaving.value = false;
  }
}

function updateWeekly(baseline) {
  saveActiveGroup({ baseline }, '本期数据已保存为下次对比基准');
}
function updateRules(rules) {
  saveActiveGroup({ rules }, '异动规则已保存');
}
function saveActiveGroup(changes, message) {
  const group = activeWeekly.value;
  if (!group || group.can_edit === false) return;
  const updated = { ...group, ...changes };
  if (group.revision) { storeBoard(updated, group.shared); return; }
  if (writeWeekly(weeklyGroups.value.map(item => item.id === group.id ? updated : item))) {
    activeWeekly.value = updated;
    ElMessage.success(message);
  }
}
async function selectAndRun(id) {
  weeklyId.value = id;
  await nextTick();
  if (weeklyId.value === id) await loadWeekly();
}
async function loadWeekly() {
  const group = selectedBoard.value;
  if (!group || weeklyLoading.value || boardSaving.value) return;
  const storageKey = weeklyStorageKey.value;
  weeklyLoading.value = true;
  clearComparison(); resultNotice.value = '';
  try {
    if (group.revision) {
      const receipt = await api('weekly-boards/run', {id:group.id,revision:group.revision});
      if (weeklyId.value === group.id && weeklyStorageKey.value === storageKey) {
        group.last_run_at = receipt.executed_at;
        historicalMode.value = false;
        activateRun({...group},receipt);
        if (historyVisible.value) queryHistory();
      }
      return;
    }
    const { indicators: catalog = [] } = await api('data/indicators');
    if (weeklyId.value !== group.id || weeklyStorageKey.value !== storageKey) return;
    const byKey = new Map(catalog.map(item => [indicatorKey(item), item]));
    comparison.value = group.series.map(item => byKey.get(indicatorKey(item)) || { ...item, unavailable: true });
    activeWeekly.value = group;
    weeklyRun.value++;
  } catch (error) {
    ElMessage.error(error.message || '无法载入周报图表组');
  } finally {
    weeklyLoading.value = false;
  }
}
async function removeWeekly() {
  const group = selectedBoard.value;
  if (!group || weeklyLoading.value || boardSaving.value) return;
  const storageKey = weeklyStorageKey.value;
  try {
    await ElMessageBox.confirm('移除图表组「' + group.name + '」？', '移除图表组', { type: 'warning' });
    if (weeklyStorageKey.value !== storageKey) return;
    if (group.revision) {
      await api('weekly-boards/delete', {id:group.id, revision:group.revision});
      remoteBoards.value = remoteBoards.value.filter(item => item.id !== group.id);
    }
    if (group.revision || writeWeekly(weeklyGroups.value.filter(item => item.id !== group.id))) {
      if (weeklyId.value === group.id) weeklyId.value = '';
      if (activeWeekly.value?.id === group.id) clearComparison();
    }
  } catch (error) { if (error?.message) ElMessage.error(error.message); }
}
function clearComparison() {
  comparison.value = [];
  runReceipt.value = null;
  activeWeekly.value = null; historicalMode.value = false;
}
</script>

<style scoped>
.data-explanation { margin:0 0 16px; color:var(--el-text-color-secondary); font-size:12px; line-height:1.8; }
.result-notice { padding:12px 16px; background:var(--el-color-warning-light-9); border-radius:6px; font-size:13px; }
.receipt-header { display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:12px; padding:16px 0; }
.quality-panel,.history-panel { padding:16px; margin-bottom:16px; }
.history-panel h3 { margin:0 0 12px; font-size:15px; }
.history-list { padding:0; margin:0; list-style:none; }
.history-list li { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; padding:8px 0; border-bottom:1px solid var(--el-border-color-light); }
.history-list li > span { font-size:12px; color:var(--el-text-color-secondary); }
.history-pagination { display:flex; gap:10px; align-items:center; justify-content:flex-end; margin-top:12px; font-size:12px; }
.quality-table { overflow-x:auto; }
.quality-table table { width:100%; min-width:700px; border-collapse:collapse; font-size:12px; }
.quality-table th,.quality-table td { padding:12px 8px; text-align:left; border-bottom:1px solid var(--el-border-color-light); vertical-align:top; }
.quality-table small { display:block; margin-top:5px; color:var(--el-text-color-secondary); }

.board-list { list-style:none; padding:0; }
.board-list li { display:flex; align-items:center; justify-content:space-between; gap:10px; padding:8px 10px; border-bottom:1px solid var(--el-border-color-light); }
.board-list p { margin:4px 0 0; }
.weekly-groups { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; padding: 12px; }
.weekly-groups .el-select { width: min(260px, 100%); }
.weekly-groups { margin-bottom: 14px; }
</style>
