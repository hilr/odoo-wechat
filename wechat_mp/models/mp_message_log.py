# -*- coding: utf-8 -*-

from odoo import fields, models


class MpMessageLog(models.Model):
    """Model extending base wechat.message for MP-specific fields.

    Stores additional fields specific to public account messages.
    """
    _name = 'wechat.mp.message.log'
    _description = '公众号消息日志'
    _inherit = 'wechat.message'
    _table = 'wechat_mp_message_log'

    # Extended fields for MP-specific data
    event_type = fields.Char(
        string='事件类型',
        size=64,
        index=True,
        help='事件类型，如 subscribe, unsubscribe, CLICK'
    )
    event_key = fields.Char(
        string='事件Key',
        size=256,
        help='事件Key，用于菜单点击或二维码扫描'
    )
    media_id = fields.Char(
        string='媒体ID',
        size=256,
        help='图片、语音、视频的media_id'
    )
    thumb_media_id = fields.Char(
        string='缩略图MediaID',
        size=256,
        help='视频消息的缩略图media_id'
    )
    location_x = fields.Float(
        string='纬度',
        digits=(10, 6),
        help='地理位置纬度'
    )
    location_y = fields.Float(
        string='经度',
        digits=(10, 6),
        help='地理位置经度'
    )
    scale = fields.Integer(
        string='地图缩放比例',
        help='地图缩放比例'
    )
    label = fields.Char(
        string='位置标签',
        size=256,
        help='位置上报时的信息'
    )
    title = fields.Char(
        string='链接标题',
        size=256,
        help='图文消息或链接的标题'
    )
    description = fields.Text(
        string='链接描述',
        help='图文消息或链接的描述'
    )
    url = fields.Char(
        string='链接地址',
        size=512,
        help='图文消息的链接地址'
    )
    format = fields.Char(
        string='语音格式',
        size=32,
        help='语音格式，如 amr/speex'
    )
    recognition = fields.Text(
        string='语音识别结果',
        help='语音识别结果'
    )
    precision = fields.Float(
        string='精度',
        digits=(10, 5),
        help='地理位置精度'
    )

    # User info (for quick reference)
    user_id = fields.Many2one(
        'wechat.mp.user',
        string='发送用户',
        ondelete='set null',
    )

    # Reply tracking
    reply_type = fields.Selection([
        ('text', '文本'),
        ('image', '图片'),
        ('voice', '语音'),
        ('video', '视频'),
        ('music', '音乐'),
        ('news', '图文'),
    ], string='回复类型')
    reply_content = fields.Text(string='回复内容')
    reply_media_id = fields.Char(string='回复媒体ID', size=256)

    # Additional metadata
    msg_uuid = fields.Char(
        string='消息UUID',
        size=64,
        index=True,
        help='用于追踪消息的全局唯一标识'
    )
    raw_xml = fields.Text(
        string='原始XML',
        help='原始的XML数据'
    )
    processed = fields.Boolean(
        string='已处理',
        default=False,
        index=True,
    )


class MpMessageEvent(models.Model):
    """Model for storing event messages separately for analytics."""
    _name = 'wechat.mp.message.event'
    _description = '公众号事件记录'

    company_id = fields.Many2one(
        'res.company',
        string='公司',
        required=True,
        index=True,
        ondelete='cascade',
    )
    event = fields.Char(
        string='事件类型',
        required=True,
        index=True,
    )
    event_key = fields.Char(
        string='事件Key',
        size=256,
    )
    from_user = fields.Char(
        string='发送者',
        size=64,
    )
    to_user = fields.Char(
        string='接收者',
        size=64,
    )
    create_date = fields.Datetime(
        string='时间',
        default=fields.Datetime.now,
        index=True,
    )

    # Event-specific data stored as JSON
    event_data = fields.Text(
        string='事件数据',
        help='JSON格式的事件数据'
    )

    # Processed status
    processed = fields.Boolean(
        string='已处理',
        default=False,
    )

    _order = 'create_date DESC'

    def action_replay(self):
        """Replay event processing."""
        self.ensure_one()
        self.write({'processed': False})
        # Trigger reprocessing
        return True