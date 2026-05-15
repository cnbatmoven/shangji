import type { ReactNode } from 'react';
import React from 'react';
import { Tag } from 'antd';

export const sourceTypeOptions = [
  { value: 'government', label: '官方公开源 / 政府采购', group: '官方公开源', color: 'green' },
  { value: 'official', label: '官方公开源 / 公共平台', group: '官方公开源', color: 'green' },
  { value: 'third_party', label: '商业平台 / 标讯数据', group: '商业平台', color: 'gold' },
  { value: 'commercial_lead', label: '商业平台 / 营销RFP', group: '商业平台', color: 'gold' },
  { value: 'media_account', label: '媒体账号 / 微信公众号', group: '媒体账号', color: 'cyan' },
  { value: 'partner_portal', label: '合作企业后台', group: '合作企业后台', color: 'blue' },
  { value: 'enterprise', label: '企业采购平台', group: '合作企业后台', color: 'blue' },
  { value: 'agency', label: '招标代理', group: '其他补充源', color: 'default' },
  { value: 'manual', label: '人工补录', group: '其他补充源', color: 'default' },
];

export const accessModeOptions = [
  {
    value: 'public_web',
    label: '公开页',
    description: '公开页面或公开搜索接口，不需要登录或授权。',
    color: 'green',
  },
  {
    value: 'email_subscription',
    label: '邮件订阅',
    description: '企业后台或采购平台推送到授权邮箱后解析。',
    color: 'blue',
  },
  {
    value: 'file_import',
    label: '文件导入',
    description: 'CSV、Excel、PDF 或后台导出文件导入。',
    color: 'purple',
  },
  {
    value: 'authorized_account',
    label: '授权账号',
    description: '使用客户或供应商授权账号访问可见公告。',
    color: 'gold',
  },
];

export function sourceTypeMeta(value?: string) {
  return sourceTypeOptions.find((item) => item.value === value) || {
    value: value || 'unknown',
    label: value || '未知来源',
    group: '其他补充源',
    color: 'default',
  };
}

export function renderSourceTypeTag(value?: string): ReactNode {
  const meta = sourceTypeMeta(value);
  return React.createElement(Tag, { color: meta.color }, meta.label);
}

export function accessModeMeta(value?: string) {
  return accessModeOptions.find((item) => item.value === value) || {
    value: value || 'unknown',
    label: value || '未知模式',
    description: '未登记的接入模式',
    color: 'default',
  };
}

export function renderAccessModeTag(value?: string): ReactNode {
  const meta = accessModeMeta(value);
  return React.createElement(Tag, { color: meta.color }, meta.label);
}
