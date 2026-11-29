import unittest
from test_workflow import Workflow


class PlantMaintenance(Workflow):
    def test_month_clipping_overlap_status_and_revision(self):
        admin = self.client()
        self.assertEqual(self.call(admin, 'setup', {'name': 'admin', 'password': '123456'})[0], 200)
        state = self.call(admin, 'state')[1]
        copper = next(item['id'] for item in state['commodities'] if item['name'] == '铜')
        path = 'plant-maintenance'
        data = {'commodity_id': copper, 'facility': '冶炼厂 A', 'source': '测试公告',
                'start_date': '2026-11-29', 'restart_date': '2026-12-03', 'capacity': '365',
                'normal_rate': '80', 'cut_rate': '50', 'kind': 'planned'}
        code, saved = self.call(admin, path, data)
        self.assertEqual(code, 200, saved)

        def month(period):
            return self.call(admin, path + '?commodity_id=' + str(copper) + '&period=' + period)[1]

        for period in ('2026-11', '2026-12'):
            record = month(period)['items'][0]
            self.assertEqual(record['month_days'], 2)
            self.assertEqual(record['impact'], '0.800000')
            self.assertEqual(month(period)['totals'], {'planned': '0.800000', 'confirmed': '0'})
        overlapping = {**data, 'facility': '冶炼厂  a', 'start_date': '2026-12-02'}
        self.assertEqual(self.call(admin, path, overlapping)[0], 409)
        self.assertEqual(self.call(admin, path, {**data, 'cut_rate': '101'})[0], 400)
        self.assertEqual(self.call(admin, path, {**data, 'restart_date': data['start_date']})[0], 400)
        change = {**data, 'id': saved['id'], 'revision': saved['revision'], 'kind': 'confirmed'}
        code, now = self.call(admin, path, change)
        self.assertEqual(code, 200, now)
        self.assertEqual(now['revision'], 2)
        self.assertEqual(month('2026-11')['totals'], {'planned': '0', 'confirmed': '0.800000'})
        self.assertEqual(self.call(admin, path, change)[0], 409)
        self.assertEqual(self.call(admin, path + '/delete', {'id': now['id'], 'revision': 2})[0], 200)
        self.assertEqual(month('2026-11')['items'], [])


def load_tests(loader, tests, pattern):
    return unittest.TestSuite([PlantMaintenance('test_month_clipping_overlap_status_and_revision')])


if __name__ == '__main__':
    unittest.main(verbosity=2)
