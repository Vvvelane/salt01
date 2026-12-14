import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent, type ReactNode } from 'react';
import { candleBuckets } from '../components/chart-window';
import { useLanguage } from '../i18n';
import type { Bar, EventMarker } from '../types';
import { eventBarIndex, shiftMark } from './chart-coordinates';
import { EVENT_RAIL_HEIGHT, EventStageRail, useStageNames } from '../components/EventStageRail';
import type { EventStage } from './ChartEvents';
import { clamp, indexAt, isPriceBar, minuteText, priceText, type BarWindow, type Mark, type PricePoint, type Profile, type Tool } from './model';
type Props = {
  tape: BarWindow; start: number; end: number; span: number; tool: Tool; marks: Mark[]; profile?: Profile;
  anchorTs?: string; tick: number | null; children?: ReactNode;
  pan: (end: number) => void; zoom: (factor: number, anchor: number) => void;
  changeMarks: (marks: Mark[]) => void; drill: (bar: Bar) => void;
  events: EventMarker[]; selected?: string; selectEvent: (event: EventMarker) => void;
  stages: EventStage[]; focusedStage?: EventStage['kind'];
};
type ScreenPoint = { x: number; y: number };
type Gesture =
  | { id: number; kind: 'pan'; x: number; end: number }
  | { id: number; kind: 'erase'; from: ScreenPoint; erased: Set<string> }
  | { id: number; kind: 'move'; from: ScreenPoint; original: Mark; moved: Mark }
  | { id: number; kind: 'draw'; mark: Mark };
const xStart=9;
const fmtVolume=(v:number)=>v>=10000?(v/10000).toFixed(1)+'万':String(Math.round(v));

export function TapeChart(props: Props) {
  const { t } = useLanguage();
  const { tape, start, end, span, tool, marks, tick, stages } = props;
  const marker = props.anchorTs;
  const names = useStageNames();
  const [cluster, setCluster] = useState<string>();
  useEffect(() => { setCluster(undefined); }, [start, end, props.events]);
  const daily=tape.freq==='daily';
  const wrap=useRef<HTMLDivElement>(null), svg=useRef<SVGSVGElement>(null), clip=useId();
  const [size,setSize]=useState({w:1000,h:500});
  const [hover,setHover]=useState<{index:number;value:number|null;x:number} | null>(null);
  const [draft,setDraft]=useState<Mark>();
  const [erased, setErased] = useState<Set<string>>();
  const drag = useRef<Gesture | undefined>(undefined);
  useLayoutEffect(()=>{
    const node=wrap.current;
    if(!node)return;
    const update=()=>setSize({w:Math.max(160,node.clientWidth),h:Math.max(210,node.clientHeight)});
    update();const observer=new ResizeObserver(update);observer.observe(node);return ()=>observer.disconnect();
  },[]);
  useEffect(() => {
    if (drag.current && svg.current?.hasPointerCapture(drag.current.id)) svg.current.releasePointerCapture(drag.current.id);
    drag.current = undefined;
    setDraft(undefined); setErased(undefined); setHover(null);
  }, [tool]);
  const first=start-tape.base,last=end-tape.base;
  const bars=useMemo(()=>tape.rows.slice(first,last+1),[tape.rows,first,last]);
  const showStageRail = daily && stages.length > 0;
  const top = 30 + (showStageRail ? EVENT_RAIL_HEIGHT : 0);
  const right=size.w-(size.w<500?65:77), bottom=size.h-Math.max(88,Math.min(140,size.h*.23));
  const volTop=bottom+20,volBottom=size.h-30;
  const chartW=Math.max(1,right-xStart),step=chartW/Math.max(1,bars.length);
  const x=(idx:number)=>xStart+(idx-start+.5)*step;
  const prices=useMemo(()=>{
    let lo=Infinity,hi=-Infinity;
    for(const b of bars)if(isPriceBar(b)){lo=Math.min(lo,b.low);hi=Math.max(hi,b.high);}
    if(!Number.isFinite(lo))return {lo:0,hi:1};
    const pad=Math.max((hi-lo)*.075,tick||Math.abs(hi)*.0005||.01);
    return {lo:lo-pad,hi:hi+pad};
  },[bars,tick]);
  const y=(v:number)=>top+(prices.hi-v)/(prices.hi-prices.lo)*(bottom-top);
  const rounded=(v:number)=>tick?Math.round(v/tick)*tick:v;
  const xTs=(ts:string)=>x(tape.base+indexAt(tape.rows,ts));
  const buckets=useMemo(()=>candleBuckets(tape.rows,first,last+1,Math.max(60,Math.min(600,Math.floor(chartW/2.4)))),[tape.rows,first,last,chartW]);
  const maxVol=Math.max(1,...buckets.map(b=>b.bar.volume??0));
  const candles=useMemo(()=>buckets.map(({bar,index,count})=>{
    const cx=x(start+index),w=Math.max(.8,Math.min(14,step*count*.72)),rise=(bar.close??0)>=(bar.open??0);
    const vol=(bar.volume??0)/maxVol*(volBottom-volTop);
    return <g key={bar.ts} className={rise?'rising':'falling'}>
      {isPriceBar(bar)&&<><line x1={cx} x2={cx} y1={y(bar.high)} y2={y(bar.low)}/>
        <rect x={cx-w/2} y={Math.min(y(bar.open),y(bar.close))} width={w} height={Math.max(1,Math.abs(y(bar.open)-y(bar.close)))}/></>}
      {vol>0&&<rect className="bar-volume" x={cx-w/2} width={w} y={volBottom-vol} height={Math.max(1,vol)}/>}
    </g>;
  }),[buckets,prices,step,maxVol,volBottom,volTop]);
  const lastBar=bars.at(-1),firstBar=bars[0];
  const inspected = hover && hover.index >= start && hover.index <= end ? tape.rows[hover.index - tape.base] : undefined;
  const previous = hover ? tape.rows[hover.index - tape.base - 1] : undefined;
  const displayed = inspected ?? lastBar;
  const profile = draft?.kind === 'profile' || marks.some(m => m.kind === 'profile' && erased?.has(m.id)) ? undefined : props.profile;
  const profileW = Math.min(chartW * .20, 145);
  const inWindow = (mark: Mark) => {
    const times = mark.kind === 'pen' ? [mark.a, ...(mark.points ?? []), mark.b].map(p => p.ts) : [mark.a.ts, mark.b.ts];
    return firstBar && lastBar && times.some(ts => ts >= firstBar.ts) && times.some(ts => ts <= lastBar.ts);
  };
  const shownMarks = useMemo(() => marks.filter(inWindow), [marks, firstBar, lastBar]);
  const plotPoint = (p: PricePoint) => ({ x: xTs(p.ts), y: y(p.price) });
  const projected = useMemo(() => shownMarks.map(mark => ({
    mark,
    points: (mark.kind === 'pen' ? [mark.a, ...(mark.points ?? []), mark.b] : [mark.a, mark.b]).map(plotPoint),
  })), [shownMarks, tape, start, step, top, bottom, prices]);
  function readPoint(e: { clientX: number; clientY: number }) {
    const rect = svg.current!.getBoundingClientRect(), cx = e.clientX - rect.left, cy = e.clientY - rect.top;
    const index = clamp(start + Math.floor((cx - xStart) / step), start, end);
    return { cx, cy, index, bar: tape.rows[index - tape.base], value: rounded(prices.hi - (clamp(cy, top, bottom) - top) / (bottom - top) * (prices.hi - prices.lo)),
      inside: cx >= xStart && cx <= right && cy >= top && cy <= bottom };
  }
  function hits(location: ScreenPoint, item: (typeof projected)[number], erasing = false) {
    const { mark, points } = item, [a, b] = points, { x: cx, y: cy } = location, margin = 7;
    if (cx < xStart || cx > right || cy < top || cy > bottom) return false;
    if (mark.kind === 'profile') {
      const range = cx >= Math.min(a.x,b.x) - step / 2 && cx <= Math.max(a.x,b.x) + step / 2;
      const bin = props.profile?.bins.find(bin => y(bin.high + (props.profile?.tick ?? tick ?? 0) / 2) <= cy &&
        y(bin.low - (props.profile?.tick ?? tick ?? 0) / 2) >= cy);
      return range || Boolean(bin && cx - xStart < profileW * bin.volume / (props.profile?.bins[props.profile.poc ?? 0]?.volume || 1));
    }
    if (mark.kind === 'area') {
      return cx >= Math.min(a.x,b.x) - margin && cx <= Math.max(a.x,b.x) + margin &&
        cy >= Math.min(a.y,b.y) - margin && cy <= Math.max(a.y,b.y) + margin &&
        (!erasing || Math.min(Math.abs(cx-a.x),Math.abs(cx-b.x),Math.abs(cy-a.y),Math.abs(cy-b.y)) <= margin);
    }
    for (let i = 1; i < points.length; i++) {
      const p = points[i-1], q = points[i], dx = q.x-p.x, dy = q.y-p.y;
      const unit = clamp(((cx-p.x)*dx+(cy-p.y)*dy)/(dx*dx+dy*dy||1),0,1);
      if (Math.hypot(cx-p.x-unit*dx,cy-p.y-unit*dy) <= margin) return true;
    }
    return false;
  }
  function eraseTo(gesture: Extract<Gesture, {kind:'erase'}>, point: ScreenPoint) {
    const dx = point.x - gesture.from.x, dy = point.y - gesture.from.y;
    const steps = Math.max(1, Math.ceil(Math.hypot(dx,dy)/4));
    const count = gesture.erased.size;
    for (let i = 0; i <= steps; i++) {
      const sample = { x: gesture.from.x + dx*i/steps, y: gesture.from.y + dy*i/steps };
      for (const mark of projected) if (!gesture.erased.has(mark.mark.id) && hits(sample, mark, steps > 1)) gesture.erased.add(mark.mark.id);
    }
    gesture.from = point;
    if (gesture.erased.size !== count) setErased(new Set(gesture.erased));
  }
  function down(e: ReactPointerEvent<SVGSVGElement>) {
    if (e.button !== 0 || drag.current || !bars.length) return;
    const p = readPoint(e);
    if (!p.inside) return;
    svg.current?.focus({ preventScroll: true });
    e.currentTarget.setPointerCapture(e.pointerId);
    const id = e.pointerId, from = { x:p.cx, y:p.cy };
    setHover(null);
    if (tool === 'erase') {
      const gesture: Extract<Gesture, {kind:'erase'}> = { id, kind:'erase', from, erased:new Set() };
      drag.current = gesture;
      eraseTo(gesture, from);
    } else if (tool === 'pointer') {
      const target = [...projected].reverse().find(item => item.mark.kind !== 'profile' && hits(from, item))?.mark
        ?? projected.find(item => item.mark.kind === 'profile' && hits(from, item))?.mark;
      drag.current = target ? { id, kind:'move', from, original:target, moved:target } : { id, kind:'pan', x:e.clientX, end };
    } else {
      const a = { ts:p.bar.ts, price:p.value };
      const mark = { id:crypto.randomUUID(), kind:tool, a, b:a, points:tool==='pen'?[a]:undefined };
      drag.current = { id, kind:'draw', mark };
      setDraft(mark);
    }
  }
  function updateGesture(e: ReactPointerEvent<SVGSVGElement>, gesture: Gesture, p: ReturnType<typeof readPoint>) {
    if (gesture.kind === 'erase') eraseTo(gesture, { x:p.cx, y:p.cy });
    else if (gesture.kind === 'pan') props.pan(gesture.end-Math.round((e.clientX-gesture.x)/step));
    else if (gesture.kind === 'move') {
      const barsShift = Math.round((p.cx-gesture.from.x)/step);
      const priceShift = rounded((gesture.from.y-p.cy)*(prices.hi-prices.lo)/(bottom-top));
      gesture.moved = shiftMark(tape.rows, gesture.original, barsShift, priceShift, start + Math.round((gesture.from.x - xStart) / step - .5) - tape.base);
      setDraft(gesture.moved);
    } else {
      const b = { ts:p.bar.ts, price:p.value }, points = gesture.mark.points;
      if (points && points.length < 2048 && (points.at(-1)?.ts !== b.ts || points.at(-1)?.price !== b.price)) points.push(b);
      gesture.mark = { ...gesture.mark, b };
      setDraft(gesture.mark);
    }
  }
  function move(e: ReactPointerEvent<SVGSVGElement>) {
    if (!bars.length) return;
    const p = readPoint(e), gesture = drag.current;
    if (gesture?.id === e.pointerId) updateGesture(e, gesture, p);
    else if (!gesture) setHover(p.cx >= xStart && p.cx <= right && p.cy >= top && p.cy <= volBottom
      ? { index:p.index, value:p.inside ? p.value : null, x:p.cx } : null);
  }
  function up(e: ReactPointerEvent<SVGSVGElement>) {
    const gesture = drag.current;
    if (!gesture || gesture.id !== e.pointerId) return;
    if (e.type === 'pointerup') {
      if (gesture.kind !== 'pan') updateGesture(e, gesture, readPoint(e));
      if (gesture.kind === 'draw') {
        const previous = gesture.mark.kind === 'profile' ? marks.filter(m => m.kind !== 'profile') : marks;
        props.changeMarks([...previous, { ...gesture.mark, points:gesture.mark.points?.slice() }]);
      } else if (gesture.kind === 'move' && gesture.moved !== gesture.original) {
        props.changeMarks(marks.map(m => m.id === gesture.moved.id ? gesture.moved : m));
      } else if (gesture.kind === 'erase' && gesture.erased.size) {
        props.changeMarks(marks.filter(m => !gesture.erased.has(m.id)));
      }
    }
    drag.current = undefined;
    if (e.currentTarget.hasPointerCapture(e.pointerId)) e.currentTarget.releasePointerCapture(e.pointerId);
    setDraft(undefined); setErased(undefined);
  }
  const wheel=useRef<(event:WheelEvent)=>void>(()=>{});
  wheel.current=e=>{
    if(!bars.length)return;
    e.preventDefault();
    if(e.shiftKey||(!e.ctrlKey&&Math.abs(e.deltaX)>Math.abs(e.deltaY))) {
      props.pan(end+Math.round((e.shiftKey?e.deltaY:e.deltaX)/Math.max(1,step)));
    } else props.zoom(Math.exp(clamp(e.deltaY*.003,-.7,.7)),clamp((e.clientX-svg.current!.getBoundingClientRect().left-xStart)/chartW,0,1));
  };
  useEffect(()=>{
    const node=svg.current;if(!node)return;
    const handle=(e:WheelEvent)=>wheel.current(e);
    node.addEventListener('wheel',handle,{passive:false});return ()=>node.removeEventListener('wheel',handle);
  },[]);
  const lines:number[]=[];
  if(!daily&&span<=650)for(let i=0;i<bars.length;i++){
    const prev=tape.rows[first+i-1]?.trading_day;
    if(prev&&bars[i].trading_day&&prev!==bars[i].trading_day)lines.push(i);
  }
  const title=(bar:Bar)=>daily?bar.ts.slice(0,10):minuteText(bar.ts);
  const chartMarks = shownMarks.filter(m => m.id !== draft?.id && !erased?.has(m.id));
  if (draft) chartMarks.push(draft);
  const poc=profile?.poc==null?null:profile.bins[profile.poc];
  const fmtDate=(b:Bar)=>daily?b.ts.slice(0,10):b.ts.slice(5,16).replace('T',' ');
  const ticks=Math.min(bars.length,size.w<520?3:6);
  const eventGroups = useMemo(() => {
    const items = props.events.flatMap(event => {
      const i = eventBarIndex(bars, tape.freq, event.trading_day, event.bar_start);
      if (i < 0 || tape.contract && tape.contract !== event.contract) return [];
      return [{ x: x(start+i), event }];
    }).sort((a,b) => a.x-b.x);
    const groups: { x: number; events: EventMarker[] }[] = [];
    let group: (typeof groups)[number] | undefined;
    for (const item of items) {
      if (!group || item.x - group.x >= 29) {
        group = { x:item.x, events:[] };
        groups.push(group);
      }
      group.events.push(item.event);
    }
    return groups;
  }, [bars, tape.contract, tape.freq, props.events, start, step]);
  const positions = stages.flatMap(stage => {
    const i = eventBarIndex(bars, tape.freq, stage.day, stage.time);
    if (i < 0) return [];
    const sameContract = bars[i].contract == null || bars[i].contract === stage.contract;
    const cy = sameContract && stage.price != null ? y(stage.price) : null;
    return [{ ...stage, cx:x(start+i), cy:cy != null && cy >= top && cy <= bottom ? cy : null }];
  });
  const layout: { x:number; right:number; y:number }[] = [];
  return <>
    <div className="tape-readout">{displayed&&<><time>{title(displayed)}</time>
      {([[t('开','O'),displayed.open],[t('高','H'),displayed.high],[t('低','L'),displayed.low],[t('收','C'),displayed.close]] as const)
        .map(([label,v])=><span key={label}>{label} <b>{priceText(v)}</b></span>)}
      <span>{t('量','Vol')} <b>{displayed.volume?.toLocaleString()??'—'}</b></span>
      <span className="underlying">{displayed.contract??'—'}</span></>}</div>
    <div className="tape-wrap" ref={wrap}>
      <svg ref={svg} className={'tape-svg tool-'+tool} viewBox={'0 0 '+size.w+' '+size.h} tabIndex={0} role="img"
        aria-label={t('价格和成交量 K 线图','Candlestick and volume chart')}
        onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerCancel={up} onLostPointerCapture={up}
        onPointerLeave={()=>{if(!drag.current)setHover(null);}}
        onDoubleClick={e=>{if(daily&&tool==='pointer'&&bars.length){const p=readPoint(e);if(p.inside && !projected.some(item => hits({x:p.cx,y:p.cy},item)))props.drill(p.bar);}}}>
        <defs><clipPath id={clip}><rect x={xStart} y={top} width={chartW} height={bottom-top}/></clipPath></defs>
        {Array.from({length:6},(_,i)=>{
          const value=prices.hi-(prices.hi-prices.lo)*i/5;
          return <g key={i}><line className="plot-grid" x1={xStart} x2={right} y1={y(value)} y2={y(value)}/>
            <text className="plot-label" x={right+6} y={y(value)+4}>{priceText(rounded(value))}</text></g>;
        })}
        {chartMarks.filter(m=>m.kind==='profile').map(m=>{
          const x1=clamp(Math.min(xTs(m.a.ts),xTs(m.b.ts))-step/2,xStart,right);
          const x2=clamp(Math.max(xTs(m.a.ts),xTs(m.b.ts))+step/2,xStart,right);
          return <rect key={m.id} x={x1} y={top} width={Math.max(0,x2-x1)} height={bottom-top} className="profile-range"/>;
        })}
        {lines.map(i=><g key={bars[i].ts}><line className="session-cut" x1={x(start+i)-step/2} x2={x(start+i)-step/2} y1={top-3} y2={volBottom}/>
          <text className="plot-label" x={clamp(x(start+i)+3,xStart,right-70)} y={top-9}>{bars[i].trading_day!.slice(5)} {t('交易日','session')}</text></g>)}
        <g className="price-bars">{candles}</g>
        <line className="plot-grid" x1={xStart} x2={size.w} y1={bottom+9} y2={bottom+9}/>
        <text className="plot-label" x={right+6} y={volTop+8}>{t('成交量','Vol')}</text>
        <text className="plot-label" x={right+6} y={volTop+24}>{t(fmtVolume(maxVol),maxVol.toLocaleString('en',{notation:'compact'}))}</text>
        <g clipPath={'url(#'+clip+')'}>
          {profile && poc && profile.bins.map((bin,i)=>{
            const unit=(profile.tick??tick??0)/2, ya=y(bin.high+unit),yb=y(bin.low-unit);
            return bin.volume>0&&<rect key={i} className={i===profile.poc?'profile-poc':'profile-bin'} x={xStart} y={ya}
              width={profileW*bin.volume/poc.volume} height={Math.max(.75,yb-ya-.5)}><title>{priceText(bin.low)} – {priceText(bin.high)} · {Math.round(bin.volume).toLocaleString()}</title></rect>;
          })}
          {poc && <text className="poc-tag" x={xStart+profileW+4} y={y((poc.low+poc.high)/2)+4}>POC {priceText(poc.low)}{poc.high!==poc.low?'–'+priceText(poc.high):''}</text>}
          {chartMarks.filter(m=>m.kind!=='profile').map(m=>{
            const a=plotPoint(m.a),b=plotPoint(m.b);
            if(m.kind==='line')return <line className="draw-line" key={m.id} x1={a.x} y1={a.y} x2={b.x} y2={b.y}/>;
            if(m.kind==='pen')return <polyline className="draw-line" key={m.id} points={[...(m.points??[m.a]),m.b].map(p=>xTs(p.ts)+','+y(p.price)).join(' ')}/>;
            return <rect className="draw-area" key={m.id} x={Math.min(a.x,b.x)} y={Math.min(a.y,b.y)} width={Math.max(1,Math.abs(a.x-b.x))} height={Math.max(1,Math.abs(a.y-b.y))}/>;
          })}
        </g>
        {!showStageRail && marker && firstBar && lastBar && marker>=firstBar.ts && marker<=lastBar.ts && <g className="date-mark">
          <line x1={xTs(marker)} x2={xTs(marker)} y1={top} y2={volBottom}/>
          <rect x={clamp(xTs(marker)-22,xStart,right-48)} y={24} width={44} height={17} rx={3}/>
          <text x={clamp(xTs(marker)-22,xStart,right-48)+22} y={36} textAnchor="middle">{t('定位','Date')}</text></g>}
        {showStageRail && <EventStageRail stages={positions.map(stage => ({...stage, x:stage.cx}))}
          left={xStart} right={right} top={27} focused={props.focusedStage}/>}
        <g className="event-stages-overlay">
          {positions.map(stage => {
            if (showStageRail) {
              if (stage.kind !== (props.focusedStage ?? 'trigger')) return null;
              return <g className={'event-stage is-focused ' + stage.kind} key={stage.kind}>
                <line className="stage-guide" x1={stage.cx} x2={stage.cx} y1={top} y2={volBottom}/>
                {stage.cy != null && <circle cx={stage.cx} cy={stage.cy} r={4}/>}
              </g>;
            }
            const label = names[stage.kind], labelWidth = label.length*8+14;
            const lx = clamp(stage.cx+6, xStart, right-labelWidth);
            let ly = clamp((stage.cy ?? bottom-11)-13, top+20, bottom-20);
            while (layout.some(box => lx < box.right && lx+labelWidth > box.x && Math.abs(box.y-ly) < 18)) ly -= 19;
            if (ly < top+10) {
              ly = top+11;
              while (layout.some(box => lx < box.right && lx+labelWidth > box.x && Math.abs(box.y-ly) < 18)) ly += 19;
            }
            layout.push({ x:lx, right:lx+labelWidth, y:ly });
            return <g key={stage.kind} className={'event-stage '+stage.kind+(props.focusedStage===stage.kind?' is-focused':'')}>
              <line className="stage-guide" x1={stage.cx} x2={stage.cx} y1={top} y2={volBottom}/>
              {stage.cy!=null && <><line x1={stage.cx} y1={stage.cy} x2={lx} y2={ly-3}/><circle cx={stage.cx} cy={stage.cy} r={4}/></>}
              <rect x={lx} y={ly-12} width={labelWidth} height={16} rx={3}/><text x={lx+6} y={ly}>{label}</text>
            </g>;
          })}
        </g>
        {hover && inspected && <g className="tape-crosshair">
          <line x1={x(hover.index)} x2={x(hover.index)} y1={top} y2={volBottom}/>
          {hover.value!=null && <><line x1={xStart} x2={right} y1={y(hover.value)} y2={y(hover.value)}/>
            <rect x={right+1} y={y(hover.value)-9} width={size.w-right-1} height={17} rx={2}/>
            <text x={right+5} y={y(hover.value)+4}>{priceText(hover.value)}</text></>}
          <g transform={'translate('+clamp(x(hover.index)-53,xStart,right-106)+','+(size.h-24)+')'}>
            <rect width={106} height={20} rx={3}/><text x={53} y={14} textAnchor="middle">{title(inspected)}</text>
          </g>
        </g>}
        {Array.from({length:ticks},(_,i)=>{
          const offset=ticks===1?0:Math.round(i*(bars.length-1)/(ticks-1));
          if(inspected && hover && Math.abs(x(start+offset)-x(hover.index))<90)return null;
          if(i>0 && (bars.length-1)*step/Math.max(1,ticks-1)<84)return null;
          return <text key={i} className="plot-label" x={clamp(x(start+offset),xStart+2,right-2)} y={size.h-9}
            textAnchor={i===0?'start':i===ticks-1?'end':'middle'}>{fmtDate(bars[offset])}</text>;
        })}
      </svg>
      {eventGroups.map(group => {
        const slot = group.events[0].event_id;
        const only = group.events.length === 1;
        const active = group.events.some(e => e.event_id === props.selected);
        return <div className="event-marker" key={slot} style={{left:clamp(group.x,14,right-9)}}>
          <button type="button" className={'event-dot'+(active?' is-active':'')} aria-expanded={only ? undefined : cluster===slot}
            title={only?group.events[0].event_id:group.events.length+' '+t('个事件','events')}
            aria-label={only?group.events[0].event_id:group.events.length+' '+t('个 SALT03 事件','SALT03 events')}
            onClick={() => only ? props.selectEvent(group.events[0]) : setCluster(cluster===slot?undefined:slot)}>
            {only?(group.events[0].direction>0?'↑':'↓'):group.events.length}</button>
          {cluster===slot && <div className={'event-menu'+(group.x>size.w/2?' align-right':'')}>
            {group.events.map(event => <button key={event.event_id} onClick={() => {props.selectEvent(event);setCluster(undefined);}}>
              <time>{minuteText(event.bar_start)}</time><span>{event.direction>0?t('向上','Up'):t('向下','Down')} · {priceText(event.observed_price)}</span>
            </button>)}
          </div>}
        </div>;
      })}
      {inspected && hover && <BarTooltip bar={inspected} previous={previous} daily={daily} opposite={hover.x<size.w/2} top={top}/>}
      {props.children}
    </div>
  </>;
}

function BarTooltip({ bar, previous, daily, opposite, top }: { bar: Bar; previous?: Bar; daily: boolean; opposite: boolean; top: number }) {
  const { t, language } = useLanguage();
  const delta = bar.close != null && previous?.close != null ? bar.close - previous.close : null;
  const percent = delta != null && previous?.close ? delta / previous.close * 100 : null;
  const changeClass = delta && delta > 0 ? 'price-up' : delta && delta < 0 ? 'price-down' : '';
  const oiChange = bar.contract && previous?.contract === bar.contract && bar.open_interest != null && previous.open_interest != null
    ? bar.open_interest - previous.open_interest : null;
  const signed = (value: number | null) => value == null ? '—' : (value > 0 ? '+' : '') + priceText(value);
  const count = (value: number | null) => value?.toLocaleString(language === 'en' ? 'en-US' : 'zh-CN', { maximumFractionDigits: 2 }) ?? '—';
  const weekday = new Intl.DateTimeFormat(language === 'en' ? 'en-US' : 'zh-CN', {weekday:'short',timeZone:'UTC'})
    .format(new Date(bar.ts.slice(0,10)+'T12:00:00Z'));
  const rows = [
    [t('开盘','Open'),priceText(bar.open)], [t('最高','High'),priceText(bar.high)],
    [t('最低','Low'),priceText(bar.low)], [t('收盘','Close'),priceText(bar.close)],
    [t('涨跌','Change'),signed(delta),changeClass], [t('涨幅','Change %'),percent == null ? '—' : signed(Number(percent.toFixed(2)))+'%',changeClass],
    [t('成交量','Volume'),count(bar.volume)], [t('成交额','Turnover'),count(bar.amount)],
    [t('持仓量','Open interest'),count(bar.open_interest)], [t('仓差','OI change'),signed(oiChange)],
  ];
  return <div className={'bar-tooltip'+(opposite?' opposite':'')} style={{top:top+10}} aria-hidden="true">
    <div className="bar-tooltip-date"><time>{daily ? bar.ts.slice(0,10)+' '+weekday : minuteText(bar.ts)}</time><span>{bar.contract}</span></div>
    {!daily && bar.trading_day && bar.trading_day !== bar.ts.slice(0,10) && <div className="bar-tooltip-session">{t('交易日','Trading day')} {bar.trading_day}</div>}
    <dl>{rows.map(([name,value,cls]) => <div key={name}><dt>{name}</dt><dd className={cls}>{value}</dd></div>)}</dl>
  </div>;
}
