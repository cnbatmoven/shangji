import type { TenderSource } from './types';

export function isAuthorizedAccountSource(source: TenderSource) {
  return source.access_mode === 'authorized_account' || source.auth_required;
}

export function isSourceLoginRequired(source: TenderSource) {
  return (
    isAuthorizedAccountSource(source) &&
    source.auth_status !== 'authorized' &&
    source.auth_status !== 'not_required'
  );
}

export function sourceConfigString(source: TenderSource, key: string) {
  const value = source.access_config?.[key];
  return typeof value === 'string' ? value : '';
}

export function sourceLoginUrl(source: TenderSource) {
  return sourceConfigString(source, 'portal_login_url') || source.base_url;
}

export function sourceVerificationUrl(source: TenderSource) {
  return sourceConfigString(source, 'portal_notice_url') || sourceConfigString(source, 'list_url') || source.base_url;
}

export function sourceAuthStatusLabel(source: TenderSource) {
  const status = source.auth_status || (source.auth_required ? 'pending_login' : 'not_required');
  if (status === 'authorized') return '已授权';
  if (status === 'waiting_login') return '等待登录';
  if (status === 'expired') return '已过期';
  if (status === 'revoked') return '已撤销';
  if (status === 'failed') return '校验失败';
  if (status === 'not_required') return '公开';
  return '待授权';
}

export function sourceAuthStatusColor(source: TenderSource) {
  const status = source.auth_status || (source.auth_required ? 'pending_login' : 'not_required');
  if (status === 'authorized') return 'green';
  if (status === 'waiting_login') return 'blue';
  if (status === 'expired' || status === 'failed') return 'orange';
  if (status === 'revoked') return 'red';
  if (status === 'not_required') return 'default';
  return 'gold';
}
