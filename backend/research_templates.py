"""Private, commodity-specific research presets."""
import hashlib
import json

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from db import ResearchTemplate
from research_calendar import account, commodity_index
from viewpoint import get_session

router = APIRouter(prefix='/api/research-templates', tags=['research-templates'])
INDICATOR_KEYS = ('spot', 'futures', 'inventory', 'seasonal')


def clean_settings(data):
    if not isinstance(data, dict):
        raise ValueError('模板配置无效')
    days = data.get('basis_days')
    if days not in (30, 90, 180, 365):
        raise ValueError('基差观察区间无效')
    settings = {'basis_days': days}
    for key in INDICATOR_KEYS:
        item = data.get(key)
        if item is None:
            settings[key] = None
            continue
        if not isinstance(item, dict):
            raise ValueError('指标配置无效')
        clean = {}
        for field, limit in (('source', 100), ('indicator', 200), ('unit', 80)):
            value = item.get(field)
            if not isinstance(value, str) or len(value) > limit or (not value.strip() and field != 'unit'):
                raise ValueError('指标来源、名称或单位无效')
            clean[field] = value
        settings[key] = clean
    return settings


def output(row):
    return {'id': row.id, 'name': row.name, 'commodity_id': row.commodity_id, 'settings': json.loads(row.settings)}


@router.get('')
def list_templates(request: Request, commodity_id: int, session=Depends(get_session)):
    user = account(request, session)
    rows = session.scalars(select(ResearchTemplate).where(
        ResearchTemplate.owner_id == user['id'], ResearchTemplate.commodity_id == commodity_id
    ).order_by(ResearchTemplate.name, ResearchTemplate.id))
    return {'items': [output(row) for row in rows]}


@router.post('')
async def save_template(request: Request, session=Depends(get_session)):
    import app
    user = account(request, session)
    data = await app.payload(request)
    commodity = int(data.get('commodity_id') or 0)
    if commodity not in commodity_index(session).values():
        raise ValueError('请选择已启用的研究品种')
    name = data.get('name')
    if not isinstance(name, str) or not (1 <= len(name.strip()) <= 80):
        raise ValueError('模板名称须为 1–80 个字符')
    name = name.strip()
    settings = clean_settings(data.get('settings'))
    name_key = hashlib.sha256(name.casefold().encode()).hexdigest()
    stmt = select(ResearchTemplate).where(ResearchTemplate.owner_id == user['id'],
                                          ResearchTemplate.commodity_id == commodity)
    identifier = data.get('id')
    if identifier:
        row = session.scalar(stmt.where(ResearchTemplate.id == int(identifier)))
        if not row:
            raise app.ApiError(404, '模板不存在')
        row.name, row.name_key, row.settings = name, name_key, json.dumps(settings, ensure_ascii=False)
    else:
        if session.scalar(select(func.count()).select_from(stmt.subquery())) >= 30:
            raise ValueError('同一品种最多保存 30 份模板')
        row = ResearchTemplate(owner_id=user['id'], commodity_id=commodity, name=name, name_key=name_key,
                               settings=json.dumps(settings, ensure_ascii=False))
        session.add(row)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise app.ApiError(409, '该品种已有同名模板，请改用其他名称或更新已有模板') from exc
    return output(row)


@router.post('/delete')
async def delete_template(request: Request, session=Depends(get_session)):
    import app
    user = account(request, session)
    data = await app.payload(request)
    row = session.scalar(select(ResearchTemplate).where(
        ResearchTemplate.owner_id == user['id'], ResearchTemplate.id == int(data.get('id') or 0)))
    if not row:
        raise app.ApiError(404, '模板不存在')
    session.delete(row)
    session.commit()
    return {'ok': True}
