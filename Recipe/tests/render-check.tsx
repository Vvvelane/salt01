import './market-terminal';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import { LanguageProvider } from '../frontend/src/i18n';
import { ResultDetail } from '../frontend/src/views/Factors';
import { FactorCollection } from '../frontend/src/components/FactorCollection';
import { FactorIntro, minuteTime } from '../frontend/src/components/FactorIntro';
import { linePath } from '../frontend/src/components/PerformanceChart';
import { candleBuckets, boundDomain } from '../frontend/src/components/chart-window';
import { OhlcChart } from '../frontend/src/components/OhlcChart';
import { Database } from '../frontend/src/views/Database';
import { NodeDetail } from '../frontend/src/components/idea-room/NodeDetail';
import { buildIdeaModel } from '../frontend/src/components/idea-room/model';
import { EntryReplay, RankingReplay } from '../frontend/src/components/IdeaMechanism';
import { Parameters } from '../frontend/src/views/Parameters';
import { ParameterSlice } from '../frontend/src/components/ParameterSlice';
import { METRICS, INITIAL_CAMERA, metricScale, orderProducts, projection, sliceNavigation, spacePoints, surfaceFacets } from '../frontend/src/components/parameter-space';
import type { DatabaseOverview, ResearchCatalog, ResearchResults, Registry, Replay, ParameterResults } from '../frontend/src/types';

Object.assign(globalThis, { window: { matchMedia: () => ({ matches: true }) }, localStorage: { getItem: () => 'en' } });
const fixture = JSON.parse(readFileSync(process.env.RECIPE_CHECK_FIXTURE!, 'utf8')) as {catalog: ResearchCatalog; results: ResearchResults[]; database: DatabaseOverview; registry: Registry; replays: Replay[]; parameters: ParameterResults};
const wrap = (node: React.ReactNode) => renderToStaticMarkup(<LanguageProvider>{node}</LanguageProvider>);
const noop = () => {};
const chinese = /[\u3400-\u9fff]+/g;
const missing = new Set<string>();
for (const result of fixture.results) {
  const markup = wrap(<ResultDetail result={result} catalog={fixture.catalog} onSelect={noop} onBack={noop} onIntro={noop}/>);
  const text = markup.replace(/<[^>]+>/g, '');
  for (const item of text.match(chinese) ?? []) missing.add(item);
  assert(markup.includes('<math'));
  assert(markup.includes('Asia/Shanghai'));
  assert(!markup.includes('type="date"'));
  assert(!markup.includes('NaN'));
  const intro = wrap(<FactorIntro onDismiss={noop}/>);
  for (const item of intro.replace(/<[^>]+>/g, '').match(chinese) ?? []) missing.add(item);
}
const collection = wrap(<FactorCollection strategies={fixture.catalog.strategies} onSelect={noop} onFramework={noop}/>);
assert(!collection.includes('RESEARCH ENGINE'));
assert(!collection.includes('COMPLETED EXPERIMENTS'));
assert(collection.includes('Factor backtests'));
assert.equal((collection.match(/class="orbit-factor-card"/g) ?? []).length, 4);
for (const item of collection.replace(/<[^>]+>/g, '').match(chinese) ?? []) missing.add(item);
const database = wrap(<Database initialSnapshot={fixture.database}/>);
assert(database.includes('Database Management'));
assert(database.includes('Data version &amp; recent changes'));
assert(database.includes('FILES IN MANIFEST'));
assert.equal((database.match(/class="db-pipe(?: |")/g) ?? []).length, fixture.database.domains.length);
assert.equal((database.match(/class="db-pipe-liquid"/g) ?? []).length, fixture.database.domains.length);
assert.equal((database.match(/class="db-pipe is-live"/g) ?? []).length, 1);
assert(database.includes('class="room-keeper'));
assert(!database.includes('Business quality'));
for (const item of database.replace(/<[^>]+>/g, '').match(chinese) ?? []) missing.add(item);
const model = buildIdeaModel(fixture.registry);
for (const node of model.nodes.filter((n) => n.kind === 'card')) {
  const markup = wrap(<NodeDetail node={node} registry={fixture.registry} onSelect={noop} onResults={noop}/>);
  assert(!markup.includes('Mathematical Construction'));
  assert(!markup.includes('Economic Failure Modes'));
  assert(markup.includes('Relationships'));
  assert(markup.includes('SIGNAL &amp; MECHANISM'));
  assert(!markup.includes('katex-error'));
  for (const item of markup.replace(/<[^>]+>/g, '').match(chinese) ?? []) missing.add(item);
}
for (const replay of fixture.replays) {
  const markup = wrap(replay.ranking_history?.length ? <RankingReplay replay={replay} progress={1}/> : <EntryReplay replay={replay} progress={1}/>);
  assert(!markup.includes('NaN'));
  assert(markup.includes('<svg'));
  assert(markup.includes(replay.ranking_history?.length ? 'Cross-sectional rank' : 'ENTRY'));
}
assert.equal(minuteTime('2026-09-07T21:05:42'), '2026-09-07 21:05');
assert.equal(linePath([{x: 0, y: 1}, {x:1, y: null}, {x:2,y:3}, {x:3,y:4}]), 'M0.00,1.00M2.00,3.00L3.00,4.00');
const bars = Array.from({length: 40}, (_, i) => ({ts:`2026-09-03T09:${String(i).padStart(2,'0')}:00`,open:100+i,high:102+i,low:99+i,close:101+i,volume:100,amount:10000,open_interest:200,contract:'AU2612',product_id:'SHFE.AU'}));
const aggregated = candleBuckets(bars, 0, bars.length, 4);
assert.equal(aggregated.length, 4);
assert.equal(aggregated[0].bar.open, bars[0].open);
assert.equal(aggregated[0].bar.close, bars[9].close);
assert.equal(aggregated[0].bar.high, bars[9].high);
assert.equal(aggregated[0].bar.low, bars[0].low);
assert.equal(aggregated[0].bar.volume, 1000);
assert.deepEqual(boundDomain(-8, 12, 40), {start: 0, end: 20});
assert.deepEqual(boundDomain(30, 50, 40), {start: 20, end: 40});
for (const daily of [false,true]) { const markup = wrap(<OhlcChart bars={bars} daily={daily}/>); assert(!markup.includes('NaN')); assert(markup.includes('AU2612')); }
const parameterMarkup = wrap(<Parameters initialResults={fixture.parameters}/>);
assert.equal((parameterMarkup.match(/class="ps-metric-cube(?: |")/g) ?? []).length, 3);
assert.equal((parameterMarkup.match(/class="ps-data-point /g) ?? []).length, fixture.parameters.rows.length);
assert(parameterMarkup.includes('Open slice in 2D'));
assert(!parameterMarkup.includes('NaN'));
for (const item of parameterMarkup.replace(/<[^>]+>/g, '').match(chinese) ?? []) missing.add(item);
for (const meta of METRICS) {
  const values = fixture.parameters.rows.flatMap((r) => r[meta.key] == null ? [] : [r[meta.key]!]);
  const scale = metricScale(fixture.parameters.rows, meta.key);
  assert(scale.min <= Math.min(...values) && scale.max >= Math.max(...values));
  const points = spacePoints(fixture.parameters, meta.key);
  assert.equal(points.length, values.length);
  const project = projection(1040, 610, INITIAL_CAMERA);
  assert(points.every((p) => Number.isFinite(project(p.world).x) && Number.isFinite(project(p.world).y)));
  assert.equal(surfaceFacets(fixture.parameters, meta.key).length, (fixture.parameters.products.length - 1) * (fixture.parameters.ns.length - 1) * 2);
  for (const focus of [{ product: fixture.parameters.products[0].id, n: null }, { product: null, n: fixture.parameters.ns[0] }]) {
    const markup = wrap(<ParameterSlice data={fixture.parameters} metric={meta.key} focus={focus} onBack={noop} onNavigate={noop} onAll={noop} onStep={noop}/>);
    assert(markup.includes('Back to 3D'));
    assert(markup.includes('ps-flat-line'));
    assert(!markup.includes('NaN'));
    for (const item of markup.replace(/<[^>]+>/g, '').match(chinese) ?? []) missing.add(item);
  }
}
const missingMetric = { ...fixture.parameters, rows: fixture.parameters.rows.map((r, i) => i === 0 ? { ...r, sharpe: null } : r) };
assert.equal(spacePoints(missingMetric, 'sharpe').length, fixture.parameters.rows.length - 1);
assert(surfaceFacets(missingMetric, 'sharpe').length < surfaceFacets(fixture.parameters, 'sharpe').length);
for (const metric of METRICS) {
  const ordered = orderProducts(fixture.parameters, metric.key);
  const means = ordered.products.map((product) => {
    const values = ordered.rows.filter((r) => r.product === product.id && r[metric.key] != null).map((r) => r[metric.key]!);
    return values.reduce((sum, value) => sum + value, 0) / values.length;
  });
  assert(means.every((mean, i) => i === 0 || means[i - 1] <= mean));
  const nav = sliceNavigation(ordered, { product: ordered.products[1].id, n: null });
  assert.equal(nav.previous?.product, ordered.products[0].id);
  assert.equal(nav.next?.product, ordered.products[2].id);
  assert.equal(sliceNavigation(ordered, { product: ordered.products[0].id, n: null }).previous, null);
  assert.equal(sliceNavigation(ordered, { product: null, n: ordered.ns.at(-1)! }).next, null);
}
assert.deepEqual([...missing], [], 'English mode must translate every visible research string');
console.log('SSR checks passed: existing research views, SALT04 three surfaces and six 2D slices, missing-value gaps, English coverage and chart geometry.');
