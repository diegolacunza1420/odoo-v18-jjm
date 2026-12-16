{
    'name': 'ClearTax',
    'version': '1.0',
    'category': 'Accounting/Accounting',
    'summary': 'e-Invoicing integration with ClearTax',
    'depends': ['account', 'iap'],
    'data': [
        'data/cron.xml',
        'views/account_journal_dashboard_views.xml',
        'views/account_move_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'demo': [
        'demo/account_cleartax_demo.xml',
    ],
    'post_init_hook': '_account_cleartax_post_init',
    'license': 'OEEL-1',
}
