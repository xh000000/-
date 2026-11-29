<template>
  <section class="panel market-overview" aria-label="跨品种市场概览">
    <h2>跨品种市场概览</h2>
    <div class="market-controls">
      <el-select v-model="chosen" multiple filterable collapse-tags :multiple-limit="6" placeholder="选择最多 6 个品种" aria-label="选择对照品种">
        <el-option v-for="item in commodities" :key="item.id" :label="item.name" :value="item.name" />
      </el-select>
      <el-select v-model="metric" aria-label="指标类别">
        <el-option v-for="[key, label] in Object.entries(metrics)" :key="key" :label="label" :value="key" />
      </el-select>
      <label>核对日期 <input v-model="asOf" type="date"></label>
      <el-button :disabled="!chosen.length" :loading="loading" @click="load">查询入库数据</el-button>
    </div>
    <p class="caption">逐品种列出最新一条观测所在的指标序列及来源。选择日期后核对该序列当天是否有数据。未选日期时，各品种观测日期可以不同；变化率相对该序列上一条有效观测。</p>
    <el-table v-if="rows.length" :data="rows" size="small">
      <el-table-column prop="commodity" label="品种" min-width="90" />
      <el-table-column prop="indicator" label="指标" min-width="175" />
      <el-table-column prop="source" label="来源" min-width="100">
        <template #default="{row}">{{ row.source || '—' }}{{ isSampleSource(row.source || '') ? '（模拟／样例）' : '' }}</template>
      </el-table-column>
      <el-table-column label="最新值" min-width="115">
        <template #default="{row}">{{ format(row.last_value) }} {{ row.unit }}</template>
      </el-table-column>
      <el-table-column label="较上期" min-width="95">
        <template #default="{row}">{{ format(row.last_change_pct, '%') }}</template>
      </el-table-column>
      <el-table-column prop="last_date" label="观测日期" min-width="110" />
      <el-table-column label="覆盖" min-width="140">
        <template #default="{row}">{{ row.error || (row.stale ? '数据滞后' : '有观测') }}</template>
      </el-table-column>
    </el-table>
  </section>
</template>

<script setup>
import { ref, watch } from 'vue';
import { api } from '../api';
import { isSampleSource } from '../utils/weeklyChartGroup';

const props = defineProps({ commodities:Array, initial:String });
const metrics = { close:'收盘价', settle:'结算价', spot:'现货价', inventory:'库存' };
const chosen = ref(props.initial ? [props.initial] : []), metric = ref('close');
const asOf = ref('');
const rows = ref([]), loading = ref(false);
const format = (value, suffix = '') => Number.isFinite(value)
  ? value.toLocaleString('zh-CN', {maximumFractionDigits:4}) + suffix : '—';
let request = 0;
watch([chosen, metric, asOf], () => { request++; rows.value = []; loading.value = false; });
async function load() {
  const id = ++request, kind = metric.value, date = asOf.value;
  loading.value = true;
  const result = await Promise.all(chosen.value.map(async commodity => {
    try {
      const { indicators = [] } = await api('data/indicators?' + new URLSearchParams({commodity}));
      const matches = indicators.filter(item => item.metric === kind && Number.isFinite(item.last_value))
        .sort((a,b) => String(b.last_date || '').localeCompare(String(a.last_date || '')));
      const item = matches[0];
      if (!item) return {commodity,error:'暂无该类有效观测'};
      if (!date) return {...item,commodity};
      const nextDay = new Date(Date.parse(date) + 86400000).toISOString().slice(0,10);
      const query = new URLSearchParams({source:item.source,indicator:item.indicator,start:date,end:nextDay});
      const {points = []} = await api('data/series?' + query);
      const values = new Set(points.filter(point => String(point.date).slice(0,10) === date &&
        point.unit === item.unit && Number.isFinite(point.value)).map(point => point.value));
      return {...item,commodity,last_date:date,last_value:values.size === 1 ? [...values][0] : null,
        last_change_pct:null,stale:false,error:values.size === 1 ? '' : values.size ? '当日数据冲突' : '日期无观测'};
    } catch {
      return {commodity, error:'指标读取失败'};
    }
  }));
  if (id !== request) return;
  rows.value = result;
  loading.value = false;
}
</script>

<style scoped>
.market-overview { padding: 14px; margin-bottom: 14px; }
.market-overview h2 { margin-top: 0; font-size: 1rem; }
.market-controls { display: flex; flex-wrap: wrap; gap: 8px; }
.market-controls .el-select { width: min(260px, 100%); }
</style>
