const mean = values => values.reduce((total, value) => total + value / values.length, 0);

export function dailyValues(points) {
  const values = new Map();
  const conflicts = new Set();
  const units = new Set();
  for (const point of points) {
    const day = String(point.date || '').slice(0, 10);
    const parsed = new Date(day + 'T00:00:00Z');
    if (!/^\d{4}-\d{2}-\d{2}$/.test(day) || !Number.isFinite(parsed.getTime()) ||
        parsed.toISOString().slice(0, 10) !== day || !Number.isFinite(point.value)) continue;
    units.add(String(point.unit || '').trim());
    if (values.has(day) && values.get(day) !== point.value) conflicts.add(day);
    values.set(day, point.value);
  }
  for (const day of conflicts) values.delete(day);
  if (units.size > 1) throw new Error('该序列包含不同单位，请缩小日期范围或统一单位后再分析。');
  return { values, conflicts: conflicts.size };
}

export function compareIndicators(xPoints, yPoints) {
  const x = dailyValues(xPoints);
  const y = dailyValues(yPoints);
  const pairs = [...x.values].filter(([day]) => y.values.has(day))
    .map(([day, value]) => ({ day, x: value, y: y.values.get(day) }))
    .sort((a, b) => a.day.localeCompare(b.day));
  const result = { pairs, xDays: x.values.size, yDays: y.values.size, conflicts: x.conflicts + y.conflicts };
  if (pairs.length < 3) return { ...result, reason: '至少需要 3 个共同交易或观测日期。' };
  const avgX = mean(pairs.map(it => it.x));
  const avgY = mean(pairs.map(it => it.y));
  let xx = 0, yy = 0, xy = 0;
  for (const { x: xValue, y: yValue } of pairs) {
    const dx = xValue - avgX, dy = yValue - avgY;
    xx += dx * dx;
    yy += dy * dy;
    xy += dx * dy;
  }
  if (!xx || !yy) return { ...result, reason: '至少一条序列在共同日期内没有波动，无法计算相关系数。' };
  if (![xx, yy, xy].every(Number.isFinite)) return { ...result, reason: '样本数值范围过大，无法稳定计算。' };
  const r = Math.max(-1, Math.min(1, xy / Math.sqrt(xx) / Math.sqrt(yy)));
  const slope = xy / xx;
  const intercept = avgY - slope * avgX;
  if (![r, slope, intercept].every(Number.isFinite)) return { ...result, reason: '样本数值范围过大，无法稳定计算。' };
  return { ...result, r, slope, intercept, r2: r * r };
}

export function monthlySeasonality(points) {
  const { values, conflicts } = dailyValues(points);
  const buckets = new Map();
  for (const [day, value] of values) {
    const key = day.slice(0, 7);
    if (!buckets.has(key)) buckets.set(key, []);
    buckets.get(key).push(value);
  }
  const years = [...new Set([...buckets.keys()].map(key => key.slice(0, 4)))].sort();
  const months = Array.from({ length: 12 }, (_, index) => {
    const month = String(index + 1).padStart(2, '0');
    const cells = Object.fromEntries(years.map(year => {
      const observations = buckets.get(year + '-' + month);
      return [year, observations ? { average: mean(observations), count: observations.length } : null];
    }));
    const averages = Object.values(cells).filter(Boolean).map(item => item.average);
    return { month, cells, yearCount: averages.length, average: averages.length ? mean(averages) : null };
  });
  return { years, months, conflicts };
}

export function compareSpread(xPoints, yPoints, mode) {
  const x = dailyValues(xPoints), y = dailyValues(yPoints);
  const pairs = [];
  let zeroCount = 0;
  for (const [day, value] of x.values) {
    if (!y.values.has(day)) continue;
    const other = y.values.get(day);
    if (mode === 'ratio' && other === 0) { zeroCount++; continue; }
    const derived = mode === 'ratio' ? value / other : value - other;
    if (!Number.isFinite(derived)) continue;
    pairs.push({ day, x: value, y: other, value: derived });
  }
  pairs.sort((a, b) => a.day.localeCompare(b.day));
  const latest = pairs.at(-1);
  const percentile = latest ? 100 * pairs.filter(row => row.value <= latest.value).length / pairs.length : null;
  return { pairs, latest, percentile, zeroCount, conflicts: x.conflicts + y.conflicts };
}
