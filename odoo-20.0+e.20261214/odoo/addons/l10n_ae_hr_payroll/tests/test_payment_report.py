from odoo import fields
from odoo.addons.hr_payroll.tests.common_payment_report import TestPaymentReportBase
from odoo.exceptions import ValidationError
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

    def test_wps_alphanumeric_employer_code(self):
        self.company.l10n_ae_employer_code = 'AB12345'
        wizard = self.env['hr.payroll.payment.report.wizard'].create({
            'payslip_ids': self.payslip.ids,
            'payslip_run_id': self.payrun.id,
        })
        self.assertEqual(wizard._l10n_ae_get_wps_footer(fields.Datetime.now())[0][1], '000000AB12345')
        with self.assertRaises(ValidationError):
            self.company.l10n_ae_employer_code = 'AB-12345'
