{
    'name': 'Rotana Center Reconciliation Dashboard',
    'version': '19.0.1.0.0',
    'category': 'Productivity/Dashboards',
    'summary': 'Production center sales vs distribution center purchases, by product',
    'depends': ['sale_management', 'purchase', 'account', 'rotana_reports_dashboard'],
    'data': [
        'security/security.xml',
        'views/res_company_views.xml',
        'views/menus.xml',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': True,
}
