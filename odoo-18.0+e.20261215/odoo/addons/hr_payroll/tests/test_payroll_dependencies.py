# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.tests.common import TransactionCase


class TestPayrollDependencies(TransactionCase):

    def test_l10n_xx_hr_payroll_no_account(self):
        """ The payroll localizations don't depend on accounting, their _account bridges do """
        for module in self.env['ir.module.module'].search([('name', '=like', 'l10n____hr_payroll')]):
            dependencies = module.upstream_dependencies(exclude_states=('uninstallable')).mapped('name')
            self.assertTrue('hr_payroll' in dependencies, f"The payroll localization {module.name} should depend on payroll")
            self.assertFalse('account' in dependencies, f"The payroll localization {module.name} shouldn't depend on accounting")

        for module in self.env['ir.module.module'].search([('name', '=like', 'l10n____hr_payroll_account')]):
            dependencies = module.upstream_dependencies(exclude_states=('uninstallable')).mapped('name')
            self.assertTrue(module.name[:18] in dependencies, f"The payroll localization {module.name} should depend on {module.name[:18]}")
            self.assertTrue('account' in dependencies, f"The payroll localization {module.name} should depend on accounting")

    def test_l10n_xx_hr_countries(self):
        """ The HR localizations belong to one country: the one of their manifest or, without it,
        the one of their dependencies """
        def get_countries(module):
            return module.country_ids or self.env['res.country'].union(
                *(get_countries(dependency) for dependency in module.dependencies_id.depend_id))

        for module in self.env['ir.module.module'].search([('name', '=like', '%l10n____hr%')]):
            self.assertEqual(
                len(get_countries(module)), 1,
                f"The localization {module.name} should belong to one country: add it to the 'countries' of its "
                "manifest, unless one of its dependencies already has it. A module for several countries is "
                "standard and has no l10n_ prefix")
