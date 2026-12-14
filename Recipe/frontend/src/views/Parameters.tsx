import { useEffect, useMemo, useState, type CSSProperties } from 'react';
import { api } from '../api';
import { useLanguage } from '../i18n';
import { MetricCube, ParameterSpace } from '../components/ParameterSpace';
import { SearchChoice, Segmented, Stepper } from '../components/ResearchControls';
import { ParameterSlice } from '../components/ParameterSlice';
import { METRICS, formatMetric, matchesFocus, orderProducts, sliceNavigation, type Focus } from '../components/parameter-space';
import type { ParameterMetric, ParameterResults, ParameterRow } from '../types';
import './parameters.css';

const NO_FOCUS: Focus = { n: null, product: null };

function readRoute() {
  const hash = typeof location === 'undefined' ? '' : location.hash;
  const [path, query] = hash.split('?');
  const match = path.match(/^#salt04\/(product|n)\/([^/]+)$/);
  const value = match ? decodeURIComponent(match[2]) : '';
  const slice: Focus | null = match?.[1] === 'product' ? { product: value, n: null }
    : match?.[1] === 'n' && Number.isFinite(Number(value)) ? { n: Number(value), product: null } : null;
  const metric = METRICS.find((m) => m.key === new URLSearchParams(query).get('metric'))?.key;
  return { slice, metric };
}

const sliceHash = (focus: Focus, metric: ParameterMetric) =>
  `#salt04/${focus.product ? `product/${encodeURIComponent(focus.product)}` : `n/${focus.n}`}?metric=${metric}`;

export function Parameters({ initialResults }: { initialResults?: ParameterResults }) {
  const { t } = useLanguage();
  const [data, setData] = useState(initialResults);
  const [metric, setMetric] = useState<ParameterMetric>(() => readRoute().metric ?? 'sharpe');
  const [focus, setFocus] = useState<Focus>(() => readRoute().slice ?? NO_FOCUS);
  const [slice, setSlice] = useState<Focus | null>(() => readRoute().slice);
  const [focusMode, setFocusMode] = useState<'product' | 'n'>('product');
  const [hovered, setHovered] = useState<ParameterRow | null>(null);
  const [pinned, setPinned] = useState<ParameterRow | null>(null);
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const ordered = useMemo(() => data ? orderProducts(data, metric) : undefined, [data, metric]);

  useEffect(() => {
    if (initialResults && revision === 0) return;
    const controller = new AbortController();
    setBusy(true); setError('');
    api.parameters(controller.signal).then((result) => { setData(result); setPinned(null); setHovered(null); }).catch((e) => {
      if (e.name !== 'AbortError') setError(String(e));
    }).finally(() => { if (!controller.signal.aborted) setBusy(false); });
    return () => controller.abort();
  }, [revision, initialResults]);
  useEffect(() => {
    const navigate = () => {
      const route = readRoute(); setSlice(route.slice);
      if (route.slice) setFocus(route.slice);
      if (route.metric) setMetric(route.metric);
      setHovered(null); setPinned(null);
    };
    window.addEventListener('popstate', navigate);
    window.addEventListener('hashchange', navigate);
    return () => { window.removeEventListener('popstate', navigate); window.removeEventListener('hashchange', navigate); };
  }, []);

  const meta = METRICS.find((m) => m.key === metric)!;
  const inspected = hovered ?? (pinned && matchesFocus(pinned, focus) ? pinned : null);
  const product = data?.products.find((p) => p.id === inspected?.product);
  const visible = data?.rows.filter((r) => r[metric] != null && matchesFocus(r, focus)).length ?? 0;
  const total = data?.rows.filter((r) => r[metric] != null).length ?? 0;
  const changeFocus = (next: Focus) => { setFocus(next); setPinned(null); setHovered(null); };
  const showAll = () => {
    changeFocus(NO_FOCUS);
    if (slice) { setSlice(null); history.pushState(null, '', '#salt04'); }
  };
  const openSlice = async (selection = focus) => {
    if (document.fullscreenElement) await document.exitFullscreen();
    const next = selection.product ? { product: selection.product, n: null } : { product: null, n: selection.n };
    setSlice(next); setHovered(null); setFocus(next);
    history.pushState(null, '', sliceHash(next, metric));
  };
  const switchMetric = (next: ParameterMetric) => {
    setMetric(next);
    if (slice) history.replaceState(null, '', sliceHash(slice, next));
  };
  const backToSpace = () => { setSlice(null); setHovered(null); history.pushState(null, '', '#salt04'); };
  const stepSlice = (direction: -1 | 1) => {
    if (!ordered) return;
    const navigation = sliceNavigation(ordered, slice ?? focus);
    const next = direction < 0 ? navigation.previous : navigation.next;
    if (next) { if (slice) void openSlice(next); else changeFocus(next); }
  };
  useEffect(() => {
    const handle = (event: globalThis.KeyboardEvent) => {
      if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
      if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
      if (focus.product == null && focus.n == null) return;
      if (event.target instanceof Element && event.target.closest('input, select, textarea, [contenteditable="true"]')) return;
      event.preventDefault(); stepSlice(event.key === 'ArrowLeft' ? -1 : 1);
    };
    window.addEventListener('keydown', handle);
    return () => window.removeEventListener('keydown', handle);
  }, [ordered, focus, slice, metric]);

  return <section className="ps-page" style={{ '--metric-color': meta.color } as CSSProperties}>
    <header className="ps-heading">
      <div><span className="kicker">SALT04 · PARAMETER LANDSCAPE</span><h1>{t('SALT04 · 参数研究', 'SALT04 · Parameter research')}</h1>
        <p>{t('观察曲面的高低起伏，抽取截面，再展开到二维细看。', 'Explore the surface, extract a slice, then open it in 2D.')}</p></div>
      <div className="ps-heading-meta">
        {data && <div className="ps-counts"><span><b>{data.products.length}</b>{t('品种', 'PRODUCTS')}</span><span><b>{data.ns.length}</b>{t('N 参数', 'N VALUES')}</span><span><b>{data.rows.length}</b>{t('组结果', 'RESULTS')}</span></div>}
        <button className="ps-refresh" disabled={busy} onClick={() => setRevision((r) => r + 1)}>{busy ? t('读取中…', 'Loading…') : t('刷新结果 ↻', 'Refresh ↻')}</button>
      </div>
    </header>
    {error && <p className="ps-message ps-error" role="alert">{t('结果读取失败：', 'Could not load results: ')}{error}</p>}
    {!data && !error && <p className="ps-message" role="status">{t('正在读取 SALT04 结果…', 'Loading SALT04 results…')}</p>}
    {data && !data.rows.length && <p className="ps-message">{t('还没有保存的 SALT04 指标结果。', 'No saved SALT04 metrics yet.')}</p>}
    {data && data.rows.length > 0 && <>
      <div className="ps-metric-cubes" role="group" aria-label={t('选择三维指标', 'Choose a 3D metric')}>
        {METRICS.map((item, i) => {
          const values = data.rows.flatMap((r) => r[item.key] == null ? [] : [r[item.key]!]);
          return <button key={item.key} className={`ps-metric-cube${metric === item.key ? ' is-active' : ''}`}
            style={{ '--cube-color': item.color } as CSSProperties} aria-pressed={metric === item.key}
            aria-label={t(`查看${item.cn}三维图`, `View ${item.en} in 3D`)} onClick={() => switchMetric(item.key)}>
            <div className="ps-cube-copy"><span className="ps-cube-index">0{i + 1} / {item.key === 'sharpe' ? 'QUALITY' : item.key === 'annual_return' ? 'RETURN' : 'RISK'}</span>
              <strong>{item.title}</strong><span className="ps-cube-cn">{t(item.cn, item.en)}</span>
              <small>{item.direction === 'higher' ? t('数值越高越好', 'Higher is better') : t('数值越低越好', 'Lower is better')}</small></div>
            <MetricCube data={data} metric={item.key} />
            <div className="ps-cube-footer"><span>{values.length ? `${formatMetric(Math.min(...values), item.key)} — ${formatMetric(Math.max(...values), item.key)}` : '—'}</span>
              <span>{metric === item.key ? t('正在观察', 'VIEWING') : t('进入空间 ↗', 'EXPLORE ↗')}</span></div>
          </button>;
        })}
      </div>

      {slice && <ParameterSlice data={ordered!} metric={metric} focus={slice} onBack={backToSpace} onNavigate={openSlice} onAll={showAll} onStep={stepSlice} />}
      <div className="ps-explorer" aria-busy={busy} hidden={slice != null}>
        <ParameterSpace data={ordered!} metric={metric} focus={focus} focusMode={focusMode}
          onFocus={setFocus} onInspect={setHovered} onPick={setPinned} onOpenSlice={() => openSlice()} onStep={stepSlice} onAll={showAll} />
        <aside className="ps-sidebar">
          <div className="ps-focus-panel">
            <div className="ps-panel-title"><h2>{t('聚焦切片', 'Focus a slice')}</h2><button onClick={showAll} disabled={focus.n == null && focus.product == null}>{t('返回全部', 'Show all')}</button></div>
            <div className="ps-field"><span>{t('N 参数', 'N parameter')}</span>
              <Stepper label={t('聚焦 N 参数', 'Focus N')} value={focus.n ?? ''}
                options={[{ value: '', label: t('全部 N', 'All N values') }, ...data.ns.map(n => ({ value: n, label: `N = ${n}` }))]}
                onChange={n => changeFocus({ ...focus, n: n === '' ? null : n })}/></div>
            <div className="ps-field"><span>{t('品种', 'Product')}</span>
              <SearchChoice label={t('聚焦品种', 'Focus product')} value={focus.product ?? ''}
                options={[{ value: '', label: t('全部品种', 'All products') }, ...ordered!.products.map(p => ({
                  value: p.id, label: `${p.code} · ${t(p.name, p.id.split('.')[0])}`, search: p.name,
                }))]} onChange={value => changeFocus({ ...focus, product: value || null })}/></div>
            <div className="ps-click-mode"><span>{t('点击图中点时聚焦', 'Click a point to focus')}</span>
              <Segmented label={t('点击聚焦方式', 'Point focus mode')} value={focusMode}
                options={[{ value: 'product', label: t('品种', 'Product') }, { value: 'n', label: 'N' }]} onChange={setFocusMode}/>
            </div>
            <p className="ps-focus-status" aria-live="polite"><b>{visible}</b><span>/ {total} {t('个点高亮', 'points highlighted')}</span></p>
            <p className="ps-focus-note">{t('点击轴标签聚焦；← → 切换切片。两个条件同时选择时，高亮交点。', 'Click an axis label to focus; ← → switch slices. Choose both filters for their intersection.')}</p>
            <button className="ps-open-slice" disabled={focus.product == null && focus.n == null} onClick={() => openSlice()}>{t('展开二维截面 ↗', 'Open slice in 2D ↗')}</button>
          </div>
          <div className="ps-inspector" aria-live="polite">
            <span className="ps-panel-eyebrow">{t('当前观察', 'POINT INSPECTOR')}</span>
            {inspected && product ? <>
              <div className="ps-point-id"><strong>{product.code}</strong><span>N = {inspected.n}</span></div>
              <p className="ps-product-name">{t(product.name, product.id)}</p>
              <dl>{METRICS.map((m) => <div key={m.key} className={m.key === metric ? 'is-current' : ''}>
                <dt><i style={{ background: m.color }} />{t(m.cn, m.en)}</dt><dd>{formatMetric(inspected[m.key], m.key)}</dd>
              </div>)}</dl>
            </> : <div className="ps-inspector-empty"><span aria-hidden="true">⌖</span><p>{t('悬停查看数值', 'Hover to inspect a point')}</p><small>{t('点击保留该点，并聚焦对应切片。', 'Click to pin its values and focus a slice.')}</small></div>}
          </div>
          <div className="ps-axis-key"><span><b>X</b>N</span><span><b>Y</b>{t(meta.cn, meta.en)}</span><span><b>Z</b>{t('品种', 'Product')}</span></div>
        </aside>
      </div>
      <footer className="ps-method"><span>SALT04</span><p>{t('年化收益沿用固定本金年化口径；最大回撤 = 累计盈亏从前高（含起点）回落的最大金额 ÷ 同一本金，以正值表示。品种是离散类别，曲面连接仅用于比较起伏。', 'Annualized return uses fixed initial capital; max drawdown is the largest fall of cumulative PnL from its prior peak (starting at zero) divided by the same capital, shown as a positive magnitude. Products are categories; the connecting surface is a visual comparison.')}</p></footer>
    </>}
  </section>;
}
