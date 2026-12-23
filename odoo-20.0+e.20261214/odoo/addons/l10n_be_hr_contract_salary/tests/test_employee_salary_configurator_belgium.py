# Part of Odoo. See LICENSE file for full copyright and licensing details.

from freezegun import freeze_time

from odoo import fields
from odoo.tests import tagged

from odoo.addons.hr_contract_salary.tests.test_employee_salary_configurator import (
    TestEmployeeSalaryConfigurator,
)
from odoo.addons.http_routing.tests.common import MockRequest
from odoo.addons.l10n_be_hr_contract_salary.controllers.main import HrContractSalary
from odoo.addons.l10n_be_hr_payroll.tests.common import TestBelgiumCommon


def get_configurator_benefits(env, version_vals, offer, **version_values):
    """ The benefits sent by the salary configurator: the current values, updated with ``version_values``. """
    version_benefits = {
        'wage': version_vals['wage'],
        'final_yearly_costs': version_vals['final_yearly_costs'],
    }
    with MockRequest(env):
        benefits = HrContractSalary()._get_benefits(version_vals, offer)
    for benefit in benefits:
        value = version_vals.get(benefit.field)
        version_benefits.update({
            benefit.field: value,
            f'fold_{benefit.field}': bool(value),
            f'{benefit.field}_manual': version_vals.get(benefit.manual_field) or value,
            f'{benefit.field}_text': value,
            f'select_{benefit.field}': False,
        })
    version_benefits.update(version_values)
    return {
        'version': version_benefits,
        'version_personal': {},
        'employee': {'employee_job_id': None, 'department_id': None, 'job_title': 'Developer'},
        'address': {},
        'bank_account': {},
    }


@tagged('-at_install', 'post_install', 'post_install_l10n', 'salary')
class TestEmployeeSalaryConfiguratorBelgium(TestEmployeeSalaryConfigurator, TestBelgiumCommon):
    @classmethod
    @freeze_time('2022-01-01 09:00:00')
    def setUpClass(cls):
        super().setUpClass()

        cls.company_id.write({'country_id': cls.env.ref('base.be').id})
        cls.senior_dev_contract.structure_type_id = cls.env.ref('hr.structure_type_employee_cp200').id
        cls.employee_1.structure_type_id = cls.env.ref('hr.structure_type_employee_cp200').id
        cls.employee = cls.employee_1

        cls.company_id.current_payroll_config_id.l10n_be_employer_category_id = cls.env.ref('l10n_be_hr_payroll.l10n_be_employer_category_00010')

    def test_employee_salary_configurator_flow(self):
        with freeze_time("2022-01-01 12:00:00"):
            self.start_tour("/odoo", 'hr_contract_salary_employee_flow_tour_belgium', login='admin', timeout=350)
            self.assertEqual(self.employee.bank_account_ids.holder_name, "Mohamed Dallash", "Account Holder name should have the same value as the one on the salary configurator")

    def _create_keep_current_car_offer(self):
        brand = self.env['fleet.vehicle.model.brand'].create({'name': 'Brand'})
        category = self.env['fleet.vehicle.model.category'].create({'name': 'Keep Current Car Category'})
        current_model, _new_model = self.env['fleet.vehicle.model'].with_company(self.company_id).create([{
            'name': name,
            'brand_id': brand.id,
            'category_id': category.id,
            'vehicle_type': 'car',
            'can_be_requested': True,
            'default_recurring_cost_amount_depreciated': 450.0,
        } for name in ('Current Model', 'New Model')])
        current_car, _pool_car = self.env['fleet.vehicle'].create([{
            'model_id': current_model.id,
            'company_id': self.company_id.id,
            'driver_id': self.employee.work_contact_id.id,
        }, {
            'model_id': current_model.id,
            'company_id': self.company_id.id,
        }])
        self.employee.version_id.write({'car_id': current_car.id, 'transport_mode_car': True})
        return self.env['hr.contract.salary.offer'].create({
            'employee_id': self.employee.id,
            'employee_version_id': self.employee.version_id.id,
            'company_id': self.company_id.id,
            'new_car_options': 'all_options',
        })

    def test_employee_salary_configurator_keep_current_car(self):
        """ An employee ordering a new car keeps their current car until the new one arrives. """
        self.env.ref('l10n_be_hr_payroll.l10n_be_transport_temporary_car').active = True
        offer = self._create_keep_current_car_offer()
        self.start_tour(f"/salary_package/simulation/offer/{offer.id}", 'hr_contract_salary_keep_current_car_tour', login='admin', timeout=100)

    def test_employee_salary_configurator_submit_new_car_keeps_current_car(self):
        """ Without temporary car, the employee ordering a new car signs a version keeping their current car. """
        self.env.ref('l10n_be_hr_payroll.l10n_be_transport_temporary_car').active = False
        offer = self._create_keep_current_car_offer()
        version = self.employee.version_id
        current_car = version.car_id
        new_model = self.env['fleet.vehicle.model'].search([('name', '=', 'New Model')])
        benefits = get_configurator_benefits(
            self.env, version._get_values_dict(), offer,
            fold_company_car_total_depreciated_cost=True,
            select_company_car_total_depreciated_cost=f'new-{new_model.id}',
        )
        self.authenticate('admin', 'admin')
        response = self.url_open('/salary_package/submit', json={'params': {'offer_id': offer.id, 'benefits': benefits}})
        new_version = self.env['hr.version'].browse(response.json()['result']['new_version_id'])
        self.assertTrue(new_version.has_new_car)
        self.assertEqual(new_version.new_car_model_id, new_model)
        self.assertEqual(new_version.car_id, current_car, "The current car is kept until the new one is received")
        self.assertEqual(new_version.wage, version.wage, "The wage is computed with the current car")

    def test_employee_salary_configurator_simulated_car_atn(self):
        """ The benefit in kind of the simulated net is the one of the car of the package, not the current car. """
        self.env.ref('l10n_be_hr_payroll.l10n_be_transport_temporary_car').active = False
        offer = self._create_keep_current_car_offer()
        version = self.employee.version_id
        current_car = version.car_id
        pool_car = self.env['fleet.vehicle'].search([('model_id', '=', current_car.model_id.id), ('id', '!=', current_car.id)])
        car_values = {'acquisition_date': fields.Date.today(), 'car_value': 50000.0, 'fuel_type': 'diesel', 'co2': 160.0}
        pool_car.write({**car_values, 'plan_to_change_vehicle': True})
        new_model = self.env['fleet.vehicle.model'].search([('name', '=', 'New Model')])
        new_model.write({'default_car_value': 80000.0, 'default_co2': 180.0, 'default_fuel_type': 'diesel'})
        # Same values as the car to order created by the simulation
        new_car = self.env['fleet.vehicle'].create({
            **car_values, 'model_id': new_model.id, 'company_id': self.company_id.id, 'car_value': 80000.0, 'co2': 180.0,
        })
        self.authenticate('admin', 'admin')

        def get_car_atn(result):
            return next(float(line[1]) for line in result['payslip_lines'] if line[2] == 'ATN.CAR')

        def update_salary(car):
            benefits = get_configurator_benefits(
                self.env, version._get_values_dict(), offer,
                fold_company_car_total_depreciated_cost=True,
                select_company_car_total_depreciated_cost=car,
            )
            response = self.url_open('/salary_package/update_salary', json={'params': {'offer_id': offer.id, 'benefits': benefits}})
            return response.json()['result']

        today = fields.Date.today()
        result = update_salary(f'old-{pool_car.id}')
        self.assertAlmostEqual(get_car_atn(result), pool_car._get_monthly_car_atn(today), places=2)
        result = update_salary(f'new-{new_model.id}')
        self.assertAlmostEqual(
            get_car_atn(result['wishlist_simulation']), new_car._get_monthly_car_atn(today), places=2,
            msg="The simulation of the reception of the new car has its benefit in kind",
        )

    def test_employee_salary_configurator_company_car_checked_while_loading(self):
        """ The company car checked while the configurator is still loading displays the cars once loaded. """
        self.assertFalse(self.employee.version_id.car_id)
        offer = self.env['hr.contract.salary.offer'].create({
            'employee_id': self.employee.id,
            'employee_version_id': self.employee.version_id.id,
            'company_id': self.company_id.id,
            'new_car_options': 'all_options',
        })
        code = """
            (async () => {
                const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
                const waitFor = async (condition, error) => {
                    for (let i = 0; i < 200; i++) {
                        if (condition()) {
                            return;
                        }
                        await sleep(50);
                    }
                    throw new Error(error);
                };
                await waitFor(() => document.body.id === "hr_contract_salary", "The configurator should be set up");
                const foldedContentEl = document
                    .querySelector("select[name='select_company_car_total_depreciated_cost']")
                    .closest(".folded_content");
                document.querySelector("input[name='fold_company_car_total_depreciated_cost']").click();
                if (!foldedContentEl.classList.contains("d-none")) {
                    throw new Error("The company car should be checked before the configurator is loaded");
                }
                await waitFor(
                    () => !foldedContentEl.classList.contains("d-none"),
                    "The company cars should be displayed once the configurator is loaded",
                );
                console.log("test successful");
            })().catch((error) => console.error(error.message));
        """
        self.browser_js(f"/salary_package/simulation/offer/{offer.id}", code, ready="", login='admin', timeout=100)
