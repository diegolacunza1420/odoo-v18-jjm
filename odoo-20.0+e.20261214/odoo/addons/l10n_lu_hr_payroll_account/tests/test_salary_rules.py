# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date

from dateutil.relativedelta import relativedelta

from odoo.tests.common import freeze_time, tagged
from odoo.addons.hr_payroll_account.tests.common import TestPayslipValidationCommon


@tagged('post_install', 'post_install_l10n', '-at_install', 'payslips_validation')
@freeze_time('2024-01-01')
class TestPayslipValidation(TestPayslipValidationCommon):

    _test_user_groups = None  # FIXME list needed groups

    @classmethod
    @TestPayslipValidationCommon.setup_country('lu')
    def setUpClass(cls):
        super().setUpClass()
        resource_calendar = cls.env['resource.calendar'].create({
            'name': 'LUX Calendar',
            'company_id': cls.env.company.id,
            'full_time_required_hours': 40,
        })
        cls._setup_common(
            country=cls.env.ref('base.lu'),
            structure=cls.env.ref('l10n_lu_hr_payroll.hr_payroll_structure_lux_employee_salary'),
            structure_type=cls.env.ref('l10n_lu_hr_payroll.structure_type_employee_lux'),
            tz="Europe/Brussels",
            version_fields={
                'wage': 4000,
                'l10n_lu_meal_voucher_amount': 50.4,
                'contract_date_start': date(2024, 1, 1),
                'date_version': date(2024, 1, 1),
            },
            employee_fields={
                'l10n_lu_tax_credit_cis': True,
                'l10n_lu_tax_id_number': '123',
            },
            resource_calendar=resource_calendar,
        )

    def test_basic_payslip(self):
        self.version.wage = 4250
        self.version.l10n_lu_meal_voucher_amount = 0
        self.employee.l10n_lu_tax_credit_cis = False
        payslip = self._generate_payslip(date(2024, 1, 1), date(2024, 1, 31))
        payslip_results = {'BASIC': 4250.0, 'GROSS': 4250.0, 'HEALTH_FUND': 119.0, 'CASH_SICKNESS_FUND': 10.63, 'RETIREMENT_FUND': 340.0, 'DEPENDENCY_INSURANCE': 50.5, 'TOTAL_CONTRIBUTIONS': 520.13, 'WAGE_SUPPLEMENT_70_ALW': 0.0, 'OVERTIME_ALW': 0.0, 'OVERTIME_SUPPLEMENT_40_ALW': 0.0, 'TOTAL_ALLOWANCES': 0.0, 'TAXABLE_AMOUNT': 3780.37, 'TAXES': 534.6, 'CISSM': 0.0, 'NET_TEMP': 3195.27, 'NET': 3195.27}
        self._validate_payslip(payslip, payslip_results)

    def test_basic_payslip_with_benefits(self):
        self.version.write({
            'wage': 7500,
            'l10n_lu_meal_voucher_amount': 2.80,
            'l10n_lu_alw_vehicle': 300,
            'l10n_lu_bik_vehicle': 500,
            'l10n_lu_bik_vehicle_vat_included': False,
        })
        self.employee.write({
            'l10n_lu_deduction_ac_ae_daily': 7.26,
            'l10n_lu_deduction_fd_daily': 8.58,
            'l10n_lu_tax_credit_cis': True,
        })

        self.version.wage = 7500
        self.version.l10n_lu_meal_voucher_amount = 2.80
        payslip = self._generate_payslip(date(2024, 10, 1), date(2024, 10, 31))
        input_wage_supplement_70 = self.env.ref(
            'l10n_lu_hr_payroll.l10n_lu_employees_wage_supplement_70')
        input_overtime = self.env.ref(
            'l10n_lu_hr_payroll.l10n_lu_employees_overtime')
        input_wage_supplement_40 = self.env.ref(
            'l10n_lu_hr_payroll.l10n_lu_employees_overtime_supplement_40')
        input_wage_supplement_150 = self.env.ref(
            'l10n_lu_hr_payroll.l10n_lu_employees_overtime_supplement_150')
        input_wage_supplement_200 = self.env.ref(
            'l10n_lu_hr_payroll.l10n_lu_employees_overtime_supplement_200')

        payslip._set_input_values({
            input_wage_supplement_70.code: 10,
            input_overtime.code: 10,
            input_wage_supplement_40.code: 10,
            input_wage_supplement_150.code: 10,
            input_wage_supplement_200.code: 10,
        })
        payslip.compute_sheet()
        payslip_results = {'BASIC': 7500.0, 'VEHICLE_ALLOWANCE': 300.0, 'BIK_VEHICLE': 500.0, 'WAGE_SUPPLEMENT_70': 303.47, 'OVERTIME': 433.53, 'OVERTIME_SUPPLEMENT_150': 650.29, 'OVERTIME_SUPPLEMENT_200': 867.05, 'OVERTIME_SUPPLEMENT_40': 173.41, 'GROSS': 10727.75, 'CASH_SICKNESS_FUND': 20.26, 'DEPENDENCY_INSURANCE': 117.52, 'HEALTH_FUND': 253.04, 'RETIREMENT_FUND': 688.28, 'TOTAL_CONTRIBUTIONS': 1079.10, 'AC_AE': 181.5, 'FD': 214.5, 'OVERTIME_ALW': 421.39, 'OVERTIME_SUPPLEMENT_40_ALW': 173.41, 'WAGE_SUPPLEMENT_70_ALW': 303.47, 'TOTAL_ALLOWANCES': 1294.27, 'TAXABLE_AMOUNT': 8471.90, 'TAXES': 2474.6, 'CIS': 0.0, 'CISSM': 0.0, 'CIS_CI_CO2': 0.0, 'NET_TEMP': 7174.05, 'BIK_VEHICLE_NET': 500.0, 'MEAL_VOUCHERS': 50.4, 'NET': 6623.65}
        self._validate_payslip(payslip, payslip_results)

    def test_basic_payslip_incomplete_month(self):
        self.version.wage = 4250
        self.version.l10n_lu_meal_voucher_amount = 0
        self.employee.write({
            'l10n_lu_deduction_ac_ae_daily': 7.26,
            'l10n_lu_deduction_fd_daily': 8.58,
            'l10n_lu_tax_credit_cis': True,
        })
        payslip = self._generate_payslip(date(2024, 1, 1), date(2024, 1, 15))
        payslip_results = {'BASIC': 2032.61, 'GROSS': 2032.61, 'HEALTH_FUND': 56.91, 'CASH_SICKNESS_FUND': 5.08, 'RETIREMENT_FUND': 162.61, 'DEPENDENCY_INSURANCE': 23.88, 'TOTAL_CONTRIBUTIONS': 248.48, 'FD': 103.28, 'AC_AE': 87.39, 'WAGE_SUPPLEMENT_70_ALW': 0.0, 'OVERTIME_ALW': 0.0, 'OVERTIME_SUPPLEMENT_40_ALW': 0.0, 'TOTAL_ALLOWANCES': 190.67, 'TAXABLE_AMOUNT': 1617.34, 'TAXES': 168.8, 'CIS': -21.51, 'CIS_CI_CO2': -6.02, 'CISSM': 0.0, 'NET_TEMP': 1642.86, 'NET': 1642.86}
        self._validate_payslip(payslip, payslip_results)

    def _assert_cic(self, payslip, expected_cic):
        self.assertIn('CIC', payslip.line_ids.mapped('code'))
        self.assertAlmostEqual(payslip._get_line_values(['CIC'])['CIC'][payslip.id]['total'], -expected_cic, places=2)

    def test_cic_2026_scale(self):
        self.version.l10n_lu_meal_voucher_amount = 0
        # One wage per bracket of the CIC salarié 2026 scale. The 2024 wages are indexed
        # in June 2026 (944.43 to 992.24), hence the gross. CIC amounts are rounded up to the cent.
        expected_gross_and_cic_by_wage = {
            1050: (1103.15, 0),
            1150: (1208.22, 1.34),
            1700: (1786.06, 2.95),
            4000: (4202.49, 19.06),
            6000: (6303.74, 22),
            9100: (9560.67, 22.29),
            12000: (12607.48, 24),
            13700: (14393.54, 24.93),
            16000: (16809.97, 27.13),
        }
        for wage, (expected_gross, expected_cic) in expected_gross_and_cic_by_wage.items():
            with self.subTest(wage=wage):
                self.version.wage = wage
                payslip = self._generate_payslip(date(2026, 6, 1), date(2026, 6, 30))
                self.assertAlmostEqual(payslip._get_line_values(['GROSS'])['GROSS'][payslip.id]['total'], expected_gross, places=2)
                self._assert_cic(payslip, expected_cic)

        payslip = self._generate_payslip(date(2026, 5, 1), date(2026, 5, 31))
        self.assertNotIn('CIC', payslip.line_ids.mapped('code'))

    def test_cic_2026_catch_up(self):
        self.version.l10n_lu_meal_voucher_amount = 0
        # June to October are validated before the update, without CIC.
        # Indexed gross: 4202.49 (CIC 19.06) with a wage of 4000, 6303.74 (CIC 22) with 6000.
        # No tax ID in June, so no CIS and no CIC for that month.
        cic_rule = self.env.ref('l10n_lu_hr_payroll.l10n_lu_employees_cic')
        cic_rule.active = False
        for month, wage in [(6, 4000), (7, 4000), (8, 6000), (9, 6000), (10, 6000)]:
            self.employee.l10n_lu_tax_id_number = '123' if month > 6 else False
            self.version.wage = wage
            payslip = self._generate_payslip(date(2026, month, 1), date(2026, month, 1) + relativedelta(day=31))
            payslip.action_payslip_done()
        cic_rule.active = True

        # No CIS anymore in November: no CIC for November, but July to October are
        # still caught up (19.06 + 3 x 22). Computing it again does not pay twice.
        self.employee.l10n_lu_tax_credit_cis = False
        payslip = self._generate_payslip(date(2026, 11, 1), date(2026, 11, 30))
        self._assert_cic(payslip, 85.06)
        payslip.compute_sheet()
        self._assert_cic(payslip, 85.06)
        payslip.action_payslip_done()
        self.employee.l10n_lu_tax_credit_cis = True

        # A second October payslip, created late: the CIC is due on the October total
        # (12607.48, CIC 24) and the 22 of the first one were already caught up
        payslip = self._generate_payslip(date(2026, 10, 1), date(2026, 10, 31))
        self._assert_cic(payslip, 2)
        payslip.action_payslip_done()

        payslip = self._generate_payslip(date(2026, 12, 1), date(2026, 12, 31))
        self._assert_cic(payslip, 22)
        payslip.action_payslip_done()

        # A second December payslip only pays the CIC left on the December total
        payslip = self._generate_payslip(date(2026, 12, 1), date(2026, 12, 31))
        self._assert_cic(payslip, 2)

        payslip = self._generate_payslip(date(2027, 1, 1), date(2027, 1, 31))
        self.assertNotIn('CIC', payslip.line_ids.mapped('code'))
