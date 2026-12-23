# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import date

from dateutil.relativedelta import relativedelta

from odoo import models
from odoo.tools import float_round

# The income year runs from 1 April to 31 March (Income Tax Law, s.3(g); financial year since 2022-2023)
L10N_MM_INCOME_YEAR_START_MONTH = 4


class HrPayslip(models.Model):
    _inherit = 'hr.payslip'

    def _get_data_files_to_update(self):
        # Note: file order should be maintained
        return super()._get_data_files_to_update() + [(
            'l10n_mm_hr_payroll', [
                'data/hr_salary_rule_category_data.xml',
                'data/hr_rule_parameter_data.xml',
                'data/hr_salary_rule_data.xml',
            ])]

    # -------------------------------------------------------------------------
    # Worked days
    # -------------------------------------------------------------------------

    def _l10n_mm_get_paid_days(self):
        """Calendar days of the period paid by the wage: the weekly rest days, public holidays and paid leaves
        of a monthly-paid worker are paid days (Leave and Holidays Act, s.3), so the calendar days of the
        period are prorated by the share of the paid hours."""
        self.ensure_one()
        calendar_days = (self.date_to - self.date_from).days + 1
        if self.ignore_worked_day_lines:
            return calendar_days
        lines = self.worked_days_line_ids.filtered(lambda line: not line.work_entry_type_id.is_extra_hours)
        total_hours = sum(lines.mapped('number_of_hours'))
        if not total_hours:
            return 0.0
        paid_hours = sum(lines.filtered('is_paid').mapped('number_of_hours'))
        return calendar_days * paid_hours / total_hours

    def _l10n_mm_get_minimum_wage_floor(self):
        """Minimum wage due for the paid days of the period: the daily minimum wage (8 hours) and, unless
        the employer has fewer than 10 workers, the additional daily allowance."""
        self.ensure_one()
        daily_rate = self._rule_parameter('l10n_mm_minimum_wage_daily')
        if not self.payroll_config_id.l10n_mm_fewer_than_10_workers:
            daily_rate += self._rule_parameter('l10n_mm_minimum_wage_allowance_daily')
        return daily_rate * self._l10n_mm_get_paid_days()

    # -------------------------------------------------------------------------
    # Social security
    # -------------------------------------------------------------------------

    def _l10n_mm_is_ssb_insured(self):
        """The contribution of the whole month is due when the insured person works at least one day in the
        calendar month (Social Security Rules, r.64(a))."""
        self.ensure_one()
        if self.payroll_config_id.l10n_mm_ssb_not_covered or self.version_id.l10n_mm_ssb_exempt:
            return False
        if self.ignore_worked_day_lines:
            return True
        return any(
            line.work_entry_type_id.count_as == 'working_time' and line.number_of_hours > 0
            for line in self.worked_days_line_ids
        )

    def _l10n_mm_get_ssb_rates(self):
        """Employee and employer social security rates (%): Health and Social Care insurance (higher for the
        insured persons first registered after 60, Social Security Rules, r.55(a)) and, for the employer only,
        Employment Injury insurance (r.58), declared and paid together to the Social Security Board."""
        self.ensure_one()
        key = 'over_60' if self.version_id.l10n_mm_ssb_over_60 else 'standard'
        employee_rate = self._rule_parameter('l10n_mm_ssb_rates_employee')[key]
        health_rate, injury_rate = self._rule_parameter('l10n_mm_ssb_rates_employer')[key]
        if self.payroll_config_id.l10n_mm_increased_employment_injury_rate:
            injury_rate = self._rule_parameter('l10n_mm_ssb_ei_increased_rate')
        return employee_rate, health_rate + injury_rate

    def _l10n_mm_get_ssb_base(self, contribution_wage):
        """Clamp the monthly wages between the minimum wage (Social Security Rules, r.60(a)) and the ceiling."""
        self.ensure_one()
        calendar_days = (self.date_to - self.date_from).days + 1
        floor = self._rule_parameter('l10n_mm_minimum_wage_daily') * calendar_days
        base = max(contribution_wage, floor)
        ceiling = self._rule_parameter('l10n_mm_ssb_wage_ceiling')
        if ceiling:
            base = min(base, ceiling)
        return base

    # -------------------------------------------------------------------------
    # Personal income tax
    # -------------------------------------------------------------------------

    def _l10n_mm_get_income_year_dates(self):
        """First and last day of the income year (1 April - 31 March) containing the end of the period."""
        self.ensure_one()
        year = self.date_to.year if self.date_to.month >= L10N_MM_INCOME_YEAR_START_MONTH else self.date_to.year - 1
        date_start = date(year, L10N_MM_INCOME_YEAR_START_MONTH, 1)
        return date_start, date_start + relativedelta(years=1, days=-1)

    def _l10n_mm_get_ytd_line_total(self, codes):
        """Total of the given rule codes on the validated payslips of the same income year ending before this
        payslip, e.g. the salary already paid and the tax already withheld."""
        self.ensure_one()
        income_year_start = self._l10n_mm_get_income_year_dates()[0]
        payslips = self.env['hr.payslip'].search([
            ('id', '!=', self.id),
            ('employee_id', '=', self.employee_id.id),
            ('company_id', '=', self.company_id.id),
            ('state', 'in', ['validated', 'paid']),
            ('date_from', '>=', income_year_start),
            ('date_to', '<', self.date_from),
        ])
        line_values = payslips._get_line_values(codes, compute_sum=True)
        return sum(line_values[code]['sum']['total'] for code in codes)

    def _l10n_mm_get_remaining_instalments(self):
        """PAYE instalments left in the income year, this payslip included: up to March, or up to the end of
        the contract when it ends earlier, so the last payslip settles the tax of the year."""
        self.ensure_one()
        end = self._l10n_mm_get_income_year_dates()[1]
        if self.version_id.contract_date_end and self.version_id.contract_date_end < end:
            end = self.version_id.contract_date_end
        months_after = (end.year - self.date_to.year) * 12 + end.month - self.date_to.month
        return max(months_after, 0) + 1

    def _l10n_mm_compute_progressive_tax(self, taxable_income):
        """Apply the yearly progressive schedule: list of (upper bound, rate), the last upper bound is None."""
        self.ensure_one()
        tax = 0.0
        lower_bound = 0.0
        for upper_bound, rate in self._rule_parameter('l10n_mm_pit_progressive_schedule'):
            if upper_bound is not None and taxable_income > upper_bound:
                tax += (upper_bound - lower_bound) * rate / 100
                lower_bound = upper_bound
            else:
                tax += max(taxable_income - lower_bound, 0.0) * rate / 100
                break
        return tax

    def _l10n_mm_get_pit_reliefs(self, annual_income, annual_ssb, life_insurance):
        """Yearly reliefs deducted from the total salary income (Income Tax Law, s.6; Union Taxation Law, s.20
        and 21). Non-resident foreigners are not entitled to any relief (Union Taxation Law, s.24(b)). The
        donations relief (Income Tax Law, s.6-A) is not computed on the payslips.
        """
        self.ensure_one()
        version = self.version_id
        if version.l10n_mm_tax_residency == 'non_resident_foreigner':
            return 0.0
        basic_relief = min(
            annual_income * self._rule_parameter('l10n_mm_pit_basic_relief_rate') / 100,
            self._rule_parameter('l10n_mm_pit_basic_relief_cap'))
        dependant_reliefs = (
            version.l10n_mm_spouse_relief * self._rule_parameter('l10n_mm_pit_spouse_relief')
            + version.l10n_mm_children * self._rule_parameter('l10n_mm_pit_child_relief')
            + version.l10n_mm_parents * self._rule_parameter('l10n_mm_pit_parent_relief')
        )
        return basic_relief + dependant_reliefs + life_insurance + annual_ssb

    def _l10n_mm_compute_annual_tax(self, annual_income, reliefs):
        """Tax of the income year on the estimated salary income.

        Up to the exemption threshold no tax is due; above it, the whole salary income is taxable
        (Union Taxation Law, s.19(a) and (b)).
        """
        self.ensure_one()
        if annual_income <= self._rule_parameter('l10n_mm_pit_exemption_threshold'):
            return 0.0
        residency = self.version_id.l10n_mm_tax_residency
        if residency == 'non_resident_foreigner':
            return self._l10n_mm_compute_progressive_tax(annual_income)
        progressive_tax = self._l10n_mm_compute_progressive_tax(max(annual_income - reliefs, 0.0))
        if residency == 'non_resident_citizen':
            flat_tax = annual_income * self._rule_parameter('l10n_mm_pit_non_resident_citizen_rate') / 100
            return min(progressive_tax, flat_tax)
        return progressive_tax

    def _l10n_mm_compute_paye(self, annual_tax, withheld):
        """Spread the tax of the year not withheld yet over the remaining instalments, in as equal instalments
        as possible: an over or under deduction is adjusted in the following months (Income Tax Law, s.16(a))."""
        self.ensure_one()
        paye = max(annual_tax - withheld, 0.0) / self._l10n_mm_get_remaining_instalments()
        return float_round(paye, precision_digits=0, rounding_method='HALF-UP')

    # -------------------------------------------------------------------------
    # Termination
    # -------------------------------------------------------------------------

    def _l10n_mm_get_service_months(self):
        """Complete months of continuous service at the end of the period or of the contract."""
        self.ensure_one()
        version = self.version_id
        start = version.contract_date_start or version.date_version
        end = min(version.contract_date_end or self.date_to, self.date_to)
        delta = relativedelta(end + relativedelta(days=1), start)
        return delta.years * 12 + delta.months

    def _l10n_mm_get_severance_months(self):
        """Months of salary due as severance for the length of service (Ministry Notification 84/2015)."""
        self.ensure_one()
        service_months = self._l10n_mm_get_service_months()
        severance_months = 0.0
        for minimum_months, months in self._rule_parameter('l10n_mm_severance_scale'):
            if service_months >= minimum_months:
                severance_months = months
        return severance_months
