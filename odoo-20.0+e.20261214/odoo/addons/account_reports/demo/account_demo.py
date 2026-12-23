import logging

from dateutil.relativedelta import relativedelta

from odoo import Command, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.account.models.chart_template import template

_logger = logging.getLogger(__name__)


class AccountChartTemplate(models.AbstractModel):
    _inherit = "account.chart.template"

    @template(model='account.move', demo=True)
    def _get_demo_data_account_reports_move(self, template_code):
        # Entries in the previous year, so that the balances of a working file are not empty
        last_year = (fields.Date.today() - relativedelta(years=1)).strftime('%Y-%m-%d')
        return {
            self.company_xmlid('account_reports_demo_invoice_last_year'): {
                'move_type': 'out_invoice',
                'partner_id': 'base.res_partner_12',
                'invoice_user_id': 'base.user_admin',
                'invoice_date': last_year,
                'delivery_date': last_year,
                'invoice_line_ids': [
                    Command.create({'name': self.env._("Consulting services"), 'quantity': 1, 'price_unit': 150.0}),
                ],
            },
            self.company_xmlid('account_reports_demo_bill_last_year'): {
                'move_type': 'in_invoice',
                'partner_id': 'base.res_partner_4',
                'invoice_user_id': False,
                'invoice_date': last_year,
                'delivery_date': last_year,
                'invoice_line_ids': [
                    Command.create({'name': self.env._("Office supplies"), 'quantity': 1, 'price_unit': 100.0}),
                ],
            },
        }

    @template(model='account.bank.statement.line', demo=True)
    def _get_demo_data_account_reports_transaction(self, template_code):
        return {
            self.company_xmlid('account_reports_demo_bank_statement_line_last_year'): {
                'journal_id': 'bank',
                'payment_ref': self.env._("Customer deposit"),
                'amount': 89.0,
                'date': (fields.Date.today() - relativedelta(years=1)).strftime('%Y-%m-%d'),
            },
        }

    def _post_load_demo_data(self, template_code):
        res = super()._post_load_demo_data(template_code)
        for xmlid in ('account_reports_demo_invoice_last_year', 'account_reports_demo_bill_last_year'):
            move = self.ref(xmlid, raise_if_not_found=False)
            if not move:
                continue
            try:
                move.action_post()
            except (UserError, ValidationError):
                _logger.exception('Error while posting demo data')
        return res
