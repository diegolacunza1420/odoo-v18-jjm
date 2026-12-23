# Part of Odoo. See LICENSE file for full copyright and licensing details.

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models

# Insured persons first registered after this age contribute at the higher rate (Social Security Rules, r.55(a)(ii))
L10N_MM_SSB_SENIOR_AGE = 60


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    l10n_mm_tax_residency = fields.Selection(readonly=False, related="version_id.l10n_mm_tax_residency", inherited=True, groups="hr_payroll.group_hr_payroll_user")
    l10n_mm_spouse_relief = fields.Boolean(readonly=False, related="version_id.l10n_mm_spouse_relief", inherited=True, groups="hr_payroll.group_hr_payroll_user")
    l10n_mm_children = fields.Integer(readonly=False, related="version_id.l10n_mm_children", inherited=True, groups="hr_payroll.group_hr_payroll_user")
    l10n_mm_parents = fields.Integer(readonly=False, related="version_id.l10n_mm_parents", inherited=True, groups="hr_payroll.group_hr_payroll_user")
    l10n_mm_ssb_exempt = fields.Boolean(readonly=False, related="version_id.l10n_mm_ssb_exempt", inherited=True, groups="hr_payroll.group_hr_payroll_user")
    l10n_mm_ssb_over_60 = fields.Boolean(readonly=False, related="version_id.l10n_mm_ssb_over_60", inherited=True, groups="hr_payroll.group_hr_payroll_user")
    l10n_mm_ssb_number = fields.Char(readonly=False, related="version_id.l10n_mm_ssb_number", inherited=True, groups="hr.group_hr_user")
    l10n_mm_tin = fields.Char(readonly=False, related="version_id.l10n_mm_tin", inherited=True, groups="hr.group_hr_user")
    l10n_mm_hired_over_60 = fields.Boolean(compute="_compute_l10n_mm_hired_over_60", groups="hr_payroll.group_hr_payroll_user")

    @api.depends('birthday', 'version_ids.contract_date_start')
    def _compute_l10n_mm_hired_over_60(self):
        # The senior rate only concerns the employees older than 60 when first hired: the field is hidden for the others
        for employee in self:
            start_dates = [start for start in employee.version_ids.mapped('contract_date_start') if start]
            employee.l10n_mm_hired_over_60 = employee._l10n_mm_is_over_60(min(start_dates, default=False))

    def _l10n_mm_is_over_60(self, date):
        """Whether the employee is older than 60 at the given date, False without employee (contract templates)."""
        if not self:
            return False
        self.ensure_one()
        birthday = self.sudo().birthday
        return bool(birthday and date and date > birthday + relativedelta(years=L10N_MM_SSB_SENIOR_AGE))
