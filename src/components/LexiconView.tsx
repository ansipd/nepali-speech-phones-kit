import { useEffect, useState } from 'react';
import { ArrowUpRight, ChevronLeft, ChevronRight, Search } from 'lucide-react';
import { searchLexicon } from '../api';
import type { LexiconResponse } from '../types';

const FILTERS = [
  { id: 'all', label: 'All entries' },
  { id: 'override', label: 'Overrides' },
  { id: 'yes', label: 'Human (YES)' },
  { id: 'auto', label: 'Auto' },
  { id: 'legacy', label: 'Legacy' },
] as const;

interface LexiconViewProps {
  onSendToPhonemizer: (word: string) => void;
}

export function LexiconView({ onSendToPhonemizer }: LexiconViewProps) {
  const [query, setQuery] = useState('');
  const [kind, setKind] = useState<string>('all');
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<LexiconResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const limit = 50;

  useEffect(() => {
    setOffset(0);
  }, [query, kind]);

  useEffect(() => {
    let cancelled = false;
    const timer = setTimeout(async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await searchLexicon({ q: query, kind, limit, offset });
        if (!cancelled) setData(res);
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load lexicon');
      } finally {
        if (!cancelled) setLoading(false);
      }
    }, 150);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query, kind, offset]);

  const total = data?.total ?? 0;
  const pageStart = total === 0 ? 0 : offset + 1;
  const pageEnd = Math.min(offset + limit, total);

  return (
    <div className="space-y-6">
      {/* Toolbar */}
      <section className="bg-white border border-zinc-200 rounded-lg p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="relative flex-1 min-w-[240px] max-w-md">
          <Search className="w-4 h-4 text-zinc-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search Devanagari word, phones, or notes..."
            className="w-full pl-9 pr-3 py-2 text-sm border border-zinc-200 rounded-md bg-zinc-50/60 focus:bg-white focus:outline-none focus:border-zinc-400 font-devanagari"
          />
        </div>

        <div className="flex items-center gap-1 p-1 bg-zinc-100 rounded-md overflow-x-auto">
          {FILTERS.map((f) => (
            <button
              key={f.id}
              type="button"
              onClick={() => setKind(f.id)}
              className={`px-3 py-1.5 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                kind === f.id
                  ? 'bg-white text-zinc-900 shadow-xs'
                  : 'text-zinc-600 hover:text-zinc-900'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>
      </section>

      {error && (
        <div role="alert" className="px-4 py-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-800">
          {error}
        </div>
      )}

      {/* Results table */}
      <section className="bg-white border border-zinc-200 rounded-lg overflow-hidden">
        <div className="px-6 py-3.5 border-b border-zinc-200 flex items-center justify-between text-xs text-zinc-500">
          <span className="tabular-nums">
            Showing {pageStart.toLocaleString()}–{pageEnd.toLocaleString()} of {total.toLocaleString()} entries
          </span>
          <div className="flex items-center gap-1">
            <button
              type="button"
              disabled={offset === 0 || loading}
              onClick={() => setOffset((o) => Math.max(0, o - limit))}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-zinc-200 text-zinc-700 hover:bg-zinc-50 disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer whitespace-nowrap"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
              Prev
            </button>
            <button
              type="button"
              disabled={offset + limit >= total || loading}
              onClick={() => setOffset((o) => o + limit)}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-zinc-200 text-zinc-700 hover:bg-zinc-50 disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer whitespace-nowrap"
            >
              Next
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-zinc-200 bg-zinc-50/60 text-xs font-medium text-zinc-500">
                <th className="py-2.5 pl-6 pr-3">Word</th>
                <th className="py-2.5 px-3">Canonical Phones</th>
                <th className="py-2.5 px-3">IPA</th>
                <th className="py-2.5 px-3">Verification / Type</th>
                <th className="py-2.5 pl-3 pr-6 text-right">Test</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100 text-sm">
              {loading && !data ? (
                Array.from({ length: 8 }).map((_, i) => (
                  <tr key={i}>
                    <td colSpan={5} className="py-3 px-6">
                      <div className="h-5 bg-zinc-100 rounded animate-pulse" />
                    </td>
                  </tr>
                ))
              ) : !data || data.items.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-12 text-center text-sm text-zinc-500">
                    No lexicon entries matched your filter.
                  </td>
                </tr>
              ) : (
                data.items.map((item) => (
                  <tr key={item.word} className="hover:bg-zinc-50 transition-colors">
                    <td className="py-2.5 pl-6 pr-3 font-devanagari font-medium text-zinc-900 whitespace-nowrap">
                      {item.word}
                    </td>
                    <td className="py-2.5 px-3 font-mono text-xs text-zinc-800">
                      {item.phones || <span className="text-zinc-400">tag / seed rule</span>}
                    </td>
                    <td className="py-2.5 px-3 font-mono text-xs text-zinc-600">
                      {item.ipa ? `/${item.ipa}/` : '—'}
                    </td>
                    <td className="py-2.5 px-3 text-xs text-zinc-600">
                      <span>{item.native_verified || 'SEED'}</span>
                      {item.exception_type && (
                        <>
                          <span className="text-zinc-400"> · </span>
                          <span className="font-mono text-zinc-500">{item.exception_type}</span>
                        </>
                      )}
                    </td>
                    <td className="py-2.5 pl-3 pr-6 text-right whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => onSendToPhonemizer(item.word)}
                        className="inline-flex items-center gap-1 text-xs font-medium text-red-700 hover:text-red-900 cursor-pointer"
                      >
                        Inspect
                        <ArrowUpRight className="w-3.5 h-3.5" />
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
