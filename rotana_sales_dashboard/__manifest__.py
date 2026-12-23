{
    'name': 'Rotana Sales Dashboard',
    'version': '19.0.1.0.0',
    'category': 'Sales/Sales',
    'summary': 'Sales reports dashboard (invoices, sales by item, sales by customer) shown when opening the Sales app',
    'depends': ['sale_management', 'rotana_reports_dashboard'],
    'data': [
        'views/res_config_settings_views.xml',
        'views/menus.xml',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
