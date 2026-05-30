=======================
WeChat Public Account
=======================

.. contents::
   :depth: 3

概述
====

微信公众号模块 (wechat_mp) 是 Odoo 微信生态集成套件的核心组件之一，专门用于实现与微信公众号（订阅号/服务号）的深度集成。该模块提供了消息接收与自动回复、关键字匹配回复、自定义菜单管理、模板消息发送、群发消息以及用户管理等功能。通过该模块，管理员可以在 Odoo 后台统一管理公众号的各项运营功能，实现自动化客服和精准营销。

功能列表
========

消息处理
--------

- 接收并处理用户发送的各种消息类型（文本、图片、语音、视频、位置、链接）
- 事件消息处理（关注、取消关注、菜单点击、二维码扫描、位置上报等）
- 自动存储消息记录便于查询和统计

关键字自动回复
--------------

- 支持精确匹配、模糊匹配、正则匹配三种关键字匹配方式
- 支持多种回复类型（文本、图片、语音、视频、音乐、图文）
- 可设置规则优先级，按顺序匹配
- 统计规则触发次数和最后触发时间

自定义菜单
----------

- 支持完整的微信自定义菜单功能
- 支持多种按钮类型：跳转网页、点击事件、小程序、扫码等
- 可视化菜单编辑，支持树形结构
- 一键同步到微信服务器

模板消息
--------

- 管理从微信公众平台获取的模板消息
- 预设常用模板（订单确认、发货通知、支付成功等）
- 通过 API 发送模板消息给用户
- 统计发送次数和最后发送时间

群发消息
--------

- 支持向所有关注用户或筛选用户群发消息
- 支持多种消息类型（文本、图片、语音、视频、图文）
- 支持定时发送
- 追踪发送状态和打开/点击统计

用户管理
--------

- 自动创建/更新用户记录（关注时创建，取消关注时更新状态）
- 同步用户基本信息（昵称、头像、性别、语言等）
- 管理用户标签和分组
- 记录用户场景二维码参数

安装
====

前提条件
--------

1. 已安装 wechat_base 模块
2. Python 环境已安装必要依赖::

    pip install wechatpy qrcode pillow cryptography requests

安装步骤
--------

1. 复制 wechat_mp 目录到 Odoo addons 路径
2. 在 Odoo 中进入「应用」菜单
3. 搜索「wechat_mp」或「公众号」
4. 点击「安装」按钮

配置
====

基本配置
--------

1. 进入「设置」→「公司」选择要配置的公司
2. 填写微信公众号的 AppID 和 AppSecret
3. 配置 Token 和 EncodingAESKey（消息加解密使用）

微信后台配置
------------

1. 登录微信公众平台 mp.weixin.qq.com
2. 进入「设置与开发」→「基本配置」
3. 填写服务器配置：

   - URL: ``https://你的Odoo域名/wechat/mp/webhook/<company_id>``
   - Token: 与 Odoo 配置中的 Token 一致
   - 消息加解密方式: 推荐选择「安全模式」
   - EncodingAESKey: 点击随机生成后填入 Odoo 配置

4. 点击「启用」完成配置

公众号设置
----------

进入「设置」→「微信配置」→「公众号设置」进行详细配置：

- 自动回复开关
- 关键字回复开关
- 菜单开关
- 模板消息开关
- 默认模板ID

使用指南
========

创建关键字回复规则
------------------

1. 进入「营销」→「关键字回复」
2. 点击「创建」按钮
3. 填写规则信息：

   - 规则名称：便于识别的名称
   - 关键字：用户发送的触发词
   - 匹配方式：精确/模糊/正则
   - 回复类型：选择要回复的消息类型
   - 回复内容：填写回复内容

4. 设置优先级和启用状态
5. 保存规则

配置自定义菜单
---------------

1. 进入「营销」→「自定义菜单」
2. 点击要配置的菜单或创建新菜单
3. 添加菜单按钮：

   - 一级菜单：最多3个
   - 二级菜单：每个一级菜单下最多5个

4. 设置按钮属性：

   - 跳转网页：填写URL
   - 点击事件：填写Key
   - 小程序：填写AppID和页面路径
   - 扫码等：填写Key

5. 点击「同步到微信」按钮

发送模板消息
------------

1. 先在微信公众平台获取模板ID
2. 进入「营销」→「模板消息」
3. 创建模板配置，填写模板ID
4. 通过 API 发送::

    POST /api/wechat/mp/send
    {
        "company_id": 1,
        "openid": "用户OpenID",
        "template_id": "模板ID",
        "data": {...},
        "url": "点击跳转URL"
    }

创建群发消息
-------------

1. 进入「营销」→「群发消息」
2. 点击「创建」按钮
3. 填写消息内容
4. 设置发送时间（可选）
5. 点击「发送」或「计划发送」

API 接口
=======

REST API 端点
-------------

模板消息发送
~~~~~~~~~~~~

::

    POST /api/wechat/mp/send

    Request Body:
    {
        "company_id": 1,
        "openid": "user_openid",
        "template_id": "template_id",
        "data": {
            "first": {"value": "您好", "color": "#173177"},
            "keyword1": {"value": "内容", "color": ""}
        },
        "url": "https://example.com"
    }

    Response:
    {"success": true, "msgid": "msg_id"}

获取用户列表
~~~~~~~~~~~~

::

    GET /api/wechat/mp/users?company_id=1&offset=0&limit=100

    Response:
    {"success": true, "total": 1000, "openids": [...], "users": [...]}

同步菜单到微信
~~~~~~~~~~~~~~

::

    POST /api/wechat/mp/menu/push

    Request Body:
    {"company_id": 1}

    Response:
    {"success": true}

获取菜单配置
~~~~~~~~~~~~

::

    GET /api/wechat/mp/menu/get?company_id=1

    Response:
    {"success": true, "menu": {...}}

删除菜单
~~~~~~~~

::

    POST /api/wechat/mp/menu/delete

    Request Body:
    {"company_id": 1}

    Response:
    {"success": true}

获取用户信息
~~~~~~~~~~~~

::

    GET /api/wechat/mp/user/{openid}?company_id=1

    Response:
    {"success": true, "user": {...}}

创建二维码
~~~~~~~~~~

::

    POST /api/wechat/mp/qrcode

    Request Body:
    {"company_id": 1, "scene_str": "scene_string", "expire_seconds": 2592000}

    Response:
    {"success": true, "ticket": "ticket", "url": "...", "qrcode_url": "..."}

上传媒体文件
~~~~~~~~~~~~

::

    POST /api/wechat/mp/media/upload

    Request Body:
    {"company_id": 1, "media_type": "image", "file_data": "base64...", "filename": "test.jpg"}

    Response:
    {"success": true, "media_id": "media_id"}

Webhooks
--------

公众号回调
~~~~~~~~~~

::

    GET /wechat/mp/webhook/<company_id>
        - URL 验证接口

    POST /wechat/mp/webhook/<company_id>
        - 接收微信服务器推送的消息和事件

数据模型
========

wechat.mp.message.rule
----------------------

关键字自动回复规则

- name: 规则名称
- company_id: 所属公司
- keyword: 触发关键字
- match_type: 匹配方式 (exact/fuzzy/regex)
- reply_type: 回复类型 (text/image/voice/video/music/news)
- reply_content: 回复内容
- sequence: 优先级
- active: 是否启用
- reply_count: 触发次数
- last_trigger_time: 最后触发时间

wechat.mp.menu
--------------

自定义菜单

- name: 菜单名称
- company_id: 所属公司
- menu_json: 菜单JSON格式
- sync_status: 同步状态
- last_sync_time: 最后同步时间
- menu_buttons: 菜单按钮关系

wechat.mp.template.message
--------------------------

模板消息配置

- name: 模板名称
- code: 模板代码
- template_id: 微信模板ID
- company_id: 所属公司
- data_schema: 数据格式
- primary_color: 主题色
- send_count: 发送次数
- last_send_time: 最后发送时间

wechat.mp.mass.message
----------------------

群发消息

- name: 消息名称
- company_id: 所属公司
- msg_type: 消息类型
- content: 消息内容
- scheduled_date: 计划发送时间
- state: 状态
- stats_total/sent/open/clicks: 统计

wechat.mp.user
--------------

公众号用户（继承 wechat.user.mixin）

- company_id: 所属公司
- group_id: 用户组ID
- subscribe_scene: 关注场景
- qr_scene/qr_scene_str: 场景二维码参数
- tag_ids: 用户标签
- message_count: 消息数

wechat.mp.message.log
---------------------

消息日志（继承 wechat.message）

- event_type: 事件类型
- event_key: 事件Key
- location_x/y: 位置信息
- user_id: 关联用户
- processed: 处理状态

安全注意事项
============

1. Token 和 AESKey 是敏感信息，请妥善保管
2. 生产环境必须使用 HTTPS
3. 回调地址需要使用已备案的域名
4. 定期检查日志记录，及时发现异常请求

常见问题
========

Q: 如何获取模板消息ID？
-----------------------

登录微信公众平台，进入「功能」→「模板消息」，选择需要的行业后，点击「添加模板」申请模板。审核通过后即可获得模板ID。

Q: 消息接收不到怎么办？
-----------------------

1. 检查服务器是否使用 HTTPS
2. 确认回调地址配置正确
3. 检查 Token 和 AESKey 是否与微信后台一致
4. 查看 Odoo 日志中的错误信息

Q: 菜单同步失败如何处理？
-------------------------

1. 检查 AppID 和 AppSecret 是否正确
2. 确认 AccessToken 是否有效（可尝试刷新）
3. 查看同步状态和错误信息
4. 检查菜单JSON格式是否正确

依赖
====

- wechat_base (必需)
- Python: wechatpy>=1.8, requests, qrcode, Pillow, cryptography
- Odoo: 18.0

License
=======

LGPL-3