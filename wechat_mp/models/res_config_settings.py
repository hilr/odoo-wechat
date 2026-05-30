# -*- coding: utf-8 -*-

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    # 自动回复设置
    mp_auto_reply_enabled = fields.Boolean(
        string='启用自动回复',
        config_parameter='wechat_mp.auto_reply_enabled',
        help='当用户发送消息时自动回复'
    )
    mp_auto_reply_text = fields.Text(
        string='默认回复内容',
        config_parameter='wechat_mp.auto_reply_text',
        help='默认自动回复文本内容'
    )
    mp_keywords_reply_enabled = fields.Boolean(
        string='启用关键字回复',
        config_parameter='wechat_mp.keywords_reply_enabled',
        help='根据关键字匹配自动回复'
    )

    # 菜单设置
    mp_menu_enabled = fields.Boolean(
        string='启用自定义菜单',
        config_parameter='wechat_mp.menu_enabled',
        help='启用公众号自定义菜单功能'
    )

    # 模板消息设置
    mp_template_message_enabled = fields.Boolean(
        string='启用模板消息',
        config_parameter='wechat_mp.template_message_enabled',
        help='允许发送模板消息'
    )
    mp_default_template_id = fields.Char(
        string='默认模板ID',
        config_parameter='wechat_mp.default_template_id',
        help='默认使用的模板消息ID'
    )

    # 消息记录设置
    mp_log_messages = fields.Boolean(
        string='记录所有消息',
        config_parameter='wechat_mp.log_messages',
        default=True,
        help='记录所有接收和发送的消息'
    )
    mp_auto_subscribe = fields.Boolean(
        string='自动创建用户',
        config_parameter='wechat_mp.auto_subscribe',
        default=True,
        help='关注时自动创建微信用户记录'
    )