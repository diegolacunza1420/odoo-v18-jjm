from odoo import models


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _get_followup_attachment(self):
        return self.invoice_pdf_report_id or self.message_main_attachment_id
