# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class ResUsers(models.Model):
    """扩展 res.users 添加微信关联字段"""
    _inherit = 'res.users'

    wechat_openid = fields.Char(
        string='OpenID', size=64, index=True, copy=False,
        related='partner_id.wechat_openid', readonly=False,
    )
    wechat_unionid = fields.Char(
        string='UnionID', size=64, index=True, copy=False,
        related='partner_id.wechat_unionid', readonly=False,
    )
    wechat_last_login = fields.Datetime(
        string='最后微信登录时间',
        related='partner_id.wechat_last_login', readonly=False,
    )
    wechat_headimg = fields.Char(
        string='微信头像',
        related='partner_id.wechat_headimg', readonly=False,
    )