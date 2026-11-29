<template>
  <section class="panel member-positions" aria-label="合约会员持仓">
    <h2>合约会员持仓</h2>
    <form class="member-controls" @submit.prevent="load">
      <label>交易所
        <select v-model="exchange" :disabled="Boolean(declaredExchange)">
          <option value="">请选择</option>
          <option v-for="[code, name] in Object.entries(exchanges)" :key="code" :value="code">{{ name }}</option>
        </select>
      </label>
      <label>查询日期 <input v-model="date" type="date" required :max="today"></label>
      <label>对比日期 <input v-model="baseline" type="date" :max="date || today"></label>
      <el-button native-type="submit" type="primary" :loading="loading" :disabled="!exchange || !date">查询官方排名</el-button>
    </form>
    <p class="caption">指定同一合约比较排名；「日增减」取自交易所，相对上一交易日。</p>
    <details @toggle="openCoverage">
      <summary>查看交易所接入情况</summary>
      <p v-if="coverageError" role="alert">{{ coverageError }}</p>
      <p v-else-if="!coverage.length" class="caption">正在读取交易所来源…</p>
      <ul v-else>
        <li v-for="item in coverage" :key="item.code">
          <a :href="item.url" target="_blank" rel="noopener noreferrer">{{ item.name }}</a>
          {{ item.connected ? '已配置官方查询' : '暂未接入' }}
        </li>
      </ul>
      <p class="caption">配置状态仅表示系统具备查询入口，实际结果以所选日期的排名和行情文件为准。</p>
    </details>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-if="current">
      <p v-for="entry in [current, prior].filter(Boolean)" :key="entry.date" class="caption">
        {{ entry.date }} · 排名文件 {{ status[entry.ranking] }} · 行情文件 {{ status[entry.quotes] }}
        <a v-if="source(entry)" :href="source(entry)" target="_blank" rel="noopener noreferrer">官方来源</a>
      </p>
      <div v-if="contracts.length" class="member-controls">
        <label>合约 <select v-model="symbol">
          <option v-for="item in contracts" :key="item.symbol" :value="item.symbol">{{ item.symbol }}</option>
        </select></label>
        <el-radio-group v-model="side" aria-label="多空方向">
          <el-radio-button value="long">多头会员</el-radio-button>
          <el-radio-button value="short">空头会员</el-radio-button>
        </el-radio-group>
      </div>
      <template v-if="selected">
        <AddToResearchBasket kind="会员持仓" :snapshot="positionMaterial" size="small" />
        <p class="caption">{{ symbol }} · 总持仓 {{ fmt(selected.open_interest) }} 手 · 披露多头合计 {{ fmt(selected.long_total) }} 手 · 披露空头合计 {{ fmt(selected.short_total) }} 手</p>
        <p class="caption">前 20 名占比 · 多头 {{ percentage(selected.long_concentration) }} · 空头 {{ percentage(selected.short_concentration) }}</p>
        <p v-if="prior && !previous" class="caption">对比日缺少该合约数据。</p>
        <p v-else-if="prior && !previous[side].length" class="caption">对比日该合约暂无所选方向的有效会员排名。</p>
        <p v-if="!selected[side].length" class="caption">当日该合约暂无所选方向的有效会员排名。</p>
        <div v-else class="member-table">
          <table>
            <thead><tr><th>当前排名</th><th>会员</th><th>持仓（手）</th><th>日增减（手）</th><th>对比日排名</th><th>排名变化</th><th>较对比日增减（手）</th></tr></thead>
            <tbody><tr v-for="row in rows" :key="row.member">
              <td>{{ row.rank }}</td><td>{{ row.name }}</td><td>{{ fmt(row.quantity) }}</td><td>{{ signed(row.daily_change) }}</td>
              <td>{{ row.previousRank ?? '—' }}</td>
              <td>{{ row.rankChange === null ? '—' : row.rankChange === 0 ? '持平' : (row.rankChange > 0 ? '上升 ' : '下降 ') + Math.abs(row.rankChange) }}</td>
              <td>{{ signed(row.quantityChange) }}</td>
            </tr></tbody>
          </table>
        </div>
        <p class="caption">集中度使用同日同合约的单边总持仓作分母，排名不足 20 名或分母缺失时显示「—」。郑商所、中金所按披露的会员简称对照。</p>
      </template>
      <p v-else-if="current.ranking === 'available' || current.quotes === 'available'" class="caption">官方文件已返回，未找到该品种合约。</p>
    </template>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import AddToResearchBasket from './AddToResearchBasket.vue';
import { api } from '../api';

const props = defineProps({ commodity: { type:Object, required:true }, today: { type:String, required:true } });
const exchanges = { SHFE:'上期所', INE:'上期能源', DCE:'大商所', CZCE:'郑商所', CFFEX:'中金所', GFEX:'广期所' };
const status = { available:'已读取', empty:'当日无文件或数据', invalid:'文件格式或日期无法核对',
  unavailable:'暂时无法访问', unsupported:'暂未接入', no_code:'品种字典缺少有效代码' };
const declaredExchange = computed(() => {
  const code = String(props.commodity.exchange || '').trim().toUpperCase();
  return Object.hasOwn(exchanges, code) ? code : '';
});
function precedingWeekday(day) {
  const value = new Date(day);
  do { value.setUTCDate(value.getUTCDate() - 1); } while ([0, 6].includes(value.getUTCDay()));
  return value.toISOString().slice(0, 10);
}
const exchange = ref(declaredExchange.value), date = ref(precedingWeekday(props.today));
const baseline = ref(precedingWeekday(date.value)), symbol = ref(''), side = ref('long');
const coverage = ref([]), coverageError = ref('');
async function openCoverage(event) {
  if (!event.target.open || coverage.value.length) return;
  coverageError.value = '';
  try {
    coverage.value = (await api('member-positions/sources')).sources || [];
  } catch (err) {
    coverageError.value = err.message || '无法读取接入情况';
  }
}
const current = ref(null), prior = ref(null), loading = ref(false), error = ref('');
const contracts = computed(() => current.value?.contracts || []);
const selected = computed(() => contracts.value.find(item => item.symbol === symbol.value));
const previous = computed(() => prior.value?.contracts.find(item => item.symbol === symbol.value));
const number = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 2 });
const fmt = value => Number.isFinite(value) ? number.format(value) : '—';
const signed = value => Number.isFinite(value) && value > 0 ? '+' + fmt(value) : fmt(value);
const percentage = value => Number.isFinite(value) ? fmt(value) + '%' : '—';
const source = entry => entry.sources?.find(item => item.code === entry.exchange)?.url;
const rows = computed(() => {
  const byMember = new Map((previous.value?.[side.value] || []).map(row => [row.member, row]));
  return (selected.value?.[side.value] || []).map(row => {
    const previousMember = byMember.get(row.member);
    return { ...row, previousRank: previousMember?.rank,
      rankChange: previousMember ? previousMember.rank - row.rank : null,
      quantityChange: previousMember ? row.quantity - previousMember.quantity : null };
  });
});

const positionMaterial = computed(() => {
  if (!selected.value || !rows.value.length) return null;
  const item = selected.value;
  const direction = side.value === 'long' ? '多头' : '空头';
  return {
    title: (item.symbol + ' ' + direction + '会员持仓').slice(0, 100),
    summary: [
      exchanges[current.value.exchange] + ' · ' + current.value.date + ' · ' + direction,
      '来源：交易所日排名与日行情' + (source(current.value) ? ' · ' + source(current.value) : ''),
      '总持仓 ' + fmt(item.open_interest) + ' 手 · 前 20 名占比 ' + percentage(item[side.value + '_concentration']),
      '对比日：' + (prior.value?.date || '未选或读取失败') + ' · 日增减以交易所披露为准。',
    ],
    samples: [[current.value.date, item[side.value + '_total'] ?? rows.value.reduce((sum, row) => sum + row.quantity, 0)]],
    columns: ['排名', '会员', '持仓（手）', '日增减（手）', '对比日排名', '两日持仓差（手）'],
    rows: rows.value.map(row => [
      String(row.rank), row.name.slice(0, 120), fmt(row.quantity), signed(row.daily_change),
      String(row.previousRank ?? '—'), signed(row.quantityChange),
    ]),
  };
});
let request = 0;
watch([exchange, date, baseline], () => {
  request++;
  loading.value = false;
  current.value = null;
  prior.value = null;
  error.value = '';
}, { flush:'sync' });
async function load() {
  if (!exchange.value || !date.value || loading.value) return;
  if (baseline.value && baseline.value >= date.value) {
    error.value = '对比日期须早于查询日期。';
    return;
  }
  if (baseline.value && Date.parse(date.value) - Date.parse(baseline.value) > 366 * 86_400_000) {
    error.value = '两个查询日期最多相隔 366 天。';
    return;
  }
  const id = ++request;
  const query = value => api('member-positions?' + new URLSearchParams({
    commodity_id: props.commodity.id, exchange: exchange.value, date: value,
  }));
  loading.value = true;
  current.value = null;
  prior.value = null;
  error.value = '';
  const [next, earlier] = await Promise.allSettled([query(date.value), baseline.value ? query(baseline.value) : null]);
  if (id !== request) return;
  if (next.status === 'fulfilled') {
    current.value = next.value;
    const available = next.value.contracts;
    if (!available.some(item => item.symbol === symbol.value)) {
      symbol.value = available.find(item => item.long.length || item.short.length)?.symbol || available[0]?.symbol || '';
    }
  } else error.value = next.reason?.message || '读取查询日失败';
  if (earlier.status === 'fulfilled') prior.value = earlier.value;
  else error.value = [error.value, earlier.reason?.message || '读取对比日失败'].filter(Boolean).join('；');
  loading.value = false;
}
</script>

<style scoped>
.member-positions { min-width: 0; padding: 14px; }
h2 { font-size: 1rem; margin-top: 0; }
.member-controls { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }
.member-controls label { display: inline-flex; align-items: center; gap: 5px; }
.member-table { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; }
th, td { text-align: left; padding: 6px 8px; white-space: nowrap; border-bottom: 1px solid var(--el-border-color-light); }
</style>
