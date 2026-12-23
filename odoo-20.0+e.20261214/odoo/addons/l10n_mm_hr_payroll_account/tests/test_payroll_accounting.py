# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date

from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.hr_payroll_account.tests.common import TestPayslipValidationCommon


@tagged('post_install', 'post_install_l10n', '-at_install', 'payslips_validation')
class TestL10nMmPayrollAccounting(TestPayslipValidationCommon):

    @classmethod
    @TestPayslipValidationCommon.setup_country('mm')
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_common(
            country=cls.env.ref('base.mm'),
            structure=cls.env.ref('l10n_mm_hr_payroll.hr_payroll_structure_mm_employee_salary'),
            structure_type=cls.env.ref('l10n_mm_hr_payroll.structure_type_employee_mm'),
            version_fields={
                'date_version': date(2025, 1, 1),
                'contract_date_start': date(2025, 1, 1),
                'wage': 1_000_000.0,
            },
            tz='Asia/Yangon',
        )

    def _amounts_by_account(self, move):
        amounts = {}
        for line in move.line_ids:
            debit, credit = amounts.get(line.account_id.code, (0.0, 0.0))
            amounts[line.account_id.code] = (debit + line.debit, credit + line.credit)
        return amounts

    def test_payroll_accounts_configuration(self):
        # The chart template loading configured the salary journal and the accounts of the rules
        rule = self.env.ref
        self.assertEqual(self.structure.journal_id.code, 'SLR')
        self.assertEqual(self.structure.journal_id.default_account_id.code, '6005')
        self.assertEqual(rule('l10n_mm_hr_payroll.l10n_mm_rule_basic').account_debit.code, '6005')
        self.assertEqual(rule('l10n_mm_hr_payroll.l10n_mm_rule_net').account_credit.code, '2120')
        self.assertTrue(rule('l10n_mm_hr_payroll.l10n_mm_rule_net').employee_move_line)
        self.assertEqual(rule('l10n_mm_hr_payroll.l10n_mm_rule_ssb_employee').account_debit.code, '2230')
        self.assertEqual(rule('l10n_mm_hr_payroll.l10n_mm_rule_paye').account_debit.code, '2025')
        employer = rule('l10n_mm_hr_payroll.l10n_mm_rule_ssb_employer')
        self.assertEqual((employer.account_debit.code, employer.account_credit.code), ('6005', '2230'))

    def test_payslip_journal_entry(self):
        # 1,000,000 wage and 200,000 monthly allowance in April 2026, no dependant:
        #   staff costs   6005  1,200,000 + employer 2% + 1% of the 300,000 ceiling = 1,209,000
        #   social sec.   2230  2% + 2% + 1% of 300,000 = 15,000
        #   PAYE          2025  (14,400,000 - 2,880,000 - 72,000) taxable: 544,800 / 12 = 45,400
        #   employees     2120  net 1,200,000 - 6,000 - 45,400 = 1,148,600
        monthly_allowance = self.env.ref('l10n_mm_hr_payroll.l10n_mm_rule_other_monthly_allowance')
        payslip = self._generate_payslip(
            date(2026, 4, 1), date(2026, 4, 30),
            input_line_ids=[Command.create({'salary_rule_id': monthly_allowance.id, 'amount': 200_000})],
        )
        self._validate_payslip(payslip, {
            'BASIC': 1_000_000,
            'OTHER_MONTHLY_ALW': 200_000,
            'SSB_EMP': -6_000,
            'PAYE': -45_400,
            'NET': 1_148_600,
        }, skip_lines=True)

        payslip.action_payslip_done()

        move = payslip.move_id
        self.assertTrue(move, "The validated payslip must generate a journal entry")
        self.assertEqual(move.journal_id, self.structure.journal_id)
        self.assertEqual(move.date, date(2026, 4, 30))
        self.assertEqual(self._amounts_by_account(move), {
            '6005': (1_209_000.0, 0.0),
            '2230': (0.0, 15_000.0),
            '2025': (0.0, 45_400.0),
            '2120': (0.0, 1_148_600.0),
        })
        self.assertFalse(move.line_ids.filtered(lambda line: line.name == 'Adjustment Entry'),
                         "Every payslip line reaching the net must have its accounts")
        net_line = move.line_ids.filtered(lambda line: line.account_id.code == '2120')
        self.assertEqual(net_line.partner_id, self.employee.work_contact_id)

    def test_advance_recovery_journal_entry(self):
        # A recovered advance is credited to the advances to the employees
        rule = self.env.ref
        payslip = self._generate_payslip(
            date(2026, 4, 1), date(2026, 4, 30),
            input_line_ids=[
                Command.create({'salary_rule_id': rule('l10n_mm_hr_payroll.l10n_mm_rule_advance_recovery').id, 'amount': 100_000}),
            ],
        )
        payslip.action_payslip_done()
        amounts = self._amounts_by_account(payslip.move_id)
        self.assertEqual(amounts['1470'], (0.0, 100_000.0))
        # 12,000,000 - 2,400,000 - 72,000 taxable: 376,400 / 12 = 31,367 of tax
        self.assertEqual(amounts['2120'], (0.0, 1_000_000.0 - 6_000 - 31_367 - 100_000))
        self.assertEqual(sum(payslip.move_id.line_ids.mapped('debit')), sum(payslip.move_id.line_ids.mapped('credit')))
