from odoo import Command
from odoo.tests import tagged

from odoo.addons.account_reports.tests.common import TestAccountReportsCommon


@tagged('post_install', '-at_install', 'post_install_l10n')
class TestGifiReport(TestAccountReportsCommon):

    _test_user_groups = ('account.group_account_manager',)  # mapping the accounts to the GIFI tags

    @classmethod
    @TestAccountReportsCommon.setup_country('ca')
    def setUpClass(cls):
        super().setUpClass()
        cls.report = cls.env.ref('l10n_ca_reports.l10n_ca_gifi_report')

        ref = cls.env['account.chart.template'].ref
        # Farming revenue and other comprehensive income are reported as positive amounts, like the other revenue
        ref('l10n_ca_other_income').tag_ids = cls.env.ref('l10n_ca.account_tag_gifi_9371')
        ref('l10n_ca_foreign_exchange_gain').tag_ids = cls.env.ref('l10n_ca.account_tag_gifi_7000')
        # Accounts without GIFI tag (created before the GIFI tags existed) are reported apart
        untagged_expense = cls.env['account.account'].create({'name': "Untagged Expense", 'code': '999991', 'account_type': 'expense'})
        # A tag named after a GIFI code isn't a GIFI tag
        wrongly_tagged_asset = cls.env['account.account'].create({
            'name': "Wrongly Tagged Asset",
            'code': '999992',
            'account_type': 'asset_current',
            'tag_ids': [Command.create({'name': "1484 - Prepaid expenses", 'applicability': 'accounts'})],
        })

        cls._create_entry('2024-06-01', [(ref('l10n_ca_bank'), 1500.40), (ref('l10n_ca_common_shares'), -1500.40)])
        cls._create_entry('2024-12-31', [(ref('l10n_ca_bank'), 200.0), (ref('l10n_ca_retained_earnings'), -200.0)])
        cls._create_entry('2025-03-01', [
            (ref('l10n_ca_accounts_receivable'), 1150.60),
            (ref('l10n_ca_sales_revenue'), -1000.50),
            (ref('l10n_ca_hst_received'), -150.10),
        ])
        cls._create_entry('2025-04-01', [(ref('l10n_ca_cost_of_goods_sold'), 400.49), (ref('l10n_ca_accounts_payable'), -400.49)])
        cls._create_entry('2025-05-01', [(ref('l10n_ca_office_supplies'), 99.50), (ref('l10n_ca_bank'), -99.50)])
        cls._create_entry('2025-07-01', [
            (ref('l10n_ca_bank'), 350.0),
            (ref('l10n_ca_other_income'), -300.0),
            (ref('l10n_ca_foreign_exchange_gain'), -50.0),
        ])
        cls._create_entry('2025-08-01', [(untagged_expense, 75.25), (wrongly_tagged_asset, 24.75), (ref('l10n_ca_bank'), -100.0)])

    @classmethod
    def _create_entry(cls, date, amounts):
        move = cls.env['account.move'].create({
            'move_type': 'entry',
            'date': date,
            'journal_id': cls.company_data['default_journal_misc'].id,
            'line_ids': [
                Command.create({'name': "GIFI test", 'account_id': account.id, 'balance': balance})
                for account, balance in amounts
            ],
        })
        move.action_post()

    def _get_options(self, **options):
        # The lines at 0 are only filtered out by the client and by the exports
        return self._generate_options(self.report, '2025-01-01', '2025-12-31', {'export_mode': 'print', **options})

    def test_gifi_tags_reported(self):
        """ Each GIFI tag has its line in the report. """
        gifi_tags = self.env['account.account.tag'].search([('applicability', '=', 'accounts'), ('country_id', '=', self.env.ref('base.ca').id)])
        self.assertEqual(len(gifi_tags), 731)
        self.assertEqual(
            sorted(self.report.line_ids.filtered('code').mapped('code')),
            sorted(tag_xmlid.replace('l10n_ca.account_tag_gifi_', 'CA_GIFI_') for tag_xmlid in gifi_tags.get_external_id().values()),
        )

    def test_gifi_report_lines(self):
        self.env.company.sudo().totals_below_sections = False  # the totals would only repeat the GIFI lines
        options = self._get_options(unfold_all=True, integer_rounding_enabled=False)
        self.assertLinesValues(self.report._get_lines(options), [0, 1], [
            ("Schedule 100 - Balance Sheet Information", ''),
            ("1002 - Deposits in Canadian banks and institutions - Canadian currency", 1850.90),
            ("Bank", 1850.90),
            ("1062 - Trade accounts receivable", 1150.60),
            ("Accounts Receivable", 1150.60),
            ("2621 - Trade payables", 400.49),
            ("Accounts Payable", 400.49),
            ("2680 - Taxes payable", 150.10),
            ("HST Received", 150.10),
            ("3500 - Common shares", 1500.40),
            ("Common Shares", 1500.40),
            # The income statement accounts aren't closed into the retained earnings at year end
            ("3600 - Retained earnings/deficit", 975.26),
            ("Accounts without a valid GIFI Code", 24.75),
            ("999992 Wrongly Tagged Asset", 24.75),
            ("Schedule 125 - Income Statement Information", ''),
            ("7000 - Revaluation surplus", 50.0),
            ("Foreign Exchange Gain", 50.0),
            ("8000 - Trade sales of goods and services", 1000.50),
            ("Sales Revenue", 1000.50),
            ("8320 - Purchases/cost of materials", 400.49),
            ("Cost of Goods Sold", 400.49),
            ("8811 - Office stationery and supplies", 99.50),
            ("Office Supplies", 99.50),
            ("9371 - Wheat", 300.0),
            ("Other Income", 300.0),
            ("Accounts without a valid GIFI Code", 75.25),
            ("999991 Untagged Expense", 75.25),
        ], options)

    def test_gifi_export(self):
        """ The export gives one row per GIFI code with a balance, in whole dollars even if the rounding is disabled on
        screen, with one amount column per compared period. The accounts without GIFI code aren't exported.
        """
        handler = self.env['l10n_ca.gifi.report.handler']
        self.assertEqual(handler._get_gifi_export_rows(self.report, self._get_options())[0], ["GIFI Code", "Description", "Amount"])

        options = self._get_options(unfold_all=True, integer_rounding_enabled=False, comparison={'filter': 'previous_period', 'number_period': 1})
        titles, rows = handler._get_gifi_export_rows(self.report, options)
        self.assertEqual([tuple(titles), *rows], [
            ("GIFI Code", "Description", "2025", "2024"),
            ("1002", "Deposits in Canadian banks and institutions - Canadian currency", 1851, 1700),
            ("1062", "Trade accounts receivable", 1151, 0),
            ("2621", "Trade payables", 400, 0),
            ("2680", "Taxes payable", 150, 0),
            ("3500", "Common shares", 1500, 1500),
            ("3600", "Retained earnings/deficit", 975, 200),
            ("7000", "Revaluation surplus", 50, 0),
            ("8000", "Trade sales of goods and services", 1001, 0),
            ("8320", "Purchases/cost of materials", 400, 0),
            ("8811", "Office stationery and supplies", 100, 0),
            ("9371", "Wheat", 300, 0),
        ])
