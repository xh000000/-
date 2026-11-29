<template>
  <section class="panel plant-panel" aria-label="装置检修与产量影响">
    <h2>装置检修与产量影响</h2>
    <div class="plant-controls">
      <el-date-picker v-model="month" type="month" value-format="YYYY-MM" :clearable="false" aria-label="检修统计月份" />
      <el-radio-group v-model="kind" aria-label="检修状态">
        <el-radio-button value="planned">计划检修</el-radio-button>
        <el-radio-button value="confirmed">已确认</el-radio-button>
      </el-radio-group>
      <el-button @click="load" :loading="loading">刷新</el-button>
      <el-button v-if="canMaintain" type="primary" @click="openForm()">登记检修</el-button>
      <ResearchSnapshotCitation :snapshot="snapshot" :preferred-report-id="preferredReportId" :preferred-section-id="preferredSectionId" />
    </div>
    <p class="caption">{{ formula }}</p>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <template v-else>
      <p v-if="!loading">本月{{ truncated ? '已列出记录' : '' }}估算减产：计划 <strong>{{ amount(totals.planned) }} 万吨</strong>，已确认 <strong>{{ amount(totals.confirmed) }} 万吨</strong>。</p>
      <el-alert v-if="truncated" title="仅展示前 1,000 条月内记录，合计为已列出记录的小计。" type="warning" :closable="false" />
      <el-table :key="month + ':' + kind" :data="filtered" row-key="id" size="small" v-loading="loading"
        empty-text="该月暂无此状态的检修记录" @selection-change="selected = $event">
        <el-table-column type="selection" width="44" :selectable="(row) => selected.length < 12 || selected.some(item => item.id === row.id)" />
        <el-table-column prop="facility" label="装置" min-width="155" show-overflow-tooltip />
        <el-table-column prop="start_date" label="检修首日" min-width="105" />
        <el-table-column prop="restart_date" label="复产日" min-width="105" />
        <el-table-column prop="month_days" label="月内天数" min-width="85" />
        <el-table-column prop="capacity" label="年产能（万吨）" min-width="115" />
        <el-table-column label="开工率 / 减产比例" min-width="132">
          <template #default="{row}">{{ row.normal_rate }}% / {{ row.cut_rate }}%</template>
        </el-table-column>
        <el-table-column label="估算减产（万吨）" min-width="130" align="right">
          <template #default="{row}">{{ amount(row.impact) }}</template>
        </el-table-column>
        <el-table-column prop="source" label="来源" min-width="130" show-overflow-tooltip />
        <el-table-column prop="notes" label="说明" min-width="120" show-overflow-tooltip />
        <el-table-column v-if="canMaintain" label="操作" width="108">
          <template #default="{row}">
            <template v-if="row.can_edit">
              <el-button link type="primary" @click="openForm(row)">编辑</el-button>
              <el-button link type="danger" @click="remove(row)">移除</el-button>
            </template>
          </template>
        </el-table-column>
      </el-table>
      <p v-if="selected.length" class="caption">已选 {{ selected.length }} 条，每次最多引用 12 条。</p>
    </template>

    <el-dialog v-model="visible" :title="form.id ? '编辑检修记录' : '登记装置检修'" width="min(650px, 95vw)">
      <el-form label-position="top">
        <el-form-item label="装置名称" required><el-input v-model="form.facility" maxlength="140" placeholder="企业＋工厂或装置编号" /></el-form-item>
        <div class="plant-fields">
          <el-form-item label="状态" required>
            <el-select v-model="form.kind"><el-option label="计划检修" value="planned" /><el-option label="已确认" value="confirmed" /></el-select>
          </el-form-item>
          <el-form-item label="检修首日" required><el-date-picker v-model="form.start_date" type="date" value-format="YYYY-MM-DD" /></el-form-item>
          <el-form-item label="复产日" required><el-date-picker v-model="form.restart_date" type="date" value-format="YYYY-MM-DD" /></el-form-item>
          <el-form-item label="年产能（万吨）" required><el-input v-model="form.capacity" inputmode="decimal" maxlength="19" /></el-form-item>
          <el-form-item label="正常开工率（%）" required><el-input v-model="form.normal_rate" inputmode="decimal" maxlength="10" /></el-form-item>
          <el-form-item label="检修减产比例（%）" required><el-input v-model="form.cut_rate" inputmode="decimal" maxlength="10" /></el-form-item>
        </div>
        <el-form-item label="数据来源" required><el-input v-model="form.source" maxlength="300" placeholder="注明公告、调研或内部资料来源" /></el-form-item>
        <el-form-item label="口径或假设"><el-input v-model="form.notes" type="textarea" maxlength="650" /></el-form-item>
      </el-form>
      <el-alert v-if="formError" :title="formError" type="error" :closable="false" />
      <template #footer>
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" :disabled="!valid" :loading="saving" @click="save">保存检修</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import { api } from '../api';
import { user } from '../store/session';
import ResearchSnapshotCitation from './ResearchSnapshotCitation.vue';

const emit = defineEmits(['changed']);
const props = defineProps({ commodity: { type: Object, required: true }, today: { type: String, required: true },
  preferredReportId: [Number, String], preferredSectionId: String });
const formula = '估算减产＝年产能÷365×月内检修天数×正常开工率×检修减产比例。含检修首日，不含复产日；已确认也仍为估算。';
const month = ref(props.today.slice(0, 7)), kind = ref('planned');
const rows = ref([]), selected = ref([]), totals = ref({}), loading = ref(false), error = ref(''), truncated = ref(false);
const filtered = computed(() => rows.value.filter(row => row.kind === kind.value));
const canMaintain = computed(() => ['admin', 'researcher'].includes(user.value?.role));
const amount = raw => raw == null ? '—' : String(raw).replace(/(\.\d*?[1-9])0+$|\.0+$/, '$1');
let requestId = 0;

async function load() {
  if (!month.value) return;
  const id = ++requestId;
  selected.value = []; rows.value = []; error.value = ''; truncated.value = false; loading.value = true;
  try {
    const result = await api('plant-maintenance?' + new URLSearchParams({ commodity_id: props.commodity.id, period: month.value }));
    if (id !== requestId) return;
    rows.value = result.items || [];
    totals.value = result.totals || {};
    truncated.value = Boolean(result.truncated);
  } catch (err) {
    if (id === requestId) error.value = err.message || '读取装置检修失败';
  } finally {
    if (id === requestId) loading.value = false;
  }
}
watch(month, load, { immediate: true });
watch(kind, () => { selected.value = []; });

const visible = ref(false), saving = ref(false), formError = ref('');
const form = reactive({});
const valid = computed(() => form.facility?.trim() && form.source?.trim() && form.start_date && form.restart_date &&
  [form.capacity, form.normal_rate, form.cut_rate].every(value => String(value ?? '').trim()));
function openForm(row) {
  Object.assign(form, { id: null, revision: null, facility: '', source: '', notes: '', kind: kind.value,
    start_date: month.value === props.today.slice(0, 7) ? props.today : month.value + '-01', restart_date: '',
    capacity: '', normal_rate: '100', cut_rate: '100', ...(row || {}) });
  formError.value = '';
  visible.value = true;
}
async function save() {
  if (!valid.value || saving.value) return;
  saving.value = true; formError.value = '';
  try {
    const { id, revision, facility, source, notes, kind: status, start_date, restart_date, capacity, normal_rate, cut_rate } = form;
    const saved = await api('plant-maintenance', { commodity_id: props.commodity.id, id, revision, facility, source, notes,
      kind: status, start_date, restart_date, capacity, normal_rate, cut_rate });
    visible.value = false;
    kind.value = saved.kind;
    const current = month.value;
    if (current < saved.start_date.slice(0, 7) || current + '-01' >= saved.restart_date) month.value = saved.start_date.slice(0, 7);
    else await load();
    emit('changed');
    ElMessage.success('检修记录已保存');
  } catch (err) {
    formError.value = err.message || '保存检修记录失败';
  } finally {
    saving.value = false;
  }
}
async function remove(row) {
  try { await ElMessageBox.confirm('移除「' + row.facility + '」的检修记录？已引用的快照会保留。', '移除检修记录', { type: 'warning' }); }
  catch { return; }
  try { await api('plant-maintenance/delete', { id: row.id, revision: row.revision }); emit('changed'); await load(); }
  catch (err) { ElMessage.error(err.message || '移除失败'); }
}

const snapshot = computed(() => {
  const picked = selected.value.filter(row => row.kind === kind.value).slice().sort((a,b) => a.start_date.localeCompare(b.start_date) || a.id - b.id);
  if (!picked.length || picked.length > 12) return null;
  const scaled = picked.reduce((total, row) => {
    const [whole, fraction = ''] = String(row.impact).split('.');
    return total + BigInt(whole) * 1000000n + BigInt(fraction.padEnd(6, '0'));
  }, 0n);
  const sum = amount(String(scaled / 1000000n) + '.' + String(scaled % 1000000n).padStart(6, '0'));
  return { title: props.commodity.name + '装置检修与产量影响',
    summary: [month.value + ' · ' + (kind.value === 'planned' ? '计划检修' : '已确认') +
      ' · 已选 ' + picked.length + ' 条记录，估算减产 ' + sum + ' 万吨。', formula,
      ...picked.map(row => row.facility + ' 数据来源：' + row.source + '；记录 v' + row.revision +
        (row.notes ? '；说明：' + row.notes : ''))],
    columns: ['装置', '检修区间（不含复产日）', '月内天数', '年产能（万吨）', '开工率', '减产比例', '估算减产（万吨）'],
    rows: picked.map(row => [row.facility.slice(0,120), row.start_date + ' 至 ' + row.restart_date,
      String(row.month_days), row.capacity, row.normal_rate + '%', row.cut_rate + '%', amount(row.impact)]),
    samples: [[month.value + '-01', Number(sum)]],
  };
});
</script>

<style scoped>
.plant-panel { padding: 18px; margin-bottom: 16px; }
h2 { font-size: 17px; margin: 0 0 12px; }
.plant-controls { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
.plant-controls .el-button { margin-left: 0; }
.plant-fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 0 12px; }
.plant-fields .el-date-editor { width: 100%; }
</style>
