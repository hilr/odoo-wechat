# -*- coding: utf-8 -*-
{
    'name': 'WeChat Base',
    'version': '18.0.1.0.0',
    'depends': ['base'],
    'category': 'Communication',
    'summary': '微信公众平台/企业微信基础集成模块',
    'author': 'WeChat Team',
    'website': 'https://github.com/yourname/odoo-wechat',
    'license': 'LGPL-3',
    'auto_install': False,
    'data': [
        'security/wechat_base_security.xml',
        'data/ir_config_parameters.xml',
        'data/wechat_cron.xml',
        'views/res_company_form.xml',
        'views/res_company_list.xml',
    ],
    'installable': True,
    'application': False,
}