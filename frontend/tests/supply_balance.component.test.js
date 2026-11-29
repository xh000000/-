import { expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import ElementPlus from 'element-plus';
import SupplyBalance from '../src/components/SupplyBalance.vue';
import { api } from '../src/api';

vi.mock('../src/api', () => ({ api: vi.fn() }));
vi.mock('../src/store/session', () => ({ user: { value: { role: 'researcher' } } }));

it('区分实际和预测月份，引用时保留单位、来源、期末库存和差额', async () => {
  const actual = { id: 1, kind: 'actual', period: '2026-11', unit: '万吨', opening_stock: '10', production: '2',
    imports: '1', consumption: '4', exports: '2', closing_stock: '6', expected_closing: '7', difference: '-1',
    source: '实际来源', notes: '样本说明', can_edit: true };
  api.mockResolvedValue({items: [actual, { ...actual, id: 2, kind: 'forecast', source: '预测来源' }]});
  const wrapper = mount(SupplyBalance, { props: { commodity: { id: 1, name: '铜' }, today: '2026-11-28' },
    global: { plugins: [ElementPlus], stubs: { ResearchSnapshotCitation: true } } });
  try {
    await flushPromises();
    expect(wrapper.text()).toContain('实际来源');
    expect(wrapper.text()).not.toContain('预测来源');
    wrapper.findComponent({ name: 'ElTable' }).vm.$emit('selection-change', [actual]);
    await flushPromises();
    const snapshot = wrapper.findComponent({ name: 'ResearchSnapshotCitation' }).props('snapshot');
    expect(snapshot.title).toContain('实际值');
    expect(snapshot.summary.join(' ')).toContain('实际来源');
    expect(snapshot.samples).toEqual([['2026-11-01', 7]]);
    expect(snapshot.rows[0]).toEqual(['2026-11','万吨','10','2','1','4','2','6','7','-1']);
    wrapper.findComponent({ name: 'ElRadioGroup' }).vm.$emit('update:modelValue', 'forecast');
    await flushPromises();
    expect(wrapper.text()).toContain('预测来源');
    expect(wrapper.findComponent({ name: 'ResearchSnapshotCitation' }).props('snapshot')).toBeNull();
  } finally {
    wrapper.unmount();
  }
});
