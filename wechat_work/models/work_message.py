# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class WorkMessage(models.Model):
    """企业微信消息记录"""
    _name = 'wechat.work.message'
    _description = '企业微信消息'
    _order = 'create_date desc'

    company_id = fields.Many2one(
        'res.company', string='公司', required=True, index=True,
        default=lambda self: self.env.company,
    )
    msgid = fields.Char(
        string='消息ID', index=True,
        help='企业微信消息 ID'
    )
    msg_type = fields.Selection([
        ('text', '文本'),
        ('image', '图片'),
        ('voice', '语音'),
        ('video', '视频'),
        ('file', '文件'),
        ('textcard', '文本卡片'),
        ('news', '图文'),
        ('mpnews', '图文消息'),
        ('markdown', 'Markdown'),
    ], string='消息类型')
    content = fields.Text(string='消息内容')
    user_ids = fields.Many2many(
        'wechat.work.user', 'wechat_work_msg_user_rel',
        'message_id', 'user_id',
        string='接收成员',
    )
    department_ids = fields.Many2many(
        'wechat.work.department', 'wechat_work_msg_dept_rel',
        'message_id', 'department_id',
        string='接收部门',
    )
    tag_ids = fields.Many2many(
        'wechat.work.tag', 'wechat_work_msg_tag_rel',
        'message_id', 'tag_id',
        string='接收标签',
    )
    safe = fields.Selection([
        ('0', '保密消息'),
        ('1', '仅确认企业用户可查看'),
        ('2', '仅在企业内可见'),
    ], string='保密级别', default='0')
    agent_id = fields.Char(string='应用AgentID')
    state = fields.Selection([
        ('draft', '草稿'),
        ('sending', '发送中'),
        ('sent', '已发送'),
        ('failed', '发送失败'),
    ], string='状态', default='draft', index=True)
    sent_time = fields.Datetime(string='发送时间')
    error_msg = fields.Text(string='错误信息')
    stats_view = fields.Integer(
        string='查看数', help='已查看的成员数'
    )
    stats_red = fields.Integer(
        string='未读数', help='未查看的成员数'
    )

    def _send_message(self):
        """发送消息到企业微信"""
        self.ensure_one()

        try:
            from wechatpy.work import WeChatClient
            corp_id = self.env['ir.config_parameter'].sudo().get_param('wechat_work.corp_id')
            secret = self.env['ir.config_parameter'].sudo().get_param('wechat_work.corp_secret')

            if not corp_id or not secret:
                self.write({'state': 'failed', 'error_msg': '未配置 CorpID 或 Secret'})
                return False

            client = WeChatClient(corp_id, secret)

            # 构建收件人
            to_users = []
            to_departs = []
            to_tags = []

            if self.user_ids:
                to_users = self.user_ids.mapped('userid')
            if self.department_ids:
                to_departs = self.department_ids.mapped('department_id')
            if self.tag_ids:
                to_tags = self.tag_ids.mapped('tagid')

            # 构建消息内容
            agent_id = self.agent_id or self.env['ir.config_parameter'].sudo().get_param(
                'wechat_work.default_agent_id'
            )

            msg_data = {
                'msgtype': self.msg_type or 'text',
                'agentid': int(agent_id) if agent_id else None,
            }

            if self.msg_type == 'text':
                msg_data['text'] = {'content': self.content or ''}
            elif self.msg_type == 'markdown':
                msg_data['markdown'] = {'content': self.content or ''}
            elif self.msg_type == 'textcard':
                import json
                card_data = json.loads(self.content or '{}')
                msg_data['textcard'] = card_data

            # 发送
            if to_users:
                result = client.message.send_text(
                    agent_id=int(agent_id) if agent_id else None,
                    user_ids=to_users,
                    content=self.content or '',
                )
            elif to_departs:
                result = client.message.send_text(
                    agent_id=int(agent_id) if agent_id else None,
                    to_departments=to_departs,
                    content=self.content or '',
                )
            elif to_tags:
                result = client.message.send_text(
                    agent_id=int(agent_id) if agent_id else None,
                    to_tags=to_tags,
                    content=self.content or '',
                )
            else:
                self.write({'state': 'failed', 'error_msg': '未指定接收人'})
                return False

            self.write({
                'state': 'sent',
                'sent_time': fields.Datetime.now(),
                'msgid': str(result.get('msgid', '')),
            })
            return True

        except Exception as e:
            self.write({'state': 'failed', 'error_msg': str(e)})
            return False


class WorkMassMessage(models.Model):
    """企业微信群发消息"""
    _name = 'wechat.work.mass.message'
    _description = '企业微信群发消息'
    _order = 'create_date desc'

    company_id = fields.Many2one(
        'res.company', string='公司', required=True, index=True,
        default=lambda self: self.env.company,
    )
    name = fields.Char(string='名称', required=True)
    msg_type = fields.Selection([
        ('text', '文本'),
        ('image', '图片'),
        ('voice', '语音'),
        ('video', '视频'),
        ('news', '图文'),
        ('mpnews', '图文消息'),
    ], string='消息类型', default='text', required=True)
    content = fields.Text(string='消息内容')
    media_id = fields.Char(
        string='MediaID',
        help='图片/语音/视频的 media_id，需先通过素材接口上传'
    )
    send_type = fields.Selection([
        ('single', '个人消息'),
        ('group', '群发消息'),
    ], string='发送类型', default='single')
    filter_type = fields.Selection([
        ('all', '全部成员'),
        ('tag', '按标签'),
        ('department', '按部门'),
        ('user', '指定成员'),
    ], string='筛选方式', default='all')
    tag_ids = fields.Many2many(
        'wechat.work.tag',
        'wechat_work_mass_tag_rel',
        'mass_id', 'tag_id',
        string='目标标签',
    )
    department_ids = fields.Many2many(
        'wechat.work.department',
        'wechat_work_mass_dept_rel',
        'mass_id', 'department_id',
        string='目标部门',
    )
    user_ids = fields.Many2many(
        'wechat.work.user',
        'wechat_work_mass_user_rel',
        'mass_id', 'user_id',
        string='指定成员',
    )
    state = fields.Selection([
        ('draft', '草稿'),
        ('sending', '发送中'),
        ('sent', '已发送'),
        ('failed', '发送失败'),
    ], string='状态', default='draft', index=True)
    sent_count = fields.Integer(string='发送人数')
    create_date = fields.Datetime(string='创建时间', readonly=True)
    sent_date = fields.Datetime(string='发送时间')
    error_msg = fields.Text(string='错误信息')
    agent_id = fields.Char(string='应用AgentID')