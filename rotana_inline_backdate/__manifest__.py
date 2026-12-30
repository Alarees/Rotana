{
    'name': 'Rotana Inline Backdate',
    'version': '19.0.1.0.0',
    'summary': 'Back-date sales, purchases and stock transfers from their own form, including stock valuation',
    'category': 'Inventory/Inventory',
    'author': 'Rotana',
    'license': 'LGPL-3',
    'depends': ['sale_stock', 'purchase_stock', 'stock_account'],
    'excludes': ['done_stock_picking_back_date', 'universal_backdate_control'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'views/views.xml',
    ],
    'installable': True,
}
