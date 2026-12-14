import { useEffect, useMemo, useRef, useState } from 'react';
import { useLanguage } from '../i18n';
import type { Product } from '../types';
import { englishName, exchanges, indexProducts, searchProducts } from './products';

export function ProductSearch({ products, choose, dismiss, error }: {
  products: Product[]; choose: (product: Product) => void; dismiss: () => void; error: string;
}) {
  const { t } = useLanguage();
  const dialog = useRef<HTMLDialogElement>(null), input = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState(''), [active, setActive] = useState(0);
  const index = useMemo(() => indexProducts(products), [products]);
  const matches = useMemo(() => searchProducts(index, query), [index, query]);
  useEffect(() => { dialog.current?.showModal(); input.current?.focus(); }, []);
  useEffect(() => { document.getElementById('symbol-option-' + active)?.scrollIntoView({block:'nearest'}); }, [active]);
  return <dialog className="symbol-dialog" aria-label={t('查找品种','Find instrument')} ref={dialog}
    onCancel={e => { e.preventDefault(); dismiss(); }} onClick={e => { if (e.target === e.currentTarget) dismiss(); }}>
    <section className="symbol-card">
      <div className="symbol-query"><input ref={input} role="combobox" autoComplete="off" aria-label={t('搜索品种','Search instruments')}
        aria-autocomplete="list" aria-controls="symbol-options" aria-expanded="true" aria-activedescendant={matches.length ? 'symbol-option-' + active : undefined}
        placeholder={t('代码、名称、拼音或英文','Code, name or pinyin')} value={query}
        onChange={e => { setQuery(e.target.value); setActive(0); }}
        onKeyDown={e => {
          if (e.nativeEvent.isComposing || e.keyCode === 229) return;
          if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault(); setActive(i => Math.max(0, Math.min(matches.length - 1, i + (e.key === 'ArrowDown' ? 1 : -1))));
          } else if (e.key === 'Enter' && matches[active]) { e.preventDefault(); choose(matches[active]); }
        }}/>
        <button type="button" onClick={dismiss} aria-label={t('关闭搜索','Close search')}>Esc</button></div>
      <div id="symbol-options" className="symbol-options" role="listbox" aria-label={t('搜索结果','Search results')}>
        {matches.map((p,i) => <button type="button" key={p.id} id={'symbol-option-' + i} role="option" tabIndex={-1} aria-selected={i===active}
          onClick={() => choose(p)}><b>{t(p.name, englishName(p))}<small>{p.main_freqs?.length===0?t('暂无主连','No continuous series'):t('主连','Main')}</small></b>
          <span>{p.id} · {t(exchanges[p.id.split('.')[0]], p.id.split('.')[0])}</span></button>)}
      </div>
      {!matches.length && <p>{error || (products.length ? t('没有匹配的品种','No matches') : t('正在读取品种…','Loading instruments…'))}</p>}
      <footer><span>{matches.length} {t('个品种','instruments')}</span><span>↑ ↓ {t('选择','Select')}　↵ {matches[active]?.main_freqs?.length===0?t('查看品种','Open instrument'):t('打开主连','Open continuous')}</span></footer>
    </section>
  </dialog>;
}
