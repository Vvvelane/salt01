import type { Product } from '../types';

export const exchanges: Record<string, string> = {
  DCE: '大商所', SHFE: '上期所', CZCE: '郑商所', INE: '上海能源', GFEX: '广期所', CFFEX: '中金所',
};

// Trading names include exchange abbreviations and common names used on quote terminals.
// Spaces in the transliterations also supply initials without an IME or a network request.
const names: Record<string, [string, string, ...string[]]> = {
  IC:['CSI 500','zhong zheng 500 gu zhi qi huo','中证500'],
  IF:['CSI 300','hu shen 300 gu zhi qi huo','沪深300'], IH:['SSE 50','shang zheng 50 gu zhi qi huo','上证50'],
  IM:['CSI 1000','zhong zheng 1000 gu zhi qi huo','中证1000'], IO:['CSI 300 options','hu shen 300 gu zhi qi quan'],
  T:['10Y Treasury','10 nian qi guo zhai qi huo','十年国债','shi nian guo zhai'], TF:['5Y Treasury','5 nian qi guo zhai qi huo','五年国债','wu nian guo zhai'],
  TL:['30Y Treasury','30 nian qi guo zhai qi huo','三十年国债','san shi nian guo zhai'], TS:['2Y Treasury','2 nian qi guo zhai qi huo','两年国债','liang nian guo zhai'],
  AP:['Apple','ping guo'], CF:['Cotton','mian hua'], CJ:['Red dates','hong zao','jujube'], CY:['Cotton yarn','mian sha'],
  ER:['Early rice (delisted)','zao xian dao'], FG:['Glass','bo li'], GN:['GN','dai que ren'], JR:['Japonica rice','jing dao'],
  LR:['Late indica rice','wan xian dao'], MA:['Methanol','jia chun'], ME:['Methanol (delisted)','jia chun'],
  OI:['Rapeseed oil','cai you','菜籽油','cai zi you'], PF:['Polyester staple fiber','duan xian'], PK:['Peanut','hua sheng'],
  PL:['Propylene','bing xi'], PM:['Common wheat','pu mai'], PR:['PET bottle resin','ping pian'], PX:['Paraxylene','dui er jia ben'],
  RI:['Early indica rice','zao xian dao'], RM:['Rapeseed meal','cai zi po','菜粕','cai po'], RO:['Rapeseed oil (delisted)','cai you'],
  RS:['Rapeseed','cai zi'], SA:['Soda ash','chun jian'], SF:['Ferrosilicon','gui tie'], SH:['Caustic soda','shao jian'],
  SM:['Silicomanganese','meng gui','硅锰','gui meng'], SR:['White sugar','bai tang'], TA:['PTA','jing dui ben er jia suan','精对苯二甲酸'],
  TC:['Thermal coal (delisted)','dong li mei'], UR:['Urea','niao su'], WH:['Strong gluten wheat','qiang mai'],
  WS:['Strong wheat (delisted)','qiang mai'], WT:['Hard wheat','ying mai'], ZC:['Thermal coal','dong li mei'],
  A:['Soybean No. 1','dou yi','黄大豆一号'], B:['Soybean No. 2','dou er','黄大豆二号'], BB:['Blockboard','jiao he ban'],
  BZ:['Benzene','chun ben'], C:['Corn','yu mi'], CS:['Corn starch','yu mi dian fen'], EB:['Styrene','ben yi xi'], EG:['Ethylene glycol','yi er chun'],
  FB:['Fiberboard','xian wei ban'], I:['Iron ore','tie kuang shi'], J:['Coke','jiao tan'], JD:['Eggs','ji dan'],
  JM:['Coking coal','jiao mei','焦煤','metallurgical coal'], L:['Polyethylene','ju yi xi','LLDPE','塑料','su liao'],
  LG:['Logs','yuan mu'], LH:['Live hog','sheng zhu'], L_F:['LLDPE monthly average','ju yi xi yue jun jia'],
  M:['Soybean meal','dou po'], P:['Palm oil','zong you','棕榈油','zong lv you','zong lu you'],
  PG:['LPG','ye hua qi','液化石油气','ye hua shi you qi','liquefied petroleum gas'], PP:['Polypropylene','ju bing xi'],
  PP_F:['Polypropylene monthly average','ju bing xi yue jun jia'], RR:['Milled japonica rice','jing mi'],
  V:['PVC','ju lv yi xi','聚氯乙烯'], V_F:['PVC monthly average','PVC yue jun jia'], Y:['Soybean oil','dou you'],
  LC:['Lithium carbonate','tan suan li'], PD:['Palladium','ba'], PS:['Polysilicon','duo jing gui'], PT:['Platinum','bo'], SI:['Industrial silicon','gong ye gui'],
  BC:['Bonded copper','guo ji tong'], EC:['Container freight Europe','ji yun zhi shu ou xian','集运指数','欧线'],
  LU:['Low sulphur fuel oil','di liu ran you'], NR:['TSR 20 rubber','20 hao jiao','二十号胶'], SC:['Crude oil','yuan you'], SCTAS:['Crude oil TAS','yuan you TAS'],
  AD:['Cast aluminium alloy','zhu zao lv he jin'], AG:['Silver','bai yin'], AL:['Aluminium','lv','aluminum'], AO:['Alumina','yang hua lv'],
  AU:['Gold','huang jin'], BR:['Butadiene rubber','ding er xi xiang jiao','顺丁橡胶','shun ding xiang jiao'],
  BU:['Bitumen','li qing','asphalt'], CU:['Copper','tong'], FU:['Fuel oil','ran you','燃料油','ran liao you'],
  HC:['Hot rolled coil','re juan','热轧卷板','re zha juan ban'], NI:['Nickel','nie'], OP:['Offset printing paper','jiao ban yin shua zhi'],
  PB:['Lead','qian'], RB:['Rebar','luo gang','螺纹钢','luo wen gang'], RU:['Natural rubber','tian jiao','天然橡胶','tian ran xiang jiao'],
  SN:['Tin','xi'], SP:['Pulp','zhi jiang'], SS:['Stainless steel','bu xiu gang'], WR:['Wire rod','xian cai'], ZN:['Zinc','xin'],
};

export const englishName = (p: Product) => names[p.code]?.[0] ?? p.code;
const normalize = (s: string) => s.toLowerCase().normalize('NFKC').replace(/ü/g, 'v')
  .normalize('NFD').replace(/\p{M}/gu, '').replace(/[\s_.·()（）-]/g, '');

export function indexProducts(products: Product[]) {
  return products.map(product => {
    const terms = names[product.code] ?? [];
    const aliases = [product.name, product.name + '主连', product.code + '主连', product.id, product.code + 'M', ...terms];
    for (const phrase of terms.slice(1)) aliases.push(phrase.split(' ').map(word => word[0]).join(''));
    return { product, aliases: aliases.map(normalize) };
  });
}

export function searchProducts(index: ReturnType<typeof indexProducts>, text: string) {
  const needle = normalize(text);
  return index.map(({ product, aliases }) => {
    let score = 4;
    if (!needle || normalize(product.code) === needle) score = 0;
    else if (aliases.includes(needle)) score = 1;
    else if (aliases.some(term => term.startsWith(needle))) score = 2;
    else if (aliases.some(term => term.includes(needle))) score = 3;
    return { product, score };
  }).filter(item => item.score < 4).sort((a, b) => a.score - b.score ||
    Number(a.product.name.includes('已退市')) - Number(b.product.name.includes('已退市'))).map(item => item.product);
}

export function readSaved<T>(key: string, fallback: T): T {
  try { return JSON.parse(localStorage.getItem('recipe.market.' + key) ?? 'null') ?? fallback; }
  catch { return fallback; }
}
export function save(key: string, value: unknown) {
  try { localStorage.setItem('recipe.market.' + key, JSON.stringify(value)); } catch { /* private browsing or a full store */ }
}
