# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    # OAuth 登录开关
    wechat_login_enabled = fields.Boolean(
        string='启用微信登录',
        config_parameter='wechat_login.enabled',
        default=True,
    )
    wechat_login_auto_bind = fields.Boolean(
        string='自动绑定已有用户',
        config_parameter='wechat_login.auto_bind',
        default=True,
        help='开启后，若用户邮箱/手机已在 Odoo 存在，将自动绑定而非创建新用户',
    )
    wechat_login_scope = fields.Selection([
        ('snsapi_base', '静默授权 (snsapi_base) - 仅获取 openid'),
        ('snsapi_userinfo', '用户信息授权 (snsapi_userinfo) - 获取昵称头像等'),
    ], string='授权作用域',
        config_parameter='wechat_login.scope',
        default='snsapi_userinfo',
    )
    wechat_login_auto_redirect = fields.Boolean(
        string='授权后自动跳转',
        config_parameter='wechat_login.auto_redirect',
        default=False,
        help='授权完成后是否自动跳转到原页面（不显示中间页）',
    )
    # 扫码登录设置
    wechat_qr_expire_seconds = fields.Integer(
        string='二维码有效期(秒)',
        config_parameter='wechat_login.qr_expire_seconds',
        default=300,
    )
    wechat_qr_page_title = fields.Char(
        string='扫码页标题',
        config_parameter='wechat_login.qr_page_title',
        default='使用微信登录 Odoo',
    )
    # 登录后行为
    wechat_login_redirect_url = fields.Char(
        string='登录后跳转URL',
        config_parameter='wechat_login.redirect_url',
        help='留空则跳转至 Odoo 默认主页',
    )