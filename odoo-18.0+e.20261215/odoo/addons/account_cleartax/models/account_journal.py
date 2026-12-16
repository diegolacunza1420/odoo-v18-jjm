from odoo import api, fields, models
from odoo.exceptions import RedirectWarning


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    cleartax_setting_account_cleartax = fields.Boolean(related='company_id.setting_account_cleartax')
    cleartax_is_purchase_journal = fields.Boolean(compute='_compute_cleartax_is_purchase_journal')

    @api.depends('company_id.cleartax_purchase_journal_id')
    def _compute_cleartax_is_purchase_journal(self):
        for journal in self:
            journal.cleartax_is_purchase_journal = journal == journal.company_id.cleartax_purchase_journal_id

    def cleartax_get_documents_status(self):
        """ Fetch the status of the documents of these journals not settled yet, from the journal dashboard. """
        self._cleartax_check_client_secret()
        AccountMove = self.env['account.move']
        AccountMove.search([
            ('journal_id', 'in', self.filtered('company_id.setting_account_cleartax').ids),
            *AccountMove._cleartax_get_in_flight_domain(),
        ])._cleartax_refresh_documents_status()

    def cleartax_get_new_documents(self):
        """ Import the documents received through ClearTax, from the journal dashboard. """
        self._cleartax_check_client_secret()
        cleartax_companies = self.company_id.filtered('setting_account_cleartax')
        for company in cleartax_companies:
            self.env['account.move'].with_company(company)._cleartax_get_documents()
        if cleartax_companies and self.env['res.company']._get_cleartax_edi_mode() == 'demo':
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': self.env._("Nothing is received from ClearTax in demo mode."),
                },
            }

    def _cleartax_check_client_secret(self):
        """ Send the user to the settings when ClearTax is not connected. Demo mode needs no secret. """
        # The secret is only readable by the administrators.
        if self.company_id.sudo().filtered(
            lambda c: c.setting_account_cleartax and not c.cleartax_client_secret and c._get_cleartax_edi_mode() != 'demo'
        ):
            raise RedirectWarning(
                self.env._("Please configure your ClearTax client secret"),
                self.env.ref('account.action_account_config').id,
                self.env._("Go to the Accounting Settings"),
            )
