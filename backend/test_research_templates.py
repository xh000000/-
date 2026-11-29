import unittest
from test_workflow import Workflow


class ResearchTemplates(Workflow):
    def test_templates_are_private_and_scoped_to_commodity(self):
        admin = self.client()
        self.assertEqual(self.call(admin, 'setup', {'name': 'admin', 'password': '123456'})[0], 200)
        state = self.call(admin, 'state')[1]
        copper = next(item['id'] for item in state['commodities'] if item['name'] == '铜')
        zinc = next(item['id'] for item in state['commodities'] if item['name'] == '锌')
        path = 'research-templates'
        query = path + '?commodity_id=' + str(copper)
        self.assertEqual(self.call(self.client(), query)[0], 401)
        data = {'commodity_id': copper, 'name': 'Cu 周报',
                'settings': {'basis_days': 90, 'spot': {'source': '测试', 'indicator': '铜现货', 'unit': '元/吨'}}}
        code, created = self.call(admin, path, data)
        self.assertEqual(code, 200, created)
        self.assertEqual(created['settings']['spot'], data['settings']['spot'])
        self.assertEqual(self.call(admin, path, {**data, 'name': 'cu 周报'})[0], 409)
        self.assertEqual(self.call(admin, path, {**data, 'commodity_id': zinc})[0], 200)
        self.assertEqual(self.call(admin, query)[1]['items'], [created])
        self.assertEqual(self.call(admin, path, {**data, 'settings': {'basis_days': 60}})[0], 400)
        update = {**data, 'id': created['id'], 'settings': {'basis_days': 30}}
        self.assertEqual(self.call(admin, 'users', {'name': '研究员甲', 'role': 'researcher', 'password': '123456'})[0], 200)
        researcher = self.client()
        self.assertEqual(self.call(researcher, 'login', {'name': '研究员甲', 'password': '123456'})[0], 200)
        self.assertEqual(self.call(researcher, query)[1]['items'], [])
        self.assertEqual(self.call(researcher, path, update)[0], 404)
        self.assertEqual(self.call(researcher, path + '/delete', {'id': created['id']})[0], 404)
        self.assertEqual(self.call(admin, path, update)[1]['settings']['basis_days'], 30)
        self.assertEqual(self.call(admin, path + '/delete', {'id': created['id']})[0], 200)
        self.assertEqual(self.call(admin, query)[1]['items'], [])


def load_tests(loader, tests, pattern):
    return unittest.TestSuite([ResearchTemplates('test_templates_are_private_and_scoped_to_commodity')])


if __name__ == '__main__':
    unittest.main(verbosity=2)
