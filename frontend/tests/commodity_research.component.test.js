import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import ElementPlus from 'element-plus';
import CommodityResearchView from '../src/views/CommodityResearchView.vue';
import { api } from '../src/api';

const { navigation } = vi.hoisted(() => ({ navigation: {} }));
vi.mock('vue-router', async () => {
  const { reactive } = await import('vue');
  const route = reactive({ query: {} });
  navigation.route = route;
  return { useRoute: () => route, useRouter: () => ({ replace: ({ query }) => { route.query = query; } }) };
});
vi.mock('../src/api', () => ({ api: vi.fn() }));
vi.mock('../src/store/session', async () => {
  const { ref } = await import('vue');
  return {
    user: ref({id:1}),
    commodities: ref([
      { id: 10, name: '有色金属', enabled: 1 },
      { id: 1, name: '铜', code: 'CU', parent_id: 10, enabled: 1 },
      { id: 2, name: '锌', code: 'ZN', parent_id: 10, enabled: 1 },
      { id: 3, name: '停用品种', parent_id: 10, enabled: 0 },
    ]),
    reports: ref([
      { id: 1, status: '已发布', title: '铜发布定稿', commodity: '铜', published_at: '2026-11-18' },
      { id: 2, status: '草稿', title: '铜草稿', commodity: '铜' },
      { id: 3, status: '已发布', title: '锌发布定稿', commodity: '锌' },
    ]),
  };
});

let wrapper;
beforeEach(() => { navigation.route.query = {}; vi.clearAllMocks(); });
function mountWorkspace() {
  wrapper = mount(CommodityResearchView, { global: { plugins: [ElementPlus],
    stubs: { RouterLink: { template: '<a><slot /></a>' }, IndicatorAnalysis: true, SupplyBalance: true, PlantMaintenance: true } } });
}
afterEach(() => wrapper?.unmount());

it('显示铜的同日基差、可见发布定稿和在途观点，缺失库存有明确提示', async () => {
  api.mockImplementation(async path => {
    if (path.startsWith('data/indicators?')) return { indicators: [
      { source: '测试', indicator: '铜现货价', unit: '元/吨', metric: 'spot', last_value: 10, last_date: '2026-11-18' },
      { source: '测试', indicator: '铜期货收盘价', unit: '元/吨', metric: 'close', last_value: 7, last_date: '2026-11-18' },
    ] };
    if (path.startsWith('viewpoints?')) return { items: [{ id: 1, status:'在途', direction: '看多', basis: '测试观点', expire_date: '2026-11-18' }] };
    const indicator = new URLSearchParams(path.split('?')[1]).get('indicator');
    return { points: [{ date: '2026-11-18', value: indicator.includes('现货') ? 10 : 7, unit: '元/吨' }] };
  });
  mountWorkspace();
  await flushPromises();
  expect(wrapper.find('section[aria-label="品种分析"]').text()).toContain('3 元/吨');
  expect(wrapper.text()).toContain('未找到入库的铜库存指标');
  await wrapper.get('#research-tab-outcomes').trigger('click');
  await flushPromises();
  expect(wrapper.text()).toContain('铜发布定稿');
  expect(wrapper.text()).toContain('测试观点');
  expect(wrapper.text()).not.toContain('铜草稿');
  expect(wrapper.text()).not.toContain('锌发布定稿');
  expect(api).toHaveBeenCalledWith('viewpoints?commodity=%E9%93%9C&include_history=1');
});

it('切换到锌后，两类请求和定稿一起切换，并忽略迟到的铜响应', async () => {
  let releaseCopper;
  api.mockImplementation(path => {
    const name = new URLSearchParams(path.split('?')[1]).get('commodity');
    if (name === '铜' && path.startsWith('data/indicators')) {
      return new Promise(resolve => { releaseCopper = resolve; });
    }
    if (path.startsWith('data/indicators')) return Promise.resolve({ indicators: [] });
    return Promise.resolve({ items: [{ id: 4, status:'在途', basis: name + '观点', direction: '看空' }] });
  });
  mountWorkspace();
  await flushPromises();
  wrapper.findComponent({ name: 'ElSelect' }).vm.$emit('change', 2);
  await flushPromises();
  expect(navigation.route.query.commodity).toBe('2');
  await wrapper.get('#research-tab-outcomes').trigger('click');
  await flushPromises();
  expect(wrapper.text()).toContain('锌发布定稿');
  expect(wrapper.text()).toContain('锌观点');
  expect(wrapper.text()).not.toContain('铜发布定稿');
  expect(api).toHaveBeenCalledWith('data/indicators?commodity=%E9%94%8C');
  expect(api).toHaveBeenCalledWith('viewpoints?commodity=%E9%94%8C&include_history=1');
  releaseCopper({ indicators: [{ source: '迟到', indicator: '铜库存', unit: '吨', metric: 'inventory', last_value: 80 }] });
  await flushPromises();
  expect(wrapper.text()).not.toContain('迟到');
  expect(wrapper.text()).not.toContain('铜观点');
});

it('载入模板后使用原指标和基差区间重算，并对缺失指标保留可选项', async () => {
  api.mockImplementation(async path => {
    if (path.startsWith('data/indicators?')) return { indicators: [
      { source: '测试', indicator: '铜现货价', unit: '元/吨', metric: 'spot', last_value: 10 },
      { source: '测试', indicator: '铜期货收盘价', unit: '元/吨', metric: 'close', last_value: 7 },
    ] };
    if (path.startsWith('viewpoints?')) return { items: [] };
    const label = new URLSearchParams(path.split('?')[1]).get('indicator');
    return { points: [{ date: '2026-11-18', value: label.includes('现货') ? 10 : 7, unit: '元/吨' }] };
  });
  mountWorkspace();
  await flushPromises();
  wrapper.findComponent({ name: 'ResearchTemplates' }).vm.$emit('apply', {
    basis_days: 30, spot: { source: '测试', indicator: '铜现货价', unit: '元/吨' },
    futures: { source: '测试', indicator: '铜期货收盘价', unit: '元/吨' },
  });
  await flushPromises();
  expect(wrapper.text()).toContain('近 30 天分位');
  expect(wrapper.findComponent({ name: 'ResearchTemplates' }).props('settings')).toMatchObject({
    basis_days: 30, spot: { source: '测试', indicator: '铜现货价' },
  });
  const ranges = api.mock.calls.filter(([path]) => path.startsWith('data/series?')).map(([path]) => new URLSearchParams(path.split('?')[1]));
  const last = ranges.at(-1);
  expect((Date.parse(last.get('end')) - Date.parse(last.get('start'))) / 86400000).toBe(29);
  wrapper.findComponent({ name: 'ResearchTemplates' }).vm.$emit('apply', {
    basis_days: 90, spot: { source: '旧来源', indicator: '已改名指标', unit: '元/吨' },
  });
  await flushPromises();
  expect(wrapper.findComponent({ name: 'ResearchTemplates' }).props('settings').spot).toBeNull();
  expect(wrapper.findComponent({ name: 'ResearchTemplates' }).props('settings').basis_days).toBe(90);
  expect(wrapper.text()).toContain('请选择指标');

});

it('研究脉络汇总历史观点和检修，去重跨月记录，只显示当前品种的官方日历', async () => {
  const day = new Date().toISOString().slice(0, 10);
  api.mockImplementation(async path => {
    if (path.startsWith('data/indicators?')) return { indicators:[] };
    if (path.startsWith('viewpoints?')) return { items:[
      { id:6, status:'已结算', direction:'看多', basis:'已结算的铜观点', created_at:day, report_id:1 },
    ] };
    if (path.startsWith('plant-maintenance?')) return { items:[
      { id:7, start_date:day, restart_date:day, facility:'铜厂', kind:'confirmed', source:'检修公告' },
    ] };
    if (path.startsWith('research-calendar?')) return { items:[
      { id:8, commodity_id:1, official:true, title:'铜官方交割事件', event_date:day, source_url:'https://example.com/official' },
      { id:9, commodity_id:1, official:false, title:'手工事件', event_date:day },
      { id:10, commodity_id:null, official:true, title:'全市场事件', event_date:day },
    ] };
    return {};
  });
  mountWorkspace();
  await flushPromises();
  await wrapper.get('#research-tab-outcomes').trigger('click');
  await flushPromises();
  const timeline = wrapper.get('[aria-label="研究脉络"]');
  expect(timeline.text()).toContain('已结算的铜观点');
  expect(timeline.findAll('li').filter(item => item.text().includes('铜厂'))).toHaveLength(2);
  expect(timeline.text()).not.toContain('手工事件');
  expect(timeline.text()).not.toContain('全市场事件');
  expect(timeline.get('a[href="https://example.com/official"]').text()).toBe('铜官方交割事件');
  timeline.findComponent({name:'ElRadioGroup'}).vm.$emit('update:modelValue', 'calendar');
  await flushPromises();
  expect(timeline.findAll('li')).toHaveLength(1);
});


it('首页不加载所有模块，首次打开按需加载，页签切换保留模块实例', async () => {
  api.mockImplementation(async path => path.startsWith('data/indicators?') ? {indicators:[]} : {items:[]});
  mountWorkspace();
  await flushPromises();
  expect(wrapper.get('#research-tab-overview').attributes('aria-selected')).toBe('true');
  expect(wrapper.find('[aria-label="跨品种市场概览"]').exists()).toBe(false);
  expect(wrapper.findComponent({name:'SupplyBalance'}).exists()).toBe(false);
  expect(api.mock.calls.some(([path]) => path.startsWith('research-calendar?'))).toBe(false);
  await wrapper.get('#research-tab-market').trigger('click');
  await flushPromises();
  const market = wrapper.findComponent({name:'MarketOverview'});
  expect(market.exists()).toBe(true);
  const original = market.vm.$.uid;
  market.findAllComponents({name:'ElSelect'})[1].vm.$emit('update:modelValue','inventory');
  await wrapper.get('#research-tab-overview').trigger('click');
  expect(wrapper.get('#research-tab-overview').attributes('aria-selected')).toBe('true');
  expect(wrapper.get('#research-panel-market').attributes('style')).toContain('display: none');
  await wrapper.get('#research-tab-market').trigger('click');
  expect(wrapper.findComponent({name:'MarketOverview'}).vm.$.uid).toBe(original);
  expect(wrapper.findComponent({name:'MarketOverview'}).findAllComponents({name:'ElSelect'})[1].props('modelValue')).toBe('inventory');
  await wrapper.get('#research-tab-supply').trigger('click');
  expect(wrapper.findComponent({name:'SupplyBalance'}).exists()).toBe(true);
});

it('切换品种清除旧模块与选择，并支持键盘切换研究页签', async () => {
  api.mockResolvedValue({indicators:[],items:[]});
  mountWorkspace();
  await flushPromises();
  await wrapper.get('#research-tab-overview').trigger('keydown',{key:'End'});
  expect(wrapper.get('#research-tab-market').attributes('aria-selected')).toBe('true');
  expect(wrapper.find('[aria-label="跨品种市场概览"]').exists()).toBe(true);
  wrapper.findComponent({name:'ElSelect'}).vm.$emit('change',2);
  await flushPromises();
  expect(wrapper.get('#research-tab-overview').attributes('aria-selected')).toBe('true');
  expect(wrapper.find('[aria-label="跨品种市场概览"]').exists()).toBe(false);
  expect(wrapper.get('.commodity-identity').text()).toContain('锌');
  expect(wrapper.text()).toContain('未找到入库的锌现货指标');
});
