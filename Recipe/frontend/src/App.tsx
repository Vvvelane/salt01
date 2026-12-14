import { lazy, Suspense, useEffect, useMemo, useState } from 'react';
import { api, STATIC_MODE } from './api';
import { useLanguage } from './i18n';
import { MarketWorkspace } from './market/MarketWorkspace';
import { ProductSearch } from './market/ProductSearch';
import { readSaved, save } from './market/products';
import type { Product, Universe } from './types';

const Tree = lazy(() => import('./views/Tree').then(m => ({default:m.Tree})));
const Factors = lazy(() => import('./views/Factors').then(m => ({default:m.Factors})));
const Salt03 = lazy(() => import('./views/Salt03').then(m => ({default:m.Salt03})));
const Parameters = lazy(() => import('./views/Parameters').then(m => ({default:m.Parameters})));

type Page = 'market' | 'tree' | 'salt03' | 'salt04';
function readRoute() {
  const [key, section, strategy] = location.hash.slice(1).split('?')[0].split('/');
  let page: Page = STATIC_MODE && !key ? 'tree' : 'market';
  if (key === 'tree' || key === 'factors') page = 'tree';
  if (key === 'salt03' || key === 'events') page = 'salt03';
  if (key === 'salt04') page = 'salt04';
  return { page, results:key === 'factors' || (key === 'tree' && section === 'results'), strategy };
}
export function App() {
  const { language, toggleLanguage, t } = useLanguage();
  const [route, setRoute] = useState(readRoute);
  const [universe, setUniverse] = useState<Universe>();
  const [error, setError] = useState(''), [revision, retry] = useState(0);
  const [selected, setSelected] = useState(() => readSaved<string>('selected','DCE.JM'));
  const [search, setSearch] = useState(false), [symbolRequest, setSymbolRequest] = useState(0);
  const [frameworkSeen, setFrameworkSeen] = useState(false);
  const products = useMemo(() => universe?.exchanges.flatMap(ex => ex.products) ?? [], [universe]);
  const product = products.find(p => p.id === selected) ?? products.find(p => p.id === 'DCE.JM') ?? products[0];
  useEffect(() => {
    if (STATIC_MODE) return;
    const controller = new AbortController(); setError('');
    api.universe(controller.signal).then(setUniverse).catch(e => { if (!controller.signal.aborted) setError(e.message); });
    return () => controller.abort();
  }, [revision]);
  useEffect(() => {
    const update = () => setRoute(readRoute());
    window.addEventListener('hashchange', update); window.addEventListener('popstate', update);
    return () => { window.removeEventListener('hashchange',update); window.removeEventListener('popstate',update); };
  }, []);
  useEffect(() => {
    if (STATIC_MODE) return;
    const key = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.isComposing || e.keyCode === 229) return;
      const editing = e.target instanceof Element && e.target.closest('input,select,textarea,[contenteditable=true]');
      if (((e.metaKey || e.ctrlKey) && (e.key.toLowerCase() === 'k' || e.code === 'Space')) || (!editing && e.key === '/')) {
        e.preventDefault(); setSearch(true);
      }
    };
    window.addEventListener('keydown',key);
    return () => window.removeEventListener('keydown',key);
  }, []);
  const go = (hash: string) => {
    if (location.hash !== '#' + hash) location.hash = hash;
    setRoute(readRoute());
  };
  function choose(p: Product) {
    setSearch(false); save('selected',p.id); setSelected(p.id); setSymbolRequest(n=>n+1);
    if(route.page !== 'market') go('market');
  }
  const openResults = (strategy?: string) => go('tree/results' + (strategy ? '/' + encodeURIComponent(strategy) : ''));
  const tabs: [Page,string][] = [['market',t('行情','Market')],['tree',t('因子树','Factor tree')],['salt03','SALT03'],['salt04','SALT04']];
  return <div className="app-shell recipe-terminal" data-page={route.page}>
    <header className="terminal-nav">
      <button type="button" className="terminal-brand" onClick={()=>go('market')}>Recipe</button>
      <nav aria-label={t('主导航')}>{tabs.map(([id,label])=><button type="button" key={id} aria-current={route.page===id?'page':undefined} onClick={()=>go(id)}>{label}</button>)}</nav>
      {!STATIC_MODE && <button type="button" className="open-symbols" onClick={()=>setSearch(true)}><span>⌕　{t('搜索品种','Find instrument')}</span><kbd>⌘ K</kbd></button>}
      <button type="button" className="terminal-language" aria-label={language==='en'?'切换为中文':'Switch to English'} onClick={toggleLanguage}>{language==='en'?'中文':'EN'}</button>
    </header>
    <main>
      {route.page==='market' && (STATIC_MODE ? <div className="market-message">{t('本地 Recipe 提供历史行情和回放。','Market data and replay are available in local Recipe.')}</div> :
        <MarketWorkspace product={product} universe={universe} choose={choose} symbolRequest={symbolRequest} searching={search}
          search={()=>setSearch(true)} error={error} retry={()=>retry(n=>n+1)}/>)}
      {route.page==='tree' && <nav className="tree-tabs" aria-label={t('因子树视图','Factor tree views')}>
        <button aria-current={!route.results?'page':undefined} onClick={()=>go('tree')}>{t('因子树','Factor tree')}</button>
        <button aria-current={route.results?'page':undefined} onClick={()=>openResults()}>{t('回测结果','Backtest results')}</button></nav>}
      <Suspense fallback={<div className="market-message">{t('读取中…','Loading…')}</div>}>
        {route.page==='tree' && (route.results ? <Factors key={route.strategy ?? 'collection'} initialStrategy={route.strategy} showWelcome={!frameworkSeen} onWelcomeSeen={()=>setFrameworkSeen(true)}/> : <Tree onResults={openResults}/>)}
        {route.page==='salt03' && <Salt03/>}
        {route.page==='salt04' && <Parameters/>}
      </Suspense>
    </main>
    {search && <ProductSearch products={products} choose={choose} dismiss={()=>setSearch(false)} error={error}/>}
  </div>;
}
