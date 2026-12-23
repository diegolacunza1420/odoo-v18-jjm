# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import Command
from odoo.tests import tagged

from odoo.addons.account_reports.tests.common import TestAccountReportsCommon


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestL10nChBalanceSheetEquity(TestAccountReportsCommon):

    @classmethod
    @TestAccountReportsCommon.setup_country('ch')
    def setUpClass(cls):
        super().setUpClass()
        cls.report = cls.env.ref('l10n_ch_reports.account_financial_report_l10n_ch_bilan')
        company = cls.env.company
        cls.journal = cls.company_data['default_journal_misc']
        cls.bank = cls.company_data['default_journal_bank'].default_account_id
        cls.income = cls.company_data['default_account_revenue']
        cls.expense = cls.company_data['default_account_expense']
        cls.capital = cls.env.ref(f'account.{company.id}_ch_coa_2800')
        cls.legal_reserve = cls.env.ref(f'account.{company.id}_ch_coa_2950')
        cls.retained = cls.env.ref(f'account.{company.id}_ch_coa_2970')
        cls.annual_result = cls.env.ref(f'account.{company.id}_ch_coa_2979')
        cls.treasury_shares = cls.env.ref(f'account.{company.id}_ch_coa_2980')
        accounts = cls.env['account.account']
        cls.unaffected = accounts.search([
            *accounts._check_company_domain(company),
            ('account_type', '=', 'equity_unaffected'),
        ], limit=1)
        cls.unaffected.code = '999999'

    def _post(self, date, *lines):
        self.env['account.move'].create({
            'date': date,
            'journal_id': self.journal.id,
            'line_ids': [
                Command.create({'account_id': account.id, 'debit': debit, 'credit': credit})
                for account, debit, credit in lines
            ],
        }).action_post()

    def _post_profit_2024(self):
        self._post('2024-06-30', (self.bank, 1000, 0), (self.income, 0, 1000))

    def _assert_balances(self, date, assets, **expected):
        options = self._generate_options(self.report, False, date)
        lines = self.report._get_lines(options)
        for code, amount in {'CH_1': assets, 'CH_2': assets, **expected}.items():
            suffix = code.removeprefix('CH_').lower()
            line = self.report._get_line_from_xml_id(lines, f'l10n_ch_reports.account_financial_report_line_ch_{suffix}')
            self.assertEqual(line.columns[0].no_format, amount, f'{code} on {date}')

    def test_no_closing_entry_allocation_after_agm(self):
        """Check that allocation after the annual general meeting clears unallocated profit."""
        self._post_profit_2024()
        self._assert_balances('2024-12-31', 1000, CH_299=1000, CH_290_B=0, CH_297=0)
        self._assert_balances('2025-01-31', 1000, CH_299=0, CH_290_B=1000, CH_297=0)

        self._post('2025-05-15', (self.unaffected, 1000, 0), (self.retained, 0, 600), (self.capital, 0, 400))
        self._assert_balances('2025-05-15', 1000, CH_290_B=0, CH_297=600, CH_280=400)

    def test_carry_forward_on_opening_then_capital_increase(self):
        """Check that a transfer from 2970 to capital reduces retained earnings in the same year."""
        self.annual_result.code = '2978'
        self.unaffected.code = '2979'
        self._post_profit_2024()
        self._post('2025-01-01', (self.unaffected, 1000, 0), (self.retained, 0, 1000))
        self._assert_balances('2025-01-01', 1000, CH_290_B=0, CH_297=1000)

        self._post('2025-06-30', (self.retained, 1000, 0), (self.capital, 0, 1000))
        self._assert_balances('2025-06-30', 1000, CH_290_B=0, CH_297=0, CH_280=1000)

    def test_carry_forward_dated_on_closing_day(self):
        """Check year-end carryforward and January allocation with accounts 999999 and 2990."""
        self._post_profit_2024()
        self._post('2024-12-31', (self.unaffected, 1000, 0), (self.annual_result, 0, 1000))
        self._post('2024-12-31', (self.annual_result, 1000, 0), (self.retained, 0, 1000))
        self._assert_balances('2024-12-31', 1000, CH_299=1000, CH_290_B=-1000, CH_297=1000)
        self._assert_balances('2025-01-01', 1000, CH_299=0, CH_290_B=0, CH_297=1000)

        self._post('2025-01-01', (self.retained, 1000, 0), (self.capital, 0, 1000))
        self._assert_balances('2025-01-01', 1000, CH_290_B=0, CH_297=0, CH_280=1000)

        # The same closing entry must balance with a custom appropriation account.
        self.unaffected.code = '2990'
        self._assert_balances('2024-12-31', 1000, CH_299=1000, CH_290_B=-1000, CH_297=1000)
        self._assert_balances('2025-01-01', 1000, CH_290_B=0, CH_297=0, CH_280=1000)

    def test_transfer_visible_in_year_posted(self):
        """Check that both sides of an earnings transfer appear in the year it is posted."""
        self._post('2024-07-17', (self.unaffected, 123456, 0), (self.retained, 0, 123456))
        self._assert_balances('2024-12-31', 0, CH_297=123456, CH_290_B=-123456)
        self._assert_balances('2025-12-31', 0, CH_297=123456, CH_290_B=-123456)

    def test_unaffected_account_outside_class_2(self):
        """Check that profit held in 2979 can be split between retained earnings and treasury shares."""
        self._post_profit_2024()
        self._post('2025-01-01', (self.unaffected, 1000, 0), (self.annual_result, 0, 1000))
        self._assert_balances('2025-01-01', 1000, CH_290_B=1000, CH_297=0)

        self._post('2025-03-01', (self.annual_result, 1000, 0), (self.treasury_shares, 0, 300), (self.retained, 0, 700))
        self._assert_balances('2025-03-01', 1000, CH_290_B=0, CH_297=700, CH_290_C=300)

    def test_loss_carried_forward_and_covered_by_reserves(self):
        """Check that legal reserves can cover a loss carried forward."""
        self._post('2024-01-01', (self.bank, 2000, 0), (self.legal_reserve, 0, 2000))
        self._post('2024-06-30', (self.expense, 500, 0), (self.bank, 0, 500))
        self._assert_balances('2024-12-31', 1500, CH_299=-500, CH_290_A=2000)

        self._post('2025-01-01', (self.retained, 500, 0), (self.unaffected, 0, 500))
        self._assert_balances('2025-01-01', 1500, CH_290_B=0, CH_297=-500)

        self._post('2025-06-30', (self.legal_reserve, 500, 0), (self.retained, 0, 500))
        self._assert_balances('2025-06-30', 1500, CH_290_A=1500, CH_290_B=0, CH_297=0)
