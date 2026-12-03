# -*- coding: utf-8 -*-
################################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#    Copyright (C) 2026-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author: Cybrosys Technologies (odoo@cybrosys.com)
#
#    This program is free software: you can modify
#    it under the terms of the GNU Affero General Public License (AGPL) as
#    published by the Free Software Foundation, either version 3 of the
#    License, or (at your option) any later version.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU Affero General Public License for more details.
#
#    You should have received a copy of the GNU Affero General Public License
#    along with this program.  If not, see <https://www.gnu.org/licenses/>.
from odoo import api, fields, models


class ResUsers(models.Model):
    """Inherited the res_users model for adding the products
    and product category"""
    _inherit = 'res.users'

    restricted_type = fields.Selection(
        [('product', 'Product'), ('category', 'Category')],
        string='Restriction Type', default='product',
        help='choose Product and Product category depends upon your need')
    allowed_product_ids = fields.Many2many(
        comodel_name='product.template',
        string="Products",
        help='Show to allow the products for assigned users')
    allowed_product_category_ids = fields.Many2many(
        comodel_name='product.category',
        string="Product Category",
        help='Show to allow the product category for assigned users')
    is_admin = fields.Boolean(compute='_compute_is_admin',
                              help='Check the user is admin or not')
    # لا يُخزَّن: تقرؤه قاعدة السجل، ويُحسب بـ sudo حتى لا تُطبَّق القاعدة على نفسها
    has_product_restriction = fields.Boolean(
        compute='_compute_has_product_restriction',
        help='True when the user has at least one allowed product / category '
             'for the selected restriction type; otherwise the user sees all products')

    @api.depends('restricted_type', 'allowed_product_ids', 'allowed_product_category_ids')
    def _compute_has_product_restriction(self):
        for user in self:
            user_sudo = user.sudo()
            if user_sudo.restricted_type == 'category':
                user.has_product_restriction = bool(user_sudo.allowed_product_category_ids)
            else:
                user.has_product_restriction = bool(user_sudo.allowed_product_ids)

    def write(self, vals):
        res = super().write(vals)
        if {'restricted_type', 'allowed_product_ids',
                'allowed_product_category_ids'} & set(vals):
            # نتيجة القاعدة محفوظة مؤقتاً لكل مستخدم
            self.env.registry.clear_cache()
        return res

    def _compute_is_admin(self):
        """ Compute the value of is_admin based on the user id admin or not"""
        for admin in self:
            admin.is_admin = False
            if admin.has_group('base.group_erp_manager'):
                admin.is_admin = True
