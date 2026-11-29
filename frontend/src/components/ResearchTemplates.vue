<template>
  <el-button :disabled="disabled" @click="open">研究模板</el-button>
  <el-dialog v-model="visible" title="个人研究模板" width="min(570px, 95vw)">
    <p class="caption">模板保存 {{ commodity.name }} 的指标选择和基差观察区间。载入后读取当前数据，历史研报的已保存快照不会变化。</p>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <el-table :data="items" v-loading="loading" size="small" max-height="280" empty-text="该品种暂无个人模板">
      <el-table-column prop="name" label="模板名称" min-width="140" />
      <el-table-column label="基差区间" width="95">
        <template #default="{row}">{{ row.settings.basis_days }} 天</template>
      </el-table-column>
      <el-table-column label="操作" width="180">
        <template #default="{row}">
          <el-button link type="primary" :disabled="busy" @click="apply(row)">载入</el-button>
          <el-button link :disabled="busy" @click="startEdit(row)">更新</el-button>
          <el-button link type="danger" :disabled="busy" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
    <div class="preset-form">
      <el-input v-model="name" maxlength="80" placeholder="例如：周报观察组合" aria-label="模板名称" @keyup.enter="save" />
      <el-button v-if="editingId" :disabled="busy" @click="reset">取消更新</el-button>
      <el-button type="primary" :loading="busy" :disabled="loading || !name.trim()" @click="save">
        {{ editingId ? '用当前设置更新' : '保存当前设置' }}
      </el-button>
    </div>
  </el-dialog>
</template>

<script setup>
import { ref } from 'vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import { api } from '../api';

const props = defineProps({ commodity: { type: Object, required: true }, settings: { type: Object, required: true }, disabled: Boolean });
const emit = defineEmits(['apply']);
const visible = ref(false), loading = ref(false), busy = ref(false), error = ref('');
const items = ref([]), editingId = ref(null), name = ref('');
function reset() { editingId.value = null; name.value = ''; }
async function open() {
  visible.value = true;
  reset();
  loading.value = true;
  error.value = '';
  items.value = [];
  try {
    const result = await api('research-templates?commodity_id=' + props.commodity.id);
    items.value = result.items || [];
  } catch (err) {
    error.value = err.message || '读取模板失败';
  } finally {
    loading.value = false;
  }
}
function startEdit(row) { editingId.value = row.id; name.value = row.name; }
function apply(row) { emit('apply', row.settings); visible.value = false; }
async function save() {
  if (busy.value || loading.value || !name.value.trim()) return;
  busy.value = true; error.value = '';
  try {
    const payload = { commodity_id: props.commodity.id, name: name.value, settings: props.settings };
    if (editingId.value) payload.id = editingId.value;
    const saved = await api('research-templates', payload);
    items.value = [...items.value.filter(item => item.id !== saved.id), saved]
      .sort((a, b) => a.name.localeCompare(b.name, 'zh-CN'));
    reset();
    ElMessage.success('模板已保存');
  } catch (err) {
    error.value = err.message || '保存模板失败';
  } finally {
    busy.value = false;
  }
}
async function remove(row) {
  try { await ElMessageBox.confirm('删除「' + row.name + '」？', '删除模板', { type: 'warning' }); }
  catch { return; }
  if (busy.value) return;
  busy.value = true; error.value = '';
  try {
    await api('research-templates/delete', { id: row.id });
    items.value = items.value.filter(item => item.id !== row.id);
    if (editingId.value === row.id) reset();
  } catch (err) {
    error.value = err.message || '删除模板失败';
  } finally {
    busy.value = false;
  }
}
</script>

<style scoped>
.preset-form { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 16px; }
.preset-form .el-input { flex: 1 1 220px; }
.preset-form .el-button { margin-left: 0; }
</style>
