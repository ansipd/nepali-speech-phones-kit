import type { InventoryResponse } from '../types';

const COLLAPSE_RULES = [
  { mapping: 'श, ष, स → s', rationale: 'Spoken Kathmandu Nepali has one dental/alveolar sibilant /s/.' },
  { mapping: 'ञ → n', rationale: 'Palatal nasal surfaces as dental [n]; no /ɲ/ phoneme in spoken Nepali.' },
  { mapping: 'ः → ∅', rationale: 'Visarga is orthographically silent and emits no phone token.' },
  { mapping: 'इ / ई → i, उ / ऊ → u', rationale: 'Vowel length is non-contrastive for high vowels; length stays contrastive for a vs a:.' },
  { mapping: 'व → b or w', rationale: 'Never /ʋ/; governed by position, tatsama status, and verified lexicon rules.' },
  { mapping: 'न (n) vs ण (N)', rationale: 'Kept distinct: orthographic place is preserved across all positions.' },
];

interface InventoryViewProps {
  inventory: InventoryResponse | null;
  loading: boolean;
}

export function InventoryView({ inventory, loading }: InventoryViewProps) {
  if (loading && !inventory) {
    return (
      <div className="space-y-4">
        <div className="h-24 bg-white border border-zinc-200 rounded-lg animate-pulse" />
        <div className="h-64 bg-white border border-zinc-200 rounded-lg animate-pulse" />
      </div>
    );
  }

  if (!inventory) {
    return (
      <div className="bg-white border border-zinc-200 rounded-lg p-8 text-sm text-zinc-600">
        Unable to load canonical inventory from the NSPC engine.
      </div>
    );
  }

  return (
    <div className="space-y-8">
      {/* Real dataset stats strip */}
      <section className="grid grid-cols-2 lg:grid-cols-5 bg-white border border-zinc-200 rounded-lg divide-y lg:divide-y-0 lg:divide-x divide-zinc-200">
        <div className="p-5">
          <div className="text-xs text-zinc-500">Canonical tokens</div>
          <div className="mt-1 text-2xl font-semibold text-zinc-900 tabular-nums">
            {inventory.total_tokens}
          </div>
          <div className="mt-0.5 text-xs text-zinc-500 tabular-nums">
            {inventory.vowels.length} vowels · {inventory.consonants.length} consonants
          </div>
        </div>
        <div className="p-5">
          <div className="text-xs text-zinc-500">Lexicon entries</div>
          <div className="mt-1 text-2xl font-semibold text-zinc-900 tabular-nums">
            {inventory.stats.lexicon_entries.toLocaleString()}
          </div>
          <div className="mt-0.5 text-xs text-zinc-500 tabular-nums">
            {inventory.stats.token_overrides.toLocaleString()} token overrides
          </div>
        </div>
        <div className="p-5">
          <div className="text-xs text-zinc-500">Verified TSV rows</div>
          <div className="mt-1 text-2xl font-semibold text-zinc-900 tabular-nums">
            {inventory.stats.verified_rows.toLocaleString()}
          </div>
          <div className="mt-0.5 text-xs text-zinc-500">verified_lexicon.tsv</div>
        </div>
        <div className="p-5">
          <div className="text-xs text-zinc-500">Standalone vocabulary</div>
          <div className="mt-1 text-2xl font-semibold text-zinc-900 tabular-nums">
            {inventory.stats.standalone_words.toLocaleString()}
          </div>
          <div className="mt-0.5 text-xs text-zinc-500">Compound & boundary gate</div>
        </div>
        <div className="p-5">
          <div className="text-xs text-zinc-500">Authoritative Gold</div>
          <div className="mt-1 text-2xl font-semibold text-zinc-900 tabular-nums">
            {inventory.stats.gold_rows.toLocaleString()}
          </div>
          <div className="mt-0.5 text-xs text-zinc-500">data/gold/gold.tsv</div>
        </div>
      </section>

      {/* Vowels & Consonants */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white border border-zinc-200 rounded-lg overflow-hidden">
          <div className="px-5 py-3.5 border-b border-zinc-200 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-zinc-900">Vowels</h2>
            <span className="text-xs text-zinc-500 tabular-nums">{inventory.vowels.length} tokens</span>
          </div>
          <div className="grid grid-cols-3 sm:grid-cols-6 divide-x divide-y divide-zinc-100">
            {inventory.vowels.map((v) => (
              <div key={v.token} className="p-3.5 text-center">
                <div className="font-mono text-sm font-semibold text-zinc-900">{v.token}</div>
                <div className="font-mono text-xs text-zinc-500 mt-1">/{v.ipa}/</div>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white border border-zinc-200 rounded-lg overflow-hidden">
          <div className="px-5 py-3.5 border-b border-zinc-200 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-zinc-900">Consonants</h2>
            <span className="text-xs text-zinc-500 tabular-nums">
              {inventory.consonants.length} tokens
            </span>
          </div>
          <div className="grid grid-cols-3 sm:grid-cols-6 divide-x divide-y divide-zinc-100">
            {inventory.consonants.map((c) => (
              <div key={c.token} className="p-3.5 text-center">
                <div className="font-mono text-sm font-semibold text-zinc-900">{c.token}</div>
                <div className="font-mono text-xs text-zinc-500 mt-1">/{c.ipa}/</div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Spoken Kathmandu Nepali Collapse Charter */}
      <section className="bg-white border border-zinc-200 rounded-lg overflow-hidden">
        <div className="px-6 py-4 border-b border-zinc-200">
          <h2 className="text-sm font-semibold text-zinc-900">Spoken Nepali Collapse Charter</h2>
          <p className="text-xs text-zinc-500 mt-0.5">
            Single source of truth from nspc/core/inventory.py. Every emitted token belongs strictly to this 48-token set.
          </p>
        </div>
        <div className="divide-y divide-zinc-100">
          {COLLAPSE_RULES.map((rule) => (
            <div
              key={rule.mapping}
              className="px-6 py-3.5 grid grid-cols-1 md:grid-cols-12 gap-2 text-sm"
            >
              <div className="md:col-span-4 font-mono text-xs font-medium text-zinc-900">
                {rule.mapping}
              </div>
              <div className="md:col-span-8 text-xs text-zinc-600">{rule.rationale}</div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
