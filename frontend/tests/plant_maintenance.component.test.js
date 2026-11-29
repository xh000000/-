import { expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import ElementPlus from 'element-plus';
import PlantMaintenance from '../src/components/PlantMaintenance.vue';
import { api } from '../src/api';

vi.mock('../src/api', () => ({ api: vi.fn() }));
vi.mock('../src/store/session', () => ({ user: { value: { role: 'researcher' } } }));

it('分别展示计划和确认小计，引用时保留所选记录来源和估算假设', async () => {
  const planned = { id: 1, kind: 'planned', facility: '冶炼 A', capacity: '365', start_date: '2026-11-29',
    restart_date: '2026-12-03', month_days: 2, normal_rate: '80', cut_rate: '50', impact: '0.800000',
    source: '样例公告', revision: 1 };
  api.mockResolvedValue({ items: [planned, {...planned, id: 2, kind: 'confirmed', facility: '确认装置'}],
    totals: { planned: '0.800000', confirmed: '0.800000' } });
  const wrapper = mount(PlantMaintenance, { props: { commodity: { id: 1, name: '铜' }, today: '2026-11-28' },
    global: { plugins: [ElementPlus], stubs: { ResearchSnapshotCitation: true } } });
  try {
    await flushPromises();
    expect(wrapper.text()).toContain('计划 0.8 万吨，已确认 0.8 万吨');
    expect(wrapper.text()).not.toContain('确认装置');
    wrapper.findComponent({name:'ElTable'}).vm.$emit('selection-change', [planned]);
    await flushPromises();
    const snapshot = wrapper.findComponent({name:'ResearchSnapshotCitation'}).props('snapshot');
    expect(snapshot.summary.join(' ')).toContain('含检修首日，不含复产日');
    expect(snapshot.summary.join(' ')).toContain('样例公告');
    expect(snapshot.samples).toEqual([['2026-11-01', 0.8]]);
  } finally {
    wrapper.unmount();
  }
});
