import { expect, it, vi } from 'vitest';
import { flushPromises, mount, DOMWrapper } from '@vue/test-utils';
import ElementPlus from 'element-plus';
import AddToResearchBasket from '../src/components/AddToResearchBasket.vue';
import ResearchSnapshotCitation from '../src/components/ResearchSnapshotCitation.vue';
import { reports } from '../src/store/session';
import ResearchBasket from '../src/components/ResearchBasket.vue';

vi.mock('../src/store/session', async () => {
  const { ref } = await import('vue');
  return { user:ref({id:12}), reports:ref([]) };
});
vi.mock('vue-router', () => ({ useRouter: () => ({}) }));

it('跨页面打开同一素材篮，重复添加去重，可选部分素材插入', async () => {
  const analysis = { title:'铜库存', summary:['来源：库存'], samples:[['2026-11-18',10]] };
  const text = { title:'交割提示', summary:['官方来源'], text:'2026-11-18 · 官方来源' };
  const options = { global:{ plugins:[ElementPlus], stubs:{ ResearchSnapshotCitation:true } } };
  const add = async (kind, snapshot) => {
    const wrapper = mount(AddToResearchBasket, { ...options, props:{kind, snapshot} });
    await wrapper.get('button').trigger('click');
    await wrapper.get('button').trigger('click');
    wrapper.unmount();
  };
  await add('周报图表', analysis);
  await add('交易所事件', text);
  const basket = mount(ResearchBasket, options);
  try {
    await basket.get('button').trigger('click');
    await flushPromises();
    const citation = basket.findComponent({ name:'ResearchSnapshotCitation' });
    expect(citation.props('materials')).toEqual([
      {type:'analysis', title:analysis.title, analysis}, {type:'text', title:text.title, text:text.text},
    ]);
    const body = new DOMWrapper(document.body);
    await body.findAll('.basket-list button').find(button => button.text() === '预览明细').trigger('click');
    expect(body.text()).toContain('查看快照样本（1 条）');
    await body.get('button[aria-label="上移 交割提示"]').trigger('click');
    expect(citation.props('materials').map(item => item.title)).toEqual([text.title, analysis.title]);
    expect(JSON.parse(sessionStorage.getItem('research.basket.12')).map(item => item.snapshot.title)).toEqual([text.title, analysis.title]);
    await body.findAll('.basket-list input[type="checkbox"]')[1].setValue(false);
    expect(citation.props('materials')).toEqual([{type:'text', title:text.title, text:text.text}]);
    expect(JSON.parse(sessionStorage.getItem('research.basket.12'))).toHaveLength(2);
  } finally { basket.unmount(); sessionStorage.clear(); }
});

it('按整篇研报剩余容量拦截超量插入，减少素材后允许继续', async () => {
  const block = { type:'text' };
  reports.value = [{ id:1, author:12, title:'铜周报', status:'草稿', document:{ sections:[
    { id:'s1', title:'行情', blocks:Array(100).fill(block) },
    { id:'s2', title:'基本面', blocks:Array(49).fill(block) },
  ] } }];
  const materials = [
    { type:'text', title:'材料 A', text:'来源 A' }, { type:'text', title:'材料 B', text:'来源 B' },
  ];
  const wrapper = mount(ResearchSnapshotCitation, { props:{ materials, preferredReportId:1, preferredSectionId:'s1' },
    global:{ plugins:[ElementPlus] } });
  try {
    await wrapper.get('button').trigger('click');
    await flushPromises();
    const body = new DOMWrapper(document.body);
    const submit = () => body.findAll('button').find(button => button.text() === '插入并打开编辑器');
    expect(body.text()).toContain('整篇研报剩余 1 个组件位置，本次插入 2 个');
    expect(submit().attributes('disabled')).toBeDefined();
    await wrapper.setProps({ materials:materials.slice(0, 1) });
    expect(submit().attributes('disabled')).toBeUndefined();
  } finally { wrapper.unmount(); reports.value = []; }
});
