# Part of Odoo. See LICENSE file for full copyright and licensing details.
import datetime
from datetime import date
from dateutil.relativedelta import relativedelta
from freezegun import freeze_time

from odoo.fields import Command
from odoo.tests import tagged
from odoo.addons.hr_payroll_account.tests.common import TestPayslipValidationCommon


@tagged('post_install', 'post_install_l10n', '-at_install', 'payslips_validation')
class TestPayslipValidation(TestPayslipValidationCommon):

    _test_user_groups = None  # FIXME list needed groups

    @classmethod
    @TestPayslipValidationCommon.setup_country('ae')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids += cls.env.ref('hr_payroll.group_hr_payroll_user')
        cls._setup_common(
            country=cls.env.ref('base.ae'),
            structure=cls.env.ref('l10n_ae_hr_payroll.uae_employee_payroll_structure'),
            structure_type=cls.env.ref('l10n_ae_hr_payroll.uae_employee_payroll_structure_type'),
            version_fields={
                'wage': 40000.0,
                'l10n_ae_housing_allowance': 400.0,
                'l10n_ae_transportation_allowance': 220.0,
                'l10n_ae_other_allowances': 100.0,
                'l10n_ae_airfare_allowance': 700.0,
                'l10n_ae_is_dews_applied': True,
            }
        )

        cls.work_entry_types = {
            entry_type.code: entry_type
            for entry_type in cls.env['hr.work.entry.type'].search([('country_id', '=', cls.env.ref('base.ae').id)])
        }
        (
            cls.env.ref('hr_work_entry.uae_work_entry_type_unpaid_leave') +
            cls.env.ref("hr_work_entry.uae_work_entry_type_sick_leave")
        ).sudo().requires_allocation = False

    def _get_payslip_property_amount(self, payslip, id):
        return payslip._get_input_line_amount(id)

    @classmethod
    def _create_worked_days(cls, name=False, code=False, number_of_days=0, number_of_hours=0, version_id=False):
        return Command.create({
            'name': name,
            'work_entry_type_id': cls.work_entry_types[code].id,
            'code': code,
            'number_of_days': number_of_days,
            'number_of_hours': number_of_hours,
            'version_id': version_id
        })

    def _test_eos_calculation(self, start_date, dismissal_date, payslip_start, payslip_end,
                            expected_eos, has_unpaid_leave=False, wage=15000.0, expected_eospc=None,
                            prior_months=0):
        """Helper method to test end of service salary rule calculations."""
        employee = self.env['hr.employee'].create({
            'name': 'Test Employee',
            'structure_type_id': self.env.ref('l10n_ae_hr_payroll.uae_employee_payroll_structure_type').id,
            'country_id': self.env.ref('base.ae').id,
            'wage': wage,
            'date_version': start_date,
            'contract_date_start': start_date,
        })

        # Generate prior payslips to accrue EOSP provisions
        for i in range(1, prior_months + 1):
            prior_start = payslip_start.replace(day=1) - relativedelta(months=i)
            prior_end = prior_start + relativedelta(months=1, days=-1)

            prior_payslip = self._generate_payslip(prior_start, prior_end, employee_id=employee.id, version_id=employee.version_id.id)
            prior_payslip.compute_sheet()
            prior_payslip.action_payslip_done()

        if has_unpaid_leave:
            self.env['hr.leave'].create({
                'name': 'Unpaid Leave',
                'employee_id': employee.id,
                'work_entry_type_id': self.env.ref('hr_work_entry.uae_work_entry_type_unpaid_leave').id,
                'request_date_from': date(2025, 8, 4),
                'request_date_to': date(2025, 8, 8),
            })

        departure_notice = self.env['hr.employee.departure'].create({
            'employee_id': employee.id,
            'dismissal_date': dismissal_date,
            'departure_reason_id': self.env.ref('l10n_ae_hr_payroll.departure_termination_employer_with_notice').id,
            'departure_description': 'foo',
        })
        departure_notice.action_register()

        payslip = self._generate_payslip(payslip_start, payslip_end, employee_id=employee.id, version_id=employee.version_id.id)
        payslip.compute_sheet()
        self.assertEqual(
            payslip._get_line_values(['EOS'])['EOS'][payslip.id]['total'],
            expected_eos,
            "End of Service calculation is incorrect"
        )

        if expected_eospc is not None:
            self.assertEqual(
                payslip._get_line_values(['EOSPC'])['EOSPC'][payslip.id]['total'],
                expected_eospc,
                "End of Service Provision Correction calculation is incorrect"
            )

    def test_payslip_1(self):
        """Case: a full January 2024 for the common employee - 40_000 wage, 400 + 220 + 100
        allowances, DEWS applied, contract running since 1 January 2016.
        Expected: a whole month worked, so nothing prorates.

        January 2024 holds 23 working days on the standard Mon-Fri 8h calendar.
        total salary = 40_000 + 400 + 220 + 100 = 40_720 AED/month
        daily wage = 40_720 / 23 = 1_770.43 AED/day

        BASIC    = 40_000 AED                      contract paid: the wage, unprorated
        ALW      = 400 + 220 + 100 = 720 AED
        EOSP     = 40_000 / 12 = 3_333.33 AED      8 years of service, so the full rate, not 0.7
        ALP      = 1_770.43 AED/day * 30/12 = 4_426.09 AED
        SICC     = 40_720 * 15% = 6_108.00 AED     GPSSA company rate
        SIEC     = 40_720 * 11% = -4_479.20 AED    GPSSA employee rate, from 31/10/2023
        DEWSCOMP = 40_000 * 8.33% = 3_332.00 AED   at or above 5 years of service

        GROSS   = 40_000 + 720                              = 40_720.00 AED
        NET     = 40_720 - 4_479.20                         = 36_240.80 AED
        NETCOST = 36_240.80 + 6_108 + 4_479.20 + 3_332      = 50_160.00 AED
                  NETCOST sums the COMP rules - SICC, SIEC, DEWSCOMP. EOSP and ALP sit in
                  their own provision category, so they stay out of it.
        """
        payslip = self._generate_payslip(date(2024, 1, 1), date(2024, 1, 31))
        payslip_results = {'BASIC': 40000.0, 'HOUALLOW': 400.0, 'TRAALLOW': 220.0, 'OTALLOW': 100.0, 'EOSP': 3333.33, 'ALP': 4426.09, 'SICC': 6108.0, 'SIEC': -4479.2, 'DEWSCOMP': 3332.0, 'GROSS': 40720.0, 'NET': 36240.8, 'NETCOST': 50160.0}
        self._validate_payslip(payslip, payslip_results)

    def test_payslip_2(self):
        """Case: the January 2024 payslip of test_payslip_1, plus seven payslip inputs.
        Expected: each input lands on its own line, and only the earnings reach GROSS.

        earnings   = 1_000 arrears + 2_000 other earnings + 300 overtime allowance
                     + 400 bonus + 600 other allowance = 4_300 AED
        deductions = 500 salary deduction + 200 other deduction = 700 AED

        Inputs do not touch the version-derived lines, so those repeat test_payslip_1:
        EOSP 3_333.33, ALP 4_426.09, SICC 6_108, SIEC -4_479.20, DEWSCOMP 3_332.

        GROSS   = 40_720 + 4_300                            = 45_020.00 AED
        NET     = 45_020 - 4_479.20 - 500 - 200             = 39_840.80 AED
        NETCOST = 39_840.80 + 6_108 + 4_479.20 + 3_332      = 53_760.00 AED
        """
        payslip = self._generate_payslip(date(2024, 1, 1), date(2024, 1, 31))
        input_salary_arrears_rule_id = self.env.ref('l10n_ae_hr_payroll.uae_salary_arrears_salary_rule')
        input_other_earnings_rule_id = self.env.ref('l10n_ae_hr_payroll.uae_other_earnings_salary_rule')
        input_salary_deduction_rule_id = self.env.ref('l10n_ae_hr_payroll.uae_salary_deduction_salary_rule')
        input_other_deduction_rule_id = self.env.ref('l10n_ae_hr_payroll.uae_other_deduction_salary_rule')
        input_overtime_allowance_rule_id = self.env.ref('l10n_ae_hr_payroll.uae_salary_rule_overtime_allowance')
        input_bonus_rule_id = self.env.ref('l10n_ae_hr_payroll.uae_bonus_salary_rule')
        input_other_allowance_rule_id = self.env.ref('l10n_ae_hr_payroll.uae_salary_rule_other_allowance')

        payslip._set_input_values({
            input_salary_arrears_rule_id.code: 1000,
            input_other_earnings_rule_id.code: 2000,
            input_salary_deduction_rule_id.code: 500,
            input_other_deduction_rule_id.code: 200,
            input_overtime_allowance_rule_id.code: 300,
            input_bonus_rule_id.code: 400,
            input_other_allowance_rule_id.code: 600,
        })

        payslip.compute_sheet()

        payslip_results = {'BASIC': 40000.0, 'BONUS': 400.0, 'OTALLOWINP': 600.0, 'OTHER_DEDUCTIONS': -200.0, 'OTHER_EARNINGS': 2000.0, 'OVERTIMEALLOWINP': 300.0, 'SALARY_ARREARS': 1000.0, 'SALARY_DEDUCTIONS': -500.0, 'HOUALLOW': 400.0, 'TRAALLOW': 220.0, 'OTALLOW': 100.0, 'EOSP': 3333.33, 'ALP': 4426.09, 'SICC': 6108.0, 'SIEC': -4479.2, 'DEWSCOMP': 3332.0, 'GROSS': 45020.0, 'NET': 39840.8, 'NETCOST': 53760.0}
        self._validate_payslip(payslip, payslip_results)

    def test_airfare_allowance(self):
        """Case: the January 2024 payslip with 2 air tickets requested.
        Expected: the tickets are paid on their own line and lift the allowance total; nothing
        else about the payslip moves.

        The rule pays version.l10n_ae_airfare_allowance per ticket, as a quantity times a rate:
        AIRFARE_ALLOWANCE = 700 AED/ticket * 2 tickets = 1_400.00 AED

        The airfare field is not one of the basic allowances, so it stays out of
        l10n_ae_total_salary (hr_version.py:63-66). The contractual wage is therefore still
        40_720 AED, and every figure derived from it repeats test_payslip_1 unchanged:
        EOSP 3_333.33, ALP 4_426.09, SICC 6_108, SIEC -4_479.20, DEWSCOMP 3_332.

        Only the ALW category moves:
        GROSS   = 40_720 + 1_400                            = 42_120.00 AED
        NET     = 42_120 - 4_479.20                          = 37_640.80 AED
        NETCOST = 37_640.80 + 6_108 + 4_479.20 + 3_332       = 51_560.00 AED
        """
        airfare_allowance_rule = self.env.ref('l10n_ae_hr_payroll.uae_airfare_allowance_salary_rule')
        payslip = self._generate_payslip(date(2024, 1, 1), date(2024, 1, 31))
        payslip._set_input_value(airfare_allowance_rule.code, 2)
        payslip.compute_sheet()
        payslip_results = {'BASIC': 40000.0, 'HOUALLOW': 400.0, 'TRAALLOW': 220.0, 'OTALLOW': 100.0, 'AIRFARE_ALLOWANCE': 1400.0, 'EOSP': 3333.33, 'ALP': 4426.09, 'SICC': 6108.0, 'SIEC': -4479.2, 'DEWSCOMP': 3332.0, 'GROSS': 42120.0, 'NET': 37640.8, 'NETCOST': 51560.0}
        self._validate_payslip(payslip, payslip_results)

    def test_instant_pay_payslip_generation(self):
        """Case: an instant-pay payslip for March 2023 carrying five inputs.
        Expected: the instant-pay structure passes each input straight through - it holds no
        wage, no allowance and no social insurance rule.

        ALLOW =  1_000 AED   allowance
        COMM  =    800 AED   commission
        ADV   =  1_500 AED   salary advance
        LOAN  =  1_200 AED   loan advance
        DED   =   -700 AED   deduction

        NET = 1_000 + 800 + 1_500 + 1_200 - 700 = 3_800.00 AED
        """
        instant_pay_structure = self.env.ref('l10n_ae_hr_payroll.l10n_ae_uae_instant_pay')
        payslip = self._generate_payslip(date(2023, 3, 1), date(2023, 3, 31), struct_id=instant_pay_structure.id)
        input_allowance_salary_rule_id = self.env.ref('l10n_ae_hr_payroll.l10n_ae_uae_instant_pay_allowance')
        input_commission_salary_rule_id = self.env.ref('l10n_ae_hr_payroll.l10n_ae_uae_instant_pay_commission')
        input_salary_advance_rule_id = self.env.ref('l10n_ae_hr_payroll.l10n_ae_uae_instant_pay_salary_advance')
        input_load_advance_rule_id = self.env.ref('l10n_ae_hr_payroll.l10n_ae_uae_instant_pay_loan_advance')
        input_deduction_rule_id = self.env.ref('l10n_ae_hr_payroll.l10n_ae_uae_instant_pay_deduction')
        payslip._set_input_values({
            input_allowance_salary_rule_id.code: 1000,
            input_commission_salary_rule_id.code: 800,
            input_salary_advance_rule_id.code: 1500,
            input_load_advance_rule_id.code: 1200,
            input_deduction_rule_id.code: 700,
        })
        payslip.compute_sheet()

        payslip_results = {'ALLOW': 1000.00, 'COMM': 800.00, 'ADV': 1500.00, 'LOAN': 1200.00, 'DED': -700.00, 'NET': 3800.00}
        self._validate_payslip(payslip, payslip_results)

    def test_salary_advance(self):
        instant_pay_structure = self.env.ref('l10n_ae_hr_payroll.l10n_ae_uae_instant_pay')
        uae_employee_structure = self.env.ref('l10n_ae_hr_payroll.uae_employee_payroll_structure')
        input_salary_advance_rule_id = self.env.ref('l10n_ae_hr_payroll.l10n_ae_uae_instant_pay_salary_advance')
        input_advance_recovery_rule_id = self.env.ref('l10n_ae_hr_payroll.l10n_ae_uae_employee_payroll_structure_advance_recovery')
        # First salary advance payslip of 500 on 01/09/2024 and setting the advance amount to 500 and validate the payslip
        test_saladv_payslip1 = self._generate_payslip(
            date(2024, 9, 1), date(2024, 9, 30), struct_id=instant_pay_structure.id
        )
        test_saladv_payslip1._set_input_values({
            input_salary_advance_rule_id.code: 500,
        })
        test_saladv_payslip1.compute_sheet()
        test_saladv_payslip1.action_payslip_done()

        # Second salary advance payslip of 200 on 15/09/2024
        test_saladv_payslip2 = self._generate_payslip(
            date(2024, 9, 15), date(2024, 9, 30), struct_id=instant_pay_structure.id
        )
        test_saladv_payslip2._set_input_values({
            input_salary_advance_rule_id.code: 200,
        })

        test_saladv_payslip2.compute_sheet()
        test_saladv_payslip2.action_payslip_done()

        # September monthly payslip
        test_payslip_sept = self._generate_payslip(
            date(2024, 9, 1), date(2024, 9, 30), struct_id=uae_employee_structure.id
        )
        test_payslip_sept._compute_input_line_ids()
        # September monthly pay should have salary advance recovery = 700 by default
        amount_rec = self._get_payslip_property_amount(test_payslip_sept, input_advance_recovery_rule_id.code)
        self.assertEqual(amount_rec, 700)
        # Changing the recovery amount to 500 and validate the payslip
        test_payslip_sept._set_input_value('ADVREC', 500)
        test_payslip_sept.compute_sheet()
        test_payslip_sept.action_payslip_done()
        amount_rec = self._get_payslip_property_amount(test_payslip_sept, input_advance_recovery_rule_id.code)
        self.assertEqual(amount_rec, 500)

        # Third salary advance payslip of 300 on 1/10/2024
        test_saladv_payslip3 = self._generate_payslip(
            date(2024, 10, 1), date(2024, 10, 31), struct_id=instant_pay_structure.id
        )
        test_saladv_payslip3._set_input_values({
            input_salary_advance_rule_id.code: 300,
        })
        test_saladv_payslip3.compute_sheet()
        test_saladv_payslip3.action_payslip_done()

        # October monthly pay should have salary advance recovery = 500 (200+300) by default
        test_payslip_oct = self._generate_payslip(
            date(2024, 10, 1), date(2024, 10, 31), struct_id=uae_employee_structure.id
        )
        test_payslip_oct._compute_input_line_ids()
        test_payslip_oct.compute_sheet()
        test_payslip_oct.action_payslip_done()

        amount_rec = self._get_payslip_property_amount(test_payslip_oct, input_advance_recovery_rule_id.code)
        self.assertEqual(amount_rec, 500)

        # November monthly pay should have salary advance recovery = 0
        test_payslip_nov = self._generate_payslip(
            date(2024, 11, 1), date(2024, 11, 30), struct_id=uae_employee_structure.id
        )
        test_payslip_nov._compute_input_line_ids()
        test_payslip_nov.compute_sheet()
        test_payslip_nov.action_payslip_done()
        amount_rec = self._get_payslip_property_amount(test_payslip_nov, input_advance_recovery_rule_id.code)
        self.assertEqual(amount_rec, 0)

    @freeze_time("2017-02-20")
    def test_end_of_service_salary_rule_1(self):
        """Case: Employee worked 2 years, 8 months, and 15 days
        Expected: Calculate EOS for 2 years, 8 months and 15 days
        (2 years * 12 month / year) + 8 months = 32 months
        because the total is less than 6 years, ratio = 21 / 30
        (15_000 AED/year) * ratio * (1/12 year/month) = 875 AED/month
        (15_000 AED/year) * ratio * (1/365 year/day) ~ 28.77 AED/day

        total = 32 months * 875 AED/month = 28_000 AED
                15 days * 28.77 AED/day ~ 432 AED       +
              = 28_432 AED
        """
        self._test_eos_calculation(
            start_date=date(2014, 6, 4),
            dismissal_date=date(2017, 2, 19),
            payslip_start=date(2017, 2, 1),
            payslip_end=date(2017, 2, 28),
            expected_eos=28_432.0,
            expected_eospc=26_682.0,  # 28_432.0 - (2 * 875.0)
            prior_months=2
        )

    @freeze_time("2025-01-31")
    def test_end_of_service_salary_rule_2(self):
        """Case: Employee worked 5 years, 5 months, and 17 days
        Expected: Calculate EOS for 5 years, 5 months and 17 days
        (5 years * 12 month / year) + 5 months = 65 months
        because the total is less than 6 years, ratio = 21 / 30
        (15_000 AED/year) * ratio * (1/12 year/month) = 875 AED/month
        (15_000 AED/year) * ratio * (1/365 year/day) ~ 28.77 AED/day

        total = 65 months * 875 AED/month = 56_875 AED
                17 days * 28.77 AED/day ~ 490 AED       +
              = 57_365 AED
        """
        self._test_eos_calculation(
            start_date=date(2019, 7, 22),
            dismissal_date=date(2025, 1, 8),
            payslip_start=date(2025, 1, 1),
            payslip_end=date(2025, 1, 31),
            expected_eos=57_365.0,
            expected_eospc=55_615.0,  # 57_365.0 - (2 * 875.0)
            prior_months=2
        )

    @freeze_time("2025-01-31")
    def test_end_of_service_salary_rule_3(self):
        """Case: Employee worked 6 years, 5 months, and 17 days
        Expected: Calculate EOS for 6 years, 5 months and 17 days
        (6 years * 12 month / year) + 5 months = 77 months
        because the total is greater than 6 years, ratio = 1
        (15_000 AED/year) * ratio * (1/12 year/month) = 1250 AED/month
        (15_000 AED/year) * ratio * (1/365 year/day) ~ 41.1 AED/day

        total = 60 months * 1250 * (21/30) AED/month = 52_500 AED
                17 months * 1250 AED/month = 21_250 AED
                17 days * 41.1 AED/day ~ 699 AED       +
              = 74_449 AED
        """
        self._test_eos_calculation(
            start_date=date(2018, 7, 22),
            dismissal_date=date(2025, 1, 8),
            payslip_start=date(2025, 1, 1),
            payslip_end=date(2025, 1, 31),
            expected_eos=74_449.0,
            expected_eospc=71_949.0,  # 74_449.0 - (2 * 1250.0)
            prior_months=2
        )

    @freeze_time("2025-09-01")
    def test_end_of_service_salary_rule_4(self):
        """Case: Employee worked 2 years, 8 months, and 15 days with 5 unpaid days
        Expected: Calculate EOS for 2 years, 8 months and 10 days
        (2 years * 12 month / year) + 8 months = 32 months
        because the total is less than 6 years, ratio = 21 / 30
        (15_000 AED/year) * ratio * (1/12 year/month) = 875 AED/month
        (15_000 AED/year) * ratio * (1/365 year/day) ~ 28.77 AED/day

        total = 32 months * 875 AED/month = 28000 AED
                10 days * 28.77 AED/day ~ 288 AED       +
              = 28_288 AED
        """
        self._test_eos_calculation(
            start_date=date(2022, 12, 16),
            dismissal_date=date(2025, 8, 31),
            payslip_start=date(2025, 8, 1),
            payslip_end=date(2025, 8, 31),
            expected_eos=28_288.0,
            expected_eospc=26_538.0,  # 28_288.0 - (2 * 875.0)
            has_unpaid_leave=True,
            prior_months=2
        )

    @freeze_time("2025-09-01")
    def test_end_of_service_salary_rule_5(self):
        """Case: Employee worked 6 years and 3 days with 5 unpaid days
        Expected: Calculate EOS for 5 years, 11 months and 29 days
        (5 years * 12 month / year) + 11 months = 71 months
        because the total is less than 6 years, ratio = 21 / 30
        (15_000 AED/year) * ratio * (1/12 year/month) = 875 AED/month
        (15_000 AED/year) * ratio * (1/365 year/day) ~ 28.77 AED/day

        total = 71 months * 875 AED/month = 62_125 AED
                29 days * 28.77 AED/day ~ 835 AED       +
              = 62_960 AED
        """
        self._test_eos_calculation(
            start_date=date(2019, 8, 28),
            dismissal_date=date(2025, 8, 31),
            payslip_start=date(2025, 8, 1),
            payslip_end=date(2025, 8, 31),
            expected_eos=62_960.0,
            expected_eospc=61_210.0,  # 62_960.0 - (2 * 875.0)
            has_unpaid_leave=True,
            prior_months=2
        )

    @freeze_time("2025-09-01")
    def test_end_of_service_salary_rule_6(self):
        """Case: Employee worked 7 years and 3 days with 5 unpaid days
        Expected: Calculate EOS for 6 years, 11 months and 29 days
        (6 years * 12 month / year) + 11 months = 83 months
        because the total is greater than 6 years, ratio = 1
        (15_000 AED/year) * ratio * (1/12 year/month) = 1250 AED/month
        (15_000 AED/year) * ratio * (1/365 year/day) ~ 41.1 AED/day

        total = 60 months * 1250 * (21/30) AED/month = 52_500 AED
                23 months * 1250 AED/month = 28_750 AED
                29 days * 41.1 AED/day ~ 1192 AED       +
              = 82_442 AED
        """
        self._test_eos_calculation(
            start_date=date(2018, 8, 28),
            dismissal_date=date(2025, 8, 31),
            payslip_start=date(2025, 8, 1),
            payslip_end=date(2025, 8, 31),
            expected_eos=82_442.0,
            expected_eospc=79_942.0,  # 82442 - (2 * 1250)
            has_unpaid_leave=True,
            prior_months=2
        )

    def test_payslip_attendance_1(self):
        """Case: July 2025 for a monthly, attendance-based (so time-paid) employee on a 5_000
        wage plus 2_000 + 1_000 + 100 allowances, DEWS off, hired 1 January 2025. Worked days:
        11 attendance, 3 paid leave, 3 fully-paid sick, 2 unpaid, 4 out of contract.
        Expected: pay follows the hours actually earned, provisions follow the days owed.

        July 2025 holds 23 working days = 184 scheduled hours.
        paid hours = 88 attendance + 24 paid leave + 24 sick = 136 of 184
                     unpaid and out-of-contract hours are rate 0, so they earn nothing
        total salary = 5_000 + 2_000 + 1_000 + 100 = 8_100 AED/month
        daily wage = 8_100 / 23 = 352.17 AED/day

        BASIC    = the three paid lines at 5_000/184 = 27.1739 AED/h, each rounded to fils:
                   2_391.30 + 652.17 + 652.17 = 3_695.64 AED
                   (a fils under 5_000 * 136/184, because every line rounds on its own)
        HOUALLOW = 2_000 * 136/184 = 1_478.26 AED   a monthly rate, so scaled by the hours share
        TRAALLOW = 1_000 * 136/184 =   739.13 AED
        OTALLOW  =   100 * 136/184 =    73.91 AED
        EOSP     = 5_000 * 0.7/12 * 17/23 = 215.58 AED
                   0.7 below six years of service; allowances never accrue; the 2 unpaid and
                   4 out-of-contract days leave 17 of the 23 paid for
        ALP      = 352.17 AED/day * 30/12 = 880.43 AED
        ALPPOUT  = 352.17 AED/day * 3 paid-leave days = 1_056.52 AED
                   ALP and ALPPOUT price a day at the wage owed, not at what absence left earned

        GROSS = NET = NETCOST = 3_695.64 + 1_478.26 + 739.13 + 73.91 = 5_986.94 AED
                the employee has no country, so no social insurance, and DEWS is off
        """
        if self.env['ir.module.module']._get('hr_payroll_attendance').state != 'installed':
            self.skipTest("Skipping test because hr_payroll_attendance is not installed.")

        self.employee.country_id = False
        self.version.write({
            'contract_date_start': '2025-01-01',
            'attendance_based': True,
            'wage': 5000,
            'wage_type': 'monthly',
            'l10n_ae_housing_allowance': 2000,
            'l10n_ae_transportation_allowance': 1000,
            'l10n_ae_other_allowances': 100,
            'l10n_ae_is_dews_applied': False,
        })

        worked_days_vals = [
            {'name': 'Unpaid', 'code': '158.00', 'number_of_hours': 16, 'number_of_days': 2, 'version_id': self.version.id},
            {'name': 'Paid Time Off', 'code': '016.00', 'number_of_hours': 24, 'number_of_days': 3, 'version_id': self.version.id},
            {'name': 'Sick Leave', 'code': '013.00', 'number_of_hours': 24, 'number_of_days': 3, 'version_id': self.version.id},
            {'name': 'Out of Contract', 'code': '000.00', 'number_of_hours': 32, 'number_of_days': 4, 'version_id': self.version.id},
            {'name': 'Attendance', 'code': '002.00', 'number_of_hours': 88, 'number_of_days': 11, 'version_id': self.version.id},
        ]

        payslip = self.env['hr.payslip'].create({
            'employee_id': self.employee.id,
            'version_id': self.version.id,
            'date_from': datetime.date(2025, 7, 1),
            'date_to': datetime.date(2025, 7, 31),
            'struct_id': self.env.ref('l10n_ae_hr_payroll.uae_employee_payroll_structure').id,
        })
        payslip.write({
            "worked_days_line_ids": [self._create_worked_days(**vals) for vals in worked_days_vals],
        })
        payslip.compute_sheet()
        payslip_results = {'BASIC': 3695.64, 'HOUALLOW': 1478.26, 'TRAALLOW': 739.13, 'OTALLOW': 73.91, 'EOSP': 215.58, 'ALP': 880.43, 'ALPPOUT': 1056.52, 'GROSS': 5986.94, 'NET': 5986.94, 'NETCOST': 5986.94}
        self._validate_payslip(payslip, payslip_results)

    def test_payslip_attendance_2(self):
        """Case: June 2025 for an hourly, attendance-based employee on a 44.02 AED/h rate with
        monthly allowances of 1_008 / 504 / 168, DEWS off, hired 1 January 2025. Worked days:
        9 attendance, 3 paid leave, 3 fully-paid sick, 2 unpaid, 4 out of contract.
        Expected: the basic runs on the hourly rate, the 5_000 wage field is ignored; the
        allowances are monthly amounts, earned by the share of the scheduled hours paid.

        June 2025 holds 21 working days = 168 scheduled hours.
        paid hours = 72 attendance + 24 paid leave + 24 sick = 120 of 168
        daily wage = 44.02 AED/h * 8 h/day + 1_680 AED / 21 days = 352.16 + 80 = 432.16 AED/day

        BASIC    = 44.02 AED/h * 120 h = 5_282.40 AED
        HOUALLOW = 1_008 AED * 120/168 =   720.00 AED   a monthly rate, so scaled by the hours share
        TRAALLOW =   504 AED * 120/168 =   360.00 AED
        OTALLOW  =   168 AED * 120/168 =   120.00 AED
        EOSP     = (44.02 * 168) * 0.7/12 * 15/21 = 308.14 AED
                   the hourly branch builds a monthly basic from the scheduled hours; 6 of the
                   21 days - 2 unpaid, 4 out of contract - are not paid for
        ALP      = 432.16 AED/day * 30/12 = 1_080.40 AED
        ALPPOUT  = 432.16 AED/day * 3 paid-leave days = 1_296.48 AED

        GROSS = NET = NETCOST = 5_282.40 + 720 + 360 + 120 = 6_482.40 AED
        """
        if self.env['ir.module.module']._get('hr_payroll_attendance').state != 'installed':
            self.skipTest("Skipping test because hr_payroll_attendance is not installed.")

        self.employee.country_id = False
        self.version.write({
            'contract_date_start': '2025-01-01',
            'attendance_based': True,
            'wage': 5000,
            'hourly_wage': 44.02,
            'wage_type': 'hourly',
            # Monthly, whatever the wage type.
            'l10n_ae_housing_allowance': 1008,
            'l10n_ae_transportation_allowance': 504,
            'l10n_ae_other_allowances': 168,
            'l10n_ae_is_dews_applied': False,
        })

        worked_days_vals = [
            {'name': 'Unpaid', 'code': '158.00', 'number_of_hours': 16, 'number_of_days': 2, 'version_id': self.version.id},
            {'name': 'Paid Time Off', 'code': '016.00', 'number_of_hours': 24, 'number_of_days': 3, 'version_id': self.version.id},
            {'name': 'Sick Leave', 'code': '013.00', 'number_of_hours': 24, 'number_of_days': 3, 'version_id': self.version.id},
            {'name': 'Out of Contract', 'code': '000.00', 'number_of_hours': 32, 'number_of_days': 4, 'version_id': self.version.id},
            {'name': 'Attendance', 'code': '002.00', 'number_of_hours': 72, 'number_of_days': 9, 'version_id': self.version.id},
        ]

        payslip = self.env['hr.payslip'].create({
            'employee_id': self.employee.id,
            'version_id': self.version.id,
            'date_from': datetime.date(2025, 6, 1),
            'date_to': datetime.date(2025, 6, 30),
            'struct_id': self.env.ref('l10n_ae_hr_payroll.uae_employee_payroll_structure').id,
        })
        payslip.write({
            "worked_days_line_ids": [self._create_worked_days(**vals) for vals in worked_days_vals]
        })
        payslip.compute_sheet()
        payslip_results = {'BASIC': 5282.4, 'HOUALLOW': 720.0, 'TRAALLOW': 360.0, 'OTALLOW': 120.0, 'EOSP': 308.14, 'ALP': 1080.4, 'ALPPOUT': 1296.48, 'GROSS': 6482.4, 'NET': 6482.4, 'NETCOST': 6482.4}
        self._validate_payslip(payslip, payslip_results)

    def test_payslip_attendance_3(self):
        if self.env['ir.module.module']._get('hr_payroll_attendance').state != 'installed':
            self.skipTest("Skipping test because hr_payroll_attendance is not installed.")

        self.employee.country_id = False
        self.version.write({
            'contract_date_start': '2025-01-01',
            'attendance_based': True,
            'wage': 10000,
            'wage_type': 'monthly',
            'l10n_ae_housing_allowance': 2000,
            'l10n_ae_transportation_allowance': 1000,
            'l10n_ae_other_allowances': 100,
            'l10n_ae_is_dews_applied': False,
        })

        worked_days_vals = [
            {'name': 'Attendance', 'code': '002.00', 'number_of_hours': 80, 'number_of_days': 20, 'version_id': self.version.id},
        ]

        payslip = self.env['hr.payslip'].create({
            'employee_id': self.employee.id,
            'version_id': self.version.id,
            'date_from': datetime.date(2025, 11, 1),
            'date_to': datetime.date(2025, 11, 30),
            'struct_id': self.env.ref('l10n_ae_hr_payroll.uae_employee_payroll_structure').id,
        })
        payslip.write({
            "worked_days_line_ids": [self._create_worked_days(**vals) for vals in worked_days_vals],
        })
        payslip.compute_sheet()
        # ALP accrues on the owed 13100, not on the half month basic reflects; EOSP accrues
        # 0.7 of the 10000 basic alone.
        payslip_results = {'BASIC': 5000.0, 'HOUALLOW': 1000.0, 'TRAALLOW': 500.0, 'OTALLOW': 50.0, 'EOSP': 583.33, 'ALP': 1637.5, 'GROSS': 6550.0, 'NET': 6550.0, 'NETCOST': 6550.0}
        self._validate_payslip(payslip, payslip_results)

    def _generate_split_attendance_payslip(self, code, worked_code='002.00',
                                           worked_days=20, worked_hours=160,
                                           split_days=3, split_hours=24,
                                           date_from=None, date_to=None,
                                           employee=None, version=None, structure=None):
        """A payslip whose period is split between attendance and one other time type, so that
        basic reveals what that other type earned.

        The defaults describe July 2025 for the common monthly employee: 20 days of attendance
        plus 3 days of `code`, together filling July's 23 scheduled working days (184 hours).
        Every part of that is overridable, so a test needing a different month, a different
        split, or a different employee does not need a helper of its own.

        :param code: str — work entry type code covering the split_days part of the period.
        :param worked_code: str — code covering the rest; attendance by default.
        :param worked_days: float — days of `worked_code`.
        :param worked_hours: float — hours of `worked_code`.
        :param split_days: float — days of `code`.
        :param split_hours: float — hours of `code`.
        :param date_from: date — period start; 1 July 2025 by default.
        :param date_to: date — period end; 31 July 2025 by default.
        :param employee: hr.employee — the common employee by default.
        :param version: hr.version — the common version by default; set attendance_based.
        :param structure: hr.payroll.structure — the common structure by default.
        :return: hr.payslip — computed.
        """
        if self.env['ir.module.module']._get('hr_payroll_attendance').state != 'installed':
            self.skipTest("Skipping test because hr_payroll_attendance is not installed.")
        employee = employee or self.employee
        version = version or self.version
        structure = structure or self.structure
        date_from = date_from or datetime.date(2025, 7, 1)
        date_to = date_to or datetime.date(2025, 7, 31)
        version.write({'attendance_based': True})
        payslip = self.env['hr.payslip'].create({
            'name': "Test Payslip",
            'employee_id': employee.id,
            'version_id': version.id,
            'date_from': date_from,
            'date_to': date_to,
            'struct_id': structure.id,
        })
        payslip.write({'worked_days_line_ids': [
            self._create_worked_days(code=worked_code, number_of_days=worked_days, number_of_hours=worked_hours, version_id=version.id),
            self._create_worked_days(code=code, number_of_days=split_days, number_of_hours=split_hours, version_id=version.id),
        ]})
        payslip.compute_sheet()
        return payslip

    def test_basic_counts_each_time_type_by_its_own_rate(self):
        """Case: a time-paid employee whose July is 20 days of attendance plus 3 days of one
        other time type, together covering July's 23 working days.
        Expected: basic pays for the hours each type's rate says are paid, and only those.

        Every case fills the month the same way, so basic on its own reveals what the third
        type earned. The wage is 40_000 over July's 184 scheduled hours:
        hourly rate = 40_000 / 184 = 217.3913 AED/h
        160 attendance hours = 34_782.61 AED;  24 hours of the third type = 5_217.39 AED

        A type paid at its full rate contributes all 24 hours and takes basic to the whole
        40_000 AED. Labelling a type is what makes it count, and only that - no rule of its own
        is involved:

        016.00       paid annual leave the employer already agreed to pay for  40_000.00 AED
        002.08       home working: remote time is still time worked           40_000.00 AED
        holiday      a public holiday, which nobody was expected to work       40_000.00 AED
        AEWEEKEND    a weekend, for the same reason as a public holiday        40_000.00 AED
        LEAVE105     compensatory time off, already earned and paid for        40_000.00 AED
        013.00       fully paid sick leave: falling ill costs nothing          40_000.00 AED
        SICKLEAVE50  half paid, so half its hours: 34_782.61 + 2_608.70        37_391.31 AED
        040.00       excluded - paid by its own rules and against no basic
                     category, so it must not be paid a second time           34_782.61 AED
        """
        # Resolved rather than written out: this type's code was renamed to LEAVE500, and a
        # database predating that migration still carries the old AEPUBLICH.
        public_holiday = self.env.ref('hr_work_entry.uae_public_holiday_entry_type').code
        for code, expected_basic in [
            ('016.00', 40000.0),
            ('002.08', 40000.0),
            (public_holiday, 40000.0),
            ('AEWEEKEND', 40000.0),
            ('LEAVE105', 40000.0),
            ('013.00', 40000.0),
            ('SICKLEAVE50', 37391.31),
            ('040.00', 34782.61),
        ]:
            with self.subTest(code=code):
                payslip = self._generate_split_attendance_payslip(code)
                self._validate_payslip(payslip, {'BASIC': expected_basic}, skip_lines=True)

    def test_basic_is_version_prorated_for_contract_paid_employee(self):
        """A contract-paid employee is owed their wage for the period whatever the hours did, and a
        mid-month raise applies from the day it took effect."""
        self.employee.create_version({'date_version': datetime.date(2025, 6, 16), 'wage': 60000.0})
        payslip = self._generate_payslip(datetime.date(2025, 6, 1), datetime.date(2025, 6, 30))
        # June 2025 holds 21 working days: 10 on the old 40000 wage, 11 on the new 60000.
        self._validate_payslip(payslip, {'BASIC': 50476.19}, skip_lines=True)

    def test_allowances_are_version_prorated_for_contract_paid_employee(self):
        """A contract-paid employee is owed the field value for the period, each version weighted by
        its share of the working days, the same basis as their basic pay."""
        self.employee.create_version({'date_version': datetime.date(2025, 6, 16), 'l10n_ae_housing_allowance': 1000.0})
        payslip = self._generate_payslip(datetime.date(2025, 6, 1), datetime.date(2025, 6, 30))
        # June holds 21 working days: 10 on the old 400 housing, 11 on the new 1000.
        self._validate_payslip(payslip, {'HOUALLOW': 714.29, 'TRAALLOW': 220.0, 'OTALLOW': 100.0}, skip_lines=True)

    def _make_calendar(self, name, days_of_week, hours_per_day):
        """A resource calendar working `days_of_week` (Odoo dayofweek strings, '0'=Mon) for
        `hours_per_day` hours each, split morning/afternoon so a full day counts as one."""
        afternoon_to = 13.0 + (hours_per_day - 4.0)
        work_entry_type = self.work_entry_types.get('002.00')
        attendances = []
        for dayofweek in days_of_week:
            for hour_from, hour_to in ((8.0, 12.0), (13.0, afternoon_to)):
                attendances.append((0, 0, {
                    'dayofweek': dayofweek,
                    'hour_from': hour_from,
                    'hour_to': hour_to,
                    'work_entry_type_id': work_entry_type.id if work_entry_type else False,
                }))
        return self.env['resource.calendar'].sudo().create({
            'name': name,
            'company_id': self.env.company.id,
            'hours_per_day': hours_per_day,
            'attendance_ids': attendances,
        })

    def test_daily_wage_prorated_over_two_calendars_when_monthly(self):
        """Daily wage blends each version's own daily rate (wage / that version's scheduled month
        days), weighted by the scheduled days each version is in effect - so a mid-month switch to a
        different working schedule is handled per calendar, not with one shared divisor."""
        saturday_calendar = self._make_calendar('Mon-Sat 8h', ['0', '1', '2', '3', '4', '5'], 8.0)
        self.version.write({
            'wage': 23000.0,
            'l10n_ae_housing_allowance': 0.0,
            'l10n_ae_transportation_allowance': 0.0,
            'l10n_ae_other_allowances': 0.0,
        })
        self.employee.create_version({
            'date_version': datetime.date(2025, 7, 16),
            'wage': 54000.0,
            'resource_calendar_id': saturday_calendar.id,
            'l10n_ae_housing_allowance': 0.0,
            'l10n_ae_transportation_allowance': 0.0,
            'l10n_ae_other_allowances': 0.0,
        })
        payslip = self._generate_payslip(datetime.date(2025, 7, 1), datetime.date(2025, 7, 31))
        # v1 Mon-Fri: July has 23 scheduled days, 11 in effect (Jul 1-15) -> 23000/23 = 1000/day
        # v2 Mon-Sat: July has 27 scheduled days, 14 in effect (Jul 16-31) -> 54000/27 = 2000/day
        # daily = 1000*(11/25) + 2000*(14/25) = 1560.0
        self.assertAlmostEqual(payslip._l10n_ae_get_prorated_daily_wage(), 1560.0, places=2)

    def test_daily_wage_prorated_over_two_calendars_when_hourly(self):
        """Hourly daily wage blends each version's rate x its calendar hours-per-day, weighted by the
        scheduled HOURS each version is in effect - so schedules with different day lengths blend by
        the hours they contribute."""
        short_day_calendar = self._make_calendar('Mon-Fri 6h', ['0', '1', '2', '3', '4'], 6.0)
        self.version.write({
            'wage_type': 'hourly',
            'hourly_wage': 50.0,
            'l10n_ae_housing_allowance': 0.0,
            'l10n_ae_transportation_allowance': 0.0,
            'l10n_ae_other_allowances': 0.0,
        })
        self.employee.create_version({
            'date_version': datetime.date(2025, 7, 16),
            'wage_type': 'hourly',
            'hourly_wage': 100.0,
            'resource_calendar_id': short_day_calendar.id,
            'l10n_ae_housing_allowance': 0.0,
            'l10n_ae_transportation_allowance': 0.0,
            'l10n_ae_other_allowances': 0.0,
        })
        payslip = self._generate_payslip(datetime.date(2025, 7, 1), datetime.date(2025, 7, 31))
        # v1 8h days: daily 50*8=400, in-contract hours 11 days * 8 = 88
        # v2 6h days: daily 100*6=600, in-contract hours 12 days * 6 = 72
        # daily = 400*(88/160) + 600*(72/160) = 490.0
        self.assertAlmostEqual(payslip._l10n_ae_get_prorated_daily_wage(), 490.0, places=2)

    def test_daily_wage_ignores_attendance_shortfall(self):
        """For an attendance-based employee the theoretical daily wage divides by the scheduled month,
        not by the days actually attended, so missed days do not inflate it."""
        if self.env['ir.module.module']._get('hr_payroll_attendance').state != 'installed':
            self.skipTest("hr_payroll_attendance is not installed.")
        self.version.write({
            'attendance_based': True,
            'wage': 23000.0,
            'l10n_ae_housing_allowance': 0.0,
            'l10n_ae_transportation_allowance': 0.0,
            'l10n_ae_other_allowances': 0.0,
        })
        payslip = self.env['hr.payslip'].create({
            'name': "Test Payslip",
            'employee_id': self.employee.id,
            'version_id': self.version.id,
            'date_from': datetime.date(2025, 7, 1),
            'date_to': datetime.date(2025, 7, 31),
            'struct_id': self.structure.id,
        })
        # Only 10 of July's 23 scheduled days were attended, and nothing fills the rest.
        payslip.write({'worked_days_line_ids': [
            self._create_worked_days(code='002.00', number_of_days=10, number_of_hours=80, version_id=self.version.id),
        ]})
        payslip.compute_sheet()
        # 23000 over July's 23 scheduled working days = 1000/day, regardless of the 10 attended.
        self.assertAlmostEqual(payslip._l10n_ae_get_prorated_daily_wage(), 1000.0, places=2)

    def test_daily_wage_falls_back_to_version_rate_after_contract_end(self):
        """A settlement slip whose whole period is after contract_date_end has no in-contract
        coverage, so the daily wage is priced off the payslip's own version over the full month
        instead of collapsing to zero - leave encashment and gratuity still need a rate."""
        self.version.write({
            'wage': 23000.0,
            'l10n_ae_housing_allowance': 0.0,
            'l10n_ae_transportation_allowance': 0.0,
            'l10n_ae_other_allowances': 0.0,
        })
        self._register_departure(datetime.date(2025, 6, 15))
        payslip = self._generate_payslip(datetime.date(2025, 7, 1), datetime.date(2025, 7, 31))
        # July is wholly past the 15 June contract end, so no version is in contract: the fallback
        # prices it off the version over July's 23 scheduled days -> 23000/23 = 1000/day.
        self.assertAlmostEqual(payslip._l10n_ae_get_prorated_daily_wage(), 1000.0, places=2)

    def test_allowances_follow_the_paid_share_of_scheduled_hours(self):
        """Case: the same split July as the basic tests - 20 days of attendance plus 3 days of
        one other time type - for an attendance-based employee on 400 / 220 / 100 allowances.
        Expected: a monthly allowance field arrives in proportion to the hours actually paid
        for, weighted by each type's rate.

        The allowance fields are monthly, so they are scaled by the paid share of July's 184
        scheduled hours. The 20 attendance days are 160 of those hours; the third type brings
        the remaining 24, worth whatever its rate says:

        016.00       paid leave, fully paid, so 184/184 paid: the fields arrive whole
        158.00       unpaid leave, so only the 160 attendance hours: 400 x 160/184 = 347.83
        SICKLEAVE50  half paid, so 160 + 12 = 172 of 184: 400 x 172/184 = 373.91
        040.00       excluded from paid hours entirely, so 160 again, as for unpaid leave -
                     overtime is paid by its own rules and must not inflate the allowance too

        What distinguishes paid hours from merely scheduled ones is exactly this: unworked but
        paid time keeps the allowance whole, unpaid time shrinks it, and partly paid time
        shrinks it partly, so what is paid for a day and what is allowed on it stay in step.
        """
        for code, expected in [
            ('016.00', {'HOUALLOW': 400.0, 'TRAALLOW': 220.0, 'OTALLOW': 100.0}),
            ('158.00', {'HOUALLOW': 347.83, 'TRAALLOW': 191.3, 'OTALLOW': 86.96}),
            ('SICKLEAVE50', {'HOUALLOW': 373.91, 'TRAALLOW': 205.65, 'OTALLOW': 93.48}),
            ('040.00', {'HOUALLOW': 347.83, 'TRAALLOW': 191.3, 'OTALLOW': 86.96}),
        ]:
            with self.subTest(code=code):
                payslip = self._generate_split_attendance_payslip(code)
                self._validate_payslip(payslip, expected, skip_lines=True)

    def _generate_unpaid_leave_payslip(self, leave_from='2025-06-02', leave_to='2025-06-03',
                                       date_from=None, date_to=None, employee=None,
                                       work_entry_type=None):
        """A payslip for an employee who took unpaid leave in the period, generated from the
        schedule rather than from hand-written worked days.

        The defaults describe June 2025 with two unpaid days in it.

        :param leave_from: str | date — first day of the unpaid leave.
        :param leave_to: str | date — last day of the unpaid leave.
        :param date_from: date — period start; 1 June 2025 by default.
        :param date_to: date — period end; 30 June 2025 by default.
        :param employee: hr.employee — the common employee by default.
        :param work_entry_type: hr.work.entry.type — UAE unpaid leave by default.
        :return: hr.payslip — computed.
        """
        employee = employee or self.employee
        work_entry_type = work_entry_type or self.env.ref('hr_work_entry.uae_work_entry_type_unpaid_leave')
        self._generate_leave(employee, leave_from, leave_to, work_entry_type)
        return self._generate_payslip(
            date_from or datetime.date(2025, 6, 1),
            date_to or datetime.date(2025, 6, 30),
        )

    def _register_departure(self, dismissal_date, employee=None, departure_reason=None):
        """Register a departure, resignation by default.

        :param dismissal_date: date — the day the contract ends.
        :param employee: hr.employee — the common employee by default.
        :param departure_reason: hr.departure.reason — resignation by default, which is the
                                 reason that reduces or removes the end-of-service benefit.
        """
        self.env['hr.employee.departure'].create([{
            'employee_id': (employee or self.employee).id,
            'dismissal_date': dismissal_date,
            'departure_reason_id': (departure_reason or self.env.ref('hr.departure_resigned')).id,
        }]).action_register()

    def _allocate_annual_leave(self, number_of_days=30, date_from=None, employee=None,
                               work_entry_type=None):
        """Approve an annual leave allocation for the employee to book leaves against.

        The defaults grant a full year's 30 days from 1 January 2025, enough to cover any 2025
        leave a test books.

        :param number_of_days: float — days allocated.
        :param date_from: date — the allocation's start; 1 January 2025 by default.
        :param employee: hr.employee — the common employee by default.
        :param work_entry_type: hr.work.entry.type — UAE annual leave by default.
        :return: hr.work.entry.type — the type the leaves should be booked against.
        """
        work_entry_type = work_entry_type or self.env.ref('hr_work_entry.uae_work_entry_type_legal_leave')
        self.env['hr.leave.allocation'].create({
            'name': 'Annual Leave Allocation',
            'employee_id': (employee or self.employee).id,
            'date_from': date_from or datetime.date(2025, 1, 1),
            'work_entry_type_id': work_entry_type.id,
            'number_of_days': number_of_days,
        }).action_approve()
        return work_entry_type

    def test_annual_leave_provision_uses_daily_wage_when_hourly(self):
        """The provision accrues against what a day of the employee's time is owed, so an hourly
        employee accrues on their own rate rather than on a monthly field they are not paid from."""
        self.version.write({
            'wage_type': 'hourly',
            'hourly_wage': 50.0,
            'l10n_ae_housing_allowance': 1380.0,
            'l10n_ae_transportation_allowance': 690.0,
            'l10n_ae_other_allowances': 230.0,
        })
        payslip = self._generate_payslip(datetime.date(2025, 7, 1), datetime.date(2025, 7, 31))
        # 50/hour over an 8-hour day, plus the 2300 monthly allowances over July's 23 working days:
        # 400 + 100 = 500 a day, of which a month accrues 2.5.
        self._validate_payslip(payslip, {'ALP': 1250.0}, skip_lines=True)

    def _generate_tiered_sick_leave(self, date_from='2025-09-01', date_to='2025-11-14',
                                    employee=None, work_entry_type=None):
        """Book one sick leave long enough to reach all three statutory tiers: 15 fully paid
        working days, then 30 half paid, then unpaid.

        The default span is what it takes to reach the unpaid tier from a 1 September start.

        :param date_from: str | date — first day of the leave.
        :param date_to: str | date — last day of the leave.
        :param employee: hr.employee — the common employee by default.
        :param work_entry_type: hr.work.entry.type — UAE sick leave by default.
        """
        self._generate_leave(
            employee or self.employee, date_from, date_to,
            work_entry_type or self.env.ref('hr_work_entry.uae_work_entry_type_sick_leave'),
        )

    def test_eos_provision_counts_half_paid_sick_day_as_half(self):
        """September holds the 15 fully paid sick days and 7 half paid ones. A half-paid day costs
        the provision half a day, where the retired code list counted it as a full paid one."""
        self._generate_tiered_sick_leave()
        payslip = self._generate_payslip(datetime.date(2025, 9, 1), datetime.date(2025, 9, 30))
        # 7 half-paid days are 3.5 unpaid of September's 22: 3333.33 x 18.5 / 22.
        self._validate_payslip(payslip, {'EOSP': 2803.03}, skip_lines=True)

    def test_eos_provision_excludes_unpaid_sick_days(self):
        """Both paid tiers are spent by November, so the sick days there are unpaid and accrue
        nothing. The retired code list named neither unpaid sick type, so they accrued in full."""
        self._generate_tiered_sick_leave()
        payslip = self._generate_payslip(datetime.date(2025, 11, 1), datetime.date(2025, 11, 30))
        # 10 unpaid days of November's 20 leave half of the 3333.33 a whole month accrues.
        self._validate_payslip(payslip, {'EOSP': 1666.67}, skip_lines=True)

    def _worked_days(self, payslip, code):
        return sum(payslip.worked_days_line_ids.filtered(lambda line: line.code == code).mapped('number_of_days'))

    def test_sick_leave_salary_rule(self):
        """The leave split assigns the first 15 sick working days at full pay, the next 30
        at half pay, the rest unpaid. The deduction flows through UNPAIDDAYS."""
        employee_4 = self.env['hr.employee'].create({
            'name': 'Test Employee Rambo',
            'contract_date_start': date(2025, 7, 22),
            'date_version': date(2025, 7, 22),
            'wage': 5000.0,
        })
        uae_employee_structure = self.env.ref('l10n_ae_hr_payroll.uae_employee_payroll_structure')
        sick_time_off_type = self.env.ref("hr_work_entry.uae_work_entry_type_sick_leave")
        # 23 working days of sick leave spanning two payslip periods (first sick of the year)
        self.env['hr.leave'].create({
                'name': 'Sick Time off',
                'employee_id': employee_4.id,
                'work_entry_type_id': sick_time_off_type.id,
                'request_date_from': date(2025, 9, 8),
                'request_date_to': date(2025, 10, 8),
        })
        # September: first 15 days fully paid + 2 more at half pay
        payslip_1 = self.env['hr.payslip'].create({
            'employee_id': employee_4.id,
            'version_id': employee_4.version_id.id,
            'date_from': date(2025, 9, 1),
            'date_to': date(2025, 9, 30),
            'struct_id': uae_employee_structure.id,
        })
        payslip_1.compute_sheet()
        self.assertEqual(self._worked_days(payslip_1, '013.00'), 15)
        self.assertEqual(self._worked_days(payslip_1, 'SICKLEAVE50'), 2)
        self.assertEqual(payslip_1.days_on_leave_for_period, 1.0)  # 2 half-paid days
        # October: the remaining 6 days are all half paid
        payslip_2 = self.env['hr.payslip'].create({
            'employee_id': employee_4.id,
            'version_id': employee_4.version_id.id,
            'date_from': date(2025, 10, 1),
            'date_to': date(2025, 10, 31),
            'struct_id': uae_employee_structure.id,
        })
        payslip_2.compute_sheet()
        self.assertEqual(self._worked_days(payslip_2, '013.00'), 0)
        self.assertEqual(self._worked_days(payslip_2, 'SICKLEAVE50'), 6)
        self.assertEqual(payslip_2.days_on_leave_for_period, 3.0)  # 6 half-paid days

    def test_out_of_contract_salary_rule(self):
        """Case: October 2025 for an employee whose contract only starts on the 15th, on a
        10_000 wage with no allowances.
        Expected: the working days before the contract began are deducted at the daily wage.

        October 2025 holds 23 working days; 10 of them (1-14 October) fall before the contract.
        total salary = 10_000 AED/month, there being no allowances
        daily wage = 10_000 / 23 = 434.78 AED/day

        UNPAIDDAYS = -(10 out-of-contract days * 434.78) = -4_347.83 AED
        GROSS      = 10_000 - 4_347.83 = 5_652.17 AED
        NET        = 5_652.17 AED   this employee has no country, so no social insurance applies
        """
        employee = self.env['hr.employee'].create({
            'name': 'Test Employee amah',
            'contract_date_start': date(2025, 10, 15),
            'date_version': date(2025, 10, 15),
            'wage': 10000.0,
        })
        payslip = self._generate_payslip(date(2025, 10, 1), date(2025, 10, 31), version_id=employee.version_id.id, employee_id=employee.id)
        payslip_results = {'UNPAIDDAYS': -4347.83, 'GROSS': 5652.17, 'NET': 5652.17}
        self._validate_payslip(payslip, payslip_results, skip_lines=True)

    def test_social_insurance_rules_non_emirati(self):
        """Test that non-Emirati employees are not subject to social insurance rules"""
        # Change employee to non-Emirati
        self.employee.country_id = self.env.ref('base.us')

        payslip = self._generate_payslip(date(2024, 1, 1), date(2024, 1, 31))

        # Expected: No SICC/SIEC lines should exist for non-Emirati employees
        line_values = payslip._get_line_values(['SIEC', 'SICC'])
        self.assertNotIn('SIEC', line_values, "Non-Emirati should not have employee social insurance contribution")
        self.assertNotIn('SICC', line_values, "Non-Emirati should not have company social insurance contribution")

    def test_social_insurance_follows_emirate_sector_and_enrolment_date(self):
        """Case: the January 2024 payslip, run once per social-insurance configuration.
        Expected: the emirate picks the scheme, the enrolment date picks the employee rate,
        and the sector only matters below the 20_000 threshold, and only outside Abu Dhabi.

        Both schemes charge the company 15% of the total salary and the employee either 5% or
        11%, the higher rate applying from the date each scheme's reform took effect - 31
        October 2023 for GPSSA, 1 December 2023 for ADPF. The one exception is a GPSSA private
        sector employee whose total salary is under 20_000, where the company pays 12.5%.

        On the standard 40_720 total salary (23 working days in January 2024):
        company 15% = 6_108.00 AED;  employee 5% = 2_036.00 AED;  employee 11% = 4_479.20 AED

        Dubai      non-private  before cutoff  ->  6_108.00 / -2_036.00,  NET 38_684.00 AED
        Dubai      non-private  after cutoff   ->  6_108.00 / -4_479.20,  NET 36_240.80 AED
        Dubai      private      after, 40_720  ->  6_108.00 / -4_479.20   over the threshold,
                                                   so the private rate does not apply
        Dubai      private      after, 18_500  ->  2_312.50 / -2_035.00   under the threshold:
                                                   18_500 x 12.5% and x 11%
        Abu Dhabi  non-private  before cutoff  ->  6_108.00 / -2_036.00,  NET 38_684.00 AED
        Abu Dhabi  non-private  after cutoff   ->  6_108.00 / -4_479.20,  NET 36_240.80 AED
        Abu Dhabi  private      after cutoff   ->  6_108.00 / -4_479.20   ADPF has no private
                                                   rate, so this matches the row above

        The low-salary row carries the rest of its payslip too, everything scaling with the
        15_000 wage: EOSP 15_000/12, ALP (18_500/23) x 30/12, DEWSCOMP 15_000 x 8.33%.

        Every row writes the whole version and company configuration rather than only the field
        it varies, so the cases stay independent of the order they run in.
        """
        standard_wage = {
            'wage': 40000.0,
            'l10n_ae_housing_allowance': 400.0,
            'l10n_ae_transportation_allowance': 220.0,
            'l10n_ae_other_allowances': 100.0,
        }
        standard_results = {
            'BASIC': 40000.0, 'HOUALLOW': 400.0, 'TRAALLOW': 220.0, 'OTALLOW': 100.0,
            'EOSP': 3333.33, 'ALP': 4426.09, 'DEWSCOMP': 3332.0, 'GROSS': 40720.0,
        }
        before_cutoff = {'SICC': 6108.0, 'SIEC': -2036.0, 'NET': 38684.0, 'NETCOST': 50160.0}
        after_cutoff = {'SICC': 6108.0, 'SIEC': -4479.2, 'NET': 36240.8, 'NETCOST': 50160.0}
        dubai = self.env.ref('base.state_ae_du')
        abu_dhabi = self.env.ref('base.state_ae_az')

        for label, state, is_private, enrolment, version_vals, expected in [
            ('dubai non-private before cutoff', dubai, False, date(2023, 10, 30),
             standard_wage, standard_results | before_cutoff),
            ('dubai non-private after cutoff', dubai, False, date(2023, 11, 1),
             standard_wage, standard_results | after_cutoff),
            ('dubai private, salary over the threshold', dubai, True, date(2023, 11, 1),
             standard_wage, standard_results | after_cutoff),
            ('dubai private, salary under the threshold', dubai, True, date(2023, 11, 1),
             {'wage': 15000.0, 'l10n_ae_housing_allowance': 2000.0,
              'l10n_ae_transportation_allowance': 1000.0, 'l10n_ae_other_allowances': 500.0},
             {'BASIC': 15000.0, 'HOUALLOW': 2000.0, 'TRAALLOW': 1000.0, 'OTALLOW': 500.0,
              'EOSP': 1250.0, 'ALP': 2010.87, 'SICC': 2312.5, 'SIEC': -2035.0,
              'DEWSCOMP': 1249.5, 'GROSS': 18500.0, 'NET': 16465.0, 'NETCOST': 22062.0}),
            ('abu dhabi non-private before cutoff', abu_dhabi, False, date(2023, 11, 30),
             standard_wage, standard_results | before_cutoff),
            ('abu dhabi non-private after cutoff', abu_dhabi, False, date(2023, 12, 1),
             standard_wage, standard_results | after_cutoff),
            ('abu dhabi private after cutoff', abu_dhabi, True, date(2023, 12, 1),
             standard_wage, standard_results | after_cutoff),
        ]:
            with self.subTest(label):
                self.env.company.write({'state_id': state.id, 'l10n_ae_is_private_sector': is_private})
                self.version.write(version_vals | {'l10n_ae_pansion_enrollment_date': enrolment})
                payslip = self._generate_payslip(date(2024, 1, 1), date(2024, 1, 31))
                self._validate_payslip(payslip, expected)

    def test_social_insurance_base_for_hourly_follows_scheduled_hours(self):
        """An hourly employee's base is their hourly wage turned into a month by the hours the
        schedule holds, so it moves with the month's length, plus their monthly allowances."""
        # Pinned: below the 20000 threshold the company rate would otherwise depend on this flag.
        self.env.company.l10n_ae_is_private_sector = False
        self.version.write({
            'wage_type': 'hourly',
            'hourly_wage': 50.0,
            'l10n_ae_housing_allowance': 1380.0,
            'l10n_ae_transportation_allowance': 690.0,
            'l10n_ae_other_allowances': 230.0,
        })
        # June holds 21 scheduled 8-hour days: 50/hour x 168 + 2300 = a 10700 base, company 15%, employee 11%.
        june = self._generate_payslip(datetime.date(2025, 6, 1), datetime.date(2025, 6, 30))
        self._validate_payslip(june, {'SICC': 1605.0, 'SIEC': -1177.0}, skip_lines=True)
        # July holds 23: 50/hour x 184 + 2300 = 11500, and both contributions rise with it.
        july = self._generate_payslip(datetime.date(2025, 7, 1), datetime.date(2025, 7, 31))
        self._validate_payslip(july, {'SICC': 1725.0, 'SIEC': -1265.0}, skip_lines=True)

    def test_contractual_wage_prorated_over_versions_by_working_days(self):
        """A mid-period raise applies from the day it took effect: each version is weighted by its
        share of the period's scheduled working days, not by the calendar."""
        self.employee.create_version({'date_version': datetime.date(2025, 6, 16), 'wage': 60000.0})
        payslip = self._generate_payslip(datetime.date(2025, 6, 1), datetime.date(2025, 6, 30))
        # June 2025 holds 21 working days: 10 on the old 40720 total, 11 on the new 60720.
        # (40720 x 10 + 60720 x 11) / 21 = 51196.19, of which the employee pays 11%.
        self._validate_payslip(payslip, {'SIEC': -5631.58}, skip_lines=True)

    def test_contractual_wage_prorated_over_versions_when_hourly(self):
        """An hourly rate change mid-period applies from the day it took effect, the same as a
        monthly one: the period's hours are shared out by each version's working days."""
        self.env.company.l10n_ae_is_private_sector = False
        self.version.write({
            'wage_type': 'hourly',
            'hourly_wage': 50.0,
            'l10n_ae_housing_allowance': 1380.0,
            'l10n_ae_transportation_allowance': 690.0,
            'l10n_ae_other_allowances': 230.0,
        })
        self.employee.create_version({'date_version': datetime.date(2025, 6, 16), 'hourly_wage': 80.0})
        payslip = self._generate_payslip(datetime.date(2025, 6, 1), datetime.date(2025, 6, 30))
        # 50/hour for 10 of June's 21 working days, 80/hour for 11: (500 + 880) / 21 x 168h = 11040,
        # plus the 2300 monthly allowances: 13340.
        self._validate_payslip(payslip, {'SICC': 2001.0, 'SIEC': -1467.4}, skip_lines=True)

    def test_dewsemp_rules_applied(self):
        """Test DEWSEMP rule when applied to the employee"""
        self.version.write({
            'l10n_ae_is_dews_applied': True,
            'l10n_ae_dews_emp_contribution': 0.05,
        })

        payslip = self._generate_payslip(date(2024, 1, 1), date(2024, 1, 31))
        payslip_results = {'BASIC': 40000.0, 'HOUALLOW': 400.0, 'TRAALLOW': 220.0, 'OTALLOW': 100.0, 'EOSP': 3333.33, 'ALP': 4426.09, 'SICC': 6108.0, 'SIEC': -4479.2, 'DEWSCOMP': 3332.0, 'DEWSEMP': -2000.0, 'GROSS': 40720.0, 'NET': 34240.8, 'NETCOST': 50160.0}
        self._validate_payslip(payslip, payslip_results)

    def test_eos_provision_correction_resigned_no_benefit(self):
        """Case: an employee hired 1 January 2025 who resigns with effect from 1 March 2025,
        after two months of EOS provision have already been accrued and paid.
        Expected: no benefit is owed, so the final payslip claws the whole provision back.

        January, February and March each hold 20 working days, every slip running to the 28th.
        total salary = 40_720 AED/month;  daily wage = 40_720 / 20 = 2_036.00 AED/day

        January and February, identically:
        EOSP        = 40_000 * 0.7/12 = 2_333.33 AED   0.7, not one year of service completed
        ALP         = 2_036.00 * 30/12 = 5_090.00 AED
        DEWSCOMP    = 40_000 * 5.83% = 2_332.00 AED    below 5 years of service
        SICC / SIEC = 40_720 * 15% / 11% = 6_108.00 / -4_479.20 AED
        NET         = 40_720 - 4_479.20 = 36_240.80 AED
        NETCOST     = 36_240.80 + 6_108 + 4_479.20 + 2_332 = 49_160.00 AED

        March, after the departure - the whole period is out of contract:
        EOS        = 0 AED                                     resignation earns no benefit here
        EOSPC      = 0 - (2_333.33 + 2_333.33) = -4_666.66 AED  the two provisions reversed
        UNPAIDDAYS = -(20 out-of-contract days * 2_036.00) = -40_720.00 AED
        EOSP       = 0 AED   not one day of the period having been paid for
        DEWSCOMP   = 0 AED   the contribution running on basic earned, of which there is none
        ALEA       = (30/12 * 3 months - 0 taken) = 7.5 days * 2_036.00 = 15_270.00 AED
        GROSS = NET = 40_000 + 720 + 15_270 - 40_720 = 15_270.00 AED
        NETCOST     = 15_270 + 4_666.66 = 19_936.66 AED
        """
        self.employee.version_id.contract_date_start = date(2025, 1, 1)
        payslip = self._generate_payslip(date(2025, 1, 1), date(2025, 1, 28))
        payslip.compute_sheet()
        payslip.action_payslip_done()
        # EOSP: 0.7 x 40000 / 12, no year of service completed yet.
        payslip_results = {'BASIC': 40000.0, 'HOUALLOW': 400.0, 'TRAALLOW': 220.0, 'OTALLOW': 100.0, 'EOSP': 2333.33, 'ALP': 5090.0, 'SICC': 6108.0, 'SIEC': -4479.2, 'DEWSCOMP': 2332.0, 'GROSS': 40720.0, 'NET': 36240.8, 'NETCOST': 49160.0}
        self._validate_payslip(payslip, payslip_results)

        payslip2 = self._generate_payslip(date(2025, 2, 1), date(2025, 2, 28))
        payslip2.compute_sheet()
        payslip2.action_payslip_done()
        # EOSP: 0.7 x 40000 / 12
        payslip_results = {'BASIC': 40000.0, 'HOUALLOW': 400.0, 'TRAALLOW': 220.0, 'OTALLOW': 100.0, 'EOSP': 2333.33, 'ALP': 5090.0, 'SICC': 6108.0, 'SIEC': -4479.2, 'DEWSCOMP': 2332.0, 'GROSS': 40720.0, 'NET': 36240.8, 'NETCOST': 49160.0}
        self._validate_payslip(payslip2, payslip_results)

        self._register_departure(date(2025, 3, 1))

        final_slip = self._generate_payslip(date(2025, 3, 1), date(2025, 3, 28))
        final_slip.compute_sheet()
        # EOS: 0, EOSPC: 0 - (2333.33 + 2333.33): -4666.66. Whole period out of contract:
        # UNPAIDDAYS deducts the full theoretical salary, leaving only the leave settlement.
        # EOSP and ALP: not computed, the departure falling within the period.
        # DEWSCOMP: nothing, the contribution running on basic earned, of which there is none.
        # ALEA: 7.5 days of unused balance at March's 2036.0 daily wage.
        payslip_results = {'BASIC': 40000.0, 'HOUALLOW': 400.0, 'TRAALLOW': 220.0, 'OTALLOW': 100.0, 'EOS': 0.0, 'EOSPC': -4666.66, 'DEWSCOMP': 0.0, 'UNPAIDDAYS': -40720.0, 'ALEA': 15270.0, 'ALED': 0.0, 'GROSS': 15270.0, 'NET': 15270.0, 'NETCOST': 19936.66}
        self._validate_payslip(final_slip, payslip_results)

    def test_eos_provision_correction_resigned_reduced_benefit(self):
        """Case: the same resignation, for an employee hired 1 January 2020 instead, whose five
        years of service earn a reduced benefit.
        Expected: the benefit is paid, and the provisions already taken are netted off it.

        January and February match the no-benefit case except for DEWS, five years of service
        reaching the higher band: DEWSCOMP = 40_000 * 8.33% = 3_332.00 AED, so
        NETCOST = 36_240.80 + 6_108 + 4_479.20 + 3_332 = 50_160.00 AED.
        EOSP is still 40_000 * 0.7/12 = 2_333.33 AED, five years being below the six-year mark.

        March, after the departure - the whole period is out of contract:
        EOS        = 144_667.00 AED
        EOSPC      = 144_667.00 - (2_333.33 * 2) = 140_000.34 AED
        UNPAIDDAYS = -(20 out-of-contract days * 2_036.00) = -40_720.00 AED
        EOSP       = 0 AED and DEWSCOMP = 0 AED   nothing of the period having been paid for
        ALEA       = 7.5 days * 2_036.00 = 15_270.00 AED
        ALP        = 2_036.00 * 30/12 = 5_090.00 AED   a day priced as always: the EOS benefit
                     does not land in ALP's base
        GROSS = NET = 40_000 + 720 + 15_270 + 144_667 - 40_720 = 159_937.00 AED
        NETCOST     = 159_937 + 140_000.34 = 299_937.34 AED
        """
        self.employee.version_id.contract_date_start = date(2020, 1, 1)
        payslip = self._generate_payslip(date(2025, 1, 1), date(2025, 1, 28))
        payslip.compute_sheet()
        payslip.action_payslip_done()
        # EOSP: 0.7 x 40000 / 12, five years of paid service being below the six-year mark.
        payslip_results = {'BASIC': 40000.0, 'HOUALLOW': 400.0, 'TRAALLOW': 220.0, 'OTALLOW': 100.0, 'EOSP': 2333.33, 'ALP': 5090.0, 'SICC': 6108.0, 'SIEC': -4479.2, 'DEWSCOMP': 3332.0, 'GROSS': 40720.0, 'NET': 36240.8, 'NETCOST': 50160.0}
        self._validate_payslip(payslip, payslip_results)

        payslip2 = self._generate_payslip(date(2025, 2, 1), date(2025, 2, 28))
        payslip2.compute_sheet()
        payslip2.action_payslip_done()
        # EOSP: 0.7 x 40000 / 12
        payslip_results = {'BASIC': 40000.0, 'HOUALLOW': 400.0, 'TRAALLOW': 220.0, 'OTALLOW': 100.0, 'EOSP': 2333.33, 'ALP': 5090.0, 'SICC': 6108.0, 'SIEC': -4479.2, 'DEWSCOMP': 3332.0, 'GROSS': 40720.0, 'NET': 36240.8, 'NETCOST': 50160.0}
        self._validate_payslip(payslip2, payslip_results)

        self._register_departure(date(2025, 3, 1))

        final_slip = self._generate_payslip(date(2025, 3, 1), date(2025, 3, 28))
        final_slip.compute_sheet()
        # EOSPC: 144667.0 - 2333.33 * 2
        # EOSPC: 140000.34
        # ALEA: 7.5 days of unused balance at March's 2036.0 daily wage.
        # EOSP and ALP: not computed, the departure falling within the period.
        # DEWSCOMP: nothing, the contribution running on basic earned, of which there is none.
        payslip_results = {'BASIC': 40000.0, 'HOUALLOW': 400.0, 'TRAALLOW': 220.0, 'OTALLOW': 100.0, 'EOS': 144667.0, 'EOSPC': 140000.34, 'DEWSCOMP': 0.0, 'UNPAIDDAYS': -40720.0, 'ALEA': 15270.0, 'ALED': 0.0, 'GROSS': 159937.0, 'NET': 159937.0, 'NETCOST': 299937.34}
        self._validate_payslip(final_slip, payslip_results)

    def test_sick_leave_cross_year(self):
        """A sick leave spanning year-end is tiered per calendar year: the statutory
        entitlement resets on Jan 1, so the new year gets a fresh 15 fully-paid days.
        """
        employee = self.env['hr.employee'].create({
            'name': 'Cross Year Sick Leave Employee',
            'contract_date_start': date(2024, 1, 1),
            'date_version': date(2024, 1, 1),
            'wage': 5000.0,
        })
        structure = self.env.ref('l10n_ae_hr_payroll.uae_employee_payroll_structure')
        sick_time_off_type = self.env.ref("hr_work_entry.uae_work_entry_type_sick_leave")
        # Sick leave spanning previous year to current year
        self.env['hr.leave'].create({
            'name': 'Cross Year Sick Leave',
            'employee_id': employee.id,
            'work_entry_type_id': sick_time_off_type.id,
            'request_date_from': date(2024, 12, 20),
            'request_date_to': date(2025, 1, 31),
        })
        # December: 8 working days, all within 2024's first 15 -> fully paid, no deduction
        payslip_dec = self._generate_payslip(date(2024, 12, 1), date(2024, 12, 31), version_id=employee.version_id.id, employee_id=employee.id, struct_id=structure.id)
        payslip_dec.compute_sheet()
        self.assertEqual(self._worked_days(payslip_dec, '013.00'), 8)
        self.assertEqual(payslip_dec.days_on_leave_for_period, 0.0)
        # January: entitlement resets -> 23 working days = first 15 full + 8 at half pay
        payslip_jan = self._generate_payslip(date(2025, 1, 1), date(2025, 1, 31), version_id=employee.version_id.id, employee_id=employee.id, struct_id=structure.id)
        payslip_jan.compute_sheet()
        self.assertEqual(self._worked_days(payslip_jan, '013.00'), 15)
        self.assertEqual(self._worked_days(payslip_jan, 'SICKLEAVE50'), 8)
        self.assertEqual(payslip_jan.days_on_leave_for_period, 4.0)  # 8 half-paid days

    def test_sick_leave_multiple_separate_leaves(self):
        """Separate sick leaves accumulate toward the yearly tiers:
        Jan 10 days (full), Feb 10 days (5 full + 5 half), Mar 1 day (half).
        """
        employee = self.env['hr.employee'].create({
            'name': 'Test Employee Multi Leave',
            'contract_date_start': date(2025, 1, 1),
            'date_version': date(2025, 1, 1),
            'wage': 5000.0,
        })
        structure = self.env.ref('l10n_ae_hr_payroll.uae_employee_payroll_structure')
        sick_time_off_type = self.env.ref("hr_work_entry.uae_work_entry_type_sick_leave")
        self.env['hr.leave'].create([
            {
                'name': 'Jan Sick Leave',
                'employee_id': employee.id,
                'work_entry_type_id': sick_time_off_type.id,
                'request_date_from': date(2025, 1, 1),
                'request_date_to': date(2025, 1, 14),
            },
            {
                'name': 'Feb Sick Leave',
                'employee_id': employee.id,
                'work_entry_type_id': sick_time_off_type.id,
                'request_date_from': date(2025, 2, 2),
                'request_date_to': date(2025, 2, 14),
            },
            {
                'name': 'Mar Sick Leave',
                'employee_id': employee.id,
                'work_entry_type_id': sick_time_off_type.id,
                'request_date_from': date(2025, 3, 3),
                'request_date_to': date(2025, 3, 3),
            },
        ])
        # January: 10 sick days, all within the first 15 -> fully paid
        payslip_jan = self._generate_payslip(date(2025, 1, 1), date(2025, 1, 31), version_id=employee.version_id.id, employee_id=employee.id, struct_id=structure.id)
        payslip_jan.compute_sheet()
        self.assertEqual(self._worked_days(payslip_jan, '013.00'), 10)
        self.assertEqual(payslip_jan.days_on_leave_for_period, 0.0)
        # February: 10 days -> 5 reach the 15-day full cap, 5 at half pay
        payslip_feb = self._generate_payslip(date(2025, 2, 1), date(2025, 2, 28), version_id=employee.version_id.id, employee_id=employee.id, struct_id=structure.id)
        payslip_feb.compute_sheet()
        self.assertEqual(self._worked_days(payslip_feb, '013.00'), 5)
        self.assertEqual(self._worked_days(payslip_feb, 'SICKLEAVE50'), 5)
        self.assertEqual(payslip_feb.days_on_leave_for_period, 2.5)  # 5 half-paid days
        # March: 1 day, the 21st sick day -> half pay
        payslip_mar = self._generate_payslip(date(2025, 3, 1), date(2025, 3, 31), version_id=employee.version_id.id, employee_id=employee.id, struct_id=structure.id)
        payslip_mar.compute_sheet()
        self.assertEqual(self._worked_days(payslip_mar, 'SICKLEAVE50'), 1)
        self.assertEqual(payslip_mar.days_on_leave_for_period, 0.5)  # 1 half-paid day

    def test_payslip_overtime(self):
        """Case: March 2026 for an employee on a 5_000 wage with no allowances, hired 1 March
        2025, who works one overtime day on 11 March 2026.
        Expected: the overtime day is paid by its own rule and left out of every denominator.

        March 2026 holds 22 working days = 176 scheduled hours. The overtime work entry does
        not alter that theoretical schedule, which is used as the daily-wage divisor.
        total salary = 5_000 AED/month, there being no allowances
        daily wage = 5_000 / 22 = 227.27 AED/day

        BASIC = 5_000 AED                        contract paid, with nothing unpaid
        OT    = 5_000/176 AED/h * 8 h = 227.27 AED  the overtime line's own amount
        EOSP  = 5_000 * 0.7/12 = 291.67 AED      one year of service, so 0.7; no unpaid days,
                so the paid-days factor is 1
        ALP   = 227.27 AED/day * 30/12 = 568.18 AED
        SICC  = 5_000 * 15% =  750.00 AED
        SIEC  = 5_000 * 11% = -550.00 AED

        GROSS   = 5_000 + 227.27      = 5_227.27 AED
        NET     = 5_227.27 - 550      = 4_677.27 AED
        NETCOST = 4_677.27 + 750 + 550 = 5_977.27 AED
        """
        self.employee_test = self.env['hr.employee'].create({
            'name': 'Test Employee',
            'structure_type_id': self.env.ref('l10n_ae_hr_payroll.uae_employee_payroll_structure_type').id,
            'country_id': self.env.ref('base.ae').id,
            'date_version': date(2025, 3, 1),
            'contract_date_start': date(2025, 3, 1),
            'wage': 5000
        })
        ae_ot_work_entry_type = self.env.ref('hr_work_entry.uae_work_entry_type_overtime')
        ae_ot_work_entry_type.sudo().write({'requires_allocation': False, 'request_unit': 'day'})
        self.env['hr.leave'].create({
            'name': 'AE OT',
            'employee_id': self.employee_test.id,
            'request_date_from': date(2026, 3, 11),
            'request_date_to': date(2026, 3, 11),
            'work_entry_type_id': ae_ot_work_entry_type.id,
        })
        payslip_test = self._generate_payslip(date(2026, 3, 1), date(2026, 3, 31), employee_id=self.employee_test.id, version_id=self.employee_test.version_id.id)
        payslip_test.compute_sheet()
        payslip_results = {'BASIC': 5000.0, 'HOUALLOW': 0.0, 'TRAALLOW': 0.0, 'OTALLOW': 0.0, 'EOSP': 291.67, 'ALP': 568.18, 'SICC': 750.0, 'SIEC': -550.0, 'OT': 227.27, 'GROSS': 5227.27, 'NET': 4677.27, 'NETCOST': 5977.27}
        self._validate_payslip(payslip_test, payslip_results)

    def test_net_cost_calculation(self):
        new_category = self.env['hr.salary.rule.category'].create({
            'name': 'new_category',
            'code': 'new_cat',
            'parent_id': self.env.ref('hr_payroll.COMP').id,
            'country_id': self.country.id
        })
        new_child = self.env['hr.salary.rule.category'].create({
            'name': 'new_child_category',
            'code': 'new_ch_cat',
            'parent_id': new_category.id,
            'country_id': self.country.id
        })
        simple_salary_rule = self.env['hr.salary.rule'].create({
            'name': 'new_rule',
            'code': 'new_ru',
            'category_ids': [(4, new_child.id)],
            'amount_fix': 100,
            'struct_ids': [(4, self.structure.id)]
        })
        double_cat_salary_rule = self.env['hr.salary.rule'].create({
            'name': 'new_rule_2',
            'code': 'new_ru2',
            'category_ids': [(4, new_category.id), (4, self.env.ref('hr_payroll.DED').id)],
            'amount_fix': 200,
            'struct_ids': [(4, self.structure.id)]
        })
        negative_salary_rule = self.env['hr.salary.rule'].create({
            'name': 'new_rule_3',
            'code': 'new_ru3',
            'category_ids': [(4, self.env.ref('hr_payroll.COMP').id)],
            'amount_fix': -50,
            'struct_ids': [(4, self.structure.id)]
        })
        _irrelevant_salary_rule = self.env['hr.salary.rule'].create({
            'name': 'new_rule_4',
            'code': 'new_ru4',
            'category_ids': [(4, self.env.ref('hr_payroll.DED').id)],
            'amount_fix': -500,
            'struct_ids': [(4, self.structure.id)]
        })

        test_payslip = self._generate_payslip(date(2025, 1, 1), date(2025, 1, 31))
        test_payslip.compute_sheet()
        company_contribution = abs(simple_salary_rule.amount_fix) \
                             + abs(double_cat_salary_rule.amount_fix) \
                             + abs(negative_salary_rule.amount_fix) \
                             + abs(test_payslip._get_line_values(['SIEC'])['SIEC'][test_payslip.id]['total']) \
                             + abs(test_payslip._get_line_values(['SICC'])['SICC'][test_payslip.id]['total']) \
                             + abs(test_payslip._get_line_values(['DEWSCOMP'])['DEWSCOMP'][test_payslip.id]['total']) \
                             + abs(test_payslip._get_line_values(['DEWSEMP'])['DEWSEMP'][test_payslip.id]['total'])
        expected_net_cost = test_payslip.net_wage + company_contribution
        calcuted_net_cost = test_payslip._get_line_values(['NETCOST'])['NETCOST'][test_payslip.id]['total']
        self.assertEqual(calcuted_net_cost, expected_net_cost, "Net Cost calculation is incorrect")
