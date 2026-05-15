import fs from "node:fs/promises";
import path from "node:path";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const outputDir = "D:/shangji/outputs/supplier_compare";
const outputPath = path.join(outputDir, "数据维护供应商价格对比.xlsx");

const suppliers = [
  {
    id: "S1",
    name: "优化服务v2-12.31（PDF）",
    short: "S1 优化服务PDF",
    platforms: "小红书、抖音",
    sourceType: "PDF报价单",
    sourceFile: "D:/360Downloads/优化服务v2-12.31.pdf",
    sourceDate: "文件名含12.31；本次按附件入库",
    status: "待业务复核后入库",
    notes: "覆盖互动类和笔记优化/XC/屏蔽等治理类项目；部分治理项目为区间报价或需按实际笔记报价。",
  },
  {
    id: "S2",
    name: "周超-科学流量（聊天报价）",
    short: "S2 周超-科学流量",
    platforms: "小红书、抖音、视频号",
    sourceType: "微信聊天截图",
    sourceFile:
      "D:/360Downloads/_cgi-bin_mmwebwx-bin_webwxgetmsgimg__&MsgID=7051404667325393398&skey=@crypt_437c760c_ad882898e467c5456dd9ae1000b4262e&mmweb_appid=wx_webfilehelper.jpg",
    sourceDate: "2026-04-15 16:02-16:06",
    status: "待业务复核后入库",
    notes: "聊天报价覆盖三平台；所有项目提到起做量基本50-100起，需下单前确认。",
  },
  {
    id: "S3",
    name: "小红书各产品服务报价表（2026.03.18）",
    short: "S3 小红书报价表",
    platforms: "小红书",
    sourceType: "表格截图",
    sourceFile:
      "D:/360Downloads/_cgi-bin_mmwebwx-bin_webwxgetmsgimg__&MsgID=8658359328864527928&skey=@crypt_437c760c_ad882898e467c5456dd9ae1000b4262e&mmweb_appid=wx_webfilehelper.jpg",
    sourceDate: "2026-03-18",
    status: "待业务复核后入库",
    notes: "主要为小红书互动/阅读/曝光/评论报价，带日速和备注。",
  },
];

const detailRows = [
  ["S1", "小红书", "纯文字评论", "自定义评论", 1, "条", "1条2元", 2, null, "", "", "需提供文案", "PDF", "第1页"],
  ["S1", "小红书", "图片评论", "自定义评论", 1, "条", "1条2.5元", 2.5, null, "", "", "需提供文案", "PDF", "第1页"],
  ["S1", "小红书", "评论点赞", "评论前排/靠前", 10, "个", "10个5元", 5, null, "", "", "提升评论前排靠前机率", "PDF", "第1页"],
  ["S1", "小红书", "屏蔽", "笔记治理", 1, "篇", "800-2000元/篇", 800, 2000, "最快2h，正常1-4天", "", "具体笔记具体报价；售后维护1个月", "PDF", "第1页"],
  ["S1", "小红书", "下沉", "笔记治理", 1, "篇", "800-2000元/篇", 800, 2000, "最快2h，正常1-4天", "", "适用于少量恶意笔记；按XC收费标准", "PDF", "第1页"],
  ["S1", "小红书", "删除", "不需要资质", 1, "篇", "800-2000元/篇", 800, 2000, "约1天", "", "有感操作，可能反弹；按XC收费标准", "PDF", "第1页"],
  ["S1", "小红书", "删除", "需要资质", 1, "篇", "800-2000元/篇", 800, 2000, "约3天", "", "稳定消失，不会反弹；按XC收费标准", "PDF", "第1页"],
  ["S1", "小红书", "封禁", "棘手问题", 1, "篇", "800-2000元/篇", 800, 2000, "约3天", "", "适用于棘手问题；按XC收费标准", "PDF", "第1页"],
  ["S1", "抖音", "纯文字评论", "自定义评论", 1, "条", "1条2元", 2, null, "", "", "需提供文案", "PDF", "第1页"],
  ["S1", "抖音", "带图评论", "自定义评论", 1, "条", "1条2.5元", 2.5, null, "", "", "需提供文案", "PDF", "第1页"],
  ["S1", "抖音", "评论点赞", "评论前排/靠前", 10, "个", "10个5元", 5, null, "", "", "不保证蓝词必现率，正常80%出现", "PDF", "第1页"],
  ["S1", "抖音", "评论拉踩", "拉踩", 10, "个", "10个5元", 5, null, "", "", "有概率折叠评论或分散注意力", "PDF", "第1页"],
  ["S1", "抖音", "小蓝词", "观看后搜索关键词", 100, "次", "100次50元", 50, null, "", "", "不包展现，约90%概率", "PDF", "第1页"],
  ["S1", "小红书", "账号粉丝", "初始粉丝不过万", 100, "个", "100个65元", 65, null, "日速10000，24h内完成", "", "掉粉不售后，可过蒲公英认证", "PDF", "第2页"],
  ["S1", "小红书", "账号粉丝", "初始粉丝过万", 100, "个", "100个65元", 65, null, "日速5000，24h内完成", "", "三天内售后一次", "PDF", "第2页"],
  ["S1", "小红书", "评论", "自定义评论", 1, "条", "1条2元", 2, null, "", "", "需提供文案", "PDF", "第2页"],
  ["S1", "小红书", "点赞", "同步后台/真人", 1, "个", "1个1元", 1, null, "24h内完成", "", "基本不掉，不接急单", "PDF", "第2页"],
  ["S1", "小红书", "点赞", "不同步后台/机刷", 10, "个", "10个6元", 6, null, "24h内完成", "", "有概率官方清掉，不售后", "PDF", "第2页"],
  ["S1", "小红书", "收藏", "同步后台/真人", 1, "个", "1个1元", 1, null, "24h内完成", "", "基本不掉，不接急单", "PDF", "第2页"],
  ["S1", "小红书", "小眼睛", "不同步后台/机刷", 1000, "个", "1000个50元", 50, null, "24h内完成", "", "有概率官方清掉，不售后", "PDF", "第2页"],
  ["S1", "小红书", "笔记XC", "笔记治理", 1, "篇", "参考1000-1500元/篇", 1000, 1500, "2-4天左右", "", "按实际情况报价；售后维护1个月", "PDF", "第2页"],
  ["S1", "抖音", "粉丝", "不同步后台/机刷", 1000, "个", "1000个5元", 5, null, "24h内完成", "", "无法开橱窗", "PDF", "第2页"],
  ["S1", "抖音", "点赞", "非商单", 100, "个", "100个5元", 5, null, "1h内完成", "", "可记录星图，量大延后", "PDF", "第2页"],
  ["S1", "抖音", "点赞", "商单/挂车单", 10, "个", "10个5元", 5, null, "速度慢", "", "真人，没刷上不收费", "PDF", "第2页"],
  ["S1", "抖音", "评论", "自定义评论", 1, "个", "1个2元", 2, null, "", "", "需提供文案", "PDF", "第2页"],
  ["S1", "抖音", "评论点赞", "普通", 10, "次", "10次5元", 5, null, "", "", "不接急单，不保证蓝词必现率", "PDF", "第2页"],
  ["S1", "抖音", "分享", "普通", 100, "次", "100次5元", 5, null, "1h内完成", "", "可记录星图，量大延后", "PDF", "第2页"],
  ["S1", "抖音", "收藏", "普通", 10, "次", "10次10元", 10, null, "1h内完成", "", "可记录星图，量大延后", "PDF", "第2页"],
  ["S1", "抖音", "播放", "普通", 1000, "次", "1000次6元", 6, null, "1h内完成，量大延后", "", "近期只接小额2w3w，不接大单", "PDF", "第2页"],
  ["S1", "抖音", "小蓝词", "观看后搜索关键词", 100, "次", "100次60元", 60, null, "", "", "观看后搜索关键词", "PDF", "第2页"],
  ["S2", "小红书", "加粉", "机器/一般", 1, "个", "0.1元/个", 0.1, null, "", "50-100起", "聊天原文：加粉机器1毛，一般", "聊天截图", "2026-04-15 16:02"],
  ["S2", "小红书", "加粉", "真人", 1, "个", "0.3元/个", 0.3, null, "", "50-100起", "聊天原文：真人3毛", "聊天截图", "2026-04-15 16:02"],
  ["S2", "小红书", "加粉", "高质量真人", 1, "个", "0.5元/个", 0.5, null, "", "50-100起", "聊天原文：高质量真人5毛", "聊天截图", "2026-04-15 16:02"],
  ["S2", "小红书", "点赞", "机器", 1, "个", "0.2元/个", 0.2, null, "", "50-100起", "聊天原文：机器点两毛", "聊天截图", "2026-04-15 16:02"],
  ["S2", "小红书", "点赞", "真人", 1, "个", "0.5元/个", 0.5, null, "", "50-100起", "聊天原文：真人5毛", "聊天截图", "2026-04-15 16:02"],
  ["S2", "小红书", "收藏", "机器", 1, "个", "0.2元/个", 0.2, null, "", "50-100起", "聊天原文：收藏同上", "聊天截图", "2026-04-15 16:02"],
  ["S2", "小红书", "收藏", "真人", 1, "个", "0.5元/个", 0.5, null, "", "50-100起", "聊天原文：收藏同上", "聊天截图", "2026-04-15 16:02"],
  ["S2", "小红书", "小眼睛", "普通", 1000, "个", "1000个15元", 15, null, "", "50-100起", "", "聊天截图", "2026-04-15 16:02"],
  ["S2", "小红书", "曝光量", "普通", 1000, "个", "1000个1元", 1, null, "", "50-100起", "", "聊天截图", "2026-04-15 16:02"],
  ["S2", "小红书", "评论", "AI围绕", 1, "条", "1元/条", 1, null, "", "50-100起", "", "聊天截图", "2026-04-15 16:02"],
  ["S2", "小红书", "评论", "真人", 1, "条", "2.5元/条", 2.5, null, "", "50-100起", "", "聊天截图", "2026-04-15 16:02"],
  ["S2", "抖音", "点赞", "普通", 1, "个", "0.1元/个", 0.1, null, "", "50-100起", "聊天原文：点赞一毛", "聊天截图", "2026-04-15 16:04"],
  ["S2", "抖音", "收藏", "普通", 1, "个", "0.1元/个", 0.1, null, "", "50-100起", "聊天原文：收藏一毛", "聊天截图", "2026-04-15 16:04"],
  ["S2", "抖音", "转发", "普通", 1, "次", "0.01元/次", 0.01, null, "", "50-100起", "", "聊天截图", "2026-04-15 16:04"],
  ["S2", "抖音", "评论", "AI围绕", 1, "条", "1元/条", 1, null, "", "50-100起", "", "聊天截图", "2026-04-15 16:04"],
  ["S2", "抖音", "评论", "真人", 1, "条", "2元/条", 2, null, "", "50-100起", "", "聊天截图", "2026-04-15 16:04"],
  ["S2", "抖音", "播放", "普通", 1000, "次", "1000个10元", 10, null, "", "50-100起", "平均价；特别烂的会更便宜", "聊天截图", "2026-04-15 16:04"],
  ["S2", "抖音", "加粉", "普通", 1, "个", "0.3元/个", 0.3, null, "", "50-100起", "", "聊天截图", "2026-04-15 16:04"],
  ["S2", "视频号", "粉丝", "普通", 1, "个", "0.5元/个", 0.5, null, "", "50-100起", "", "聊天截图", "2026-04-15 16:05"],
  ["S2", "视频号", "爱心", "普通", 1, "个", "0.3元/个", 0.3, null, "", "50-100起", "", "聊天截图", "2026-04-15 16:05"],
  ["S2", "视频号", "拇指", "普通", 1, "个", "0.1元/个", 0.1, null, "", "50-100起", "", "聊天截图", "2026-04-15 16:05"],
  ["S2", "视频号", "转发", "普通", 1, "次", "0.01元/次", 0.01, null, "", "50-100起", "", "聊天截图", "2026-04-15 16:05"],
  ["S2", "视频号", "播放", "普通", 1000, "次", "1000个5元", 5, null, "", "50-100起", "", "聊天截图", "2026-04-15 16:05"],
  ["S2", "视频号", "评论", "自定义", 1, "条", "2元/条", 2, null, "", "50-100起", "", "聊天截图", "2026-04-15 16:05"],
  ["S2", "视频号", "评论", "AI围绕", 1, "条", "1元/条", 1, null, "", "50-100起", "", "聊天截图", "2026-04-15 16:05"],
  ["S3", "小红书", "阅读价格", "机刷", 1000, "个", "1000个20元", 20, null, "日速5000", "", "视频同步蒲公英（截图文字需复核）", "表格截图", "2026-03-18"],
  ["S3", "小红书", "曝光价格", "机刷", 10000, "个", "10000个10元", 10, null, "日速100万", "", "视频同步蒲公英（截图文字需复核）", "表格截图", "2026-03-18"],
  ["S3", "小红书", "点赞", "真人同步", 1, "个", "0.35元/个", 0.35, null, "日速100", "", "单链接包同步", "表格截图", "2026-03-18"],
  ["S3", "小红书", "点赞", "机刷同步", 1, "个", "0.3元/个", 0.3, null, "日速400", "", "单链接包同步", "表格截图", "2026-03-18"],
  ["S3", "小红书", "点赞", "机刷前端", 1, "个", "0.2元/个", 0.2, null, "日速1000", "", "无权限流", "表格截图", "2026-03-18"],
  ["S3", "小红书", "收藏", "真人同步", 1, "个", "0.35元/个", 0.35, null, "日速30", "", "单链接包同步", "表格截图", "2026-03-18"],
  ["S3", "小红书", "收藏", "机刷同步", 1, "个", "0.3元/个", 0.3, null, "日速50", "", "掉了会补", "表格截图", "2026-03-18"],
  ["S3", "小红书", "关注粉丝", "机刷", 1, "个", "0.1元/个", 0.1, null, "日速5000", "", "单链接", "表格截图", "2026-03-18"],
  ["S3", "小红书", "围绕评论", "机刷/AI围绕", 1, "条", "1元/条", 1, null, "日速1000", "", "单链接", "表格截图", "2026-03-18"],
  ["S3", "小红书", "自定义评论", "真人", 1, "条", "2.5元/条", 2.5, null, "日速1000", "", "链接，有IP要求加1元", "表格截图", "2026-03-18"],
];

const comparisonRows = [
  ["小红书", "粉丝/关注", "机刷/普通", "元/个", 0.65, 0.1, 0.1, "S1为账号粉丝，S2/S3为机刷；口径需复核"],
  ["小红书", "粉丝/关注", "真人", "元/个", null, 0.3, null, "仅S2有真人口径"],
  ["小红书", "粉丝/关注", "高质量真人", "元/个", null, 0.5, null, "仅S2有高质量真人口径"],
  ["小红书", "点赞", "机刷/前端", "元/个", 0.6, 0.2, 0.2, "S3另有机刷同步0.3元/个"],
  ["小红书", "点赞", "真人/同步", "元/个", 1, 0.5, 0.35, "S1为同步后台，S3为真人同步"],
  ["小红书", "收藏", "机刷/同步", "元/个", null, 0.2, 0.3, "S2按“收藏同上”折算"],
  ["小红书", "收藏", "真人/同步", "元/个", 1, 0.5, 0.35, "S1为同步后台，S3为真人同步"],
  ["小红书", "阅读/小眼睛", "机刷/普通", "元/个", 0.05, 0.015, 0.02, "S2小眼睛1000个15元；S3阅读1000个20元"],
  ["小红书", "曝光", "机刷/普通", "元/个", null, 0.001, 0.001, "S3按10000个10元折算"],
  ["小红书", "评论", "AI围绕", "元/条", null, 1, 1, "S2/S3一致"],
  ["小红书", "评论", "自定义/真人/文字", "元/条", 2, 2.5, 2.5, "S1为纯文字自定义评论"],
  ["小红书", "评论", "图片/带图", "元/条", 2.5, null, null, "仅S1明确图片评论"],
  ["小红书", "评论点赞", "普通", "元/个", 0.5, null, null, "S1按10个5元折算"],
  ["小红书", "笔记治理", "屏蔽/下沉/删除/封禁", "元/篇", 800, null, null, "S1区间800-2000元/篇，按低值入比价"],
  ["小红书", "笔记XC", "参考价", "元/篇", 1000, null, null, "S1区间1000-1500元/篇，按低值入比价"],
  ["抖音", "粉丝/加粉", "机刷/普通", "元/个", 0.005, 0.3, null, "S1为1000个5元且无法开橱窗，和S2口径差异很大"],
  ["抖音", "点赞", "普通/非商单", "元/个", 0.05, 0.1, null, "S1为非商单，可记录星图"],
  ["抖音", "点赞", "商单/挂车/真人", "元/个", 0.5, null, null, "仅S1有商单/挂车单口径"],
  ["抖音", "收藏", "普通", "元/次", 1, 0.1, null, "S1按10次10元折算"],
  ["抖音", "转发/分享", "普通", "元/次", 0.05, 0.01, null, "S1为分享，S2为转发"],
  ["抖音", "播放", "普通", "元/次", 0.006, 0.01, null, "S2为平均价，特别低质可更便宜"],
  ["抖音", "评论", "AI围绕", "元/条", null, 1, null, "仅S2有AI围绕口径"],
  ["抖音", "评论", "自定义/真人", "元/条", 2, 2, null, "S1/S2一致"],
  ["抖音", "评论点赞", "普通", "元/次", 0.5, null, null, "仅S1有报价"],
  ["抖音", "小蓝词", "观看后搜索", "元/次", 0.6, null, null, "仅S1有报价"],
  ["视频号", "粉丝", "普通", "元/个", null, 0.5, null, "仅S2覆盖视频号"],
  ["视频号", "爱心", "普通", "元/个", null, 0.3, null, "仅S2覆盖视频号"],
  ["视频号", "拇指", "普通", "元/个", null, 0.1, null, "仅S2覆盖视频号"],
  ["视频号", "转发", "普通", "元/次", null, 0.01, null, "仅S2覆盖视频号"],
  ["视频号", "播放", "普通", "元/次", null, 0.005, null, "仅S2覆盖视频号"],
  ["视频号", "评论", "AI围绕", "元/条", null, 1, null, "仅S2覆盖视频号"],
  ["视频号", "评论", "自定义", "元/条", null, 2, null, "仅S2覆盖视频号"],
];

const a1Col = (n) => {
  let s = "";
  n += 1;
  while (n > 0) {
    const m = (n - 1) % 26;
    s = String.fromCharCode(65 + m) + s;
    n = Math.floor((n - m) / 26);
  }
  return s;
};

const rangeA1 = (row, col, rowCount, colCount) => {
  const start = `${a1Col(col)}${row}`;
  const end = `${a1Col(col + colCount - 1)}${row + rowCount - 1}`;
  return `${start}:${end}`;
};

const bySupplier = new Map(suppliers.map((s) => [s.id, s]));
const detailHeader = [
  "供应商ID",
  "供应商名称",
  "平台",
  "服务项目",
  "方式/质量",
  "计价数量",
  "单位",
  "原始报价",
  "报价下限(元)",
  "报价上限(元)",
  "折算下限(元/单位)",
  "折算上限(元/单位)",
  "日速/交付",
  "起做量",
  "备注",
  "来源",
  "来源定位",
];
const detailValues = detailRows.map((row, i) => {
  const excelRow = i + 2;
  const supplier = bySupplier.get(row[0]);
  return [
    row[0],
    supplier.name,
    row[1],
    row[2],
    row[3],
    row[4],
    row[5],
    row[6],
    row[7],
    row[8],
    `=IFERROR($I${excelRow}/$F${excelRow},"")`,
    `=IF($I${excelRow}="","",IF($J${excelRow}="",IFERROR($I${excelRow}/$F${excelRow},""),IFERROR($J${excelRow}/$F${excelRow},"")))`,
    row[9],
    row[10],
    row[11],
    row[12],
    row[13],
  ];
});

const comparisonHeader = [
  "平台",
  "服务项目",
  "方式/口径",
  "统一单位",
  suppliers[0].short,
  suppliers[1].short,
  suppliers[2].short,
  "最低价",
  "最低供应商",
  "最高价",
  "价差倍数",
  "比价备注",
];
const comparisonValues = comparisonRows.map((row, i) => {
  const r = i + 2;
  return [
    row[0],
    row[1],
    row[2],
    row[3],
    row[4],
    row[5],
    row[6],
    `=IFERROR(MIN(E${r}:G${r}),"")`,
    `=IF(H${r}="","",INDEX($E$1:$G$1,1,MATCH(H${r},E${r}:G${r},0)))`,
    `=IFERROR(MAX(E${r}:G${r}),"")`,
    `=IFERROR(IF(H${r}=0,"",J${r}/H${r}),"")`,
    row[7],
  ];
});

function applyHeaderFormat(range) {
  range.format = {
    fill: "#1F4E79",
    font: { bold: true, color: "#FFFFFF" },
    horizontalAlignment: "center",
    verticalAlignment: "center",
    wrapText: true,
  };
}

function applyTitleFormat(range) {
  range.format = {
    fill: "#0F766E",
    font: { bold: true, color: "#FFFFFF", size: 16 },
    horizontalAlignment: "left",
    verticalAlignment: "center",
  };
}

function styleSheetBase(sheet) {
  sheet.showGridLines = false;
  sheet.freezePanes.freezeRows(1);
}

const workbook = Workbook.create();
const overview = workbook.worksheets.add("总览");
const supplierSheet = workbook.worksheets.add("供应商入库");
const detailSheet = workbook.worksheets.add("报价明细");
const compareSheet = workbook.worksheets.add("价格对比");
const sourceSheet = workbook.worksheets.add("来源说明");

for (const sheet of [overview, supplierSheet, detailSheet, compareSheet, sourceSheet]) {
  styleSheetBase(sheet);
}

overview.getRange("A1:L1").merge();
overview.getRange("A1").values = [["数据维护供应商价格入库与比价汇总"]];
applyTitleFormat(overview.getRange("A1:L1"));
overview.getRange("A2:L2").merge();
overview.getRange("A2").values = [["口径：所有报价保留原始计价方式，并折算为单个/单次/单条/单篇价格；区间报价按下限参与比价，高值保留在明细中。"]];
overview.getRange("A2:L2").format = { fill: "#E8F3F1", font: { color: "#374151" }, wrapText: true };
overview.getRange("A4").values = [["供应商数"]];
overview.getRange("B4").formulas = [[`=COUNTA('供应商入库'!A2:A${suppliers.length + 1})`]];
overview.getRange("C4").values = [["明细报价条数"]];
overview.getRange("D4").formulas = [[`=COUNTA('报价明细'!A2:A${detailValues.length + 1})`]];
overview.getRange("E4").values = [["对比项目数"]];
overview.getRange("F4").formulas = [[`=COUNTA('价格对比'!A2:A${comparisonValues.length + 1})`]];
overview.getRange("A4:F4").format = {
  fill: "#F8FAFC",
  font: { bold: true },
  horizontalAlignment: "center",
};
overview.getRange("B4,D4,F4").format = {
  fill: "#DBEAFE",
  font: { bold: true, color: "#1D4ED8" },
};

overview.getRange("A6:E6").values = [["供应商", "覆盖平台", "入库状态", "报价条数", "最低价次数"]];
applyHeaderFormat(overview.getRange("A6:E6"));
const overviewRows = suppliers.map((s, i) => {
  const row = i + 7;
  return [
    s.name,
    s.platforms,
    s.status,
    `=COUNTIF('报价明细'!$A$2:$A$${detailValues.length + 1},"${s.id}")`,
    `=COUNTIF('价格对比'!$I$2:$I$${comparisonValues.length + 1},"${s.short}")`,
  ];
});
overview.getRange(`A7:E${6 + suppliers.length}`).values = overviewRows;
overview.tables.add(`A6:E${6 + suppliers.length}`, true, "OverviewSupplierTable");

overview.getRange("G6:L6").values = [["比价结论/建议", "", "", "", "", ""]];
overview.getRange("G6:L6").merge();
applyHeaderFormat(overview.getRange("G6:L6"));
overview.getRange("G7:L12").values = [
  ["1. 小红书互动类", "S3与S2整体更低，S3有日速备注，适合入互动类备选；S2有真人/高质量真人报价。", "", "", "", ""],
  ["2. 抖音互动类", "S1在播放、非商单点赞、分享等低价，但粉丝口径与S2差异明显；需按质量/用途复核后下单。", "", "", "", ""],
  ["3. 视频号", "目前仅S2提供报价，可先作为单一供应商入库，后续补充第二家比价。", "", "", "", ""],
  ["4. 治理类项目", "S1覆盖屏蔽、下沉、删除、封禁、笔记XC等，均为按篇区间或参考报价，建议标记为项目制报价。", "", "", "", ""],
  ["5. 起做量", "S2截图明确所有项目基本50-100起；S1/S3未统一披露起做量，入库字段建议留待复核。", "", "", "", ""],
  ["6. 复核提醒", "截图和PDF均为人工抽取，已在明细保留来源定位；正式采购前建议让供应商确认最新价格。", "", "", "", ""],
];
for (let r = 7; r <= 12; r += 1) {
  overview.getRange(`H${r}:L${r}`).merge();
}
overview.getRange("G7:G12").format = { font: { bold: true, color: "#0F766E" } };
overview.getRange("G7:L12").format = { wrapText: true, verticalAlignment: "top" };

const supplierHeader = ["供应商ID", "供应商名称", "简称", "覆盖平台", "来源类型", "来源文件", "报价日期/时间", "入库状态", "备注"];
supplierSheet.getRange(rangeA1(1, 0, 1, supplierHeader.length)).values = [supplierHeader];
applyHeaderFormat(supplierSheet.getRange(rangeA1(1, 0, 1, supplierHeader.length)));
supplierSheet.getRange(rangeA1(2, 0, suppliers.length, supplierHeader.length)).values = suppliers.map((s) => [
  s.id,
  s.name,
  s.short,
  s.platforms,
  s.sourceType,
  s.sourceFile,
  s.sourceDate,
  s.status,
  s.notes,
]);
supplierSheet.tables.add(`A1:I${suppliers.length + 1}`, true, "SupplierCatalogTable");

detailSheet.getRange(rangeA1(1, 0, 1, detailHeader.length)).values = [detailHeader];
applyHeaderFormat(detailSheet.getRange(rangeA1(1, 0, 1, detailHeader.length)));
detailSheet.getRange(rangeA1(2, 0, detailValues.length, detailHeader.length)).values = detailValues;
detailSheet.tables.add(`A1:Q${detailValues.length + 1}`, true, "PriceDetailTable");
detailSheet.getRange(`I2:L${detailValues.length + 1}`).format.numberFormat = "0.000";
detailSheet.getRange(`F2:F${detailValues.length + 1}`).format.numberFormat = "0";
detailSheet.freezePanes.freezeRows(1);

compareSheet.getRange(rangeA1(1, 0, 1, comparisonHeader.length)).values = [comparisonHeader];
applyHeaderFormat(compareSheet.getRange(rangeA1(1, 0, 1, comparisonHeader.length)));
compareSheet.getRange(rangeA1(2, 0, comparisonValues.length, comparisonHeader.length)).values = comparisonValues;
compareSheet.tables.add(`A1:L${comparisonValues.length + 1}`, true, "PriceCompareTable");
compareSheet.getRange(`E2:H${comparisonValues.length + 1}`).format.numberFormat = "0.000";
compareSheet.getRange(`J2:J${comparisonValues.length + 1}`).format.numberFormat = "0.000";
compareSheet.getRange(`K2:K${comparisonValues.length + 1}`).format.numberFormat = "0.0";
compareSheet.freezePanes.freezeRows(1);

sourceSheet.getRange("A1:H1").values = [["来源", "文件/截图", "提取方式", "关键口径", "需复核项", "处理方式", "创建时间", "备注"]];
applyHeaderFormat(sourceSheet.getRange("A1:H1"));
sourceSheet.getRange("A2:H5").values = [
  [
    "S1 优化服务PDF",
    "D:/360Downloads/优化服务v2-12.31.pdf",
    "PDF文本抽取 + 页面渲染人工核对",
    "互动类按数量折算；治理类按篇区间/参考价",
    "屏蔽/下沉/删除/封禁为区间或项目制报价",
    "保留低/高价，低值参与横向比价",
    "2026-05-09",
    "第3页为空白页",
  ],
  [
    "S2 周超-科学流量",
    "微信聊天截图",
    "人工读取截图",
    "毛=0.1元；千量报价按1000折算",
    "全品类起做量50-100起，正式下单需确认",
    "平台+项目+方式拆分入库",
    "2026-05-09",
    "覆盖小红书、抖音、视频号",
  ],
  [
    "S3 小红书报价表",
    "小红书报价表截图",
    "人工读取截图",
    "数量列与价格列折算单价；日速保留",
    "备注列个别字样因截图清晰度需复核",
    "仅小红书入库并参与小红书比价",
    "2026-05-09",
    "报价表标题日期为2026.03.18",
  ],
  [
    "通用",
    "三份附件",
    "统一口径整理",
    "折算价=报价/计价数量；区间高值在明细保留",
    "不同质量口径不可只看最低价",
    "对比表按可比口径拆分",
    "2026-05-09",
    "正式采购建议二次确认实时价格",
  ],
];
sourceSheet.tables.add("A1:H5", true, "SourceNotesTable");

const widths = {
  总览: [180, 140, 110, 90, 90, 90, 130, 280, 80, 80, 80, 80],
  供应商入库: [90, 230, 160, 150, 110, 420, 150, 130, 360],
  报价明细: [90, 240, 90, 120, 150, 80, 70, 120, 95, 95, 125, 125, 180, 95, 330, 100, 110],
  价格对比: [90, 140, 160, 90, 120, 140, 150, 90, 150, 90, 90, 360],
  来源说明: [150, 360, 160, 220, 260, 210, 110, 260],
};

for (const sheet of [overview, supplierSheet, detailSheet, compareSheet, sourceSheet]) {
  const ws = widths[sheet.name];
  ws.forEach((w, i) => {
    sheet.getRangeByIndexes(0, i, 80, 1).format.columnWidthPx = w;
  });
  sheet.getUsedRange().format = {
    verticalAlignment: "top",
    wrapText: true,
  };
  sheet.getRangeByIndexes(0, 0, 1, ws.length).format.rowHeightPx = 32;
}

overview.getRange("A1:L1").format.rowHeightPx = 34;
overview.getRange("A2:L2").format.rowHeightPx = 44;
overview.getRange("G7:L12").format.rowHeightPx = 58;
supplierSheet.getRange("A2:I4").format.rowHeightPx = 66;
detailSheet.getRange(`A2:Q${detailValues.length + 1}`).format.rowHeightPx = 38;
compareSheet.getRange(`A2:L${comparisonValues.length + 1}`).format.rowHeightPx = 36;
sourceSheet.getRange("A2:H5").format.rowHeightPx = 62;

const lowSupplierRange = compareSheet.getRange(`I2:I${comparisonValues.length + 1}`);
lowSupplierRange.conditionalFormats.add("containsText", {
  text: suppliers[0].short,
  format: { fill: "#FEF3C7", font: { color: "#92400E", bold: true } },
});
lowSupplierRange.conditionalFormats.add("containsText", {
  text: suppliers[1].short,
  format: { fill: "#DCFCE7", font: { color: "#166534", bold: true } },
});
lowSupplierRange.conditionalFormats.add("containsText", {
  text: suppliers[2].short,
  format: { fill: "#DBEAFE", font: { color: "#1D4ED8", bold: true } },
});

await fs.mkdir(outputDir, { recursive: true });

const overviewInspect = await workbook.inspect({
  kind: "table",
  range: "总览!A1:L12",
  include: "values,formulas",
  tableMaxRows: 15,
  tableMaxCols: 12,
});
console.log(overviewInspect.ndjson);

const errorScan = await workbook.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 100 },
  summary: "formula error scan",
});
console.log(errorScan.ndjson);

for (const sheetName of ["总览", "供应商入库", "报价明细", "价格对比", "来源说明"]) {
  const preview = await workbook.render({
    sheetName,
    autoCrop: "all",
    scale: 1,
    format: "png",
  });
  await fs.writeFile(
    path.join(outputDir, `${sheetName}.png`),
    new Uint8Array(await preview.arrayBuffer()),
  );
}

const xlsx = await SpreadsheetFile.exportXlsx(workbook);
await xlsx.save(outputPath);
console.log(`saved ${outputPath}`);
