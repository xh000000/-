import { expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import ElementPlus from 'element-plus';
import AgentActionCard from '../src/components/AgentActionCard.vue';
import { api } from '../src/api';

vi.mock('vue-router', () => ({ useRouter: () => ({resolve: () => ({href:'/reports/8'})}) }));
vi.mock('../src/api', () => ({ api:vi.fn() }));
vi.mock('../src/store/session', async () => {
  const { ref } = await import('vue');
  return { reports:ref([{id:8,title:'铜周报'}]), user:ref({id:1}) };
});
const mountAction = (action, parameters) => mount(AgentActionCard, {
  props:{proposal:{action,parameters}},
  global:{plugins:[ElementPlus], stubs:{RouterLink:true, NewReportDialog:true, ResearchBasket:true}},
});
const click = (wrapper, label) => wrapper.findAll('button').find(button => button.text() === label).trigger('click');

it('同步先展示启用配置，确认后只运行选中的配置', async () => {
  api.mockReset().mockImplementation(async path => path === 'data/sources' ? {can_sync:true,configs:[
    {id:8,enabled:1,source_name:'同花顺',name:'日线',scope:{days:30}},
    {id:9,enabled:0,source_name:'同花顺',name:'已停用'},
  ]} : {ok:true,message:'同步完成'});
  const wrapper = mountAction('sync_source', {source:'同花顺'});
  try {
    expect(api).not.toHaveBeenCalled();
    await click(wrapper,'查看同步配置');
    await flushPromises();
    expect(api.mock.calls).toEqual([['data/sources']]);
    expect(wrapper.text()).toContain('近 30 天');
    await click(wrapper,'确认立即同步');
    await flushPromises();
    expect(api).toHaveBeenLastCalledWith('data/configs/run',{id:8});
    expect(wrapper.text()).toContain('同步完成');
  } finally { wrapper.unmount(); }
});

it('提取要确认，AI 返回排队状态和入口', async () => {
  api.mockReset().mockResolvedValue({task_id:'t1'});
  const wrapper = mountAction('extract_viewpoints', {start_date:'2026-11-01',end_date:'2026-11-28',method:'ai'});
  try {
    expect(api).not.toHaveBeenCalled();
    await wrapper.get('form').trigger('submit');
    await flushPromises();
    expect(api).toHaveBeenCalledWith('viewpoints/extract',{start_date:'2026-11-01',end_date:'2026-11-28',method:'ai'});
    expect(wrapper.text()).toContain('已排队');
    expect(wrapper.text()).not.toContain('已完成');
  } finally { wrapper.unmount(); }
});

it('新建使用预填的现有创建表单，素材篮使用同一份并预选研报', async () => {
  api.mockReset();
  const draft = mountAction('create_draft', {title:'铜周报',commodity:'铜',category:'周报'});
  const basket = mountAction('insert_basket', {title:'铜周报',section_id:'s1'});
  try {
    const dialog = draft.findComponent({name:'NewReportDialog'});
    expect(dialog.props('modelValue')).toBe(false);
    await click(draft,'核对并创建草稿');
    expect(dialog.props('modelValue')).toBe(true);
    expect(dialog.props('prefill').commodity).toBe('铜');
    expect(basket.findComponent({name:'ResearchBasket'}).props()).toMatchObject({preferredReportId:8,preferredSectionId:'s1'});
    expect(api).not.toHaveBeenCalled();
  } finally { draft.unmount(); basket.unmount(); }
});

it('审批确认绑定已核对的版本，发生冲突时须重新核对', async () => {
  const report = {id:8,title:'铜周报',version:3,status:'研究复核',workflow_state:'{}',allowed_actions:['通过']};
  api.mockReset().mockImplementation(async path => {
    if (path === 'state') return {reports:[report]};
    throw Object.assign(new Error('研报版本已变化'),{status:409});
  });
  const wrapper = mountAction('report_transition', {report_id:8,transition:'通过'});
  try {
    expect(api).not.toHaveBeenCalled();
    await click(wrapper,'核对研报状态');
    await flushPromises();
    expect(wrapper.text()).toContain('v3');
    expect(wrapper.findAll('button').find(button => button.text() === '确认通过').attributes('disabled')).toBeDefined();
    await wrapper.get('input[type=checkbox]').setValue(true);
    await click(wrapper,'确认通过');
    await flushPromises();
    expect(api).toHaveBeenLastCalledWith('transition',{id:8,action:'通过',note:'',
      expected_version:3,expected_status:'研究复核',expected_workflow:'{}'});
    expect(wrapper.text()).toContain('研报版本已变化');
    expect(wrapper.text()).toContain('核对研报状态');
  } finally { wrapper.unmount(); }
});

it('当前账号没有发布动作时，对话确认卡不发起写请求', async () => {
  api.mockReset().mockResolvedValue({reports:[{id:8,title:'铜周报',allowed_actions:['通过']}]});
  const wrapper = mountAction('report_transition', {report_id:8,transition:'发布'});
  try {
    await click(wrapper,'核对研报状态');
    await flushPromises();
    expect(wrapper.text()).toContain('当前账号或流程节点不允许发布');
    expect(api.mock.calls).toEqual([['state']]);
  } finally { wrapper.unmount(); }
});

it('接口回执丢失时记录为结果待核对', async () => {
  api.mockReset().mockRejectedValue(new TypeError('network disconnected'));
  const wrapper = mountAction('extract_viewpoints', {start_date:'2026-11-01',end_date:'2026-11-28'});
  try {
    await wrapper.get('form').trigger('submit');
    await flushPromises();
    expect(wrapper.emitted('receipt').map(([receipt])=>receipt.status)).toEqual(['running','unknown']);
  } finally { wrapper.unmount(); }
});
