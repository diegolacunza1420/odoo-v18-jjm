# Part of Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Myanmar - Payroll',
    'countries': ['mm'],
    'category': 'Human Resources/Payroll',
    'description': """
Myanmar Payroll Rules
=====================
- Social Security Board contributions: employee contribution (Health and Social Care insurance) and employer
  contribution (Health and Social Care and Employment Injury insurance), higher rates for the insured persons
  first registered after 60, minimum wage floor and monthly wage ceiling
- Personal income tax on salary (PAYE): annual estimate over the income year (1 April - 31 March),
  MMK 4.8 million exemption threshold, basic, spouse, children and parents reliefs, progressive
  schedule of the Union Taxation Law, non-resident foreigners and non-resident citizens
- Minimum wage top-up and additional daily allowance (National Committee Notification 1/2025), archived by default
- Skills Development Fund (employer, optional)
- Working schedules of 40 and 48 hours a week
    """,
    'depends': ['hr_payroll'],
    'auto_install': ['hr_payroll'],
    'data': [
        'data/resource_calendar_data.xml',
        'data/hr_rule_parameter_data.xml',
        'data/hr_salary_rule_category_data.xml',
        'data/hr_payroll_structure_type_data.xml',
        'data/hr_work_entry_type_data.xml',
        'data/hr_payroll_structure_data.xml',
        'data/hr_salary_rule_data.xml',
        'views/hr_employee_views.xml',
        'views/hr_contract_template_views.xml',
        'views/payroll_config_settings_views.xml',
        'views/report_payslip_templates.xml',
    ],
    'demo': [
        'data/l10n_mm_hr_payroll_demo.xml',
    ],
    'author': 'Odoo S.A.',
    'license': 'OEEL-1',
    'post_init_hook': '_l10n_mm_hr_payroll_post_install',
}
