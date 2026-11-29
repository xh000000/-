import { expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import ElementPlus from 'element-plus';
import TermStructure from '../src/components/TermStructure.vue';
import { api } from '../src/api';

vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }));
vi.mock('../src/api', () => ({ api: vi.fn() }));
vi.mock('../src/store/session', () => ({ reports: { value: [] }, user: { value: { id: 1 } } }));

it('显示同口径合约曲线，输出近远月并传给历史分析', async () => {
  const indicators = ['CU2612', 'CU2701', 'CU2702'].map(code => ({
    source: '测试', indicator: code + '收盘价', unit: '元/吨', last_date: '2026-11-28',
  }));
  api.mockImplementation(async path => {
    const query = new URLSearchParams(path.split('?')[1]);
    const indicator = query.get('indicator');
    return { points: [{ date: indicator.includes('2702') ? '2026-11-29' : '2026-11-28',
      value: indicator.includes('2701') ? 120 : 100, unit: '元/吨' }] };
  });
  const wrapper = mount(TermStructure, { props: { indicators, commodity: { name: '铜', code: 'CU' }, today: '2026-11-28' },
    global: { plugins: [ElementPlus] } });
  try {
    await flushPromises();
    expect(wrapper.text()).toContain('近月 − 远月：-20 元/吨');
    expect(wrapper.text()).toContain('缺少或报价冲突：CU2702');
    expect(wrapper.find('svg[role="img"]').exists()).toBe(true);
    await wrapper.findAll('button').find(button => button.text() === '查看跨期价差历史').trigger('click');
    expect(wrapper.emitted('history')[0][0]).toMatchObject({
      near: { contract: 'CU2612' }, far: { contract: 'CU2701' },
    });
  } finally {
    wrapper.unmount();
  }
});
