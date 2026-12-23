# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HrVersion(models.Model):
    _inherit = 'hr.version'

    l10n_mm_tax_residency = fields.Selection([
        ('resident', "Resident"),
        ('non_resident_foreigner', "Non-resident Foreigner"),
        ('non_resident_citizen', "Non-resident Citizen"),
    ], string="Tax Residency", default='resident', required=True,
        groups="hr_payroll.group_hr_payroll_user", tracking=1,
        help="Resident: citizens, and foreigners present in Myanmar for at least 183 days in the income year: "
             "the reliefs are deducted before the progressive schedule.\n"
             "Non-resident Foreigner: taxed with the progressive schedule on the total salary, without any "
             "relief (Union Taxation Law, s.24(b)).\n"
             "Non-resident Citizen: citizens residing and working abroad pay the lesser of the progressive "
             "tax after reliefs and 2% of their total salary (Union Taxation Law, s.22(b)).")
    l10n_mm_spouse_relief = fields.Boolean(string="Spouse Relief",
        groups="hr_payroll.group_hr_payroll_user", tracking=1,
        help="The employee lives with or maintains one spouse without assessable income "
             "(Union Taxation Law, s.21(b); Income Tax Rules, r.3(a)).")
    l10n_mm_children = fields.Integer(string="Children Reliefs",
        groups="hr_payroll.group_hr_payroll_user", tracking=1,
        help="Unmarried children without assessable income, under 18 or in full-time education. When both "
             "spouses have assessable income, only one of them claims the children (Income Tax Rules, r.3).")
    l10n_mm_parents = fields.Integer(string="Parents Reliefs",
        groups="hr_payroll.group_hr_payroll_user", tracking=1,
        help="Parents or parents-in-law without assessable income, living with or supported by the employee "
             "(Union Taxation Law, s.21(a)).")
    l10n_mm_ssb_exempt = fields.Boolean(string="Not Covered by Social Security",
        groups="hr_payroll.group_hr_payroll_user", tracking=1,
        help="Workers outside the Social Security Law: occasional daily, part-time or piece-rate workers, "
             "dependent family members of the employer, workers who completed the superannuation age "
             "(Social Security Law, s.12(b)).")
    l10n_mm_ssb_over_60 = fields.Boolean(string="Over 60 at First SSB Registration",
        compute="_compute_l10n_mm_ssb_over_60", store=True, readonly=False, copy=True,
        groups="hr_payroll.group_hr_payroll_user", tracking=1,
        help="Insured persons first registered after the age of 60 contribute 2.5% to the Health and Social "
             "Care insurance, as does their employer (Social Security Rules, r.55(a)(ii)). Set from the birthday "
             "when the employee is older than 60 at the start of the first contract: uncheck it if the employee "
             "was already registered with the Social Security Board before 60.")
    l10n_mm_ssb_number = fields.Char(string="MM: Social Security Number", groups="hr.group_hr_user", tracking=1,
        help="Lifelong number of the Social Security card, kept when the employee changes employer.")
    l10n_mm_tin = fields.Char(string="Taxpayer Identification Number", groups="hr.group_hr_user", tracking=1,
        help="TIN of the employee, if any: employees with salary income only do not need to register.")

    @api.depends('employee_id.birthday')
    def _compute_l10n_mm_ssb_over_60(self):
        # The registration with the Social Security Board is lifelong: a new version or a renewed contract keeps
        # the flag of the previous version, so that a manual correction is kept and an employee hired before 60
        # keeps the standard rate. The first version takes the default from the birthday. Not recomputed when the
        # contract dates change, which would drop a manual correction.
        for version in self:
            previous_versions = version.employee_id.version_ids.filtered(
                lambda v: v.date_version and version.date_version and v.date_version < version.date_version)
            if previous_versions:
                version.l10n_mm_ssb_over_60 = previous_versions.sorted('date_version')[-1].l10n_mm_ssb_over_60
            else:
                version.l10n_mm_ssb_over_60 = version.employee_id._l10n_mm_is_over_60(version.contract_date_start)

    @api.constrains('l10n_mm_children', 'l10n_mm_parents')
    def _check_l10n_mm_reliefs(self):
        for version in self:
            if version.l10n_mm_children < 0 or version.l10n_mm_parents < 0:
                raise ValidationError(self.env._("The number of children and parents reliefs cannot be negative."))

    @api.model
    def _get_whitelist_fields_from_template(self):
        whitelisted_fields = super()._get_whitelist_fields_from_template() or []
        if self.env.company.country_id.code == 'MM':
            whitelisted_fields += [
                'l10n_mm_tax_residency',
                'l10n_mm_ssb_exempt',
            ]
        return whitelisted_fields
