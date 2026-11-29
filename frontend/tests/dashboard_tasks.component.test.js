import { expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import ElementPlus from 'element-plus';
import DashboardView from '../src/views/DashboardView.vue';
import { api } from '../src/api';
import { reports, user, refresh } from '../src/store/session';

const { push } = vi.hoisted(() => ({ push:vi.fn() }));
vi.mock('vue-router', () => ({ useRouter:() => ({push}) }));
vi.mock('../src/api', () => ({ api:vi.fn() }));
vi.mock('../src/store/session', async () => {
  const { ref } = await import('vue');
  return { refresh:vi.fn().mockResolvedValue(undefined), reports:ref([]), user:ref({id:1,role:'researcher',menus:['研报中心','数据中心']}) };
});

const mountDashboard = () => mount(DashboardView, { global:{plugins:[ElementPlus],stubs:{
  ReportTable:true, NewReportDialog:true, ReportActionDialog:true,
  RouterLink:{template:'<a><slot /></a>'},
}} });

it('只显示本账号可处理的研报，展示看板待取数与本人观点提醒', async () => {
  reports.value = [
    {id:1,title:'我的退回稿',status:'已退回',can_edit:true},
    {id:2,title:'当前轮到我的稿件',status:'研究复核',allowed_actions:['通过']},
    {id:3,title:'同事审批稿',status:'研究复核',allowed_actions:[]},
  ];
  api.mockImplementation(async path => path === 'weekly-boards' ? {items:[{id:'b1',name:'铜周报',last_run_at:new Date().toISOString()}]}
    : path === 'weekly-boards/runs' ? {items:[{id:7,board_id:'b1',name:'铜周报',executed_at:new Date().toISOString(),series:[{indicator:'铜库存',hits:[],error:'读取失败'}]}]}
    : path.startsWith('viewpoints?') ? {items:[{id:4,commodity:'铜',direction:'看多',status:'在途',expire_date:'2020-01-01'}]}
    : path.startsWith('viewpoints/candidates') ? {items:[{status:'待确认',can_confirm:true},{status:'待确认',can_confirm:false}]}
    : {items:[]});
  const wrapper = mountDashboard();
  try {
    await flushPromises();
    const tasks = wrapper.get('[aria-label="需要处理"]');
    expect(tasks.text()).toContain('我的退回稿');
    expect(tasks.text()).toContain('当前轮到我的稿件');
    expect(tasks.text()).not.toContain('同事审批稿');
    await tasks.findAll('button').find(button => button.text().includes('当前轮到我的稿件')).trigger('click');
    expect(push).toHaveBeenCalledWith({name:'editor',params:{id:2},query:{mode:'view'}});
    expect(tasks.text()).toContain('1 条读取失败');
    expect(tasks.text()).toContain('已到期');
    expect(tasks.text()).toContain('可确认的候选观点');
    await tasks.findAll('button').find(button => button.text().includes('铜周报')).trigger('click');
    expect(push).toHaveBeenLastCalledWith({name:'weeklyCharts',query:{group:'b1',run:'7'}});
    await tasks.findAll('button').find(button => button.text().includes('铜 · 看多')).trigger('click');
    expect(push).toHaveBeenLastCalledWith({name:'viewpoints',query:{tab:'records',point:'4'}});
    expect(api).toHaveBeenCalledWith('viewpoints?mine=1&read_only=1');
  } finally { wrapper.unmount(); }
});

it('审核账号没有数据中心权限时跳过看板接口', async () => {
  vi.clearAllMocks();
  user.value = {id:2,role:'reviewer',menus:['审核中心']};
  const wrapper = mountDashboard();
  try {
    await flushPromises();
    expect(api).not.toHaveBeenCalled();
    expect(wrapper.get('[aria-label="筛选待办"]').text()).not.toContain('看板');
  } finally { wrapper.unmount(); }
});

it('失败的计数显示未知，审批计数可直接筛选', async () => {
  user.value = {id:1,role:'researcher',menus:['研报中心','数据中心']};
  reports.value = [{id:1,title:'待审批稿',status:'研究复核',allowed_actions:['通过']},{id:2,title:'草稿',status:'草稿',can_edit:true}];
  api.mockImplementation(async path => {
    if (path === 'weekly-boards/runs' || path.startsWith('viewpoints?')) throw new Error('offline');
    return {items:[]};
  });
  const wrapper = mountDashboard();
  try {
    await flushPromises();
    const metrics = wrapper.get('[aria-label="重点待办"]').findAll('button');
    expect(metrics[0].text()).toContain('1');
    expect(metrics[1].text()).toContain('读取失败');
    expect(metrics[1].attributes('disabled')).toBeDefined();
    expect(metrics[2].text()).toContain('读取失败');
    await metrics[0].trigger('click');
    expect(wrapper.get('[aria-label="需要处理"]').text()).toContain('待审批稿');
    expect(wrapper.get('[aria-label="需要处理"]').text()).not.toContain('草稿');
  } finally { wrapper.unmount(); }
});

it('同一对象只出现一次，关注展示真实回执且按账号隔离', async () => {
  user.value = {id:1,role:'researcher',menus:['数据中心']};
  reports.value = [{id:2,title:'唯一草稿',status:'草稿',can_edit:true}];
  localStorage.setItem('dashboard.pins.v1.1',JSON.stringify(['b1','b2']));
  api.mockImplementation(async path => path === 'weekly-boards' ? {items:[
    {id:'b1',name:'异常看板',last_run_at:'2020-01-01'},
    {id:'b2',name:'正常看板',last_run_at:new Date().toISOString()},
  ]} : {items:[
    {id:2,board_id:'b2',name:'正常看板',series:[{indicator:'库存',source:'交易所',unit:'吨',count:1,hits:[],samples:[['2026-11-27',123]]}]},
    {id:1,board_id:'b1',name:'异常看板',series:[{indicator:'库存',hits:[],error:'失败'}]},
  ]});
  const wrapper = mountDashboard();
  try {
    await flushPromises();
    expect(wrapper.text().split('唯一草稿').length-1).toBe(1);
    expect(wrapper.text().split('异常看板').length-1).toBe(1);
    const pins = wrapper.get('[aria-label="我的关注"]');
    expect(pins.get('.observation-main').text()).toContain('123吨');
    expect(pins.get('.observation-meta').text()).toContain('交易所2026-11-27');
    expect(wrapper.get('[aria-label="需要处理"]').text()).toContain('本周尚未取数 · 1 条读取失败');
    user.value = {id:9,role:'researcher',menus:['数据中心']};
    await flushPromises();
    expect(pins.text()).not.toContain('123 吨');
  } finally { wrapper.unmount(); localStorage.clear(); }
});


it('草稿归入继续研究，筛选状态可以一键恢复全部', async () => {
  user.value = {id:1,role:'researcher',menus:['研报中心']};
  reports.value = [
    {id:1,title:'继续写的草稿',status:'草稿',can_edit:true},
    {id:2,title:'待审批文稿',status:'研究复核',allowed_actions:['通过']},
    {id:3,title:'被退回的文稿',status:'已退回',can_edit:true},
  ];
  api.mockResolvedValue({items:[]});
  const wrapper = mountDashboard();
  try {
    await flushPromises();
    expect(wrapper.get('[aria-label="需要处理"]').text()).not.toContain('继续写的草稿');
    const resume = wrapper.get('[aria-label="继续研究"]');
    expect(resume.text()).toContain('继续写的草稿');
    await resume.get('button').trigger('click');
    expect(push).toHaveBeenLastCalledWith({name:'editor',params:{id:1}});
    await wrapper.get('[aria-label="重点待办"] button').trigger('click');
    expect(wrapper.get('.filter-summary').text()).toContain('正在查看：待审批');
    expect(wrapper.get('[aria-label="需要处理"]').text()).not.toContain('被退回的文稿');
    await wrapper.get('.filter-summary button').trigger('click');
    expect(wrapper.find('.filter-summary').exists()).toBe(false);
    expect(wrapper.get('[aria-label="需要处理"]').text()).toContain('被退回的文稿');
  } finally { wrapper.unmount(); }
});

it('关注指标取最新日期与最新回执，并限制首页展示数量', async () => {
  user.value = {id:1,role:'researcher',menus:['数据中心']};
  reports.value = [];
  localStorage.setItem('dashboard.pins.v1.1',JSON.stringify(['b1']));
  const series = Array.from({length:4},(_,i) => ({indicator:'指标'+i,source:'官方',unit:'吨',count:2,hits:[],samples:[['2026-11-28',1234],['2026-11-27',100]]}));
  api.mockImplementation(async path => path === 'weekly-boards' ? {items:[{id:'b1',name:'最新看板',last_run_at:new Date().toISOString()}]} : {items:[
    {id:1,board_id:'b1',series:[{indicator:'旧指标',hits:[],error:'旧错误'}]},
    {id:2,board_id:'b1',series},
  ]});
  const wrapper = mountDashboard();
  try {
    await flushPromises();
    const pins = wrapper.get('[aria-label="我的关注"]');
    expect(pins.findAll('.observation')).toHaveLength(3);
    expect(pins.get('.observation-main').text()).toContain('1,234吨');
    expect(pins.get('.observation-meta').text()).toContain('2026-11-28');
    expect(pins.text()).toContain('另有 1 项指标');
    expect(wrapper.text()).not.toContain('旧错误');
  } finally { wrapper.unmount(); localStorage.clear(); }
});


it('搜索与分类组合筛选，清除条件恢复列表，密度设置按账号保存', async () => {
  user.value = {id:1,role:'researcher',menus:['研报中心']};
  reports.value = [
    {id:1,title:'铜研究',status:'研究复核',allowed_actions:['通过']},
    {id:2,title:'原油研究',status:'研究复核',allowed_actions:['通过']},
  ];
  api.mockResolvedValue({items:[]});
  const wrapper = mountDashboard();
  try {
    await flushPromises();
    const search = wrapper.get('input[aria-label="搜索待办"]');
    await search.setValue(' 铜 ');
    expect(wrapper.get('[aria-label="需要处理"]').text()).toContain('铜研究');
    expect(wrapper.get('[aria-label="需要处理"]').text()).not.toContain('原油研究');
    await search.setValue('不存在');
    expect(wrapper.get('.empty-state').text()).toContain('没有匹配的待办');
    await wrapper.get('.filter-summary button').trigger('click');
    expect(wrapper.get('[aria-label="需要处理"]').text()).toContain('原油研究');
    await wrapper.get('.density-toggle').trigger('click');
    expect(wrapper.get('.dashboard-flow').classes()).toContain('density-compact');
    expect(localStorage.getItem('dashboard.density.v1.1')).toBe('compact');
    user.value = {id:9,role:'researcher',menus:['研报中心']};
    await flushPromises();
    expect(wrapper.get('.dashboard-flow').classes()).not.toContain('density-compact');
  } finally { wrapper.unmount(); localStorage.clear(); }
});

it('手动刷新重新读取研报，失败时审批计数为未知并提示旧状态', async () => {
  user.value = {id:1,role:'researcher',menus:['研报中心']};
  reports.value = [{id:1,title:'审批稿',status:'研究复核',allowed_actions:['通过']}];
  api.mockResolvedValue({items:[]});
  refresh.mockRejectedValueOnce(new Error('offline'));
  const wrapper = mountDashboard();
  try {
    await flushPromises();
    await wrapper.findAll('button').find(item => item.text().includes('刷新待办')).trigger('click');
    await flushPromises();
    expect(refresh).toHaveBeenCalled();
    expect(wrapper.get('[role="status"].inline-status').text()).toContain('研报状态刷新失败');
    expect(wrapper.get('[aria-label="重点待办"] button').text()).toContain('读取失败');
    expect(wrapper.get('.desk-status').text()).toContain('部分失败');
    await wrapper.findAll('button').find(item => item.text().includes('刷新待办')).trigger('click');
    await flushPromises();
    expect(wrapper.find('[role="status"].inline-status').exists()).toBe(false);
    expect(wrapper.get('[aria-label="重点待办"] button').text()).toContain('1');
  } finally { wrapper.unmount(); }
});
