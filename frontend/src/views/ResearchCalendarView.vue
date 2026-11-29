<template>
  <PageContainer title="研究日历">
    <template #actions>
      <el-button @click="openCoverage">月度数据覆盖</el-button>
      <el-button v-if="canMaintain" :loading="syncing" :disabled="loading || filtersChanged || !canSyncExchange" @click="syncOfficial">立即同步</el-button>
      <el-button v-if="canMaintain" @click="openForm('import')">导入 CSV</el-button>
      <el-button v-if="canMaintain" type="primary" @click="openForm('create')">登记事件</el-button>
    </template>

    <div class="calendar-toolbar">
      <el-button @click="moveMonth(-1)">上月</el-button>
      <el-date-picker v-model="month" type="month" value-format="YYYY-MM" :clearable="false" aria-label="事件月份" />
      <el-button @click="moveMonth(1)">下月</el-button>
      <el-select v-model="exchange" clearable placeholder="全部交易所" aria-label="筛选交易所" @change="changeExchange">
        <el-option v-for="[code, name] in Object.entries(exchangeNames)" :key="code" :label="name" :value="code" />
      </el-select>
      <el-select v-model="commodityId" clearable filterable placeholder="全部品种" aria-label="筛选品种">
        <el-option v-for="item in filterOptions" :key="item.id" :label="item.name" :value="item.id" />
      </el-select>
      <el-select v-model="category" clearable placeholder="全部事件类型" aria-label="筛选事件类型">
        <el-option v-for="type in categories" :key="type" :label="type" :value="type" />
      </el-select>
      <el-button type="primary" :loading="loading" @click="queryEvents">查询</el-button>
      <el-button @click="resetFilters">重置</el-button>
      <el-button type="primary" plain :disabled="!selected.length" @click="openCitation">引用所选事件（{{ selected.length }}）</el-button>
    </div>
    <p v-if="applied.exchange && !canSyncExchange && !loading" class="caption">
      {{ exchangeNames[applied.exchange] }}尚未接入官方交割日历同步。已有事件仍可查询。
    </p>
    <p v-else class="caption">立即同步当前查询月份{{ applied.exchange ? exchangeNames[applied.exchange] : '已接入交易所' }}的官方最后交易日和交割事项。<span v-if="lastSyncAt">最近成功同步：{{ formatSyncTime(lastSyncAt) }}。</span></p>
    <el-alert v-if="syncNotice" :title="syncNotice" type="warning" :closable="false" />
    <el-alert v-if="syncError" :title="syncError" type="error" :closable="false" />
    <p v-if="filtersChanged" class="caption">筛选条件已更改，点击「查询」应用。当前展示 {{ applied.month }}。</p>
    <p v-if="applied.exchange" class="caption">只显示{{ exchangeNames[applied.exchange] }}的事件；未归属交易所的全市场事件不在此筛选中显示。</p>
    <p v-else-if="applied.commodityId" class="caption">显示所选品种及全市场事件。</p>
    <el-alert v-if="loadError" :title="loadError" type="error" :closable="false" />
    <el-alert v-else-if="truncated" title="本月仅展示最早的 1000 条事件。" type="warning" :closable="false" />
    <el-table :key="applied.month + ':' + applied.exchange + ':' + (applied.commodityId || '') + ':' + applied.category" v-loading="loading"
      :data="filtered" row-key="id" empty-text="该范围暂无研究事件" @selection-change="selected = $event">
      <el-table-column type="selection" width="48" />
      <el-table-column prop="event_date" label="日期" width="112" sortable />
      <el-table-column prop="category" label="类型" width="105" />
      <el-table-column label="交易所" width="105">
        <template #default="{row}">{{ exchangeNames[row.exchange] || '—' }}</template>
      </el-table-column>
      <el-table-column label="品种" width="110">
        <template #default="{row}">{{ nameOf(row.commodity_id) }}</template>
      </el-table-column>
      <el-table-column label="事件" min-width="225">
        <template #default="{row}">
          <strong>{{ row.title }}</strong>
          <el-tag v-if="row.official" class="official-tag" size="small" type="info">官方同步</el-tag>
          <p v-if="row.notes" class="caption event-notes">{{ row.notes }}</p>
        </template>
      </el-table-column>
      <el-table-column label="出处" width="90">
        <template #default="{row}">
          <a v-if="row.source_url" :href="row.source_url" target="_blank" rel="noopener noreferrer">原文</a>
          <span v-else class="caption">未登记</span>
        </template>
      </el-table-column>
      <el-table-column v-if="canMaintain" label="操作" width="85">
        <template #default="{row}"><el-button v-if="row.can_delete" link type="danger" @click="remove(row)">移除</el-button></template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="coverageVisible" title="交易所月度数据覆盖" width="min(1060px, 96vw)">
      <div class="calendar-toolbar">
        <el-date-picker v-model="coverageYear" type="year" value-format="YYYY" :clearable="false" aria-label="覆盖年份" />
        <el-button v-if="canMaintain" :loading="checkingCoverage" type="primary" plain @click="checkCoverage">检查全年官方来源</el-button>
      </div>
      <p class="caption">只统计交易所官方交割日历。「源有数据」表示年度文件有该月交割事项，不代表所有品种和事项都已齐全。点击月份可回到该月并手动同步。</p>
      <p v-if="coverageData.checked_at" class="caption">全年来源最近检查：{{ formatSyncTime(coverageData.checked_at) }}</p>
      <el-alert v-if="coverageError" :title="coverageError" type="error" :closable="false" />
      <el-table v-loading="coverageLoading || checkingCoverage" :data="coverageData.rows || []" size="small">
        <el-table-column label="月份" fixed width="100">
          <template #default="{row}"><el-button link type="primary" @click="showCoverageMonth(row.month)">{{ row.month }}</el-button></template>
        </el-table-column>
        <el-table-column v-for="exchange in coverageData.exchanges || []" :key="exchange.code" :label="exchange.name" min-width="130">
          <template #header><a :href="exchange.url" target="_blank" rel="noopener noreferrer">{{ exchange.name }}</a></template>
          <template #default="{row}">
            <div :title="coverageDetail(row.exchanges[exchange.code])">
              <el-button link @click="showCoverageMonth(row.month, exchange.code)">
                <el-tag :type="coverageTag(row.exchanges[exchange.code])" size="small">{{ coverageLabel(row.exchanges[exchange.code]) }}</el-tag>
              </el-button>
              <span v-if="row.exchanges[exchange.code].count" class="coverage-count">{{ row.exchanges[exchange.code].count }} 条</span>
            </div>
          </template>
        </el-table-column>
      </el-table>
    </el-dialog>

    <el-dialog v-model="formVisible" :title="formMode === 'create' ? '登记研究事件' : '导入研究事件'" width="min(600px, 95vw)">
      <el-form v-if="formMode === 'create'" label-position="top">
        <div class="calendar-toolbar">
          <el-form-item label="日期"><el-date-picker v-model="form.event_date" type="date" value-format="YYYY-MM-DD" /></el-form-item>
          <el-form-item label="类型">
            <el-select v-model="form.category"><el-option v-for="type in categories" :key="type" :value="type" :label="type" /></el-select>
          </el-form-item>
        </div>
        <el-form-item label="品种"><el-select v-model="form.commodity_id" clearable filterable placeholder="留空为全市场">
          <el-option v-for="item in options" :key="item.id" :label="item.name" :value="item.id" />
        </el-select></el-form-item>
        <el-form-item label="事件标题"><el-input v-model="form.title" maxlength="200" /></el-form-item>
        <el-form-item label="原文链接"><el-input v-model="form.source_url" placeholder="https://" maxlength="1200" /></el-form-item>
        <el-form-item label="补充说明"><el-input v-model="form.notes" type="textarea" maxlength="1500" /></el-form-item>
      </el-form>
      <template v-else>
        <p>选择 UTF-8 CSV 文件，或粘贴 CSV。单次最多 300 条，同日、同类型、同品种且标题相同的事件会跳过。</p>
        <p class="caption">表头：event_date,category,title,commodity,source_url,notes。前三列必填，commodity 填品种名称或留空。</p>
        <input type="file" accept=".csv,text/csv" aria-label="选择研究事件 CSV" @change="readFile">
        <el-input v-model="csv" type="textarea" :rows="6" maxlength="200000" aria-label="CSV 内容" />
      </template>
      <el-alert v-if="formError" :title="formError" type="error" :closable="false" />
      <template #footer>
        <el-button @click="formVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="formMode === 'create' ? !form.title.trim() || !form.event_date : !csv.trim()" @click="save">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="citationVisible" title="引用到研报" width="min(540px, 95vw)">
      <p>将 {{ selected.length }} 条事件的日期、类型、品种和原文出处插入草稿，进入编辑器后可核对并保存。</p>
      <el-form label-position="top">
        <el-form-item label="研报"><el-select v-model="reportId" filterable placeholder="选择可编辑研报">
          <el-option v-for="item in targets" :key="item.id" :label="item.title" :value="item.id" />
        </el-select></el-form-item>
        <el-form-item label="章节"><el-select v-model="sectionId" placeholder="选择章节">
          <el-option v-for="item in sections" :key="item.id" :value="item.id" :label="[item.label,item.title].filter(Boolean).join(' ') || item.id" />
        </el-select></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="citationVisible = false">取消</el-button>
        <el-button type="primary" :disabled="!sectionId" @click="cite">插入并打开编辑器</el-button>
      </template>
    </el-dialog>
  </PageContainer>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage, ElMessageBox } from 'element-plus';
import PageContainer from '../components/PageContainer.vue';
import { api } from '../api';
import { commodities, reports, user } from '../store/session';
import { editableReportTargets, stageCalendarCitation } from '../utils/analysisCitation';

const route = useRoute(), router = useRouter();
const categories = ['数据公布', '交割', '交易所公告', '调研活动', '其他'];
const today = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
const month = ref(today.slice(0, 7));
const commodityId = ref(Number(route.query.commodity) || null);
const exchangeNames = { SHFE:'上期所', INE:'上期能源', DCE:'大商所', CZCE:'郑商所', CFFEX:'中金所', GFEX:'广期所' };
const exchange = ref(Object.hasOwn(exchangeNames, route.query.exchange) ? route.query.exchange : '');
function changeExchange() {
  if (exchange.value && commodityId.value && commodityMap.value.get(commodityId.value)?.exchange !== exchange.value) {
    commodityId.value = null;
  }
}
const category = ref('');
function currentFilters() {
  return { month: month.value, commodityId: commodityId.value || null, exchange: exchange.value || '', category: category.value || '' };
}
const applied = ref(currentFilters());
const syncExchanges = ref([]);
const canSyncExchange = computed(() => applied.value.exchange
  ? syncExchanges.value.includes(applied.value.exchange) : syncExchanges.value.length > 0);
const filtersChanged = computed(() => Object.entries(currentFilters()).some(([key, value]) => applied.value[key] !== value));
function queryEvents() {
  if (!month.value) return;
  const next = currentFilters();
  if (next.month !== applied.value.month || next.exchange !== applied.value.exchange) {
    syncError.value = '';
    syncNotice.value = '';
  }
  applied.value = next;
  return load();
}
function resetFilters() {
  month.value = today.slice(0, 7);
  exchange.value = '';
  commodityId.value = null;
  category.value = '';
  syncError.value = '';
  syncNotice.value = '';
  return queryEvents();
}
const events = ref([]), selected = ref([]), loading = ref(false), loadError = ref(''), truncated = ref(false);
const commodityMap = computed(() => new Map(commodities.value.map(item => [item.id, item])));
const options = computed(() => commodities.value.filter(item => item.enabled && commodityMap.value.get(item.parent_id)?.enabled));
const filterOptions = computed(() => exchange.value ? options.value.filter(item => item.exchange === exchange.value) : options.value);
const nameOf = id => id ? commodityMap.value.get(id)?.name || '历史品种' : '全市场';
const filtered = computed(() => applied.value.category ? events.value.filter(item => item.category === applied.value.category) : events.value);
const canMaintain = computed(() => ['admin', 'researcher'].includes(user.value?.role));
const lastSyncAt = ref(''), syncing = ref(false), syncError = ref(''), syncNotice = ref('');
function formatSyncTime(value) {
  const date = new Date(value);
  return Number.isFinite(date.getTime()) ? date.toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false }) : value;
}
const coverageVisible = ref(false), coverageYear = ref(''), coverageData = ref({});
const coverageError = ref(''), coverageLoading = ref(false), checkingCoverage = ref(false);
let coverageRequest = 0;
function coverageLabel(cell) {
  if (!cell) return '未检查';
  if (cell.availability === 'unsupported') return '未接入';
  if (cell.status === 'failed') return '同步失败';
  if (cell.status === 'not_found') return '源未列出';
  if (cell.status === 'partial') return '部分入库';
  if (cell.status === 'synced' || cell.count) return '已入库';
  return { available:'源有数据', not_found:'源未列出', failed:'读取失败', unchecked:'未检查' }[cell.availability] || '未检查';
}
function coverageTag(cell) {
  const label = coverageLabel(cell);
  return label === '已入库' ? 'success' : label.includes('失败') ? 'danger' : ['源有数据','部分入库'].includes(label) ? 'warning' : 'info';
}
function coverageDetail(cell) {
  if (!cell) return '';
  return [cell.message, cell.last_success ? '最近成功：' + formatSyncTime(cell.last_success) : '',
    cell.unmapped?.length ? '未匹配品种：' + cell.unmapped.join('、') : ''].filter(Boolean).join('；');
}
async function loadCoverage() {
  const selected = coverageYear.value;
  if (!selected) return;
  const id = ++coverageRequest;
  coverageLoading.value = true;
  coverageError.value = '';
  coverageData.value = {};
  try {
    const result = await api('research-calendar/coverage?year=' + selected);
    if (id === coverageRequest) coverageData.value = result;
  } catch (err) {
    if (id === coverageRequest) coverageError.value = err.message || '无法读取月度覆盖';
  } finally {
    if (id === coverageRequest) coverageLoading.value = false;
  }
}
function openCoverage() {
  const year = month.value.slice(0, 4);
  if (coverageYear.value === year) loadCoverage();
  else coverageYear.value = year;
  coverageVisible.value = true;
}
function showCoverageMonth(value, code) {
  month.value = value;
  if (code) { exchange.value = code; changeExchange(); }
  coverageVisible.value = false;
  queryEvents();
}
async function checkCoverage() {
  if (checkingCoverage.value || !coverageYear.value) return;
  const year = coverageYear.value;
  checkingCoverage.value = true;
  coverageError.value = '';
  try {
    await api('research-calendar/coverage/check', { year: Number(year) });
    if (coverageYear.value === year) await loadCoverage();
  } catch (err) {
    if (coverageYear.value === year) coverageError.value = err.message || '检查全年官方来源失败';
  } finally { checkingCoverage.value = false; }
}
watch(coverageYear, loadCoverage);

async function syncOfficial() {
  if (filtersChanged.value || !canSyncExchange.value || syncing.value) return;
  const { month: requested, exchange: requestedExchange } = applied.value;
  const stillSelected = () => requested === applied.value.month && requestedExchange === applied.value.exchange;
  syncing.value = true;
  syncError.value = '';
  syncNotice.value = '';
  try {
    const result = await api('research-calendar/sync', { month: requested, ...(requestedExchange ? { exchange: requestedExchange } : {}) });
    const sources = Object.entries(result.sources || {});
    const summary = sources.map(([code, state]) => {
      const source = exchangeNames[code] || code;
      return source + '：' + coverageLabel(state) + (state.unmapped?.length ? '（未匹配 ' + state.unmapped.join('、') + '）' : '') +
        (state.message ? '，' + state.message : '');
    }).join('；');
    const hasSync = sources.some(([,state]) => ['synced','partial'].includes(state.status));
    if (hasSync) ElMessage.success(requested + ' 新增 ' + result.added + '，更新 ' + result.updated +
      '，移除 ' + result.removed + '，无变化 ' + result.unchanged + '。');
    if (stillSelected() && sources.some(([,state]) => state.status !== 'synced')) {
      if (hasSync) syncNotice.value = '已同步可用数据。' + summary;
      else if (sources.some(([,state]) => state.status === 'failed')) syncError.value = summary;
      else syncNotice.value = summary;
    }
    if (coverageVisible.value && coverageYear.value === requested.slice(0, 4)) await loadCoverage();
    if (stillSelected()) await load();
  } catch (err) {
    if (stillSelected()) syncError.value = err.message || '官方同步失败';
    else ElMessage.error(requested + ' 官方同步失败');
  } finally {
    syncing.value = false;
  }
}
let requestId = 0;

function moveMonth(offset) {
  const [year, number] = month.value.split('-').map(Number);
  const next = new Date(Date.UTC(year, number - 1 + offset, 1));
  month.value = next.toISOString().slice(0, 7);
}
async function load() {
  const filters = applied.value;
  if (!filters.month) return;
  const id = ++requestId;
  const [year, number] = filters.month.split('-').map(Number);
  const last = new Date(Date.UTC(year, number, 0)).getUTCDate();
  const query = new URLSearchParams({ start: filters.month + '-01', end: filters.month + '-' + last });
  if (filters.commodityId) query.set('commodity_id', filters.commodityId);
  if (filters.exchange) query.set('exchange', filters.exchange);
  selected.value = [];
  loading.value = true;
  events.value = [];
  loadError.value = '';
  truncated.value = false;
  lastSyncAt.value = '';
  try {
    const result = await api('research-calendar?' + query);
    if (id === requestId) {
      events.value = result.items || [];
      truncated.value = result.truncated;
      lastSyncAt.value = result.last_sync_at || '';
      syncExchanges.value = result.sync_exchanges || [];
    }
  } catch (error) {
    if (id === requestId) loadError.value = error.message || '读取研究日历失败';
  } finally {
    if (id === requestId) loading.value = false;
  }
}
load();

const formVisible = ref(false), formMode = ref('create'), formError = ref(''), saving = ref(false);
const form = reactive({}), csv = ref('');
function openForm(mode) {
  formMode.value = mode;
  formError.value = '';
  Object.assign(form, { event_date: month.value === today.slice(0, 7) ? today : month.value + '-01',
    category: '数据公布', commodity_id: commodityId.value, title: '', source_url: '', notes: '' });
  csv.value = '';
  formVisible.value = true;
}
async function readFile(event) {
  const file = event.target.files?.[0];
  if (!file) return;
  if (file.size > 800000) { formError.value = 'CSV 文件过大'; return; }
  try { csv.value = await file.text(); formError.value = ''; }
  catch { formError.value = '无法读取 CSV 文件'; }
}
async function save() {
  saving.value = true;
  formError.value = '';
  try {
    const result = await api('research-calendar', formMode.value === 'create' ? { ...form } : { csv: csv.value });
    ElMessage.success('已新增 ' + result.added + ' 条，跳过重复 ' + result.skipped + ' 条');
    formVisible.value = false;
    const next = formMode.value === 'create' ? form.event_date.slice(0, 7) : applied.value.month;
    if (next !== applied.value.month) {
      month.value = next;
      await queryEvents();
    } else await load();
  } catch (error) {
    formError.value = error.message || '保存研究事件失败';
  } finally {
    saving.value = false;
  }
}
async function remove(row) {
  try { await ElMessageBox.confirm('移除「' + row.title + '」？已引用到研报的内容会保留。', '移除研究事件', { type: 'warning' }); }
  catch { return; }
  try { await api('research-calendar/delete', { id: row.id }); await load(); }
  catch (error) { ElMessage.error(error.message || '移除研究事件失败'); }
}

const citationVisible = ref(false), reportId = ref(null), sectionId = ref(null);
const targets = computed(() => editableReportTargets(reports.value, user.value?.id));
const sections = computed(() => targets.value.find(item => item.id === reportId.value)?.sections || []);
watch(reportId, () => { sectionId.value = null; }, { flush: 'sync' });
function openCitation() {
  if (!targets.value.length) return ElMessage.info('暂无可编辑的研报章节');
  if (selected.value.length > 15) return ElMessage.info('每次最多引用 15 条事件');
  const preferred = targets.value.find(item => String(item.id) === route.query.report);
  reportId.value = preferred?.id || null;
  sectionId.value = sections.value.find(item => item.id === route.query.section)?.id
    || sections.value.find(item => /财经日历|研究日历/.test(item.title || ''))?.id || null;
  citationVisible.value = true;
}
async function cite() {
  if (!selected.value.length || !sections.value.some(item => item.id === sectionId.value)) return;
  const text = [...selected.value].sort((a,b) => a.event_date.localeCompare(b.event_date) || a.id - b.id)
    .map(item => [item.event_date + ' · ' + item.category + ' · ' + nameOf(item.commodity_id) + ' · ' + item.title,
      exchangeNames[item.exchange] ? '交易所：' + exchangeNames[item.exchange] : '',
      item.notes, '数据来源：' + (item.source_url || '未登记原文链接')].filter(Boolean).join('\n')).join('\n\n');
  try {
    stageCalendarCitation(reportId.value, sectionId.value, text);
    await router.push({ name: 'editor', params: { id: reportId.value }, query: { analysis: '1' } });
  } catch (error) {
    ElMessage.error(error.message || '无法打开研报编辑器');
  }
}
</script>

<style scoped>
.calendar-toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 12px; }
.calendar-toolbar .el-button { margin-left: 0; }
.calendar-toolbar .el-select { width: 155px; }
.coverage-count { margin-left: 5px; white-space: nowrap; }
.official-tag { margin-left: 8px; }
.event-notes { margin: 4px 0 0; white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
