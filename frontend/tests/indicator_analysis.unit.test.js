import { describe, expect, it } from 'vitest';
import { compareIndicators, compareSpread, dailyValues, monthlySeasonality } from '../src/utils/indicatorAnalysis';

const point = (date, value, unit = '元') => ({ date, value, unit });

describe('指标分析', () => {
  it('仅用共同日期计算 Pearson 和线性拟合，保留零值和负相关', () => {
    const x = [point('2026-01-01', 0), point('2026-01-02', 2), point('2026-01-03', 4), point('2026-01-04', 900)];
    const y = [point('2026-01-01', 10), point('2026-01-02', 6), point('2026-01-03', 2), point('2026-01-06', 1)];
    const result = compareIndicators(x, y);
    expect(result.pairs).toHaveLength(3);
    expect(result.r).toBeCloseTo(-1);
    expect(result.slope).toBeCloseTo(-2);
    expect(result.intercept).toBeCloseTo(10);
    expect(result.r2).toBeCloseTo(1);
  });

  it('拒绝混合单位，排除冲突日期和无效日期', () => {
    expect(() => dailyValues([point('2026-01-01', 1), point('2026-01-02', 1, '吨')])).toThrow('不同单位');
    const result = dailyValues([point('2026-02-30', 2), point('2026-02-01', 0),
      point('2026-02-01', 0), point('2026-02-02', 5), point('2026-02-02', 9), point('2026-02-03', null)]);
    expect([...result.values]).toEqual([['2026-02-01', 0]]);
    expect(result.conflicts).toBe(1);
  });

  it('样本不足和常数序列返回说明', () => {
    expect(compareIndicators([], []).reason).toContain('至少需要 3 个');
    const constant = [1, 2, 3].map(day => point('2026-01-0' + day, 1));
    expect(compareIndicators(constant, constant).reason).toContain('没有波动');
  });

  it('季节性先按年内自然月聚合，再按年等权计算同期均值', () => {
    const result = monthlySeasonality([point('2024-01-01', 10), point('2024-01-02', 20),
      point('2025-01-01', 35), point('2025-02-01', 0)]);
    expect(result.years).toEqual(['2024', '2025']);
    expect(result.months[0]).toMatchObject({ month: '01', yearCount: 2, average: 25,
      cells: { 2024: { average: 15, count: 2 }, 2025: { average: 35, count: 1 } } });
    expect(result.months[1]).toMatchObject({ average: 0, cells: { 2024: null } });
    expect(result.months[2].average).toBeNull();
  });
});

it('按共同日期计算价差和基差，比价排除零分母，分位计入并列样本', () => {
  const x = [point('2026-01-01', 9), point('2026-01-02', 2), point('2026-01-03', 6), point('2026-01-06', 8)];
  const y = [point('2026-01-01', 3), point('2026-01-02', 0), point('2026-01-03', 4)];
  const spread = compareSpread(x, y, 'difference');
  expect(spread.pairs.map(row => row.value)).toEqual([6, 2, 2]);
  expect(compareSpread(x, y, 'basis')).toEqual(spread);
  expect(spread.percentile).toBeCloseTo(200 / 3);
  const ratio = compareSpread(x, y, 'ratio');
  expect(ratio.pairs.map(row => row.value)).toEqual([3, 1.5]);
  expect(ratio.zeroCount).toBe(1);
  expect(ratio.percentile).toBe(50);
});
