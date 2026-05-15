import { describe, expect, it } from 'vitest';

import { buildWechatBookmarklet, getApiBaseUrl, getPublicApiBaseUrl, getPublicFrontendUrl } from './runtimeConfig';

describe('runtime config', () => {
  it('uses relative API calls by default so the current deployment origin owns routing', () => {
    expect(getApiBaseUrl()).toBe('');
  });

  it('builds public API base URL without hardcoded legacy backend ports', () => {
    expect(getPublicApiBaseUrl()).toBe('/api/v1');
    expect(getPublicApiBaseUrl()).not.toContain('8010');
  });

  it('builds bookmarklet targets from the public frontend URL without hardcoded dev ports', () => {
    const href = buildWechatBookmarklet('https://shangji.example.com/');

    expect(href).toContain("window.open('https://shangji.example.com/?view=wechat-mp&auto_import=1&wechat_url='+u");
    expect(href).not.toContain('127.0.0.1:5180');
  });

  it('falls back to a local frontend URL outside the browser', () => {
    expect(getPublicFrontendUrl()).toBe('http://127.0.0.1:5180');
  });
});
