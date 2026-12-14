import { useEffect, useMemo, useRef, useState } from 'react';
import { api } from '../../api';
import { useLanguage } from '../../i18n';
import { readSaved, save } from '../../market/products';
import { ES_METHODS, esName, labelName, labelPairs, pairKey, preferredRun,
  type AvailableRun, type AvailableRuns, type Salt03Projection as ProjectionData } from '../../salt03';
import { SearchChoice, Segmented, type Choice } from '../ResearchControls';
import { ProjectionPlot, anchorPoints, countFlags, isVisible, INITIAL_VIEWS, type Camera, type Counts, type Dimension, type Layers } from './ProjectionPlot';
import './projection.css';

const VISIBLE_LAYERS: Layers = { positive: true, negative: true, unlabelled: true };
const count = new Intl.NumberFormat('en-US');
const pct = new Intl.NumberFormat('en-US', { style: 'percent', maximumFractionDigits: 1 });
const dimensions = [{ value: '2D', label: '2D' }, { value: '3D', label: '3D' }] as const;

export function Salt03Projection({ open, onClose, configuration, options, onSelect, product, instruments, onProductChange, revision }: {
  open: boolean; onClose: () => void; configuration: AvailableRun; options: AvailableRuns;
  onSelect: (run: AvailableRun) => void; product: string; instruments: Choice<string>[];
  onProductChange: (product: string) => void; revision: number;
}) {
  const { t } = useLanguage();
  const dialog = useRef<HTMLDialogElement>(null);
  const cache = useRef(new Map<string, ProjectionData>());
  const [mode, setMode] = useState<Dimension>(() => readSaved('salt03ProjectionDimension', '2D'));
  const [layers, setLayers] = useState<Layers>(() => ({ ...VISIBLE_LAYERS, ...readSaved('salt03ProjectionLayers', {}) }));
  const [views, setViews] = useState(() => readSaved('salt03ProjectionCameras', INITIAL_VIEWS));
  const [region, setRegion] = useState<Counts>();
  const [result, setResult] = useState<{ key: string; data?: ProjectionData; error?: string }>();
  const key = `${revision}/${product}/${configuration.id}`;

  useEffect(() => {
    const element = dialog.current!;
    if (open && !element.open) element.showModal();
    if (!open && element.open) element.close();
  }, [open]);
  useEffect(() => { save('salt03ProjectionDimension', mode); }, [mode]);
  useEffect(() => { save('salt03ProjectionLayers', layers); }, [layers]);
  useEffect(() => {
    const timer = setTimeout(() => save('salt03ProjectionCameras', views), 100);
    return () => clearTimeout(timer);
  }, [views]);
  useEffect(() => {
    if (!open) return;
    const saved = cache.current.get(key);
    if (saved) { setResult({ key, data: saved }); return; }
    const controller = new AbortController();
    api.salt03Projection(configuration.id, product, controller.signal).then(data => {
      if (controller.signal.aborted) return;
      const entries = cache.current;
      if (entries.size >= 8) entries.delete(entries.keys().next().value!);
      entries.set(key, data);
      setResult({ key, data });
    }).catch(error => {
      if (!controller.signal.aborted) setResult({ key, error: String(error.message ?? error) });
    });
    return () => controller.abort();
  }, [open, key, configuration.id, product]);
  const data = result?.key === key ? result.data : cache.current.get(key);
  const error = result?.key === key ? result.error : undefined;
  const points = useMemo(() => anchorPoints(data?.points ?? [], mode), [data, mode]);
  const visible = useMemo(() => points.filter(point => isVisible(point, layers)).length, [points, layers]);
  const totals = useMemo(() => data && countFlags(data.points.map(point => point[3])), [data]);
  const esLabel = esName(configuration.es);
  const label = labelName(configuration.label);
  const cohort = options.filter(item => item.label === configuration.label && item.k_g === configuration.k_g &&
    item.version === configuration.version && item.holdout_start === configuration.holdout_start && item.data_end === configuration.data_end);
  const pairs = labelPairs(cohort);
  const methods = ES_METHODS.filter(item => cohort.some(run => run.es === item.value));
  const layersAvailable: { id: keyof Layers; text: string }[] = [
    { id: 'positive', text: '+1' },
    { id: 'negative', text: '−1' },
    { id: 'unlabelled', text: t('暂无有效标签', 'Without a valid label') },
  ];

  return <dialog ref={dialog} className="projection-dialog" aria-labelledby="projection-heading"
    onCancel={event => { event.preventDefault(); onClose(); }}>
    {open && <div className="projection-shell">
      <header className="projection-header">
        <div><p>{t('三重障碍', 'Triple Barrier')}</p>
          <h2 id="projection-heading">{t('市场状态投影', 'Market state projection')}</h2></div>
        <div className="projection-header-actions">
          <SearchChoice label={t('投影品种', 'Projection instrument')} value={product} options={instruments}
            onChange={value => { setRegion(undefined); onProductChange(value); }}/>
          <button type="button" autoFocus className="projection-close" aria-label={t('关闭市场状态投影', 'Close market state projection')} onClick={onClose}>×</button>
        </div>
      </header>
      <div className="projection-layout">
        <section className="projection-main" aria-label={t('市场状态空间', 'Market state space')}>
          <div className="projection-toolbar">
            <div className="projection-layers" role="group" aria-label={t('图层', 'Layers')}>
              {layersAvailable.map(({ id, text }) => <button type="button" key={id} aria-pressed={layers[id]}
                onClick={() => setLayers(old => ({ ...old, [id]: !old[id] }))}><i className={id}/>{text}</button>)}
            </div>
            <Segmented label={t('投影维度', 'Projection dimension')} value={mode} options={dimensions} onChange={setMode}/>
          </div>
          <div className="projection-field" aria-busy={!data && !error}>
            <ProjectionPlot key={product} points={points} mode={mode} layers={layers} baseline={configuration.es === 'ES0_DailyAll'} camera={views[mode] ?? INITIAL_VIEWS[mode]}
              onCamera={(view: Camera) => setViews(old => ({ ...old, [mode]: view }))} onRegion={setRegion}/>
            {(!visible || error) && <p className="projection-message" role={error ? 'alert' : 'status'}>
              {error ?? (data ? t('当前图层无可见事件。', 'No visible events in the current layers.') : t('读取品种产物…', 'Reading instrument outputs…'))}</p>}
          </div>
          <footer className="projection-foot">
            <span>{t('仅显示当前 ES 选中的事件', 'Showing events selected by the current ES')}</span>
            <span>{mode === '3D' ? t('拖拽旋转 · 滚轮缩放', 'Drag to orbit · scroll to zoom') : t('拖拽平移 · 滚轮缩放', 'Drag to pan · scroll to zoom')}</span>
          </footer>
        </section>
        <aside className="projection-sidebar">
          <section className="projection-config">
            <h3>ES × kL / T <small>{label}</small></h3>
            <div className="projection-matrix projection-matrix-runs" role="group" aria-label={t('ES × kL / T 组合', 'ES × kL / T combinations')}
              style={{ gridTemplateColumns: `minmax(76px, 1.66fr) repeat(${pairs.length}, minmax(0, 1fr))` }}>
              <span aria-hidden="true"/>
              {pairs.map(pair => <span key={pair.value} className="projection-col">{pair.label}</span>)}
              {methods.map(es => <div className="projection-matrix-row" key={es.value}>
                <b>{es.label}</b>
                {pairs.map(pair => {
                  const eligible = cohort.filter(item => item.es === es.value && pairKey(item) === pair.value);
                  const picked = es.value === configuration.es && pair.value === pairKey(configuration);
                  const missing = t('未生成', 'Not generated');
                  return <button type="button" key={pair.value} aria-label={`${es.label} × ${pair.label}${eligible.length ? '' : ` · ${missing}`}`}
                    aria-pressed={picked} disabled={!eligible.length} title={eligible.length ? undefined : missing}
                    onClick={() => { const next = preferredRun(eligible, configuration); if (next) onSelect(next); }}>
                    <span aria-hidden="true">{!eligible.length ? '–' : picked ? '✓' : '·'}</span>
                  </button>;
                })}
              </div>)}
            </div>
            <div className="projection-run-meta"><span>kE <b>{configuration.k_e ?? '—'}</b></span><span>kG <b>{configuration.k_g}</b></span></div>
          </section>
          <section className="projection-summary">
            <div className="projection-summary-title"><h3>{t('覆盖摘要', 'Coverage')}</h3><span>{esLabel} / {label}</span></div>
            <Stats totals={totals} region={data ? region : undefined}/>
            {data && <p>{t('显示', 'Visible')} {count.format(visible)} · {data.products} {t('品种', 'instruments')}
              {data.missing.length > 0 && <><br/>{t('产物缺失', 'Missing outputs')} {data.missing.join(', ')}</>}</p>}
            <p>{t('按品种计日 · 开发窗口 · 跳空筛选前交集', 'Instrument-days · development window · pre-gap intersection')}</p>
          </section>
          <details className="projection-advanced">
            <summary>{t('高级设置与口径', 'Advanced settings and definitions')}</summary>
            <p>{t('全候选保留开发窗口内可观察日收盘。ES0 和当前 ES 来自采样产物，Label 采用有效 ±1，结果须发生在 Hold-out 前。', 'Candidates are observable daily closes in development. ES0 and current ES come from sampling outputs. Label includes valid ±1 resolved before hold-out.')}</p>
            <p>{t('投影坐标使用 20 日等权滚动窗口。收益与真实波幅使用当日合约的前一交易日收盘作为基准。', 'Projection axes use equal-weight 20-session windows. Returns and true range use the previous close of the same contract.')}</p>
            <p>{t('产物版本', 'Version')} {configuration.version}</p>
          </details>
        </aside>
      </div>
    </div>}
  </dialog>;
}

function Stats({ totals, region }: { totals?: Counts; region?: Counts }) {
  const { t } = useLanguage();
  const entries: { label: string; className?: string; format: (value: Counts) => string }[] = [
    { label: t('全候选日', 'Candidates'), format: value => count.format(value.candidates) },
    { label: 'ES0', format: value => count.format(value.baseline) },
    { label: t('当前 ES', 'Current ES'), format: value => count.format(value.selected) },
    { label: t('当前 Label', 'Current Label'), format: value => count.format(value.label) },
    { label: 'ES ∩ Label', className: 'projection-intersection', format: value => count.format(value.intersection) },
    { label: t('交集 / ES0', 'Intersection / ES0'), format: value => value.baseline ? pct.format(value.intersection / value.baseline) : '—' },
    { label: t('交集 / 全候选', 'Intersection / candidates'), format: value => value.candidates ? pct.format(value.intersection / value.candidates) : '—' },
  ];
  return <table className="projection-counts"><thead><tr><th scope="col">{t('集合', 'Set')}</th><th scope="col">{t('全范围', 'Full scope')}</th>
    {region && <th scope="col">{t('框选内', 'Brushed')}</th>}</tr></thead><tbody>
    {entries.map(row => <tr className={row.className} key={row.label}><th scope="row">{row.label}</th>
      <td>{totals ? row.format(totals) : '—'}</td>{region && <td>{row.format(region)}</td>}</tr>)}
  </tbody></table>;
}
