from odoo import models


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _rotana_apply_date(self, date):
        self.sudo().write({'date': date})
        self.sudo().move_line_ids.write({'date': date})

    def _set_value(self, correction_quantity=None):
        # Incoming moves are valued after being marked done: move them to the
        # backdate first, so the exchange rate of that day is used.
        date = self.env.context.get('rotana_backdate')
        if date:
            ids = self.env.context.get('rotana_move_ids', [])
            self.filtered(lambda m: m.id in ids and m.state == 'done')._rotana_apply_date(date)
        return super()._set_value(correction_quantity=correction_quantity)

    def _action_done(self, cancel_backorder=False):
        date = self.env.context.get('rotana_backdate')
        if not date:
            return super()._action_done(cancel_backorder=cancel_backorder)
        moves = super(StockMove, self.with_context(rotana_move_ids=self.ids))._action_done(
            cancel_backorder=cancel_backorder)
        done = moves.filtered(lambda m: m.state == 'done')
        done._rotana_apply_date(date)
        # Replay the average / FIFO cost now that the move order changed
        for company, company_moves in done.grouped('company_id').items():
            company_moves.product_id.filtered('is_storable').with_company(company)._update_standard_price()
        return moves
