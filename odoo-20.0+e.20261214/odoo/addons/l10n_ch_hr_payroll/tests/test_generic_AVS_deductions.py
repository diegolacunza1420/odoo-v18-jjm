# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date

from dateutil.relativedelta import relativedelta
from odoo.tests.common import tagged, TransactionCase
from freezegun import freeze_time


@tagged('post_install_l10n', 'post_install', '-at_install', 'swissdec_payroll')
class TestGenericAVSDeductions(TransactionCase):
    @freeze_time("2026-02-28")
    def setUp(self):
        super().setUp()
        self.company_ch = self.env['res.company'].create({
            'name': 'Swiss Comp.',
            'country_id': self.env.ref('base.ch').id,
            'currency_id': self.env.ref('base.CHF').id,
        })
        self.struct = self.env.ref('l10n_ch_hr_payroll.hr_payroll_structure_ch_elm')
        social_insurance = self.env['l10n.ch.social.insurance'].create({
            'name': 'Test Social Insurance',
            'insurance_code': '048.000',
        })
        self.employee = self.env['hr.employee'].create({
            'name': 'Swiss Test Employee',
            'company_id': self.company_ch.id,
            'date_version': '2026-01-01',
            'contract_date_start': '2026-01-01',
            'wage': 6000.0,
            'structure_type_id': self.env.ref('l10n_ch_hr_payroll.structure_type_employee_ch').id,
            'l10n_ch_social_insurance_id': social_insurance.id,
            'l10n_ch_has_monthly': True,
        })

    @freeze_time("2026-02-28")
    def _create_test_payslip(self):
        return self.env['hr.payslip'].create({
            'employee_id': self.employee.id,
            'struct_id': self.struct.id,
            'date_from': '2026-02-01',
            'date_to': '2026-02-28',
        })

    @freeze_time("2026-02-28")
    def test_generic_avs_deductions(self):
        input_codes = ['5400', '5401', '5402', '5403', '5404', '5405', '5406', '5407', '5408', '7400', '7401', '7402', '7403', '7404', '7405', '7406', '7407', '7408']
        payslip = self._create_test_payslip()
        payslip.write({'input_line_ids': [
            (0, 0, {
                'salary_rule_id': self.env.ref(f"l10n_ch_hr_payroll.l10n_ch_elm_rule_{input_code}").id,
                'amount': 1.1 + 0.01 * i
            }) for i, input_code in enumerate(input_codes)
        ]})
        payslip.compute_sheet()
        for i, input_code in enumerate(input_codes):
            line_code = "AVS.GENERIC"
            if input_code.startswith('7'):
                line_code += ".COMP"
            if int(input_code[-1]):
                line_code += f".{int(input_code[-1]) + 1}"
            payslip_line = payslip.line_ids.filtered(lambda l: l.code == line_code)
            self.assertTrue(payslip_line, f"Rule {input_code} line is not there")
            rate = 1.1 + 0.01 * i
            self.assertAlmostEqual(payslip_line.rate, rate * (1 if input_code.startswith('7') else -1), 2)
            self.assertEqual(payslip_line.amount, 6000)

    def _confirm_13th_month_payslip(self, month, pay_13th, manual_13th_month=None):
        date_from = date(2026, month, 1)
        payslip = self.env['hr.payslip'].create({
            'name': "Payslip Test",
            'employee_id': self.employee.id,
            'struct_id': self.struct.id,
            'date_from': date_from,
            'date_to': date_from + relativedelta(day=31),
            'l10n_ch_pay_13th_month': pay_13th,
        })
        if manual_13th_month:
            payslip.write({'input_line_ids': [(0, 0, {
                'salary_rule_id': self.env.ref('l10n_ch_hr_payroll.l10n_ch_elm_rule_WT_1200').id,
                'amount': manual_13th_month,
            })]})
        payslip.compute_sheet()
        payslip.action_payslip_done()
        return payslip

    def _get_13th_month(self, payslip):
        return round(sum(payslip.line_ids.filtered(lambda l: l.code == '13THMONTH').mapped('total')), 2)

    @freeze_time("2026-12-31")
    def test_13th_month_paid_monthly(self):
        self.employee.write({'wage': 5000, 'l10n_ch_thirteen_month': True})
        paid = [self._get_13th_month(self._confirm_13th_month_payslip(month, pay_13th=True)) for month in range(1, 13)]
        self.assertEqual(paid, [416.65] * 11 + [416.85])

    @freeze_time("2026-12-31")
    def test_13th_month_paid_monthly_departure(self):
        self.employee.write({'wage': 5000, 'l10n_ch_thirteen_month': True, 'contract_date_end': date(2026, 6, 30)})
        paid = [self._get_13th_month(self._confirm_13th_month_payslip(month, pay_13th=True)) for month in range(1, 7)]
        self.assertEqual(paid, [416.65] * 5 + [416.75])

    @freeze_time("2026-12-31")
    def test_13th_month_paid_yearly(self):
        self.employee.write({'wage': 9500, 'l10n_ch_thirteen_month': True})
        paid = [self._get_13th_month(self._confirm_13th_month_payslip(month, pay_13th=month == 12)) for month in range(1, 13)]
        self.assertEqual(paid, [0] * 11 + [9500])

    @freeze_time("2026-12-31")
    def test_13th_month_manual_payout_deducted(self):
        self.employee.write({'wage': 5000, 'l10n_ch_thirteen_month': True})
        paid = [
            self._get_13th_month(self._confirm_13th_month_payslip(
                month, pay_13th=month == 12, manual_13th_month=3000 if month == 6 else None))
            for month in range(1, 13)
        ]
        self.assertEqual(paid, [0] * 5 + [3000] + [0] * 5 + [2000])

    @freeze_time("2026-12-31")
    def test_13th_month_partial_payout(self):
        self.employee.write({'wage': 5000, 'l10n_ch_thirteen_month': True})
        paid = [
            self._get_13th_month(self._confirm_13th_month_payslip(
                month, pay_13th=month in (6, 12), manual_13th_month=1000 if month == 6 else None))
            for month in range(1, 13)
        ]
        self.assertEqual(paid, [0] * 5 + [1000] + [0] * 5 + [4000])

    @freeze_time("2026-12-31")
    def test_13th_month_corrected_payslip(self):
        self.employee.write({'wage': 5000, 'l10n_ch_thirteen_month': True})
        payslips = [self._confirm_13th_month_payslip(month, pay_13th=month in (6, 12)) for month in range(1, 12)]
        self.assertEqual(self._get_13th_month(payslips[5]), 2500)
        payslips[2].action_payslip_cancel()
        self.employee.wage = 6000
        self._confirm_13th_month_payslip(3, pay_13th=False)
        self.employee.wage = 5000
        december = self._confirm_13th_month_payslip(12, pay_13th=True)
        self.assertEqual(self._get_13th_month(december), 2583.35)

    @freeze_time("2026-02-28")
    def test_line_total_rounding(self):
        """The line totals are rounded to 5 cents, or to the cent for the rules without 5 cents rounding
        and for the companies outside Switzerland."""
        payslip = self._create_test_payslip()
        five_cents_rule = self.env.ref('l10n_ch_hr_payroll.l10n_ch_elm_rule_1000')
        cent_rule = self.env.ref('l10n_ch_hr_payroll.l10n_ch_elm_rule_hol_alw_base')
        self.assertAlmostEqual(payslip._get_payslip_line_total(83.3333, 1, 100, five_cents_rule), 83.35, places=4)
        self.assertAlmostEqual(payslip._get_payslip_line_total(83.3333, 1, 100, cent_rule), 83.33, places=4)

        self.company_ch.country_id = self.env.ref('base.be')
        self.assertAlmostEqual(
            payslip._get_payslip_line_total(83.3333, 1, 100, five_cents_rule), 83.33, places=4,
            msg="The 5 cents rounding only applies to the Swiss companies",
        )
