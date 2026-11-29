export const SUPPLY_FIELDS = [
  ['opening_stock', '期初库存', 1n],
  ['production', '产量', 1n],
  ['imports', '进口', 1n],
  ['consumption', '消费', -1n],
  ['exports', '出口', -1n],
];
const SCALE = 1000000n;

function parseQuantity(raw, label, delta = false) {
  const text = String(raw ?? '').trim();
  if (delta && !text) return 0n;
  const match = /^([+-]?)(\d{1,12})(?:\.(\d{1,6}))?$/.exec(text);
  if (!match || (!delta && match[1])) throw new Error(label + '须为有效数量，最多 12 位整数和 6 位小数。');
  const [, sign, whole, fraction = ''] = match;
  return (sign === '-' ? -1n : 1n) * (BigInt(whole) * SCALE + BigInt(fraction.padEnd(6, '0')));
}

function format(value, signed = false) {
  const positive = value < 0n ? -value : value;
  const fractional = String(positive % SCALE).padStart(6, '0').replace(/0+$/, '');
  return (value < 0n ? '−' : signed && value > 0n ? '+' : '') +
    String(positive / SCALE) + (fractional ? '.' + fractional : '');
}

export function calculateSupplyScenario(baseline, adjustments) {
  let opening = 0n, closing = 0n;
  const rows = SUPPLY_FIELDS.map(([key, label, sign]) => {
    const base = parseQuantity(baseline[key], label);
    const change = parseQuantity(adjustments[key], label + '调整量', true);
    const next = base + change;
    if (next < 0n) throw new Error(label + '调整后不能为负数。');
    opening += base * sign;
    closing += next * sign;
    return { label, baseline: format(base), change: format(change, true), projected: format(next) };
  });
  return {
    rows, baseline: format(opening), projected: format(closing), change: format(closing - opening, true),
    negative: closing < 0n, sampleValue: Number(closing) / Number(SCALE),
  };
}
