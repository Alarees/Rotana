{
    'name': 'Rotana Purchase Dashboard',
    'version': '19.0.1.0.0',
    'category': 'Inventory/Purchase',
    'summary': 'Purchase reports dashboard (orders, purchases by item, purchases by supplier) shown when opening the Purchase app',
    'depends': ['purchase', 'rotana_reports_dashboard'],
    'data': [
        'views/res_config_settings_views.xml',
        'views/menus.xml',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
