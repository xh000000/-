import {beforeEach,afterEach,describe,it,expect,vi} from 'vitest';
import {mount,flushPromises} from '@vue/test-utils';
import {nextTick} from 'vue';
import ElementPlus from 'element-plus';
import {MENU,filterMenu,menuId} from '../src/utils/menu';
import MenuManagementView from '../src/views/MenuManagementView.vue';
import router from '../src/router';
import {api} from '../src/api';
import {session,refresh} from '../src/store/session';
vi.mock('../src/api',()=>({api:vi.fn()}));
vi.mock('../src/store/session',()=>({session:{ready:true,data:{menu_visibility:{}}},boot:vi.fn(),refresh:vi.fn().mockResolvedValue(undefined)}));
vi.spyOn(window,'scrollTo').mockImplementation(()=>{});
const admin={role:'admin',menus:['*']};
function paths(items){return items.flatMap(group=>[group.path,...(group.children||[]).map(child=>child.path)]).filter(Boolean);}
describe('菜单显示与权限',()=>{
 it('菜单管理仅管理员可见，即使普通用户有通配符也不能看到',()=>{
  expect(paths(filterMenu(MENU,admin))).toContain('/system/menus');
  const normal=filterMenu(MENU,{role:'researcher',menus:['*']});
  expect(normal.some(group=>group.label==='系统设置')).toBe(false);
  for(const path of ['/system/users','/system/menus','/system/models','/system/settings','/system/roles','/system/departments','/config/flows']) {
    expect(paths(normal)).not.toContain(path);
    expect(router.resolve(path).meta.admin).toBe(true);
  }
 });
 it('普通用户直接访问系统设置页面会返回工作台',async()=>{
  session.data={user:{id:2,role:'researcher',menus:['*']}};
  for(const path of ['/system/users','/system/menus','/system/models','/system/settings','/system/roles','/system/departments','/config/flows']) {
    await router.push(path);
    expect(router.currentRoute.value.name).toBe('dashboard');
  }
 });
 it('隐藏分组会隐藏所有子菜单，恢复后保留子菜单自身设置',()=>{
  const visibility={'group:数据源':false,'/data':false};
  expect(paths(filterMenu(MENU,admin,visibility))).not.toContain('/data/indicators');
  delete visibility['group:数据源'];
  expect(paths(filterMenu(MENU,admin,visibility))).toContain('/data/indicators');
  expect(paths(filterMenu(MENU,admin,visibility))).not.toContain('/data');
 });
 it('子菜单全部隐藏后不保留空分组',()=>{
  expect(filterMenu(MENU,admin,{'/data':false,'/data/indicators':false}).some(group=>group.label==='数据中心')).toBe(false);
 });
 it('显示开关不会赋予账号角色中没有的菜单权限',()=>{
  expect(paths(filterMenu(MENU,{role:'researcher',menus:['研报中心']},{'/data':true}))).not.toContain('/data');
  expect(paths(filterMenu(MENU,{role:'researcher',menus:['研报中心']}))).toContain('/reports');
 });
 it('资料库只提供一个入口，仍由各分区权限和隐藏设置决定',()=>{
  const member={role:'researcher',menus:['文档管理库']};
  expect(paths(filterMenu(MENU,member))).toContain('/library');
  expect(paths(filterMenu(MENU,member))).not.toContain('/library/docs');
  expect(paths(filterMenu(MENU,member,{'/library/docs':false}))).not.toContain('/library');
  expect(paths(filterMenu(MENU,{role:'researcher',menus:['研报中心']}))).not.toContain('/library');
 });
 it('旧资料链接保留分区并进入统一页签', async()=>{
  session.data={user:{id:1,role:'admin'}};
  await router.push('/library/docs?from=report');
  expect(router.currentRoute.value.path).toBe('/library');
  expect(router.currentRoute.value.query).toEqual({from:'report',area:'docs'});
 });
 it('管理员的恢复入口始终保留，所有菜单标识互不重复',()=>{
  expect(paths(filterMenu(MENU,admin,{'group:系统设置':false,'/system/menus':false}))).toContain('/system/menus');
  const ids=MENU.flatMap(g=>[menuId(g),...(g.children||[]).map(c=>menuId(c,g))]);expect(new Set(ids).size).toBe(ids.length);
 });
});
function menuResult(revision, visibility = {}) {
 let id = 0;
 function entry(item, parent) {
  const key = menuId(item, parent);
  return { id:++id, key, label:item.label, path:item.path, admin_only:item.admin,
    protected:['group:系统设置','/system/menus'].includes(key), visible:visibility[key] !== false,
    children:item.children?.map(child => entry(child, item)) };
 }
 return {revision, visibility, menus:MENU.map(item => entry(item))};
}
let wrapper;
async function ready(){await nextTick();await flushPromises();}
function button(label){return wrapper.findAll('button').find(button=>button.text()===label);}
function row(label){return wrapper.findAll('tr').find(row=>row.find('.cell').exists()&&row.find('.cell').text().replace('仅管理员','').trim()===label);}
beforeEach(()=>{vi.clearAllMocks();session.data={menu_visibility:{}};api.mockResolvedValue(menuResult(0));});
afterEach(()=>{wrapper?.unmount();wrapper=null;document.body.innerHTML='';});
async function mountView(){wrapper=mount(MenuManagementView,{attachTo:document.body,global:{plugins:[ElementPlus]}});await ready();}
describe('菜单管理界面',()=>{
 it('加载配置；修改显示开关后保存并更新导航',async()=>{
  await mountView();expect(button('保存设置').attributes('disabled')).toBeDefined();
  await row('数据中心').find('.el-switch').trigger('click');await ready();
  expect(button('保存设置').attributes('disabled')).toBeUndefined();
  api.mockResolvedValueOnce(menuResult(1, {'group:数据源':false}));
  await button('保存设置').trigger('click');await ready();
  const [, payload] = api.mock.calls.at(-1);
  const dataGroup = menuResult(0).menus.find(item => item.key === 'group:数据源');
  expect(payload.revision).toBe(0);
  expect(payload.menus).toContainEqual({id:dataGroup.id, visible:false});
  expect(refresh).toHaveBeenCalled();
 });
 it('隐藏上级时禁用子菜单开关；保留管理员入口',async()=>{
  api.mockResolvedValue(menuResult(2, {'group:数据源':false}));await mountView();
  expect(row('数据源管理').find('.el-switch').classes()).toContain('is-disabled');
  expect(row('菜单管理').find('.el-switch').classes()).toContain('is-disabled');
  expect(row('系统设置').find('.el-switch').classes()).toContain('is-disabled');
 });
 it('恢复默认直接使用后端默认目录，并刷新导航',async()=>{
  api.mockResolvedValue(menuResult(1, {'/data':false}));await mountView();
  api.mockResolvedValueOnce(menuResult(2));await button('恢复默认').trigger('click');await ready();
  expect(api).toHaveBeenLastCalledWith('system/menus',{action:'reset'});
  expect(button('保存设置').attributes('disabled')).toBeDefined();
  expect(refresh).toHaveBeenCalled();
 });
 it('保存冲突时保留本地修改，可重新加载',async()=>{
  await mountView();await row('指标查询').find('.el-switch').trigger('click');await ready();
  api.mockRejectedValueOnce(new Error('菜单设置已被其他管理员更新'));await button('保存设置').trigger('click');await ready();
  expect(button('保存设置').attributes('disabled')).toBeUndefined();
  api.mockResolvedValueOnce(menuResult(3, {'/data':false}));await button('重新加载').trigger('click');await ready();
  expect(button('保存设置').attributes('disabled')).toBeDefined();
 });
});
