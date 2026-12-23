# Part of Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'AI Agents Usage',
    'category': 'Hidden',
    'summary': 'Show the cost of the AI sessions in the agent panel',
    'depends': ['ai_agentic', 'ai_usage'],
    'data': [
        'views/ai_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'ai_agentic_usage/static/src/**/*',
        ],
    },
    'auto_install': True,
    'author': 'Odoo S.A.',
    'license': 'OEEL-1',
}
