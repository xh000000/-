"""Shared research calendar and bounded CSV import."""
import asyncio
import csv
import datetime
import hashlib
import io
import json
import re
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.exc import IntegrityError

from db import AppSetting, Commodity, ResearchCalendarEvent
import shfe_calendar
from viewpoint import get_session

router = APIRouter(prefix='/api/research-calendar', tags=['research-calendar'])
CATEGORIES = ('数据公布', '交割', '交易所公告', '调研活动', '其他')
SYNC_PREFIX = 'research_calendar_shfe_'
STATUS_PREFIX = 'research_calendar_exchange_'
CHECK_PREFIX = 'research_calendar_availability_'
EXCHANGES = {
    'SHFE': ('上期所', shfe_calendar.OFFICIAL_PAGE),
    'INE': ('上期能源', 'https://www.ine.cn/'),
    'DCE': ('大商所', 'https://www.dce.com.cn/'),
    'CZCE': ('郑商所', 'https://www.czce.com.cn/'),
    'CFFEX': ('中金所', 'https://www.cffex.com.cn/'),
    'GFEX': ('广期所', 'https://www.gfex.com.cn/'),
}


def account(request, session, *, write=False):
    import app
    user = app.resolve_user(session, app._pick_token(request.cookies))
    if not user:
        raise app.ApiError(401, '请先登录')
    if write and user['role'] not in ('admin', 'researcher'):
        raise app.ApiError(403, '当前角色无权维护研究日历')
    return user


def day(value):
    parsed = datetime.date.fromisoformat(value or '')
    if parsed.isoformat() != value:
        raise ValueError('日期须为 YYYY-MM-DD')
    return parsed


def clean(row, commodities):
    if not isinstance(row, dict):
        raise ValueError('事件数据格式无效')
    fields = {}
    for key, limit in {'event_date': 10, 'category': 24, 'title': 200, 'source_url': 1200, 'notes': 1500}.items():
        value = row.get(key) or ''
        if not isinstance(value, str) or len(value.strip()) > limit:
            raise ValueError('字段格式或长度无效：' + key)
        fields[key] = value.strip()
    day(fields['event_date'])
    if not fields['title'] or fields['category'] not in CATEGORIES:
        raise ValueError('请填写标题，并选择有效事件类型')
    if fields['source_url']:
        url = fields['source_url']
        parsed = urlsplit(url)
        if parsed.scheme not in ('https', 'http') or not parsed.hostname or parsed.username or parsed.password or any(c.isspace() for c in url):
            raise ValueError('原文链接须为有效的 HTTP 或 HTTPS 地址')
    commodity = row.get('commodity_id') or str(row.get('commodity') or '').strip()
    fields['commodity_id'] = commodities.get(str(commodity)) if commodity else None
    if commodity and not fields['commodity_id']:
        raise ValueError('品种不存在或未启用')
    identity = [fields[k] for k in ('event_date', 'category', 'commodity_id', 'title')]
    fields['fingerprint'] = hashlib.sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()
    return fields


def commodity_index(session):
    rows = {item.id: item for item in session.scalars(select(Commodity))}
    result = {}
    for item in rows.values():
        parent = rows.get(item.parent_id)
        if item.enabled and parent and parent.enabled:
            result[str(item.id)] = result[item.name] = item.id
    return result


def csv_rows(raw):
    if not isinstance(raw, str) or len(raw) > 200000:
        raise ValueError('CSV 最多 20 万字符')
    try:
        reader = csv.DictReader(io.StringIO(raw.lstrip('\ufeff')), strict=True)
        required = {'event_date', 'category', 'title'}
        if not reader.fieldnames or not required.issubset(reader.fieldnames) or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError('CSV 须含 event_date、category、title 表头')
        rows = []
        for row in reader:
            if None in row or len(rows) >= 300:
                raise ValueError('CSV 列数有误，或超过 300 条事件')
            rows.append(row)
        if not rows:
            raise ValueError('CSV 没有可导入的事件')
        return rows
    except csv.Error as exc:
        raise ValueError('CSV 格式无效') from exc


@router.get('')
def list_events(request: Request, start: str, end: str, commodity_id: int | None = None,
                exchange: str = '', session=Depends(get_session)):
    user = account(request, session)
    span = (day(end) - day(start)).days
    if not 0 <= span <= 366:
        raise ValueError('查询区间最多 367 天，结束日期不得早于开始日期')
    exchange = exchange.strip().upper()
    if exchange and exchange not in EXCHANGES:
        raise ValueError('请选择有效的交易所')
    legacy_exchange = case(
        (and_(ResearchCalendarEvent.owner_id == 0, ResearchCalendarEvent.source_url == shfe_calendar.OFFICIAL_PAGE), 'SHFE'),
        else_=None,
    )
    event_exchange = func.coalesce(func.nullif(ResearchCalendarEvent.exchange, ''), legacy_exchange,
                                   func.nullif(func.upper(Commodity.exchange), ''), '')
    query = select(ResearchCalendarEvent, event_exchange).outerjoin(
        Commodity, ResearchCalendarEvent.commodity_id == Commodity.id
    ).where(ResearchCalendarEvent.event_date.between(start, end))
    if exchange:
        query = query.where(event_exchange == exchange)
    if commodity_id:
        query = query.where(or_(ResearchCalendarEvent.commodity_id == commodity_id, ResearchCalendarEvent.commodity_id.is_(None)))
    rows = list(session.execute(query.order_by(ResearchCalendarEvent.event_date, ResearchCalendarEvent.id).limit(1001)))
    items = []
    for row, resolved_exchange in rows[:1000]:
        item = row.to_dict()
        item.pop('fingerprint', None)
        item['exchange'] = resolved_exchange
        item['official'] = row.owner_id == 0
        item['can_delete'] = not item['official'] and (user['role'] == 'admin' or
                             (user['role'] == 'researcher' and row.owner_id == user['id']))
        items.append(item)
    times = []
    if start[:7] == end[:7]:
        month = start[:7]
        if not exchange or exchange == 'SHFE':
            legacy = session.get(AppSetting, SYNC_PREFIX + month)
            if legacy:
                times.append(legacy.value)
        for code in shfe_calendar.SOURCES:
            if not exchange or code == exchange:
                setting = session.get(AppSetting, STATUS_PREFIX + code + ':' + month)
                if setting:
                    times.append(json.loads(setting.value).get('last_success', ''))
    return {'items': items, 'truncated': len(rows) > 1000, 'last_sync_at': max(times, default=''),
            'sync_exchanges': list(shfe_calendar.SOURCES)}


@router.post('')
async def save_events(request: Request, session=Depends(get_session)):
    import app
    user = account(request, session, write=True)
    data = await app.payload(request)
    incoming = csv_rows(data['csv']) if 'csv' in data else [data]
    commodities = commodity_index(session)
    rows = []
    for index, row in enumerate(incoming, 1):
        try:
            rows.append(clean(row, commodities))
        except ValueError as exc:
            raise ValueError(f'第 {index} 条事件：{exc}') from exc
    added = 0
    for fields in rows:
        try:
            with session.begin_nested():
                session.add(ResearchCalendarEvent(**fields, owner_id=user['id']))
                session.flush()
            added += 1
        except IntegrityError:
            exists = session.scalar(select(ResearchCalendarEvent.id).where(ResearchCalendarEvent.fingerprint == fields['fingerprint']))
            if not exists:
                raise
    session.commit()
    return {'added': added, 'skipped': len(rows) - added}


def checked_year(value):
    if type(value) is not int or not 2000 <= value <= 2100:
        raise ValueError('年份须在 2000 至 2100 之间')
    return value


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')


async def fetch_sources(year, codes=None):
    codes = list(shfe_calendar.SOURCES) if codes is None else codes
    values = await asyncio.gather(*(run_in_threadpool(shfe_calendar.fetch, year, code) for code in codes),
                                  return_exceptions=True)
    return dict(zip(codes, values))


def covered_months(rows, exchange, year):
    if not isinstance(rows, list) or not rows or len(rows) > 2000 or any(not isinstance(row, dict) for row in rows):
        raise ValueError('官方日历格式无法识别或文件为空')
    relevant = [row for row in rows if row.get('exchangeGroupId') == exchange.lower() and row.get('lang') == 'cn']
    if not relevant:
        raise ValueError('年度文件没有该交易所的记录')
    months = set()
    for row in relevant:
        raw = row.get('tradeDate')
        if not isinstance(raw, str) or not re.fullmatch(r'[0-9]{8}', raw):
            raise ValueError('官方日期格式无法识别')
        date = datetime.datetime.strptime(raw, '%Y%m%d').date()
        if date.year == year and any(row.get(key) for key in shfe_calendar.EVENT_FIELDS):
            months.add(date.isoformat()[:7])
    return months


@router.get('/coverage')
def coverage(request: Request, year: int, session=Depends(get_session)):
    account(request, session)
    checked_year(year)
    months = [f'{year}-{m:02d}' for m in range(1, 13)]
    rows = session.execute(select(
        ResearchCalendarEvent.exchange, ResearchCalendarEvent.source_url,
        func.substr(ResearchCalendarEvent.event_date, 1, 7), func.count(),
    ).where(ResearchCalendarEvent.owner_id == 0,
            ResearchCalendarEvent.event_date.between(f'{year}-01-01', f'{year}-12-31'))
      .group_by(ResearchCalendarEvent.exchange, ResearchCalendarEvent.source_url,
                func.substr(ResearchCalendarEvent.event_date, 1, 7)))
    counts = {}
    for exchange, url, month, count in rows:
        if not exchange and url == shfe_calendar.OFFICIAL_PAGE:
            exchange = 'SHFE'
        if exchange:
            counts[(exchange, month)] = counts.get((exchange, month), 0) + count
    keys = [CHECK_PREFIX + str(year), *[STATUS_PREFIX + code + ':' + month for code in shfe_calendar.SOURCES for month in months]]
    settings = {row.key: json.loads(row.value) for row in session.scalars(select(AppSetting).where(AppSetting.key.in_(keys)))}
    check = settings.get(CHECK_PREFIX + str(year), {})
    result = []
    for month in months:
        detail = {}
        for code in EXCHANGES:
            status = settings.get(STATUS_PREFIX + code + ':' + month, {})
            source = check.get('sources', {}).get(code, {})
            availability = ('unsupported' if code not in shfe_calendar.SOURCES else 'unchecked')
            if source:
                availability = ('failed' if source['status'] == 'failed' else
                                'available' if month in source['months'] else 'not_found')
            detail[code] = {**status, 'availability': availability, 'count': counts.get((code, month), 0)}
        result.append({'month': month, 'exchanges': detail})
    return {'rows': result, 'checked_at': check.get('checked_at', ''),
            'exchanges': [{'code': code, 'name': name, 'url': url} for code, (name, url) in EXCHANGES.items()]}


@router.post('/coverage/check')
async def check_coverage(request: Request, session=Depends(get_session)):
    import app
    account(request, session, write=True)
    year = checked_year((await app.payload(request)).get('year'))
    data = await fetch_sources(year)
    sources = {}
    for code, rows in data.items():
        try:
            if isinstance(rows, BaseException):
                raise ValueError('读取失败')
            sources[code] = {'status': 'ok', 'months': sorted(covered_months(rows, code, year))}
        except ValueError:
            sources[code] = {'status': 'failed', 'months': []}
    checked = {'checked_at': utc_now(), 'sources': sources}
    session.merge(AppSetting(key=CHECK_PREFIX + str(year), value=json.dumps(checked)))
    session.commit()
    return checked


def reconcile(session, code, month, records):
    exchange_match = ResearchCalendarEvent.exchange == code
    if code == 'SHFE':
        exchange_match = or_(exchange_match, and_(or_(ResearchCalendarEvent.exchange == '', ResearchCalendarEvent.exchange.is_(None)),
                                                   ResearchCalendarEvent.source_url == shfe_calendar.OFFICIAL_PAGE))
    existing = {row.fingerprint: row for row in session.scalars(select(ResearchCalendarEvent).where(
        ResearchCalendarEvent.owner_id == 0, exchange_match,
        ResearchCalendarEvent.event_date.between(month + '-01', month + '-31')))}
    added = updated = 0
    for key, data in records.items():
        prior = existing.pop(key, None)
        if prior is None:
            session.add(ResearchCalendarEvent(**data, owner_id=0))
            added += 1
        elif any(getattr(prior, field) != value for field, value in data.items()):
            for field, value in data.items():
                setattr(prior, field, value)
            updated += 1
    for row in existing.values():
        session.delete(row)
    return {'added': added, 'updated': updated, 'removed': len(existing),
            'unchanged': len(records) - added - updated}


@router.post('/sync')
async def sync_official(request: Request, session=Depends(get_session)):
    import app
    account(request, session, write=True)
    payload = await app.payload(request)
    month = payload.get('month')
    if not isinstance(month, str) or not re.fullmatch(r'[0-9]{4}-(0[1-9]|1[0-2])', month):
        raise ValueError('请选择有效的同步月份')
    year = checked_year(int(month[:4]))
    code = payload.get('exchange', '')
    if not isinstance(code, str) or (code and code not in EXCHANGES):
        raise ValueError('请选择有效的交易所')
    if code and code not in shfe_calendar.SOURCES:
        raise app.ApiError(400, EXCHANGES[code][0] + '尚未接入官方交割日历同步')
    raw = await fetch_sources(year, [code] if code else None)
    eligible = set(commodity_index(session).values())
    maps = {code: {} for code in shfe_calendar.SOURCES}
    for item in session.scalars(select(Commodity).where(Commodity.exchange.in_(list(maps)))):
        if item.id in eligible:
            maps[item.exchange].update({code: item.id for code in re.split(r'[/,，、\s]+', (item.code or '').upper()) if code})
    at = utc_now()
    totals = dict.fromkeys(('added', 'updated', 'removed', 'unchanged'), 0)
    sources = {}
    for code, data in raw.items():
        key = STATUS_PREFIX + code + ':' + month
        old = session.get(AppSetting, key)
        status = json.loads(old.value) if old else {}
        status.update({'attempted_at': at, 'status': 'failed', 'unmapped': []})
        try:
            if isinstance(data, BaseException):
                raise ValueError('无法读取交易所年度日历')
            if month not in covered_months(data, code, year):
                status.update({'status': 'not_found', 'message': '官方年度文件未列出该月交割事项'})
            else:
                records, unmapped = shfe_calendar.parse(data, month, maps[code], code)
                stats = reconcile(session, code, month, records)
                for name, value in stats.items():
                    totals[name] += value
                status.update({'status': 'partial' if unmapped else 'synced', 'message': '', 'last_success': at, 'unmapped': unmapped})
        except ValueError as exc:
            status['message'] = str(exc)
        sources[code] = status
        session.merge(AppSetting(key=key, value=json.dumps(status, ensure_ascii=False)))
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise app.ApiError(409, '该月份正在同步，请刷新后重试') from exc
    return {**totals, 'sources': sources}


@router.post('/delete')
async def delete_event(request: Request, session=Depends(get_session)):
    import app
    user = account(request, session, write=True)
    data = await app.payload(request)
    row = session.get(ResearchCalendarEvent, int(data.get('id') or 0))
    if not row:
        raise app.ApiError(404, '研究事件不存在')
    if row.owner_id == 0:
        raise app.ApiError(403, '官方事件请通过重新同步更新')
    if user['role'] != 'admin' and row.owner_id != user['id']:
        raise app.ApiError(403, '只能移除本人登记的事件')
    session.delete(row)
    session.commit()
    return {'ok': True}
