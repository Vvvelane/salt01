import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react';
import { useLanguage } from '../i18n';
import './research-controls.css';

export type Choice<T> = { value: T; label: string; disabled?: boolean; search?: string };

export function Segmented<T extends string>({ label, value, options, onChange }: {
  label: string; value: T; options: readonly Choice<T>[]; onChange: (value: T) => void;
}) {
  return <div className="research-segments" role="group" aria-label={label}>
    {options.map(item => <button key={item.value} type="button" aria-pressed={item.value === value}
      disabled={item.disabled} onClick={() => onChange(item.value)}>{item.label}</button>)}
  </div>;
}

export function Stepper<T extends string | number>({ label, value, options, onChange }: {
  label: string; value: T | null; options: readonly Choice<T>[]; onChange: (value: T) => void;
}) {
  const { t } = useLanguage();
  const index = options.findIndex(item => item.value === value);
  const move = (at: number) => { if (options[at]) onChange(options[at].value); };
  return <div className="research-stepper" role="group" aria-label={label} onKeyDown={event => {
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
    event.preventDefault();
    move(index + (event.key === 'ArrowLeft' ? -1 : 1));
  }}>
    <button type="button" disabled={index <= 0} aria-label={`${label} · ${t('上一个', 'Previous')}`} onClick={() => move(index - 1)}>‹</button>
    <output tabIndex={0} aria-label={label}>{options[index]?.label ?? '—'}</output>
    <button type="button" disabled={index >= options.length - 1} aria-label={`${label} · ${t('下一个', 'Next')}`} onClick={() => move(index + 1)}>›</button>
  </div>;
}

export function SearchChoice({ label, value, options, onChange, expanded = false }: {
  label: string; value: string; options: readonly Choice<string>[]; onChange: (value: string) => void; expanded?: boolean;
}) {
  const { t } = useLanguage();
  const id = useId();
  const [open, setOpen] = useState(expanded);
  const [query, setQuery] = useState('');
  const [cursor, setCursor] = useState(-1);
  const input = useRef<HTMLInputElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const current = options.find(item => item.value === value);
  const terms = query.toLowerCase().trim().split(/\s+/);
  const visible = options.filter(item => terms.every(term => `${item.label} ${item.value} ${item.search ?? ''}`.toLowerCase().includes(term)));
  useEffect(() => { if (open) input.current?.focus(); }, [open]);
  useEffect(() => {
    if (cursor >= 0) list.current?.querySelectorAll('[role=option]')[cursor]?.scrollIntoView({ block: 'nearest' });
  }, [cursor]);
  const close = (focus = false) => {
    if (!expanded) {
      setOpen(false);
      if (focus) trigger.current?.focus();
    }
    setQuery('');
    setCursor(-1);
  };
  const choose = (item: Choice<string>) => {
    if (item.disabled) return;
    onChange(item.value);
    close(true);
  };
  const step = (direction: number) => {
    let at = cursor < 0 ? (direction > 0 ? 0 : visible.length - 1) : cursor + direction;
    while (at >= 0 && at < visible.length && visible[at].disabled) at += direction;
    if (at >= 0 && at < visible.length) setCursor(at);
  };
  const key = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Escape' && !expanded) { event.preventDefault(); event.stopPropagation(); close(true); }
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault(); step(event.key === 'ArrowDown' ? 1 : -1);
    }
    if (event.key === 'Enter' && visible[cursor]) { event.preventDefault(); choose(visible[cursor]); }
  };
  return <div className={`research-combobox${expanded ? ' is-expanded' : ''}`} onBlur={event => {
    if (!expanded && !event.currentTarget.contains(event.relatedTarget)) close();
  }}>
    {!expanded && <button type="button" className="research-choice-trigger" ref={trigger} aria-label={`${label} · ${current?.label ?? '—'}`}
      aria-expanded={open} aria-haspopup="listbox" aria-controls={open ? id : undefined} onClick={() => open ? close() : setOpen(true)}>
      <span>{current?.label ?? '—'}</span><span aria-hidden="true">⌄</span>
    </button>}
    {open && <div className="research-choice-panel">
      <input type="search" ref={input} role="combobox" aria-autocomplete="list" aria-expanded="true" aria-controls={id}
        aria-activedescendant={cursor >= 0 ? `${id}-${cursor}` : undefined}
        aria-label={label} placeholder={t('输入搜索', 'Type to search')} value={query} onKeyDown={key} onChange={event => {
          setQuery(event.target.value); setCursor(-1);
        }}/>
      <div ref={list} id={id} role="listbox" aria-label={label} className="research-choice-list">
        {visible.map((item, index) => <div key={item.value} id={`${id}-${index}`} role="option" aria-selected={item.value === value}
          aria-disabled={item.disabled} className={index === cursor ? 'is-active' : ''} onMouseDown={event => event.preventDefault()}
          onClick={() => choose(item)}><span>{item.label}</span>{item.value === value && <span aria-hidden="true">✓</span>}</div>)}
        {!visible.length && <p role="status">{t('没有匹配选项', 'No matching options')}</p>}
      </div>
    </div>}
  </div>;
}
