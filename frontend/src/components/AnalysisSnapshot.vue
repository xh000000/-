<template>
  <div class="analysis-snapshot">
    <p v-for="(line, i) in analysis.summary" :key="i">{{ line }}</p>
    <svg v-if="plot?.points?.length" viewBox="0 0 540 218" role="img" :aria-label="analysis.title">
      <path d="M40 12 V192 H520" fill="none" stroke="#9ca3af" />
      <text x="2" y="17" font-size="10">{{ display(plot.high) }}</text>
      <text x="2" y="191" font-size="10">{{ display(plot.low) }}</text>
      <line v-if="plot.line" x1="40" x2="520" :y1="plot.line[0]" :y2="plot.line[1]" stroke="#dc692e" stroke-width="2" />
      <polyline v-if="plot.timeline && plot.points.length > 1" :points="plot.points.map(row => row.join(',')).join(' ')" fill="none" stroke="#409eff" stroke-width="2" />
      <circle v-for="([x,y], i) in dots" :key="i" :cx="x" :cy="y" r="2.5" fill="#409eff" opacity=".65" />
    </svg>
    <div v-if="analysis.columns?.length" class="table-scroll">
      <table><thead><tr><th v-for="(label, i) in analysis.columns" :key="i">{{ label }}</th></tr></thead>
        <tbody><tr v-for="(row, i) in analysis.rows" :key="i"><td v-for="(cell, j) in row" :key="j">{{ cell }}</td></tr></tbody>
      </table>
    </div>
    <details v-if="analysis.samples?.length">
      <summary>查看快照样本（{{ analysis.samples.length }} 条）</summary>
      <div class="table-scroll sample-scroll">
        <table><thead><tr><th v-for="label in sampleLabels" :key="label">{{ label }}</th></tr></thead>
          <tbody><tr v-for="row in analysis.samples" :key="row[0]"><td v-for="(value, i) in row" :key="i">{{ value }}</td></tr></tbody>
        </table>
      </div>
    </details>
  </div>
</template>

<script setup>
import { computed } from 'vue';
const props = defineProps({ analysis: { type: Object, required: true } });
const plot = computed(() => props.analysis.plot);
const dots = computed(() => plot.value.timeline && plot.value.points.length > 1 ? [] : plot.value.points);
const sampleLabels = computed(() => {
  const width = props.analysis.samples?.[0]?.length || 0;
  return width === 2 ? ['日期', '观测值'] : ['日期', 'X', 'Y', '结果'].slice(0, width);
});
const display = number => Number(number.toPrecision(4));
</script>

<style scoped>
.analysis-snapshot { font-size: 13px; line-height: 1.5; overflow-wrap: anywhere; }
p { margin: 4px 0; }
svg { display: block; width: 100%; max-height: 250px; }
.table-scroll { overflow: auto; margin: 8px 0; }
.sample-scroll { max-height: 210px; }
table { border-collapse: collapse; width: 100%; }
td, th { padding: 4px 7px; border: 1px solid var(--el-border-color); text-align: left; }
summary { cursor: pointer; }
</style>
