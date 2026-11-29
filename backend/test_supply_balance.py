import unittest
from test_workflow import Workflow


class SupplyBalance(Workflow):
    def test_calculation_permissions_and_revision(self):
        admin = self.client()
        self.assertEqual(self.call(admin, 'setup', {'name': 'admin', 'password': '123456'})[0], 200)
        state = self.call(admin, 'state')[1]
        copper = next(item['id'] for item in state['commodities'] if item['name'] == '铜')
        path = 'supply-balances'
        query = path + '?commodity_id=' + str(copper) + '&year=2026'
        data = {'commodity_id': copper, 'period': '2026-11', 'kind': 'actual', 'unit': '万吨',
                'opening_stock': '10.1', 'production': '3.2', 'imports': '5.1',
                'consumption': '8.3', 'exports': '0.1', 'closing_stock': '9.4', 'source': '测试口径'}
        code, saved = self.call(admin, path, data)
        self.assertEqual(code, 200, saved)
        self.assertEqual(saved['expected_closing'], '10.0')
        self.assertEqual(saved['difference'], '-0.6')
        self.assertEqual(self.call(admin, path, data)[0], 409)
        code, forecast = self.call(admin, path, {**data, 'kind': 'forecast', 'closing_stock': ''})
        self.assertEqual(code, 200, forecast)
        self.assertIsNone(forecast['difference'])
        self.assertEqual(self.call(admin, path, {**data, 'period': '2026-12', 'imports': '-1'})[0], 400)
        self.assertEqual([item['kind'] for item in self.call(admin, query)[1]['items']], ['actual', 'forecast'])
        self.assertEqual(self.call(admin, 'users', {'name': '研究员甲', 'role': 'researcher', 'password': '123456'})[0], 200)
        reader = self.client()
        self.assertEqual(self.call(reader, 'login', {'name': '研究员甲', 'password': '123456'})[0], 200)
        self.assertFalse(self.call(reader, query)[1]['items'][0]['can_edit'])
        update = {**data, 'id': saved['id'], 'revision': saved['revision'], 'closing_stock': '10.0'}
        self.assertEqual(self.call(reader, path, update)[0], 403)
        code, updated = self.call(admin, path, update)
        self.assertEqual(code, 200, updated)
        self.assertEqual(updated['revision'], 2)
        self.assertEqual(updated['difference'], '0.0')
        self.assertEqual(self.call(admin, path, update)[0], 409)
        remove = {'id': updated['id'], 'revision': updated['revision']}
        self.assertEqual(self.call(admin, path + '/delete', remove)[0], 200)
        self.assertEqual(len(self.call(admin, query)[1]['items']), 1)


def load_tests(loader, tests, pattern):
    return unittest.TestSuite([SupplyBalance('test_calculation_permissions_and_revision')])


if __name__ == '__main__':
    unittest.main(verbosity=2)
