import type { TenderGroupingMode } from './tenderCategoryConfig';

export interface TenderWorkspaceCopyInput {
  favoriteView: boolean;
  rawView?: boolean;
  isTodayPreset: boolean;
  groupMode: TenderGroupingMode;
  loaded: number;
  total: number;
  groupCount: number;
}

export function buildTenderWorkspaceCopy(input: TenderWorkspaceCopyInput) {
  const modeLabel = groupModeLabel(input.groupMode);
  const scopeLabel = input.favoriteView
    ? '收藏公告'
    : input.rawView
      ? '全部入库公告'
      : input.isTodayPreset
        ? '今日入库公告'
        : '已确认公告';
  const title = `${scopeLabel} / ${modeLabel}`;
  const totalText =
    input.total > input.loaded
      ? `当前载入 ${input.loaded} 条，共命中 ${input.total} 条`
      : `当前共 ${input.total} 条`;
  const groupingText =
    input.groupMode === 'list'
      ? '列表直接展示所有已载入公告'
      : `已分成 ${input.groupCount} 个${input.groupMode === 'category' ? '品类' : '公司/地区'}模块`;

  return {
    title,
    tag: input.favoriteView ? '已收藏' : input.rawView ? '全部入库' : input.isTodayPreset ? '今日入库' : '已确认',
    summary: `${totalText}，${groupingText}`,
  };
}

export function groupModeLabel(groupMode: TenderGroupingMode) {
  if (groupMode === 'category') return '按品类';
  if (groupMode === 'company') return '按品牌/公司';
  return '列表';
}
