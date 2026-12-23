# Part of Odoo. See LICENSE file for full copyright and licensing details.

from collections import defaultdict
from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

from odoo import models
from odoo.tools import float_round

SICK_FULL_PAID_DAYS = 15
SICK_HALF_PAID_DAYS = 30


class HrLeave(models.Model):
    _inherit = "hr.leave"

    def _l10n_ae_get_sick_work_entry_types(self):
        """:return: the work entry types of the half paid and unpaid sick tiers, each empty if
            archived, deleted or not loaded yet
        :rtype: tuple
        """
        return tuple(
            (self.env.ref(xmlid, raise_if_not_found=False) or self.env['hr.work.entry.type']).filtered('active')
            for xmlid in (
                'hr_work_entry.uae_work_entry_type_sick_leave_50',
                'hr_work_entry.uae_work_entry_type_sick_leave_unpaid',
            )
        )

    def _l10n_ae_get_sick_leave_split(self, days_per_year, taken_per_year):
        """Split this sick leave across the UAE statutory sick-pay tiers: fully paid (its own
        type), half paid and unpaid. The days of a tier whose type is missing stay in the tier
        before it.

        :param dict days_per_year: this leave's working days per calendar year
        :param dict taken_per_year: the sick days already counted toward each year's tiers
        :return: ordered list of (hr.work.entry.type, working days) tuples, consecutive days of
            the same type together, covering exactly self.number_of_days
        """
        self.ensure_one()
        partial_type, unpaid_type = self._l10n_ae_get_sick_work_entry_types()
        partial_type = partial_type or self.work_entry_type_id
        unpaid_type = unpaid_type or partial_type
        result = []
        for year, duration in sorted(days_per_year.items()):
            taken = taken_per_year.get(year, 0.0)
            full_days = min(duration, max(0, SICK_FULL_PAID_DAYS - taken))
            half_days = min(duration - full_days, max(0, SICK_FULL_PAID_DAYS + SICK_HALF_PAID_DAYS - taken - full_days))
            unpaid_days = duration - full_days - half_days
            for work_entry_type, days in ((self.work_entry_type_id, full_days), (partial_type, half_days), (unpaid_type, unpaid_days)):
                if not days:
                    continue
                if result and result[-1][0] == work_entry_type:
                    result[-1] = (work_entry_type, result[-1][1] + days)
                else:
                    result.append((work_entry_type, days))
        return result

    def _l10n_ae_get_days_per_year(self):
        """This leave's working days count, partitioned by the calendar year they fall in.
        """
        self.ensure_one()
        years = list(range(self.request_date_from.year, self.request_date_to.year + 1))

        if len(years) == 1:
            return {self.request_date_from.year: self.number_of_days}

        tz = ZoneInfo(self.employee_id._get_tz(self.request_date_from))
        domain = self._l10n_ae_get_duration_domain()
        days_per_year = {}
        allocated = 0.0
        for year in years[:-1]:
            year_end = datetime.combine(date(year, 12, 31), time.max, tz).astimezone(UTC).replace(tzinfo=None)
            # Measured cumulatively from the start of the leave, so only the year ends are boundaries.
            cumulative = self.employee_id._get_work_days_data_batch(
                self.date_from, min(self.date_to, year_end),
                compute_leaves=not self.work_entry_type_id.include_public_holidays_in_duration,
                domain=domain, calendar=self.resource_calendar_id,
            )[self.employee_id.id]['days']
            days_per_year[year] = float_round(cumulative - allocated, precision_rounding=0.5)
            allocated += days_per_year[year]
        days_per_year[years[-1]] = self.number_of_days - allocated
        return days_per_year

    def _l10n_ae_get_duration_domain(self):
        """The resource leaves deducted when measuring part of this leave, as its duration does."""
        self.ensure_one()
        return [
            ('count_as', '=', 'absence'),
            ('company_id', 'in', self.env.companies.ids + self.env.context.get('allowed_company_ids', [])),
            # The resource leave this leave owns must not shorten its own duration.
            '|', ('holiday_id', '=', False), ('holiday_id', '!=', self.id),
        ]

    def _l10n_ae_get_days_until(self, date_to):
        """This leave's working days falling on or before `date_to`, measured the way its duration is.

        :return: float
        """
        self.ensure_one()
        if self.request_date_to <= date_to:
            return self.number_of_days
        if self.request_date_from > date_to:
            return 0.0
        tz = ZoneInfo(self.employee_id._get_tz(self.request_date_from))
        cutoff = datetime.combine(date_to, time.max, tz).astimezone(UTC).replace(tzinfo=None)
        days = self.employee_id._get_work_days_data_batch(
            self.date_from, cutoff,
            compute_leaves=not self.work_entry_type_id.include_public_holidays_in_duration,
            domain=self._l10n_ae_get_duration_domain(), calendar=self.resource_calendar_id,
        )[self.employee_id.id]['days']
        return float_round(days, precision_rounding=0.5)

    def _l10n_ae_split_sick_leaves(self):
        """Split these sick leaves across the statutory tiers, from the earliest one. Each leave
        counts the sick days validated before it, and those of the leaves split before it.

        A leave straddling year-end counts toward each year's tiers only the days falling in it.

        :return: the leaves resulting from the split
        """
        partial_type, unpaid_type = self._l10n_ae_get_sick_work_entry_types()
        sick_types = self.work_entry_type_id | partial_type | unpaid_type
        validated_leaves = self.env['hr.leave'].search([
            ('id', 'not in', self.ids),
            ('employee_id', 'in', self.employee_id.ids),
            ('state', '=', 'validate'),
            ('work_entry_type_id', 'in', sick_types.ids),
            ('request_date_to', '>=', date(min(self.mapped('request_date_from')).year, 1, 1)),
            ('request_date_from', '<', date(max(self.mapped('request_date_to')).year + 1, 1, 1)),
        ])
        # Per employee, the start and the days per year of the leaves counting toward the tiers
        counted_leaves = defaultdict(list)
        for leave in validated_leaves:
            counted_leaves[leave.employee_id].append((leave.date_from, leave._l10n_ae_get_days_per_year()))

        result = self.env['hr.leave']
        for leave in self.sorted('date_from'):
            taken_per_year = defaultdict(float)
            for date_from, days_per_year in counted_leaves[leave.employee_id]:
                if date_from < leave.date_from:
                    for year, days in days_per_year.items():
                        taken_per_year[year] += days
            days_per_year = leave._l10n_ae_get_days_per_year()
            split = leave._l10n_ae_get_sick_leave_split(days_per_year, taken_per_year)
            if split:
                use_worked_days = leave.work_entry_type_id.count_days_as == 'working'
                result |= leave._create_leaves_from_split(split, use_worked_days=use_worked_days)
            else:
                result |= leave
            counted_leaves[leave.employee_id].append((leave.date_from, days_per_year))
        return result

    def _action_validate(self, check_state=True):
        sick_leaves = self.filtered(
            lambda leave: leave.company_id.country_code == 'AE' and leave.work_entry_type_id.code == '013.00',
        )
        if not sick_leaves:
            return super()._action_validate(check_state=check_state)
        leaves = (self - sick_leaves) | sick_leaves._l10n_ae_split_sick_leaves()
        return super(HrLeave, leaves)._action_validate(check_state=check_state)
