{
    'name': 'Rotana Reports Dashboard (Engine)',
    'version': '19.0.1.0.0',
    'category': 'Hidden',
    'summary': 'Shared engine for department report dashboards: grouped reports, selectable columns, PDF / Excel export',
    'depends': ['web'],
    'data': [
        'security/ir.model.access.csv',
        'security/security.xml',
        'report/report_paperformat.xml',
        'report/report_templates.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'rotana_reports_dashboard/static/src/dashboard/*',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
