import { expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import ElementPlus from 'element-plus';
import ResearchCalendarView from '../src/views/ResearchCalendarView.vue';
import { api } from '../src/api';

vi.mock('vue-router', () => ({ useRoute: () => ({ query: {} }), useRouter: () => ({ push: vi.fn() }) }));
vi.mock('../src/api', () => ({ api: vi.fn() }));
vi.mock('../src/store/session', () => ({
  user: { value: { id: 1, role: 'reviewer' } }, reports: { value: [] },
  commodities: { value: [{ id: 10, name: '有色', enabled: 1 },
    { id: 11, name: '铜', parent_id: 10, enabled: 1, exchange: 'SHFE' }] },
}));

it('只在查询时应用四项筛选；重置恢复当前月份和全部事件', async () => {
  api.mockResolvedValue({ items: [
    { id: 1, title: '交割示例', category: '交割' },
    { id: 2, title: '调研示例', category: '调研活动' },
  ] });
  const wrapper = mount(ResearchCalendarView, { global: { plugins: [ElementPlus] } });
  const button = name => wrapper.findAll('button').find(item => item.text() === name);
  try {
    await flushPromises();
    const original = api.mock.calls[0][0];
    const selects = wrapper.findAllComponents({ name: 'ElSelect' });
    selects[0].vm.$emit('update:modelValue', 'SHFE');
    selects[1].vm.$emit('update:modelValue', 11);
    selects[2].vm.$emit('update:modelValue', '交割');
    await button('上月').trigger('click');
    await flushPromises();
    expect(api).toHaveBeenCalledTimes(1);
    expect(wrapper.text()).toContain('调研示例');
    await button('查询').trigger('click');
    await flushPromises();
    expect(api).toHaveBeenCalledTimes(2);
    expect(api.mock.calls.at(-1)[0]).toContain('commodity_id=11&exchange=SHFE');
    expect(api.mock.calls.at(-1)[0]).not.toContain(original.split('&')[0]);
    expect(wrapper.text()).not.toContain('调研示例');
    await button('重置').trigger('click');
    await flushPromises();
    expect(api.mock.calls.at(-1)[0]).toBe(original);
    expect(wrapper.text()).toContain('调研示例');
    expect(selects.map(item => item.props('modelValue'))).toEqual(['', null, '']);
  } finally {
    wrapper.unmount();
  }
});
