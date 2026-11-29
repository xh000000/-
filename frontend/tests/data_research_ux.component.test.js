import { expect, it, vi, beforeEach } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import ElementPlus from 'element-plus';
import DataView from '../src/views/DataView.vue';
import WeeklyChartsView from '../src/views/WeeklyChartsView.vue';
import IndicatorView from '../src/views/IndicatorView.vue';
import { api } from '../src/api';

const { route, push } = vi.hoisted(() => ({ route: { query: {} }, push: vi.fn() }));
vi.mock('vue-router', () => ({ useRoute: () => route, useRouter: () => ({ push }) }));
vi.mock('../src/api', () => ({ api: vi.fn() }));
vi.mock('../src/store/session', async () => {
  const { ref } = await import('vue');
  return { user: ref({id:1}), commodities: ref([{id:1,enabled:1,name:'有色'}, {id:2,parent_id:1,enabled:1,name:'铜',code:'CU'}]), refresh: vi.fn() };
});
const sources = [{ key:'known', name:'样例数据源', enabled:1, rows:20, indicators:1 },
  { key:'empty', name:'待接入来源', enabled:1, rows:0, indicators:0 }];
const indicators = [{ source:'样例数据源', indicator:'铜现货价', unit:'元/吨', points:20, last_date:'2026-11-27', metric:'spot' },
  { source:'待接入来源', indicator:'铜库存', unit:'吨', points:10, last_date:'2026-11-27', metric:'inventory' }];
const mountView = (view) => mount(view, { global: { plugins:[ElementPlus], stubs:{IndicatorAnalysis:true, ResearchSnapshotCitation:true} } });
const button = (wrapper, label) => wrapper.findAll('button').find(item => item.text() === label);

beforeEach(() => { vi.clearAllMocks(); route.query = {}; localStorage.clear(); });

it('筛选来源并从数据录入直达对应指标目录', async () => {
  api.mockResolvedValue({ sources, configs: [], can_sync:true, can_config:true });
  const wrapper = mountView(DataView);
  try {
    await flushPromises();
    expect(wrapper.text()).toContain('待接入来源');
    await wrapper.get('input[aria-label="搜索数据源"]').setValue('样例');
    expect(wrapper.text()).not.toContain('待接入来源');
    await button(wrapper,'查指标').trigger('click');
    expect(push).toHaveBeenCalledWith({name:'indicators',query:{source:'known'}});
    await button(wrapper,'重置').trigger('click');
    expect(wrapper.text()).toContain('待接入来源');
  } finally { wrapper.unmount(); }
});

it('来源直达、品种查询和日期快捷区间可组合使用', async () => {
  route.query = { source:'known' };
  api.mockImplementation(async path => path.startsWith('data/indicators') ? { sources, indicators } : { points:[], stats:{} });
  const wrapper = mountView(IndicatorView);
  try {
    await flushPromises();
    expect(wrapper.text()).toContain('铜现货价');
    expect(wrapper.text()).not.toContain('铜库存');
    const select = wrapper.findAllComponents({name:'ElSelect'});
    select[1].vm.$emit('update:modelValue','铜');
    await flushPromises();
    expect(api).toHaveBeenCalledWith('data/indicators?commodity=%E9%93%9C');
    await button(wrapper,'近 30 天').trigger('click');
    await flushPromises();
    expect(api.mock.calls.at(-1)[0]).toContain('start=2026-10-29&end=2026-11-27');
    await button(wrapper,'重置').trigger('click');
    await flushPromises();
    expect(wrapper.text()).toContain('铜库存');
  } finally { wrapper.unmount(); }
});

it('速览使用最新值和上期变化，点击走势数据点可定位明细', async () => {
  api.mockImplementation(async path => path.startsWith('data/indicators')
    ? { sources, indicators: [{...indicators[0], last_value:102, last_change:2, last_change_pct:2, previous_date:'2026-11-26'}] }
    : { points:[{date:'2026-11-26',value:100},{date:'2026-11-27',value:102}], stats:{} });
  const wrapper = mountView(IndicatorView);
  try {
    await flushPromises();
    const overview = wrapper.get('[aria-label="指标速览"]');
    expect(overview.text()).toContain('102');
    expect(overview.text()).toContain('+2%');
    await wrapper.findAll('.trend-point')[0].trigger('click');
    expect(wrapper.text()).toContain('当前定位：2026-11-26');
    await button(wrapper,'查看全部明细').trigger('click');
    expect(wrapper.text()).not.toContain('当前定位');
  } finally { wrapper.unmount(); }
});

it('专题筛选可查看库存仓单，重置可返回全部指标', async () => {
  api.mockImplementation(async path => path.startsWith('data/indicators')
    ? { sources, indicators: [...indicators, { source:'样例数据源', indicator:'铜注册仓单量', unit:'吨', points:2 }] }
    : { points:[], stats:{} });
  const wrapper = mountView(IndicatorView);
  try {
    await flushPromises();
    const overview = wrapper.get('[aria-label="指标速览"]');
    wrapper.findComponent({name:'ElRadioGroup'}).vm.$emit('update:modelValue','inventory');
    await flushPromises();
    expect(overview.text()).toContain('铜注册仓单量');
    expect(overview.text()).not.toContain('铜现货价');
    await button(wrapper,'重置').trigger('click');
    expect(overview.text()).toContain('铜现货价');
  } finally { wrapper.unmount(); }
});

it('跨专题保留勾选，按单位分图，同日缺值留空并保留整组引用数据', async () => {
  const close = { ...indicators[0], indicator:'铜期货收盘价', metric:'close' };
  const points = {
    铜现货价: [{ date:'2026-11-26', value:100, unit:'元/吨' }, { date:'2026-11-27T10:00:00', value:102, unit:'元/吨' }],
    铜期货收盘价: [{ date:'2026-11-27', value:103, unit:'元/吨' }],
    铜库存: [{ date:'2026-11-26', value:800, unit:'吨' }, { date:'2026-11-28', value:801, unit:'吨' }],
  };
  api.mockImplementation(async path => path.startsWith('data/indicators')
    ? { sources, indicators: [...indicators, close] }
    : { points:points[new URLSearchParams(path.split('?')[1]).get('indicator')], stats:{} });
  const wrapper = mountView(IndicatorView);
  try {
    await flushPromises();
    const overview = wrapper.get('[aria-label="指标速览"]');
    for (const name of ['铜现货价', '铜期货收盘价']) {
      await overview.get(`input[aria-label="对比 ${name} · 样例数据源"]`).setValue(true);
    }
    wrapper.findComponent({name:'ElRadioGroup'}).vm.$emit('update:modelValue','inventory');
    await flushPromises();
    await overview.get('input[aria-label="对比 铜库存 · 待接入来源"]').setValue(true);
    await flushPromises();
    const panel = wrapper.get('[aria-label="多指标对比"]');
    expect(panel.findAll('figure').map(figure => figure.findAll('polyline').length)).toEqual([2, 1]);
    expect(panel.findAll('tbody tr').map(row => row.findAll('td')[2].text())).toEqual(['102', '103', '—']);
    await panel.get('#comparison-date').setValue('2026-11-26');
    expect(panel.findAll('tbody tr').map(row => row.findAll('td')[2].text())).toEqual(['100', '—', '800']);
    const snapshots = panel.findComponent({ name:'ResearchSnapshotCitation' }).props('snapshots');
    expect(snapshots.map(item => item.samples.length)).toEqual([2, 1, 1]);
    expect(snapshots[2].summary.join(' ')).toContain('待接入来源');
  } finally { wrapper.unmount(); }
});

it('保存周报图表组后重新载入，显示新增日期和历史修订，缺源时暂停引用', async () => {
  let week = 0;
  let missing = false;
  api.mockImplementation(async path => {
    if (path.startsWith('data/indicators')) {
      const copper = { ...indicators[0], last_date: week ? '2026-11-28' : '2026-11-27' };
      return { sources, indicators: missing ? [copper] : [copper, indicators[1]] };
    }
    const indicator = new URLSearchParams(path.split('?')[1]).get('indicator');
    const points = indicator === '铜现货价'
      ? [{ date:'2026-11-27', value:week ? 102 : 100, unit:'元/吨' }]
      : [{ date:'2026-11-27', value:800, unit:'吨' }];
    if (week && indicator === '铜现货价') points.push({ date:'2026-11-28', value:103, unit:'元/吨' });
    return { points, stats:{} };
  });
  const first = mountView(IndicatorView);
  try {
    await flushPromises();
    for (const label of ['铜现货价 · 样例数据源', '铜库存 · 待接入来源']) {
      await first.get(`input[aria-label="对比 ${label}"]`).setValue(true);
    }
    await flushPromises();
    const comparison = first.get('[aria-label="多指标对比"]');
    await comparison.get('input[aria-label="图表组名称"]').setValue('铜周报');
    await comparison.get('form').trigger('submit');
    expect(JSON.parse(localStorage.getItem('research.weekly-chart-groups.1'))[0].series.map(item => item.indicator))
      .toEqual(['铜现货价', '铜库存']);
  } finally { first.unmount(); }
  week = 1;
  const [saved] = JSON.parse(localStorage.getItem('research.weekly-chart-groups.1'));
  expect(push).toHaveBeenCalledWith({ name:'weeklyCharts', query:{ group:saved.id } });
  route.query = { group:saved.id };
  const second = mountView(WeeklyChartsView);
  try {
    await flushPromises();
    await button(second,'取数并预览').trigger('click');
    await flushPromises();
    const preview = second.get('[aria-label="换周更新预览"]');
    expect(preview.text()).toContain('有更新');
    expect(preview.text()).toContain('100 → 102');
    const citation = second.findComponent({ name:'ResearchSnapshotCitation' });
    expect(citation.props('snapshots')[0].summary.join(' ')).toContain('铜周报');
    expect(citation.props('snapshots')[0].summary.join(' ')).toContain('模拟／样例');
    const anomalies = second.get('[aria-label="本期异动"]');
    await anomalies.get('input[aria-label="铜现货价 上限"]').setValue('102.5');
    await anomalies.get('input[aria-label="铜现货价 变化幅度"]').setValue('0.5');
    await anomalies.get('form').trigger('submit');
    expect(anomalies.text()).toContain('突破上限 102.5');
    expect(anomalies.text()).toContain('变化幅度达到 0.5%');
    expect(anomalies.text()).toContain('2026-11-27 · 102');
    const anomalyCitation = anomalies.findComponent({ name:'ResearchSnapshotCitation' });
    expect(anomalyCitation.props('snapshots')[0].samples).toEqual([['2026-11-28',103]]);
    expect(JSON.parse(localStorage.getItem('research.weekly-chart-groups.1'))[0].rules)
      .toMatchObject({ '["样例数据源","铜现货价","元/吨"]': { max:102.5, percent:0.5 } });

    await button(second,'保存本期为下次基准').trigger('click');
    await flushPromises();
    expect(preview.text()).not.toContain('100 → 102');
    expect(anomalyCitation.props('snapshots')).toEqual([]);
    missing = true;
    await button(second,'取数并预览').trigger('click');
    await flushPromises();
    expect(second.get('[aria-label="换周更新预览"]').text()).toContain('指标已不在目录中');
    expect(second.findComponent({ name:'ResearchSnapshotCitation' }).props('snapshots')).toEqual([]);
  } finally { second.unmount(); }
});
