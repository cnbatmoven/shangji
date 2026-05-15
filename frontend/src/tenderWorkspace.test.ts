import { describe, expect, it } from 'vitest';
import { buildTenderWorkspaceCopy } from './tenderWorkspace';

describe('tender workspace copy', () => {
  it('makes today counts explicit as ingested records', () => {
    const copy = buildTenderWorkspaceCopy({
      favoriteView: false,
      isTodayPreset: true,
      groupMode: 'category',
      loaded: 33,
      total: 186,
      groupCount: 8,
    });

    expect(copy.title).toBe('今日入库公告 / 按品类');
    expect(copy.tag).toBe('今日入库');
    expect(copy.summary).toContain('当前载入 33 条，共命中 186 条');
    expect(copy.summary).toContain('已分成 8 个品类模块');
  });

  it('describes list mode without implying hidden modules', () => {
    const copy = buildTenderWorkspaceCopy({
      favoriteView: true,
      isTodayPreset: false,
      groupMode: 'list',
      loaded: 20,
      total: 20,
      groupCount: 0,
    });

    expect(copy.title).toBe('收藏公告 / 列表');
    expect(copy.summary).toContain('列表直接展示所有已载入公告');
  });

  it('labels the raw maintenance view as all ingested records', () => {
    const copy = buildTenderWorkspaceCopy({
      favoriteView: false,
      rawView: true,
      isTodayPreset: false,
      groupMode: 'company',
      loaded: 1000,
      total: 1212,
      groupCount: 80,
    });

    expect(copy.title).toBe('全部入库公告 / 按品牌/公司');
    expect(copy.tag).toBe('全部入库');
    expect(copy.summary).toContain('当前载入 1000 条，共命中 1212 条');
  });
});
