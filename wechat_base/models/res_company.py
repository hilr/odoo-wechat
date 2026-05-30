# -*- coding: utf-8 -*-

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    # 基本配置
    wechat_app_id = fields.Char(string='AppID', size=64, index=True)
    wechat_app_secret = fields.Char(string='AppSecret', size=128)
    wechat_token = fields.Char(string='Token', size=128, help='微信公众平台配置的消息校验Token')
    wechat_aes_key = fields.Char(string='EncodingAESKey', size=128, help='公众号消息加解密密钥(43位字符)')

    # API配置
    wechat_access_token = fields.Char(string='Access Token', size=512, copy=False)
    wechat_token_expire = fields.Datetime(string='Token过期时间', copy=False)
    wechat_token_auto_refresh = fields.Boolean(string='自动刷新Token', default=True)