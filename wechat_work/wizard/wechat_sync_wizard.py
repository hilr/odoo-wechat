# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

import logging
from odoo import models, exceptions, fields

_logger = logging.getLogger(__name__)


class WechatSyncDepartment(models.TransientModel):
    """部门同步向导"""
    _name = 'wechat.sync.department'
    _description = '企业微信部门同步向导'

    company_id = fields.Many2one(
        'res.company', string='公司', required=True,
        default=lambda self: self.env.company,
    )

    def action_sync(self):
        """立即同步部门"""
        self.ensure_one()
        dept_model = self.env['wechat.work.department']
        try:
            ok, msg = dept_model._sync_from_wechat(self.company_id.id)
            return {
                'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {
                    'type': 'success' if ok else 'warning',
                    'title': '部门同步结果',
                    'message': msg,
                    'sticky': False,
                }
            }
        except Exception as e:
            raise exceptions.UserError(f'同步失败：{e}')


class WechatSyncEmployee(models.TransientModel):
    """成员同步向导（带后台线程，参考 cd-feng/OdooWechat）"""
    _name = 'wechat.sync.employee'
    _description = '企业微信成员同步向导'

    company_id = fields.Many2one(
        'res.company', string='公司', required=True,
        default=lambda self: self.env.company,
    )
    also_create_users = fields.Boolean(
        string='同时创建Odoo用户',
        default=False,
        help='同步完成后，自动为没有关联用户的成员创建 Odoo 登录账号',
    )
    default_password = fields.Char(
        string='默认密码',
        default='Qwer1234!',
        help='创建用户时使用的默认密码（仅在同时创建用户时生效）',
    )

    # 同步锁（防止并发）
    _lock_key = 'wechat_sync_employee_lock'

    def action_sync(self):
        """立即同步成员（后台执行，避免超时）"""
        import threading

        self.ensure_one()

        # 检查是否已有同步任务在运行
        IrConfig = self.env['ir.config_parameter'].sudo()
        lock_key = f'{self._lock_key}_{self.company_id.id}'
        if IrConfig.get_param(lock_key):
            raise exceptions.UserError('上一次同步尚未完成，请稍后再试')

        # 设置锁（5分钟超时）
        IrConfig.set_param(lock_key, '1')
        self.env.cr.commit()

        # 异步执行
        threading.Thread(
            target=self._do_sync,
            args=(
                self.env.cr.dbname,
                self.env.uid,
                self.company_id.id,
                self.also_create_users,
                self.default_password,
            ),
            daemon=True,
        ).start()

        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {
                'type': 'success',
                'title': '同步已启动',
                'message': '正在后台同步成员数据，请稍后在成员列表中查看结果',
                'sticky': False,
            }
        }

    @staticmethod
    def _do_sync(dbname, uid, company_id, also_create_users, default_password):
        """在后台线程中执行同步（参考 cd-feng/OdooWechat 的写法）"""
        import threading
        IrConfig = threading.local()

        from odoo.sql_db import Cursor
        from odoo import registry
        from odoo.exceptions import UserError

        lock_key = f'wechat_sync_employee_lock_{company_id}'

        try:
            with registry(dbname).cursor() as cr:
                env = api.Environment(cr, SUPERUSER_ID, {})

                # 先同步部门
                dept_model = env['wechat.work.department']
                dept_model._sync_from_wechat(company_id)

                # 再同步成员
                user_model = env['wechat.work.user']
                user_model._sync_from_wechat(company_id)

                # 创建用户
                if also_create_users:
                    user_model.create_wechat_users(company_id, default_password)

                _logger.info('企业微信成员同步完成: company_id=%s', company_id)

        except Exception as e:
            _logger.error('企业微信成员同步失败: %s', e)
        finally:
            env = api.Environment(cr, SUPERUSER_ID, {})
            env['ir.config_parameter'].sudo().set_param(lock_key, '')


# Import at bottom to avoid circular
from odoo import api, SUPERUSER_ID