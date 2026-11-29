export const chartSeriesKey = item => JSON.stringify([item.source, item.indicator, item.unit || '']);
export const chartLookbacks = [30, 90, 365];
export const isSampleSource = source => /模拟|合成数据|样例|示例|synthetic|\bdemo\b/i.test(source);

export function weeklyChanges(previous, current, range, today) {
  const latest = current.samples.at(-1)?.[0];
  const oldLatest = previous?.samples.at(-1)?.[0];
  const historical = previous?.samples.filter(([day]) => day >= range[0] && day <= range[1]) || [];
  const revised = historical.filter(([day, value]) => current.values.has(day) && current.values.get(day) !== value);
  const missing = historical.filter(([day]) => !current.values.has(day));
  const status = [];
  if (current.error) status.push(current.error);
  if (latest && oldLatest && latest > oldLatest) status.push('有更新');
  if (latest && oldLatest && latest < oldLatest) status.push('最新日期早于基准');
  if (latest) status.push('距最近观测 ' + Math.max(0,Math.floor((Date.parse(today) - Date.parse(latest)) / 86_400_000)) + ' 个自然日（发布频率未配置）');
  if (revised.length) status.push('修订 ' + revised.length + ' 条');
  if (missing.length && !current.failed) status.push('缺少或冲突 ' + missing.length + ' 条');
  return { latest, oldLatest, revised, status: status.join(' · ') || (historical.length ? '重叠日期无变化' : '无重叠观测') };
}

export function weeklyAnomalies(item, previous, rule) {
  const cutoff = previous?.samples.at(-1)?.[0];
  if (!cutoff || !rule || item.error) return [];
  const hits = [];
  for (let index = 1; index < item.samples.length; index++) {
    const [day, value] = item.samples[index];
    if (day <= cutoff) continue;
    const [priorDay, priorValue] = item.samples[index - 1];
    const percent = priorValue === 0 ? null : (value - priorValue) / Math.abs(priorValue) * 100;
    const reasons = [];
    if (Number.isFinite(rule.min) && priorValue >= rule.min && value < rule.min) reasons.push('跌破下限 ' + rule.min);
    if (Number.isFinite(rule.max) && priorValue <= rule.max && value > rule.max) reasons.push('突破上限 ' + rule.max);
    if (Number.isFinite(percent) && Number.isFinite(rule.percent) && Math.abs(percent) >= rule.percent) {
      reasons.push('变化幅度达到 ' + rule.percent + '%');
    }
    if (reasons.length) hits.push({ day, value, priorDay, priorValue, percent, reasons });
  }
  return hits.reverse();
}
