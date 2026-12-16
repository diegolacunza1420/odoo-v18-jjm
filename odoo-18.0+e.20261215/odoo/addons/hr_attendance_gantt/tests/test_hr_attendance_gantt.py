# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date, datetime, time
from dateutil.relativedelta import relativedelta
from odoo.tests.common import tagged, TransactionCase
from pytz import timezone, utc


@tagged('-at_install', 'post_install')
class TestHrAttendanceGantt(TransactionCase):
    def test_gantt_progress_bar(self):
        contracts_installed = 'hr.contract' in self.env
        calendar_8 = self.env['resource.calendar'].create({
            'name': 'Calendar 8h',
            'tz': 'UTC',
            'hours_per_day': 8.0,
            'attendance_ids': [
                (0, 0, {'name': 'Monday Morning', 'dayofweek': '0', 'hour_from': 9, 'hour_to': 12, 'day_period': 'morning'}),
                (0, 0, {'name': 'Monday Afternoon', 'dayofweek': '0', 'hour_from': 12, 'hour_to': 17, 'day_period': 'afternoon'}),
            ]
        })

        calendar_10 = self.env['resource.calendar'].create({
            'name': 'Calendar 10h',
            'tz': 'UTC',
            'hours_per_day': 10.0,
            'attendance_ids': [
                (0, 0, {'name': 'Monday Morning', 'dayofweek': '0', 'hour_from': 9, 'hour_to': 12, 'day_period': 'morning'}),
                (0, 0, {'name': 'Monday Afternoon', 'dayofweek': '0', 'hour_from': 12, 'hour_to': 19, 'day_period': 'afternoon'}),
            ]
        })

        calendar_12 = self.env['resource.calendar'].create({
            'name': 'Calendar 12h',
            'tz': 'UTC',
            'hours_per_day': 12.0,
            'attendance_ids': [
                (0, 0, {'name': 'Monday Morning', 'dayofweek': '0', 'hour_from': 9, 'hour_to': 12, 'day_period': 'morning'}),
                (0, 0, {'name': 'Monday Afternoon', 'dayofweek': '0', 'hour_from': 12, 'hour_to': 21, 'day_period': 'afternoon'}),
            ]
        })

        no_contract_emp = self.env['hr.employee'].create({
            'name': "Johnny NoContract",
            'resource_calendar_id': calendar_8.id
        })

        contract_emp = self.env['hr.employee'].create({
            'name': "Johhny Contract",
            'resource_calendar_id': calendar_10.id
        })

        if contracts_installed:
            self.env['hr.contract'].create([
                {
                    'name': 'Johnny Contract 8 hours',
                    'employee_id': contract_emp.id,
                    'date_start': date(2024, 1, 1),
                    'date_end': date(2024, 2, 29),
                    'resource_calendar_id': calendar_8.id,
                    'wage': 10,
                    'state': 'close'
                },
                {
                    'name': 'Johnny Contract 12 hours',
                    'employee_id': contract_emp.id,
                    'date_start': date(2024, 3, 1),
                    'resource_calendar_id': calendar_12.id,
                    'wage': 10,
                    'state': 'open'
                }
            ])

        # First Interval in January
        # No contract should have 8 hours
        # Contract should have 10 hours if contracts is not installed
        # Contract should have 8 hours if contracts is installed

        interval_1 = self.env['hr.attendance']._gantt_progress_bar('employee_id',
                                                                  [no_contract_emp.id, contract_emp.id],
                                                                  datetime(2024, 1, 8),
                                                                  datetime(2024, 1, 14))

        self.assertEqual(interval_1[no_contract_emp.id]['max_value'], 8)

        if contracts_installed:
            self.assertEqual(interval_1[contract_emp.id]['max_value'], 8)
        else:
            self.assertEqual(interval_1[contract_emp.id]['max_value'], 10)

        # Second Interval in March
        # No contract should have 8 hours
        # Contract employee should have 10 hours if contracts is not installed
        # Contract employee should have 12 hours if contracts is installed

        interval_2 = self.env['hr.attendance']._gantt_progress_bar('employee_id',
                                                                  [no_contract_emp.id, contract_emp.id],
                                                                  datetime(2024, 3, 4),
                                                                  datetime(2024, 3, 10))

        self.assertEqual(interval_2[no_contract_emp.id]['max_value'], 8)

        if contracts_installed:
            self.assertEqual(interval_2[contract_emp.id]['max_value'], 12)
        else:
            self.assertEqual(interval_2[contract_emp.id]['max_value'], 10)

    def test_gantt_progress_with_flexible_employees(self):
        flexible_calendar, calendar = self.env['resource.calendar'].create([
            {
                'name': 'Calendar 8h',
                'tz': 'UTC',
                'full_time_required_hours': 8.0,
                'hours_per_day': 8.0,
                'flexible_hours': True,
            }, {
                'name': 'Calendar 8h',
                'tz': 'UTC',
                'full_time_required_hours': 8.0,
                'hours_per_day': 8.0,
                'attendance_ids': [
                    (0, 0, {'name': 'Monday Morning', 'dayofweek': '0', 'hour_from': 9, 'hour_to': 12, 'day_period': 'morning'}),
                    (0, 0, {'name': 'Monday Afternoon', 'dayofweek': '0', 'hour_from': 12, 'hour_to': 17, 'day_period': 'afternoon'}),
                ],
            },
        ])

        emp1, emp2 = self.env['hr.employee'].create([
            {'name': 'freelance1', 'employee_type': 'freelance', 'resource_calendar_id': flexible_calendar.id},
            {'name': 'freelance2', 'employee_type': 'freelance', 'resource_calendar_id': calendar.id},
        ])
        self.assertTrue(emp1.is_flexible)
        self.assertFalse(emp2.is_flexible)
        calendar.flexible_hours = True  # emp2 should now have a flexible hours as well

        interval = self.env['hr.attendance']._gantt_progress_bar(
            'employee_id',
            [emp1.id, emp2.id],
            datetime(2024, 1, 8),
            datetime(2024, 1, 15),
        )

        self.assertEqual(interval[emp1.id]['max_value'], 8)
        self.assertEqual(interval[emp2.id]['max_value'], 8)

        # If the user is not in UTC time, the start and stop datetimes will not at midnight.
        # This could cause issues with the calculation of attendance intervals and, in turn, max_value.
        # This block simulates this case. We'll simulate in Europe/Zurich time

        self.env.user.write({'tz': 'Europe/Zurich'})  # UTC+2 (summer) or UTC+1 (winter)
        interval_non_utc = self.env['hr.attendance']._gantt_progress_bar(
            'employee_id',
            [emp1.id, emp2.id],
            datetime(2024, 1, 7, 22, 0),
            datetime(2024, 1, 14, 22, 0),
        )

        # The max value should be the same, regardless of the browser timezone
        self.assertEqual(interval_non_utc[emp1.id]['max_value'], 8)
        self.assertEqual(interval_non_utc[emp2.id]['max_value'], 8)

    def test_gantt_progress_flexible_employee_negative_utc_offset(self):
        flexible_calendar = self.env['resource.calendar'].create({
            'name': 'Flexible 8h',
            'tz': 'America/Costa_Rica',
            'company_id': False,
            'full_time_required_hours': 40.0,
            'hours_per_day': 8.0,
            'flexible_hours': True,
        })
        employee = self.env['hr.employee'].create({
            'name': 'Costa Rica Employee',
            'tz': 'America/Costa_Rica',
            'resource_calendar_id': flexible_calendar.id,
        })
        self.env.user.tz = 'America/Costa_Rica'  # UTC-6

        # Day scale: Tuesday 2024-01-09 00:00 -> 2024-01-10 00:00 in Costa Rica time
        progress_bar = self.env['hr.attendance']._gantt_progress_bar(
            'employee_id',
            employee.ids,
            datetime(2024, 1, 9, 6, 0),
            datetime(2024, 1, 10, 6, 0),
        )
        self.assertEqual(progress_bar[employee.id]['max_value'], 8)

        # Tests with the user in a different timezone
        self.env.user.tz = 'UTC'
        progress_bar = self.env['hr.attendance']._gantt_progress_bar(
            'employee_id',
            employee.ids,
            datetime(2024, 1, 9, 0, 0),
            datetime(2024, 1, 10, 0, 0),
        )
        self.assertEqual(progress_bar[employee.id]['max_value'], 8)

    def test_gantt_progress_bar_overnight_attendance(self):
        """Check that an attendance crossing the bounds of the displayed period counts, in each period, for its
        part inside the period (lunch break removed), on both sides of UTC."""
        def to_utc(tz, *args):
            return timezone(tz).localize(datetime(*args)).astimezone(utc).replace(tzinfo=None)

        def progress_value(employee, tz, start, stop):
            progress_bar = self.env['hr.attendance']._gantt_progress_bar(
                'employee_id', employee.ids, to_utc(tz, *start), to_utc(tz, *stop))
            return progress_bar[employee.id]['value']

        std_calendar = self.env.ref('resource.resource_calendar_std')  # 8-12 and 13-17 from Monday to Friday
        for tz in ('America/New_York', 'UTC', 'Pacific/Auckland'):
            with self.subTest(tz=tz):
                self.env.user.tz = tz
                employee = self.env['hr.employee'].create({
                    'name': f'Night Employee {tz}',
                    'tz': tz,
                    'resource_calendar_id': std_calendar.copy({'tz': tz}).id,
                })
                self.env['hr.attendance'].create([{
                    # Monday 22:00 to Tuesday 06:00
                    'employee_id': employee.id,
                    'check_in': to_utc(tz, 2024, 1, 8, 22),
                    'check_out': to_utc(tz, 2024, 1, 9, 6),
                }, {
                    # Wednesday 22:00 to Friday 06:00
                    'employee_id': employee.id,
                    'check_in': to_utc(tz, 2024, 1, 10, 22),
                    'check_out': to_utc(tz, 2024, 1, 12, 6),
                }, {
                    # Sunday 22:00 to Monday 06:00
                    'employee_id': employee.id,
                    'check_in': to_utc(tz, 2024, 1, 14, 22),
                    'check_out': to_utc(tz, 2024, 1, 15, 6),
                }])
                self.assertEqual(progress_value(employee, tz, (2024, 1, 8), (2024, 1, 9)), 2)
                self.assertEqual(progress_value(employee, tz, (2024, 1, 9), (2024, 1, 10)), 6)
                # the whole Thursday minus the lunch break
                self.assertEqual(progress_value(employee, tz, (2024, 1, 11), (2024, 1, 12)), 23)
                self.assertEqual(progress_value(employee, tz, (2024, 1, 8), (2024, 1, 15)), 2 + 6 + 2 + 23 + 6 + 2)
                self.assertEqual(progress_value(employee, tz, (2024, 1, 15), (2024, 1, 22)), 6)

        # The days of the user and of the employee differ: the attendance is split at the midnight of the user,
        # which is noon (the start of the lunch break) for the employee.
        self.env.user.tz = 'Europe/Brussels'
        employee = self.env['hr.employee'].create({
            'name': 'Auckland Employee',
            'tz': 'Pacific/Auckland',
            'resource_calendar_id': std_calendar.copy({'tz': 'Pacific/Auckland'}).id,
        })
        attendance = self.env['hr.attendance'].create({
            'employee_id': employee.id,
            'check_in': to_utc('Pacific/Auckland', 2024, 1, 8, 9),
            'check_out': to_utc('Pacific/Auckland', 2024, 1, 8, 17),
        })
        self.assertEqual(attendance.worked_hours, 7)
        self.assertEqual(progress_value(employee, 'Europe/Brussels', (2024, 1, 7), (2024, 1, 8)), 3)
        self.assertEqual(progress_value(employee, 'Europe/Brussels', (2024, 1, 8), (2024, 1, 9)), 4)

    def test_gantt_rows_exclude_archived_amployee(self):
        emp1 = self.env['hr.employee'].create({'name': 'Employee 1'})
        emp2 = self.env['hr.employee'].create({'name': 'Employee 2'})
        gantt_context = {
            'gantt_start_date': '2026-02-10',
            'group_by': ['employee_id'],
            'user_domain': [],
        }
        gantt_domain = [
            '&',
            ['check_in', '<', '2026-02-10 23:00:00'],
            '|',
            '&',
            ['check_in', '<', '2026-02-10 12:00:30'],
            ['check_out', '=', False],
            ['check_out', '>', '2026-02-09 23:00:00']
        ]
        gantt_read_specification = {
            'display_name': {},
            'check_in': {},
            'check_out': {},
            'employee_id': {
            'fields': {
                'display_name': {}
            }
            },
            'color': {},
            'overtime_progress': {}
        }
        self.env['hr.attendance'].create({
            'employee_id': emp1.id,
            'check_in': datetime(2026, 1, 9, 8, 0, 0),
            'check_out': datetime(2026, 1, 9, 17, 0, 0)
        })
        self.env['hr.attendance'].create({
            'employee_id': emp2.id,
            'check_in': datetime(2026, 1, 9, 8, 0, 0),
            'check_out': datetime(2026, 1, 9, 17, 0, 0)
        })
        emp2.active = False
        gaant_data = self.env['hr.attendance'].with_context(**gantt_context).get_gantt_data(
            domain=gantt_domain,
            groupby=['employee_id'],
            read_specification=gantt_read_specification,
            start_date='2026-02-10',
            stop_date='2026-03-10',
            unavailability_fields=['employee_id'],
            scale='day',
        )['groups']
        rows = [employee['employee_id'][0] for employee in gaant_data]
        self.assertIn(emp1.id, rows)
        self.assertNotIn(emp2.id, rows)

    def test_attendance_gantt_unavailabilities_flexible_employee(self):
        employee = self.env['hr.employee'].create({
            'name': 'Test Employee',
            'tz': 'UTC',
        })

        flexible_calendar = self.env['resource.calendar'].create({
            'name': 'Flex Calendar',
            'tz': 'UTC',
            'flexible_hours': True,
            'hours_per_day': 8,
            'full_time_required_hours': 40,
            'attendance_ids': [],
        })
        employee.resource_id.calendar_id = flexible_calendar

        if (Contract := self.env.get('hr.contract')) is not None:
            Contract.create({
                'name': 'Test Contract',
                'employee_id': employee.id,
                'state': 'open',
                'date_start': datetime(2018, 1, 1),
                'date_end': datetime(2020, 1, 1),
                'resource_calendar_id': flexible_calendar.id,
                'wage': 1000,
            })

        unavailabilities = self.env['hr.attendance']._gantt_unavailability(
            'employee_id',
            [employee.id],
            datetime(2019, 1, 1),
            datetime(2019, 1, 7),
            'week',
        )
        self.assertEqual(unavailabilities[employee.id], [])

        public_holiday = self.env['resource.calendar.leaves'].create({
            'name': 'Public Holiday',
            'date_from': datetime(2019, 1, 5, 0, 0, 0),
            'date_to': datetime(2019, 1, 5, 23, 59, 59),
        })

        unavailabilities = self.env['hr.attendance']._gantt_unavailability(
            'employee_id',
            [employee.id],
            datetime(2019, 1, 1),
            datetime(2019, 1, 7),
            'week',
        )
        self.assertEqual(unavailabilities[employee.id][0]['start'], public_holiday.date_from.astimezone(utc))
        self.assertEqual(unavailabilities[employee.id][0]['stop'], public_holiday.date_to.astimezone(utc).replace(microsecond=999999))

    def test_attendance_gantt_unavailabilities_fully_flexible_employee(self):
        """ A fully flexible employee has no calendar, hence no unavailability,
            while an employee without any contract is unavailable for the whole period.
        """
        if (Contract := self.env.get('hr.contract')) is None:
            self.skipTest('hr_contract module not installed')

        fully_flexible_employee, no_contract_employee = self.env['hr.employee'].create([
            {'name': 'Fully Flexible Employee', 'tz': 'UTC'},
            {'name': 'No Contract Employee', 'tz': 'UTC'},
        ])
        Contract.create({
            'name': 'Fully Flexible Contract',
            'employee_id': fully_flexible_employee.id,
            'state': 'open',
            'date_start': datetime(2018, 1, 1),
            'date_end': datetime(2020, 1, 1),
            'resource_calendar_id': False,
            'wage': 1000,
        })
        self.assertFalse(fully_flexible_employee.resource_calendar_id)

        start, stop = datetime(2019, 1, 1), datetime(2019, 1, 7)
        unavailabilities = self.env['hr.attendance']._gantt_unavailability(
            'employee_id',
            (fully_flexible_employee + no_contract_employee).ids,
            start,
            stop,
            'week',
        )
        self.assertEqual(unavailabilities[fully_flexible_employee.id], [])
        self.assertEqual(unavailabilities[no_contract_employee.id], [{
            'start': start.astimezone(utc),
            'stop': stop.astimezone(utc),
        }])

    def test_attendance_gantt_unavailabilities_calendar_change_mid_range(self):
        if (Contract := self.env.get('hr.contract')) is None:
            self.skipTest('hr_contract module not installed')

        monday_off_calendar, friday_off_calendar = self.env['resource.calendar'].create([
            {
                'name': '80% Monday off',
                'tz': 'UTC',
                'hours_per_day': 6.4,
                'attendance_ids': [
                    (0, 0, {'name': name, 'dayofweek': str(day), 'hour_from': 8, 'hour_to': 16, 'day_period': 'morning'})
                    for day, name in [('1', 'Tuesday'), ('2', 'Wednesday'), ('3', 'Thursday'), ('4', 'Friday')]
                ],
            },
            {
                'name': '80% Friday off',
                'tz': 'UTC',
                'hours_per_day': 6.4,
                'attendance_ids': [
                    (0, 0, {'name': name, 'dayofweek': str(day), 'hour_from': 8, 'hour_to': 16, 'day_period': 'morning'})
                    for day, name in [('0', 'Monday'), ('1', 'Tuesday'), ('2', 'Wednesday'), ('3', 'Thursday')]
                ],
            },
        ])

        employee = self.env['hr.employee'].create({
            'name': 'Anita Oliver',
            'tz': 'UTC',
            'resource_calendar_id': friday_off_calendar.id,
        })

        Contract.create([
            {
                'name': 'Monday off contract',
                'employee_id': employee.id,
                'date_start': date(2026, 6, 1),
                'date_end': date(2026, 7, 31),
                'resource_calendar_id': monday_off_calendar.id,
                'wage': 1,
                'state': 'close',
            },
            {
                'name': 'Friday off contract',
                'employee_id': employee.id,
                'date_start': date(2026, 8, 1),
                'resource_calendar_id': friday_off_calendar.id,
                'wage': 1,
                'state': 'open',
            },
        ])

        unavailabilities = self.env['hr.attendance']._gantt_unavailability(
            'employee_id',
            [employee.id],
            datetime(2026, 6, 30, 22, 0),
            datetime(2026, 8, 30, 22, 0),
            'month',
        )[employee.id]

        def is_unavailable(day):
            moment = utc.localize(datetime.combine(day, time(12, 0)))
            return any(inv['start'] <= moment <= inv['stop'] for inv in unavailabilities)

        self.assertTrue(is_unavailable(date(2026, 7, 6)), "Monday should be off in July")
        self.assertFalse(is_unavailable(date(2026, 7, 3)), "Friday should be worked in July")

        self.assertFalse(is_unavailable(date(2026, 8, 3)), "Monday should be worked in August")
        self.assertTrue(is_unavailable(date(2026, 8, 7)), "Friday should be off in August")
