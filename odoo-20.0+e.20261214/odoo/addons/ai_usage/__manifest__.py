# Part of Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'AI Usage',
    'category': 'Hidden',
    'summary': 'Track the cost of the AI features',
    'depends': ['ai'],
    'data': [
        'security/ir.access.csv',
        'views/ai_usage_views.xml',
        'views/iap_account_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'ai_usage/static/src/**/*',
        ],
    },
    'auto_install': True,
    'author': 'Odoo S.A.',
    'license': 'OEEL-1',
}
