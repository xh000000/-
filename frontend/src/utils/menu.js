/* 页签标题和前端菜单回退目录。实际侧栏由服务端下发。 */
import {
  Aim, Box, ChatDotRound, Collection, Connection, DataBoard, DataLine, Document, Finished,
  Grid, MagicStick, Monitor, Odometer, Picture, PieChart, Setting, Share,
  Tickets, Tools, TrendCharts, User, View,
} from '@element-plus/icons-vue';

export const MENU = [
  { label: '投研分析', icon: TrendCharts, children: [
    { label: '品种研究', path: '/research' },
    { label: '研究日历', path: '/research/calendar' },
    { label: '周报图表组', path: '/research/weekly-charts' },
  ] },
  { label: '研报管理', icon: Document, children: [
    { label: '研报中心', path: '/reports' },
    { label: '研报素材篮', path: '/research/basket' },
    { label: '观点跟踪', path: '/viewpoints' },
    { label: '资料库', path: '/library' },
  ] },
  { label: '审批管理', icon: Finished, children: [{ label: '审批列表', path: '/approval' }] },
  { label: '数据中心', key: 'group:数据源', icon: DataLine, children: [
    { label: '指标查询', path: '/data/indicators' },
    { label: '数据源管理', path: '/data' },
  ] },
  { label: 'AI 问答', icon: ChatDotRound, path: '/agent' },
  { label: '系统设置', icon: Setting, admin: true, children: [
    { label: '研报分类', path: '/config/categories', admin: true },
    { label: '作者管理', path: '/config/authors', admin: true },
    { label: '审批流设置', path: '/config/flows', admin: true },
    { label: '品种管理', path: '/config/commodities', admin: true },
    { label: '指标管理', path: '/system/scope-library', admin: true },
    { label: '部门管理', path: '/system/departments', admin: true },
    { label: '账号管理', path: '/system/users', admin: true },
    { label: '角色管理', path: '/system/roles', admin: true },
    { label: '外部模型', path: '/system/models', admin: true },
    { label: 'Skill 管理', path: '/system/skills', admin: true },
    { label: '菜单管理', path: '/system/menus', admin: true },
  ] },
];

/* 菜单目录存在数据库，图标以名称下发；这里映射成组件，未知名称回落到通用图标。 */
const ICONS = {
  Aim, Box, ChatDotRound, Collection, Connection, DataBoard, DataLine, Document, Finished,
  Grid, MagicStick, Monitor, Odometer, Picture, PieChart, Setting, Share, Tickets, Tools,
  TrendCharts, User, View,
};
export const iconOf = name => ICONS[name] || Setting;

export function breadcrumb(path) {
  if (path === '/') return ['工作台'];
  for (const group of MENU) {
    const child = group.children?.find(item => item.path === path);
    if (child) return [group.label, child.label];
    if (group.path === path) return [group.label];
  }
  return ['研枢'];
}

/* 顶部标题用的页面名（与菜单末级一致）。 */
export function pageTitle(path) {
  const parts = breadcrumb(path);
  return parts[parts.length - 1];
}

/* Stable identifiers use route paths where available; placeholder modules use their hierarchy. */
export function menuId(item, parent = null) {
  return item.key || item.path || (parent ? `item:${parent.label}:${item.label}` : `group:${item.label}`);
}

export const PROTECTED_MENU_IDS = ['group:系统设置', '/system/menus'];
const PERMISSIONS = {
  '/reports': '研报中心', '/research/basket': '研报中心', '/research': '研报中心', '/research/calendar': '研报中心', '/approval': '审核中心',
  '/data': '数据中心', '/data/indicators': '数据中心', '/research/weekly-charts': '数据中心',
  '/library/cloud': '云盘', '/library/docs': '文档管理库', '/library/materials': '素材库',
  '/config/categories': '分类配置', '/config/authors': '作者管理',
  '/config/commodities': '系统管理', '/config/flows': '审批流配置',
  '/system/departments': '部门管理', '/system/users': '系统管理', '/system/roles': '角色管理',
  '/system/models': '系统管理', '/system/settings': '系统管理', '/system/menus': '系统管理',
  '/system/scope-library': '系统管理',
};

export function filterMenu(items, account, visibility = {}) {
  const admin = account.role === 'admin';
  const permissions = account.menus || [];
  const shown = (item, parent) => {
    const id = menuId(item, parent);
    if (item.admin && !admin) return false;
    if (!PROTECTED_MENU_IDS.includes(id) && visibility[id] === false) return false;
    if (item.path === '/library') {
      if (visibility['group:资料库'] === false) return false;
      return ['cloud', 'docs', 'materials'].some(area => {
        const path = '/library/' + area;
        return visibility[path] !== false && (admin || permissions.includes('*') || permissions.includes(PERMISSIONS[path]));
      });
    }
    const permission = PERMISSIONS[item.path];
    return admin || !permission || permissions.includes('*') || permissions.includes(permission);
  };
  return items.filter(item => shown(item)).map(item => item.children
    ? { ...item, children: item.children.filter(child => shown(child, item)) } : item
  ).filter(item => !item.children || item.children.length);
}
