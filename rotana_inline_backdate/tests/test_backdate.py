from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestInlineBackdate(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product = cls.env['product.product'].create({'name': 'Backdate item', 'is_storable': True})
        cls.partner = cls.env['res.partner'].create({'name': 'Vendor'})
        cls.past = fields.Datetime.now().replace(microsecond=0) - timedelta(days=10)

    def _purchase(self):
        return self.env['purchase.order'].create({
            'partner_id': self.partner.id,
            'rotana_backdate': self.past,
            'order_line': [Command.create({
                'product_id': self.product.id, 'product_qty': 5, 'price_unit': 10})],
        })

    def test_purchase_to_receipt(self):
        order = self._purchase()
        order.button_confirm()
        if order.state == 'to approve':
            order.button_approve()
        picking = order.picking_ids
        self.assertEqual(order.date_approve, self.past)
        self.assertEqual(picking.rotana_backdate, self.past)
        picking.move_ids.quantity = 5
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(picking.date_done, self.past)
        self.assertEqual(picking.move_ids.date, self.past)
        self.assertEqual(picking.move_ids.move_line_ids.date, self.past)

    def test_future_date_rejected(self):
        with self.assertRaises(ValidationError):
            self._purchase().rotana_backdate = fields.Datetime.now() + timedelta(days=1)
