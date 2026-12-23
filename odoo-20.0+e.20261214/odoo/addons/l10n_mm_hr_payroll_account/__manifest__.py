# Part of Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Myanmar - Payroll with Accounting',
    'category': 'Human Resources',
    'description': """
Accounting Data for Myanmar Payroll Rules
=========================================
Salary journal and default accounts of the Myanmar chart of accounts: staff costs (6005),
amounts due to the employees (2120), income tax withheld at source (2025), social security
contributions and other payroll liabilities (2230) and advances to employees (1470).
    """,
    'depends': ['hr_payroll_account', 'l10n_mm', 'l10n_mm_hr_payroll'],
    'data': [
        'data/account_chart_template_data.xml',
        'data/hr_salary_rule_data.xml',
    ],
    'demo': [
        'data/l10n_mm_hr_payroll_account_demo.xml',
    ],
    'author': 'Odoo S.A.',
    'license': 'OEEL-1',
    'auto_install': ['l10n_mm_hr_payroll', 'hr_payroll_account'],
}
