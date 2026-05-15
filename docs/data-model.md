# 标准字段

## 公告 Tender

| 字段 | 说明 |
| --- | --- |
| id | 系统 ID |
| source_id | 数据源 ID |
| source_name | 数据源名称 |
| source_url | 原始公告链接 |
| title | 公告标题 |
| announcement_type | 招标公告、采购公告、变更公告、中标公告、废标公告 |
| procurement_method | 公开招标、邀请招标、竞争性磋商、询价等 |
| buyer_name | 采购人/招标人 |
| agency_name | 招标代理机构 |
| region_code | 行政区划编码 |
| region_name | 地区名称 |
| industry_tags | 行业标签 |
| keywords | 命中关键词 |
| budget_amount | 预算或最高限价 |
| currency | 币种 |
| publish_time | 发布时间 |
| bid_deadline | 投标/响应截止时间 |
| status | 待报名、报名中、已截止、中标、废标 |
| raw_content | 原始正文 |
| normalized_text | 清洗后的正文 |
| content_hash | 内容哈希 |
| project_key | 项目去重指纹 |

## 数据源 TenderSource

| 字段 | 说明 |
| --- | --- |
| id | 系统 ID |
| name | 来源名称 |
| source_type | official、government、enterprise、agency、third_party |
| base_url | 首页或列表页地址 |
| region | 覆盖地区 |
| industry | 覆盖行业 |
| priority | 优先级 |
| status | active、paused、failed |
| auth_required | 是否需要授权账号 |
| crawl_interval_minutes | 采集间隔 |
| last_crawled_at | 最近采集时间 |
| failure_count | 连续失败次数 |
