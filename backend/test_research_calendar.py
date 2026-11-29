import unittest
from test_workflow import Workflow
from shfe_calendar import parse


class ResearchCalendar(Workflow):
    def test_import_filters_and_permissions(self):
        admin = self.client()
        self.assertEqual(self.call(admin, 'setup', {'name': 'admin', 'password': '123456'})[0], 200)
        state = self.call(admin, 'state')[1]
        copper = next(item['id'] for item in state['commodities'] if item['name'] == '铜')
        path = 'research-calendar'
        query = path + '?start=2026-11-01&end=2026-11-30&commodity_id=' + str(copper)
        self.assertEqual(self.call(self.client(), query)[0], 401)
        event = {'event_date': '2026-11-28', 'category': '交易所公告', 'commodity_id': copper,
                 'title': '铜交割公告', 'source_url': 'https://example.com/notice', 'notes': '口径说明'}
        self.assertEqual(self.call(admin, path, event), (200, {'added': 1, 'skipped': 0}))
        self.assertEqual(self.call(admin, path, event), (200, {'added': 0, 'skipped': 1}))
        self.assertEqual(self.call(admin, path, {**event, 'source_url': 'javascript:alert(1)'})[0], 400)
        header = 'event_date,category,title,commodity,source_url,notes\n'
        invalid = header + '2026-11-22,数据公布,将跳过,,,\n2026-02-30,交割,非法日期,,,'
        self.assertEqual(self.call(admin, path, {'csv': invalid})[0], 400)
        self.assertEqual(len(self.call(admin, query)[1]['items']), 1)
        valid = header + '2026-11-22,数据公布,全市场数据,,,\n2026-11-22,调研活动,锌调研,锌,,'
        self.assertEqual(self.call(admin, path, {'csv': valid}), (200, {'added': 2, 'skipped': 0}))
        records = self.call(admin, query)[1]['items']
        self.assertEqual([row['title'] for row in records], ['全市场数据', '铜交割公告'])
        self.assertEqual(records[1]['source_url'], event['source_url'])
        by_exchange = path + '?start=2026-11-01&end=2026-11-30&exchange='
        shfe = self.call(admin, by_exchange + 'shfe')
        self.assertEqual(shfe[0], 200, shfe)
        self.assertEqual([(row['title'], row['exchange']) for row in shfe[1]['items']],
                         [('锌调研', 'SHFE'), ('铜交割公告', 'SHFE')])
        self.assertEqual([row['title'] for row in self.call(admin, query + '&exchange=SHFE')[1]['items']],
                         ['铜交割公告'])
        self.assertEqual(self.call(admin, by_exchange + 'DCE')[1]['items'], [])
        self.assertEqual(self.call(admin, by_exchange + 'unknown')[0], 400)
        self.assertIn('SHFE', shfe[1]['sync_exchanges'])
        self.assertNotIn('DCE', shfe[1]['sync_exchanges'])
        status, result = self.call(admin, path + '/sync', {'month': '2026-11', 'exchange': 'DCE'})
        self.assertEqual(status, 400)
        self.assertIn('大商所尚未接入', result['error'])


        self.assertEqual(self.call(admin, 'users', {'name': '复核', 'role': 'reviewer', 'password': '123456'})[0], 200)
        reviewer = self.client()
        self.assertEqual(self.call(reviewer, 'login', {'name': '复核', 'password': '123456'})[0], 200)
        self.assertFalse(self.call(reviewer, query)[1]['items'][1]['can_delete'])
        self.assertEqual(self.call(reviewer, path, event)[0], 403)
        self.assertEqual(self.call(reviewer, path + '/delete', {'id': records[1]['id']})[0], 403)
        self.assertEqual(self.call(admin, path + '/delete', {'id': records[1]['id']})[0], 200)
        self.assertEqual(len(self.call(admin, query)[1]['items']), 1)


class OfficialCalendarParsing(unittest.TestCase):
    def test_contract_events_keep_official_date_and_match_exact_codes(self):
        rows = [
            {'tradeDate':'20261116','exchangeGroupId':'shfe','lang':'cn',
             'tradeLastDate':'CU2611、ZN2611合约最后交易日'},
            {'tradeDate':'20261117','exchangeGroupId':'shfe','lang':'cn',
             'delivery':'CU2611 交标准仓单。<BR>AU2611 买方交款。'},
            {'tradeDate':'20261215','exchangeGroupId':'shfe','lang':'cn','tradeLastDate':'CU2612最后交易日'},
            {'tradeDate':'20261118','exchangeGroupId':'ine','lang':'cn','delivery':'CU2611 错误归属'},
        ]
        items, unmapped = parse(rows, '2026-11', {'CU': 1, 'ZN': 2})
        self.assertEqual(len(items), 3)
        self.assertEqual(unmapped, ['AU'])
        self.assertEqual({(r['event_date'], r['commodity_id']) for r in items.values()},
                         {('2026-11-16',1), ('2026-11-16',2), ('2026-11-17',1)})
        self.assertEqual(parse(rows[::-1], '2026-11', {'CU': 1, 'ZN': 2})[0], items)
        with self.assertRaises(ValueError):
            parse(rows, '2026-08', {'CU': 1})
        with self.assertRaises(ValueError):
            parse([*rows, {'tradeDate':'20261123','exchangeGroupId':'shfe','lang':'cn','delivery':'新格式'}],
                  '2026-11', {'CU':1})


def load_tests(loader, tests, pattern):
    return unittest.TestSuite([ResearchCalendar('test_import_filters_and_permissions'),
                               OfficialCalendarParsing('test_contract_events_keep_official_date_and_match_exact_codes')])


if __name__ == '__main__':
    unittest.main(verbosity=2)
