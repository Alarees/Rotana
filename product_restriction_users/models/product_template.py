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
from odoo import Command, api, fields, models


class ProductTemplate(models.Model):
    """منتجات مسموحة لمستخدمين محددين (وضع «المنتجات»).

    وضع «الفئات» لا يخزّن شيئاً على المنتج: قاعدة السجل تقيّم فئة المنتج عند كل قراءة،
    فيظهر أي منتج جديد (أو منقول إلى فئة مسموحة) فوراً دون حفظ المستخدم من جديد."""
    _inherit = 'product.template'

    restrict_user_ids = fields.Many2many(
        comodel_name='res.users', string="Restrict users",
        help="Restrict the users for particular products")

    @api.model_create_multi
    def create(self, vals_list):
        # مستخدم مقيَّد بمنتجات محددة: ما ينشئه بنفسه يُضاف لقائمته، وإلا لا تسمح له القاعدة بقراءته
        user = self.env.user
        if user.has_product_restriction and user.restricted_type == 'product':
            vals_list = [dict(vals) for vals in vals_list]
            for vals in vals_list:
                vals['restrict_user_ids'] = list(vals.get('restrict_user_ids') or []) + [
                    Command.link(user.id)]
        records = super().create(vals_list)
        if any('restrict_user_ids' in vals for vals in vals_list):
            self.env.registry.clear_cache()
        return records

    def write(self, vals):
        res = super().write(vals)
        if 'restrict_user_ids' in vals:
            # نتيجة القاعدة محفوظة مؤقتاً لكل مستخدم؛ تتغير عند تغيّر قوائم المنتجات المسموحة
            self.env.registry.clear_cache()
        return res
