{
    'name': 'Rotana Inventory Dashboard',
    'version': '19.0.1.0.0',
    'category': 'Inventory/Inventory',
    'summary': 'Item quantities per warehouse (opening, in, out, balance) shown when opening the Inventory app',
    'depends': ['stock', 'rotana_reports_dashboard'],
    'data': [
        'views/res_config_settings_views.xml',
        'views/menus.xml',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
