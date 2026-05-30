# -*- coding: utf-8 -*-

import json
import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

# Standard template configurations
STANDARD_TEMPLATES = [
    {
        'code': 'order_confirm',
        'name': '订单确认通知',
        'template_id': '',
        'description': '订单确认后发送，通知用户订单已收到',
        'data_schema': json.dumps({
            'first': {'value': '您的订单已确认', 'color': '#173177'},
            'keyword1': {'value': '', 'color': ''},  # 订单号
            'keyword2': {'value': '', 'color': ''},  # 订单金额
            'keyword3': {'value': '', 'color': ''},  # 商品信息
            'remark': {'value': '感谢您的购买，我们将尽快发货', 'color': '#999999'},
        }, ensure_ascii=False),
    },
    {
        'code': 'shipping_notice',
        'name': '发货通知',
        'template_id': '',
        'description': '商品发货后通知用户物流信息',
        'data_schema': json.dumps({
            'first': {'value': '您的订单已发货', 'color': '#173177'},
            'keyword1': {'value': '', 'color': ''},  # 物流公司
            'keyword2': {'value': '', 'color': ''},  # 快递单号
            'keyword3': {'value': '', 'color': ''},  # 发货时间
            'remark': {'value': '请保持手机畅通，方便快递员联系', 'color': '#999999'},
        }, ensure_ascii=False),
    },
    {
        'code': 'payment_success',
        'name': '支付成功通知',
        'template_id': '',
        'description': '支付成功后通知用户',
        'data_schema': json.dumps({
            'first': {'value': '您好，您的支付已成功', 'color': '#173177'},
            'keyword1': {'value': '', 'color': ''},  # 订单编号
            'keyword2': {'value': '', 'color': ''},  # 支付金额
            'keyword3': {'value': '', 'color': ''},  # 支付方式
            'keyword4': {'value': '', 'color': ''},  # 支付时间
            'remark': {'value': '如有疑问请联系客服', 'color': '#999999'},
        }, ensure_ascii=False),
    },
    {
        'code': 'refund_notice',
        'name': '退款通知',
        'template_id': '',
        'description': '退款处理后通知用户',
        'data_schema': json.dumps({
            'first': {'value': '您好，您的退款申请已处理', 'color': '#173177'},
            'keyword1': {'value': '', 'color': ''},  # 退款金额
            'keyword2': {'value': '', 'color': ''},  # 退款方式
            'keyword3': {'value': '', 'color': ''},  # 退款时间
            'remark': {'value': '退款将在1-7个工作日内到账', 'color': '#999999'},
        }, ensure_ascii=False),
    },
    {
        'code': 'member_upgrade',
        'name': '会员升级通知',
        'template_id': '',
        'description': '会员等级提升后通知用户',
        'data_schema': json.dumps({
            'first': {'value': '恭喜您成为我们的尊贵会员', 'color': '#173177'},
            'keyword1': {'value': '', 'color': ''},  # 原会员等级
            'keyword2': {'value': '', 'color': ''},  # 新会员等级
            'keyword3': {'value': '', 'color': ''},  # 升级时间
            'remark': {'value': '感谢您的支持，祝您购物愉快', 'color': '#999999'},
        }, ensure_ascii=False),
    },
    {
        'code': 'points_change',
        'name': '积分变动通知',
        'template_id': '',
        'description': '会员积分变化后通知用户',
        'data_schema': json.dumps({
            'first': {'value': '您好，您的积分有变动', 'color': '#173177'},
            'keyword1': {'value': '', 'color': ''},  # 变动类型
            'keyword2': {'value': '', 'color': ''},  # 变动积分
            'keyword3': {'value': '', 'color': ''},  # 当前积分
            'keyword4': {'value': '', 'color': ''},  # 变动时间
            'remark': {'value': '积分可在商城兑换礼品', 'color': '#999999'},
        }, ensure_ascii=False),
    },
    {
        'code': 'appointment_reminder',
        'name': '预约提醒',
        'template_id': '',
        'description': '预约服务前提醒用户',
        'data_schema': json.dumps({
            'first': {'value': '您好，您有一个预约即将到来', 'color': '#173177'},
            'keyword1': {'value': '', 'color': ''},  # 预约项目
            'keyword2': {'value': '', 'color': ''},  # 预约时间
            'keyword3': {'value': '', 'color': ''},  # 预约地点
            'remark': {'value': '如有变动请提前联系我们', 'color': '#999999'},
        }, ensure_ascii=False),
    },
]


class MpTemplateMessage(models.Model):
    """Model for template messages configuration.

    Manages template message IDs and data schemas for sending
    template notifications to users.
    """
    _name = 'wechat.mp.template.message'
    _description = '公众号模板消息'
    _order = 'name'

    name = fields.Char(
        string='模板名称',
        required=True,
        index=True,
    )
    code = fields.Char(
        string='模板代码',
        size=64,
        index=True,
        help='程序化使用的代码，如 order_confirm'
    )
    template_id = fields.Char(
        string='微信模板ID',
        required=True,
        index=True,
        help='从微信公众平台获取的模板ID'
    )
    company_id = fields.Many2one(
        'res.company',
        string='公司',
        required=True,
        index=True,
        ondelete='cascade',
    )
    data_schema = fields.Text(
        string='数据格式',
        default='{}',
        help='模板消息数据格式，JSON格式'
    )
    description = fields.Text(
        string='描述',
        help='模板消息的用途说明'
    )
    primary_color = fields.Char(
        string='主题色',
        size=16,
        default='#173177',
        help='模板消息的主题色'
    )
    active = fields.Boolean(
        string='启用',
        default=True,
    )

    # Usage tracking
    send_count = fields.Integer(
        string='发送次数',
        readonly=True,
        default=0,
    )
    last_send_time = fields.Datetime(
        string='最后发送时间',
        readonly=True,
    )

    _sql_constraints = [
        ('code_company_uniq', 'unique(code, company_id)',
         '同一公司内模板代码不能重复'),
        ('template_id_company_uniq', 'unique(template_id, company_id)',
         '同一公司内模板ID不能重复'),
    ]

    @api.model
    def create_standard_templates(self, company_id):
        """Create standard templates for a company.

        :param company_id: int company ID
        :return: created template records
        """
        templates = []
        for tmpl in STANDARD_TEMPLATES:
            vals = {
                'name': tmpl['name'],
                'code': tmpl['code'],
                'template_id': tmpl['template_id'],
                'company_id': company_id,
                'data_schema': tmpl['data_schema'],
                'description': tmpl['description'],
            }
            existing = self.search([
                ('code', '=', tmpl['code']),
                ('company_id', '=', company_id),
            ])
            if not existing:
                templates.append(self.create(vals))

        return templates

    def send_template_message(self, openid, data, url=''):
        """Send template message to user.

        :param openid: str user openid
        :param data: dict template data
        :param url: str click-through URL (optional)
        :return: bool success
        """
        self.ensure_one()

        try:
            # Get access token from company
            company = self.company_id
            access_token = self._get_access_token(company)

            if not access_token:
                _logger.error('Failed to get access token for company %s', company.id)
                return False

            # Prepare message
            msg_data = {
                'touser': openid,
                'template_id': self.template_id,
                'data': data,
            }
            if url:
                msg_data['url'] = url

            # Send via WeChat API
            import requests
            api_url = f'https://api.weixin.qq.com/cgi-bin/message/template/send?access_token={access_token}'
            response = requests.post(api_url, json=msg_data, timeout=10)
            result = response.json()

            if result.get('errcode') == 0:
                # Update stats
                self.write({
                    'send_count': self.send_count + 1,
                    'last_send_time': fields.Datetime.now(),
                })
                return True
            else:
                _logger.error('Template message send failed: %s', result)
                return False

        except Exception as e:
            _logger.error('Error sending template message: %s', e)
            return False

    def _get_access_token(self, company):
        """Get access token from company configuration.

        :param company: res.company record
        :return: str access_token or None
        """
        # Try to get from wechat_base configuration
        try:
            return company.sudo().wechat_access_token
        except Exception:
            return None

    def get_data_schema_dict(self):
        """Get data schema as Python dict.

        :return: dict data schema
        """
        self.ensure_one()
        try:
            return json.loads(self.data_schema)
        except json.JSONDecodeError:
            return {}