from odoo import fields, models


class RotanaBackdateLog(models.Model):
    _name = 'rotana.backdate.log'
    _description = 'Backdate Log'
    _order = 'id desc'

    name = fields.Char(string='Document', readonly=True)
    res_model = fields.Char(string='Model', readonly=True)
    res_id = fields.Many2oneReference(string='Record ID', model_field='res_model', readonly=True)
    company_id = fields.Many2one('res.company', string='Company', readonly=True)
    user_id = fields.Many2one('res.users', string='Applied by', readonly=True)
    backdate = fields.Datetime(string='Backdate', readonly=True)
