<template>
  <PageContainer title="周报图表组">
    <template #actions>
      <ResearchBasket />
      <el-button type="primary" @click="router.push({ name: 'indicators' })">去指标查询创建</el-button>
    </template>
      <section v-if="weeklyGroups.length" class="panel weekly-groups" aria-label="已保存的周报图表组">
        <el-select v-model="weeklyId" :disabled="weeklyLoading" placeholder="选择图表组" aria-label="选择周报图表组">
          <el-option v-for="group in weeklyGroups" :key="group.id" :label="group.name" :value="group.id" />
        </el-select>
        <el-button :disabled="!weeklyId" :loading="weeklyLoading" @click="loadWeekly">取数并预览</el-button>
        <el-button :disabled="!weeklyId || weeklyLoading" @click="removeWeekly">移除图表组</el-button>
      </section>
    <el-empty v-else description="还没有周报图表组。可到指标查询勾选指标后保存。" />
    <IndicatorComparison v-if="activeWeekly && comparison.length" :key="weeklyRun" :items="comparison"
      :weekly-group="activeWeekly" @update-weekly="updateWeekly" @update-rules="updateRules" />
  </PageContainer>
</template>

<script setup>
import { ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { ElMessage, ElMessageBox } from 'element-plus';
import ResearchBasket from '../components/ResearchBasket.vue';
import PageContainer from '../components/PageContainer.vue';
import IndicatorComparison from '../components/IndicatorComparison.vue';
import { useWeeklyChartStorage } from '../utils/weeklyChartStorage';
import { chartSeriesKey as indicatorKey } from '../utils/weeklyChartGroup';
import { api } from '../api';

const route = useRoute(), router = useRouter();
const { weeklyGroups, weeklyStorageKey, writeWeekly } = useWeeklyChartStorage();
const weeklyId = ref(''), comparison = ref([]), activeWeekly = ref(null), weeklyRun = ref(0), weeklyLoading = ref(false);
watch([weeklyStorageKey, () => route.query.group], ([, id]) => {
  clearComparison();
  weeklyId.value = weeklyGroups.value.find(group => group.id === id)?.id || '';
}, { immediate: true });
watch(weeklyId, clearComparison);

function updateWeekly(baseline) {
  saveActiveGroup({ baseline }, '本期数据已保存为下次对比基准');
}
function updateRules(rules) {
  saveActiveGroup({ rules }, '异动规则已保存');
}
function saveActiveGroup(changes, message) {
  const group = activeWeekly.value;
  if (!group) return;
  const updated = { ...group, ...changes };
  if (writeWeekly(weeklyGroups.value.map(item => item.id === group.id ? updated : item))) {
    activeWeekly.value = updated;
    ElMessage.success(message);
  }
}
async function loadWeekly() {
  const group = weeklyGroups.value.find(item => item.id === weeklyId.value);
  if (!group) return;
  const storageKey = weeklyStorageKey.value;
  weeklyLoading.value = true;
  try {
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
  const group = weeklyGroups.value.find(item => item.id === weeklyId.value);
  if (!group) return;
  const storageKey = weeklyStorageKey.value;
  try {
    await ElMessageBox.confirm('移除图表组「' + group.name + '」？', '移除图表组', { type: 'warning' });
    if (weeklyStorageKey.value !== storageKey) return;
    if (writeWeekly(weeklyGroups.value.filter(item => item.id !== group.id))) {
      if (weeklyId.value === group.id) weeklyId.value = '';
      if (activeWeekly.value?.id === group.id) clearComparison();
    }
  } catch { /* 用户取消 */ }
}
function clearComparison() {
  comparison.value = [];
  activeWeekly.value = null;
}
</script>

<style scoped>
.weekly-groups { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; padding: 12px; }
.weekly-groups .el-select { width: min(260px, 100%); }
.weekly-groups { margin-bottom: 14px; }
</style>
