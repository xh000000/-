<template>
  <section class="panel balance-panel" aria-label="月度供需平衡表">
    <div class="balance-heading">
      <h2>月度供需平衡表</h2>
      <el-button :loading="loading" @click="load">刷新平衡表</el-button>
    </div>
    <div class="balance-controls">
      <el-date-picker v-model="year" type="year" value-format="YYYY" :clearable="false" aria-label="平衡表年份" />
      <el-radio-group v-model="kind" aria-label="平衡表数据类型">
        <el-radio-button value="actual">实际值</el-radio-button>
        <el-radio-button value="forecast">预测值</el-radio-button>
      </el-radio-group>
      <el-button v-if="canMaintain" type="primary" :disabled="loading" @click="openForm()">登记月份</el-button>
      <ResearchSnapshotCitation :snapshot="snapshot" :preferred-report-id="preferredReportId" :preferred-section-id="preferredSectionId" />
    </div>
    <p class="caption">推算期末 = 期初库存＋产量＋进口－消费－出口。库存差额 = 登记期末－推算期末。每行数量使用同一单位。</p>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <el-table v-else :key="year + ':' + kind" :data="filtered" row-key="id" v-loading="loading" size="small"
      :empty-text="'该年暂无' + kindLabel + '记录'" @selection-change="selected = $event">
      <el-table-column type="selection" width="44" />
      <el-table-column prop="period" label="月份" min-width="95" />
      <el-table-column prop="unit" label="单位" min-width="65" />
      <el-table-column v-for="[key,label] in measures" :key="key" :prop="key" :label="label" min-width="88" align="right" />
      <el-table-column label="推算期末" min-width="95" align="right">
        <template #default="{row}"><span :class="{warning: Number(row.expected_closing) < 0}">{{ row.expected_closing }}</span></template>
      </el-table-column>
      <el-table-column label="库存差额" min-width="95" align="right">
        <template #default="{row}"><span :class="{warning: Number(row.difference) !== 0}">{{ row.difference ?? '—' }}</span></template>
      </el-table-column>
      <el-table-column prop="source" label="数据来源" min-width="140" show-overflow-tooltip />
      <el-table-column prop="notes" label="口径或假设" min-width="140" show-overflow-tooltip />
      <el-table-column label="操作" min-width="165">
        <template #default="{row}">
          <el-button link type="primary" @click="openScenario(row)">测算</el-button>
          <template v-if="canMaintain && row.can_edit">
            <el-button link type="primary" @click="openForm(row)">编辑</el-button>
            <el-button link type="danger" @click="remove(row)">移除</el-button>
          </template>
        </template>
      </el-table-column>
    </el-table>

    <SupplyScenario v-if="scenarioBaseline" v-model="scenarioVisible" :baseline="scenarioBaseline" :commodity="commodity.name"
      :preferred-report-id="preferredReportId" :preferred-section-id="preferredSectionId" />

    <el-dialog v-model="visible" :title="form.id ? '编辑平衡表记录' : '登记月度供需'" width="min(650px, 95vw)">
      <el-form label-position="top">
        <div class="balance-fields">
          <el-form-item label="月份" required><el-date-picker v-model="form.period" type="month" value-format="YYYY-MM" :disabled="!!form.id" /></el-form-item>
          <el-form-item label="类型" required>
            <el-select v-model="form.kind" :disabled="!!form.id">
              <el-option label="实际值" value="actual" /><el-option label="预测值" value="forecast" />
            </el-select>
          </el-form-item>
          <el-form-item label="单位" required><el-input v-model="form.unit" placeholder="如 万吨" maxlength="30" /></el-form-item>
          <el-form-item v-for="[key,label] in measures" :key="key" :label="label" :required="key !== 'closing_stock'">
            <el-input v-model="form[key]" inputmode="decimal" maxlength="19" :placeholder="key === 'closing_stock' ? '可留空' : '没有发生时填 0'" />
          </el-form-item>
        </div>
        <el-form-item label="数据来源" required><el-input v-model="form.source" maxlength="300" placeholder="注明机构、统计表或测算来源" /></el-form-item>
        <el-form-item label="口径或预测假设"><el-input v-model="form.notes" type="textarea" maxlength="800" /></el-form-item>
      </el-form>
      <el-alert v-if="formError" :title="formError" type="error" :closable="false" />
      <template #footer>
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="!valid" @click="save">保存记录</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import { api } from '../api';
import { user } from '../store/session';
import SupplyScenario from './SupplyScenario.vue';
import ResearchSnapshotCitation from './ResearchSnapshotCitation.vue';

const props = defineProps({ commodity: { type: Object, required: true }, today: { type: String, required: true },
  preferredReportId: [Number, String], preferredSectionId: String });
const measures = [
  ['opening_stock', '期初库存'], ['production', '产量'], ['imports', '进口'],
  ['consumption', '消费'], ['exports', '出口'], ['closing_stock', '登记期末'],
];
const year = ref(props.today.slice(0, 4)), kind = ref('actual');
const kindLabel = computed(() => kind.value === 'actual' ? '实际值' : '预测值');
const rows = ref([]), selected = ref([]), loading = ref(false), error = ref('');
const filtered = computed(() => rows.value.filter(row => row.kind === kind.value));
const canMaintain = computed(() => ['admin', 'researcher'].includes(user.value?.role));
let request = 0;
async function load() {
  if (!year.value) return;
  const id = ++request;
  loading.value = true; error.value = '';
  rows.value = []; selected.value = [];
  try {
    const result = await api('supply-balances?' + new URLSearchParams({ commodity_id: props.commodity.id, year: year.value }));
    if (id === request) rows.value = result.items || [];
  } catch (err) {
    if (id === request) error.value = err.message || '读取供需平衡表失败';
  } finally {
    if (id === request) loading.value = false;
  }
}
watch(year, load, { immediate: true });
watch(kind, () => { selected.value = []; });

const scenarioVisible = ref(false), scenarioBaseline = ref(null);
function openScenario(row) {
  scenarioBaseline.value = { ...row };
  scenarioVisible.value = true;
}

const visible = ref(false), saving = ref(false), formError = ref('');
const form = reactive({});
const valid = computed(() => form.period && form.unit?.trim() && form.source?.trim() &&
  measures.filter(([key]) => key !== 'closing_stock').every(([key]) => String(form[key] ?? '').trim()));
function openForm(row) {
  const period = year.value === props.today.slice(0, 4) ? props.today.slice(0, 7) : year.value + '-01';
  Object.assign(form, { id: null, revision: null, period, kind: kind.value, unit: '', source: '', notes: '',
    ...Object.fromEntries(measures.map(([key]) => [key, ''])), ...(row || {}) });
  formError.value = '';
  visible.value = true;
}
async function save() {
  if (!valid.value || saving.value) return;
  saving.value = true; formError.value = '';
  try {
    const payload = { commodity_id: props.commodity.id, id: form.id, revision: form.revision, period: form.period,
      kind: form.kind, unit: form.unit, source: form.source, notes: form.notes };
    for (const [key] of measures) payload[key] = form[key];
    const result = await api('supply-balances', payload);
    visible.value = false;
    kind.value = result.kind;
    if (year.value !== result.period.slice(0, 4)) year.value = result.period.slice(0, 4);
    else await load();
    ElMessage.success('月度记录已保存');
  } catch (err) {
    formError.value = err.message || '保存失败';
  } finally {
    saving.value = false;
  }
}
async function remove(row) {
  try { await ElMessageBox.confirm('移除 ' + row.period + ' 的' + kindLabel.value + '记录？已引用到研报的快照会保留。', '移除平衡表记录', { type: 'warning' }); }
  catch { return; }
  try { await api('supply-balances/delete', { id: row.id, revision: row.revision }); await load(); }
  catch (err) { ElMessage.error(err.message || '移除失败'); }
}

const snapshot = computed(() => {
  const sorted = selected.value.filter(row => row.kind === kind.value).slice().sort((a,b) => a.period.localeCompare(b.period));
  if (!sorted.length) return null;
  const columns = ['月份', '单位', ...measures.map(([, label]) => label), '推算期末', '库存差额'];
  const summary = ['数据类型：' + kindLabel.value + '；共 ' + sorted.length + ' 个月。',
    '推算期末＝期初库存＋产量＋进口－消费－出口；库存差额＝登记期末－推算期末。',
    ...sorted.map(row => row.period + ' 数据来源：' + row.source + (row.notes ? '；口径或假设：' + row.notes : ''))];
  return { title: props.commodity.name + '月度供需平衡表（' + kindLabel.value + '）', columns, summary,
    rows: sorted.map(row => [row.period, row.unit, ...measures.map(([key]) => row[key] ?? '—'), row.expected_closing, row.difference ?? '—']),
    samples: sorted.map(row => [row.period + '-01', Number(row.expected_closing)]),
  };
});
</script>

<style scoped>
.balance-panel { padding: 18px; margin-bottom: 16px; }
.balance-heading, .balance-controls { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 10px; }
.balance-heading { justify-content: space-between; }
.balance-controls .el-button { margin-left: 0; }
h2 { margin: 0; font-size: 17px; }
.balance-fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(155px, 1fr)); gap: 0 12px; }
.balance-fields .el-date-editor { width: 100%; }
.warning { color: var(--el-color-warning-dark-2); font-weight: 600; }
</style>
