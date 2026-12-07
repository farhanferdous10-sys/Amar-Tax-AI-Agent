import unittest
from decimal import Decimal
from unittest.mock import patch
from amar_tax import Profile, ROOT, load_db, offline_run, review, render_report


class TaxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = load_db()

    def profile(self, case):
        return Profile.model_validate_json((ROOT / 'profiles' / f'case{case}.json').read_text())

    def test_example(self):
        c, t, d, r = offline_run(self.profile(1), self.db)
        self.assertEqual((c.category, c.threshold, c.minimum_tax), ('Female', 400000, 5000))
        self.assertEqual((t.gross_tax, t.investment_rebate, t.net_tax), (140000, 30000, 110000))
        self.assertEqual(r.status, 'Passed')
        self.assertIn('Foreign Remittance Proof', d.documents)
        self.assertIn('Salary Certificate', d.documents)
        self.assertIn('Investment Certificates (DPS/Sanchaypatra)', d.documents)

    def test_minor(self):
        c, t, d, r = offline_run(self.profile(2), self.db)
        self.assertFalse(c.independent_filing_allowed)
        self.assertIn('Minor cannot file independently.', r.findings)
        self.assertEqual(r.status, 'Flagged')
        self.assertEqual(d.documents[0], 'TIN Registration')
        self.assertIn('general checklist', d.notes[0])

    def test_below_threshold(self):
        c, t, d, r = offline_run(self.profile(3), self.db)
        self.assertFalse(c.filing_mandatory)
        self.assertEqual(t.net_tax, 0)
        self.assertEqual(c.minimum_tax, 4000)
        self.assertEqual(r.status, 'Flagged')
        self.assertIn('not mandatory', r.findings[0])

    def test_investment_exceeds_income(self):
        c, t, d, r = offline_run(self.profile(4), self.db)
        self.assertEqual(r.status, 'Flagged')
        self.assertIsNone(t.net_tax)
        self.assertIn('Investment exceeds income, please verify.', r.findings)

    def test_negative_income(self):
        c, t, d, r = offline_run(self.profile(5), self.db)
        self.assertTrue(c.invalid_input)
        self.assertIsNone(c.filing_mandatory)
        self.assertIsNone(t.net_tax)
        self.assertEqual(r.status, 'Flagged')

    def test_minimum_tax_floor(self):
        c, t, d, r = offline_run(self.profile(6), self.db)
        self.assertEqual(c.category, 'Senior 65+')
        self.assertEqual(t.gross_tax, 500)
        self.assertEqual(t.net_tax, 4000)
        self.assertEqual(r.status, 'Passed')

    def test_rebate_cap(self):
        p = self.profile(1).model_copy(update={'investment': Decimal(400000)})
        c, t, d, r = offline_run(p, self.db)
        self.assertEqual(t.allowable_investment, 300000)
        self.assertEqual(t.investment_rebate, 45000)
        self.assertEqual(t.net_tax, 95000)

    def test_reviewer_detects_bad_tax(self):
        p = self.profile(1)
        c, t, d, _ = offline_run(p, self.db)
        result = review(p, self.db, c, t.model_copy(update={'net_tax': Decimal(5)}), d)
        self.assertEqual(result.status, 'Flagged')
        self.assertIn('Calculator output differs from the local DB verification.', result.findings)

    def test_api_fallback(self):
        with patch('amar_tax.urlopen', side_effect=OSError('simulated API outage')):
            with self.assertLogs('amar_tax', level='WARNING') as logs:
                self.assertEqual(load_db('https://example.invalid/tax.json'), self.db)
            self.assertIn('falling back to Local DB', logs.output[0])

    def test_threshold_equal(self):
        p = self.profile(1).model_copy(update={'income': Decimal(400000)})
        c, t, d, r = offline_run(p, self.db)
        self.assertFalse(c.filing_mandatory)
        self.assertEqual(t.net_tax, 0)

    def test_special_categories(self):
        p = self.profile(1)
        for flags, expected in [({'disabled': True}, 475000), ({'freedom_fighter': True}, 500000),
                                ({'disabled': True, 'freedom_fighter': True}, 500000)]:
            self.assertEqual(offline_run(p.model_copy(update=flags), self.db)[0].threshold, expected)


if __name__ == '__main__':
    unittest.main(verbosity=2)
