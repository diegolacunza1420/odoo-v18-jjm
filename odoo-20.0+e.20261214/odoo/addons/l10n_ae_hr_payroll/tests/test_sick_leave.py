# Part of Odoo. See LICENSE file for full copyright and licensing details.
from collections import defaultdict
from datetime import date

from odoo.tests import tagged

from odoo.addons.l10n_ae_hr_payroll.tests.common import TestL10nAeHrPayrollCommon


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestSickLeaveSplit(TestL10nAeHrPayrollCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sick_full = cls.env.ref('hr_work_entry.uae_work_entry_type_sick_leave')
        cls.sick_50 = cls.env.ref('hr_work_entry.uae_work_entry_type_sick_leave_50')
        cls.sick_unpaid = cls.env.ref('hr_work_entry.uae_work_entry_type_sick_leave_unpaid')
        cls.employee = cls._create_employee('Sick Employee', date(2025, 1, 1), wage=5000.0)

    def _create_sick(self, date_from, date_to, from_period=None, to_period=None):
        vals = {
            'name': 'Sick',
            'employee_id': self.employee.id,
            'work_entry_type_id': self.sick_full.id,
            'request_date_from': date_from,
            'request_date_to': date_to,
        }
        if from_period:
            vals['request_date_from_period'] = from_period
        if to_period:
            vals['request_date_to_period'] = to_period
        return self.env['hr.leave'].create(vals)

    def _days_by_type(self, date_from=None):
        """Map each sick work entry type to the total working days booked against it,
        so assertions don't depend on the order the split produced the segments."""
        domain = [
            ('employee_id', '=', self.employee.id),
            ('work_entry_type_id', 'in', (self.sick_full + self.sick_50 + self.sick_unpaid).ids),
        ]
        if date_from:
            domain.append(('request_date_from', '>=', date_from))
        result = defaultdict(float)
        for leave in self.env['hr.leave'].search(domain):
            result[leave.work_entry_type_id] += leave.number_of_days
        return result

    def test_no_split_within_full_tier(self):
        # One Mon-Fri week, no prior sick: stays fully paid, not split.
        self._create_sick(date(2025, 3, 3), date(2025, 3, 7))
        days = self._days_by_type()
        self.assertEqual(days[self.sick_full], 5)
        self.assertFalse(days.get(self.sick_50))
        self.assertFalse(days.get(self.sick_unpaid))

    def test_split_full_and_partial(self):
        # A 5-working-day sick leave in March leaves 10 of the year's 15 fully paid days.
        # The 20-working-day sick leave in June (4 Mon-Fri weeks) is then 10 fully paid + 10 partially paid.
        self._create_sick(date(2025, 3, 3), date(2025, 3, 7))          # 5 wd
        self._create_sick(date(2025, 6, 2), date(2025, 6, 27))         # 20 wd
        days = self._days_by_type(date_from=date(2025, 6, 1))
        self.assertEqual(days[self.sick_full], 10)
        self.assertEqual(days[self.sick_50], 10)
        self.assertFalse(days.get(self.sick_unpaid))

    def test_split_partial_and_unpaid(self):
        # 40 working days of sick leave earlier in the year use up the 15 fully paid days and 25 of
        # the 30 partially paid ones. The next 10 are then 5 partially paid (up to day 45) + 5 unpaid.
        self._create_sick(date(2025, 1, 6), date(2025, 2, 28))         # 40 wd
        self._create_sick(date(2025, 6, 2), date(2025, 6, 13))         # 10 wd
        days = self._days_by_type(date_from=date(2025, 6, 1))
        self.assertEqual(days[self.sick_50], 5)
        self.assertEqual(days[self.sick_unpaid], 5)
        self.assertFalse(days.get(self.sick_full))

    def test_split_validated_together(self):
        # Validated in one go, the June leave still counts the 5 days of the March one before it.
        leaves = self.env['hr.leave'].with_context(leave_fast_create=True).create([{
            'name': 'Sick',
            'employee_id': self.employee.id,
            'work_entry_type_id': self.sick_full.id,
            'request_date_from': date_from,
            'request_date_to': date_to,
        } for date_from, date_to in (
            (date(2025, 6, 2), date(2025, 6, 27)),    # 20 wd
            (date(2025, 3, 3), date(2025, 3, 7)),     # 5 wd
        )])
        leaves.action_approve()
        days = self._days_by_type(date_from=date(2025, 6, 1))
        self.assertEqual(days[self.sick_full], 10)
        self.assertEqual(days[self.sick_50], 10)

    def test_split_without_partial_type(self):
        # Without the half paid type, the 16th to 45th days stay fully paid.
        self.sick_50.unlink()
        self._create_sick(date(2025, 1, 6), date(2025, 2, 28))         # 40 wd
        self._create_sick(date(2025, 6, 2), date(2025, 6, 13))         # 10 wd
        days = self._days_by_type()
        self.assertEqual(days[self.sick_full], 45)
        self.assertEqual(days[self.sick_unpaid], 5)

    def test_split_without_unpaid_type(self):
        # With the unpaid type archived, the days beyond the 45th stay half paid.
        self.sick_unpaid.active = False
        self._create_sick(date(2025, 1, 6), date(2025, 2, 28))         # 40 wd
        self._create_sick(date(2025, 6, 2), date(2025, 6, 13))         # 10 wd
        days = self._days_by_type(date_from=date(2025, 6, 1))
        self.assertEqual(days[self.sick_50], 10)
        self.assertFalse(days.get(self.sick_full))
        self.assertEqual(len(self.env['hr.leave'].search([
            ('employee_id', '=', self.employee.id), ('request_date_from', '>=', date(2025, 6, 1)),
        ])), 1, "A single half paid leave, not one per tier")

    def test_split_half_day_boundary(self):
        # 15.5 working days in one leave: first 15 fully paid, the trailing half-day partial.
        self._create_sick(date(2025, 6, 2), date(2025, 6, 23), to_period='am')  # 15 wd + Mon am
        days = self._days_by_type()
        self.assertEqual(days[self.sick_full], 15)
        self.assertEqual(days[self.sick_50], 0.5)
        self.assertFalse(days.get(self.sick_unpaid))

    def test_payslip_partial_sick_deduction(self):
        # 15 fully-paid days earlier in the year, then 5 partial sick days in the payslip month.
        self._create_sick(date(2025, 3, 3), date(2025, 3, 21))     # 15 wd -> fills full tier
        self._create_sick(date(2025, 6, 2), date(2025, 6, 6))      # 5 wd -> all partial (50%)
        payslip = self.env['hr.payslip'].create({
            'name': 'June',
            'employee_id': self.employee.id,
            'version_id': self.employee.version_id.id,
            'struct_id': self.uae_structure.id,
            'date_from': date(2025, 6, 1),
            'date_to': date(2025, 6, 30),
        })
        payslip.compute_sheet()
        # 5 partial days each count half an unpaid day.
        self.assertEqual(payslip.days_on_leave_for_period, 2.5)
        unpaid_line = payslip.line_ids.filtered(lambda line: line.code == 'UNPAIDDAYS')
        self.assertEqual(len(unpaid_line), 1)
        # 5000 over June's 21 working days is 238.10 a day, of which 2.5 days are docked.
        self.assertAlmostEqual(unpaid_line.total, -595.24, places=2)
