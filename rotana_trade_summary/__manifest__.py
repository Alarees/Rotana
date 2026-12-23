{
    'name': 'Rotana Purchase & Sales Summary',
    'version': '19.0.1.0.0',
    'category': 'Inventory/Reporting',
    'summary': 'Dashboard app: per item purchased / received / billed, sold / delivered / invoiced and remaining',
    'depends': ['sale_management', 'purchase', 'stock', 'rotana_reports_dashboard'],
    'data': [
        'views/res_config_settings_views.xml',
        'views/menus.xml',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
