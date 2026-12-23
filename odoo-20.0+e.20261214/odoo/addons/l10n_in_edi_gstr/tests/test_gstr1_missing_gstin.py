# Part of Odoo. See LICENSE file for full copyright and licensing details.

from unittest.mock import patch

from odoo.tests import Form, tagged
from odoo.addons.l10n_in_reports.tests.common import L10nInTestAccountReportsCommon


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestGstr1MissingGstin(L10nInTestAccountReportsCommon):

    def test_gstr1_missing_gstin_skips_einvoiced_moves(self):
        """E-invoices excluded from the GSTR-1 export must not be reported as missing GSTIN."""
        self.default_company.l10n_in_edi_feature = True
        self.partner_b.l10n_in_gst_treatment = 'regular'
        invoice = self._init_inv(partner=self.partner_b, taxes=self.comp_igst_18)
        self.assertEqual(invoice.l10n_in_edi_status, 'to_send')
        response_data = {'Irn': '58B1616C8A98D62163A6214A5C8234017E8A91B5C705F0C39C717B4B3846690B', 'AckNo': 'ACK-001'}
        with patch.object(self.env.registry['account.move'], '_l10n_in_edi_connect_to_server', return_value={'data': response_data}):
            invoice._l10n_in_edi_send_invoice()
        self.assertEqual(invoice.l10n_in_edi_status, 'sent')

        with Form(self.partner_b) as partner_form:
            partner_form.l10n_in_gst_treatment = 'unregistered'
            partner_form.vat = False

        return_type = self.env.ref('l10n_in_reports.in_gstr1_return_type')
        date_from, date_to = return_type._get_period_boundaries(self.default_company, self.test_date)
        gstr1_report = self.env['account.return'].create({
            'name': 'IN Tax Return',
            'type_id': return_type.id,
            'company_id': self.default_company.id,
            'date_from': date_from,
            'date_to': date_to,
        })
        gstr1_report.refresh_checks()
        check = gstr1_report.check_ids.filtered(lambda c: c.code == 'missing_gstin')
        self.assertEqual(check.result, 'reviewed')

        gstr1_report.l10n_in_gstr1_include_einvoice = True
        gstr1_report.refresh_checks()
        self.assertEqual(check.result, 'anomaly')
        self.assertEqual(self.env['account.move'].search(check.action_review()['domain']), invoice)
