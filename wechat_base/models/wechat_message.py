# -*- coding: utf-8 -*-

import logging
from datetime import datetime, timedelta

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class WechatMessage(models.Model):
    """Model for storing WeChat messages (both inbound and outbound).

    This model is not abstract since it needs a database table to store messages.
    It can be queried for message history, reporting, and analytics.
    """
    _name = 'wechat.message'
    _description = 'WeChat Message'
    _order = 'create_date DESC'

    name = fields.Char(string='Message Name', compute='_compute_name', store=True)
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        index=True,
        ondelete='cascade',
    )
    msgid = fields.Char(
        string='Message ID',
        size=64,
        index=True,
        help='WeChat message ID from the platform'
    )
    from_user = fields.Char(
        string='From User',
        size=64,
        help='OpenID of the sender'
    )
    to_user = fields.Char(
        string='To User',
        size=64,
        help='OpenID of the recipient (usually the official account)'
    )
    msg_type = fields.Selection([
        ('text', '文本消息'),
        ('image', '图片消息'),
        ('voice', '语音消息'),
        ('video', '视频消息'),
        ('shortvideo', '小视频消息'),
        ('location', '位置消息'),
        ('link', '链接消息'),
        ('event', '事件消息'),
    ], string='Message Type', index=True)
    content = fields.Text(string='Message Content')
    direction = fields.Selection([
        ('inbound', '接收'),
        ('outbound', '发送'),
    ], string='Direction', default='inbound', index=True)
    event_type = fields.Char(
        string='Event Type',
        size=64,
        help='Event type for event messages (e.g., subscribe, unsubscribe, click)'
    )
    event_key = fields.Char(
        string='Event Key',
        size=256,
        help='Event key for menu clicks or QR code scans'
    )
    media_id = fields.Char(string='Media ID', size=256)
    pic_url = fields.Char(string='Picture URL', size=512)
    media_url = fields.Char(string='Media URL', size=512)
    format = fields.Char(string='Voice Format', size=32)
    recognition = fields.Text(string='Speech Recognition')
    location_x = fields.Float(string='Latitude')
    location_y = fields.Float(string='Longitude')
    scale = fields.Integer(string='Map Scale')
    label = fields.Char(string='Location Label', size=256)
    title = fields.Char(string='Link Title', size=256)
    description = fields.Text(string='Link Description')
    url = fields.Char(string='Link URL', size=512)
    create_date = fields.Datetime(string='Create Time', default=fields.Datetime.now, index=True)
    state = fields.Selection([
        ('pending', '待处理'),
        ('processing', '处理中'),
        ('done', '已完成'),
        ('failed', '处理失败'),
    ], string='State', default='pending', index=True)
    fail_reason = fields.Text(string='Failure Reason')
    reply_msgid = fields.Char(string='Reply Message ID', size=64)

    _sql_constraints = [
        ('msgid_company_uniq', 'unique(msgid, company_id)', 'Message ID must be unique per company'),
    ]

    @api.depends('msgid', 'msg_type', 'create_date')
    def _compute_name(self):
        """Compute message name for display purposes."""
        for record in self:
            if record.msgid:
                date_str = record.create_date.strftime('%Y%m%d %H:%M') if record.create_date else ''
                msg_type_display = dict(self._fields['msg_type'].selection).get(record.msg_type, '')
                record.name = f'{msg_type_display} - {record.msgid[:16]}... - {date_str}'
            else:
                record.name = f'New Message - {record.create_date}' if record.create_date else 'New Message'

    @api.model
    def create(self, vals):
        """Override create to set default company if not provided."""
        if 'company_id' not in vals and self.env.context.get('default_company_id'):
            vals['company_id'] = self.env.context['default_company_id']
        return super().create(vals)

    @api.model
    def _cleanup_old_messages(self):
        """Cron job to delete messages older than configured retention period.

        The retention period is configured via 'wechat.message.keep_days' parameter.
        Default is 90 days.
        """
        keep_days = int(
            self.env['ir.config_parameter'].sudo().get_param(
                'wechat.message.keep_days', '90'
            )
        )
        cutoff_date = datetime.now() - timedelta(days=keep_days)

        # Find and delete old messages
        domain = [('create_date', '<', cutoff_date)]
        if self.env.context.get('company_ids'):
            domain.append(('company_id', 'in', self.env.context['company_ids']))

        old_messages = self.search(domain)
        count = len(old_messages)
        if count > 0:
            _logger.info('Deleting %d WeChat messages older than %s', count, cutoff_date)
            old_messages.unlink()

        return count

    def action_mark_processing(self):
        """Mark messages as processing."""
        self.write({'state': 'processing'})
        return True

    def action_mark_done(self):
        """Mark messages as done."""
        self.write({'state': 'done'})
        return True

    def action_mark_failed(self, reason=''):
        """Mark messages as failed with reason."""
        self.write({
            'state': 'failed',
            'fail_reason': reason,
        })
        return True


class WechatMessageCron(models.AbstractModel):
    """Abstract model to define the cleanup cron job.

    This is separated so the cron can be defined in data file.
    """
    _name = 'wechat.message.cron'
    _description = 'WeChat Message Cleanup Cron'

    @api.model
    def run_cleanup(self):
        """Method called by the cron job."""
        return self.env['wechat.message']._cleanup_old_messages()