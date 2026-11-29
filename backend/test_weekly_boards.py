"""Verify board sharing and updates through the real authenticated HTTP API."""
import datetime
import unittest
from test_workflow import Workflow


class WeeklyBoards(Workflow):
    def test_department_visibility_and_owner_updates(self):
        admin = self.client()
        self.assertEqual(self.call(admin, 'setup', {'name':'admin','password':'123456'})[0], 200)
        department = self.call(admin, 'departments', {'name':'研究部'})[1]['id']

        def signed_account(name, dept=None):
            self.assertEqual(self.call(admin, 'users', {
                'name':name,'password':'123456','role':'researcher','dept_id':dept,
            })[0], 200)
            client = self.client()
            self.assertEqual(self.call(client, 'login', {'name':name,'password':'123456'})[0], 200)
            return client

        owner, peer, outsider = signed_account('owner', department), signed_account('peer', department), signed_account('outsider')
        source = '测试来源'
        board = {'id':'acceptance-board','name':'铜周报','lookback':30,'shared':False,
                 'series':[{'source':source,'indicator':name,'unit':'吨'} for name in ('铜库存','铜仓单')],
                 'baseline':{'range':['2026-11-01','2026-11-27'],'series':[
                    {'key':'["测试来源","铜库存","吨"]','samples':[['2026-11-27',100]]},
                    {'key':'["测试来源","铜仓单","吨"]','samples':[['2026-11-27',20]]},
                 ]}}
        code, saved = self.call(owner, 'weekly-boards', board)
        self.assertEqual(code, 200, saved)
        self.assertEqual(self.call(peer, 'weekly-boards')[1]['items'], [])
        code, shared = self.call(owner, 'weekly-boards', {**saved,'shared':True})
        self.assertEqual(code, 200, shared)
        peer_board = self.call(peer, 'weekly-boards')[1]['items'][0]
        self.assertFalse(peer_board['can_edit'])
        self.assertEqual(self.call(outsider, 'weekly-boards')[1]['items'], [])
        self.assertEqual(self.call(peer, 'weekly-boards', peer_board)[0], 403)
        self.assertEqual(self.call(owner, 'weekly-boards', saved)[0], 409)
        today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()
        yesterday = today - datetime.timedelta(days=1)
        csv = 'source,indicator,date,value,unit\n' + '\n'.join(
            f'{source},{name},{date},{value},吨' for name,date,value in (
                ('铜库存',yesterday,100),('铜库存',today,120),('铜仓单',today,20)))
        self.assertEqual(self.call(owner,'import',{'csv':csv})[0],200)
        code, configured = self.call(owner,'weekly-boards',{**shared,'formula':'difference','layout':'individual'})
        self.assertEqual(code,200,configured)
        self.assertEqual(self.call(outsider,'weekly-boards/run',{'id':board['id'],'revision':configured['revision']})[0],404)
        code, receipt = self.call(peer,'weekly-boards/run',{'id':board['id'],'revision':configured['revision']})
        self.assertEqual(code,200,receipt)
        self.assertEqual(receipt['computed'], [[today.isoformat(),100]])
        self.assertEqual(receipt['settings']['layout'],'individual')
        self.assertEqual(self.call(peer,'weekly-boards/runs')[1]['items'][0]['id'],receipt['id'])
        self.assertEqual(self.call(owner,'weekly-boards/runs')[1]['items'],[])
        self.assertEqual(receipt['series'][0]['completeness'],'unknown')
        self.assertEqual(receipt['series'][0]['data_nature'],'unverified')
        self.assertTrue(receipt['series'][0]['ingestion_labels'])
        self.assertIsInstance(receipt['series'][0]['missing_dates'],list)
        for _ in range(2):
            self.assertEqual(self.call(peer,'weekly-boards/run',{'id':board['id'],'revision':configured['revision']})[0],200)
        history = self.call(peer,'weekly-boards/runs?limit=1&offset=1&board_id=' + board['id'])[1]
        self.assertEqual(history['total'],3)
        self.assertEqual(len(history['items']),1)
        self.assertGreater(history['items'][0]['id'],receipt['id'])
        direct = self.call(peer,'weekly-boards/runs?run_id=' + str(receipt['id']))[1]
        self.assertEqual(direct['items'][0]['id'],receipt['id'])
        self.assertEqual(self.call(owner,'weekly-boards/runs?run_id=' + str(receipt['id']))[1]['total'],0)
        self.assertEqual(self.call(outsider,'weekly-boards/runs?board_id=' + board['id'])[0],404)
        self.assertEqual(self.call(peer,'weekly-boards/runs?start_date=' + today.isoformat() + '&end_date=' + today.isoformat())[1]['total'],3)
        self.assertEqual(self.call(peer,'weekly-boards/runs?start_date=2000-01-02&end_date=2000-01-01')[0],400)
        self.assertEqual(self.call(peer,'weekly-boards/runs?limit=0')[0],422)
        shared = configured

        self.assertEqual(self.call(owner, 'weekly-boards/delete', shared)[0], 200)
        self.assertEqual(self.call(peer, 'weekly-boards')[1]['items'], [])


def load_tests(loader, tests, pattern):
    return unittest.TestSuite([WeeklyBoards('test_department_visibility_and_owner_updates')])


if __name__ == '__main__':
    unittest.main()
