# -*- coding: utf-8 -*-

from datetime import datetime

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

import logging  # Import logging module


class MpMassMessage(models.Model):
    """Model for mass sending messages to all subscribers.

    Supports scheduled mass messages, targeting filters,
    and sending statistics tracking.
    """
    _name = 'wechat.mp.mass.message'
    _description = '公众号群发消息'
    _order = 'create_date DESC'

    name = fields.Char(
        string='消息名称',
        required=True,
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        string='公司',
        required=True,
        index=True,
        ondelete='cascade',
    )
    msg_type = fields.Selection([
        ('text', '文本'),
        ('image', '图片'),
        ('voice', '语音'),
        ('video', '视频'),
        ('news', '图文'),
    ], string='消息类型', default='text', required=True)
    content = fields.Text(
        string='消息内容',
        help='文本内容或media_id'
    )
    media_id = fields.Char(
        string='媒体ID',
        size=256,
        help='图片、语音、视频的media_id'
    )
    title = fields.Char(
        string='标题',
        size=256,
        help='视频/图文消息标题'
    )
    description = fields.Text(
        string='描述',
        help='视频/图文消息描述'
    )
    thumb_media_id = fields.Char(
        string='缩略图ID',
        size=256,
        help='视频消息的缩略图media_id'
    )
    user_filter = fields.Char(
        string='用户筛选条件',
        help='用户筛选domain，用于指定发送范围'
    )
    scheduled_date = fields.Datetime(
        string='计划发送时间',
        help='留空则立即发送'
    )
    sent_date = fields.Datetime(
        string='实际发送时间',
        readonly=True,
    )
    state = fields.Selection([
        ('draft', '草稿'),
        ('scheduled', '已计划'),
        ('sending', '发送中'),
        ('sent', '已发送'),
        ('failed', '发送失败'),
    ], string='状态', default='draft', index=True)
    error_msg = fields.Text(
        string='错误信息',
        readonly=True,
    )

    # Statistics
    stats_total = fields.Integer(
        string='发送总数',
        readonly=True,
        default=0,
    )
    stats_open = fields.Integer(
        string='打开数',
        readonly=True,
        default=0,
        help='用户点击模板消息的人数'
    )
    stats_clicks = fields.Integer(
        string='点击数',
        readonly=True,
        default=0,
        help='点击图文页的点击数'
    )

    # WeChat message ID for tracking
    msg_id = fields.Char(
        string='微信消息ID',
        size=64,
        readonly=True,
    )

    _sql_constraints = [
        ('name_company_uniq', 'unique(name, company_id)',
         '同一公司内消息名称不能重复'),
    ]

    def action_send(self):
        """Send mass message immediately or schedule.

        :return: bool success
        """
        self.ensure_one()

        if self.state not in ('draft', 'scheduled'):
            return False

        if self.scheduled_date and self.scheduled_date > datetime.now():
            # Schedule for later
            self.write({'state': 'scheduled'})
            self._schedule_cron()
            return True

        return self._do_send()

    def _do_send(self):
        """Execute mass message sending.

        :return: bool success
        """
        self.ensure_one()

        try:
            self.write({'state': 'sending'})

            # Get access token
            access_token = self._get_access_token()
            if not access_token:
                raise Exception('Failed to get access token')

            # Prepare message
            msg_body = self._prepare_message()

            # Send via WeChat API
            import requests
            api_url = f'https://api.weixin.qq.com/cgi-bin/message/mass/send?access_token={access_token}'

            response = requests.post(api_url, json=msg_body, timeout=30)
            result = response.json()

            if result.get('errcode') == 0:
                self.write({
                    'state': 'sent',
                    'sent_date': fields.Datetime.now(),
                    'msg_id': str(result.get('msg_id', '')),
                    'stats_total': result.get('msg_id') and 0 or 0,  # Will be updated via callback
                })
                return True
            else:
                error_msg = result.get('errmsg', 'Unknown error')
                self.write({
                    'state': 'failed',
                    'error_msg': error_msg,
                })
                _logger.error('Mass message send failed: %s', error_msg)
                return False

        except Exception as e:
            self.write({
                'state': 'failed',
                'error_msg': str(e),
            })
            _logger.error('Mass message error: %s', e)
            return False

    def _prepare_message(self):
        """Prepare message body for WeChat API.

        :return: dict message body
        """
        self.ensure_one()

        # Filter by user
        filter_query = self._get_user_filter()

        msg_body = {
            'msgtype': self.msg_type,
        }

        if self.msg_type == 'text':
            msg_body['text'] = {'content': self.content}
        elif self.msg_type == 'image':
            msg_body['image'] = {'media_id': self.media_id}
        elif self.msg_type == 'voice':
            msg_body['voice'] = {'media_id': self.media_id}
        elif self.msg_type == 'video':
            msg_body['video'] = {
                'media_id': self.media_id,
                'title': self.title or '',
                'description': self.description or '',
            }
        elif self.msg_type == 'news':
            msg_body['mpnews'] = {'media_id': self.media_id}

        # Add filter
        msg_body.update(filter_query)

        return msg_body

    def _get_user_filter(self):
        """Get user filter for mass message.

        :return: dict filter parameters
        """
        if self.user_filter:
            try:
                # Parse domain filter
                import ast
                domain = ast.literal_eval(self.user_filter)
                # This would require additional logic to convert to WeChat filter
                return {}
            except Exception:
                pass

        # Send to all
        return {'filter': {'is_to_all': True}}

    def _get_access_token(self):
        """Get access token from company configuration.

        :return: str access_token or None
        """
        self.ensure_one()
        try:
            return self.company_id.sudo().wechat_access_token
        except Exception:
            return None

    def _schedule_cron(self):
        """Schedule cron job for scheduled sending."""
        # This would be implemented with ir.cron
        pass

    def action_retry(self):
        """Retry failed mass message."""
        self.ensure_one()
        if self.state == 'failed':
            self.write({'state': 'draft', 'error_msg': ''})
            return self.action_send()
        return False