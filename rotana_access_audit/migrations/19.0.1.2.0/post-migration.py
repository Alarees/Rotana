# -*- coding: utf-8 -*-
def migrate(cr, version):
    """يملأ الشركة في السجلات القديمة: شركة المستخدم المتأثر، وإلا شركة المنفّذ."""
    cr.execute("""
        UPDATE rotana_access_log l
           SET company_id = u.company_id
          FROM res_users u
         WHERE l.company_id IS NULL AND l.target_user_id = u.id
    """)
    cr.execute("""
        UPDATE rotana_access_log l
           SET company_id = u.company_id
          FROM res_users u
         WHERE l.company_id IS NULL AND l.actor_id = u.id
    """)
