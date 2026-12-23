# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date
from freezegun import freeze_time

from odoo.tests import common, tagged

from odoo.addons.l10n_ae_hr_payroll.tests.common import TestL10nAeHrPayrollCommon


@tagged('post_install', 'post_install_l10n', '-at_install')
class TestHrEmployee(common.TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def test_worked_years(self):
        employee_1 = self.env['hr.employee'].create({
            'name': 'Test Employee 1',
            'contract_date_start': date(2023, 2, 15),
            'date_version': date(2023, 2, 15),
            'wage': 15_000.0,
        })

        with freeze_time('2025-2-15'):
            departure_notice_1 = self.env['hr.employee.departure'].create({
                'employee_id':  employee_1.id,
                'dismissal_date': date(2025, 2, 14),
                'departure_description': 'foo',
            })
            departure_notice_1.action_register()

        self.assertAlmostEqual(employee_1._l10n_ae_get_worked_years(), 2, 2, "This employee has worked for 2 years")

    def test_departure_reasons(self):
        """ A UAE company only offers the UAE end of service reasons, the first one by default. Before the
        module update, the generic reasons are kept. """
        ae_company = self.env['res.company'].create({'name': 'AE Company', 'country_id': self.env.ref('base.ae').id})
        be_company = self.env['res.company'].create({'name': 'BE Company', 'country_id': self.env.ref('base.be').id})
        Departure = self.env['hr.employee.departure']
        ae_reasons = self.env['hr.departure.reason'].search([('country_id.code', '=', 'AE')])
        self.assertEqual(len(ae_reasons), 18)

        ae_departure = Departure.with_company(ae_company)
        self.assertEqual(self.env['hr.departure.reason'].search(ae_departure._get_departure_reason_domain()), ae_reasons)
        self.assertEqual(ae_departure._get_default_departure_reason(),
                         self.env.ref('l10n_ae_hr_payroll.departure_contract_expires_not_renewed'))

        be_departure = Departure.with_company(be_company)
        self.assertIn(self.env.ref('hr.departure_fired'), self.env['hr.departure.reason'].search(be_departure._get_departure_reason_domain()))
        self.assertTrue(be_departure._get_default_departure_reason())

        # UAE reasons not loaded yet (code deployed before the module update)
        ae_reasons.active = False
        self.assertEqual(ae_departure._get_departure_reason_domain(), Departure._get_departure_reason_domain())
        self.assertTrue(ae_departure._get_default_departure_reason())


@tagged('post_install', 'post_install_l10n', '-at_install')
class TestUnpaidDays(TestL10nAeHrPayrollCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.unpaid = cls.env.ref('hr_work_entry.uae_work_entry_type_unpaid_leave')
        cls.employee = cls._create_employee('Unpaid Employee', date(2023, 1, 1))

    def _create_leave(self, date_from, date_to, work_entry_type=None):
        leave = self.env['hr.leave'].create({
            'name': 'Unpaid',
            'employee_id': self.employee.id,
            'work_entry_type_id': (work_entry_type or self.unpaid).id,
            'request_date_from': date_from,
            'request_date_to': date_to,
        })
        self.assertEqual(leave.state, 'validate')
        return leave

    def _unpaid_days(self, date_to):
        return self.employee._l10n_ae_get_unpaid_days(date_to)[self.employee]

    def test_unpaid_days_counted_up_to_the_date(self):
        self._create_leave(date(2025, 3, 3), date(2025, 3, 7))     # 5 wd
        self._create_leave(date(2025, 8, 4), date(2025, 8, 8))     # 5 wd
        self.assertEqual(self._unpaid_days(date(2025, 6, 30)), 5)
        self.assertEqual(self._unpaid_days(date(2025, 12, 31)), 10)

    def test_unpaid_leave_cut_at_the_date(self):
        # Mon 23 June to Fri 4 July: 6 of its 10 working days fall on or before Mon 30 June.
        self._create_leave(date(2025, 6, 23), date(2025, 7, 4))
        self.assertEqual(self._unpaid_days(date(2025, 6, 30)), 6)

    def test_unpaid_sick_leave_counts(self):
        self._create_leave(
            date(2025, 3, 3), date(2025, 3, 7),
            work_entry_type=self.env.ref('hr_work_entry.uae_work_entry_type_sick_leave_unpaid'),
        )
        self.assertEqual(self._unpaid_days(date(2025, 6, 30)), 5)

    def test_worked_duration_ignores_later_unpaid_leave(self):
        """Recomputing a past period must not deduct unpaid leave taken after it."""
        self._create_leave(date(2025, 3, 3), date(2025, 3, 7))
        # 30 June less the 5 unpaid days is 25 June: 2 years, 5 months and 24 days of service.
        self.assertEqual(self.employee._l10n_ae_get_worked_duration(date(2025, 6, 30)), (2, 5, 24.0))
        self._create_leave(date(2025, 8, 4), date(2025, 8, 8))
        # As a later recomputation would, in a new transaction.
        self.env.invalidate_all()
        self.assertEqual(self.employee._l10n_ae_get_worked_duration(date(2025, 6, 30)), (2, 5, 24.0))
