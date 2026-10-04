/**
 * oracle_dump.js —— 从原版 iztro(JS) 抽取「星曜起法」表，供 Python 引擎对拍与烘焙。
 *
 * 目的：紫微的流耀（运禄/运羊/运陀/运昌/运曲/运魁/运钺/流马/流鸾/流喜）
 *      在 iztro-py（Python 移植版）里未实现（stars=None）。
 *      本脚本以原版 iztro 为"神谕"，把所有起法表一次性抽出，落成 JSON。
 *
 * 用法：node engines/oracle_dump.js > references/oracle_tables.json
 */
const { astro } = require('iztro');

// palaces 数组下标 0..11 固定对应 寅..丑
const BR = ['子', '丑', '寅', '卯', '辰', '巳', '午', '未', '申', '酉', '戌', '亥'];
const GAN = ['甲', '乙', '丙', '丁', '戊', '己', '庚', '辛', '壬', '癸'];
const idx2zhi = (i) => BR[(2 + i) % 12];
const zhi2idx = (z) => (BR.indexOf(z) - 2 + 12) % 12;

// 借一张盘做壳，只用它的 horoscope()
// 用示例生辰探测即可：起法表按天干／地支起，与具体生辰无关。
const shell = astro.bySolar('1992-3-3', 6, '男', true, 'zh-CN');

/** 取某年的流年流耀：{ 星名: 地支 } */
function liunianStars(y) {
  const h = shell.horoscope(y + '-6-1', 10);
  const out = {};
  h.yearly.stars.forEach((arr, i) => {
    (arr || []).forEach((s) => { out[s.name] = idx2zhi(i); });
  });
  return out;
}
/** 取某年的大限流耀 */
function daxianStars(y) {
  const h = shell.horoscope(y + '-6-1', 10);
  const out = {};
  h.decadal.stars.forEach((arr, i) => {
    (arr || []).forEach((s) => { out[s.name] = idx2zhi(i); });
  });
  return out;
}

const result = {
  _meta: {
    source: 'iztro (JS) ' + require('iztro/package.json').version,
    note: 'palaces 下标 0..11 = 寅..丑；已换算为地支',
    generated_for: '紫微流耀起法表',
  },
  by_gan: {},   // 干 → { 流禄, 流羊, 流陀, 流昌, 流曲, 流魁, 流钺 }
  by_zhi: {},   // 支 → { 流马, 流鸾, 流喜 }
  by_gan_daxian: {}, // 大限同表（交叉验证用）
  raw: {},
};

// 2024 为甲辰年 → y = 2024 + k 的流年干恰为 GAN[k]
for (let k = 0; k < 10; k++) {
  const y = 2024 + k;
  const g = GAN[k];
  const st = liunianStars(y);
  const dz = daxianStars(y);
  result.by_gan[g] = st;
  result.by_gan_daxian[g] = dz;
  result.raw['year_' + y] = { gan: g, zhi: BR[(y - 4) % 12], stars: st };
}

// 覆盖 12 支：1984+12j 为子年；逐个支取一年
for (let t = 0; t < 12; t++) {
  let y = 1984 + t;                    // 1984 子年
  while (y < 2000) y += 12;
  const z = BR[(y - 4) % 12];
  const st = liunianStars(y);
  result.by_zhi[z] = {
    year: y, gan: GAN[(y - 4) % 10], 流马: st['流马'], 流鸾: st['流鸾'], 流喜: st['流喜'],
  };
}

// 本命六吉六煞（借 10 张不同年干的盘抽出）：禄存/擎羊/陀罗/文昌/文曲/天魁/天钺
// 本命六吉六煞（借 10 张不同年干的盘抽出）：禄存/擎羊/陀罗/文昌/文曲/天魁/天钺
// 1984 = 甲子年 → 1984+k 的流年干恰为 GAN[k]
result.natal_by_gan = {};
for (let k = 0; k < 10; k++) {
  const y = 1984 + k;
  const ch = astro.bySolar(y + '-6-1', 6, '男', true, 'zh-CN');
  const pick = {};
  const WANT = ['lucunMin', 'qingyangMin', 'tuoluoMin', 'wenchangMin', 'wenquMin', 'tiankuiMin', 'tianyueMin'];
  ch.palaces.forEach((p) => {
    const all = [].concat(p.minor_stars || [], p.major_stars || [], p.adjective_stars || []);
    all.forEach((s) => {
      const nm = typeof s === 'string' ? s : s.name;
      if (WANT.indexOf(nm) >= 0) pick[nm] = p.earthlyBranch;
    });
  });
  result.natal_by_gan[GAN[k]] = { year: y, gan: GAN[(y - 4) % 10], zhi: BR[(y - 4) % 12], stars: pick };
}

process.stdout.write(JSON.stringify(result, null, 1));
