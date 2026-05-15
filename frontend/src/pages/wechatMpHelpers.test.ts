import { describe, expect, it } from 'vitest';

import { extractLinks, preferredOriginalNoticeUrl } from './wechatMpHelpers';


describe('wechatMpHelpers', () => {
  it('extracts unique article links from pasted text', () => {
    const links = extractLinks('请看 https://mp.weixin.qq.com/s/abc，备用 https://mp.weixin.qq.com/s/abc; https://x.test/a');

    expect(links).toEqual(['https://mp.weixin.qq.com/s/abc', 'https://x.test/a']);
  });

  it('prefers accepted original notice url before fallback links', () => {
    expect(
      preferredOriginalNoticeUrl({
        original_notice_url: 'https://source.test/detail/1',
        original_links: ['https://source.test/list'],
      }),
    ).toBe('https://source.test/detail/1');
    expect(preferredOriginalNoticeUrl({ original_links: ['https://source.test/detail/2'] })).toBe(
      'https://source.test/detail/2',
    );
  });
});
