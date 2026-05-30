# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class WechatLoginQRSession(models.Model):
    """
    扫码登录会话管理
    PC端生成二维码 → 用户微信扫码 → 微信内打开URL → 确认登录 → PC端轮询检测到登录成功
    """
    _name = 'wechat.login.qr.session'
    _description = '微信扫码登录会话'
    _order = 'create_date desc'

    state_token = fields.Char(
        string='会话Token', size=64, required=True, index=True,
        help='唯一标识此会话的 token，二维码内容即为此值'
    )
    state = fields.Selection([
        ('pending', '等待扫码'),
        ('scanned', '已扫码待确认'),
        ('confirmed', '已确认登录成功'),
        ('expired', '已过期'),
        ('used', '已使用（已完成登录）'),
    ], string='状态', default='pending', index=True, required=True)

    # 会话生成方（PC端用户）
    generate_user_id = fields.Many2one(
        'res.users', string='生成用户',
        index=True, ondelete='set null',
    )
    # 扫码方（微信用户关联的 partner）
    scan_partner_id = fields.Many2one(
        'res.partner', string='扫码用户',
        index=True, ondelete='set null',
    )
    # 确认登录后的 Odoo 用户
    confirm_user_id = fields.Many2one(
        'res.users', string='登录用户',
        index=True, ondelete='set null',
    )

    company_id = fields.Many2one(
        'res.company', string='公司',
        index=True, ondelete='cascade',
    )
    redirect_url = fields.Char(
        string='登录后跳转URL', size=512,
        help='登录成功后跳转的目标 URL'
    )

    # 时间戳
    create_date = fields.Datetime(string='创建时间', readonly=True)
    scan_time = fields.Datetime(string='扫码时间')
    confirm_time = fields.Datetime(string='确认时间')
    expire_time = fields.Datetime(string='过期时间', required=True)
    expire_seconds = fields.Integer(string='有效期(秒)', default=300)

    # 微信用户信息快照
    scan_openid = fields.Char(string='扫码OpenID', size=64)
    scan_unionid = fields.Char(string='扫码UnionID', size=64)
    scan_nickname = fields.Char(string='扫码昵称', size=128)

    _sql_constraints = [
        ('state_token_uniq', 'unique(state_token)', '会话Token必须唯一'),
    ]

    def _cron_cleanup_expired_sessions(self):
        """定时清理过期会话"""
        expired = self.search([
            ('state', '=', 'pending'),
            ('expire_time', '<', fields.Datetime.now()),
        ])
        if expired:
            expired.write({'state': 'expired'})
        # 删除真正老的记录
        old = self.search([
            ('create_date', '<', fields.Datetime.now() - timedelta(days=1)),
            ('state', 'in', ('expired', 'used')),
        ])
        old.unlink()

    def _ensure_expired(self):
        """确保过期状态"""
        pending = self.filtered(lambda r: r.state == 'pending' and r.expire_time <= fields.Datetime.now())
        if pending:
            pending.write({'state': 'expired'})


# 需要 timedelta
from datetime import timedelta