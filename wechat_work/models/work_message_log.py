# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class WorkMessageLog(models.Model):
    """企业微信消息日志（入站+出站）"""
    _name = 'wechat.work.message.log'
    _description = '企业微信消息日志'
    _order = 'create_date desc'

    company_id = fields.Many2one(
        'res.company', string='公司', required=True, index=True,
        default=lambda self: self.env.company,
    )
    direction = fields.Selection([
        ('inbound', '接收'),
        ('outbound', '发送'),
    ], string='方向', index=True, default='inbound')

    msgid = fields.Char(string='消息ID', index=True)
    from_user = fields.Char(string='发送者', index=True)
    to_user = fields.Char(string='接收者', index=True)
    msg_type = fields.Char(string='消息类型')
    content = fields.Text(string='内容')
    event_type = fields.Char(string='事件类型')
    event_key = fields.Char(string='事件Key')
    create_date = fields.Datetime(string='时间', readonly=True, index=True)

    # 额外信息
    agent_id = fields.Char(string='应用AgentID')
    external_userid = fields.Char(string='外部联系人ID')
    # 对于出站消息
    state = fields.Selection([
        ('pending', '待发送'),
        ('sent', '已发送'),
        ('failed', '发送失败'),
    ], string='发送状态', default='pending')
    error_msg = fields.Char(string='错误信息')