from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.iap_extract.tests.test_extract_mixin import TestExtractMixin


@tagged('post_install', '-at_install')
class TestAccountLoanExtract(AccountTestInvoicingCommon, TestExtractMixin):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.extract_loan_digitalization_mode = 'no_send'

    def _create_attachments(self, names_mimetypes):
        return self.env['ir.attachment'].create([{
            'name': name,
            'raw': b'My attachment',
            'mimetype': mimetype,
        } for name, mimetype in names_mimetypes])

    def test_upload_multiple_scans(self):
        """Several scans can be uploaded at once from the list view, creating one loan per file"""
        attachments = self._create_attachments([
            ('loan_1.pdf', 'application/pdf'),
            ('loan_2.png', 'image/png'),
        ])
        self.env.company.extract_loan_digitalization_mode = 'auto_send'
        with self._mock_iap_extract(extract_response=self.parse_success_response()):
            action = self.env['account.loan'].create_document_from_attachment(attachments.ids)

        loans = self.env['account.loan'].search(action['domain'])
        self.assertRecordValues(loans.sorted('name'), [
            {'name': 'loan_1.pdf', 'state': 'draft', 'line_ids': [], 'extract_state': 'waiting_extraction', 'extract_document_uuid': 'some_token'},
            {'name': 'loan_2.png', 'state': 'draft', 'line_ids': [], 'extract_state': 'waiting_extraction', 'extract_document_uuid': 'some_token'},
        ])
        self.assertRecordValues(attachments, [
            {'res_model': 'account.loan', 'res_id': loans.filtered(lambda l: l.name == 'loan_1.pdf').id},
            {'res_model': 'account.loan', 'res_id': loans.filtered(lambda l: l.name == 'loan_2.png').id},
        ])

    def test_upload_multiple_with_amortization_schedule(self):
        """Amortization schedules need the import wizard, so they can't be uploaded along with other files"""
        attachments = self._create_attachments([
            ('loan_1.pdf', 'application/pdf'),
            ('loan_2.csv', 'text/csv'),
        ])
        with self.assertRaisesRegex(UserError, "Amortization schedules must be uploaded alone."):
            self.env['account.loan'].create_document_from_attachment(attachments.ids)
