import { describe, expect, it } from 'vitest';

import { buildNavigationUrl, readNavigationFromSearch } from './navigation';


describe('navigation helpers', () => {
  it('reads today tender preset from query string', () => {
    expect(readNavigationFromSearch('?view=tenders&preset=today')).toEqual({
      key: 'tenders',
      options: { tenderPreset: 'today' },
    });
  });

  it('falls back to workbench for unknown views', () => {
    expect(readNavigationFromSearch('?view=outside')).toEqual({ key: 'workbench', options: {} });
  });

  it('builds internal URLs so browser back stays inside app views', () => {
    expect(buildNavigationUrl('/app', 'tenders', { tenderPreset: 'today' })).toBe('/app?view=tenders&preset=today');
    expect(buildNavigationUrl('/app', 'sources')).toBe('/app?view=sources');
  });

  it('preserves precise tender filters and detail targets in URLs', () => {
    const url = buildNavigationUrl('/app', 'tenders', {
      tenderPreset: 'today',
      tenderQuery: { brand: 'Acme', source_type: 'wechat_mp', favorite_only: true },
      tenderId: 'tender-1',
    });

    expect(url).toBe('/app?view=tenders&preset=today&source_type=wechat_mp&brand=Acme&favorite_only=true&tender_id=tender-1');
    expect(readNavigationFromSearch(url.slice('/app'.length))).toEqual({
      key: 'tenders',
      options: {
        tenderPreset: 'today',
        tenderQuery: { brand: 'Acme', source_type: 'wechat_mp', favorite_only: true },
        tenderId: 'tender-1',
      },
    });
  });

  it('preserves raw ingested tender view filters and detail targets', () => {
    const url = buildNavigationUrl('/app', 'tender-raw', {
      tenderQuery: { scope: 'raw', category: '营销服务' },
      tenderId: 'tender-raw-1',
    });

    expect(url).toBe('/app?view=tender-raw&category=%E8%90%A5%E9%94%80%E6%9C%8D%E5%8A%A1&scope=raw&tender_id=tender-raw-1');
    expect(readNavigationFromSearch(url.slice('/app'.length))).toEqual({
      key: 'tender-raw',
      options: {
        tenderQuery: { category: '营销服务', scope: 'raw' },
        tenderId: 'tender-raw-1',
      },
    });
  });

  it('preserves opportunity and source targets in URLs', () => {
    expect(readNavigationFromSearch('?view=opportunities&reminder_due=true&opportunity_id=op-1')).toEqual({
      key: 'opportunities',
      options: { opportunityQuery: { reminder_due: true }, opportunityId: 'op-1' },
    });
    expect(readNavigationFromSearch('?view=sources&source_filter=abnormal&source_id=source-1')).toEqual({
      key: 'sources',
      options: { sourceFilter: 'abnormal', sourceId: 'source-1' },
    });
  });
});
