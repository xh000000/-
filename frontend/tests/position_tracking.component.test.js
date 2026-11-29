import { expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import ElementPlus from 'element-plus';
import PositionTracking from '../src/components/PositionTracking.vue';
import { api } from '../src/api';

vi.mock('../src/api', () => ({ api: vi.fn() }));

it('展示最近观测与变化，保留样本来源供研报引用，并标记净持仓缺口', async () => {
  api.mockResolvedValue({ points: [{ date: '2026-11-26', value: 100, unit: '吨' },
    { date: '2026-11-28', value: 125, unit: '吨' }] });
  const wrapper = mount(PositionTracking, {
    props: { commodity: { name: '铜' }, today: '2026-11-28',
      indicators: [{ source: '交易所样例', indicator: '铜仓单库存', unit: '吨' }] },
    global: { plugins: [ElementPlus], stubs: { ResearchSnapshotCitation: true } },
  });
  try {
    await flushPromises();
    expect(wrapper.text()).toContain('最新：2026-11-28 · 125 吨');
    expect(wrapper.text()).toContain('较上一条观测（2026-11-26）变化 +25 吨');
    expect(wrapper.text()).toMatch(/净持仓\s*暂无数据/);
    const citation = wrapper.findComponent({ name: 'ResearchSnapshotCitation' }).props('snapshot');
    expect(citation.summary[0]).toBe('数据来源：交易所样例 / 铜仓单库存');
    expect(citation.samples).toEqual([['2026-11-26',100],['2026-11-28',125]]);
  } finally {
    wrapper.unmount();
  }
});
