# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date, timedelta

from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.hr_payroll.tests.common import TestPayrollBase


@tagged('post_install_l10n', 'post_install', '-at_install', 'l10n_mm_hr_payroll')
class TestL10nMmPayslip(TestPayrollBase):
    """Myanmar regular pay structure.

    The expected payslip lines live in tests/test_files/payslips/test_payslip_computation/<test>.json,
    regenerate them with the ',SAVE_JSON' pseudo tag (see hr_payroll.tests.common). The figures the
    tests are about are also asserted explicitly.

    The employee works 48 hours a week (Monday to Saturday, shops and establishments).
    The income year runs from 1 April to 31 March: an April payslip estimates the salary of 12 months.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        attendance_type = cls.env.ref('hr_work_entry.mm_work_entry_type_attendance')
        cls.env.company.country_id = cls.env.ref('base.mm')
        calendar = cls.env['resource.calendar'].create({
            'name': "Myanmar 48 Hours/Week",
            'company_id': cls.env.company.id,
            'hours_per_day': 8.0,
            'full_time_required_hours': 48.0,
            'attendance_ids': [(5, 0, 0)] + [Command.create({
                'dayofweek': str(dayofweek),
                'hour_from': hour_from,
                'hour_to': hour_to,
                'work_entry_type_id': attendance_type.id,
            }) for dayofweek in range(6) for hour_from, hour_to in [(8.0, 12.0), (13.0, 17.0)]],
        })
        cls._setup_common(
            country=cls.env.ref('base.mm'),
            structure=cls.env.ref('l10n_mm_hr_payroll.hr_payroll_structure_mm_employee_salary'),
            structure_type=cls.env.ref('l10n_mm_hr_payroll.structure_type_employee_mm'),
            resource_calendar=calendar,
            version_fields={
                'date_version': date(2025, 1, 1),
                'contract_date_start': date(2025, 1, 1),
                'wage': 1_500_000.0,
            },
            tz='Asia/Yangon',
        )
        cls.unpaid_type = cls.env.ref('hr_work_entry.mm_work_entry_type_unpaid_leave')
        cls.rules = {rule.code: rule for rule in cls.structure.with_context(active_test=False).rule_ids}

    def _payslip(self, date_from, date_to, inputs=None):
        input_line_ids = [
            Command.create({'salary_rule_id': self.rules[code].id, 'amount': amount})
            for code, amount in (inputs or {}).items()
        ]
        return self._generate_payslip(date_from, date_to, input_line_ids=input_line_ids or False)

    def _line_total(self, payslip, code):
        return payslip._get_line_values([code])[code][payslip.id]['total']

    def _validate_months(self, first_month, last_month, year=2026, inputs=None):
        """Generate and validate the monthly payslips of the given months."""
        payslips = self.env['hr.payslip']
        for month in range(first_month, last_month + 1):
            date_from = date(year, month, 1)
            date_to = (date_from + timedelta(days=32)).replace(day=1) - timedelta(days=1)
            payslip = self._payslip(date_from, date_to, inputs=inputs)
            payslip.action_validate()
            payslips |= payslip
        return payslips

    # -------------------------------------------------------------------------
    # Personal income tax
    # -------------------------------------------------------------------------

    def test_salary_at_the_exemption_threshold(self):
        # 400,000 a month: 4,800,000 for the income year, not above the threshold, no tax
        self.version.wage = 400_000
        payslip = self._payslip(date(2026, 4, 1), date(2026, 4, 30))
        self._validate_payslip(payslip)
        self.assertEqual(self._line_total(payslip, 'PIT_ANNUAL_INCOME'), 4_800_000)
        self.assertEqual(self._line_total(payslip, 'PAYE'), 0)

    def test_salary_above_the_exemption_threshold(self):
        # 410,000 a month: 4,920,000 for the year, the whole salary becomes taxable.
        # Reliefs: 20% basic (984,000) + social security 12 x 6,000 = 1,056,000.
        # Taxable 3,864,000: 5% x 1,864,000 = 93,200 for the year, 7,767 a month
        self.version.wage = 410_000
        payslip = self._payslip(date(2026, 4, 1), date(2026, 4, 30))
        self._validate_payslip(payslip)
        self.assertAlmostEqual(self._line_total(payslip, 'PIT_ANNUAL_TAX'), 93_200, delta=0.01)
        self.assertEqual(self._line_total(payslip, 'PAYE'), -7_767)

    def test_progressive_schedule_with_reliefs(self):
        # 1,700,000 a month (1,500,000 + 200,000 monthly allowance), spouse and one child:
        # 20,400,000 - 4,080,000 - 1,000,000 - 500,000 - 72,000 = 14,748,000 taxable,
        # 400,000 + 10% x 4,748,000 = 874,800 for the year, 72,900 a month
        self.version.write({'l10n_mm_spouse_relief': True, 'l10n_mm_children': 1})
        payslip = self._payslip(date(2026, 4, 1), date(2026, 4, 30), inputs={'OTHER_MONTHLY_ALW': 200_000})
        self._validate_payslip(payslip)
        self.assertEqual(self._line_total(payslip, 'PIT_ANNUAL_TAXABLE'), 14_748_000)
        self.assertEqual(self._line_total(payslip, 'PAYE'), -72_900)

    def test_basic_relief_cap(self):
        # 5,000,000 a month: 60,000,000 a year, the 20% basic relief is capped at 10,000,000.
        # 60,000,000 - 10,000,000 - 72,000 = 49,928,000: 2,400,000 + 15% x 19,928,000 = 5,389,200
        self.version.wage = 5_000_000
        payslip = self._payslip(date(2026, 4, 1), date(2026, 4, 30))
        self._validate_payslip(payslip)
        self.assertAlmostEqual(self._line_total(payslip, 'PIT_ANNUAL_TAX'), 5_389_200, delta=0.01)
        self.assertEqual(self._line_total(payslip, 'PAYE'), -449_100)

    def test_parents_and_life_insurance(self):
        # 3,000,000 a month, two parents and a 600,000 yearly life insurance premium entered on the April payslip:
        # 36,000,000 - 7,200,000 - 2,000,000 - 600,000 - 72,000 = 26,128,000,
        # 400,000 + 10% x 16,128,000 = 2,012,800 for the year
        self.version.write({'wage': 3_000_000, 'l10n_mm_parents': 2})
        payslip = self._payslip(date(2026, 4, 1), date(2026, 4, 30), inputs={'LIFE_INSURANCE': 600_000})
        self._validate_payslip(payslip)
        self.assertEqual(self._line_total(payslip, 'PIT_RELIEFS'), 9_872_000)
        self.assertAlmostEqual(self._line_total(payslip, 'PIT_ANNUAL_TAX'), 2_012_800, delta=0.01)
        # The premium paid in April stays deducted on the following payslips of the income year
        payslip.action_validate()
        next_payslip = self._payslip(date(2026, 5, 1), date(2026, 5, 31))
        self.assertEqual(self._line_total(next_payslip, 'PIT_RELIEFS'), 9_872_000)

    def test_non_resident_foreigner(self):
        # 2,500,000 a month: progressive schedule on the total 30,000,000, no relief: 2,400,000
        self.version.write({
            'wage': 2_500_000,
            'l10n_mm_tax_residency': 'non_resident_foreigner',
            'l10n_mm_spouse_relief': True,
        })
        payslip = self._payslip(date(2026, 4, 1), date(2026, 4, 30))
        self._validate_payslip(payslip)
        self.assertEqual(self._line_total(payslip, 'PIT_RELIEFS'), 0)
        self.assertEqual(self._line_total(payslip, 'PAYE'), -200_000)

    def test_non_resident_citizen_flat_rate(self):
        # 4,375,000 a month (52,500,000 a year): the lesser of the progressive tax after reliefs and 2%
        # of the total salary, 1,050,000
        self.version.write({'wage': 4_375_000, 'l10n_mm_tax_residency': 'non_resident_citizen'})
        payslip = self._payslip(date(2026, 4, 1), date(2026, 4, 30))
        self._validate_payslip(payslip)
        self.assertAlmostEqual(self._line_total(payslip, 'PIT_ANNUAL_TAX'), 1_050_000, delta=0.01)
        self.assertEqual(self._line_total(payslip, 'PAYE'), -87_500)

    def test_worked_example_october_2026(self):
        # Spouse without income and one child. April to September: 1,500,000 + 200,000 monthly
        # allowance, 72,900 withheld each month. October: a 300,000 performance bonus and an 80,000
        # business travel reimbursement.
        # Estimated yearly salary: 10,200,000 + 2,000,000 + 5 x 1,700,000 = 20,700,000
        # Taxable: 20,700,000 - 4,140,000 - 1,500,000 - 72,000 = 14,988,000, tax 898,800
        # October PAYE: (898,800 - 437,400) / 6 remaining instalments = 76,900
        self.version.write({'l10n_mm_spouse_relief': True, 'l10n_mm_children': 1})
        self.version._set_property_input_value('OTHER_MONTHLY_ALW', 200_000)
        previous_payslips = self._validate_months(4, 9)
        self.assertEqual(previous_payslips.mapped(lambda payslip: self._line_total(payslip, 'PAYE')), [-72_900] * 6)
        payslip = self._payslip(date(2026, 10, 1), date(2026, 10, 31), inputs={
            'OTHER_MONTHLY_ALW': 200_000,
            'PERFORMANCE_BONUS': 300_000,
            'REIMBURSEMENT': 80_000,
        })
        self._validate_payslip(payslip)
        self.assertEqual(self._line_total(payslip, 'PIT_ANNUAL_INCOME'), 20_700_000)
        self.assertEqual(self._line_total(payslip, 'SSB_EMP'), -6_000)
        self.assertEqual(self._line_total(payslip, 'PAYE'), -76_900)
        self.assertEqual(self._line_total(payslip, 'NET'), 1_997_100)

    def test_bonus_raises_the_estimate(self):
        # A 3,000,000 Thingyan bonus paid in April with a 400,000 wage: 7,800,000 for the year, above
        # the threshold. The bonus is taxable but not part of the social security wages.
        self.version.wage = 400_000
        payslip = self._payslip(date(2026, 4, 1), date(2026, 4, 30), inputs={'FESTIVAL_BONUS': 3_000_000})
        self._validate_payslip(payslip)
        self.assertEqual(self._line_total(payslip, 'PIT_ANNUAL_INCOME'), 7_800_000)
        self.assertEqual(self._line_total(payslip, 'SSB_EMP'), -6_000)

    def test_previous_employer_salary(self):
        # Hired on 1 October 2026 with the PAYE certificate of the previous employer: 10,200,000 of salary
        # and 437,400 of tax for April to September. Only the 6 contributions of this employer are known:
        # 20,400,000 - 4,080,000 - 1,500,000 - 36,000 = 14,784,000 taxable, 878,400 for the year,
        # (878,400 - 437,400) / 6 = 73,500
        self.version.write({
            'date_version': date(2026, 10, 1),
            'contract_date_start': date(2026, 10, 1),
            'wage': 1_700_000,
            'l10n_mm_spouse_relief': True,
            'l10n_mm_children': 1,
        })
        payslip = self._payslip(date(2026, 10, 1), date(2026, 10, 31), inputs={
            'PREV_EMPLOYER_SALARY': 10_200_000,
            'PREV_EMPLOYER_PAYE': 437_400,
        })
        self._validate_payslip(payslip)
        self.assertEqual(self._line_total(payslip, 'PIT_ANNUAL_INCOME'), 20_400_000)
        self.assertEqual(self._line_total(payslip, 'PAYE'), -73_500)

    # -------------------------------------------------------------------------
    # Social security
    # -------------------------------------------------------------------------

    def test_social_security_ceiling(self):
        # 1,000,000 of wages: contributions on the 300,000 ceiling, 2% employee (6,000), one employer
        # contribution of 2% Health and Social Care + 1% Employment Injury (9,000)
        self.version.wage = 1_000_000
        payslip = self._payslip(date(2026, 4, 1), date(2026, 4, 30))
        self._validate_payslip(payslip)
        self.assertEqual(self._line_total(payslip, 'SSB_EMP'), -6_000)
        self.assertEqual(self._line_total(payslip, 'SSB_EMPLR'), 9_000)
        self.assertEqual(payslip.line_ids.filtered(lambda line: line.code == 'SSB_EMPLR').rate, 3)

    def test_social_security_over_60_and_increased_injury_rate(self):
        # Hired at 62 (birthday set on the employee): first registered after 60, 2.5% employee (7,500) and
        # 2.5% + 1% employer (10,500). Increased employment injury rate: 2.5% + 1.5% employer (12,000)
        self.employee.birthday = date(1963, 1, 1)
        self.assertTrue(self.version.l10n_mm_ssb_over_60)
        payslip = self._payslip(date(2026, 4, 1), date(2026, 4, 30))
        self._validate_payslip(payslip, label='over_60')
        self.assertEqual(self._line_total(payslip, 'SSB_EMP'), -7_500)
        self.assertEqual(self._line_total(payslip, 'SSB_EMPLR'), 10_500)
        self.env.company._get_payroll_config(date(2026, 4, 1)).l10n_mm_increased_employment_injury_rate = True
        payslip = self._payslip(date(2026, 4, 1), date(2026, 4, 30))
        self._validate_payslip(payslip, label='increased_injury_rate')
        self.assertEqual(self._line_total(payslip, 'SSB_EMPLR'), 12_000)

    def test_social_security_over_60_registered_before(self):
        # Hired at 62 but already registered with the Social Security Board before 60: the HR unchecks the
        # default from the birthday, standard rates
        self.employee.birthday = date(1963, 1, 1)
        self.version.l10n_mm_ssb_over_60 = False
        payslip = self._payslip(date(2026, 4, 1), date(2026, 4, 30))
        self.assertEqual(self._line_total(payslip, 'SSB_EMP'), -6_000)
        # The correction is kept by the next versions, a renewed contract included
        self.version.contract_date_end = date(2026, 12, 31)
        self.assertFalse(self.employee.create_version({'date_version': date(2026, 6, 1)}).l10n_mm_ssb_over_60)
        self.assertFalse(self.employee.create_version({
            'date_version': date(2027, 1, 1),
            'contract_date_start': date(2027, 1, 1),
        }).l10n_mm_ssb_over_60)

    def test_social_security_over_60_hired_before(self):
        # Hired at 58: standard rates, also after a renewal of the contract at 62
        self.employee.birthday = date(1967, 1, 1)
        self.assertFalse(self.version.l10n_mm_ssb_over_60)
        self.assertFalse(self.employee.l10n_mm_hired_over_60)
        self.version.contract_date_end = date(2028, 12, 31)
        renewal = self.employee.create_version({'date_version': date(2029, 1, 1), 'contract_date_start': date(2029, 1, 1)})
        self.assertFalse(renewal.l10n_mm_ssb_over_60)

    def test_social_security_not_covered(self):
        # Establishment outside the coverage, and employee outside the law: no contribution
        self.env.company._get_payroll_config(date(2026, 4, 1)).l10n_mm_ssb_not_covered = True
        payslip = self._payslip(date(2026, 4, 1), date(2026, 4, 30))
        self._validate_payslip(payslip)
        self._validate_rule_computed(payslip, 'SSB_EMP', expected=False)
        self.env.company._get_payroll_config(date(2026, 4, 1)).l10n_mm_ssb_not_covered = False
        self.version.l10n_mm_ssb_exempt = True
        payslip = self._payslip(date(2026, 4, 1), date(2026, 4, 30))
        self._validate_rule_computed(payslip, 'SSB_EMPLR', expected=False)

    def test_social_security_full_month_after_one_day_of_work(self):
        # One day worked in April: the contribution of the whole month is due, on the minimum wage at
        # least (4,800 x 30 = 144,000). A month without any work does not contribute.
        self.version.wage = 100_000
        self._generate_leave(self.employee, date(2026, 4, 2), date(2026, 4, 30), self.unpaid_type)
        payslip = self._payslip(date(2026, 4, 1), date(2026, 4, 30))
        self._validate_payslip(payslip, label='one_day_worked')
        self.assertEqual(self._line_total(payslip, 'SSB_EMP'), -2_880)
        self._generate_leave(self.employee, date(2026, 5, 1), date(2026, 5, 31), self.unpaid_type)
        payslip = self._payslip(date(2026, 5, 1), date(2026, 5, 31))
        self._validate_payslip(payslip, label='no_work')
        self._validate_rule_computed(payslip, 'SSB_EMP', expected=False)

    # -------------------------------------------------------------------------
    # Minimum wage
    # -------------------------------------------------------------------------

    def test_minimum_wage_top_up(self):
        # The minimum wage rules are archived by default: no top-up
        self.version.wage = 150_000
        payslip = self._payslip(date(2026, 10, 1), date(2026, 10, 31))
        self._validate_rule_computed(payslip, 'MW_TOPUP', expected=False)
        self._validate_rule_computed(payslip, 'MW_ALLOWANCE', expected=False)
        # Restored by the employer: 150,000 a month for a full month, topped up to 31 x 7,800 = 241,800 in
        # October 2026, 30 x 6,800 = 204,000 in September 2025, not topped up without the additional
        # allowance (31 x 4,800 = 148,800)
        self.rules['MW_TOPUP'].active = True
        october = self._payslip(date(2026, 10, 1), date(2026, 10, 31))
        self._validate_payslip(october, label='october_2026')
        self.assertAlmostEqual(self._line_total(october, 'MW_TOPUP'), 91_800, delta=0.01)
        september = self._payslip(date(2025, 9, 1), date(2025, 9, 30))
        self.assertAlmostEqual(self._line_total(september, 'MW_TOPUP'), 54_000, delta=0.01)
        self.env.company._get_payroll_config(date(2026, 10, 1)).l10n_mm_fewer_than_10_workers = True
        exempt = self._payslip(date(2026, 10, 1), date(2026, 10, 31))
        self._validate_payslip(exempt, label='fewer_than_10_workers')
        self.assertEqual(self._line_total(exempt, 'MW_TOPUP'), 0)

    def test_minimum_wage_allowance_paid_to_every_worker(self):
        # The company restores the rule to pay the additional allowance to every worker: 3,000 x 31 days in
        # October 2026, not due with fewer than 10 workers
        self.rules['MW_ALLOWANCE'].active = True
        payslip = self._payslip(date(2026, 10, 1), date(2026, 10, 31))
        self._validate_payslip(payslip)
        self.assertAlmostEqual(self._line_total(payslip, 'MW_ALLOWANCE'), 93_000, delta=0.01)
        self.env.company._get_payroll_config(date(2026, 10, 1)).l10n_mm_fewer_than_10_workers = True
        payslip = self._payslip(date(2026, 10, 1), date(2026, 10, 31))
        self._validate_rule_computed(payslip, 'MW_ALLOWANCE', expected=False)

    # -------------------------------------------------------------------------
    # Deductions and termination
    # -------------------------------------------------------------------------

    def test_fine_capped(self):
        # A 100,000 fine is capped at 5% of the 1,000,000 monthly wages
        self.version.wage = 1_000_000
        payslip = self._payslip(date(2026, 4, 1), date(2026, 4, 30), inputs={'FINE': 100_000})
        self._validate_payslip(payslip)
        self.assertEqual(self._line_total(payslip, 'FINE'), -50_000)

    def test_severance_scale(self):
        # Contract from 1 April 2019 to 31 October 2026: 7 years and 7 months of service, 5 months of
        # the 1,500,000 salary plus the 200,000 monthly allowance. The severance is not taxable.
        self.version.write({
            'date_version': date(2019, 4, 1),
            'contract_date_start': date(2019, 4, 1),
            'contract_date_end': date(2026, 10, 31),
        })
        payslip = self._payslip(date(2026, 10, 1), date(2026, 10, 31), inputs={'OTHER_MONTHLY_ALW': 200_000, 'SEVERANCE': 0})
        self._validate_payslip(payslip)
        self.assertEqual(self._line_total(payslip, 'OTHER_MONTHLY_ALW'), 200_000)
        self.assertEqual(self._line_total(payslip, 'SEVERANCE'), 8_500_000)
        self.assertEqual(self._line_total(payslip, 'TAXABLE_SALARY'), 1_700_000)
