<template>
  <AgentReportTransition v-if="action === 'report_transition'" :parameters="parameters" :disabled="disabled" @receipt="receipt => emit('receipt', receipt)" />
  <section v-else class="action-card" :aria-label="names[action]">
    <header><strong>{{ names[action] }}</strong><el-tag size="small" :type="result ? 'success' : 'info'">{{ result ? (queued ? '已排队' : '已完成') : '待确认' }}</el-tag></header>
    <div v-if="result" role="status">
      {{ result }}
      <router-link v-if="resultRoute" :to="resultRoute">查看结果</router-link>
    </div>
    <template v-else-if="action === 'create_draft'">
      <p class="caption">{{ [parameters.title, parameters.commodity, parameters.category, parameters.author, parameters.report_date].filter(Boolean).join(' · ') || '请选择研报分类、品种和署名。' }}</p>
      <el-button :disabled="disabled" @click="draftVisible = true">核对并创建草稿</el-button>
      <NewReportDialog v-model="draftVisible" :prefill="parameters" @saved="created" @save-start="emit('receipt', {status:'running'})" @save-error="recordError" />
    </template>
    <template v-else-if="action === 'insert_basket'">
      <p class="caption">确认要插入的素材，然后选择可编辑的研报与章节。</p>
      <ResearchBasket v-if="!disabled" :action-reference="reference" :preferred-report-id="targetReport?.id" :preferred-section-id="parameters.section_id" />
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
import ResearchBasket from './ResearchBasket.vue';

const props = defineProps({ proposal:{ type:Object, required:true }, disabled:Boolean, reference:Object });
const emit = defineEmits(['receipt']);
const { action, parameters } = props.proposal;
const names = { create_draft:'新建研报草稿', sync_source:'立即同步数据源', extract_viewpoints:'提取候选观点', insert_basket:'插入研报素材' };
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
  emit('receipt', {status:'saved', message:result.value, route:resultRoute.value});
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
async function execute() {
  if (busy.value || props.disabled || result.value) return;
  if (action === 'sync_source' && !selectedConfig.value) return;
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
