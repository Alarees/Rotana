from collections import defaultdict
from datetime import datetime, time

from odoo import models


class StockQuant(models.Model):
    _name = 'stock.quant'
    _inherit = ['stock.quant', 'rotana.backdate.tools']

    def _apply_inventory(self, date=None):
        # The standard "Accounting Date" of the adjustment is the backdate
        normal = self.browse()
        dated = defaultdict(list)
        for quant in self:
            day = quant.accounting_date
            effective = day and quant._rotana_effective(datetime.combine(day, time(12)))
            if effective:
                dated[effective].append(quant.id)
            else:
                normal |= quant
        if normal:
            super(StockQuant, normal)._apply_inventory(date)
        for effective, ids in dated.items():
            quants = self.browse(ids)
            quants._rotana_check_period(effective)
            quants._rotana_log(effective)
            super(StockQuant, quants.with_context(rotana_backdate=effective))._apply_inventory(date)
