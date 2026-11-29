import { createRouter, createWebHistory } from 'vue-router';
import { boot, session } from '../store/session';

const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('../views/LoginView.vue'),
    meta: { public: true, title: '登录' },
  },
  {
    path: '/',
    component: () => import('../layout/AppLayout.vue'),
    children: [
      { path: '', name: 'dashboard', component: () => import('../views/DashboardView.vue'), meta: { title: '工作台' } },
      { path: 'agent', name: 'agent', component: () => import('../views/AgentChatView.vue'), meta: { title: 'AI 问答' } },
      { path: 'research', name: 'commodityResearch', component: () => import('../views/CommodityResearchView.vue'), meta: { title: '品种研究' } },
      { path: 'research/calendar', name: 'researchCalendar', component: () => import('../views/ResearchCalendarView.vue'), meta: { title: '研究日历' } },
      { path: 'research/weekly-charts', name: 'weeklyCharts', component: () => import('../views/WeeklyChartsView.vue'), meta: { title: '周报图表组' } },
      { path: 'research/basket', name: 'researchBasket', component: () => import('../views/ResearchBasketView.vue'), meta: { title: '研报素材篮' } },
      { path: 'research/copper', name: 'copperResearch', redirect: { name: 'commodityResearch', query: { commodity: '铜' } } },
      { path: 'reports', name: 'reports', component: () => import('../views/ReportListView.vue'), meta: { title: '研报中心' } },
      { path: 'viewpoints', name: 'viewpoints', component: () => import('../views/ViewpointsView.vue'), meta: { title: '观点跟踪' } },
      { path: 'approval', name: 'approval', component: () => import('../views/ApprovalView.vue'), meta: { title: '审核中心' } },
      { path: 'library', name: 'libraryHome', component: () => import('../views/LibraryView.vue'), meta: { title: '资料库' } },
      {
        path: 'library/:area(cloud|docs|materials)',
        name: 'library',
        redirect: to => ({ name:'libraryHome', query:{ ...to.query, area:to.params.area }, hash:to.hash }),
      },
      { path: 'data', name: 'data', component: () => import('../views/DataView.vue'), meta: { title: '数据源管理' } },
      { path: 'data/indicators', name: 'indicators', component: () => import('../views/IndicatorView.vue'), meta: { title: '指标查询' } },
      { path: 'config/categories', name: 'categories', component: () => import('../views/CategoriesView.vue'), meta: { title: '研报分类' } },
      { path: 'config/authors', name: 'authors', component: () => import('../views/AuthorsView.vue'), meta: { title: '署名作者' } },
      { path: 'config/commodities', name: 'commodities', component: () => import('../views/CommoditiesView.vue'), meta: { title: '研究品种' } },
      { path: 'config/flows', name: 'flows', component: () => import('../views/FlowsView.vue'), meta: { title: '审批流设置', admin: true } },
      { path: 'system/users', name: 'users', component: () => import('../views/UsersView.vue'), meta: { title: '账号管理', admin: true } },
      { path: 'system/departments', name: 'departments', component: () => import('../views/DepartmentsView.vue'), meta: { title: '部门管理', admin: true } },
      { path: 'system/roles', name: 'roles', component: () => import('../views/RolesView.vue'), meta: { title: '角色管理', admin: true } },
      { path: 'system/menus', name: 'menus', component: () => import('../views/MenuManagementView.vue'), meta: { title: '菜单管理', admin: true } },
      { path: 'system/skills', name: 'skills', component: () => import('../views/SkillsView.vue'), meta: { title: 'Skill 管理' } },
      { path: 'system/models', name: 'models', component: () => import('../views/ExternalModelsView.vue'), meta: { title: '外部模型', admin: true } },
      { path: 'system/scope-library', name: 'scopeLibrary', component: () => import('../views/ScopeLibraryView.vue'), meta: { title: '指标管理', admin: true } },
      { path: 'system/settings', name: 'settings', redirect: { name: 'models' }, meta: { admin: true } },
    ],
  },
  {
    path: '/reports/:id',
    name: 'editor',
    component: () => import('../views/ReportEditorView.vue'),
    meta: { title: '研报编辑', fullscreen: true },
  },
  { path: '/:pathMatch(.*)*', redirect: '/' },
];

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
});

router.beforeEach(async to => {
  if (!session.ready) await boot();
  if (to.meta.public) {
    return session.data ? { name: 'dashboard' } : true;
  }
  if (!session.data) return { name: 'login' };
  if (to.meta.admin && session.data.user?.role !== 'admin') return { name: 'dashboard' };
  return true;
});

router.afterEach(to => {
  document.title = (to.meta.title ? to.meta.title + ' · ' : '') + '研枢 · 期货研究管理平台';
});

export default router;
