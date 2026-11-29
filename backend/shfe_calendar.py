"""Read the public data used by the Shanghai Futures Exchange trading calendar."""
import datetime
import hashlib
import json
import re
import ssl
from html import unescape
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

import truststore

OFFICIAL_PAGE = 'https://www.shfe.com.cn/services/calenderandholidays/tradingcalendar/'
SOURCES = {
    'SHFE': ('上期所', OFFICIAL_PAGE, 'https://www.shfe.com.cn/data/calendar/'),
    'INE': ('上期能源', 'https://www.ine.cn/', 'https://www.ine.cn/data/calendar/'),
}
MAX_BYTES = 2_000_000
EVENT_FIELDS = {'tradeLastDate': '最后交易日', 'delivery': '交割事项'}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def download(url, referer):
    context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    opener = build_opener(NoRedirect(), HTTPSHandler(context=context))
    request = Request(url, headers={'User-Agent': 'ResearchCalendar/1.0', 'Referer': referer})
    with opener.open(request, timeout=10) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('官方日历文件超出允许大小')
    return raw


def fetch(year, exchange='SHFE'):
    _, page, root = SOURCES[exchange]
    return json.loads(download(root + f'calendar_{year:d}.dat', page))


def parse(rows, month, commodities, exchange='SHFE'):
    name, page, _ = SOURCES[exchange]
    if not isinstance(rows, list) or not rows or len(rows) > 2000:
        raise ValueError('官方日历文件格式已变更或为空')
    if any(not isinstance(row, dict) for row in rows):
        raise ValueError('官方日历记录格式已变更')
    result = {}
    unmapped = set()
    recognized = False
    for row in rows:
        raw_date = str(row.get('tradeDate') or '')
        if row.get('exchangeGroupId') != exchange.lower() or row.get('lang') != 'cn' or not raw_date.startswith(month.replace('-', '')):
            continue
        date = datetime.datetime.strptime(raw_date, '%Y%m%d').date().isoformat()
        for field, label in EVENT_FIELDS.items():
            content = row.get(field)
            if not content:
                continue
            if not isinstance(content, str) or len(content) > 20000:
                raise ValueError('官方日历事项格式已变更')
            for line in re.split(r'<br\s*/?>|[\r\n]+', unescape(content), flags=re.I):
                line = ' '.join(re.sub(r'<[^>]*>', '', line).split())
                if not line:
                    continue
                matches = set(re.findall(r'(?<![A-Z0-9])([A-Z]{1,4})(\d{4})(?![A-Z0-9])', line.upper()))
                if not matches:
                    raise ValueError('官方事项缺少可识别合约，请核对交易所原文')
                recognized = True
                for prefix, suffix in matches:
                    contract = prefix + suffix
                    if prefix not in commodities:
                        unmapped.add(prefix)
                        continue
                    fingerprint = hashlib.sha256(f'{exchange.lower()}:{date}:{field}:{contract}'.encode()).hexdigest()
                    item = result.setdefault(fingerprint, {'fingerprint': fingerprint, 'event_date': date,
                        'category': '交割', 'commodity_id': commodities[prefix],
                        'title': f'{name} {contract} {label}', 'source_url': page, 'exchange': exchange, 'notes': []})
                    if line not in item['notes']:
                        item['notes'].append(line)
    if not recognized:
        raise ValueError('交易所尚未提供所选月份的可识别交割数据')
    if not result:
        raise ValueError('官方合约未匹配到品种库中的已启用交易所品种')
    for item in result.values():
        item['notes'] = '；'.join(sorted(item['notes']))[:1500]
    return result, sorted(unmapped)
