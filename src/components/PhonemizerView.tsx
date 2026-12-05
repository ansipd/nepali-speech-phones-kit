import { useEffect, useRef, useState } from 'react';
import { Check, Copy, Play, RotateCcw, X } from 'lucide-react';
import { phonemizeText } from '../api';
import type { PhonemeRecord, PhonemizeResponse } from '../types';

interface SamplePreset {
  label: string;
  text: string;
}

const PRESETS: SamplePreset[] = [
  {
    label: 'CLR homographs',
    text: 'बसबाट ओर्लेर यहाँ बस। तिमी सुनको आवाज सुन।',
  },
  {
    label: 'Loanwords & clusters',
    text: 'सर्टलिस्टेड फिल्म बोर्डको रिपोर्ट अनलाइन अपलोड भयो।',
  },
  {
    label: 'Tatsama & nasal',
    text: 'विज्ञान, कक्षा र स्वास्थ्य मन्त्रालयको विकास योजना।',
  },
  {
    label: 'Mixed script & numbers',
    text: 'काठमाडौंमा २०२६ सालमा AI र TTS परियोजना सुरु भयो।',
  },
];

interface PhonemizerViewProps {
  initialText: string;
  onTextChange: (text: string) => void;
}

export function PhonemizerView({ initialText, onTextChange }: PhonemizerViewProps) {
  const [text, setText] = useState(initialText);
  const [mode, setMode] = useState<'default' | 'phonetic'>('default');
  const [formal, setFormal] = useState(false);
  const [debugClr, setDebugClr] = useState(true);
  const [outputTab, setOutputTab] = useState<'table' | 'json'>('table');
  const [result, setResult] = useState<PhonemizeResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedIdx, setSelectedIdx] = useState<number | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const reqSeq = useRef(0);

  useEffect(() => {
    setText(initialText);
  }, [initialText]);

  const run = async (input: string, m: 'default' | 'phonetic', f: boolean, clr: boolean) => {
    const seq = ++reqSeq.current;
    if (!input.trim()) {
      setResult({
        records: [],
        summary: {
          token_count: 0,
          sentence_count: 0,
          oov_count: 0,
          lexicon_count: 0,
          clr_count: 0,
          full_ipa: '',
          full_phones: '',
        },
      });
      setSelectedIdx(null);
      setError(null);
      setLoading(false);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const data = await phonemizeText({ text: input, mode: m, formal: f, debug_clr: clr });
      if (seq !== reqSeq.current) return;
      setResult(data);
      setSelectedIdx((prev) => (prev !== null && prev < data.records.length ? prev : null));
    } catch (err) {
      if (seq !== reqSeq.current) return;
      setError(err instanceof Error ? err.message : 'Phonemization failed');
    } finally {
      if (seq === reqSeq.current) {
        setLoading(false);
      }
    }
  };

  useEffect(() => {
    const timer = setTimeout(() => {
      void run(text, mode, formal, debugClr);
    }, 180);
    return () => clearTimeout(timer);
  }, [text, mode, formal, debugClr]);

  const handleCopy = async (key: string, value: string) => {
    if (!value) return;
    try {
      await navigator.clipboard.writeText(value);
      setCopiedKey(key);
      setTimeout(() => setCopiedKey((curr) => (curr === key ? null : curr)), 1600);
    } catch {
      // Clipboard may be restricted in some iframe contexts
    }
  };

  const selectedRecord: PhonemeRecord | null =
    result && selectedIdx !== null ? result.records[selectedIdx] ?? null : null;

  return (
    <div className="space-y-8">
      {/* Input surface */}
      <section className="bg-white border border-zinc-200 rounded-lg">
        <div className="px-6 py-4 border-b border-zinc-200 flex flex-wrap items-center justify-between gap-4">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-medium text-zinc-500 mr-1">Samples:</span>
            {PRESETS.map((preset) => (
              <button
                key={preset.label}
                type="button"
                onClick={() => {
                  setText(preset.text);
                  onTextChange(preset.text);
                }}
                className="px-2.5 py-1 text-xs font-medium text-zinc-700 bg-zinc-100 hover:bg-zinc-200 rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
              >
                {preset.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                setText('');
                onTextChange('');
              }}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-zinc-600 hover:text-zinc-900 rounded-md hover:bg-zinc-100 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Clear
            </button>
            <button
              type="button"
              onClick={() => void run(text, mode, formal, debugClr)}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-medium text-white bg-red-700 hover:bg-red-800 rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              <Play className="w-3.5 h-3.5" />
              Phonemize
            </button>
          </div>
        </div>

        <div className="p-6">
          <label htmlFor="nspc-input" className="sr-only">
            Devanagari or mixed-script Nepali text
          </label>
          <textarea
            id="nspc-input"
            rows={3}
            value={text}
            onChange={(e) => {
              setText(e.target.value);
              onTextChange(e.target.value);
            }}
            placeholder="देवनागरी वा मिश्रित नेपाली वाक्य लेख्नुहोस्..."
            className="w-full font-devanagari text-lg leading-relaxed text-zinc-900 placeholder:text-zinc-400 bg-transparent resize-y focus:outline-none"
          />
        </div>

        <div className="px-6 py-3 border-t border-zinc-200 bg-zinc-50/70 flex flex-wrap items-center justify-between gap-4 text-xs">
          <div className="flex flex-wrap items-center gap-4">
            <div className="flex items-center gap-1 p-0.5 bg-zinc-200/70 rounded-md">
              <button
                type="button"
                onClick={() => setMode('default')}
                className={`px-2.5 py-1 rounded text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                  mode === 'default'
                    ? 'bg-white text-zinc-900 shadow-xs'
                    : 'text-zinc-600 hover:text-zinc-900'
                }`}
              >
                Canonical
              </button>
              <button
                type="button"
                onClick={() => setMode('phonetic')}
                className={`px-2.5 py-1 rounded text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                  mode === 'phonetic'
                    ? 'bg-white text-zinc-900 shadow-xs'
                    : 'text-zinc-600 hover:text-zinc-900'
                }`}
              >
                Phonetic
              </button>
            </div>

            <label className="inline-flex items-center gap-2 text-zinc-700 cursor-pointer select-none whitespace-nowrap">
              <input
                type="checkbox"
                checked={formal}
                onChange={(e) => setFormal(e.target.checked)}
                className="rounded border-zinc-300 text-red-700 focus:ring-red-600"
              />
              Formal numbers
            </label>

            <label className="inline-flex items-center gap-2 text-zinc-700 cursor-pointer select-none whitespace-nowrap">
              <input
                type="checkbox"
                checked={debugClr}
                onChange={(e) => setDebugClr(e.target.checked)}
                className="rounded border-zinc-300 text-red-700 focus:ring-red-600"
              />
              Include CLR & trace
            </label>
          </div>

          <div className="text-zinc-500 tabular-nums">
            {result ? (
              <span>
                {result.summary.token_count} tokens · {result.summary.sentence_count} sentences ·{' '}
                {result.summary.lexicon_count} lexicon · {result.summary.oov_count} rule fallback
                {result.summary.clr_count > 0 ? ` · ${result.summary.clr_count} CLR` : ''}
              </span>
            ) : (
              <span>Ready</span>
            )}
          </div>
        </div>
      </section>

      {error && (
        <div
          role="alert"
          className="px-4 py-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-800"
        >
          {error}
        </div>
      )}

      {/* IPA & Canonical Output Strip */}
      {result && result.records.length > 0 && (
        <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-white border border-zinc-200 rounded-lg p-5 flex flex-col justify-between gap-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-zinc-900">IPA Transcription</h2>
              <button
                type="button"
                onClick={() => void handleCopy('ipa', result.summary.full_ipa)}
                className="inline-flex items-center gap-1.5 text-xs font-medium text-zinc-600 hover:text-zinc-900 cursor-pointer whitespace-nowrap shrink-0"
              >
                {copiedKey === 'ipa' ? (
                  <>
                    <Check className="w-3.5 h-3.5 text-emerald-600" />
                    Copied
                  </>
                ) : (
                  <>
                    <Copy className="w-3.5 h-3.5" />
                    Copy IPA
                  </>
                )}
              </button>
            </div>
            <p className="font-mono text-base leading-relaxed text-zinc-900 break-words">
              /{result.summary.full_ipa}/
            </p>
          </div>

          <div className="bg-white border border-zinc-200 rounded-lg p-5 flex flex-col justify-between gap-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-zinc-900">Canonical Token Sequence</h2>
              <button
                type="button"
                onClick={() => void handleCopy('phones', result.summary.full_phones)}
                className="inline-flex items-center gap-1.5 text-xs font-medium text-zinc-600 hover:text-zinc-900 cursor-pointer whitespace-nowrap shrink-0"
              >
                {copiedKey === 'phones' ? (
                  <>
                    <Check className="w-3.5 h-3.5 text-emerald-600" />
                    Copied
                  </>
                ) : (
                  <>
                    <Copy className="w-3.5 h-3.5" />
                    Copy tokens
                  </>
                )}
              </button>
            </div>
            <p className="font-mono text-sm leading-relaxed text-zinc-700 break-words">
              {result.summary.full_phones}
            </p>
          </div>
        </section>
      )}

      {/* Detailed Token Breakdown / JSON */}
      <section className="bg-white border border-zinc-200 rounded-lg overflow-hidden">
        <div className="px-6 py-3.5 border-b border-zinc-200 flex items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <h2 className="text-sm font-semibold text-zinc-900">Occurrence Pipeline Output</h2>
            <span className="text-xs text-zinc-500 hidden sm:inline">
              Click any token row to inspect its U5 branch, codepoints, and CLR decision
            </span>
          </div>

          <div className="flex items-center gap-2">
            <div className="flex items-center gap-1 p-0.5 bg-zinc-100 rounded-md">
              <button
                type="button"
                onClick={() => setOutputTab('table')}
                className={`px-2.5 py-1 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                  outputTab === 'table'
                    ? 'bg-white text-zinc-900 shadow-xs'
                    : 'text-zinc-600 hover:text-zinc-900'
                }`}
              >
                Token table
              </button>
              <button
                type="button"
                onClick={() => setOutputTab('json')}
                className={`px-2.5 py-1 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                  outputTab === 'json'
                    ? 'bg-white text-zinc-900 shadow-xs'
                    : 'text-zinc-600 hover:text-zinc-900'
                }`}
              >
                JSON
              </button>
            </div>
            {outputTab === 'json' && result && (
              <button
                type="button"
                onClick={() => void handleCopy('json', JSON.stringify(result.records, null, 2))}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-medium text-zinc-600 hover:text-zinc-900 rounded hover:bg-zinc-100 cursor-pointer whitespace-nowrap shrink-0"
              >
                {copiedKey === 'json' ? (
                  <>
                    <Check className="w-3.5 h-3.5 text-emerald-600" />
                    Copied
                  </>
                ) : (
                  <>
                    <Copy className="w-3.5 h-3.5" />
                    Copy JSON
                  </>
                )}
              </button>
            )}
          </div>
        </div>

        {loading && !result ? (
          <div className="p-8 space-y-3">
            <div className="h-9 bg-zinc-100 rounded animate-pulse" />
            <div className="h-9 bg-zinc-100 rounded animate-pulse" />
            <div className="h-9 bg-zinc-100 rounded animate-pulse" />
          </div>
        ) : !result || result.records.length === 0 ? (
          <div className="px-6 py-12 text-center">
            <p className="text-sm text-zinc-600">
              Enter Nepali Devanagari or mixed-script text above to run the deterministic G2P pipeline.
            </p>
          </div>
        ) : outputTab === 'json' ? (
          <pre className="p-6 text-xs font-mono text-zinc-800 bg-zinc-50 overflow-x-auto max-h-[540px] leading-relaxed">
            {JSON.stringify(result.records, null, 2)}
          </pre>
        ) : (
          <div className="grid grid-cols-1 xl:grid-cols-12">
            <div
              className={`overflow-x-auto ${selectedRecord ? 'xl:col-span-8 xl:border-r xl:border-zinc-200' : 'xl:col-span-12'}`}
            >
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-zinc-200 bg-zinc-50/60 text-xs font-medium text-zinc-500">
                    <th className="py-2.5 pl-6 pr-3 w-14">Pos</th>
                    <th className="py-2.5 px-3">Surface</th>
                    <th className="py-2.5 px-3">Canonical Phones</th>
                    <th className="py-2.5 px-3">IPA</th>
                    <th className="py-2.5 px-3">Branch / Schwa</th>
                    <th className="py-2.5 pl-3 pr-6">Resolution</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-100 text-sm">
                  {result.records.map((rec, idx) => {
                    const isSelected = selectedIdx === idx;
                    return (
                      <tr
                        key={`${rec.sentence_id}-${rec.token_index}-${idx}`}
                        onClick={() => setSelectedIdx(isSelected ? null : idx)}
                        className={`transition-colors cursor-pointer ${
                          isSelected ? 'bg-red-50/60' : 'hover:bg-zinc-50'
                        }`}
                      >
                        <td className="py-2.5 pl-6 pr-3 font-mono text-xs text-zinc-400 tabular-nums whitespace-nowrap">
                          {rec.sentence_id + 1}:{rec.token_index + 1}
                        </td>
                        <td className="py-2.5 px-3 font-devanagari font-medium text-zinc-900 whitespace-nowrap">
                          {rec.text}
                        </td>
                        <td className="py-2.5 px-3 font-mono text-xs text-zinc-800">
                          {rec.phones}
                        </td>
                        <td className="py-2.5 px-3 font-mono text-xs text-zinc-600">
                          /{rec.ipa}/
                        </td>
                        <td className="py-2.5 px-3 font-mono text-xs text-zinc-600 whitespace-nowrap">
                          {rec.branch ? `U5.${rec.branch}` : '—'}{' '}
                          <span className="text-zinc-400">·</span>{' '}
                          <span className={rec.retain ? 'text-zinc-900 font-medium' : 'text-zinc-500'}>
                            {rec.retain ? 'retain' : 'delete'}
                          </span>
                        </td>
                        <td className="py-2.5 pl-3 pr-6 text-xs whitespace-nowrap">
                          <span className={rec.oov ? 'text-amber-700 font-medium' : 'text-emerald-700 font-medium'}>
                            {rec.source}
                          </span>
                          {rec.clr && (
                            <span className="text-red-700 font-medium"> · CLR</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {selectedRecord && (
              <aside className="xl:col-span-4 p-6 bg-zinc-50/50 space-y-5 border-t xl:border-t-0 border-zinc-200">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <div className="text-xs text-zinc-500 tabular-nums">
                      Sentence {selectedRecord.sentence_id + 1} · Token {selectedRecord.token_index + 1}
                    </div>
                    <h3 className="text-xl font-devanagari font-semibold text-zinc-900 mt-0.5">
                      {selectedRecord.text}
                    </h3>
                  </div>
                  <button
                    type="button"
                    onClick={() => setSelectedIdx(null)}
                    aria-label="Close inspector"
                    className="p-1.5 text-zinc-500 hover:text-zinc-900 rounded hover:bg-zinc-200/70 cursor-pointer"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>

                <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-xs border-t border-zinc-200 pt-4">
                  <div>
                    <dt className="text-zinc-500">Canonical phones</dt>
                    <dd className="font-mono text-zinc-900 mt-0.5">{selectedRecord.phones}</dd>
                  </div>
                  <div>
                    <dt className="text-zinc-500">IPA</dt>
                    <dd className="font-mono text-zinc-900 mt-0.5">/{selectedRecord.ipa}/</dd>
                  </div>
                  <div>
                    <dt className="text-zinc-500">Resolution source</dt>
                    <dd className="font-medium text-zinc-900 mt-0.5">
                      {selectedRecord.source} ({selectedRecord.oov ? 'OOV rule path' : 'lexicon hit'})
                    </dd>
                  </div>
                  <div>
                    <dt className="text-zinc-500">Final schwa</dt>
                    <dd className="font-mono text-zinc-900 mt-0.5">
                      {selectedRecord.branch ? `U5.${selectedRecord.branch}` : '—'} →{' '}
                      {selectedRecord.retain ? 'RETAIN' : 'DELETE'}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-zinc-500">Previous token</dt>
                    <dd className="font-devanagari text-zinc-900 mt-0.5">
                      {selectedRecord.prev ?? '—'}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-zinc-500">Next token</dt>
                    <dd className="font-devanagari text-zinc-900 mt-0.5">
                      {selectedRecord.nxt ?? '—'}
                    </dd>
                  </div>
                </dl>

                {selectedRecord.clr && (
                  <div className="border-t border-zinc-200 pt-4 space-y-2">
                    <h4 className="text-xs font-semibold text-red-800">
                      Contextual Lexical Resolution (CLR)
                    </h4>
                    <dl className="space-y-1.5 text-xs">
                      {Object.entries(selectedRecord.clr).map(([k, v]) => (
                        <div key={k} className="flex justify-between gap-3">
                          <dt className="text-zinc-500">{k}</dt>
                          <dd className="font-mono text-zinc-900 text-right">{String(v)}</dd>
                        </div>
                      ))}
                    </dl>
                  </div>
                )}

                {selectedRecord.trace.length > 0 && (
                  <div className="border-t border-zinc-200 pt-4 space-y-1.5">
                    <h4 className="text-xs font-semibold text-zinc-900">Trace steps</h4>
                    <ol className="space-y-1 text-xs font-mono text-zinc-700 list-decimal list-inside">
                      {selectedRecord.trace.map((step, i) => (
                        <li key={i} className="break-words">
                          {step}
                        </li>
                      ))}
                    </ol>
                  </div>
                )}

                {selectedRecord.codepoints.length > 0 && (
                  <div className="border-t border-zinc-200 pt-4 space-y-1.5">
                    <h4 className="text-xs font-semibold text-zinc-900">Unicode codepoints (NFC)</h4>
                    <p className="font-mono text-xs text-zinc-600 leading-relaxed break-words">
                      {selectedRecord.codepoints.join(' ')}
                    </p>
                  </div>
                )}

                {Object.keys(selectedRecord.tags).length > 0 && (
                  <div className="border-t border-zinc-200 pt-4 space-y-1.5">
                    <h4 className="text-xs font-semibold text-zinc-900">Tags</h4>
                    <pre className="font-mono text-xs text-zinc-700 whitespace-pre-wrap break-words">
                      {JSON.stringify(selectedRecord.tags, null, 2)}
                    </pre>
                  </div>
                )}
              </aside>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
