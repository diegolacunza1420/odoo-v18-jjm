# Part of Odoo. See LICENSE file for full copyright and licensing details.

from collections import defaultdict

from odoo import models


class AccountChartTemplate(models.AbstractModel):
    _inherit = "account.chart.template"

    def _configure_payroll_account_mm(self, companies):
        # The Myanmar chart of accounts has no dedicated payroll accounts: the closest ones are used
        staff_costs = 'l10n_mm_account_6005'            # 6005 Administrative Expenses
        employees_payable = 'l10n_mm_account_2120'      # 2120 Due to Officers and Employees
        withholding_tax = 'l10n_mm_account_2025'        # 2025 Withholding Tax Payable
        payroll_liabilities = 'l10n_mm_account_2230'    # 2230 Other Current Liabilities
        employee_advances = 'l10n_mm_account_1470'      # 1470 Advances to Officers and Employees Receivables

        rules_mapping = defaultdict(dict)

        def rule(xml_id):
            return self.env.ref(f'l10n_mm_hr_payroll.{xml_id}')

        # ================================================ #
        #          Myanmar: Regular Pay Structure          #
        # ================================================ #

        # Remuneration paid to the employee: wage, allowances, bonuses and termination payments
        for xml_id in (
            'l10n_mm_rule_basic',
            'l10n_mm_rule_other_monthly_allowance',
            'l10n_mm_rule_minimum_wage_allowance',
            'l10n_mm_rule_housing_allowance',
            'l10n_mm_rule_meal_allowance',
            'l10n_mm_rule_transport_allowance',
            'l10n_mm_rule_other_taxable_allowance',
            'l10n_mm_rule_other_exempt_allowance',
            'l10n_mm_rule_reimbursement',
            'l10n_mm_rule_minimum_wage_top_up',
            'l10n_mm_rule_performance_bonus',
            'l10n_mm_rule_annual_bonus',
            'l10n_mm_rule_festival_bonus',
            'l10n_mm_rule_other_bonus',
            'l10n_mm_rule_unused_leave_payout',
            'l10n_mm_rule_severance',
            'l10n_mm_rule_notice_pay',
            'l10n_mm_rule_other_termination_payment',
        ):
            rules_mapping[rule(xml_id)]['debit'] = staff_costs

        # Social security and Skills Development Fund borne by the employer: staff costs vs liabilities
        for xml_id in (
            'l10n_mm_rule_ssb_employer',
            'l10n_mm_rule_skills_development_fund',
        ):
            rules_mapping[rule(xml_id)]['debit'] = staff_costs
            rules_mapping[rule(xml_id)]['credit'] = payroll_liabilities

        # Amounts withheld from the employee (negative lines): credited to the liabilities
        for xml_id, liability in (
            ('l10n_mm_rule_ssb_employee', payroll_liabilities),
            ('l10n_mm_rule_paye', withholding_tax),
            ('l10n_mm_rule_advance_recovery', employee_advances),
            ('l10n_mm_rule_fine', payroll_liabilities),
            ('l10n_mm_rule_attachment_of_salary', payroll_liabilities),
            ('l10n_mm_rule_deduction', payroll_liabilities),
        ):
            rules_mapping[rule(xml_id)]['debit'] = liability

        # Net salary payable to the employee
        rules_mapping[rule('l10n_mm_rule_net')]['credit'] = employees_payable

        self._configure_payroll_account(
            companies,
            "MM",
            account_refs=[staff_costs, employees_payable, withholding_tax, payroll_liabilities, employee_advances],
            rules_mapping=rules_mapping,
            default_account=staff_costs,
        )
