from odoo.addons.hr_payroll.tests.common_payment_report import TestPaymentReportBase
from odoo.tests.common import tagged


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestPaymentReportAE(TestPaymentReportBase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.write({
            'country_id': cls.env.ref('base.ae').id,
        })

    def test_payslip_payment_report_default(self):
        action = self.payslip.with_company(self.company).action_payslip_payment_report()
        self.assertEqual(
            action['context']['default_export_format'],
            'l10n_ae_wps',
        )

    def test_payrun_payment_report_default(self):
        action = self.payrun.with_company(self.company).action_payment_report()
        self.assertEqual(
            action['context']['default_export_format'],
            'l10n_ae_wps',
        )

    def test_wps_data_account_number_without_spaces(self):
        self.employee.bank_account_id = self.env['res.partner.bank'].create({
            'acc_number': 'AE07 0331 2345 6789 0123 456',
            'partner_id': self.employee.work_contact_id.id,
        })
        wps_rows = self.payslip._l10n_ae_get_wps_data()
        self.assertEqual(wps_rows[0][3], 'AE070331234567890123456')
