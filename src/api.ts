import type {
  GoldResponse,
  InventoryResponse,
  LexiconResponse,
  PhonemizeResponse,
  SelfCheckResponse,
} from './types';

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const message = typeof data?.error === 'string' ? data.error : `Request failed (${res.status})`;
    throw new Error(message);
  }
  return data as T;
}

export function phonemizeText(params: {
  text: string;
  mode: 'default' | 'phonetic';
  formal: boolean;
  debug_clr: boolean;
}): Promise<PhonemizeResponse> {
  return fetchJson<PhonemizeResponse>('/api/phonemize', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  });
}

export function getInventory(): Promise<InventoryResponse> {
  return fetchJson<InventoryResponse>('/api/inventory');
}

export function searchLexicon(params: {
  q: string;
  kind: string;
  limit?: number;
  offset?: number;
}): Promise<LexiconResponse> {
  const qs = new URLSearchParams();
  if (params.q) qs.set('q', params.q);
  if (params.kind) qs.set('kind', params.kind);
  qs.set('limit', String(params.limit ?? 50));
  qs.set('offset', String(params.offset ?? 0));
  return fetchJson<LexiconResponse>(`/api/lexicon?${qs.toString()}`);
}

export function searchGold(params: {
  q: string;
  only_mismatch: boolean;
  limit?: number;
  offset?: number;
}): Promise<GoldResponse> {
  const qs = new URLSearchParams();
  if (params.q) qs.set('q', params.q);
  if (params.only_mismatch) qs.set('only_mismatch', 'true');
  qs.set('limit', String(params.limit ?? 50));
  qs.set('offset', String(params.offset ?? 0));
  return fetchJson<GoldResponse>(`/api/gold?${qs.toString()}`);
}

export function runSelfCheck(): Promise<SelfCheckResponse> {
  return fetchJson<SelfCheckResponse>('/api/selfcheck');
}
