import { useEffect, useState } from 'react';
import { ArrowUpRight, ChevronLeft, ChevronRight, RefreshCw, Search } from 'lucide-react';
import { runSelfCheck, searchGold } from '../api';
import type { GoldResponse, SelfCheckResponse } from '../types';

interface GoldAuditViewProps {
  onSendToPhonemizer: (word: string) => void;
}

export function GoldAuditView({ onSendToPhonemizer }: GoldAuditViewProps) {
  const [query, setQuery] = useState('');
  const [onlyMismatch, setOnlyMismatch] = useState(false);
  const [offset, setOffset] = useState(0);
  const [gold, setGold] = useState<GoldResponse | null>(null);
  const [goldLoading, setGoldLoading] = useState(false);
  const [goldError, setGoldError] = useState<string | null>(null);

  const [selfCheck, setSelfCheck] = useState<SelfCheckResponse | null>(null);
  const [checkLoading, setCheckLoading] = useState(false);
  const [checkError, setCheckError] = useState<string | null>(null);

  const limit = 50;

  useEffect(() => {
    setOffset(0);
  }, [query, onlyMismatch]);

  useEffect(() => {
    let cancelled = false;
    const timer = setTimeout(async () => {
      setGoldLoading(true);
      setGoldError(null);
      try {
        const res = await searchGold({ q: query, only_mismatch: onlyMismatch, limit, offset });
        if (!cancelled) setGold(res);
      } catch (err) {
        if (!cancelled) setGoldError(err instanceof Error ? err.message : 'Failed to load Gold rows');
      } finally {
        if (!cancelled) setGoldLoading(false);
      }
    }, 150);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query, onlyMismatch, offset]);

  const handleRunSelfCheck = async () => {
    setCheckLoading(true);
    setCheckError(null);
    try {
      const res = await runSelfCheck();
      setSelfCheck(res);
    } catch (err) {
      setCheckError(err instanceof Error ? err.message : 'Self-check failed');
    } finally {
      setCheckLoading(false);
    }
  };

  useEffect(() => {
    void handleRunSelfCheck();
  }, []);

  const total = gold?.total ?? 0;
  const pageStart = total === 0 ? 0 : offset + 1;
  const pageEnd = Math.min(offset + limit, total);

  return (
    <div className="space-y-8">
      {/* Release Self-Check */}
      <section className="bg-white border border-zinc-200 rounded-lg overflow-hidden">
        <div className="px-6 py-4 border-b border-zinc-200 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-sm font-semibold text-zinc-900">
              Release Self-Check {selfCheck ? `(nspc v${selfCheck.version})` : ''}
            </h2>
            <p className="text-xs text-zinc-500 mt-0.5">
              Runs nspc.selfcheck against packaged TSV resources, lexicon loading, inventory invariants, schema validation, and smoke words.
            </p>
          </div>
          <button
            type="button"
            disabled={checkLoading}
            onClick={() => void handleRunSelfCheck()}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-medium text-zinc-800 bg-zinc-100 hover:bg-zinc-200 rounded-md transition-colors disabled:opacity-50 whitespace-nowrap shrink-0 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${checkLoading ? 'animate-spin' : ''}`} />
            {checkLoading ? 'Running...' : 'Re-run self-check'}
          </button>
        </div>

        {checkError && (
          <div className="p-4 text-sm text-red-700 bg-red-50">{checkError}</div>
        )}

        {selfCheck && (
          <div className="divide-y divide-zinc-100">
            {selfCheck.checks.map((c) => (
              <div
                key={c.name}
                className="px-6 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs"
              >
                <div className="flex items-center gap-3">
                  <span
                    className={`font-mono font-semibold w-10 shrink-0 ${
                      c.ok ? 'text-emerald-700' : 'text-red-700'
                    }`}
                  >
                    {c.ok ? 'PASS' : 'FAIL'}
                  </span>
                  <span className="font-medium text-zinc-900">{c.name}</span>
                </div>
                <span className="font-mono text-zinc-500 sm:text-right break-all">{c.detail}</span>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Gold Dataset Explorer */}
      <section className="bg-white border border-zinc-200 rounded-lg overflow-hidden">
        <div className="px-6 py-4 border-b border-zinc-200 flex flex-wrap items-center justify-between gap-4">
          <div className="relative flex-1 min-w-[240px] max-w-md">
            <Search className="w-4 h-4 text-zinc-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search Gold truth (data/gold/gold.tsv)..."
              className="w-full pl-9 pr-3 py-2 text-sm border border-zinc-200 rounded-md bg-zinc-50/60 focus:bg-white focus:outline-none focus:border-zinc-400 font-devanagari"
            />
          </div>

          <div className="flex items-center gap-4">
            <label className="inline-flex items-center gap-2 text-xs text-zinc-700 cursor-pointer select-none whitespace-nowrap">
              <input
                type="checkbox"
                checked={onlyMismatch}
                onChange={(e) => setOnlyMismatch(e.target.checked)}
                className="rounded border-zinc-300 text-red-700 focus:ring-red-600"
              />
              Disagreements only
            </label>

            <div className="flex items-center gap-1 text-xs">
              <span className="text-zinc-500 tabular-nums mr-2">
                {pageStart.toLocaleString()}–{pageEnd.toLocaleString()} / {total.toLocaleString()}
              </span>
              <button
                type="button"
                disabled={offset === 0 || goldLoading}
                onClick={() => setOffset((o) => Math.max(0, o - limit))}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-zinc-200 text-zinc-700 hover:bg-zinc-50 disabled:opacity-40 cursor-pointer whitespace-nowrap"
              >
                <ChevronLeft className="w-3.5 h-3.5" />
                Prev
              </button>
              <button
                type="button"
                disabled={offset + limit >= total || goldLoading}
                onClick={() => setOffset((o) => o + limit)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-zinc-200 text-zinc-700 hover:bg-zinc-50 disabled:opacity-40 cursor-pointer whitespace-nowrap"
              >
                Next
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        </div>

        {goldError && (
          <div className="p-4 text-sm text-red-700 bg-red-50">{goldError}</div>
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-zinc-200 bg-zinc-50/60 text-xs font-medium text-zinc-500">
                <th className="py-2.5 pl-6 pr-3 w-16">ID</th>
                <th className="py-2.5 px-3">Word</th>
                <th className="py-2.5 px-3">Gold Phones</th>
                <th className="py-2.5 px-3">Live Engine</th>
                <th className="py-2.5 px-3">Schwa Labels</th>
                <th className="py-2.5 px-3">Agreement</th>
                <th className="py-2.5 pl-3 pr-6 text-right">Test</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100 text-sm">
              {goldLoading && !gold ? (
                Array.from({ length: 8 }).map((_, i) => (
                  <tr key={i}>
                    <td colSpan={7} className="py-3 px-6">
                      <div className="h-5 bg-zinc-100 rounded animate-pulse" />
                    </td>
                  </tr>
                ))
              ) : !gold || gold.items.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-sm text-zinc-500">
                    {onlyMismatch
                      ? 'Zero disagreements found between live engine output and Gold truth.'
                      : 'No Gold rows matched your query.'}
                  </td>
                </tr>
              ) : (
                gold.items.map((row) => (
                  <tr key={`${row.id}-${row.word}`} className="hover:bg-zinc-50 transition-colors">
                    <td className="py-2.5 pl-6 pr-3 font-mono text-xs text-zinc-400 tabular-nums">
                      {row.id}
                    </td>
                    <td className="py-2.5 px-3 font-devanagari font-medium text-zinc-900 whitespace-nowrap">
                      {row.word}
                    </td>
                    <td className="py-2.5 px-3 font-mono text-xs text-zinc-800">{row.phones}</td>
                    <td className="py-2.5 px-3 font-mono text-xs text-zinc-600">
                      {row.engine_phones}
                    </td>
                    <td className="py-2.5 px-3 font-mono text-xs text-zinc-500">
                      {row.schwa_labels}
                    </td>
                    <td className="py-2.5 px-3 text-xs font-medium whitespace-nowrap">
                      <span className={row.match ? 'text-emerald-700' : 'text-red-700'}>
                        {row.match ? 'Match' : 'Diff'}
                      </span>
                      <span className="text-zinc-400"> · </span>
                      <span className="text-zinc-500 font-normal">{row.engine_source}</span>
                    </td>
                    <td className="py-2.5 pl-3 pr-6 text-right whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => onSendToPhonemizer(row.word)}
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
