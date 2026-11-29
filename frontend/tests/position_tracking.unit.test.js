import { expect, it } from 'vitest';
import { positionHistory, positionKind } from '../src/utils/positionTracking';

it('区分总持仓、净持仓和仓单存量，排除排名和增减指标', () => {
  expect(['铜期货持仓量','铜前20席位净持仓','铜注册仓单量','铜仓单增减','铜多头持仓量','仓单注销量','持仓排名']
    .map(indicator => positionKind({ indicator }))).toEqual(['interest','net','receipts','','','','']);
});

it('按区间和有效观测计算变化，冲突日期和区间外数据不参与', () => {
  const point = (date, value, unit = '手') => ({ date, value, unit });
  const result = positionHistory([
    point('2026-11-21', 0), point('2026-11-23', 10), point('2026-11-23T12:00:00', 11),
    point('2026-11-28T15:00:00', -5), point('2026-11-29', 20),
  ], '手', '2026-11-20', '2026-11-28');
  expect(result.samples).toEqual([['2026-11-21', 0], ['2026-11-28', -5]]);
  expect(result.delta).toBe(-5);
  expect(result.conflicts).toBe(1);
  expect(() => positionHistory([point('2026-11-21', 3, '吨')], '手', '2026-11-20', '2026-11-28')).toThrow('单位');
});
