# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    # 企业微信基础配置
    work_enabled = fields.Boolean(
        string='启用企业微信',
        config_parameter='wechat_work.enabled',
        default=False,
    )
    work_corp_id = fields.Char(
        string='CorpID',
        config_parameter='wechat_work.corp_id',
        help='企业微信 CorpID，在「我的企业 → 企业信息」中查看'
    )
    work_agent_id = fields.Char(
        string='AgentID',
        config_parameter='wechat_work.agent_id',
        help='应用 AgentID，在「应用管理」中查看'
    )
    work_corp_secret = fields.Char(
        string='Secret',
        config_parameter='wechat_work.corp_secret',
        help='应用的 Secret，在「应用管理」中查看'
    )

    # 消息推送
    work_push_enabled = fields.Boolean(
        string='启用消息推送',
        config_parameter='wechat_work.push_enabled',
        default=True,
    )
    work_default_agent_id = fields.Char(
        string='默认AgentID(推送用)',
        config_parameter='wechat_work.default_agent_id',
    )

    # 回调配置
    work_receive_enabled = fields.Boolean(
        string='启用事件接收',
        config_parameter='wechat_work.receive_enabled',
        default=True,
    )
    work_aes_key = fields.Char(
        string='回调AESKey',
        config_parameter='wechat_work.aes_key',
        size=43,
    )
    work_token = fields.Char(
        string='回调Token',
        config_parameter='wechat_work.token',
        size=32,
    )

    # 通讯录同步
    work_contact_sync_enabled = fields.Boolean(
        string='通讯录同步',
        config_parameter='wechat_work.contact_sync_enabled',
        default=False,
    )
    work_contact_secret = fields.Char(
        string='通讯录Secret',
        config_parameter='wechat_work.contact_secret',
        help='「通讯录」→「接收消息」中开启后获取的 Secret'
    )
    work_auto_sync_interval = fields.Integer(
        string='自动同步间隔(分钟)',
        config_parameter='wechat_work.auto_sync_interval',
        default=60,
    )