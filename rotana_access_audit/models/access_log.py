# -*- coding: utf-8 -*-
import json

from odoo import api, fields, models
from odoo.exceptions import UserError

OPERATIONS = [
    ('create', 'إنشاء'),
    ('write', 'تعديل'),
    ('unlink', 'حذف'),
    ('group_add', 'إضافة إلى مجموعة'),
    ('group_remove', 'إزالة من مجموعة'),
]


class RotanaAccessLog(models.Model):
    """سجل تغييرات الصلاحيات.

    تُخزَّن «الوقائع» فقط (المنفّذ، العملية، الموديل، الحقل، القيم، المجموعة)، أما الجمل
    المقروءة (الوصف، اسم الحقل، القيم قبل/بعد) فتُبنى عند العرض بلغة المستخدم، فتبقى قابلة للترجمة.
    """
    _name = 'rotana.access.log'
    _description = 'سجل تغييرات الصلاحيات'
    _order = 'log_date desc, id desc'
    _rec_name = 'record_name'

    log_date = fields.Datetime('التاريخ', default=fields.Datetime.now, readonly=True, index=True)
    company_id = fields.Many2one('res.company', 'الشركة', readonly=True, index=True)
    actor_id = fields.Many2one('res.users', 'المنفّذ', readonly=True, index=True)
    actor_name = fields.Char('اسم المنفّذ', readonly=True)
    actor_login = fields.Char('دخول المنفّذ', readonly=True)
    target_user_id = fields.Many2one('res.users', 'المستخدم المتأثر', readonly=True, index=True)
    target_user_name = fields.Char('اسم المستخدم المتأثر', readonly=True)
    res_model = fields.Char('الموديل', readonly=True, index=True)
    res_id = fields.Integer('رقم السجل', readonly=True)
    record_name = fields.Char('السجل', readonly=True)
    operation = fields.Selection(OPERATIONS, 'العملية', readonly=True, index=True)
    field_name = fields.Char('اسم الحقل التقني', readonly=True)
    # حقل قديم: نص عربي محفوظ في السجلات التي سُجّلت قبل الإصدار 19.0.1.2.0 فقط
    field_label = fields.Char('الحقل (قديم)', readonly=True)
    group_id = fields.Many2one(
        'res.groups', 'المجموعة', readonly=True, index=True, ondelete='set null')
    old_value = fields.Text('القيمة قبل (خام)', readonly=True)
    new_value = fields.Text('القيمة بعد (خام)', readonly=True)

    # تُبنى عند العرض ولا تُخزَّن
    description = fields.Char('الوصف', compute='_compute_texts')
    field_text = fields.Char('الحقل', compute='_compute_texts')
    old_text = fields.Text('القيمة قبل', compute='_compute_texts')
    new_text = fields.Text('القيمة بعد', compute='_compute_texts')

    # السجل دائم: لا تعديل ولا حذف لأي مستخدم
    def write(self, vals):
        raise UserError('سجل الصلاحيات للقراءة فقط ولا يمكن تعديله.')

    def unlink(self):
        raise UserError('سجل الصلاحيات دائم ولا يمكن حذفه.')

    # ------------------------------------------------------------ عرض (مترجَم)
    def _field_label_map(self):
        _ = self.env._
        return {
            'login': _('اسم الدخول'),
            'active': _('نشط'),
            'company_id': _('الشركة الحالية'),
            'company_ids': _('الشركات المسموحة'),
            'group_ids': _('المجموعات'),
            'groups': _('المجموعات'),
            'implied_ids': _('المجموعات المضمّنة'),
            'name': _('الاسم'),
            'model_id': _('الموديل'),
            'group_id': _('المجموعة'),
            'domain_force': _('النطاق (Domain)'),
            'perm_read': _('قراءة'),
            'perm_write': _('كتابة'),
            'perm_create': _('إنشاء'),
            'perm_unlink': _('حذف'),
        }

    def _kind_label(self):
        _ = self.env._
        return {
            'res.users': _('مستخدم'),
            'res.groups': _('مجموعة'),
            'ir.model.access': _('حق وصول'),
            'ir.rule': _('قاعدة سجلات'),
        }.get(self.res_model) or self.res_model or ''

    def _label_of(self, fname):
        if not fname:
            return ''
        label = self._field_label_map().get(fname)
        if label:
            return label
        if self.res_model and self.res_model in self.env:
            field = self.env[self.res_model]._fields.get(fname)
            if field:
                return field.string
        return fname

    def _display_value(self, fname, value):
        if not value:
            return value or ''
        if fname and self.res_model and self.res_model in self.env:
            field = self.env[self.res_model]._fields.get(fname)
            if field and field.type == 'boolean':
                return self.env._('نعم') if value == 'True' else self.env._('لا')
        return value

    def _render_value(self, value):
        if not value:
            return ''
        if (self.operation in ('create', 'unlink') and self.res_model != 'res.users'
                and value.startswith('{')):
            try:
                data = json.loads(value)
            except ValueError:
                return value
            return ' | '.join(
                '%s: %s' % (self._label_of(key), self._display_value(key, val))
                for key, val in data.items())
        return self._display_value(self.field_name, value)

    @api.depends('operation', 'res_model', 'record_name', 'target_user_name', 'field_name',
                 'field_label', 'group_id', 'old_value', 'new_value')
    def _compute_texts(self):
        _ = self.env._
        for log in self:
            name = log.record_name or ''
            kind = log._kind_label()
            field = log._label_of(log.field_name) or log.field_label or ''
            if log.operation == 'create':
                text = _('إنشاء %(kind)s %(name)s', kind=kind, name=name)
            elif log.operation == 'unlink':
                text = _('حذف %(kind)s %(name)s', kind=kind, name=name)
            elif log.operation == 'write':
                text = _('%(name)s: تعديل «%(field)s»', name=name, field=field)
            elif log.operation in ('group_add', 'group_remove'):
                group = (log.new_value if log.operation == 'group_add' else log.old_value) or ''
                if log.group_id:
                    group = '%s (#%s)' % (group, log.group_id.id)
                user = log.target_user_name or name
                if log.operation == 'group_add':
                    text = _('إضافة المستخدم %(user)s إلى المجموعة %(group)s', user=user, group=group)
                else:
                    text = _('إزالة المستخدم %(user)s من المجموعة %(group)s', user=user, group=group)
            else:
                text = name
            log.description = text
            log.field_text = field
            log.old_text = log._render_value(log.old_value)
            log.new_text = log._render_value(log.new_value)

    # ------------------------------------------------------------ تسجيل
    @api.model
    def _fmt(self, value):
        """نص محايد اللغة؛ القيم المنطقية تُخزَّن True/False وتُترجم عند العرض."""
        if isinstance(value, bool):
            return str(value)
        if isinstance(value, (list, tuple)):
            return ', '.join(
                item[1] if isinstance(item, (list, tuple)) else str(item) for item in value)
        return str(value) if value else ''

    @api.model
    def _snapshot(self, records, fnames):
        """لقطة لقيم الحقول، لمقارنتها قبل/بعد التعديل."""
        records = records.sudo()
        fnames = [f for f in fnames if f in records._fields]
        result = {}
        for rec in records:
            vals = {}
            for fname in fnames:
                field = rec._fields[fname]
                value = rec[fname]
                if field.type in ('many2one', 'one2many', 'many2many'):
                    # (id, اسم) لكل سجل: المقارنة بالرقم لا بالاسم، لأن مجموعات مختلفة قد تتشابه أسماؤها
                    vals[fname] = [(r.id, r.display_name or str(r.id)) for r in value.sorted('id')]
                elif field.type == 'boolean':
                    vals[fname] = bool(value)
                else:
                    vals[fname] = value or ''
            result[rec.id] = vals
        return result

    @staticmethod
    def _comparable(value):
        """القيم العلائقية تُقارَن بمجموعة الأرقام، والبقية كما هي."""
        if isinstance(value, list) and all(isinstance(i, tuple) for i in value):
            return frozenset(i[0] for i in value)
        return value

    @api.model
    def _summary(self, record, fnames):
        """لقطة الحقول عند الإنشاء/الحذف بصيغة JSON محايدة اللغة (تُعرض مترجمة عبر old_text/new_text)."""
        snap = self._snapshot(record, fnames).get(record.id, {})
        return json.dumps(
            {fname: self._fmt(snap[fname]) for fname in fnames if fname in snap},
            ensure_ascii=False)

    @api.model
    def _log(self, record, operation, field_name=False, old=False, new=False,
             target_user=None, group=None):
        actor = self.env.user.sudo()
        record = record.sudo()
        company = target_user.sudo().company_id if target_user else self.env.company
        vals = {
            'company_id': company.id,
            'actor_id': actor.id,
            'actor_name': actor.name,
            'actor_login': actor.login,
            'res_model': record._name,
            'res_id': record.id,
            'record_name': record.display_name,
            'operation': operation,
            'field_name': field_name or False,
            'old_value': old or False,
            'new_value': new or False,
        }
        if target_user:
            vals['target_user_id'] = target_user.id
            vals['target_user_name'] = target_user.name
        if group:
            vals['group_id'] = group.id
        self.sudo().create(vals)

    @api.model
    def _log_changes(self, records, before, fnames, target_user_of=None):
        """يسجّل الفروقات بين لقطة ما قبل التعديل والحالة الحالية."""
        after = self._snapshot(records, fnames)
        Groups = self.env['res.groups'].sudo()
        for rec in records.sudo():
            old_vals = before.get(rec.id, {})
            new_vals = after.get(rec.id, {})
            target = target_user_of(rec) if target_user_of else None
            for fname in fnames:
                if fname not in new_vals:
                    continue
                old, new = old_vals.get(fname), new_vals.get(fname)
                if self._comparable(old) == self._comparable(new):
                    continue
                if rec._name == 'res.users' and fname == 'group_ids':
                    old_map, new_map = dict(old or []), dict(new or [])
                    for gid in sorted(set(new_map) - set(old_map)):
                        self._log(rec, 'group_add', fname, new=new_map[gid],
                                  target_user=target, group=Groups.browse(gid))
                    for gid in sorted(set(old_map) - set(new_map)):
                        self._log(rec, 'group_remove', fname, old=old_map[gid],
                                  target_user=target, group=Groups.browse(gid))
                    continue
                self._log(rec, 'write', fname, old=self._fmt(old), new=self._fmt(new),
                          target_user=target)
