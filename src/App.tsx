import { useEffect, useState } from 'react';
import { BookOpen, CheckSquare, Grid3X3, Terminal } from 'lucide-react';
import { getInventory } from './api';
import { GoldAuditView } from './components/GoldAuditView';
import { InventoryView } from './components/InventoryView';
import { LexiconView } from './components/LexiconView';
import { PhonemizerView } from './components/PhonemizerView';
import type { InventoryResponse, WorkbenchSection } from './types';

const NAV_ITEMS: { id: WorkbenchSection; label: string; description: string; icon: typeof Terminal }[] = [
  {
    id: 'phonemizer',
    label: 'Phonemizer',
    description: 'Live G2P pipeline & CLR trace',
    icon: Terminal,
  },
  {
    id: 'inventory',
    label: 'Phone Inventory',
    description: '48 canonical Nepali tokens',
    icon: Grid3X3,
  },
  {
    id: 'lexicon',
    label: 'Lexicon Browser',
    description: 'Verified & seed overrides',
    icon: BookOpen,
  },
  {
    id: 'gold',
    label: 'Gold & Self-Check',
    description: 'Truth comparison & release checks',
    icon: CheckSquare,
  },
];

const SECTION_TITLES: Record<WorkbenchSection, string> = {
  phonemizer: 'Phonemizer',
  inventory: 'Phone Inventory',
  lexicon: 'Lexicon Browser',
  gold: 'Gold & Self-Check',
};

export default function App() {
  const [section, setSection] = useState<WorkbenchSection>('phonemizer');
  const [phonemizerText, setPhonemizerText] = useState('नमस्ते संसार। बसबाट ओर्लेर यहाँ बस।');
  const [inventory, setInventory] = useState<InventoryResponse | null>(null);
  const [inventoryLoading, setInventoryLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    getInventory()
      .then((res) => {
        if (!cancelled) setInventory(res);
      })
      .catch(() => {
        // Error states handled inside individual views
      })
      .finally(() => {
        if (!cancelled) setInventoryLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const handleInspectWord = (word: string) => {
    setPhonemizerText(word);
    setSection('phonemizer');
  };

  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-[#FAFAFA] text-zinc-900">
      {/* Sidebar navigation */}
      <aside className="lg:w-64 lg:shrink-0 bg-white border-b lg:border-b-0 lg:border-r border-zinc-200 flex flex-col">
        <div className="px-5 h-14 border-b border-zinc-200 flex items-center justify-between">
          <button
            type="button"
            onClick={() => setSection('phonemizer')}
            className="text-base font-bold tracking-tight text-zinc-900 whitespace-nowrap shrink-0 cursor-pointer"
          >
            NSPC-Kit
          </button>
          {inventory && (
            <span className="font-mono text-xs text-zinc-500 tabular-nums">
              v{inventory.version}
            </span>
          )}
        </div>

        <nav className="p-3 flex lg:flex-col gap-1 overflow-x-auto lg:overflow-x-visible" aria-label="Primary">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = section === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setSection(item.id)}
                className={`flex items-center gap-3 px-3 py-2.5 rounded-md text-left transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                  active
                    ? 'bg-zinc-900 text-white'
                    : 'text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900'
                }`}
              >
                <Icon className={`w-4 h-4 shrink-0 ${active ? 'text-white' : 'text-zinc-400'}`} />
                <span className="text-sm font-medium">{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="hidden lg:block mt-auto px-5 py-4 border-t border-zinc-200 text-xs text-zinc-500 space-y-1">
          <div className="font-medium text-zinc-700">Standard Nepali G2P</div>
          <div>
            Single public pipeline via <code className="text-zinc-700">nspc.core.text</code>
          </div>
          {inventory && (
            <div className="pt-1 tabular-nums text-zinc-500">
              {inventory.total_tokens} phones · {inventory.stats.lexicon_entries.toLocaleString()} lexicon ·{' '}
              {inventory.stats.gold_rows.toLocaleString()} Gold
            </div>
          )}
        </div>
      </aside>

      {/* Main workspace */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-14 px-6 bg-white border-b border-zinc-200 flex items-center justify-between gap-8 shrink-0">
          <div className="flex items-center gap-2 text-sm min-w-0">
            <span className="text-zinc-400 whitespace-nowrap shrink-0">NSPC-Kit</span>
            <span className="text-zinc-300" aria-hidden="true">/</span>
            <h1 className="font-semibold text-zinc-900 truncate">
              {SECTION_TITLES[section]}
            </h1>
          </div>

          <div className="flex items-center gap-3 shrink-0">
            {section !== 'phonemizer' ? (
              <button
                type="button"
                onClick={() => setSection('phonemizer')}
                className="px-4 py-2 text-xs font-medium text-white bg-zinc-900 hover:bg-zinc-800 rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
              >
                Open Phonemizer
              </button>
            ) : (
              <button
                type="button"
                onClick={() => setSection('gold')}
                className="px-4 py-2 text-xs font-medium text-zinc-700 bg-zinc-100 hover:bg-zinc-200 rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
              >
                Run Self-Check
              </button>
            )}
          </div>
        </header>

        <main className="flex-1 p-6 lg:p-8 max-w-7xl w-full mx-auto">
          {section === 'phonemizer' && (
            <PhonemizerView initialText={phonemizerText} onTextChange={setPhonemizerText} />
          )}
          {section === 'inventory' && (
            <InventoryView inventory={inventory} loading={inventoryLoading} />
          )}
          {section === 'lexicon' && <LexiconView onSendToPhonemizer={handleInspectWord} />}
          {section === 'gold' && <GoldAuditView onSendToPhonemizer={handleInspectWord} />}
        </main>
      </div>
    </div>
  );
}
