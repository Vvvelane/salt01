import type { BarsResponse, Registry, Universe, ResearchCatalog, ResearchResults, Replay, DatabaseOverview, DatabaseFiles, DatabaseObservation, EventProduct, EventMarker, EventsResponse, EventDetail, EventRollOption, ParameterResults } from './types';

import type { Rules, Profile } from './market/model';
import type { Salt03Catalog, Salt03Projection, Salt03Summary } from './salt03';

// The public snapshot is an explicit Vite mode. Local dev and the local
// FastAPI build always stay dynamic and use /api.
export const STATIC_MODE = import.meta.env?.MODE === 'public';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  const body = await response.json();
  if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : 'Request failed');
  return body as T;
}
const get = <T>(path: string, signal?: AbortSignal) => request<T>(path, { signal });
const send = <T>(path: string, method: 'POST' | 'DELETE', body?: unknown) =>
  request<T>(path, body ? { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : { method });
export type BarQuery = { product: string; freq: '1min' | 'daily'; contract?: string; anchor?: string; before?: string; after?: string; limit?: number };
const salt03Url = (endpoint: string, params: Record<string, string>) => {
  const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== ''));
  return `/api/salt03/${endpoint}?${query}`;
};
export const api = {
  salt03Catalog: (signal?: AbortSignal) => get<Salt03Catalog>('/api/salt03/catalog', signal),
  salt03Summary: (configuration: string, product: string, signal?: AbortSignal) =>
    get<Salt03Summary>(salt03Url('summary', { configuration, product }), signal),
  salt03Projection: (configuration: string, product: string, signal?: AbortSignal) =>
    get<Salt03Projection>(salt03Url('projection', { configuration, product }), signal),
  parameters: (signal?: AbortSignal) => get<ParameterResults>(STATIC_MODE ? '/data/salt04.json' : '/api/salt04', signal),
  databaseOverview: (signal?: AbortSignal) =>
    STATIC_MODE ? get<DatabaseOverview>('/data/database/overview.json', signal) : get<DatabaseOverview>('/api/database/overview', signal),
  databaseFiles: (domain: string, offset: number, signal?: AbortSignal) =>
    get<DatabaseFiles>(`/api/database/files?${new URLSearchParams({ domain, offset: String(offset), limit: '60' })}`, signal),
  startDatabaseObservation: (relativePath: string) => send<DatabaseObservation>('/api/database/observations', 'POST', { relative_path: relativePath }),
  databaseObservation: (id: string, signal?: AbortSignal) => get<DatabaseObservation>(`/api/database/observations/${encodeURIComponent(id)}`, signal),
  cancelDatabaseObservation: (id: string) => send<DatabaseObservation>(`/api/database/observations/${encodeURIComponent(id)}`, 'DELETE'),
  universe: (signal?: AbortSignal) => get<Universe>('/api/universe', signal),
  marketRules: (product: string, signal?: AbortSignal) => get<Rules>('/api/market/rules?' + new URLSearchParams({product}), signal),
  volumeProfile: (params: Record<string, string>, signal?: AbortSignal) => get<Profile>('/api/market/profile?' + new URLSearchParams(params), signal),
  cards: () => (STATIC_MODE ? get<Registry>('/data/cards.json') : get<Registry>('/api/cards')),
  research: () => (STATIC_MODE ? get<ResearchCatalog>('/data/research.json') : get<ResearchCatalog>('/api/research')),
  replay: (strategy: string, signal?: AbortSignal) =>
    STATIC_MODE
      ? get<Replay>(`/data/replay/${encodeURIComponent(strategy)}.json`, signal)
      : get<Replay>(`/api/replay?strategy=${encodeURIComponent(strategy)}`, signal),
  results: (strategy: string, signal?: AbortSignal) =>
    STATIC_MODE
      ? get<ResearchResults>(`/data/results/${encodeURIComponent(strategy)}.json`, signal)
      : get<ResearchResults>(`/api/results?strategy=${encodeURIComponent(strategy)}`, signal),
  contracts: (product: string, signal?: AbortSignal) => get<{ contracts: { contract: string; start: string; end: string }[] }>(`/api/contracts?product=${encodeURIComponent(product)}`, signal),
  eventProducts: (signal?: AbortSignal) => get<{ products: EventProduct[] }>('/api/events/products', signal),
  events: (params: Record<string, string>, signal?: AbortSignal) => get<EventsResponse>(`/api/events?${new URLSearchParams(params)}`, signal),
  eventMarkers: (product: string, signal?: AbortSignal) =>
    get<{ rows: EventMarker[] }>('/api/events/markers?' + new URLSearchParams({ product }), signal),
  eventDetail: (eventId: string, tf: string, signal?: AbortSignal) => get<EventDetail>(`/api/events/${encodeURIComponent(eventId)}?tf=${tf}`, signal),
  eventRolls: (product: string, signal?: AbortSignal) => get<{ rolls: EventRollOption[] }>(`/api/events/rolls?product=${encodeURIComponent(product)}`, signal),
  bars: (params: BarQuery, signal?: AbortSignal) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => { if (value) query.set(key, String(value)); });
    return get<BarsResponse>(`/api/bars?${query}`, signal);
  },
};
