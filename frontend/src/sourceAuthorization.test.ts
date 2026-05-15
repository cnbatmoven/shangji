import { describe, expect, it } from 'vitest';

import {
  isAuthorizedAccountSource,
  isSourceLoginRequired,
  sourceAuthStatusLabel,
  sourceLoginUrl,
  sourceVerificationUrl,
} from './sourceAuthorization';
import type { TenderSource } from './types';

function source(overrides: Partial<TenderSource> = {}): TenderSource {
  return {
    id: 'source-1',
    name: '授权平台',
    source_type: 'commercial',
    access_mode: 'authorized_account',
    access_config: {},
    base_url: 'https://portal.example.com',
    priority: 5,
    status: 'active',
    auth_required: true,
    auth_status: 'pending_login',
    compliance_status: 'confirmed',
    crawl_interval_minutes: 240,
    failure_count: 0,
    created_at: '2026-05-13T00:00:00Z',
    updated_at: '2026-05-13T00:00:00Z',
    ...overrides,
  };
}

describe('source authorization helpers', () => {
  it('detects login-gated sources by access mode or auth flag', () => {
    expect(isAuthorizedAccountSource(source())).toBe(true);
    expect(isAuthorizedAccountSource(source({ access_mode: 'public_web', auth_required: true }))).toBe(true);
    expect(isAuthorizedAccountSource(source({ access_mode: 'public_web', auth_required: false }))).toBe(false);
  });

  it('only asks for login when authorization is not already complete', () => {
    expect(isSourceLoginRequired(source({ auth_status: 'pending_login' }))).toBe(true);
    expect(isSourceLoginRequired(source({ auth_status: 'expired' }))).toBe(true);
    expect(isSourceLoginRequired(source({ auth_status: 'authorized' }))).toBe(false);
  });

  it('resolves login and verification urls from source config first', () => {
    const item = source({
      access_config: {
        portal_login_url: 'https://portal.example.com/login',
        portal_notice_url: 'https://portal.example.com/notices',
        list_url: 'https://portal.example.com/list',
      },
    });

    expect(sourceLoginUrl(item)).toBe('https://portal.example.com/login');
    expect(sourceVerificationUrl(item)).toBe('https://portal.example.com/notices');
    expect(sourceVerificationUrl(source({ access_config: { list_url: 'https://portal.example.com/list' } }))).toBe(
      'https://portal.example.com/list',
    );
  });

  it('renders clear auth status labels', () => {
    expect(sourceAuthStatusLabel(source({ auth_status: 'authorized' }))).toBe('已授权');
    expect(sourceAuthStatusLabel(source({ auth_status: 'waiting_login' }))).toBe('等待登录');
    expect(sourceAuthStatusLabel(source({ auth_status: 'failed' }))).toBe('校验失败');
  });
});
