import { expect, it } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import ElementPlus from 'element-plus';
import SupplyScenario from '../src/components/SupplyScenario.vue';

it('在情景中更新库存并将基准版本和来源带入引用', async () => {
  const baseline = { period: '2026-11', kind: 'forecast', revision: 2, unit: '万吨', source: '月报底表',
    opening_stock: '10', production: '4', imports: '3', consumption: '8', exports: '1' };
  const wrapper = mount(SupplyScenario, { props: { modelValue: true, commodity: '铜', baseline },
    global: { plugins: [ElementPlus], stubs: { ResearchSnapshotCitation: true } } });
  try {
    await flushPromises();
    const imports = wrapper.findAll('.el-form-item').find(item => item.text().includes('进口调整量'));
    await imports.find('input').setValue('-2');
    const snapshot = wrapper.findComponent({name:'ResearchSnapshotCitation'}).props('snapshot');
    expect(snapshot.summary.join(' ')).toContain('预测值 · v2');
    expect(snapshot.summary.join(' ')).toContain('数据来源：月报底表');
    expect(snapshot.samples).toEqual([['2026-11-01', 6]]);
    expect(snapshot.rows.at(-1)).toEqual(['推算期末库存', '8', '−2', '6']);
    expect(baseline.imports).toBe('3');
  } finally {
    wrapper.unmount();
  }
});
