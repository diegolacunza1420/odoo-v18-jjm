# Part of Odoo. See LICENSE file for full copyright and licensing details.
from odoo.addons.hr_payroll.tests.common import TestPayslipContractBase


class TestL10nAeHrPayrollCommon(TestPayslipContractBase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ae = cls.env.ref('base.ae')
        cls.ae_company = cls.env['res.company'].create({
            'name': 'AE Test Co',
            'city': 'Dubai',
            'country_id': cls.ae.id,
        })
        cls.env.user.write({
            'company_id': cls.ae_company.id,
            'company_ids': [(4, cls.ae_company.id)],
        })
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=cls.ae_company.ids))
        cls.uae_structure = cls.env.ref('l10n_ae_hr_payroll.uae_employee_payroll_structure')
        cls.uae_structure_type = cls.uae_structure.type_id

    @classmethod
    def _create_employee(cls, name, contract_date_start, date_version=None, wage=10000.0, contract_date_end=False, **kwargs):
        """Create a UAE employee (and its version) in the AE company."""
        vals = {
            'name': name,
            'company_id': cls.ae_company.id,
            'country_id': cls.ae.id,
            'contract_date_start': contract_date_start,
            'date_version': date_version or contract_date_start,
            'wage': wage,
            'structure_type_id': cls.uae_structure_type.id,
            **kwargs,
        }
        if contract_date_end:
            vals['contract_date_end'] = contract_date_end
        return cls.env['hr.employee'].create(vals)
