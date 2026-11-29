"""平台工具注册表：把现有引擎包装成 agent 可调用的工具。

原则
----
- 只读工具直接开临时 Session 查库；写工具一律复用平台既有处理器
  （manual.handle → /api/chapter/save），权限校验、版本快照、操作留痕一条不少。
- 工具按当前用户构建（build_tools(user)）：闭包里只携带 user 快照
  （id / name / role 三个标量），不携带 HTTP 上下文，天然线程安全。
- 所有工具返回 JSON 字符串：LLM 读得稳，排查日志也直观。

接入新工具：在下面 _TOOLS 注册表里加一行（名字 → 构建函数），
状态页 /api/agent/status 的工具清单会自动更新。
"""
from __future__ import annotations

import json
from functools import wraps
from typing import Literal

from sqlalchemy import func, select

import iam_engine as iam
import manual_engine as manual
import report_engine as engine
from db import Commodity, LibraryItem, Observation, Report, SessionFactory, User

_CLIP = 2000          # 单个工具返回给模型的字符上限，防止大结果挤爆上下文
LIBRARY_PERMISSIONS = {'cloud': '云盘', 'docs': '文档管理库', 'materials': '素材库'}
REPORT_PERMISSIONS = {'研报中心', '审核中心'}
TOOL_PERMISSIONS = {
    'list_reports': REPORT_PERMISSIONS, 'get_report': REPORT_PERMISSIONS,
    'search_indicators': {'数据中心'}, 'query_indicator': {'数据中心'},
    'find_weekly_boards': {'数据中心'},
    'list_commodities': {'数据中心', '研报中心'},
    'search_library': set(LIBRARY_PERMISSIONS.values()),
    'save_chapter_draft': {'研报中心'}, 'generate_report_with_skill': {'研报中心'},
    'list_report_skills': {'研报中心'}, 'load_report_skill': {'研报中心'},
}
ACTION_PERMISSIONS = {
    'create_draft': {'研报中心'}, 'sync_source': {'数据中心'}, 'extract_viewpoints': {'研报中心'},
    'insert_basket': {'研报中心'}, 'report_transition': REPORT_PERMISSIONS, 'run_weekly_board': {'数据中心'},
}


def current_account(session, user):
    account = session.get(User, user['id'])
    if not account or not account.enabled or account.status == 0 or account.role != user['role']:
        return None
    return account


def has_access(session, account, required):
    permissions = set(iam.menus_for(session, account))
    return '*' in permissions or bool(permissions & required)


_LIB_SNIPPET = 400    # 资料库摘要长度


def _dump(value) -> str:
    # Trim values before serialization: cutting the JSON string corrupts tool responses.
    value = json.loads(json.dumps(value, ensure_ascii=False, default=str))
    def encode(): return json.dumps(value, ensure_ascii=False)
    if len(encode()) <= _CLIP: return encode()
    if isinstance(value, dict): value['truncated'] = True
    while len(encode()) > _CLIP:
        lists, strings = [], []
        def visit(node):
            if isinstance(node, dict):
                for key, child in node.items():
                    if isinstance(child, str) and len(child) > 81: strings.append((len(child), node, key))
                    else: visit(child)
            elif isinstance(node, list):
                if len(node) > 1: lists.append((len(json.dumps(node, ensure_ascii=False)), node))
                for index, child in enumerate(node):
                    if isinstance(child, str) and len(child) > 81: strings.append((len(child), node, index))
                    else: visit(child)
        visit(value)
        if lists:
            max(lists, key=lambda x:x[0])[1].pop()
        elif strings:
            _, parent, key = max(strings, key=lambda x:x[0])
            parent[key] = parent[key][:max(80, len(parent[key]) // 2)] + '…'
        else:
            return json.dumps({'error': '结果过长，请缩小查询范围', 'truncated': True}, ensure_ascii=False)
    return encode()


def _user_dict(u) -> dict:
    return {'id': u.id, 'name': u.name, 'role': u.role}


# ---------------------------------------------------------------------------
# 只读工具
# ---------------------------------------------------------------------------
def _list_reports(user):
    def run(status: str = '', keyword: str = '', limit: int = 20) -> str:
        """按状态或关键词检索当前用户可见的研报。status 可选：草稿/研究复核/合规审核/待发布/已发布/已退回；留空查全部。"""
        with SessionFactory() as s:
            rows = s.execute(select(Report).where(Report.deleted == 0)
                             .order_by(Report.id.desc())).scalars().all()
            want = (status or '').strip()
            kw = (keyword or '').strip().lower()
            out = []
            for r in rows:
                if want and r['status'] != want:
                    continue
                if kw and kw not in (r['title'] or '').lower() and kw not in (r['commodity'] or ''):
                    continue
                if not manual.can_view(s, r, user):
                    continue
                out.append({'id': r['id'], 'title': r['title'], 'commodity': r['commodity'],
                            'kind': r['kind'], 'status': r['status'], 'issue': r['issue'],
                            'version': r['version'], 'updated': r['updated']})
                if len(out) >= max(1, min(int(limit or 20), 50)):
                    break
            return _dump({'count': len(out), 'reports': out})
    return run


def _get_report(user):
    def run(report_id: int) -> str:
        """读取一篇研报的完整章节内容（含各章节的 section_id 与 revision，写草稿前先调用它拿这些参数）。"""
        with SessionFactory() as s:
            r = s.get(Report, int(report_id))
            if not r or not manual.can_view(s, r, user):
                return _dump({'error': '研报不存在或无权访问'})
            doc = json.loads(r['document']) if r['document'] else None
            if not doc:
                return _dump({'id': r['id'], 'title': r['title'], 'status': r['status'], 'body': (r['body'] or '')[:1500]})
            sections = []
            for sec in doc['sections']:
                blocks = []
                for b in sec['blocks']:
                    if b['type'] == 'text':
                        blocks.append({'type': 'text', 'title': b.get('title', ''), 'text': b.get('text', '')})
                    elif b['type'] == 'image':
                        blocks.append({'type': 'image', 'title': b.get('title', ''), 'asset_name': b.get('asset_name', '')})
                    else:
                        blocks.append({'type': b['type'], 'source': b.get('source', ''), 'indicator': b.get('indicator', ''),
                                       'rows': len(b.get('data', []))})
                sections.append({'section_id': sec['id'], 'label': sec.get('label', ''), 'title': sec['title'],
                                 'group': sec.get('group', ''), 'state': sec.get('state', ''),
                                 'revision': sec.get('revision', 1), 'blocks': blocks})
            return _dump({'id': r['id'], 'title': r['title'], 'commodity': r['commodity'], 'kind': r['kind'],
                          'status': r['status'], 'issue': r['issue'], 'version': r['version'], 'sections': sections})
    return run


def _search_indicators(user):
    def run(keyword: str = '', limit: int = 30) -> str:
        """按关键词检索平台已入库的数据指标（数据来源 + 指标名），再配 query_indicator 取数。"""
        with SessionFactory() as s:
            rows = s.execute(
                select(Observation.source, Observation.indicator, func.count(Observation.id),
                       func.max(Observation.date))
                .group_by(Observation.source, Observation.indicator)
                .order_by(func.count(Observation.id).desc())).all()
            kw = (keyword or '').strip().lower()
            out = [{'source': src, 'indicator': ind, 'points': n, 'latest': latest}
                   for src, ind, n, latest in rows
                   if not kw or kw in (src or '').lower() or kw in (ind or '').lower()]
            return _dump({'count': len(out), 'indicators': out[:max(1, min(int(limit or 30), 100))]})
    return run


def _query_indicator(user):
    def run(source: str, indicator: str, limit: int = 60) -> str:
        """取某个数据来源下某指标的时间序列（最近 limit 条，从旧到新），附最新值与区间统计。"""
        with SessionFactory() as s:
            rows = engine.resolve_data(s, str(source), str(indicator))
        if not rows:
            return _dump({'error': '该来源下没有此指标，先用 search_indicators 确认名称'})
        picked = rows[-max(1, min(int(limit or 60), 500)):]
        values = [r['value'] for r in rows if r['value'] is not None]
        stats = {}
        if values:
            stats = {'latest': values[-1], 'min': min(values), 'max': max(values),
                     'mean': round(sum(values) / len(values), 6), 'points': len(values)}
        return _dump({'source': source, 'indicator': indicator, 'unit': rows[-1].get('unit', ''),
                      'stats': stats, 'series': [{'date': r['date'], 'value': r['value']} for r in picked]})
    return run


def _list_commodities(user):
    def run() -> str:
        """读取期货品种库：板块 → 品种（含合约代码），日度策略各板块与此一一对应。"""
        with SessionFactory() as s:
            rows = s.execute(select(Commodity).order_by(Commodity.id)).scalars().all()
            sectors = [{'id': r.id, 'name': r.name, 'code': r.code or '',
                        'items': [{'id': x.id, 'name': x.name, 'code': x.code or ''}
                                  for x in rows if x.parent_id == r.id]}
                       for r in rows if not r.parent_id and r.enabled]
            return _dump({'sectors': sectors})
    return run


def _search_library(user):
    def run(keyword: str, limit: int = 10) -> str:
        """在资料库里按关键词检索文档，返回名称与正文摘要（写观点时可引用资料内容）。"""
        kw = (keyword or '').strip()
        if not kw:
            return _dump({'error': '请提供检索关键词'})
        with SessionFactory() as s:
            account = current_account(s, user)
            if not account:
                return _dump({'error': '账号权限已变化，请重新发起对话'})
            areas = [area for area, permission in LIBRARY_PERMISSIONS.items() if has_access(s, account, {permission})]
            rows = s.execute(select(LibraryItem).where(LibraryItem.deleted == 0, LibraryItem.body.isnot(None),
                                                       LibraryItem.area.in_(areas))
                             .order_by(LibraryItem.id.desc())).scalars().all()
            out = []
            for item in rows:
                body = item.body or ''
                name = item.name or ''
                pos = body.find(kw)
                if kw not in name and pos < 0:
                    continue
                snippet = body[max(0, pos - 60): pos + _LIB_SNIPPET] if pos >= 0 else body[:_LIB_SNIPPET]
                out.append({'id': item.id, 'name': name, 'area': item.area, 'updated': item.updated,
                            'snippet': snippet})
                if len(out) >= max(1, min(int(limit or 10), 20)):
                    break
            return _dump({'count': len(out), 'items': out})
    return run


# ---------------------------------------------------------------------------
# 受限写工具：复用 /api/chapter/save 的全部校验
# ---------------------------------------------------------------------------
def _save_chapter_draft(user):
    def run(report_id: int, section_id: str, content: str, title: str = '') -> str:
        """保存研报某章的候选任务（仅草稿/已退回状态、本人可编辑的章节）。

        只保存候选任务，不修改研报正文或版本。用户须在编辑器核对后选择追加或替换。
        """
        import app as platform  # 运行时才导入，避免与 app.py 循环依赖
        if len(content or '') < 10:
            return _dump({'error': '内容太短，请写完整的章节草稿再保存'})
        if len(content) > 40000:
            return _dump({'error': '内容超过 4 万字符，请分段保存'})
        with SessionFactory() as s:
            r = s.get(Report, int(report_id))
            if not r or not manual.can_view(s, r, user):
                return _dump({'error': '研报不存在或无权访问'})
            if not manual.editable(r):
                return _dump({'error': '报告已送审或已发布，agent 不能修改；草稿类内容请新建报告承载'})
            doc = json.loads(r['document']) if r['document'] else None
            if not doc:
                return _dump({'error': '旧版报告没有章节结构，无法按章节写入'})
            section = next((x for x in doc['sections'] if x['id'] == section_id), None)
            if not section:
                return _dump({'error': '章节不存在，请先用 get_report 查看章节列表'})
            if not manual.section_allowed(r, user, section):
                return _dump({'error': '当前账号无权编辑此章节（或章节已提交锁定）'})
            from sqlalchemy import update
            s.execute(update(Report).where(Report.id==r.id).values(version=Report.version));s.expire_all()
            r=s.get(Report,int(report_id));section=next((x for x in json.loads(r.document)['sections'] if x['id']==section_id),None)
            if not section or not manual.section_allowed(r,user,section):return _dump({'error':'章节权限或状态已变化'})
            import report_writer
            try:return _dump(report_writer.chat_candidate(s,user,r,section,content))
            except Exception as exc:s.rollback();return _dump({'error':str(exc)[:300]})
    return run


# ---------------------------------------------------------------------------
# 注册表与构建
# ---------------------------------------------------------------------------
def _list_report_skills(user):
    def run() -> str:
        """发现可用的研报写作 Skill，返回名称、适用场景和版本；正文按需加载。"""
        import report_skill_engine
        with SessionFactory() as s:
            values=[{k:x[k] for k in ('id','name','description','version')} for x in report_skill_engine.catalog(s) if x['enabled']]
        return json.dumps({'skills':values},ensure_ascii=False)
    return run


def _load_report_skill(user):
    def run(skill_id: str) -> str:
        """按精确 Skill ID 加载已启用的 SKILL.md 写作方法，不执行脚本。"""
        import report_skill_engine
        try:
            with SessionFactory() as s: skill=report_skill_engine.selected(s,[skill_id])[0]
            return json.dumps({**skill,'resources':list((skill.get('resources') or {}).keys()),'reference_context':report_skill_engine.context(skill)},ensure_ascii=False)
        except ValueError as exc: return _dump({'error':str(exc)})
    return run


def _generate_report_with_skill(user):
    def run(report_id: int, skill_id: str) -> str:
        """为已有草稿研报排队生成整篇候选。多人研报发起人可生成整篇，协作者仅生成本人章节；不保存、不送审，完成后由各章负责人核对采用。"""
        if user['role'] not in ('admin','researcher'): return _dump({'error':'无权生成研报'})
        import report_writer
        try:
            with SessionFactory() as s:
                account = current_account(s, user)
                if not account or not all(has_access(s, account, {menu}) for menu in ('研报中心', '数据中心')):
                    return _dump({'error':'生成研报需要研报中心及数据中心权限'})
                report=report_writer.writable(s,report_id,user)
                ids=[x['id'] for x in json.loads(report.document)['sections'] if report_writer.can_generate(report,user,x)]
                result=report_writer.enqueue_job(s,user,{'report_id':report.id,'version':report.version,'skill_ids':[skill_id],'section_ids':ids,'library_ids':[]})
            return _dump({**result,'report_id':report_id,'message':'任务已排队，请到研报编辑器本章工具栏的「AI 生成」查看进度与候选，确认后再保存'})
        except Exception as exc: return _dump({'error':str(exc)[:200]})
    return run


def _prepare_system_action(user):
    def run(action: Literal['create_draft', 'sync_source', 'extract_viewpoints', 'insert_basket', 'report_transition', 'run_weekly_board'],
            title: str = '', commodity: str = '', category: str = '', author: str = '',
            source: str = '', start_date: str = '', end_date: str = '',
            method: Literal['rule', 'ai'] = 'rule', report_id: int = 0, section_id: str = '',
            report_date: str = '', board_id: str = '', transition: Literal['', '提交', '通过', '退回', '发布'] = '') -> str:
        """生成用户确认卡。该工具只准备操作参数，实际执行由用户点击确认触发。"""
        if action in ('create_draft', 'sync_source', 'extract_viewpoints') and user['role'] not in ('admin', 'researcher'):
            return json.dumps({'error': '当前账号无权执行此操作'}, ensure_ascii=False)
        if action == 'report_transition' and not transition:
            return json.dumps({'error': '请明确要进行的研报流程操作'}, ensure_ascii=False)
        with SessionFactory() as s:
            account = current_account(s, user)
            if not account or not has_access(s, account, ACTION_PERMISSIONS[action]):
                return _dump({'error': '当前账号无权执行此操作'})
            if action == 'run_weekly_board':
                from weekly_boards import visible
                board = next((row for row in visible(s,account) if row.id == board_id),None)
                if not board:
                    return _dump({'error':'请先查找并确定有权访问的图表组'})
            if action == 'report_transition':
                query = select(Report).where(Report.deleted == 0)
                if report_id > 0:
                    query = query.where(Report.id == report_id)
                elif title.strip():
                    query = query.where(Report.title == title.strip())
                else:
                    return _dump({'error': '请明确研报编号或完整标题'})
                matches = [report for report in s.scalars(query) if manual.can_view(s, report, user)]
                if len(matches) != 1:
                    return _dump({'error': '请核对研报编号；仅可操作当前账号可见的研报'})
                if transition not in (engine.eligibility(s, matches[0], user) or []):
                    return _dump({'error': '当前账号或审批节点不允许此操作'})
                report_id = matches[0].id
        fields = {
            'create_draft': {'title': title[:120], 'commodity': commodity[:100],
                             'category': category[:100], 'author': author[:100], 'report_date': report_date[:10]},
            'sync_source': {'source': source[:100]},
            'extract_viewpoints': {'start_date': start_date[:10], 'end_date': end_date[:10], 'method': method},
            'insert_basket': {'report_id': report_id, 'title': title[:120], 'section_id': section_id[:100]},
            'run_weekly_board': {'board_id':board_id},
            'report_transition': {'report_id': report_id, 'title': title[:120], 'transition': transition},
        }
        return json.dumps({'action': action, 'parameters': fields[action], 'status': 'awaiting_confirmation'}, ensure_ascii=False)
    return run


def _find_weekly_boards(user):
    def run(keyword: str = '') -> str:
        """查找本人和同部门已共享的服务端周报图表组，仅返回访问入口。"""
        from weekly_boards import visible
        with SessionFactory() as session:
            account = current_account(session, user)
            if not account or not has_access(session, account, {'数据中心'}):
                return _dump({'error':'当前账号没有看板访问权限'})
            keyword_filter = keyword.strip().casefold()
            matches = [row for row in visible(session, account) if keyword_filter in row.name.casefold()]
            return json.dumps({'boards':[{'id':row.id,'name':row.name} for row in matches[:4]],
                               'count':len(matches)}, ensure_ascii=False)
    return run


def _registry(user) -> list[tuple[str, str, object]]:
    """(工具名, 描述, 执行函数)。描述就是给模型看的说明书，要写清何时该用。"""
    return [
        ('prepare_system_action', '用户明确要求实际操作时生成确认卡：create_draft 新建研报草稿、sync_source 立即同步已配置数据源、extract_viewpoints 按发布日期提取候选观点、insert_basket 把当前标签页的素材插入研报、report_transition 为指定研报准备提交、通过、退回或发布的确认卡（transition 必须填实际要求的动作）、run_weekly_board 为明确选定的服务端看板准备取数确认卡（board_id 来自 find_weekly_boards）。仅传用户提供的参数；日期用 YYYY-MM-DD；缺少的字段留空由用户确认。', _prepare_system_action(user)),
        ('find_weekly_boards', '用户想更新周报或打开看板时查找服务端图表组，返回入口。请用最短的品种或看板关键词查找。此工具不取数、不更新数据，也不写研报。', _find_weekly_boards(user)),
        ('list_report_skills', '发现平台内置和自定义的研报写作 Skill', _list_report_skills(user)),
        ('load_report_skill', '按ID加载已启用的 SKILL.md 方法和版本', _load_report_skill(user)),
        ('generate_report_with_skill', '对已有本人草稿调用 Skill 生成候选任务，待用户在编辑器核对保存', _generate_report_with_skill(user)),
        ('list_reports', '检索当前用户可见的研报列表，可按状态（草稿/研究复核/合规审核/待发布/已发布/已退回）或标题关键词过滤', _list_reports(user)),
        ('get_report', '读取一篇研报的完整章节结构与内容；要把草稿写入某章节前，必须先调用它获取 section_id 和 revision', _get_report(user)),
        ('search_indicators', '按关键词检索平台已入库的数据指标（来源+指标名），是取数前的入口', _search_indicators(user)),
        ('query_indicator', '取某来源某指标的时间序列与统计摘要，写品种观点时用真实数据支撑', _query_indicator(user)),
        ('list_commodities', '读取期货品种库（板块→品种→合约代码），对齐日度策略 01～06 板块', _list_commodities(user)),
        ('search_library', '按关键词检索资料库文档并返回正文摘要', _search_library(user)),
        ('save_chapter_draft', '保存本章候选任务，待用户在编辑器核对采用；不修改研报正文，仅限本人可编辑章节', _save_chapter_draft(user)),
    ]


def build_tools(user: dict):
    """按用户快照构建 LangChain 工具列表。user 是 {'id','name','role'} 标量字典。"""
    from langchain_core.tools import StructuredTool
    def guarded(name, run):
        @wraps(run)
        def invoke(*args, **kwargs):
            with SessionFactory() as s:
                account = current_account(s, user)
                if not account:
                    return _dump({'error': '账号已停用或角色已变化，请重新发起对话'})
                required = TOOL_PERMISSIONS.get(name)
                if required and not has_access(s, account, required):
                    return _dump({'error': '当前账号没有访问此功能的权限'})
            return run(*args, **kwargs)
        return invoke

    return [
        StructuredTool.from_function(func=guarded(name, run), name=name, description=description)
        for name, description, run in _registry(user)
    ]


def tool_catalog() -> list[dict]:
    """状态页用：不带用户上下文的工具清单（名称+描述）。"""
    return [{'name': name, 'description': description} for name, description, _ in _registry(
        {'id': 0, 'name': '占位', 'role': 'researcher'})]
