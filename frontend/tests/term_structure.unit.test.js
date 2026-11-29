import { expect, it } from 'vitest';
import { contractSeries, curveOn, maturityOn } from '../src/utils/termStructure';

it('只识别同品种的明确分合约报价，排除主连、跨期价差和非价格指标', () => {
  const indicators = ['CU2612收盘价', 'CU2701结算价', 'CU2612成交量', '铜主连收盘价',
    'CU2612-CU2701价差收盘价', 'ZN2701收盘价', 'CU2713收盘价'].map(indicator => ({
    indicator, source: '模拟', unit: '元/吨',
  }));
  expect(contractSeries(indicators, 'CU').map(row => [row.contract, row.metric])).toEqual([
    ['CU2612', 'close'], ['CU2701', 'settle'],
  ]);
});

it('交易日确定跨年交割月份，并排除已过去和不合理远月', () => {
  expect(maturityOn('2612', '2026-11-28')).toBe('2026-12');
  expect(maturityOn('2701', '2026-11-28')).toBe('2027-01');
  expect(maturityOn('001', '2029-11-28')).toBe('2030-01');
  expect(maturityOn('2610', '2026-11-28')).toBeNull();
  expect(maturityOn('3012', '2026-11-28')).toBeNull();
});

it('使用同一交易日的报价并按交割月份排序，缺值与冲突不向前填充', () => {
  const quote = (delivery, points) => ({
    contract: { delivery, contract: 'CU' + delivery },
    points: points.map(([date, value]) => ({ date, value, unit: '元/吨' })),
  });
  const result = curveOn([
    quote('2701', [['2026-11-28T15:00:00', 12]]),
    quote('2612', [['2026-11-28', 10]]),
    quote('2702', [['2026-11-27', 14]]),
    quote('2703', [['2026-11-28', 15], ['2026-11-28T15:00:00', 16]]),
  ], '2026-11-28');
  expect(result.rows.map(row => [row.month, row.price])).toEqual([['2026-12', 10], ['2027-01', 12]]);
  expect(result.missing).toEqual(['CU2702','CU2703']);
});
