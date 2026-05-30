# -*- coding: utf-8 -*-

import logging
import re

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class MpMessageRule(models.Model):
    """Model for WeChat public account auto-reply rules.

    Supports keyword-based auto-reply with exact or fuzzy matching.
    """
    _name = 'wechat.mp.message.rule'
    _description = '公众号关键字自动回复规则'
    _order = 'sequence, id'

    name = fields.Char(
        string='规则名称',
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
    keyword = fields.Char(
        string='关键字',
        required=True,
        index=True,
        help='触发自动回复的关键字'
    )
    match_type = fields.Selection([
        ('exact', '精确匹配'),
        ('fuzzy', '模糊匹配'),
        ('regex', '正则匹配'),
    ], string='匹配方式', default='exact', required=True)
    reply_type = fields.Selection([
        ('text', '文本消息'),
        ('image', '图片消息'),
        ('voice', '语音消息'),
        ('video', '视频消息'),
        ('music', '音乐消息'),
        ('news', '图文消息'),
    ], string='回复类型', default='text', required=True)
    reply_content = fields.Text(
        string='回复内容',
        help='回复的内容。文本直接填写；图片/语音/视频填写media_id'
    )
    media_id = fields.Char(
        string='媒体ID',
        size=256,
        help='图片、语音、视频的media_id'
    )
    title = fields.Char(
        string='标题',
        size=256,
        help='图文消息的标题'
    )
    description = fields.Text(
        string='描述',
        help='图文消息的描述'
    )
    url = fields.Char(
        string='链接地址',
        size=512,
        help='图文消息的链接地址'
    )
    thumb_media_id = fields.Char(
        string='缩略图media_id',
        size=256,
        help='图文消息的缩略图media_id'
    )
    sequence = fields.Integer(
        string='优先级',
        default=0,
        help='数值越小优先级越高，匹配到后不再继续匹配'
    )
    active = fields.Boolean(
        string='启用',
        default=True,
        index=True,
    )
    reply_count = fields.Integer(
        string='回复次数',
        readonly=True,
        default=0,
        help='该规则被触发的次数'
    )
    last_trigger_time = fields.Datetime(
        string='最后触发时间',
        readonly=True,
    )

    _sql_constraints = [
        ('keyword_company_uniq', 'unique(keyword, match_type, company_id)',
         '相同公司和匹配方式下关键字不能重复'),
    ]

    @api.model
    def match_keyword(self, company_id, keyword):
        """Match a keyword against all active rules for a company.

        :param company_id: int company ID
        :param keyword: str keyword to match
        :return: matched rule record or None
        """
        # Get all active rules ordered by sequence
        domain = [
            ('company_id', '=', company_id),
            ('active', '=', True),
        ]
        rules = self.search(domain, order='sequence asc')

        for rule in rules:
            if self._match_rule(rule, keyword):
                # Update stats
                rule.write({
                    'reply_count': rule.reply_count + 1,
                    'last_trigger_time': fields.Datetime.now(),
                })
                return rule

        return None

    def _match_rule(self, rule, keyword):
        """Check if keyword matches the rule.

        :param rule: recordset of wechat.mp.message.rule
        :param keyword: str keyword to match
        :return: bool
        """
        if rule.match_type == 'exact':
            return keyword == rule.keyword
        elif rule.match_type == 'fuzzy':
            return rule.keyword in keyword
        elif rule.match_type == 'regex':
            try:
                pattern = re.compile(rule.keyword)
                return pattern.search(keyword) is not None
            except re.error:
                _logger.warning('Invalid regex pattern: %s', rule.keyword)
                return False
        return False

    def get_reply_data(self):
        """Get reply data for the matched rule.

        :return: dict reply data for WeChat API
        """
        self.ensure_one()

        if self.reply_type == 'text':
            return {'msg_type': 'text', 'content': self.reply_content}
        elif self.reply_type == 'image':
            return {'msg_type': 'image', 'media_id': self.media_id}
        elif self.reply_type == 'voice':
            return {'msg_type': 'voice', 'media_id': self.media_id}
        elif self.reply_type == 'video':
            return {
                'msg_type': 'video',
                'media_id': self.media_id,
                'title': self.title or '',
                'description': self.description or '',
            }
        elif self.reply_type == 'music':
            return {
                'msg_type': 'music',
                'title': self.title or '',
                'description': self.description or '',
                'music_url': self.url or '',
                'hq_music_url': self.url or '',
                'thumb_media_id': self.thumb_media_id or '',
            }
        elif self.reply_type == 'news':
            articles = [{
                'title': self.title or '',
                'description': self.description or '',
                'url': self.url or '',
                'picurl': self.media_id or '',  # picurl uses media_id for external image
            }]
            return {'msg_type': 'news', 'articles': articles}

        return {'msg_type': 'text', 'content': ''}


class MpAutoReplyDefault(models.Model):
    """Model for default auto-reply when no keyword matches.

    This provides a fallback reply for any text message.
    """
    _name = 'wechat.mp.auto.reply.default'
    _description = '公众号默认自动回复'

    company_id = fields.Many2one(
        'res.company',
        string='公司',
        required=True,
        index=True,
        ondelete='cascade',
    )
    reply_type = fields.Selection([
        ('text', '文本消息'),
        ('image', '图片消息'),
        ('news', '图文消息'),
    ], string='回复类型', default='text', required=True)
    reply_content = fields.Text(string='回复内容')
    media_id = fields.Char(string='媒体ID', size=256)
    title = fields.Char(string='标题', size=256)
    description = fields.Text(string='描述')
    url = fields.Char(string='链接', size=512)
    active = fields.Boolean(string='启用', default=True)

    _sql_constraints = [
        ('company_uniq', 'unique(company_id)', '每个公司只能有一个默认回复'),
    ]

    def get_reply_data(self):
        """Get reply data for default auto-reply.

        :return: dict reply data
        """
        self.ensure_one()

        if self.reply_type == 'text':
            return {'msg_type': 'text', 'content': self.reply_content}
        elif self.reply_type == 'image':
            return {'msg_type': 'image', 'media_id': self.media_id}
        elif self.reply_type == 'news':
            articles = [{
                'title': self.title or '',
                'description': self.description or '',
                'url': self.url or '',
                'picurl': self.media_id or '',
            }]
            return {'msg_type': 'news', 'articles': articles}

        return {'msg_type': 'text', 'content': ''}


class MpSubscribeReply(models.Model):
    """Model for subscribe (关注) auto-reply messages."""
    _name = 'wechat.mp.subscribe.reply'
    _description = '公众号关注回复'

    company_id = fields.Many2one(
        'res.company',
        string='公司',
        required=True,
        index=True,
        ondelete='cascade',
    )
    reply_type = fields.Selection([
        ('text', '文本消息'),
        ('image', '图片消息'),
        ('news', '图文消息'),
    ], string='回复类型', default='text', required=True)
    reply_content = fields.Text(string='回复内容')
    media_id = fields.Char(string='媒体ID', size=256)
    title = fields.Char(string='标题', size=256)
    description = fields.Text(string='描述')
    url = fields.Char(string='链接', size=512)
    active = fields.Boolean(string='启用', default=True)

    _sql_constraints = [
        ('company_uniq', 'unique(company_id)', '每个公司只能有一个关注回复'),
    ]