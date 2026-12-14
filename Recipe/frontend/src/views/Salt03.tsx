import { useCallback, useEffect, useState } from 'react';
import { api, STATIC_MODE } from '../api';
import { useLanguage } from '../i18n';
import { englishName, readSaved, save } from '../market/products';
import {
  displayScale, esName, labelName, ES_METHODS, LABEL_METHODS, labelPairs, numericChoices, pairKey, preferredRun,
  type AvailableRun, type AvailableRuns, type Salt03Configuration, type Salt03Summary,
} from '../salt03';
import { SearchChoice, Segmented, Stepper } from '../components/ResearchControls';
import { Salt03Projection } from '../components/salt03/Salt03Projection';
import { Salt03Canvas, type SceneDetails } from '../components/salt03/Salt03Canvas';
import { buildEdges, NODES, type Hit, type NodeId } from '../components/salt03/architecture';
import './salt03.css';

const formatCount = (value: number) => value.toLocaleString('en-US', { maximumFractionDigits: 0 });
const formatRatio = (value: number | null | undefined, digits = 3) => value == null ? '—' : value.toFixed(digits);

type Translate = ReturnType<typeof useLanguage>['t'];
type Query<T> = (signal: AbortSignal) => Promise<T>;

function useQuery<T>(query: Query<T> | null) {
  const [result, setResult] = useState<{ query: Query<T>; data?: T; error?: string }>();
  useEffect(() => {
    if (!query) return;
    const controller = new AbortController();
    query(controller.signal).then(data => {
      if (!controller.signal.aborted) setResult({ query, data });
    }).catch(error => {
      if (!controller.signal.aborted) setResult({ query, error: String(error.message ?? error) });
    });
    return () => controller.abort();
  }, [query]);
  return result?.query === query ? result : undefined;
}

export function Salt03() {
  const { t } = useLanguage();
  if (STATIC_MODE) return <section className="rx-static"><h1>{t('研究监控', 'Research monitor')}</h1>
    <p>{t('在本地 Recipe 打开此页，读取各品种的 SALT03 产物。', 'Open this page in local Recipe to read SALT03 outputs.')}</p></section>;
  return <Monitor/>;
}

type Selection = Pick<Salt03Configuration, 'es' | 'label' | 'k_l' | 'horizon' | 'k_e' | 'k_g'>;
function Monitor() {
  const { t } = useLanguage();
  const [revision, setRevision] = useState(0);
  const [preferredId, setPreferredId] = useState(() => readSaved<string>('salt03Configuration', ''));
  const [projecting, setProjecting] = useState(false);
  const [scope, setScope] = useState(() => readSaved<string>('salt03Product', ''));
  const [compare, setCompare] = useState(false);
  const [copied, setCopied] = useState<string>();
  const [copyText, setCopyText] = useState<string>();
  const fetchCatalog = useCallback((signal: AbortSignal) => api.salt03Catalog(signal), [revision]);
  const catalogLoad = useQuery(fetchCatalog);
  const catalog = catalogLoad?.data;
  const options = catalog?.configurations ?? [];
  const product = catalog?.products.some(item => item.id === scope) ? scope : '';
  const eligible = product ? options.filter(item => item.products.includes(product)) : options;
  const remembered = options.find(item => item.id === preferredId);
  const config = eligible.find(item => item.id === preferredId) ?? preferredRun(eligible, remembered);
  const selection = config;
  const id = config?.id;
  const fetchSummary = useCallback((signal: AbortSignal) => api.salt03Summary(id!, product, signal), [id, product, revision]);
  const summaryLoad = useQuery(id ? fetchSummary : null);
  const summary = summaryLoad?.data;
  const viewKey = `${id}/${product}/${revision}`;
  const noResult = Boolean(catalog && options.length && !config);
  const reference = config && options.find(item => item.es === 'ES0_DailyAll' && config.es !== item.es &&
    item.label === config.label && item.k_l === config.k_l && item.horizon === config.horizon &&
    item.k_g === config.k_g && item.version === config.version && item.holdout_start === config.holdout_start &&
    item.data_end === config.data_end && (product ? item.products.includes(product) : item.products.join() === config.products.join()));
  const referenceId = reference?.id;
  const fetchReference = useCallback((signal: AbortSignal) => api.salt03Summary(referenceId!, product, signal), [referenceId, product, revision]);
  const referenceLoad = useQuery(compare && referenceId ? fetchReference : null);
  const referenceSummary = referenceLoad?.data;
  const matchedReference = summary && referenceSummary && summary.products.length === referenceSummary.products.length &&
    summary.products.every((item, index) => item.product === referenceSummary.products[index].product && item.start === referenceSummary.products[index].start) ? referenceSummary : undefined;

  const selectRun = (item: AvailableRun) => {
    setPreferredId(item.id);
    save('salt03Configuration', item.id);
    setCopyText(undefined);
  };
  const instruments = [{ value: '', label: t('全体品种', 'All instruments') }, ...(catalog?.products ?? []).filter(item => options.some(run => run.products.includes(item.id))).map(item => ({
    value: item.id, label: `${item.id} · ${t(item.name, englishName({ ...item, code: item.id.split('.')[1] }))}`,
    search: `${item.name} ${englishName({ ...item, code: item.id.split('.')[1] })}`,
  }))];
  const selectProduct = (value: string) => { setScope(value); save('salt03Product', value); };

  const copySnapshot = async () => {
    if (!summary) return;
    const text = JSON.stringify({ ...summary, holdout_outcomes: 'excluded', training: 'not run',
      reference: matchedReference && { configuration: matchedReference.configuration, counts: matchedReference.counts, dependence: matchedReference.dependence },
    }, null, 2);
    try {
      await navigator.clipboard.writeText(text);
      setCopied(viewKey);
      setCopyText(undefined);
    } catch { setCopyText(text); }
  };
  const sourceFault = catalogLoad?.error ?? summaryLoad?.error ?? (catalog && !options.length ? t('尚无可读取的 SALT03 产物。', 'No readable SALT03 outputs.') : null);
  const state = summary ? t('本地产物', 'Local outputs') : noResult ? t('组合未生成', 'Combination not generated') :
    sourceFault ? t('产物不可用', 'Outputs unavailable') : t('读取产物', 'Reading outputs');

  const controls = (node: NodeId) => {
    if (node === 'market') return <>
      {catalog && <SearchChoice label={t('品种', 'Instrument')} value={product} options={instruments} onChange={selectProduct}/>}
      {sourceFault && <p className="rx-module-note" role="alert">{sourceFault}</p>}
      <div className="rx-module-actions">
        <button type="button" onClick={() => setRevision(value => value + 1)}>{t('刷新产物', 'Refresh outputs')}</button>
        <button type="button" onClick={copySnapshot} disabled={!summary}>{copied === viewKey ? t('已复制', 'Copied') : t('复制诊断', 'Copy diagnostics')}</button>
      </div>
      {copyText && <textarea aria-label={t('诊断内容', 'Diagnostics text')} readOnly value={copyText} onFocus={event => event.currentTarget.select()}/>}
    </>;
    if (!config) return <p className="rx-module-note">{t('没有可用配置。', 'No available configurations.')}</p>;
    return <>
      <ModuleSettings node={node} options={eligible} config={config} onSelect={selectRun}/>
      {node === 'label' && <div className="rx-module-actions"><button type="button" onClick={() => setProjecting(true)}>
        {t('打开市场状态投影', 'Open market state projection')}</button></div>}
      {node === 'es' && reference && <div className="rx-module-actions"><button type="button" aria-pressed={compare}
        onClick={() => setCompare(value => !value)}>{t('对照 ES0', 'Compare ES0')}</button></div>}
      {node === 'es' && referenceLoad?.error && <p className="rx-module-note" role="status">{referenceLoad.error}</p>}
      {noResult && <p className="rx-module-note" role="status">{t('该组合尚无完整产物。', 'No complete outputs for this combination.')}</p>}
    </>;
  };

  return <section className="rx-workbench">
    <Salt03Canvas summary={summary} sampling={selection?.es} describe={hit => describeHit(hit, summary, matchedReference, t, selection)}
      controls={controls} onProjection={config ? () => setProjecting(true) : undefined} heading={<header className="rx-heading">
        <div className="rx-heading-kicker"><span/> SALT03 <small>/ AFML</small></div>
        <h1>{t('研究系统', 'Research system')}</h1>
        <p className={sourceFault || noResult ? 'is-error' : ''}>{sourceFault || summary || noResult ? '●' : '◌'} {state}
          {summary && <span>　{summary.products.length}{t(' 个品种', ' instruments')}
            {summary.missing.length ? ` · ${t('缺失', 'missing')} ${summary.missing.length}` : ''}</span>}
        </p>
      </header>} overview={<section className="rx-overview" aria-label={t('研究概览', 'Research overview')}>
        {selection && <div className="rx-current-config"><b>{esName(selection.es)}</b>
          <span>{labelName(selection.label)} · {displayScale(selection.k_l)} / {selection.horizon}</span></div>}
        {summary && <dl>
          <div><dt>{t('合格标签', 'Eligible labels')}</dt><dd>{formatCount(summary.counts.label)}</dd></div>
          <div><dt>{t('平均唯一性', 'Mean uniqueness')}</dt><dd>{formatRatio(summary.dependence.mean)}</dd></div>
          <div><dt>{t('唯一性之和', 'Total uniqueness')}</dt><dd>{formatCount(summary.dependence.sum)}</dd></div>
          {matchedReference && <div><dt>ES0 · {t('合格标签', 'Eligible labels')}</dt><dd>{formatCount(matchedReference.counts.label)}</dd></div>}
        </dl>}
        {config && <button className="rx-projection-launch" type="button" onClick={() => setProjecting(true)}>{t('市场状态投影', 'Market state projection')} <span>↗</span></button>}
        <p>{t('指向模块调参', 'Point to a module for settings')}</p>
      </section>}/>
    {config && <Salt03Projection open={projecting} onClose={() => setProjecting(false)}
      configuration={config} options={eligible} onSelect={selectRun} product={product} instruments={instruments} onProductChange={selectProduct} revision={revision}/>}
  </section>;
}

function ModuleSettings({ node, options, config, onSelect }: {
  node: NodeId; options: AvailableRuns; config: AvailableRun; onSelect: (item: AvailableRun) => void;
}) {
  const { t } = useLanguage();
  const pick = (items: AvailableRuns) => {
    const next = preferredRun(items, config);
    if (next) onSelect(next);
  };
  const cohort = options.filter(item => item.es === config.es && item.label === config.label &&
    item.version === config.version && item.holdout_start === config.holdout_start && item.data_end === config.data_end);
  const kE = cohort.filter(item => item.k_e != null && item.k_g === config.k_g && pairKey(item) === pairKey(config));
  const kG = cohort.filter(item => item.k_e === config.k_e && pairKey(item) === pairKey(config));
  const pairs = cohort.filter(item => item.k_e === config.k_e && item.k_g === config.k_g);
  if (node === 'es') {
    const variants = options.filter(item => item.es === config.es && item.label === config.label && pairKey(item) === pairKey(config) &&
      item.k_e === config.k_e && item.k_g === config.k_g);
    return <div className="rx-module-fields">
      <Segmented label="ES" value={config.es} options={ES_METHODS.map(item => ({
        ...item, disabled: !options.some(run => run.es === item.value),
      }))} onChange={es => pick(options.filter(item => item.es === es))}/>
      {kE.length > 0 && <div className="rx-parameter-control"><span>kE</span><Stepper label="kE" value={config.k_e}
        options={numericChoices(kE, run => run.k_e!, run => displayScale(run.k_e!), (a, b) => a.k_e! - b.k_e!)}
        onChange={value => pick(kE.filter(item => item.k_e === value))}/></div>}
      {variants.length > 1 && <details><summary>{t('高级设置', 'Advanced settings')}</summary>
        <SearchChoice label={t('产物版本', 'Artifact version')} value={config.id}
          options={variants.map(item => ({ value: item.id, label: `${item.version} · ${item.holdout_start}` }))}
          onChange={id => pick(variants.filter(item => item.id === id))}/></details>}
    </div>;
  }
  if (node === 'gap') return <div className="rx-parameter-control"><span>kG</span><Stepper label="kG" value={config.k_g}
    options={numericChoices(kG, run => run.k_g, run => displayScale(run.k_g), (a, b) => a.k_g - b.k_g)}
    onChange={value => pick(kG.filter(item => item.k_g === value))}/></div>;
  if (node !== 'label') return null;
  return <div className="rx-module-fields">
    <Segmented label="Label" value={config.label} options={LABEL_METHODS.map(item => ({
      ...item, disabled: !options.some(run => run.es === config.es && run.label === item.value),
    }))} onChange={label => pick(options.filter(item => item.es === config.es && item.label === label))}/>
    <div className="rx-parameter-control"><span>kL / T</span><Stepper label="kL / T" value={pairKey(config)} options={labelPairs(pairs)}
      onChange={pair => pick(pairs.filter(item => pairKey(item) === pair))}/></div>
  </div>;
}

function describeHit(hit: Hit, summary: Salt03Summary | undefined, reference: Salt03Summary | undefined, t: Translate, selection?: Selection): SceneDetails {
  const c = summary?.counts;
  const p = summary?.configuration ?? selection;
  const metric = (label: string, value: number | string | undefined): [string, string] => [label, typeof value === 'number' ? formatCount(value) : value ?? '—'];
  if (hit.kind === 'edge') {
    const edge = buildEdges(summary).find(candidate => candidate.id === hit.id)!;
    const from = NODES[edge.from], to = NODES[edge.to];
    const descriptions: Record<string, string> = {
      candidates: t('各品种可在日收盘观察的样本。', 'Candidates at the instrument’s daily close.'),
      sampled: t('所选 ES 送去检查首开盘跳空的事件。', 'Selected events sent to the entry-gap check.'),
      qualified: t('首开盘通过跳空门槛的事件。', 'Entries within the opening-gap limit.'),
      labels: t('统计窗口内已有可用标签，等待 Feature 拼接。', 'Usable development labels await the feature join.'),
      'excluded-es': t('当前 ES 未选中的候选日。', 'Candidate sessions omitted by the selected ES.'),
      'excluded-gap': t('跳空超限、开盘数据不可用或开盘跨入 Hold-out。', 'Excessive gap, unavailable entry, or entry crossing hold-out.'),
      'excluded-label': t('标签缺失、未成熟或结果跨入 Hold-out。', 'Unavailable or immature labels, or outcomes crossing hold-out.'),
      matrix: t('拼接后的 Feature Matrix 进入分折。', 'The joined feature matrix enters the CV split.'),
      'train-candidates': t('每个 Fold 的候选训练集进入时间隔离检查。', 'Candidate training rows enter temporal isolation checks.'),
      'train-legal': t('通过 Purging 和 Embargo 的样本进入拟合。', 'Rows that pass purge and embargo enter fitting.'),
      'test-split': t('同一 Fold 的验证样本单独保留。', 'Validation rows stay separate within each fold.'),
      'fit-result': t('拟合结果用于该 Fold 的样本外预测。', 'The fitted model supplies out-of-sample predictions for its fold.'),
      'validation-result': t('验证结果与样本外预测对齐。', 'Validation outcomes are aligned with out-of-sample predictions.'),
      selection: t('CV 评价确定配置后，进入最终拟合。', 'Configuration selected by CV enters final fitting.'),
      'holdout-gate': t('最终拟合完成后才进入冻结检验窗口。', 'The frozen test window is used after final fitting.'),
    };
    return { title: `${t(from.zh, from.name)} → ${t(to.zh, to.name)}`, text: descriptions[edge.id],
      metrics: edge.count == null ? undefined : [metric(t('样本', 'Samples'), edge.count)] };
  }
  const node = NODES[hit.id];
  const title = t(node.zh, node.name);
  const es0 = p?.es === 'ES0_DailyAll';
  const status = metric(t('状态', 'State'), t('未运行', 'Not run'));
  switch (hit.id) {
    case 'market': return { title, text: t('各品种的日线和可采样交易日。', 'Daily bars and eligible sampling sessions per instrument.'),
      metrics: [metric(t('候选交易日', 'Candidate sessions'), c?.market), metric(t('统计起点', 'Development start'), summary?.start),
        metric(t('产物版本', 'Artifact version'), summary?.configuration.version)] };
    case 'es': return { title, text: es0 ? t('每日采样，候选事件直接通过。', 'Daily sampling passes each candidate through.') : t('CUSUM 从日收盘候选集合选出事件。', 'CUSUM selects events from daily-close candidates.'),
      metrics: [metric('ES', p ? esName(p.es) : undefined), ...(es0 ? [] : [metric('kE', p?.k_e == null ? undefined : displayScale(p.k_e))]),
        metric(t('选中', 'Selected'), c?.es), ...(reference ? [metric('ES0', reference.counts.es)] : [])] };
    case 'gap': return { title, text: t('下个交易日首开盘的跳空资格检查。', 'Checks the gap at the following session’s first open.'),
      metrics: [metric('kG', p?.k_g == null ? undefined : String(p.k_g)), metric(t('通过', 'Passed'), c?.gap),
        metric(t('排除', 'Excluded'), c ? c.es - c.gap : undefined),
        ...(summary?.reasons.gap.excluded_gap ? [metric(t('其中跳空超限', 'Above gap limit'), summary.reasons.gap.excluded_gap)] : [])] };
    case 'label': return { title, text: t('从参考开盘出发，记录首次触壁或到期。', 'Tracks first barrier touch or expiry from the reference open.'),
      metrics: [metric('kL / T', p ? `${displayScale(p.k_l)} / ${p.horizon}` : undefined), metric(t('合格标签', 'Usable labels'), c?.label),
        metric(t('平均唯一性', 'Mean uniqueness'), formatRatio(summary?.dependence.mean)),
        metric(t('唯一性之和', 'Total uniqueness'), summary?.dependence.sum), ...(reference ? [metric('ES0', reference.counts.label)] : [])] };
    case 'drain': return { title, text: t('汇总采样、跳空与标签三个阶段的排除量。', 'Total exclusions from sampling, entry gaps, and labeling.'),
      metrics: [metric('ES', c ? c.market - c.es : undefined), metric('Gap', c ? c.es - c.gap : undefined), metric('Label', c ? c.gap - c.label : undefined)] };
    case 'feature': return { title, text: t('用事件键拼接预测时点可用的特征，并检查缺失。', 'Join the features available at prediction time by event key.'), metrics: [status] };
    case 'cv': return { title, text: t('每个 Fold 分成候选训练集和验证集。', 'Each fold separates candidate training rows from validation.'), metrics: [status] };
    case 'purge': return { title, text: t('剔除信息重叠的候选训练样本，保留合规训练集。', 'Remove overlapping training rows and retain the legal training set.'), metrics: [status] };
    case 'fit': return { title, text: t('每个 Fold 使用合法训练集拟合。', 'Fit on the legal training set for each fold.'), metrics: [status] };
    case 'validation': return { title, text: t('折内验证样本，用于样本外评价。', 'Validation rows reserved for out-of-sample evaluation.'), metrics: [status] };
    case 'oos': return { title, text: t('汇总各折的样本外预测与评价。', 'Collect out-of-sample predictions and scores across folds.'), metrics: [status] };
    case 'final': return { title, text: t('选定配置后，用合法开发数据拟合最终模型。', 'Fit the selected configuration on legal development data.'), metrics: [status] };
    case 'holdout': return { title, text: t('独立冻结区，仅用于最终检验。', 'Frozen test window reserved for final evaluation.'),
      metrics: [metric(t('开始', 'Start'), summary?.configuration.holdout_start), metric(t('结束', 'End'), summary?.configuration.data_end)] };
  }
}

