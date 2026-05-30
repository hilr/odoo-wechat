# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class AuthOAuthProvider(models.Model):
    """扩展 auth.oauth.provider 以支持微信登录配置"""
    _inherit = 'auth.oauth.provider'

    provider_type = fields.Selection(
        selection_add=[('wechat', '微信 (WeChat)')],
        ondelete={'wechat': 'cascade'},
    )
    wechat_app_id = fields.Char(
        string='AppID', size=64,
        help='微信开放平台应用 AppID（网站应用、移动应用）'
    )
    wechat_app_secret = fields.Char(
        string='AppSecret', size=128,
        help='微信开放平台应用 AppSecret'
    )
    wechat_scope = fields.Selection([
        ('snsapi_login', '扫码登录 (snsapi_login)'),
        ('snsapi_base', '静默授权 (snsapi_base)'),
        ('snsapi_userinfo', '用户信息 (snsapi_userinfo)'),
    ], string='授权作用域', default='snsapi_userinfo',
        help='snsapi_login: PC端扫码登录; snsapi_userinfo: 获取用户昵称头像')
    wechat_login_enabled = fields.Boolean(
        string='启用微信登录', default=False,
        help='启用后此提供商可用于微信OAuth登录'
    )