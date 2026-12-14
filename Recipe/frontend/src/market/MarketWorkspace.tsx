import { useEffect, useRef, useState } from 'react';
import { api } from '../api';
import { SearchChoice } from '../components/ResearchControls';
import { useLanguage } from '../i18n';
import type { Product, Universe } from '../types';
import { englishName, exchanges, readSaved, save } from './products';
import { useChartEvents } from './ChartEvents';
import { SeriesView } from './SeriesView';
import type { Frequency } from './model';
import './terminal.css';

type Scope = 'all' | 'stars' | 'salt03' | 'salt04';
type Props = { universe?: Universe; product?: Product; choose: (p: Product) => void; symbolRequest: number;
  search: () => void; searching: boolean; error: string; retry: () => void };
function visible(p: Product, scope: Scope, stars: string[]) {
  return scope === 'all' || (scope === 'stars' ? stars.includes(p.id) : Boolean(p[scope]));
}

export function MarketWorkspace({universe, product, choose, symbolRequest, search, searching, error, retry}: Props) {
  const { t } = useLanguage();
  const [savedStars, setStars] = useState(() => readSaved<string[]>('favorites',[]));
  const stars = Array.isArray(savedStars) ? savedStars : [];
  const [scope, setScope] = useState<Scope>(() => {
    const s = readSaved<Scope>('scope','all');
    return ['stars','salt03','salt04'].includes(s) ? s : 'all';
  });
  const [eventMode, setEventMode] = useState(false);
  const [focus, setFocus] = useState(false);
  const [mobileList,setMobileList] = useState(false);
  const previousRequest = useRef(symbolRequest);
  const side = useRef<HTMLElement>(null);
  const starred = Boolean(product && stars.includes(product.id));
  function toggleStar() {
    if (!product) return;
    const next = starred ? stars.filter(id => id!==product.id) : [...stars,product.id];
    setStars(next); save('favorites',next);
  }
  function filter(next: Scope) { setScope(next); save('scope',next); }
  useEffect(() => {
    if (product && previousRequest.current !== symbolRequest && !visible(product,scope,stars)) filter('all');
    if(previousRequest.current!==symbolRequest)setMobileList(false);
    previousRequest.current = symbolRequest;
  }, [product, symbolRequest, scope, savedStars]);
  useEffect(() => {
    const selected = side.current?.querySelector<HTMLElement>('[aria-current="true"]');
    const group = selected?.closest('details');
    if (group) group.open = true;
    const list=side.current?.querySelector<HTMLElement>('.instrument-groups');
    if(selected&&list){
      const row=selected.getBoundingClientRect(), box=list.getBoundingClientRect();
      if(row.top<box.top+24||row.bottom>box.bottom)
        list.scrollTop+=row.top-box.top-list.clientHeight*.45;
    }
  }, [product?.id, symbolRequest, scope]);
  useEffect(() => {
    if (!focus) return;
    const old = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { document.body.style.overflow = old; };
  }, [focus]);
  function fullscreen() {
    if (focus) {
      setFocus(false);
      if (document.fullscreenElement) void document.exitFullscreen().catch(()=>{});
    } else {
      setFocus(true);
      // The focused layout remains usable in embedded browsers and after native Esc.
      void document.documentElement.requestFullscreen?.().catch(()=>{});
    }
  }
  const groups = universe?.exchanges.map(ex=>({...ex,products:ex.products.filter(p=>visible(p,scope,stars))})).filter(ex=>ex.products.length);
  const tabs: [Scope,string][] = [['all',t('全部','All')],['stars',t('自选','Watchlist')],['salt03','SALT03'],['salt04','SALT04']];
  return <div className={'market-terminal'+(focus?' market-focus':'')+(mobileList?' side-open':'')}>
    <button className="mobile-instruments" aria-expanded={mobileList} onClick={()=>setMobileList(v=>!v)}>{t('品种列表','Instruments')} ▾</button>
    <aside className="instrument-side" aria-label={t('品种列表','Instruments')} ref={side}>
      <div className="instrument-scopes">{tabs.map(([id,label])=><button key={id} aria-pressed={scope===id} onClick={()=>filter(id)}>{label}</button>)}</div>
      <div className="instrument-groups">
        {groups?.map(ex=><details open={scope==='stars'||ex.id===product?.id.split('.')[0]} key={ex.id}><summary>{t(exchanges[ex.id] ?? ex.id,ex.id)} <small>{ex.products.length}</small></summary>
          {ex.products.map(p=><button className="instrument-row" key={p.id} aria-current={p.id===product?.id} onClick={()=>{choose(p);setMobileList(false);}}>
            <span>{t(p.name,englishName(p))}</span><small>{stars.includes(p.id)?'★ ':''}{p.code}</small></button>)}</details>)}
        {groups?.length===0 && <p>{scope==='stars'?t('点品种名旁的 ☆ 加入自选。','Select ☆ next to an instrument to add it.'):t('目前没有品种','No instruments')}</p>}
      </div>
    </aside>
    <section className="market-main">
      {product ? <ProductDesk key={product.id} product={product} symbolRequest={symbolRequest} focus={focus}
        eventMode={eventMode} toggleEvents={()=>setEventMode(v=>!v)} onFocus={fullscreen} starred={starred} toggleStar={toggleStar} search={search} searching={searching}/> :
        <div className="market-message">{error || (universe?t('没有已发布的行情','No published bars'):t('正在读取品种…','Loading instruments…'))}
          {error && <button onClick={retry}>{t('重试','Retry')}</button>}</div>}
    </section>
  </div>;
}

function ProductDesk({product,symbolRequest,focus,onFocus,starred,toggleStar,search,searching,eventMode,toggleEvents}: {
  product:Product; symbolRequest:number; focus:boolean; onFocus:()=>void; starred:boolean;
  toggleStar:()=>void; search:()=>void; searching:boolean; eventMode:boolean; toggleEvents:()=>void;
}) {
  const { t } = useLanguage();
  const [freq, setFreq] = useState<Frequency>(()=>{
    const preferred=readSaved<Frequency>('frequency','daily')==='1min'?'1min':'daily';
    return product.main_freqs?.length&&!product.main_freqs.includes(preferred)?product.main_freqs[0]:preferred;
  });
  const [contract, setContract] = useState<string>();
  const [choosing, setChoosing] = useState(false);
  const [contracts, setContracts] = useState<{ contract:string; start:string; end:string }[]>();
  const [contractError,setContractError] = useState('');
  const [selection,setSelection] = useState<{anchor?:string; serial:number}>({serial:0});
  const events=useChartEvents(product.id,eventMode);
  const lastRequest=useRef(symbolRequest);
  useEffect(()=>{
    if(lastRequest.current===symbolRequest)return;
    lastRequest.current=symbolRequest;setContract(undefined);setChoosing(false);
    setSelection(old=>({serial:old.serial+1}));
  },[symbolRequest]);
  useEffect(()=>{
    if (!choosing || contracts) return;
    const ctrl = new AbortController(); setContractError('');
    api.contracts(product.id,ctrl.signal).then(result=>setContracts(result.contracts))
      .catch(e=>{if(!ctrl.signal.aborted)setContractError(e.message);});
    return ()=>ctrl.abort();
  },[choosing,contracts,product.id]);
  function navigate(f:Frequency, anchor?:string) {
    setFreq(f);save('frequency',f);setSelection(old=>({anchor,serial:old.serial+1}));
  }
  const available=contract?product.contract_freqs:product.main_freqs;
  const effectiveFreq=available?.length&&!available.includes(freq)?available[0]:freq;
  return <>
    <header className="instrument-heading">
      <div className="instrument-title"><h1>{t(product.name,englishName(product))}{contract ? ' '+contract : product.main_freqs?.length===0?'':t('主连',' Continuous')}</h1>
        <span>{product.id}</span><button className="star-action" onClick={toggleStar} aria-pressed={starred} aria-label={starred?t('移出自选','Remove from watchlist'):t('加入自选','Add to watchlist')}>{starred?'★':'☆'}</button></div>
      <div className="instrument-actions">
        {focus && <button onClick={search}>{t('搜索品种','Find instrument')}　⌘K</button>}
        <button disabled={product.contract_freqs?.length===0} onClick={()=>setChoosing(v=>!v)} aria-expanded={choosing}>{t('合约','Contracts')} ▾</button>
        <button onClick={onFocus} aria-pressed={focus}>{focus?t('退出专注','Exit focus'):t('全屏','Fullscreen')} ⛶</button>
      </div>
    </header>
    {choosing && <div className="series-chooser">
      <SearchChoice expanded label={t('行情序列', 'Series')} value={contract ?? ''}
        options={[{ value: '', label: t('品种主连', 'Continuous contract'), disabled: product.main_freqs?.length === 0 },
          ...(contracts ?? []).map(c => ({ value: c.contract, label: c.contract }))]}
        onChange={value => { setContract(value || undefined); setChoosing(false); setSelection(old => ({ serial: old.serial + 1 })); }}/>
      <small role="status">{contractError || (!contracts ? t('正在读取合约…', 'Loading contracts…') : '')}</small>
    </div>}
    {available?.length===0 ? <div className="market-message">{product.contract_freqs?.length?
      t('本地尚无主连行情，可在右上角选择具体合约。','No continuous series is available. Choose an individual contract above.'):
      t('本地目录已收录这个品种，尚无已发布的日 K 或分钟行情。','This instrument is listed in the catalog and has no published daily or minute bars.')}</div> :
      <SeriesView key={[contract??'main',effectiveFreq,selection.serial].join('/')} product={product} contract={contract} freq={effectiveFreq}
      anchor={selection.anchor} navigate={navigate} searching={searching} events={events} toggleEvents={toggleEvents}/>}
  </>;
}
