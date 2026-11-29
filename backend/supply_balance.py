"""Monthly commodity supply and demand assumptions with versioned updates."""
import datetime
import json
import re
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, Request
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from db import SupplyBalance
from research_calendar import account, commodity_index
from viewpoint import get_session

router = APIRouter(prefix='/api/supply-balances', tags=['supply-balances'])
REQUIRED = ('opening_stock', 'production', 'imports', 'consumption', 'exports')


def clean_period(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', value):
        raise ValueError('月份须为 YYYY-MM')
    datetime.date.fromisoformat(value + '-01')
    return value


def quantity(raw, field, *, optional=False):
    if optional and raw in (None, ''):
        return None
    if not isinstance(raw, (str, int, float)) or isinstance(raw, bool):
        raise ValueError('请填写有效数量：' + field)
    value = str(raw).strip()
    if not re.fullmatch(r'\d{1,12}(?:\.\d{1,6})?', value):
        raise ValueError('数量须为非负数，最多 12 位整数及 6 位小数：' + field)
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError('数量无效：' + field) from exc
    return number


def clean_content(data):
    fields = {}
    for key, limit in (('unit', 30), ('source', 300), ('notes', 800)):
        value = data.get(key, '')
        if not isinstance(value, str) or len(value.strip()) > limit or (key != 'notes' and not value.strip()):
            raise ValueError('请填写单位和来源，且字段长度不得超限')
        fields[key] = value.strip()
    quantities = {key: quantity(data.get(key), key) for key in REQUIRED}
    recorded = quantity(data.get('closing_stock'), 'closing_stock', optional=True)
    expected = (quantities['opening_stock'] + quantities['production'] + quantities['imports']
                - quantities['consumption'] - quantities['exports'])
    fields.update({key: str(value) for key, value in quantities.items()})
    fields['closing_stock'] = str(recorded) if recorded is not None else None
    fields['expected_closing'] = str(expected)
    fields['difference'] = str(recorded - expected) if recorded is not None else None
    return fields


def output(row, user):
    return {'id': row.id, 'period': row.period, 'kind': row.kind, 'revision': row.revision,
            'can_edit': user['role'] == 'admin' or (user['role'] == 'researcher' and user['id'] == row.owner_id),
            **json.loads(row.content)}


@router.get('')
def list_balances(request: Request, commodity_id: int, year: int, session=Depends(get_session)):
    user = account(request, session)
    if not 1900 <= year <= 2200:
        raise ValueError('年份须在 1900 至 2200 之间')
    rows = session.scalars(select(SupplyBalance).where(
        SupplyBalance.commodity_id == commodity_id,
        SupplyBalance.period.between(f'{year}-01', f'{year}-12'),
    ).order_by(SupplyBalance.period, SupplyBalance.kind))
    return {'items': [output(row, user) for row in rows]}


def owned_row(session, data, user):
    import app
    row = session.get(SupplyBalance, int(data.get('id') or 0))
    if not row:
        raise app.ApiError(404, '平衡表记录不存在')
    if user['role'] != 'admin' and row.owner_id != user['id']:
        raise app.ApiError(403, '只能维护本人登记的记录')
    return row


@router.post('')
async def save_balance(request: Request, session=Depends(get_session)):
    import app
    user = account(request, session, write=True)
    data = await app.payload(request)
    commodity = int(data.get('commodity_id') or 0)
    if commodity not in commodity_index(session).values():
        raise ValueError('请选择已启用的研究品种')
    period = clean_period(data.get('period'))
    if not 1900 <= int(period[:4]) <= 2200:
        raise ValueError('年份须在 1900 至 2200 之间')
    kind = data.get('kind')
    if kind not in ('actual', 'forecast'):
        raise ValueError('记录类型须为实际值或预测值')
    content = json.dumps(clean_content(data), ensure_ascii=False)
    try:
        if data.get('id'):
            row = owned_row(session, data, user)
            if (row.commodity_id, row.period, row.kind) != (commodity, period, kind):
                raise ValueError('已有记录不可更改品种、月份或类型')
            revision = int(data.get('revision') or 0)
            result = session.execute(update(SupplyBalance).where(
                SupplyBalance.id == row.id, SupplyBalance.revision == revision
            ).values(content=content, revision=revision + 1))
            if result.rowcount != 1:
                raise app.ApiError(409, '记录已更新，请刷新后再修改')
        else:
            row = SupplyBalance(commodity_id=commodity, period=period, kind=kind, content=content, owner_id=user['id'])
            session.add(row)
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise app.ApiError(409, '同品种、月份和类型已有记录，请打开已有记录更新') from exc
    return output(row, user)


@router.post('/delete')
async def delete_balance(request: Request, session=Depends(get_session)):
    import app
    user = account(request, session, write=True)
    data = await app.payload(request)
    row = owned_row(session, data, user)
    result = session.execute(delete(SupplyBalance).where(
        SupplyBalance.id == row.id, SupplyBalance.revision == int(data.get('revision') or 0)))
    if result.rowcount != 1:
        raise app.ApiError(409, '记录已更新，请刷新后再移除')
    session.commit()
    return {'ok': True}
