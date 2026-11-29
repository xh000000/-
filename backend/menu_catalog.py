"""菜单目录：菜单结构、排序与显示设置都存在 menus 表。

菜单项分两类：
- 有页面：path 指向前端路由，key 直接用 path，账号权限按 PERMISSIONS 里的权限名匹配。
- 分组 / 占位模块：没有页面，key 用 ``group:名称`` 或 ``item:父:子``，只受显示开关控制。

显示开关是全局的（不区分账号），权限过滤在 /api/state 下发给前端之前完成。
"""
import json
from sqlalchemy import func, select
from db import AppSetting, Menu, SchemaFlag

PROTECTED = {'group:系统设置', '/system/menus'}
MIGRATED_FLAG = 'menu_catalog_migrated'
REVISION_KEY = 'menu_catalog_revision'
NAVIGATION_FLAG = 'menu_catalog_research_workflow'

# 页面 → 角色菜单权限名（与角色管理页的勾选项一致）
PERMISSIONS = {
    '/reports': '研报中心', '/research/basket': '研报中心', '/research': '研报中心', '/research/calendar': '研报中心', '/approval': '审核中心',
    '/data': '数据中心', '/data/indicators': '数据中心', '/research/weekly-charts': '数据中心',
    '/library/cloud': '云盘', '/library/docs': '文档管理库', '/library/materials': '素材库',
    '/config/categories': '分类配置', '/config/authors': '作者管理',
    '/config/commodities': '系统管理', '/config/flows': '审批流配置',
    '/system/departments': '部门管理', '/system/users': '系统管理', '/system/roles': '角色管理',
    '/system/models': '系统管理', '/system/menus': '系统管理', '/system/scope-library': '系统管理',
}

# 旧目录用于初始化占位项和保留已有菜单标识。实际导航由 _organize_navigation 整理。
DEFAULT_MENU = [
    {'label': 'BI看板', 'icon': 'DataBoard', 'disabled': True},
    {'label': '投研资源库', 'icon': 'Collection', 'disabled': True},
    {'label': '研报管理', 'icon': 'Document', 'children': [
        {'label': '研报中心', 'path': '/reports'},
        {'label': '研报观点跟踪', 'path': '/viewpoints'},
        {'label': '品种研究工作台', 'path': '/research'},
        {'label': '研究日历', 'path': '/research/calendar'},
        {'label': '周报图表组', 'path': '/research/weekly-charts'},
        {'label': '研报素材篮', 'path': '/research/basket'},
        {'label': '分类列表', 'path': '/config/categories', 'admin': True},
        {'label': '云盘', 'path': '/library/cloud'},
        {'label': '文档管理库', 'path': '/library/docs'},
        {'label': '素材库', 'path': '/library/materials'},
    ]},
    {'label': '智能PPT', 'icon': 'Monitor', 'disabled': True},
    {'label': '审批管理', 'icon': 'Finished', 'children': [{'label': '审批列表', 'path': '/approval'}]},
    {'label': '数据源', 'icon': 'DataLine', 'children': [
        {'label': '数据录入', 'path': '/data'},
        {'label': '指标查询', 'path': '/data/indicators'},
    ]},
    {'label': '指标库', 'icon': 'Odometer', 'disabled': True},
    {'label': 'AI预测模型', 'icon': 'MagicStick', 'disabled': True},
    {'label': '量化策略', 'icon': 'TrendCharts', 'disabled': True, 'children': [
        {'label': '信号生成'}, {'label': '策略回测'}, {'label': '因子库'},
    ]},
    {'label': '预测指标', 'icon': 'Aim', 'disabled': True},
    {'label': '图库', 'icon': 'Picture', 'disabled': True},
    {'label': '我的投研', 'icon': 'User', 'disabled': True, 'children': [
        {'label': '图库框架'}, {'label': '我的图库'}, {'label': '公共图库'},
    ]},
    {'label': '表格', 'icon': 'Grid', 'disabled': True, 'children': [
        {'label': '共享表格'}, {'label': '自定义分析'}, {'label': '时间序列表格'},
        {'label': '混合表格'}, {'label': '平衡表'},
    ]},
    {'label': '逻辑图', 'icon': 'Connection', 'disabled': True},
    {'label': '语义分析', 'icon': 'View', 'disabled': True, 'children': [
        {'label': 'AI纪要'}, {'label': '文档管理'}, {'label': '标签管理'},
        {'label': '文档对比'}, {'label': '语音识别'},
    ]},
    {'label': '统计分析', 'icon': 'PieChart', 'disabled': True, 'children': [
        {'label': '相关性分析'}, {'label': '拟合方程曲线'}, {'label': '统计特征'},
        {'label': '跨品种分析'}, {'label': '区间分析'}, {'label': 'STL趋势分解'}, {'label': '残差分析'},
    ]},
    {'label': '供应分析', 'icon': 'Box', 'disabled': True, 'children': [{'label': '装置检修'}]},
    {'label': '工具箱', 'icon': 'Tools', 'children': [
        {'label': 'AI问答', 'path': '/agent'},
        {'label': 'Skill 管理', 'path': '/system/skills'},
        {'label': '商品价格曲线'}, {'label': '持仓分析'}, {'label': '联储观察'}, {'label': '预警管理'},
    ]},
    {'label': '数据报表管理', 'icon': 'Tickets', 'disabled': True, 'children': [
        {'label': '钢联化工统计表'}, {'label': '同花顺数据统计表'},
        {'label': 'Wind数据统计表'}, {'label': '数据源巡检监控'},
    ]},
    {'label': '系统设置', 'icon': 'Setting', 'admin': True, 'children': [
        {'label': '作者管理', 'path': '/config/authors', 'admin': True},
        {'label': '部门管理', 'path': '/system/departments', 'admin': True},
        {'label': '账号管理', 'path': '/system/users', 'admin': True},
        {'label': '角色管理', 'path': '/system/roles', 'admin': True},
        {'label': '审批流设置', 'path': '/config/flows', 'admin': True},
        {'label': '品种管理', 'path': '/config/commodities', 'admin': True},
        {'label': '外部模型', 'path': '/system/models', 'admin': True},
        {'label': '菜单管理', 'path': '/system/menus', 'admin': True},
        {'label': '指标管理', 'path': '/system/scope-library', 'admin': True},
    ]},
]


def _key(item, parent=None):
    if item.get('path'):
        return item['path']
    return 'item:%s:%s' % (parent['label'], item['label']) if parent else 'group:' + item['label']


def ensure(session, at='') -> None:
    """表为空时写入默认目录；随后把旧的「隐藏项」设置一次性搬进 visible 列。"""
    fresh = not session.execute(select(func.count()).select_from(Menu)).scalar()
    if fresh:
        for index, group in enumerate(DEFAULT_MENU):
            row = Menu(key=_key(group), label=group['label'], icon=group.get('icon', ''), path='',
                       sort_order=(index + 1) * 10, visible=1, admin_only=int(bool(group.get('admin'))),
                       disabled=int(bool(group.get('disabled'))), builtin=1, updated=at)
            session.add(row)
            session.flush()
            for child_index, child in enumerate(group.get('children') or []):
                session.add(Menu(parent_id=row.id, key=_key(child, group), label=child['label'], icon='',
                                 path=child.get('path', ''), sort_order=(child_index + 1) * 10, visible=1,
                                 admin_only=int(bool(child.get('admin') or group.get('admin'))),
                                 disabled=int(bool(child.get('disabled') or group.get('disabled'))),
                                 builtin=1, updated=at))
        session.flush()
    _migrate_legacy(session)
    if session.get(SchemaFlag, NAVIGATION_FLAG):
        _ensure_library_entry(session, at)
        _rename_weekly_board(session, at)
        return
    # Existing installations have already seeded their menu trees.
    group = session.execute(select(Menu).where(Menu.key == 'group:研报管理')).scalar_one_or_none()
    entries = (('/research', '品种研究工作台', 25), ('/research/calendar', '研究日历', 26),
               ('/research/weekly-charts', '周报图表组', 27), ('/research/basket', '研报素材篮', 28))
    existing = set(session.scalars(select(Menu.key).where(Menu.key.in_([item[0] for item in entries]))))
    if missing := [item for item in entries if item[0] not in existing]:
        for path, label, order in missing:
            session.add(Menu(parent_id=group.id if group else None, key=path, path=path, label=label, icon='',
                             sort_order=order, visible=1, admin_only=0, disabled=0, builtin=1, updated=at))
        session.flush()
    _organize_navigation(session, at, fresh)
    _ensure_library_entry(session, at, fresh)
    _rename_weekly_board(session, at, fresh)


def _rename_weekly_board(session, at, fresh=False):
    row = session.scalar(select(Menu).where(Menu.key == '/research/weekly-charts'))
    if row and row.label == '周报图表组':
        row.label, row.updated = '周报看板', at
        if not fresh:
            _bump(session, at)
        session.flush()


def _ensure_library_entry(session, at, fresh=False):
    """Keep the old division toggles, and add one independently configurable navigation entry."""
    if session.scalar(select(Menu.id).where(Menu.key == '/library')) is not None:
        return
    parent = session.scalar(select(Menu).where(Menu.key == 'group:研报管理'))
    if parent is None:
        return
    order = session.scalar(select(func.max(Menu.sort_order)).where(Menu.parent_id == parent.id)) or 0
    session.add(Menu(parent_id=parent.id, key='/library', path='/library', label='资料库',
                     sort_order=order + 10, visible=1, admin_only=0, disabled=0, builtin=1, updated=at))
    divisions = session.scalar(select(Menu).where(Menu.key == 'group:资料库'))
    if divisions and divisions.label == '资料库':
        divisions.label = '资料分区'
        divisions.updated = at
    if not fresh:
        _bump(session, at)
    session.flush()


NAVIGATION = (
    ('group:投研分析', '投研分析', 'TrendCharts', ('/research', '/research/calendar', '/research/weekly-charts')),
    ('group:研报管理', '研报管理', 'Document', ('/reports', '/research/basket', '/viewpoints')),
    ('group:审批管理', '审批管理', 'Finished', ('/approval',)),
    ('group:数据源', '数据中心', 'DataLine', ('/data/indicators', '/data')),
    ('group:资料库', '资料库', 'Collection', ('/library/cloud', '/library/docs', '/library/materials')),
    ('/agent', 'AI 问答', 'ChatDotRound', ()),
    ('group:系统设置', '系统设置', 'Setting', (
        '/config/categories', '/config/authors', '/config/flows', '/config/commodities',
        '/system/scope-library', '/system/departments', '/system/users', '/system/roles',
        '/system/models', '/system/skills', '/system/menus',
    )),
)
LABEL_CHANGES = {
    'group:数据源': ('数据源', '数据中心'),
    '/agent': ('AI问答', 'AI 问答'),
    '/research': ('品种研究工作台', '品种研究'),
    '/viewpoints': ('研报观点跟踪', '观点跟踪'),
    '/data': ('数据录入', '数据源管理'),
    '/config/categories': ('分类列表', '研报分类'),
}
ACTIVE_GROUPS = {key for key, _, _, _ in NAVIGATION if not key.startswith('/')}


def _default_visible(row):
    return bool(row.path or row.key in ACTIVE_GROUPS or not row.builtin)


def _organize_navigation(session, at, fresh):
    rows = {row.key: row for row in session.scalars(select(Menu))}
    old_parents = {row.id: row for row in rows.values()}
    for order, (key, label, icon, paths) in enumerate(NAVIGATION, 1):
        root = rows.get(key)
        if root is None:
            root = Menu(key=key, label=label, icon=icon, path=key if key.startswith('/') else '', visible=1,
                        admin_only=int(key == 'group:系统设置'), disabled=0, builtin=1, updated=at)
            session.add(root)
            session.flush()
        if root.parent_id is not None and not old_parents[root.parent_id].visible:
            root.visible = 0
        root.parent_id, root.sort_order, root.icon, root.updated = None, order * 10, icon, at
        for index, path in enumerate(paths, 1):
            row = rows.get(path)
            if row is None:
                continue
            if row.parent_id is not None and row.parent_id != root.id and not old_parents[row.parent_id].visible:
                row.visible = 0
            row.parent_id, row.sort_order, row.updated = root.id, index * 10, at
            if path == '/system/skills':
                row.admin_only = 1
    for row in rows.values():
        if row.key in LABEL_CHANGES:
            old, new = LABEL_CHANGES[row.key]
            if row.label == old:
                row.label = new
        if not _default_visible(row):
            row.visible = 0
    session.add(SchemaFlag(name=NAVIGATION_FLAG))
    if not fresh:
        _bump(session, at)
    session.flush()


def _migrate_legacy(session) -> None:
    """旧版只把 false 存在 app_settings.menu_visibility，搬完后打标记，不再重复覆盖。"""
    if session.get(SchemaFlag, MIGRATED_FLAG):
        return
    hidden = set()
    row = session.get(AppSetting, 'menu_visibility')
    if row:
        try:
            stored = json.loads(row.value)
            visibility = stored.get('visibility', {}) if isinstance(stored, dict) else {}
            hidden = {key for key, value in visibility.items() if value is False}
        except (ValueError, TypeError):
            hidden = set()
    if '/system/settings' in hidden:
        hidden.add('/system/models')
    if hidden:
        for menu in session.execute(select(Menu)).scalars():
            if menu.key in hidden and menu.key not in PROTECTED:
                menu.visible = 0
    session.add(SchemaFlag(name=MIGRATED_FLAG))
    session.flush()


def revision(session) -> int:
    row = session.get(AppSetting, REVISION_KEY)
    try:
        return int(json.loads(row.value)['revision']) if row else 0
    except (ValueError, TypeError, KeyError):
        return 0


def _bump(session, at) -> int:
    value = revision(session) + 1
    row = session.get(AppSetting, REVISION_KEY)
    if row:
        row.value, row.updated = json.dumps({'revision': value}), at
    else:
        session.add(AppSetting(key=REVISION_KEY, value=json.dumps({'revision': value}), updated=at))
    session.flush()
    return value


def _node(row, children):
    return {'id': row.id, 'key': row.key, 'label': row.label, 'icon': row.icon or '',
            'path': row.path or '', 'visible': bool(row.visible),
            'admin_only': bool(row.admin_only), 'disabled': bool(row.disabled),
            'builtin': bool(row.builtin), 'protected': row.key in PROTECTED,
            'children': children or None}


def tree(session) -> list[dict]:
    """全量目录（菜单管理页使用），按 parent_id 组装成两层结构。"""
    rows = session.execute(select(Menu).order_by(Menu.sort_order, Menu.id)).scalars().all()
    by_parent: dict = {}
    for row in rows:
        by_parent.setdefault(row.parent_id, []).append(row)
    return [_node(row, [_node(child, []) for child in by_parent.get(row.id, [])]) for row in by_parent.get(None, [])]


def hidden_map(session) -> dict:
    """兼容旧前端与旧接口：{菜单标识: false}。"""
    return {row.key: False for row in session.execute(select(Menu)).scalars() if not row.visible}


def visible_tree(session, user, permissions) -> list[dict]:
    """按账号下发的菜单：显示开关 → 仅管理员 → 角色权限，逐层过滤，空分组不返回。"""
    admin = user['role'] == 'admin'
    allowed = permissions or []
    nodes = tree(session)

    def keep(node):
        if node['admin_only'] and not admin:
            return None
        if not node['visible'] and node['key'] not in PROTECTED:
            return None
        if node['children']:
            children = [child for child in (keep(item) for item in node['children']) if child]
            return {**node, 'children': children} if children else None
        if node['path'] == '/library' and not accessible_library:
            return None
        permission = PERMISSIONS.get(node['path'])
        if not admin and permission and '*' not in allowed and permission not in allowed:
            return None
        return {**node, 'children': None}

    divisions = next((node for node in nodes if node['key'] == 'group:资料库'), None)
    accessible_library = bool(divisions and divisions['visible'] and any(
        child['visible'] and (admin or '*' in allowed or PERMISSIONS.get(child['path']) in allowed)
        for child in divisions['children'] or []))
    return [item for item in (keep(node) for node in nodes if node['key'] != 'group:资料库') if item]


def save(session, data, at):
    """保存显示开关（新版按行、旧版按 hidden map）或恢复默认；revision 防并发覆盖。"""
    current = revision(session)
    if data.get('action') == 'reset':
        for row in session.execute(select(Menu)).scalars():
            if row.key not in PROTECTED:
                row.visible = int(_default_visible(row))
                row.updated = at
        value = _bump(session, at)
    elif isinstance(data.get('menus'), list):
        if data.get('revision') != current:
            return {'error': '菜单设置已被其他管理员更新，请重新加载后再修改'}, 409
        for item in data['menus']:
            if not isinstance(item, dict):
                continue
            row = session.get(Menu, int(item.get('id') or 0))
            if not row:
                continue
            if 'visible' in item:
                if row.key in PROTECTED and not item['visible']:
                    raise ValueError('系统设置与菜单管理需保留管理员入口')
                row.visible = 1 if item['visible'] else 0
            if 'label' in item:
                label = str(item['label']).strip()
                if not label or len(label) > 60:
                    raise ValueError('菜单名称需为 1–60 个字符')
                row.label = label
            if 'sort' in item:
                row.sort_order = int(item['sort'])
            row.updated = at
        value = _bump(session, at)
    else:
        visibility = data.get('visibility')
        if not isinstance(visibility, dict) or len(visibility) > 200:
            raise ValueError('菜单显示设置需为对象，最多 200 项')
        for key, value in visibility.items():
            if not isinstance(key, str) or not key or len(key) > 200 or type(value) is not bool:
                raise ValueError('菜单显示设置需使用菜单标识及布尔值')
            if key in PROTECTED and not value:
                raise ValueError('系统设置与菜单管理需保留管理员入口')
        if data.get('revision') != current:
            return {'error': '菜单设置已被其他管理员更新，请重新加载后再修改'}, 409
        # 旧前端把「外部模型」记在 /system/settings 下，这里顺着迁移到新标识
        if visibility.get('/system/settings') is False:
            visibility = {key: value for key, value in visibility.items() if key != '/system/settings'}
            visibility.setdefault('/system/models', False)
        for row in session.execute(select(Menu)).scalars():
            row.visible = int(visibility.get(row.key, _default_visible(row)))
            row.updated = at
        value = _bump(session, at)
    return {'revision': value, 'visibility': hidden_map(session), 'menus': tree(session)}, 200
