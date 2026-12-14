import assert from 'node:assert/strict';
import type { Bar } from '../frontend/src/types';
import { minuteProfile, type BarWindow, type Mark } from '../frontend/src/market/model';
import { eventBarIndex, shiftMark } from '../frontend/src/market/chart-coordinates';
import { indexProducts, searchProducts } from '../frontend/src/market/products';
import { joinPage, MAX_MINUTES } from '../frontend/src/market/useBarWindow';

const products = [{id:'DCE.J',code:'J',name:'焦炭'}, {id:'DCE.JM',code:'JM',name:'焦煤'}];
for (const query of ['jm','JM','Jm','焦煤','jiaomei','jiāo méi','coking coal','DCE.JM']) {
  assert.equal(searchProducts(indexProducts(products),query)[0].id,'DCE.JM');
}
const bar=(ts:string, open=100, high=103, low=97, close=100):Bar=>({
  ts,open,high,low,close,volume:120,amount:null,open_interest:null,contract:'JM2701',product_id:'DCE.JM',
});
const next = bar('2026-01-06T09:01:00.000',98,100,95,96);
const gap = bar('2026-01-06T09:02:00.000',90,92,89,90);
const destination = bar('2026-01-06T09:03:00.000');
const marksWindow = [bar('2026-01-06T09:00:00.000'),next,gap,destination];
const mark: Mark = { kind:'line',id:'line',a:{ts:next.ts,price:96},b:{ts:gap.ts,price:90} };
const moved = shiftMark(marksWindow,mark,1,3,1);
assert.deepEqual(moved.a,{ts:gap.ts,price:99});
assert.deepEqual(moved.b,{ts:destination.ts,price:93});
assert.equal(shiftMark(marksWindow,mark,4,0,1).b.ts,destination.ts);
assert.equal(shiftMark(marksWindow,{...mark,kind:'profile'},1,3,1).a.price,96);
assert.equal(eventBarIndex(marksWindow,'1min','2026-01-06','2026-01-06 09:01'),1);
assert.equal(eventBarIndex(marksWindow,'1min','2026-01-06','2026-01-06 08:59'),-1);
const dailyBars = [bar('2026-01-05T00:00:00.000'), bar('2026-01-06T00:00:00.000')];
assert.equal(eventBarIndex(dailyBars,'daily','2026-01-06','2026-01-05 21:00'),1);
const distribution=minuteProfile([next,{...next,volume:0},gap],.5);
assert.equal(distribution.minutes,2);
assert(Math.abs(distribution.bins.reduce((s,b)=>s+b.volume,0)-240)<1e-9);
const makePage=(base:number,length:number):BarWindow=>({
  product:products[1],contract:null,freq:'1min',row_count:MAX_MINUTES*2,returned:length,truncated:true,base,
  has_before:true,has_after:true,rows:Array.from({length},(_,i)=>bar(String(i+base).padStart(6,'0'))),
});
const initial=makePage(1000,MAX_MINUTES);
const newer=joinPage(initial,makePage(1000+MAX_MINUTES-1,101),'after');
assert.equal(newer.base,1100);
assert.equal(newer.rows.length,MAX_MINUTES);
const restored=joinPage(newer,makePage(1000,101),'before');
assert.equal(restored.base,1000);
assert.deepEqual(restored.rows,initial.rows);
