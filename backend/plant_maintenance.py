"""Commodity plant outages and monthly production impact."""
import calendar
import datetime
import hashlib
import json
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, Request
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from db import Commodity, PlantMaintenance
from research_calendar import account, commodity_index, day
from supply_balance import clean_period, quantity
from viewpoint import get_session

router = APIRouter(prefix='/api/plant-maintenance', tags=['plant-maintenance'])
PRECISION = Decimal('0.000001')


def clean(data):
    content = {}
    for key, limit in (('facility', 140), ('source', 300), ('notes', 650)):
        value = data.get(key, '')
        if not isinstance(value, str) or len(value.strip()) > limit or (key != 'notes' and not value.strip()):
            raise ValueError('请填写装置名称和数据来源，并检查字段长度')
        content[key] = value.strip()
    content['kind'] = data.get('kind')
    if content['kind'] not in ('planned', 'confirmed'):
        raise ValueError('请选择计划检修或已确认')
    for key, label in (('capacity', '年产能'), ('normal_rate', '正常开工率'), ('cut_rate', '检修减产比例')):
        value = quantity(data.get(key), label)
        if value <= 0 or (key != 'capacity' and value > 100):
            raise ValueError(label + ('须大于 0' if key == 'capacity' else '须大于 0 且不超过 100'))
        content[key] = str(value)
    start, restart = day(data.get('start_date')), day(data.get('restart_date'))
    if not 1 <= (restart - start).days <= 730:
        raise ValueError('复产日应晚于检修首日，检修区间最多 730 天')
    facility = ' '.join(content['facility'].casefold().split())
    return {'facility_key': hashlib.sha256(facility.encode()).hexdigest(),
            'start_date': start.isoformat(), 'restart_date': restart.isoformat(),
            'content': json.dumps(content, ensure_ascii=False)}


def month_bounds(period):
    year, month = map(int, clean_period(period).split('-'))
    if not 1900 <= year <= 2200:
        raise ValueError('年份须在 1900 至 2200 之间')
    start = datetime.date(year, month, 1)
    return start, start + datetime.timedelta(days=calendar.monthrange(year, month)[1])


def impact(content, start, restart, month_start, month_end):
    days = max(0, (min(restart, month_end) - max(start, month_start)).days)
    amount = (Decimal(content['capacity']) * days * Decimal(content['normal_rate']) *
              Decimal(content['cut_rate']) / Decimal(3650000))
    return days, amount.quantize(PRECISION, rounding=ROUND_HALF_UP)


def output(row, user, bounds=None):
    content = json.loads(row.content)
    item = {'id': row.id, 'revision': row.revision, 'start_date': row.start_date,
            'restart_date': row.restart_date, **content,
            'can_edit': user['role'] == 'admin' or (user['role'] == 'researcher' and row.owner_id == user['id'])}
    if bounds:
        days, impact_amount = impact(content, day(row.start_date), day(row.restart_date), *bounds)
        item.update(month_days=days, impact=format(impact_amount, 'f'))
    return item


@router.get('')
def list_maintenance(request: Request, commodity_id: int, period: str, session=Depends(get_session)):
    user = account(request, session)
    bounds = month_bounds(period)
    begin, end = (value.isoformat() for value in bounds)
    rows = list(session.scalars(select(PlantMaintenance).where(
        PlantMaintenance.commodity_id == commodity_id,
        PlantMaintenance.start_date < end, PlantMaintenance.restart_date > begin,
    ).order_by(PlantMaintenance.start_date, PlantMaintenance.id).limit(1001)))
    items = [output(row, user, bounds) for row in rows[:1000]]
    totals = {kind: format(sum((Decimal(item['impact']) for item in items if item['kind'] == kind), Decimal(0)), 'f')
              for kind in ('planned', 'confirmed')}
    return {'items': items, 'totals': totals, 'truncated': len(rows) > 1000}


def owned(session, identifier, user):
    import app
    row = session.get(PlantMaintenance, int(identifier or 0))
    if not row:
        raise app.ApiError(404, '装置检修记录不存在')
    if user['role'] != 'admin' and row.owner_id != user['id']:
        raise app.ApiError(403, '只能维护本人登记的记录')
    return row


@router.post('')
async def save_maintenance(request: Request, session=Depends(get_session)):
    import app
    user = account(request, session, write=True)
    data = await app.payload(request)
    commodity = int(data.get('commodity_id') or 0)
    if commodity not in commodity_index(session).values():
        raise ValueError('请选择已启用的研究品种')
    fields = clean(data)
    row = owned(session, data['id'], user) if data.get('id') else None
    if row is not None and row.commodity_id != commodity:
        raise ValueError('已有记录不可更换品种')
    # Serialize overlap checks for this commodity, including simultaneous inserts.
    session.execute(update(Commodity).where(Commodity.id == commodity).values(id=Commodity.id))
    overlap = select(PlantMaintenance.id).where(
        PlantMaintenance.commodity_id == commodity, PlantMaintenance.facility_key == fields['facility_key'],
        PlantMaintenance.start_date < fields['restart_date'], PlantMaintenance.restart_date > fields['start_date'],
    )
    if row is not None:
        overlap = overlap.where(PlantMaintenance.id != row.id)
    if session.scalar(overlap.limit(1)):
        raise app.ApiError(409, '同一装置的检修区间已存在重叠，请更新已有记录')
    try:
        if row is not None:
            revision = int(data.get('revision') or 0)
            result = session.execute(update(PlantMaintenance).where(
                PlantMaintenance.id == row.id, PlantMaintenance.revision == revision
            ).values(**fields, revision=revision + 1))
            if result.rowcount != 1:
                raise app.ApiError(409, '记录已更新，请刷新后再修改')
        else:
            row = PlantMaintenance(commodity_id=commodity, owner_id=user['id'], **fields)
            session.add(row)
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise app.ApiError(409, '该装置已有同日检修记录') from exc
    return output(row, user)


@router.post('/delete')
async def delete_maintenance(request: Request, session=Depends(get_session)):
    import app
    user = account(request, session, write=True)
    data = await app.payload(request)
    row = owned(session, data.get('id'), user)
    result = session.execute(delete(PlantMaintenance).where(
        PlantMaintenance.id == row.id, PlantMaintenance.revision == int(data.get('revision') or 0)))
    if result.rowcount != 1:
        raise app.ApiError(409, '记录已更新，请刷新后再移除')
    session.commit()
    return {'ok': True}
