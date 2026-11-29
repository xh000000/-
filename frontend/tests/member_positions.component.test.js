import { expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import ElementPlus from 'element-plus';
import MemberPositions from '../src/components/MemberPositions.vue';
import { api } from '../src/api';

vi.mock('../src/api', () => ({ api: vi.fn() }));

it('按同合约和会员标识比较，其他合约或缺失侧不参与排名比较', async () => {
  const contract = (symbol, rank, quantity) => ({
    symbol, open_interest:400, long_total:quantity, long_concentration:50, short:[],
    long:[{ member:'01', name:'测试会员', rank, quantity, daily_change:-2 }],
  });
  api.mockImplementation(async path => {
    const date = new URLSearchParams(path.split('?')[1]).get('date');
    return { date, ranking:'available', quotes:'available', contracts: date === '2026-11-27'
      ? [contract('CU2612', 2, 60), contract('CU2701', 1, 40)] : [contract('CU2612', 4, 50)] };
  });
  const wrapper = mount(MemberPositions, { props:{ commodity:{id:1, exchange:'SHFE'}, today:'2026-11-28' },
    global:{ plugins:[ElementPlus] } });
  try {
    await wrapper.get('form').trigger('submit');
    await flushPromises();
    expect(wrapper.text()).toContain('50%');
    expect(wrapper.get('tbody').text()).toContain('上升 2');
    expect(wrapper.get('tbody').text()).toContain('+10');
    await wrapper.findAll('select').at(-1).setValue('CU2701');
    expect(wrapper.text()).toContain('对比日缺少该合约数据');
    expect(wrapper.get('tbody').text()).not.toContain('上升 2');
  } finally { wrapper.unmount(); }
});
