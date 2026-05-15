# 字段标准

版本：MVP 定版草案  
目标：统一采集、入库、检索、展示和后续订阅推送的数据口径。  
原则：原始数据可追溯，结构化字段可重算，所有页面展示必须保留原始来源链接。

## 字段分层

| 层级 | 表/对象 | 说明 |
| --- | --- | --- |
| 数据源层 | tender_sources | 管理来源、采集频率、授权状态和健康状态 |
| 原始公告层 | raw_tenders | 保存原始 HTML、正文、附件和抓取日志，后续可补建 |
| 标准公告层 | tenders | 业务检索和展示的主表，MVP 已建模 |
| 附件层 | tender_attachments | 招标文件、PDF、Word、Excel、图片等，后续补建 |
| 项目事件层 | tender_events | 变更、澄清、中标、废标等时间线，后续补建 |
| 订阅层 | subscriptions | 内部关键词订阅和推送规则，后续补建 |

## tender_sources 数据源表

| 字段 | 类型 | 必填 | 示例 | 说明 |
| --- | --- | --- | --- | --- |
| id | string/uuid | 是 | source_uuid | 系统生成 |
| name | string | 是 | 中国政府采购网 | 来源唯一名称 |
| source_type | enum | 是 | government | official、government、enterprise、agency、industry、third_party、commercial_lead、partner_portal、media_account、manual |
| base_url | string | 是 | https://www.ccgp.gov.cn/ | 入口地址 |
| region | string | 否 | 全国 | 覆盖区域 |
| industry | string | 否 | 信息化 | 覆盖行业 |
| priority | int | 是 | 1 | 1 最高，10 最低 |
| status | enum | 是 | active | active、paused、failed、pending_auth |
| auth_required | bool | 是 | false | 是否需要授权账号 |
| auth_basis | string | 否 | 供应商账号授权 | 后续字段，登录/商业源必填 |
| crawl_interval_minutes | int | 是 | 120 | 采集间隔 |
| last_crawled_at | datetime | 否 | 2026-05-09T10:00:00+08:00 | 最近采集时间 |
| failure_count | int | 是 | 0 | 连续失败次数 |
| notes | text | 否 | 页面结构稳定 | 维护备注 |
| created_at | datetime | 是 | 系统生成 | 创建时间 |
| updated_at | datetime | 是 | 系统生成 | 更新时间 |

## tenders 标准公告表

| 字段 | 类型 | 必填 | 示例 | 说明 |
| --- | --- | --- | --- | --- |
| id | string/uuid | 是 | tender_uuid | 系统生成 |
| source_id | string/uuid | 是 | source_uuid | 关联数据源 |
| source_name | string | 是 | 中国政府采购网 | 冗余来源名，便于展示 |
| source_url | string | 是 | https://... | 原始公告 URL |
| title | string | 是 | 某系统建设项目招标公告 | 公告标题 |
| announcement_type | enum | 是 | 招标公告 | 采购意向、招标公告、采购公告、变更公告、中标候选人、中标公告、废标公告 |
| procurement_method | enum | 否 | 公开招标 | 公开招标、邀请招标、竞争性磋商、竞争性谈判、询价、比选、单一来源、框架协议 |
| buyer_name | string | 否 | 某集团有限公司 | 采购人/招标人 |
| agency_name | string | 否 | 某招标代理有限公司 | 招标代理机构 |
| region_code | string | 否 | 310000 | 行政区划编码 |
| region_name | string | 否 | 上海市 | 展示地区 |
| industry_tags | json array | 是 | ["信息化"] | 行业标签，默认空数组 |
| keywords | json array | 是 | ["数据中台"] | 命中关键词，默认空数组 |
| budget_amount | decimal | 否 | 5000000.00 | 预算/最高限价，单位为元 |
| currency | string | 是 | CNY | 默认 CNY |
| publish_time | datetime | 否 | 2026-05-09T10:00:00+08:00 | 公告发布时间 |
| bid_deadline | datetime | 否 | 2026-05-30T09:30:00+08:00 | 投标/响应截止时间 |
| status | enum | 是 | 报名中 | unknown、待报名、报名中、已截止、中标、废标 |
| raw_content | text | 否 | 原始正文 | 原始正文或 HTML 转文本 |
| normalized_text | text | 否 | 清洗后正文 | 用于检索和摘要 |
| content_hash | string | 是 | sha256 | 正文哈希，用于变更识别 |
| project_key | string | 是 | sha1 | 项目去重指纹 |
| created_at | datetime | 是 | 系统生成 | 入库时间 |
| updated_at | datetime | 是 | 系统生成 | 更新时间 |

## raw_tenders 原始公告层

MVP 可以先不建独立表，但采集器必须按此对象返回，方便后续扩展。

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| source_id | string | 是 | 数据源 ID |
| source_name | string | 是 | 数据源名称 |
| source_url | string | 是 | 原始详情页 URL |
| list_url | string | 否 | 来源列表页 URL |
| title | string | 是 | 标题 |
| raw_html | text | 否 | 详情页 HTML |
| raw_content | text | 否 | 提取正文 |
| attachments | array | 否 | 附件 URL 列表 |
| fetched_at | datetime | 是 | 抓取时间 |
| fetch_status | enum | 是 | success、failed、skipped |
| error_message | text | 否 | 抓取或解析错误 |

## tender_attachments 附件表

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| id | string/uuid | 是 | 系统生成 |
| tender_id | string/uuid | 是 | 关联公告 |
| source_url | string | 是 | 原始附件 URL |
| file_name | string | 否 | 文件名 |
| file_type | string | 否 | pdf、docx、xlsx、jpg 等 |
| storage_path | string | 否 | MinIO/对象存储路径 |
| file_hash | string | 否 | 附件哈希 |
| ocr_text | text | 否 | OCR 或解析正文 |
| created_at | datetime | 是 | 入库时间 |

## tender_events 项目事件表

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| id | string/uuid | 是 | 系统生成 |
| tender_id | string/uuid | 是 | 主公告 ID |
| project_key | string | 是 | 项目指纹 |
| event_type | enum | 是 | 发布、变更、澄清、中标候选人、中标、废标 |
| event_title | string | 是 | 事件标题 |
| event_time | datetime | 否 | 发布时间 |
| source_url | string | 是 | 原始链接 |
| content_hash | string | 是 | 事件正文哈希 |

## subscriptions 订阅规则表

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| id | string/uuid | 是 | 系统生成 |
| name | string | 是 | 规则名称 |
| owner_department | string | 是 | 所属部门 |
| owner_user | string | 否 | 负责人 |
| keywords | json array | 是 | 关键词组 |
| excluded_keywords | json array | 否 | 排除词 |
| regions | json array | 否 | 地区范围 |
| source_types | json array | 否 | 来源类型 |
| announcement_types | json array | 否 | 公告类型 |
| min_budget_amount | decimal | 否 | 最低金额 |
| channels | json array | 是 | 企微、钉钉、飞书、邮件 |
| status | enum | 是 | active、paused |
| created_at | datetime | 是 | 创建时间 |

## 枚举口径

| 枚举 | 值 |
| --- | --- |
| source_type | official、government、enterprise、agency、industry、third_party、commercial_lead、partner_portal、media_account、manual |
| announcement_type | 采购意向、招标公告、采购公告、资格预审、变更公告、澄清公告、中标候选人、中标公告、成交公告、废标公告、其他 |
| procurement_method | 公开招标、邀请招标、竞争性磋商、竞争性谈判、询价、比选、单一来源、框架协议、其他 |
| status | unknown、待报名、报名中、已截止、中标、废标 |

## 去重规则

MVP 使用两级去重：

1. 来源内唯一：`source_id + source_url`。
2. 跨来源项目合并：`title + buyer_name + publish_date` 标准化后生成 `project_key`。

后续增强：

1. 标题相似度。
2. 采购人别名库。
3. 金额、地区、截止时间辅助判断。
4. 大模型或向量相似度人工复核。

## 展示规则

1. 列表页必须展示标题、采购人、地区、公告类型、来源、发布时间、截止时间、状态。
2. 详情页必须展示原始链接，并提示“以原公告为准”。
3. 登录/授权后台来源的信息只允许授权部门查看。
4. 手机号、邮箱等联系方式后续按权限脱敏展示。
