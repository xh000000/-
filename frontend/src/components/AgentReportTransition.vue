<template>
  <section class="approval-card" aria-label="研报流程操作">
    <h4>研报流程 · {{ label }}</h4>
    <p v-if="result" role="status">{{ result }}</p>
    <template v-else>
      <p v-if="!preview" class="caption">仅操作已保存的研报版本。确认前请核对目标、版本和当前节点。</p>
      <el-button v-if="!preview" :loading="busy" :disabled="disabled || !action" @click="loadPreview">核对研报状态</el-button>
      <template v-else>
        <p>{{ preview.title }} · #{{ preview.id }} · v{{ preview.version }} · {{ preview.status }}</p>
        <p><a :href="router.resolve({name:'editor',params:{id:preview.id},query:{mode:'view'}}).href" target="_blank" rel="noopener noreferrer">在新标签查看研报正文</a></p>
        <label v-if="action === '退回'">退回原因
          <el-input v-model.trim="note" type="textarea" maxlength="2000" :disabled="busy" />
        </label>
        <el-checkbox v-model="reviewed" :disabled="busy">我已核对这份研报及版本，确认{{ label }}</el-checkbox>
        <el-button type="primary" :loading="busy" :disabled="disabled || !reviewed || (action === '退回' && !note)" @click="execute">确认{{ label }}</el-button>
      </template>
    </template>
    <p v-if="error" role="alert" class="approval-error">{{ error }}</p>
  </section>
</template>

<script setup>
import { computed, ref } from 'vue';
import { useRouter } from 'vue-router';
import { api } from '../api';
import { actionFailure } from '../utils/agentActionRecords';

const props = defineProps({ parameters:{type:Object,required:true}, disabled:Boolean });
const emit = defineEmits(['receipt']);
const actions = { 提交:'送审', 通过:'通过', 退回:'退回', 发布:'发布' };
const action = computed(() => Object.hasOwn(actions, props.parameters.transition) ? props.parameters.transition : '');
const label = computed(() => actions[action.value] || '核对');
const preview = ref(null), busy = ref(false), reviewed = ref(false), note = ref(''), result = ref(''), error = ref('');
const router = useRouter();

async function loadPreview() {
  if (props.disabled || busy.value || !action.value || result.value) return;
  busy.value = true;
  error.value = '';
  try {
    const { report_id:id, title } = props.parameters;
    if (!id && !title?.trim()) throw new Error('请在对话中指定研报编号或完整标题');
    const { reports = [] } = await api('state');
    const matches = reports.filter(item => id > 0 ? Number(item.id) === id : item.title === title.trim());
    if (matches.length !== 1) throw new Error(matches.length ? '有同名研报，请用研报编号重新发起' : '找不到这篇研报，或当前账号无权查看');
    const report = matches[0];
    if (!report.allowed_actions?.includes(action.value)) throw new Error('当前账号或流程节点不允许' + label.value);
    preview.value = { id:report.id, title:report.title, version:report.version, status:report.status, workflow:report.workflow_state };
  } catch (err) {
    error.value = err.message || '读取研报失败';
  } finally {
    busy.value = false;
  }
}

async function execute() {
  const report = preview.value;
  if (props.disabled || busy.value || !report || !reviewed.value || result.value || (action.value === '退回' && !note.value)) return;
  busy.value = true;
  emit('receipt', {status:'running', message:''});
  error.value = '';
  try {
    const response = await api('transition', { id:report.id, action:action.value, note:note.value,
      expected_version:report.version, expected_status:report.status, expected_workflow:report.workflow });
    if (response.ok !== true) throw new Error('审批接口未返回明确结果');
    result.value = report.title + ' · 已' + label.value;
    emit('receipt', {status:'saved', message:result.value, route:{name:'editor', params:{id:report.id}, query:{mode:'view'}}});
  } catch (err) {
    error.value = err.message || '流程操作失败';
    emit('receipt', actionFailure(err));
    if ([403, 404, 409].includes(err.status)) {
      preview.value = null;
      reviewed.value = false;
    }
  } finally {
    busy.value = false;
  }
}
</script>

<style scoped>
.approval-card { padding: 12px; margin: 6px 0; border: 1px solid var(--el-border-color); border-radius: 8px; background: var(--el-bg-color); }
h4 { margin: 0 0 8px; }
.approval-error { color: var(--el-color-danger); }
</style>
