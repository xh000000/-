import { computed, ref, watch } from 'vue';
import { ElMessage } from 'element-plus';
import { user } from '../store/session';

export function useWeeklyChartStorage() {
  const weeklyGroups = ref([]);
  const weeklyStorageKey = computed(() => user.value?.id ? 'research.weekly-chart-groups.' + user.value.id : '');
  watch(weeklyStorageKey, key => {
    try {
      const saved = key ? JSON.parse(localStorage.getItem(key)) : null;
      weeklyGroups.value = Array.isArray(saved) ? saved : [];
    } catch {
      weeklyGroups.value = [];
    }
  }, { immediate: true });

  function writeWeekly(groups) {
    try {
      if (!weeklyStorageKey.value) throw new Error('请登录后保存图表组');
      localStorage.setItem(weeklyStorageKey.value, JSON.stringify(groups));
      weeklyGroups.value = groups;
      return true;
    } catch (error) {
      ElMessage.error(error.message || '无法保存图表组');
      return false;
    }
  }
  return { weeklyGroups, weeklyStorageKey, writeWeekly };
}
