"""Contract-level member rankings from exchange-published daily files."""
import csv
import json
import re
from xml.etree import ElementTree
from urllib.error import HTTPError, URLError

from fastapi import APIRouter, Depends, Request

from db import Commodity
from research_calendar import EXCHANGES, account, day
from shfe_calendar import download
from viewpoint import get_session

router = APIRouter(prefix='/api/member-positions', tags=['member-positions'])
CZCE = 'https://www.czce.com.cn'
CFFEX = 'http://www.cffex.com.cn'
HOSTS = {'SHFE': 'https://www.shfe.com.cn', 'INE': 'https://www.ine.cn'}
DAILY = '/data/tradedata/future/dailydata/'
RANKING_PAGE = '/reports/tradedata/dailyandweeklydata/?query_params=pm'


def source_catalog():
    return [{'code': code, 'name': name, 'connected': code in HOSTS or code in ('CZCE', 'CFFEX'),
             'url': HOSTS[code] + RANKING_PAGE if code in HOSTS else CFFEX + '/cn/ccpm.html' if code == 'CFFEX' else website}
            for code, (name, website) in EXCHANGES.items()]


def integer(value):
    if re.fullmatch(r'-?[0-9]{1,15}', str(value).strip()):
        return int(value)
    return None


def fetch(host, date, dataset, key):
    url = host + DAILY + dataset + date + '.dat'
    try:
        payload = json.loads(download(url, host + RANKING_PAGE))
        if not isinstance(payload, dict) or str(payload.get('report_date')) != date:
            return 'invalid', []
        rows = payload.get(key)
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            return 'invalid', []
        return ('available' if rows else 'empty'), rows
    except HTTPError as error:
        return ('empty' if error.code in (404, 410) else 'unavailable'), []
    except (URLError, OSError):
        return 'unavailable', []
    except (ValueError, UnicodeError):
        return 'invalid', []


def czce_fetch(date, ranking):
    folder = f'/cn/DFSStaticFiles/Future/{date[:4]}/{date}/'
    name = 'FutureDataHolding.txt' if ranking else 'FutureDataDaily.txt'
    iso = f'{date[:4]}-{date[4:6]}-{date[6:]}'
    try:
        text = download(CZCE + folder + name, CZCE + '/').decode('utf-8-sig')
    except UnicodeDecodeError:
        return 'invalid', []
    except HTTPError as error:
        return ('empty' if error.code in (404, 410) else 'unavailable'), []
    except (URLError, OSError):
        return 'unavailable', []
    except ValueError:
        return 'invalid', []
    if iso not in (text.splitlines() or [''])[0]:
        return 'invalid', []
    rows = []
    symbol = None
    for line in text.splitlines()[1:]:
        cells = [part.strip() for part in line.split('|')]
        if ranking:
            if len(cells) == 1:
                match = re.fullmatch(r'合约[：:]\s*([A-Z]+[0-9]{3,4})\s+日期[：:]\s*' + re.escape(iso), cells[0])
                if cells[0].startswith(('合约', '品种')):
                    symbol = match[1] if match else None
            elif symbol and len(cells) >= 10 and cells[0].isdigit():
                row = {'INSTRUMENTID': symbol, 'RANK': cells[0]}
                for suffix, index in (('2', 4), ('3', 7)):
                    row['PARTICIPANTID' + suffix] = row['PARTICIPANTABBR' + suffix] = cells[index]
                    row['CJ' + suffix] = cells[index + 1].replace(',', '')
                    row['CJ' + suffix + '_CHG'] = cells[index + 2].replace(',', '')
                rows.append(row)
        elif len(cells) > 10 and (match := re.fullmatch(r'([A-Z]+)([0-9]{3,4})', cells[0])):
            rows.append({'PRODUCTGROUPID': match[1], 'DELIVERYMONTH': match[2],
                         'OPENINTEREST': cells[10].replace(',', '')})
    return ('available' if rows else 'empty'), rows


def cffex_fetch(date, code, ranking):
    suffix = f'{date[:6]}/{date[6:]}/'
    path = '/sj/ccpm/' + suffix + code + '_1.csv' if ranking else '/sj/hqsj/rtj/' + suffix + 'index.xml'
    try:
        raw = download(CFFEX + path, CFFEX + '/cn/ccpm.html')
        if ranking:
            records = list(csv.reader(raw.decode('gb18030').splitlines()))
            if not records or records[0][:3] != ['交易日', '合约', '排名']:
                return 'invalid', []
            rows = []
            for cells in records[2:]:
                if len(cells) < 12 or not re.fullmatch(re.escape(code) + r'[0-9]{4}', cells[1].strip()) or not cells[2].strip().isdigit():
                    continue
                if cells[0].strip() != date:
                    return 'invalid', []
                row = {'INSTRUMENTID': cells[1].strip(), 'RANK': cells[2]}
                for side, index in (('2', 6), ('3', 9)):
                    row['PARTICIPANTID' + side] = row['PARTICIPANTABBR' + side] = cells[index].strip()
                    row['CJ' + side] = cells[index + 1]
                    row['CJ' + side + '_CHG'] = cells[index + 2]
                rows.append(row)
        else:
            root = ElementTree.fromstring(raw)
            if root.tag != 'dailydatas':
                return 'invalid', []
            rows = []
            for entry in root.findall('dailydata'):
                if entry.findtext('tradingday') != date:
                    return 'invalid', []
                match = re.fullmatch(re.escape(code) + r'([0-9]{4})', entry.findtext('instrumentid', ''))
                if match:
                    rows.append({'PRODUCTGROUPID': code, 'DELIVERYMONTH': match[1],
                                 'OPENINTEREST': entry.findtext('openinterest')})
        return ('available' if rows else 'empty'), rows
    except HTTPError as error:
        return ('empty' if error.code in (404, 410) else 'unavailable'), []
    except (URLError, OSError):
        return 'unavailable', []
    except (ValueError, csv.Error, ElementTree.ParseError):
        return 'invalid', []


def normalize(code, ranked, quotes, digits='4'):
    contracts = {}
    for row in quotes:
        month = str(row.get('DELIVERYMONTH', '')).strip()
        if str(row.get('PRODUCTGROUPID', '')).strip().upper() == code and re.fullmatch(r'[0-9]{' + digits + '}', month):
            symbol = code + month
            contracts[symbol] = {'symbol': symbol, 'open_interest': integer(row.get('OPENINTEREST')), 'long': [], 'short': []}
    for row in ranked:
        symbol = str(row.get('INSTRUMENTID', '')).strip().upper()
        rank = integer(row.get('RANK'))
        if not re.fullmatch(re.escape(code) + r'[0-9]{' + digits + '}', symbol) or rank is None or not 1 <= rank <= 20:
            continue
        contract = contracts.setdefault(symbol, {'symbol': symbol, 'open_interest': None, 'long': [], 'short': []})
        for side, suffix in (('long', '2'), ('short', '3')):
            member = str(row.get('PARTICIPANTID' + suffix) or '').strip()
            name = str(row.get('PARTICIPANTABBR' + suffix) or '').strip()
            quantity = integer(row.get('CJ' + suffix))
            if member and name and quantity is not None and quantity >= 0:
                contract[side].append({'rank': rank, 'member': member, 'name': name, 'quantity': quantity,
                                       'daily_change': integer(row.get('CJ' + suffix + '_CHG'))})
    for contract in contracts.values():
        for side in ('long', 'short'):
            rows = sorted(contract[side], key=lambda row: row['rank'])
            oi = contract['open_interest']
            distinct = len({row['member'] for row in rows}) == len(rows)
            valid_ranks = len({row['rank'] for row in rows}) == len(rows)
            if not distinct or not valid_ranks:
                contract[side] = []
                rows = []
            else:
                contract[side] = rows
            total = sum(row['quantity'] for row in rows) if rows else None
            complete = [row['rank'] for row in rows] == list(range(1, 21))
            contract[side + '_total'] = total
            contract[side + '_concentration'] = round(100 * total / oi, 2) if complete and oi and oi >= total else None
    return sorted(contracts.values(), key=lambda row: row['symbol'])


@router.get('/sources')
def sources(request: Request, session=Depends(get_session)):
    account(request, session)
    return {'sources': source_catalog()}


@router.get('')
def members(request: Request, commodity_id: int, exchange: str, date: str, session=Depends(get_session)):
    account(request, session)
    commodity = session.get(Commodity, commodity_id)
    if not commodity or not commodity.enabled or not commodity.parent_id or exchange not in EXCHANGES:
        raise ValueError('请选择有效的品种和交易所')
    compact = day(date).strftime('%Y%m%d')
    declared_exchange = (commodity.exchange or '').strip().upper()
    code = (commodity.code or '').strip().upper()
    if declared_exchange in EXCHANGES and declared_exchange != exchange:
        raise ValueError('交易所与品种字典不一致')
    common = {'date': date, 'exchange': exchange, 'sources': source_catalog(), 'contracts': []}
    if exchange not in HOSTS and exchange not in ('CZCE', 'CFFEX'):
        return {**common, 'ranking': 'unsupported', 'quotes': 'unsupported'}
    if not re.fullmatch(r'[A-Z]{1,4}', code):
        return {**common, 'ranking': 'no_code', 'quotes': 'no_code'}
    if exchange == 'CZCE':
        ranking, ranked_rows = czce_fetch(compact, True)
        quotes, quote_rows = czce_fetch(compact, False)
        return {**common, 'ranking': ranking, 'quotes': quotes,
                'contracts': normalize(code, ranked_rows, quote_rows, '3,4')}
    if exchange == 'CFFEX':
        ranking, ranked_rows = cffex_fetch(compact, code, True)
        quotes, quote_rows = cffex_fetch(compact, code, False)
        return {**common, 'ranking': ranking, 'quotes': quotes,
                'contracts': normalize(code, ranked_rows, quote_rows)}
    host = HOSTS[exchange]
    ranking, ranked_rows = fetch(host, compact, 'pm', 'o_cursor')
    quotes, quote_rows = fetch(host, compact, 'kx', 'o_curinstrument')
    return {**common, 'ranking': ranking, 'quotes': quotes,
            'contracts': normalize(code, ranked_rows, quote_rows)}
