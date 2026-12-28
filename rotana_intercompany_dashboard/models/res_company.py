from odoo import api, fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    rotana_ic_role = fields.Selection(
        [('production', 'Production Center'), ('distribution', 'Distribution Center')],
        string="Reconciliation Role")
    show_intercompany_dashboard = fields.Boolean(
        compute='_compute_show_intercompany_dashboard', store=True)

    @api.depends('rotana_ic_role')
    def _compute_show_intercompany_dashboard(self):
        for company in self:
            company.show_intercompany_dashboard = bool(company.rotana_ic_role)
