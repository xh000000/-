import { expect, it } from 'vitest';
import { calculateSupplyScenario } from '../src/utils/supplyScenario';

const baseline = { opening_stock: '10.1', production: '3.2', imports: '5.1', consumption: '8.3', exports: '0.1' };

it('将供应和消费的调整按不同符号计算，保留小数精度和基准值', () => {
  const result = calculateSupplyScenario(baseline, { imports: '-0.1', consumption: '+0.2', production: '0.000001' });
  expect(result.baseline).toBe('10');
  expect(result.projected).toBe('9.700001');
  expect(result.change).toBe('−0.299999');
  expect(baseline.imports).toBe('5.1');
});

it('拒绝变为负数的输入项，并标记情景结果的库存缺口', () => {
  expect(() => calculateSupplyScenario(baseline, { imports: '-5.2' })).toThrow('调整后不能为负数');
  expect(() => calculateSupplyScenario(baseline, { imports: '2.1234567' })).toThrow('6 位小数');
  expect(calculateSupplyScenario(baseline, { consumption: '11' })).toMatchObject({ projected: '−1', negative: true });
  expect(calculateSupplyScenario(baseline, { consumption: '' }).change).toBe('0');
});
