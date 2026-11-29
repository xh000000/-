"""Account-owned research boards with optional department read access."""
import datetime
import json
import math
import re

from fastapi import APIRouter, Depends, Request, Query
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from db import WeeklyBoard, WeeklyBoardRun, get_session
from datasource import series as read_series
from agent.tools import has_access
from research_calendar import account, day

router = APIRouter(prefix='/api/weekly-boards', tags=['weekly-boards'])


def identity(request, session):
    user = account(request, session)
    if not has_access(session, user, {'数据中心'}):
        import app
        raise app.ApiError(403, '当前账号没有数据中心权限')
    return user


def visible(session, user):
    condition = WeeklyBoard.owner_id == user.id
    if user.dept_id:
        condition = or_(condition, WeeklyBoard.shared_department == user.dept_id)
    return session.scalars(select(WeeklyBoard).where(condition).order_by(WeeklyBoard.name, WeeklyBoard.id)).all()


def output(row, user):
    return {**json.loads(row.content), 'id':row.id, 'name':row.name, 'revision':row.revision,
            'shared':bool(row.shared_department), 'can_edit':row.owner_id == user.id}


def validate(body):
    name = str(body.get('name') or '').strip()
    series, baseline, rules = body.get('series'), body.get('baseline'), body.get('rules', {})
    lookback = body.get('lookback')
    if not 1 <= len(name) <= 60 or lookback not in (30, 90, 365) or not isinstance(series, list) or not 2 <= len(series) <= 4:
        raise ValueError('图表组须包含名称、滚动区间和 2 至 4 个指标')
    keys = set()
    for item in series:
        if not isinstance(item, dict) or any(not isinstance(item.get(k), str) or len(item[k]) > 200 for k in ('source','indicator','unit')) or not item['source'] or not item['indicator']:
            raise ValueError('指标来源、名称或单位无效')
        keys.add(json.dumps([item['source'],item['indicator'],item['unit']], ensure_ascii=False, separators=(',',':')))
    if len(keys) != len(series) or not isinstance(baseline, dict) or not isinstance(rules, dict) or not set(rules) <= keys:
        raise ValueError('重复指标或无效的异动规则、基准')
    def finite(value):
        return type(value) in (int, float) and math.isfinite(value)
    for rule in rules.values():
        if (not isinstance(rule, dict) or not set(rule) <= {'min','max','percent'}
                or any(not finite(v) for v in rule.values()) or rule.get('percent', 1) <= 0
                or rule.get('min', -math.inf) >= rule.get('max', math.inf)):
            raise ValueError('异动阈值无效')
    bounds = baseline.get('range')
    references = baseline.get('series')
    if not isinstance(bounds, list) or len(bounds) != 2 or day(bounds[1]) < day(bounds[0]) or not isinstance(references, list) or len(references) != len(keys):
        raise ValueError('基准日期或序列无效')
    seen = set()
    for ref in references:
        if not isinstance(ref, dict) or not isinstance(ref.get('key'), str) or ref['key'] not in keys or ref['key'] in seen:
            raise ValueError('基准序列与看板指标不匹配')
        seen.add(ref['key'])
        samples = ref.get('samples')
        if not isinstance(samples, list) or not 1 <= len(samples) <= 365:
            raise ValueError('基准须有 1 至 365 条有效记录')
        previous = ''
        for sample in samples:
            if (not isinstance(sample, list) or len(sample) != 2 or not isinstance(sample[0], str)
                    or not bounds[0] <= sample[0] <= bounds[1] or sample[0] <= previous or not finite(sample[1])):
                raise ValueError('基准样本无效')
            day(sample[0])
            previous = sample[0]
    layout = body.get('layout','overlay')
    formula = body.get('formula','')
    if layout not in ('overlay','individual') or formula not in ('','difference','ratio'):
        raise ValueError('布局或公式类型无效')
    if formula == 'difference' and (not series[0]['unit'] or series[0]['unit'] != series[1]['unit']):
        raise ValueError('差值公式需要前两条指标具有相同单位')
    content = json.dumps({'series':series,'baseline':baseline,'lookback':lookback,'rules':rules,'layout':layout,'formula':formula},ensure_ascii=False,allow_nan=False)
    if len(content) > 100000:
        raise ValueError('图表组数据过大')
    return name, content


@router.get('')
def list_boards(request: Request, session=Depends(get_session)):
    user = identity(request, session)
    boards = visible(session,user)
    dates = dict(session.execute(select(WeeklyBoardRun.board_id,func.max(WeeklyBoardRun.executed_at))
        .where(WeeklyBoardRun.board_id.in_([board.id for board in boards]),WeeklyBoardRun.actor_id==user.id)
        .group_by(WeeklyBoardRun.board_id)).all())
    return {'items':[{**output(row,user),'last_run_at':dates.get(row.id)} for row in boards],
            'can_share':bool(user.dept_id)}


@router.post('')
async def save_board(request: Request, session=Depends(get_session)):
    import app
    user = identity(request, session)
    body = await app.payload(request)
    key = body.get('id', '')
    if not isinstance(key,str) or not re.fullmatch(r'[a-zA-Z0-9-]{1,60}',key):
        raise ValueError('图表组编号无效')
    name, content = validate(body)
    shared = body.get('shared') is True
    if shared and not user.dept_id:
        raise app.ApiError(403,'请先设置账号所属部门')
    existing = session.get(WeeklyBoard,key)
    values = {'name':name,'content':content,'shared_department':user.dept_id if shared else None}
    if existing is None:
        if body.get('revision'):
            raise app.ApiError(409,'图表组已移除')
        if len(visible(session,user)) >= 60:
            raise ValueError('可见图表组已达到 60 项')
        session.add(WeeklyBoard(id=key,owner_id=user.id,revision=1,**values))
    else:
        if existing.owner_id != user.id:
            raise app.ApiError(403,'只有图表组创建者可以修改')
        changed = session.execute(update(WeeklyBoard).where(WeeklyBoard.id==key,WeeklyBoard.owner_id==user.id,
            WeeklyBoard.revision==body.get('revision')).values(**values,revision=WeeklyBoard.revision+1)).rowcount
        if not changed:
            raise app.ApiError(409,'图表组已更新，请重新加载')
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise app.ApiError(409,'图表组已存在，请重新加载')
    return output(session.get(WeeklyBoard,key),user)


@router.post('/delete')
async def remove_board(request: Request, session=Depends(get_session)):
    import app
    user = identity(request, session)
    body = await app.payload(request)
    changed = session.execute(delete(WeeklyBoard).where(WeeklyBoard.id==body.get('id'),
        WeeklyBoard.owner_id==user.id,WeeklyBoard.revision==body.get('revision'))).rowcount
    if not changed:
        raise app.ApiError(409,'图表组已变更，或当前账号无权移除')
    session.commit()
    return {'ok':True}


def board_run(session, board, user):
    settings = json.loads(board.content)
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()
    start = today - datetime.timedelta(days=settings['lookback'] - 1)
    baselines = {entry['key']:dict(entry['samples']) for entry in settings['baseline']['series']}
    results, values_by_series = [], []
    for item in settings['series']:
        key = json.dumps([item['source'],item['indicator'],item['unit']],ensure_ascii=False,separators=(',',':'))
        old = baselines.get(key,{})
        values, conflicts = {}, set()
        provenance = set()
        try:
            with session.begin_nested():
                points = read_series(session,item['source'],item['indicator'],start.isoformat(),
                    (today+datetime.timedelta(days=1)).isoformat())['points']
        except SQLAlchemyError:
            results.append({**item,'samples':[],'latest':'','count':0,'conflicts':0,
                'missing':0,'revised':0,'hits':[],'error':'数据读取失败'})
            values_by_series.append({})
            continue
        for point in points:
            observed = point['date'][:10]
            value = point['value']
            if point['unit'] != item['unit'] or not start.isoformat() <= observed <= today.isoformat() or value is None or not math.isfinite(value):
                continue
            provenance.add(str(point.get('uploaded_by') or '未记录'))
            if observed in values and values[observed] != value:
                conflicts.add(observed)
            values[observed] = value
        values = {key:value for key,value in sorted(values.items()) if key not in conflicts}
        values_by_series.append(values)
        rule = settings['rules'].get(key,{})
        previous = None
        cutoff = max(old,default='')
        hits = []
        for observed, value in values.items():
            if previous is not None and observed > cutoff:
                percent = (value-previous)/abs(previous)*100 if previous else None
                reasons = []
                if 'min' in rule and value < rule['min'] <= previous:
                    reasons.append('跌破下限')
                if 'max' in rule and value > rule['max'] >= previous:
                    reasons.append('突破上限')
                if 'percent' in rule and percent is not None and abs(percent) >= rule['percent']:
                    reasons.append('变化幅度达到阈值')
                if reasons:
                    hits.append({'date':observed,'value':value,'previous':previous,'reasons':reasons})
            previous = value
        results.append({'source':item['source'],'indicator':item['indicator'],'unit':item['unit'],
            'samples':list(values.items()),'latest':max(values,default=''),'count':len(values),'conflicts':len(conflicts),
            'missing':sum(start.isoformat() <= date <= today.isoformat() and date not in values for date in old),
            'revised':sum(date in values and values[date] != value for date,value in old.items()),'hits':hits,
            'missing_dates':[date for date in old if start.isoformat() <= date <= today.isoformat() and date not in values],
            'conflict_dates':sorted(conflicts), 'ingestion_labels':sorted(provenance),
            'data_nature':'sample' if re.search(r'模拟|合成数据|样例|示例|synthetic|\bdemo\b',item['source'] + ' ' + ' '.join(provenance),re.I) else 'unverified',
            'completeness':'unknown','frequency':'unknown'})
    formula = settings.get('formula','')
    computed = []
    if formula:
        left,right = values_by_series[:2]
        for date in sorted(left.keys() & right.keys()):
            if formula == 'ratio' and not right[date]:
                continue
            value = left[date]-right[date] if formula == 'difference' else left[date]/right[date]
            if math.isfinite(value):
                computed.append([date,value])
    payload = {'name':board.name,'range':[start.isoformat(),today.isoformat()],'series':results,
               'formula':formula,'computed':computed,'settings':settings}
    row = WeeklyBoardRun(board_id=board.id,actor_id=user.id,revision=board.revision,
        executed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        content=json.dumps(payload,ensure_ascii=False,allow_nan=False))
    session.add(row)
    session.commit()
    return run_output(row)


def run_output(row):
    return {**json.loads(row.content),'id':row.id,'board_id':row.board_id,'revision':row.revision,
            'executed_at':row.executed_at}


@router.post('/run')
async def run_board(request: Request, session=Depends(get_session)):
    import app
    user = identity(request,session)
    body = await app.payload(request)
    board = next((row for row in visible(session,user) if row.id == body.get('id')),None)
    if not board:
        raise app.ApiError(404,'看板不存在或无权访问')
    if board.revision != body.get('revision'):
        raise app.ApiError(409,'看板已修改，请刷新后重新取数')
    return board_run(session,board,user)


@router.get('/runs')
def run_history(request: Request, session=Depends(get_session), board_id: str = '',
                start_date: str = '', end_date: str = '', run_id: int = Query(default=0, ge=0),
                limit: int = Query(default=30, ge=1, le=100), offset: int = Query(default=0, ge=0)):
    user = identity(request,session)
    ids = [row.id for row in visible(session,user)]
    if board_id and board_id not in ids:
        import app
        raise app.ApiError(404,'看板不存在或无权访问')
    conditions = [WeeklyBoardRun.board_id.in_([board_id] if board_id else ids), WeeklyBoardRun.actor_id==user.id]
    if run_id:
        conditions.append(WeeklyBoardRun.id==run_id)
    if start_date and end_date and day(start_date) > day(end_date):
        raise ValueError('开始日期不能晚于结束日期')
    zone = datetime.timezone(datetime.timedelta(hours=8))
    def utc_boundary(value, delta=0):
        local = datetime.datetime.combine(day(value) + datetime.timedelta(days=delta),datetime.time.min,tzinfo=zone)
        return local.astimezone(datetime.timezone.utc).isoformat(timespec='seconds')
    if start_date:
        conditions.append(WeeklyBoardRun.executed_at >= utc_boundary(start_date))
    if end_date:
        conditions.append(WeeklyBoardRun.executed_at < utc_boundary(end_date,1))
    total = session.scalar(select(func.count()).select_from(WeeklyBoardRun).where(*conditions))
    rows = session.scalars(select(WeeklyBoardRun).where(*conditions)
        .order_by(WeeklyBoardRun.id.desc()).offset(offset).limit(limit))
    return {'items':[run_output(row) for row in rows],'total':total,'limit':limit,'offset':offset}


def assistant_context(session, user, context):
    """Revalidate linked data before supplying compact evidence to the model."""
    from agent.tools import current_account
    from db import Report
    import manual_engine as manual

    account = current_account(session,user)
    if not account:
        return ''
    verified = {}
    run_id = context.get('run_id')
    if type(run_id) is int and run_id > 0 and has_access(session,account,{'数据中心'}):
        run = session.get(WeeklyBoardRun,run_id)
        if run and run.actor_id == account.id and any(board.id == run.board_id for board in visible(session,account)):
            payload = json.loads(run.content)
            verified['取数回执'] = {'id':run.id,'range':payload['range'],'series':[
                {key:item[key] for key in ('source','indicator','unit','latest','count','missing','revised')}
                | {'recent_samples':item['samples'][-3:],'hit_count':len(item['hits']),
                   'data_nature':item.get('data_nature','unverified'),'completeness':'unknown',
                   'error':item.get('error',''),'ingestion_labels':item.get('ingestion_labels',[])}
                for item in payload['series']
            ]}
    report_id = context.get('report_id')
    if type(report_id) is int and report_id > 0 and has_access(session,account,{'研报中心'}):
        report = session.get(Report,report_id)
        if report and report.document and manual.can_view(session,report,user) and manual.editable(report):
            section_id = context.get('section_id')
            sections = json.loads(report.document)['sections']
            editable = [item['id'] for item in sections if manual.section_allowed(report,user,item)]
            if editable and (not section_id or section_id in editable):
                verified['可编辑草稿'] = {'id':report.id,'section_id':section_id if section_id in editable else None}
    if not verified:
        return ''
    return ('\n\n[系统核验的参考上下文，仅用于用户本次明确请求；不得自动保存、提交或发布]\n'
            + json.dumps(verified, ensure_ascii=False))
