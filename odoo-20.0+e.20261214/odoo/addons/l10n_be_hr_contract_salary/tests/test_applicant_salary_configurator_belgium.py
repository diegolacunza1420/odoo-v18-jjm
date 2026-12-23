from freezegun import freeze_time

from odoo.tests import tagged

from odoo.addons.hr_contract_salary.tests.test_applicant_salary_configurator import (
    TestSalaryConfiguratorForApplicant,
)
from odoo.addons.hr_contract_salary.utils.hr_version import hr_version_context
from odoo.addons.l10n_be_hr_contract_salary.tests.test_employee_salary_configurator_belgium import (
    get_configurator_benefits,
)
from odoo.addons.l10n_be_hr_payroll.tests.common import TestBelgiumCommon


@tagged('-at_install', 'post_install', 'post_install_l10n', 'salary')
class TestSalaryConfiguratorForApplicantBelgium(TestSalaryConfiguratorForApplicant, TestBelgiumCommon):
    @classmethod
    @freeze_time('2022-01-01 09:00:00')
    def setUpClass(cls):
        super().setUpClass()
        cls.senior_dev_contract.structure_type_id = cls.env.ref('hr.structure_type_employee_cp200').id
        cls.company_id.current_payroll_config_id.l10n_be_employer_category_id = cls.env.ref('l10n_be_hr_payroll.l10n_be_employer_category_00010')

    def test_applicant_salary_configurator_flow(self):
        with freeze_time("2022-01-01 12:00:00"):
            self.start_tour("/odoo", 'hr_contract_salary_applicant_flow_tour_belgium', login='admin', timeout=350)
            employee = self.env['hr.employee'].search([('name', 'ilike', 'Mitchell Admin 3'), ('active', '=', False)])
            self.assertEqual(employee.bank_account_ids.holder_name, "Mohamed Dallash", "Account Holder name should have the same value as the one on the salary configurator")

    def test_applicant_salary_configurator_new_car_without_temporary_car(self):
        """ The car ordered by an applicant without temporary car only impacts the salary once received. """
        self.env.ref('l10n_be_hr_payroll.l10n_be_transport_temporary_car').active = False
        brand = self.env['fleet.vehicle.model.brand'].create({'name': 'Brand'})
        new_model = self.env['fleet.vehicle.model'].with_company(self.company_id).create({
            'name': 'New Model',
            'brand_id': brand.id,
            'vehicle_type': 'car',
            'can_be_requested': True,
            'default_recurring_cost_amount_depreciated': 450.0,
        })
        applicant = self.env['hr.applicant'].create({
            'partner_name': 'Test app',
            'job_id': self.senior_dev_job.id,
        })
        applicant.action_generate_offer()
        offer = self.env['hr.contract.salary.offer'].search([('applicant_id', '=', applicant.id)])
        offer.new_car_options = 'all_options'
        with hr_version_context(offer) as simulated_offer:
            version_vals = simulated_offer._get_version()._get_values_dict()

        def update_salary(**version_values):
            benefits = get_configurator_benefits(self.env, version_vals, offer, **version_values)
            response = self.url_open('/salary_package/update_salary', json={'params': {
                'offer_id': offer.id,
                'benefits': benefits,
                'token': offer.access_token,
            }})
            return response.json()['result']

        def get_net(result):
            return next(lines['NET'][1] for lines in result['resume_lines_mapped'].values() if 'NET' in lines)

        without_car = update_salary()
        new_car = update_salary(
            fold_company_car_total_depreciated_cost=True,
            select_company_car_total_depreciated_cost=f'new-{new_model.id}',
        )
        self.assertEqual(new_car['new_gross'], without_car['new_gross'])
        self.assertEqual(get_net(new_car), get_net(without_car))
        self.assertLess(
            new_car['wishlist_simulation']['new_gross'], new_car['new_gross'],
            "The new car impacts the salary in the simulation of its reception",
        )
