"""Member position data keeps contract and ranking coverage independent."""
import unittest
from unittest.mock import patch

from member_positions import czce_fetch, normalize


class MemberPositionsTests(unittest.TestCase):
    def test_same_contract_and_complete_side_required(self):
        ranks = [
            {'INSTRUMENTID': 'CU2612', 'RANK': rank, 'PARTICIPANTID2': str(rank),
             'PARTICIPANTABBR2': f'会员{rank}', 'CJ2': 10, 'CJ2_CHG': -1,
             'PARTICIPANTID3': 'short', 'PARTICIPANTABBR3': '空头', 'CJ3': 15}
            for rank in range(1, 21)
        ]
        quotes = [
            {'PRODUCTGROUPID': 'cu', 'DELIVERYMONTH': '2612', 'OPENINTEREST': 400},
            {'PRODUCTGROUPID': 'cu', 'DELIVERYMONTH': '2701', 'OPENINTEREST': 200},
        ]
        first, second = normalize('CU', ranks, quotes)
        self.assertEqual(first['long_total'], 200)
        self.assertEqual(first['long_concentration'], 50)
        self.assertEqual(first['long'][0]['daily_change'], -1)
        self.assertIsNone(first['short_concentration'])
        self.assertIsNone(second['long_total'])

    def test_czce_uses_contract_sections_and_published_date(self):
        dataset = ('郑州商品交易所期货持仓排名表(2026-11-27)\n'
                   '品种：苹果AP 日期：2026-11-27\n'
                   '1|甲|30|1|乙|54|3|丙|60|4\n'
                   '合约：AP701 日期：2026-11-27\n'
                   '1|甲|30|1|乙|1,054|-3|丙|600|4\n'
                   '合计| |30|1| |1,054|-3| |600|4\n')
        with patch('member_positions.download', return_value=dataset.encode()):
            state, rows = czce_fetch('20261127', True)
            self.assertEqual(state, 'available')
            [contract] = normalize('AP', rows, [], '3,4')
            self.assertEqual(contract['symbol'], 'AP701')
            self.assertEqual(contract['long'][0]['quantity'], 1054)
            self.assertEqual(contract['long'][0]['daily_change'], -3)
            self.assertIsNone(contract['long_concentration'])
            self.assertEqual(czce_fetch('20261126', True), ('invalid', []))


if __name__ == '__main__':
    unittest.main()
