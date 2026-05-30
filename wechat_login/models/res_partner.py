# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class WechatPartner(models.Model):
    """扩展 res.partner 添加微信登录关联字段"""
    _inherit = 'res.partner'

    wechat_last_login = fields.Datetime(string='最后微信登录时间', copy=False)
    wechat_login_count = fields.Integer(
        string='微信登录次数', default=0, copy=False,
        help='记录用户通过微信登录的次数'
    )

    def register_wechat_login(self):
        """记录一次微信登录"""
        self.write({
            'wechat_last_login': fields.Datetime.now(),
            'wechat_login_count': self.wechat_login_count + 1,
        })