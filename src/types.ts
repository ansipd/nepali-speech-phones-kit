export interface ClrExplanation {
  selected?: string;
  rule?: string;
  reason?: string;
  'schwa action'?: string;
  [key: string]: unknown;
}

export interface PhonemeRecord {
  sentence_id: number;
  token_index: number;
  text: string;
  phones: string;
  ipa: string;
  tokens: string[];
  branch: string | null;
  retain: boolean;
  source: string;
  oov: boolean;
  prev: string | null;
  nxt: string | null;
  tags: Record<string, unknown>;
  trace: string[];
  clr: ClrExplanation | null;
  codepoints: string[];
}

export interface PhonemizeSummary {
  token_count: number;
  sentence_count: number;
  oov_count: number;
  lexicon_count: number;
  clr_count: number;
  full_ipa: string;
  full_phones: string;
}

export interface PhonemizeResponse {
  records: PhonemeRecord[];
  summary: PhonemizeSummary;
}

export interface InventoryToken {
  token: string;
  ipa: string;
}

export interface InventoryResponse {
  version: string;
  total_tokens: number;
  vowels: InventoryToken[];
  consonants: InventoryToken[];
  stats: {
    lexicon_entries: number;
    token_overrides: number;
    standalone_words: number;
    gold_rows: number;
    verified_rows: number;
  };
}

export interface LexiconItem {
  word: string;
  phones: string;
  ipa: string;
  has_override: boolean;
  retain: boolean | null;
  native_verified: string;
  exception_type: string;
  entry_kind: string;
  source_batch: string;
  notes: string;
}

export interface LexiconResponse {
  total: number;
  offset: number;
  limit: number;
  items: LexiconItem[];
}

export interface GoldItem {
  id: string;
  word: string;
  phones: string;
  ipa: string;
  schwa_labels: string;
  engine_phones: string;
  engine_ipa: string;
  engine_source: string;
  engine_branch: string | null;
  match: boolean;
}

export interface GoldResponse {
  total: number;
  offset: number;
  limit: number;
  items: GoldItem[];
}

export interface SelfCheckItem {
  name: string;
  ok: boolean;
  detail: string;
}

export interface SelfCheckResponse {
  version: string;
  passed: boolean;
  checks: SelfCheckItem[];
}

export type WorkbenchSection = 'phonemizer' | 'inventory' | 'lexicon' | 'gold';
