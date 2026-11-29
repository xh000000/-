<template>
  <AgentReportTransition v-if="action === 'report_transition'" :parameters="parameters" :disabled="disabled" @receipt="receipt => emit('receipt', receipt)" />
  <section v-else class="action-card" :aria-label="names[action]">
    <header><strong>{{ names[action] }}</strong><el-tag size="small" :type="result ? 'success' : 'info'">{{ result ? (queued ? '已排队' : '已完成') : '待确认' }}</el-tag></header>
    <div v-if="result" role="status">
      {{ result }}
      <router-link v-if="resultRoute" :to="resultRoute">查看结果</router-link>
      <fieldset v-if="boardEvidence.length">
        <legend>选择有观测的数据证据</legend>
        <el-checkbox-group v-model="chosenEvidence">
          <el-checkbox v-for="(item,index) in boardEvidence" :key="index" :value="index">{{ item.title }}</el-checkbox>
        </el-checkbox-group>
        <AddToResearchBasket kind="周报取数" :snapshots="chosenEvidence.map(index => boardEvidence[index])" />
        <ResearchBasket @target="target => emit('receipt', {reportId:target.reportId, sectionId:target.sectionId})" />
      </fieldset>
    </div>
    <template v-else-if="action === 'create_draft'">
      <p class="caption">{{ [parameters.title, parameters.commodity, parameters.category, parameters.author, parameters.report_date].filter(Boolean).join(' · ') || '请选择研报分类、品种和署名。' }}</p>
      <el-button :disabled="disabled" @click="draftVisible = true">核对并创建草稿</el-button>
      <NewReportDialog v-model="draftVisible" :prefill="parameters" @saved="created" @save-start="emit('receipt', {status:'running'})" @save-error="recordError" />
    </template>
    <template v-else-if="action === 'insert_basket'">
      <p class="caption">确认要插入的素材，然后选择可编辑的研报与章节。</p>
      <ResearchBasket v-if="!disabled" @target="target => emit('receipt', {reportId:target.reportId, sectionId:target.sectionId})" :action-reference="reference" :preferred-report-id="targetReport?.id" :preferred-section-id="parameters.section_id" />
    </template>
    <template v-else-if="action === 'sync_source'">
      <p v-if="parameters.source" class="caption">请求的数据源或配置：{{ parameters.source }}</p>
      <el-button v-if="!choicesLoaded" :disabled="disabled" :loading="busy" @click="loadConfigs">查看同步配置</el-button>
      <template v-else>
        <el-select v-model="configId" aria-label="同步配置" placeholder="选择启用的同步配置" :disabled="busy" filterable>
          <el-option v-for="item in configs" :key="item.id" :value="item.id" :label="item.source_name + ' · ' + item.name" />
        </el-select>
        <p v-if="!configs.length" class="caption">没有匹配且启用的同步配置。</p>
        <p v-if="selectedConfig" class="caption">{{ selectedConfig.kind_label }} · {{ scopeText }}</p>
        <el-button type="primary" :loading="busy" :disabled="disabled || !selectedConfig" @click="execute">确认立即同步</el-button>
      </template>
    </template>
    <template v-else-if="action === 'run_weekly_board'">
      <p v-if="weeklyBoard" class="caption">{{ weeklyBoard.name }} · 版本 {{ weeklyBoard.revision }} · 近 {{ weeklyBoard.lookback }} 天</p>
      <el-button v-if="!weeklyBoard" :loading="busy" :disabled="disabled" @click="loadBoard">核对图表组</el-button>
      <el-button v-else type="primary" :loading="busy" :disabled="disabled" @click="execute">确认取数并检查异动</el-button>
    </template>
    <form v-else @submit.prevent="execute" class="action-fields">
      <label>起始发布日期 <input v-model="start" type="date" required :disabled="busy"></label>
      <label>截至发布日期 <input v-model="end" type="date" required :min="start || undefined" :disabled="busy"></label>
      <label>提取方式 <select v-model="method" :disabled="busy"><option value="rule">规则提取</option><option value="ai">AI 提取</option></select></label>
      <el-button type="primary" native-type="submit" :loading="busy" :disabled="disabled || !start || !end || start > end">确认提取候选观点</el-button>
    </form>
    <p v-if="error" role="alert" class="action-error">{{ error }}</p>
  </section>
</template>

<script setup>
import { computed, ref } from 'vue';
import { api } from '../api';
import { actionFailure } from '../utils/agentActionRecords';
import { reports } from '../store/session';
import AgentReportTransition from './AgentReportTransition.vue';
import NewReportDialog from './NewReportDialog.vue';
import AddToResearchBasket from './AddToResearchBasket.vue';
import { isSampleSource } from '../utils/weeklyChartGroup';
import ResearchBasket from './ResearchBasket.vue';

const props = defineProps({ proposal:{ type:Object, required:true }, disabled:Boolean, reference:Object });
const emit = defineEmits(['receipt']);
const { action, parameters } = props.proposal;
const names = { run_weekly_board:'周报看板取数', create_draft:'新建研报草稿', sync_source:'立即同步数据源', extract_viewpoints:'提取候选观点', insert_basket:'插入研报素材' };
const draftVisible = ref(false), busy = ref(false), error = ref(''), result = ref(''), resultRoute = ref(null);
const start = ref(parameters.start_date || ''), end = ref(parameters.end_date || ''), method = ref(parameters.method === 'ai' ? 'ai' : 'rule');
const queued = ref(false);
const configs = ref([]), configId = ref(null), choicesLoaded = ref(false);
const selectedConfig = computed(() => configs.value.find(item => item.id === configId.value));
const scopeText = computed(() => {
  const scope = selectedConfig.value?.scope || {};
  return [Array.isArray(scope.items) ? scope.items.join('、') : '',
    Array.isArray(scope.metrics) ? scope.metrics.join('、') : '', scope.days ? '近 ' + scope.days + ' 天' : '']
    .filter(Boolean).join(' · ') || '按已保存配置范围同步';
});
const targetReport = computed(() => reports.value.find(item => parameters.report_id > 0
  ? item.id === parameters.report_id : item.title === parameters.title));
function created(id) {
  result.value = '研报草稿已创建';
  resultRoute.value = { name:'editor', params:{ id } };
  emit('receipt', {status:'saved', message:result.value, route:resultRoute.value, reportId:id});
}
async function loadConfigs() {
  busy.value = true;
  error.value = '';
  try {
    const payload = await api('data/sources');
    if (!payload.can_sync) throw new Error('当前账号无权同步数据');
    const keyword = String(parameters.source || '').trim().toLowerCase();
    configs.value = (payload.configs || []).filter(item => item.enabled &&
      (!keyword || [item.name, item.source, item.source_name].some(text => String(text || '').toLowerCase().includes(keyword))));
    if (configs.value.length === 1) configId.value = configs.value[0].id;
    choicesLoaded.value = true;
  } catch (err) {
    error.value = err.message || '读取同步配置失败';
  } finally {
    busy.value = false;
  }
}
function recordError(err) {
  emit('receipt', actionFailure(err));
}
const weeklyBoard = ref(null), boardEvidence = ref([]), chosenEvidence = ref([]);
async function loadBoard() {
  if (busy.value || props.disabled) return;
  busy.value = true;
  error.value = '';
  try {
    const {items = []} = await api('weekly-boards');
    weeklyBoard.value = items.find(item => item.id === parameters.board_id) || null;
    if (!weeklyBoard.value) throw new Error('看板不存在或无权访问');
  } catch(err) { error.value = err.message || '读取失败'; }
  finally { busy.value = false; }
}
async function execute() {
  if (busy.value || props.disabled || result.value) return;
  if (action === 'sync_source' && !selectedConfig.value) return;
  if (action === 'run_weekly_board' && !weeklyBoard.value) return;
  if (action === 'extract_viewpoints' && (!start.value || !end.value || start.value > end.value)) return;
  error.value = '';
  busy.value = true;
  emit('receipt', {status:'running', message:''});
  try {
    if (action === 'sync_source') {
      const response = await api('data/configs/run', { id:configId.value });
      if (!response.ok) throw Object.assign(new Error(response.message || '同步失败'), {status:400});
      result.value = response.message || '数据同步完成';
      resultRoute.value = { name:'data' };
    } else if (action === 'run_weekly_board') {
      const board = weeklyBoard.value;
      const receipt = await api('weekly-boards/run',{id:board.id,revision:board.revision});
      if (!Number.isInteger(receipt.id) || !Array.isArray(receipt.series)) throw new Error('取数未返回明确回执');
      const hits = receipt.series.reduce((sum,item) => sum + item.hits.length, 0);
      const missing = receipt.series.filter(item => !item.count).length;
      result.value = '服务端记录 #' + receipt.id + ' · 命中 ' + hits + ' 项 · 无观测 ' + missing + ' 条指标';
      resultRoute.value = {name:'weeklyCharts',query:{group:board.id,run:String(receipt.id)}};
      boardEvidence.value = receipt.series.filter(item => item.samples?.length).map(item => ({
        title:item.indicator.slice(0,100),
        summary:[
          '来源：' + item.source + (isSampleSource(item.source) ? '（模拟／样例）' : '') + ' · 单位 ' + (item.unit || '—'),
          '服务端取数 #' + receipt.id + ' · ' + receipt.range.join(' 至 '),
          '有效观察 ' + item.count + ' 日 · 基准缺项 ' + item.missing + ' · 阈值命中 ' + item.hits.length,
        ],
        samples:item.samples,
        columns:['观测日期','观测值'],
        rows:item.samples.slice(-10).reverse().map(([day,value])=>[day,String(value)]),
      }));

    } else {
      const response = await api('viewpoints/extract', { start_date:start.value, end_date:end.value, method:method.value });
      queued.value = typeof response.task_id === 'string' && Boolean(response.task_id);
      if (!queued.value && !Number.isInteger(response.added)) throw new Error('提取接口未返回明确结果');
      result.value = queued.value ? 'AI 提取任务已排队，可到观点跟踪查看进度' : '提取完成，新增 ' + response.added + ' 条候选观点';
      resultRoute.value = { name:'viewpoints' };
    }
    emit('receipt', {status:queued.value ? 'queued' : 'saved', message:result.value, route:resultRoute.value});
  } catch (err) {
    error.value = err.message || '操作执行失败';
    recordError(err);
  } finally {
    busy.value = false;
  }
}
</script>

<style scoped>
.action-card { padding: 12px; margin: 6px 0; border: 1px solid var(--el-border-color); border-radius: 8px; background: var(--el-bg-color); }
header, .action-fields { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
.action-fields label { display: flex; gap: 4px; align-items: center; }
.action-card .el-select { width: min(320px, 100%); }
.action-error { color: var(--el-color-danger); }
</style>
