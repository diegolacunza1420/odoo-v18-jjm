# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': 'Spanish Intrastat Declaration',
    'category': 'Accounting/Localizations/Reporting',
    'description': """
Adds the Spanish regions for intrastat
    """,
    'depends': ['l10n_es', 'account_intrastat'],
    'data': [
        'data/account.intrastat.code.csv',
    ],
    'auto_install': True,
    'license': 'OEEL-1',
}
