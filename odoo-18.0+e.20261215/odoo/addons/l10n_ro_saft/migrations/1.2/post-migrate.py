# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    for company in env['res.company'].search([('chart_template', '=', 'ro')]):
        tax = env.ref(f'account.{company.id}_tvati_extra', raise_if_not_found=False)
        if tax and tax.l10n_ro_saft_tax_code == '310304':
            tax.l10n_ro_saft_tax_code = '310313'
