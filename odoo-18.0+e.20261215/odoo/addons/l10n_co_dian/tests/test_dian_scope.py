from odoo.tests import tagged
from .common import TestCoDianCommon


@tagged('post_install_l10n', 'post_install', '-at_install')
class TestDianScope(TestCoDianCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.foreign_company = cls.env["res.company"].create({
            "name": "Foreign Company (not CO)",
            'country_id': cls.env.ref('base.be').id
        })

    def test_scope_co(self):
        local_certificate = self.env["certificate.certificate"].create({"company_id": self.company.id})
        self.env["certificate.certificate"].create({"company_id": self.foreign_company.id})

        self.assertEqual(self.company.l10n_co_dian_certificate_ids.ids, [local_certificate.id, self.certificate_demo.id])
        self.assertEqual(self.foreign_company.l10n_co_dian_certificate_ids.ids, [])

    def test_co_settings_save(self):
        # Verifies that saving an empty l10n_co_dian_certificate_ids won't delete certificates in a foreign compeny.
        settings = self.env["res.config.settings"].create({"company_id": self.foreign_company.id})
        certificate = self.env["certificate.certificate"].create({"company_id": self.foreign_company.id})
        settings.write({"l10n_co_dian_certificate_ids": False})
        self.assertTrue(certificate.exists())
