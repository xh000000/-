import { dailyValues } from './indicatorAnalysis';

export function contractSeries(indicators, commodityCode) {
  const codes = new Set(String(commodityCode || '').toUpperCase().split(/[/,，、\s]+/).filter(Boolean));
  return indicators.flatMap(item => {
    const name = item.indicator || '';
    if (/主连|连续|指数|加权|价差|基差|比价|期权/.test(name)) return [];
    const metric = item.metric === 'settle' || /结算价/.test(name) ? 'settle'
      : item.metric === 'close' || /收盘价/.test(name) ? 'close' : '';
    if (!metric || !item.unit?.trim()) return [];
    const matches = [...name.toUpperCase().matchAll(/(?<![A-Z0-9])([A-Z]+)(\d{3,4})(?![A-Z0-9])/g)]
      .filter(match => codes.has(match[1]) && /^(0[1-9]|1[0-2])$/.test(match[2].slice(-2)));
    if (matches.length !== 1) return [];
    const [, prefix, delivery] = matches[0];
    return [{ ...item, metric, unit: item.unit.trim(), prefix, delivery, contract: prefix + delivery }];
  });
}

export function maturityOn(delivery, tradeDay) {
  const year = Number(tradeDay.slice(0, 4));
  const prefix = Number(delivery.slice(0, -2));
  const cycle = delivery.length === 3 ? 10 : 100;
  const month = Number(delivery.slice(-2));
  const base = year - year % cycle + prefix;
  const date = year * 12 + Number(tradeDay.slice(5, 7));
  // Only use contracts delivering in the trade month or in the following three years.
  const match = [base - cycle, base, base + cycle].find(y => {
    const distance = y * 12 + month - date;
    return distance >= 0 && distance <= 36;
  });
  return match === undefined ? null : String(match) + '-' + delivery.slice(-2);
}

export function curveOn(quotes, tradeDay) {
  const rows = [];
  const missing = [];
  for (const { contract, points } of quotes) {
    const month = maturityOn(contract.delivery, tradeDay);
    if (!month) continue;
    try {
      const values = dailyValues(points.filter(point => String(point.date || '').slice(0, 10) === tradeDay)).values;
      const price = values.get(tradeDay);
      if (Number.isFinite(price)) rows.push({ contract, month, price });
      else missing.push(contract.contract);
    } catch {
      missing.push(contract.contract);
    }
  }
  return { rows: rows.sort((a, b) => a.month.localeCompare(b.month)), missing };
}
