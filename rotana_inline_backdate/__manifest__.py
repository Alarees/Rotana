{
    'name': 'Rotana Inline Backdate',
    'version': '19.0.1.1.0',
    'summary': 'Back-date sales, purchases, transfers, inventory adjustments, scrap and manufacturing',
    'category': 'Inventory/Inventory',
    'author': 'Rotana',
    'license': 'LGPL-3',
    'depends': ['sale_stock', 'purchase_stock', 'stock_account', 'mrp_account'],
    'excludes': ['done_stock_picking_back_date', 'universal_backdate_control'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/views.xml',
    ],
    'installable': True,
}
