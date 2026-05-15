import type { Tender } from './types';

export interface TenderCategoryDefinition {
  key: string;
  title: string;
  summary: string;
  keywords: string[];
  negativeKeywords?: string[];
  primaryFilter?: string;
  tone: string;
}

export interface TenderCategoryGroup extends TenderCategoryDefinition {
  items: Tender[];
}

export type TenderGroupingMode = 'category' | 'company' | 'list';

export const categoryOptions = [
  '品牌营销',
  '广告媒介',
  '内容视频',
  '活动赛事',
  '工程建设',
  '设计制作',
  '信息化数据',
  '土地资产',
  '运营服务',
  '结果变更',
  '其他机会',
].map((item) => ({ value: item, label: item }));

export const tenderCategoryDefinitions: TenderCategoryDefinition[] = [
  {
    key: 'brand',
    title: '品牌营销',
    summary: '品牌、宣传、公关、推广类机会',
    keywords: ['品牌', '营销', '宣传', '公关', '传播', '推广', '策划', '整合营销'],
    negativeKeywords: ['中标', '成交', '结果', '入围', '货物采购', '医疗器械', '手术床', '病床'],
    primaryFilter: '品牌',
    tone: 'brand',
  },
  {
    key: 'media',
    title: '广告媒介',
    summary: '广告制作、媒体资源、投放采购',
    keywords: ['广告', '媒介', '媒体', '投放', '户外', '广告牌', '广告制作', '广告服务'],
    primaryFilter: '广告',
    tone: 'media',
  },
  {
    key: 'content',
    title: '内容视频',
    summary: '短视频、直播、达人、内容生产',
    keywords: ['内容', '视频', '短视频', '直播', '达人', '小红书', '抖音', '摄制', '拍摄', '宣传片'],
    primaryFilter: '短视频',
    tone: 'content',
  },
  {
    key: 'event',
    title: '活动赛事',
    summary: '活动、会务、展会、赛事执行',
    keywords: ['活动', '会务', '会议', '展会', '大赛', '赛事', '庆典', '论坛', '招商会'],
    negativeKeywords: ['运维服务平台', '信息平台', '疾病预防', '疫病预防'],
    primaryFilter: '活动',
    tone: 'event',
  },
  {
    key: 'engineering',
    title: '工程建设',
    summary: '工程、施工、EPC、勘察设计、监理',
    keywords: ['工程', '施工', 'EPC', '总承包', '监理', '勘察', '施工图', '改造', '管网', '供热管道', '土地平整'],
    tone: 'operations',
  },
  {
    key: 'design',
    title: '设计制作',
    summary: '设计、印刷、物料、标识标牌',
    keywords: ['设计', '印刷', '标识', '标牌', '物料', '制作', '包装', '展陈', '导视'],
    negativeKeywords: ['工程设计', '施工图设计', '勘察设计', '初步设计', 'EPC', '总承包', '土地平整', '国土变更调查'],
    primaryFilter: '设计',
    tone: 'design',
  },
  {
    key: 'digital',
    title: '信息化数据',
    summary: '系统、平台、数据、软件和运维',
    keywords: ['信息化', '系统', '平台', '数据', '软件', '运维', '智慧', '数字化', '网络', '安全'],
    negativeKeywords: ['国有建设用地', '建设用地', '土地使用权', '挂牌出让', '土地出让'],
    primaryFilter: '信息化',
    tone: 'digital',
  },
  {
    key: 'land_asset',
    title: '土地资产',
    summary: '土地出让、产权、资产、租赁和拍卖',
    keywords: ['国有建设用地', '建设用地', '土地使用权', '挂牌出让', '土地出让', '产权交易', '资产转让', '租赁权', '拍卖'],
    tone: 'other',
  },
  {
    key: 'operations',
    title: '运营服务',
    summary: '物业、设备、综合保障服务',
    keywords: ['物业', '保安', '设备', '器材', '家具', '食材', '保洁', '运营', '维护', '手术床', '病床', '仪器'],
    primaryFilter: '服务',
    tone: 'operations',
  },
  {
    key: 'followup',
    title: '结果变更',
    summary: '中标、成交、入围、变更、澄清等后续公告',
    keywords: ['中标', '成交', '结果', '入围', '候选人', '变更', '更正', '澄清', '答疑', '废标', '流标', '终止'],
    tone: 'other',
  },
];

export const uncategorizedCategory: TenderCategoryDefinition = {
  key: 'other',
  title: '其他机会',
  summary: '暂未命中业务品类的公告',
  keywords: [],
  tone: 'other',
};
