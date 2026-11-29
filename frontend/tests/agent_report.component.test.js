import {afterEach,beforeEach,it,expect,vi} from 'vitest';
import {mount,flushPromises} from '@vue/test-utils';
import AgentChatView from '../src/views/AgentChatView.vue';
import {api} from '../src/api';
import {user} from '../src/store/session';
const {push}=vi.hoisted(()=>({push:vi.fn()}));
vi.mock('vue-router',()=>({useRouter:()=>({push})}));
vi.mock('../src/store/session',async()=>{const {ref}=await import('vue');return {user:ref({id:21,name:'研究员',role:'researcher'})};});
vi.mock('../src/api',()=>({api:vi.fn(),del:vi.fn()}));
let w;
const mountPage=async()=>{w=mount(AgentChatView,{global:{stubs:{PageContainer:{template:'<div><header><slot name="actions" /></header><slot /></div>'},AgentActionCard:true,RouterLink:true,NewReportDialog:{props:['modelValue','aiMode'],emits:['created'],template:'<div class="create-dialog" :data-open="modelValue" />'},'el-button':{emits:['click'],template:'<button @click="$emit(\'click\')"><slot/></button>'},'el-tag':{template:'<span><slot/></span>'},'el-alert':true,'el-input':true,'el-icon':true,'el-drawer':{template:'<aside><slot/></aside>'}}}});await flushPromises();};
beforeEach(()=>{vi.clearAllMocks();user.value={id:21,name:'研究员',role:'researcher'};api.mockImplementation(async path=>path==='report-ai/recent-jobs'?{jobs:[{id:'j1',report_id:7,title:'铜日报',status:'已完成',editable:true,result:{completed:2,total:2}}]}:path==='agent/status'?{configured:true}:path==='agent/threads' ? {id:'t1',threads:[]}:{threads:[]});});
afterEach(()=>{w?.unmount();vi.unstubAllGlobals();});
it('问答侧栏移除重复生成入口，仍能打开候选任务',async()=>{
 await mountPage();
 expect(w.text()).toContain('候选待确认');
 expect(w.text()).not.toContain('AI 生成研报');
 expect(w.text()).toContain('新建草稿');
 await w.findAll('button').find(b=>b.text()==='查看候选').trigger('click');
 expect(push).toHaveBeenCalledWith({name:'editor',params:{id:7},query:{ai:'1'}});
 expect(api.mock.calls.some(([p])=>p==='agent/pipeline/run')).toBe(false);
});
it('审批角色不显示生成入口或请求生成任务',async()=>{
 user.value.role='reviewer';await mountPage();expect(w.text()).not.toContain('AI 生成研报');expect(api).not.toHaveBeenCalledWith('report-ai/recent-jobs');
});

it('新建跳转统一遵守手工、AI 和多人分工选项',async()=>{
 const {createdReportRoute}=await import('../src/utils/reportCreation');
 expect(createdReportRoute(3,{writingMode:'manual',collaboration:'shared'}).query).toEqual({});
 expect(createdReportRoute(3,{writingMode:'ai',collaboration:'shared'}).query).toEqual({ai:'setup'});
 expect(createdReportRoute(3,{writingMode:'ai',collaboration:'shared',assignmentsReady:true}).query).toEqual({ai:'1'});
 expect(createdReportRoute(3,{writingMode:'ai',collaboration:'personal'}).query).toEqual({ai:'1'});
});

it('按 SSE 工具结果显示待确认操作，聊天本身不写入草稿',async()=>{
 const proposal={action:'create_draft',parameters:{title:'铜周报'},status:'awaiting_confirmation'};
 const events=[{type:'start',thread_id:'t1'},{type:'tool_start',name:'prepare_system_action',args:{}},
  {type:'tool_end',name:'prepare_system_action',output:JSON.stringify(proposal)},
  {type:'tool_end',name:'generate_report_with_skill',output:JSON.stringify({id:'job-7',report_id:7})},{type:'done'}];
 const sse=events.map(event=>'data: '+JSON.stringify(event)+'\n\n').join('');
 vi.stubGlobal('fetch',vi.fn().mockResolvedValue(new Response(sse)));
 await mountPage();
 await w.findAll('button').find(button=>button.text().includes('帮我新建一篇铜周报草稿')).trigger('click');
 expect(fetch).not.toHaveBeenCalled();
 await w.findAll('button').find(button=>button.text()==='发送').trigger('click');
 await flushPromises();
 const card=w.findComponent({name:'AgentActionCard'});
 expect(card.props('proposal')).toMatchObject(proposal);
 expect(card.props('disabled')).toBe(false);
 expect(api.mock.calls.some(([path])=>path==='reports')).toBe(false);
 expect(JSON.parse(sessionStorage.getItem('agent.action-records.21.t1')).map(record=>record.status)).toEqual(['pending','queued']);
 card.vm.$emit('receipt',{status:'saved',message:'草稿已创建',route:{name:'editor',params:{id:5}}});
 await flushPromises();
 expect(JSON.parse(sessionStorage.getItem('agent.action-records.21.t1'))[0].status).toBe('saved');
});

it('重新打开历史对话时可查看同一标签页的操作回执',async()=>{
 sessionStorage.setItem('agent.action-records.21.history1',JSON.stringify([
  {id:'operation1',action:'sync_source',status:'saved',message:'已同步 14 条记录'},
  {id:'operation2',action:'report_transition',status:'running'},
 ]));
 api.mockImplementation(async path=>path==='agent/status'?{configured:true}
   :path==='agent/threads'?{threads:[{id:'history1',title:'历史对话示例'}]}
   :path==='agent/threads/history1/messages'?{messages:[{role:'assistant',content:'可以帮你同步'}]}:{jobs:[]});
 await mountPage();
 await w.get('.agent-thread-open').trigger('click');
 await flushPromises();
 await w.findAll('button').find(button=>button.text()==='操作记录（2）').trigger('click');
 expect(w.get('[aria-label="操作记录"]').text()).toContain('已同步 14 条记录');
 expect(w.get('[aria-label="操作记录"]').text()).toContain('结果待核对');
 expect(w.get('[aria-label="操作记录"]').text()).not.toContain('正在执行');
});
