# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class PayrollConfigSettings(models.Model):
    _inherit = 'payroll.config.settings'

    l10n_mm_ssb_not_covered = fields.Boolean(
        string="Outside the Social Security Coverage",
        help="The establishment is not registered with the Social Security Board: fewer than 5 workers, "
             "a sector outside the Social Security Law or a township where the law does not apply yet. "
             "Once registered, an establishment stays covered even if its headcount decreases.")
    l10n_mm_increased_employment_injury_rate = fields.Boolean(
        string="Increased Employment Injury Rate",
        help="The Social Security Board raised the employment injury contribution of the establishment to "
             "1.5% because of its injury record (Social Security Rules, r.58).")
    l10n_mm_fewer_than_10_workers = fields.Boolean(
        string="Fewer than 10 Workers",
        help="Small and family-owned businesses with fewer than 10 workers do not pay the minimum wage additional "
             "daily allowance (National Committee Notification 1/2025). Only used by the minimum wage rules, "
             "archived by default.")
    l10n_mm_skills_development_fund = fields.Boolean(
        string="Skills Development Fund",
        help="Contribute to the Skills Development Fund (Employment and Skill Development Law, s.30). "
             "The contribution is borne by the employer only; it is not collected until the Agency "
             "activates it.")
