import { dailyValues } from './indicatorAnalysis';

export function positionKind(item) {
  const name = item.indicator || '';
  if (/仓单/.test(name)) {
    return /注销量|注册量|变化|增减|占比|比率|交割量|预报|新增/.test(name) ? '' : 'receipts';
  }
  if (/增减|变化|占比|比率|排名/.test(name)) return '';
  if (/净(?:多|空)?持仓|净多单|净空单/.test(name)) return 'net';
  if (/多头持仓|空头持仓|持买|持卖|多单|空单/.test(name)) return '';
  if (item.metric === 'open_interest' || /持仓量|总持仓/.test(name)) return 'interest';
  return '';
}

export function positionHistory(points, unit, start, end) {
  const relevant = points.filter(point => {
    const day = String(point.date || '').slice(0, 10);
    return day >= start && day <= end;
  });
  const units = new Set(relevant.filter(point => Number.isFinite(point.value)).map(point => (point.unit || '').trim()));
  if (units.size && (units.size > 1 || !units.has(unit))) throw new Error('序列单位与所选指标不一致，请先统一单位。');
  const { values, conflicts } = dailyValues(relevant);
  const samples = [...values].sort(([a], [b]) => a.localeCompare(b));
  const latest = samples.at(-1), previous = samples.at(-2);
  const delta = latest && previous ? latest[1] - previous[1] : null;
  return { samples, conflicts, latest, previous, delta };
}
