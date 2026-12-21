"""Fetch recent Nepali news text and extract a word corpus.

Deterministic: fetch -> strip HTML -> extract Devanagari tokens -> dedupe.

Two modes:
  * default          -> the portal HOMEPAGES only (~3.3k distinct words)
  * --pages N        -> also follow up to N article links per portal. Article
                        bodies carry far more distinct vocabulary, which is what
                        the 500-flagged-word halt threshold actually needs.

SEED SET: the first three portals were the original set. More were added
2026-09-24 (night autonomous run) because the original three expose only ~680
homepage article links in total, which capped the corpus at ~54k words — not
enough to keep supplying a fresh 500-flag batch once earlier batches had
resolved the first tranche.

LATIN / ENGLISH EXCLUSION (owner decision 2026-09-24): Roman-script tokens are
NOT part of the corpus. The engine is a Nepali G2P; code-switching is left to
downstream models, and admitting Latin here would turn the exception lexicon
into an English dictionary. Latin tokens are therefore dropped at the source —
and, so the drop is auditable rather than silent, recorded separately in
audit/corpus_latin_ignored.txt. They never reach the engine or the lexicon.

HINDI NUKTA EXCLUSION (owner ruling 2026-09-25): tokens containing Devanagari
nukta letters (क़ ख़ ग़ ज़ ड़ ढ़ फ़) are Hindi-orthography bleeds. Nepali writes
बडा / सडक / तर्फ WITHOUT the nukta; the nukta spellings (बड़ा, सड़क, तर्फ़) are
Hindi. The core Nepali G2P must not be adapted to Hindi spelling conventions,
so these tokens are dropped at the SOURCE exactly like Latin — recorded
separately in audit/corpus_hindi_ignored.txt (flag: IGNORED_HINDI). They never
reach the engine or the lexicon.

HINDI CANDRA-VOWEL EXCLUSION (owner ruling 2026-09-28): the same rule now covers
the two Candra vowel signs — Candra-E ॅ (U+0945) and Candra-O ॉ (U+0949).
Standard Nepali does NOT use either: Nepali writes हकी / रेकर्ड / डलर / स्टक
where Hindi writes हॉकी / रिकॉर्ड / डॉलर / स्टॉक. The ॉ form is Hindi
orthography, so a token containing it is a Hindi-source bleed and is dropped at
the source with the nukta tokens. (Until this ruling ॉ was treated as "definitive
loan evidence" in nspc/core/normalize.py, which let ~392 Hindi-spelled loan forms
be auto-pinned into the lexicon; see audit/hindi_bleed_2026-09-28.md.)

DANDA STRIP (owner directive 2026-09-25): the danda । (U+0964) and double danda
॥ (U+0965) are sentence punctuation, not word characters, but they sit inside the
Devanagari block so the token regex captures them (यो।, छिन्।). The engine
evaluates WORDS, so an attached danda corrupts frequency and OOV counts. Every
token is stripped of danda (and double danda) before it enters the corpus.

Writes one word per line to audit/corpus_latest.txt and prints a summary.
A3 GUARD (2026-11-12): by default the word list is UNIONED with the existing
corpus and a dated snapshot is written alongside it; a crawl can never again
erase the accumulated vocabulary. Pass --out-mode replace explicitly for the
old destructive behaviour.

Usage:
    python tools/scrape_corpus.py                # homepages only
    python tools/scrape_corpus.py --pages 40     # + up to 40 article pages/portal
"""
import argparse
import gzip
import html
import io
import collections
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import zlib

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "audit", "corpus_latest.txt")
# 2026-11-06 (production-readiness review, P0/E3): the deduplicated word list
# DISCARDS frequency at source, which makes "words used in daily life"
# unmeasurable. --counts-out keeps the running token counts in a second file
# without changing the deduped output that the harvest pipeline consumes.
COUNTS = os.path.join(HERE, "audit", "corpus_freq.tsv")
IGNORED = os.path.join(HERE, "audit", "corpus_latin_ignored.txt")
HINDI_IGNORED = os.path.join(HERE, "audit", "corpus_hindi_ignored.txt")

if HERE not in sys.path:
    sys.path.insert(0, HERE)
# Corpus tokens are canonicalised at the SOURCE (owner ruling 2026-09-25). The
# engine must never see non-canonical Unicode composites (फ़ U+095E vs फ़, or a
# mis-ordered ाे vs ो) — those spellings produce dead lexicon keys and spurious
# flags. `canonicalize` is the engine's own definition of canonical: it applies
# NFC AND rewrites matra order (NFC alone would miss असाेज -> असोज).
# It also folds the sibling legacy encoding of <au>, ा+ै -> ौ (owner
# authorization 2026-09-28): काठमाडाैँ -> काठमाडौँ, माैसम -> मौसम. Both folds
# are needed here because the corpus is the INPUT to the flagger: a token left
# unfolded is a token the Step 1a artifact filter discards as "two consecutive
# matras" instead of resolving.
from nspc.core.normalize import canonicalize as _canon      # noqa: E402

SOURCES = [
    "https://www.setopati.com/",
    "https://www.onlinekhabar.com/",
    "https://ekantipur.com/",
    "https://nagariknews.nagariknetwork.com/",
    "https://www.annapurnapost.com/",
    "https://www.ratopati.com/",
    "https://www.himalkhabar.com/",
    "https://deshsanchar.com/",
    "https://www.kantipurdaily.com/",
    "https://www.nepalpress.com/",
    "https://arthasarokar.com/",
    # --- widened 2026-09-25 (owner: accumulate 500 genuine flags overnight) ---
    # The original 11 portals were exhausted by `--max-pages 3500` (the cap, not
    # the link pool, was binding), so the corpus could not grow and the flag
    # yield fell with each resolved batch. Each seed below was verified with
    # curl (HTTP 200) AND probed for Devanagari tokens + same-host article
    # links; ghatana.com (JS-only, 0 tokens) and rajdhani.com.np (7 tokens,
    # 0 links) were rejected. The last three expose few article links but a
    # large homepage vocabulary, which is still free flag surface.
    "https://www.nepalipatra.com/",        # 502 tok / 87 links
    "https://www.karobardaily.com/",       # 696 tok / 122 links
    "https://www.ukeraa.com/",             # 1629 tok / 206 links
    "https://www.arthapath.com/",          # 1031 tok / 94 links
    "https://www.lokantar.com/",           # 938 tok / 143 links
    "https://swasthyakhabar.com/",         # 1756 tok / 155 links
    "https://www.imagekhabar.com/",        # 1043 tok / 127 links
    "https://www.samacharpati.com/",       # 114 tok / 37 links
    "https://www.khabarhub.com/",          # 793 tok / 4 links
    "https://www.shilapatra.com/",         # 901 tok / 0 links
    "https://www.bizmandu.com/",           # 844 tok / 1 link
    # --- Batch 20 expansion (owner directive 2026-09-26) ---------------------
    # The 22-portal envelope was exhausted (Sweep B19 yielded only 25 fresh
    # flags; after Batch 20 the residual was 3). 24 candidates were probed with
    # this module's OWN helpers (fetch + words + article_links); the bar was
    # HTTP 200, uniq >= 300 Devanagari tokens and >= 5 same-host article links.
    # REJECTED: gorkhapatraonline.com, khojkhabar.com, sharekhabar.com,
    # matopati.com (SSL/tunnel errors); bankmandu.com, news24nepal.tv,
    # nepsealpha.com (0 tokens — JS-only shells).
    "https://www.setokhabar.com/",         # 1834 uniq / 309 links
    "https://www.arthiknews.com/",         #  879 uniq / 113 links
    "https://www.hamropatro.com/",         #  740 uniq /  46 links
    "https://www.arthakendra.com/",        #  638 uniq / 103 links
    "https://www.dainiknepal.com/",        #  611 uniq /  80 links
    "https://www.sahityapost.com/",        #  593 uniq / 165 links
    "https://www.merolagani.com/",         #  544 uniq /   7 links
    "https://www.capitalnepal.com/",       #  534 uniq /  85 links
    "https://www.onlinepatrika.com/",      #  441 uniq /  85 links
    # Large homepage vocabulary, few article links — still free flag surface
    # (same rationale as the 2026-09-25 widening):
    "https://www.bizshala.com/",           #  960 uniq /   2 links
    "https://www.newsofnepal.com/",        #  896 uniq /   0 links
    "https://www.himalayakhabar.com/",     #  708 uniq /   1 link
    "https://www.nepallive.com/",          #  681 uniq /   1 link
    "https://www.sancharpatra.com/",       #  553 uniq /   0 links
    # --- Zero-Touch expansion (autonomous, 2026-09-27) -----------------------
    # The 36-portal envelope was exhausted at 4,000 pages (Sweep B21 yielded 393
    # flags, corpus 123,577, then Batch 23 drove flags to 0). 32 candidates were
    # probed with this module's OWN helpers (fetch + words + article_links); the
    # bar was HTTP 200, >= 300 uniq Devanagari tokens and >= 5 same-host article
    # links. REJECTED: 502-tunnel / SSL-cert failures (nepal24hours, khabaronline,
    # nayapatrika, arthamandal, rajniti, gaunlepost, chitwanpost, karnalipost,
    # moneycontrolnepal, nepalgunjnews, himalayansthan, sahitya.com.np, chalphal,
    # nepalsamaya), 400 (madheshpost), 0-token shells (businesskhabar, bizpatrika,
    # sharebazar), <300 uniq (janakpost 220).
    "https://www.khaskhabar.com/",         # 1261 uniq / 204 links
    "https://www.techpana.com/",           #  923 uniq / 172 links
    "https://www.dcnepal.com/",            #  884 uniq / 163 links
    "https://www.samayaonline.com/",       #  804 uniq /  12 links
    "https://www.koshipost.com/",          #  722 uniq /  83 links
    "https://www.mechikhabar.com/",        #  711 uniq / 117 links
    "https://www.souryaonline.com/",       #  631 uniq / 150 links
    # Large homepage vocabulary, few article links — still free flag surface:
    "https://www.kendrabindu.com/",        #  959 uniq /   2 links
    "https://www.himalpress.com/",         #  910 uniq /   0 links
    "https://www.banijyanews.com/",        #  678 uniq /   0 links
    "https://www.nepalnews.com/",          #  553 uniq /   4 links
    "https://www.nepalipost.com/",         #  494 uniq /   0 links
    # --- Domain-diversity expansion (owner directive 2026-09-27) -------------
    # "The Next Frontier: Linguistic Diversity." Volume was exhausted (corpus
    # 189,221, flags 0). This expansion shifts from VOLUME to DOMAIN DIVERSITY,
    # so flags surface from registers the news portals don't cover:
    #   * legal_gov   -> deeply nested Sanskrit Tatsama compounds
    #   * tech_fin    -> modern English loans, acronyms, novel consonant codas
    #   * lit_opinion -> conversational Nepali, dialect, informal suffixes
    # 83 candidates were probed with this module's OWN helpers (fetch + words +
    # article_links); the bar was HTTP 200, uniq >= 300 Devanagari tokens and
    # >= 5 same-host article links (uniq >= 450 admits a nav-thin homepage).
    # REJECTED: URLError/HTTPError on parliament, nepal.gov.np, mof.gov.np,
    # doin, election, nepalbar, oag(0 uniq); JS-only shells (techsansar,
    # ictframe, gadgetbytenepal, nepalipaisa, sharesansar, nepalitelecom,
    # nepsealpha, investopaper, techlekh, trendmandu, ictbyte, technepal);
    # <300 uniq (nrb 114, kavya/khojpatra 128, laghukatha 121, sarokarmedia
    # 193); nepalipaisa/merolagani already-or-shell.
    #   NOTE: lawcommission.gov.np scored 263 uniq on a nav-thin homepage but
    #   its ARTICLE pages are rich (632 uniq on one page, 749 union over 6) ->
    #   admitted on that evidence. sebon.gov.np's 102 "links" proved to be CSS
    #   assets, not articles -> rejected.
    # ---- legal_gov ----
    "https://supremecourt.gov.np/",        # 4725 uniq / 825 links
    "https://www.npc.gov.np/",             #  555 uniq / 160 links
    "https://www.moha.gov.np/",            #  424 uniq / 100 links
    "https://www.moic.gov.np/",            #  411 uniq / 109 links
    "https://www.mocit.gov.np/",           #  411 uniq / 109 links
    "https://mohp.gov.np/",                #  410 uniq / 107 links
    "https://www.ppmo.gov.np/",            #  371 uniq / 198 links
    "https://www.moljpa.gov.np/",          #  352 uniq /  15 links
    "https://opmcm.gov.np/",               #  348 uniq /  80 links
    "https://lawcommission.gov.np/",       #  263 uniq /  70 links (articles 632)
    # ---- tech_fin ----
    "https://www.ictsamachar.com/",        # 3675 uniq / 950 links
    "https://bankingkhabar.com/",          #  706 uniq / 139 links
    # ---- lit_opinion ----
    "https://www.sahityasangraha.com/",    # 1236 uniq /   0 links
    "https://matribhuminews.com/",         #  885 uniq / 165 links
    "https://www.himalini.com/",           #  763 uniq / 165 links
    "https://www.samayakhabar.com/",       #  614 uniq /  80 links
    "https://www.nepalisahitya.com/",      #  592 uniq /   2 links
    "https://www.nepalikalasahitya.com/",  #  568 uniq /   7 links
    "https://www.samakalinsahitya.com/",   #  387 uniq /  64 links
    # --- Domain-diversity expansion, round 2 (night shift 2026-09-28) --------
    # The 67-source set was saturated (corpus clean at 221,867, 0 flags), so a
    # repeat crawl would re-fetch the same BFS prefix. Widened into registers
    # still uncovered: health, agriculture, sports, culture/opinion.
    # 22 candidates probed with tools/probe_sources.py; bar unchanged.
    # REJECTED: URLError/HTTPError (healthpatrika, medicmagazine, kisannews,
    # collegereaders, sportsnepal, dharmikpatrika); JS-only shells (healthkhabar,
    # krishinews, shikshasanjal, educatenepal, edusanjal, goalnepal,
    # recordnepal); <300 uniq (hamrodoctor 1, krishipath 0).
    #   NOTE: the education and health registers are largely JS-rendered in
    #   Nepal -- same pattern as the tech-blog segment.
    # ---- health ----
    "https://swasthyaonline.com/",         #  450 uniq /   0 links
    # ---- agriculture ----
    "https://agrotimes.com.np/",           #  478 uniq / 113 links
    # ---- sports ----
    "https://www.kheladi.com/",            #  537 uniq / 130 links
    "https://www.khelpati.com/",           #  435 uniq /  79 links
    # ---- culture / opinion ----
    "https://www.sancharkendra.com/",      #  774 uniq /   1 link
    "https://nepalkhabar.com/",            #  697 uniq / 140 links
    # --- Regional / provincial (night shift 2026-09-28) ----------------------
    # The yield curve had collapsed (939 -> 117 -> 11 rows per cycle), i.e. the
    # 73-source set was saturated. Regional portals are the one register still
    # uncovered AND they target the owner's "regional dialects / conversational
    # Nepali" goal. 12 candidates probed with tools/probe_sources.py; bar
    # unchanged. REJECTED: URLError (birgunjnews, teraidaily, karnalinews,
    # madheshyug, biratnagar, kailalinews); JS-only (dhangadhi); <300 uniq
    # (jhapaonline 383 is below the 450 bigvocab line for a 0-link homepage).
    "https://www.butwalonline.com/",       #  520 uniq /   0 links
    "https://www.pahichan.com/",           #  515 uniq /   1 link
    "https://www.pokharacity.com/",        #  481 uniq /   0 links
    "https://www.sudurnews.com/",          #  459 uniq /  72 links
    # --- Source hunt 2026-09-28 (post-night; regional + entertainment + news) -
    # 50 candidates probed with tools/probe_sources.py; bar unchanged.
    # gorkhapatraonline.com now PASSES (1,020 uniq) -- it was SSL-blocked during
    # the Batch 20 widening; worth re-probing old SSL failures periodically.
    # REJECTED: URLError/HTTPError (ilamnews, nepalientertainment, kalakar,
    # nepalilifestyle, healthyfood, lifestyle, nrn, nepalimission, nepalbusiness,
    # businessage, kapilvastu, parvati, syangja, dharan, morang, pokharanews,
    # nepalgunjnews, ilam, damak, gaidakot, sahasanchar, janabato, nepalipukar,
    # kantipur, nepalnews24); JS-only/0-uniq (cinepati, foodnepal,
    # nepaldiaspora, deshnepal, birtamode, sunsarinews); <300 uniq (musicnepal
    # 74, filmynepal 225). NOTE nepalipost.com re-appeared but is ALREADY in
    # SOURCES (deduped).
    # ---- regional ----
    "https://www.gorkhapatraonline.com/",  # 1020 uniq / 170 links
    "https://www.mysansar.com/",           #  644 uniq /   1 link
    "https://www.jhapanews.com/",          #  500 uniq /   1 link
    "https://www.janakpurnews.com/",       #  398 uniq /  12 links
    # ---- entertainment (informal register) ----
    "https://www.kalakarmi.com/",          #  772 uniq / 128 links
    # ---- news ----
    "https://www.lokpath.com/",            #  857 uniq / 117 links
    "https://www.ujyaaloonline.com/",      #  431 uniq /  78 links
]

# Long-form / विचार (opinion, editorial, ideas, literature) section indexes.
# Owner directive 2026-12-06: news homepages recycle the same day's vocabulary;
# opinion/feature sections carry the long-form prose the audit needs. Verified
# live (HTTP 200 + Devanagari tokens + same-host article links) on 2026-12-06.
SECTION_SEEDS = [
    "https://ekantipur.com/opinion",                    # 1094 tok /  67 links
    "https://www.onlinekhabar.com/category/opinion",    # 2098 tok / 321 links
    "https://nepalkhabar.com/category/opinion",         #  402 tok /  45 links
    "https://www.newsofnepal.com/category/opinion",     #  217 tok /  33 links
    "https://www.techpana.com/ne/category/opinion",     #  899 tok / 323 links
    "https://www.ratopati.com/opinion",                 #  784 tok / 157 links
]
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
TAG = re.compile(r"<[^>]+>")
SCRIPT = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.I | re.S)
DEV = re.compile(r"[\u0900-\u097F]{3,}")
NONWORD = re.compile(r"[^\u0900-\u097F]")
# Devanagari punctuation: danda । (U+0964) and double danda ॥ (U+0965). These
# are SENTENCE punctuation, not part of a word. The G2P engine evaluates words,
# so punctuation attached to a token corrupts the frequency and OOV counts
# (owner directive 2026-09-25). Stripped from every token before it enters the
# corpus — the DEV class captures U+0964/U+0965 because they sit inside
# \u0900-\u097F, and NONWORD (which keeps all Devanagari) does not remove them.
DANDA = re.compile(r"[\u0964\u0965]")
# Latin/English run: an "ignored" token. Captured only to be recorded, never
# to be fed to the engine.
LATIN = re.compile(r"[A-Za-z][A-Za-z'\-]*")
# Devanagari nukta letters (owner ruling 2026-09-25): क़ ख़ ग़ ज़ ड़ ढ़ फ़ —
# the precomposed block U+0958..U+095E plus the combining nukta U+093C (covers
# any decomposed residue). Extended 2026-09-28 with the Candra vowel signs —
# Candra-E ॅ U+0945, Candra-O matra ॉ U+0949 AND its independent form ऑ U+0911
# — and rra-with-nuqta ऱ (U+0931): standard Nepali uses none of them. A token
# containing any of these is a Hindi/Marathi-orthography bleed and is dropped
# at the source (flag: IGNORED_HINDI), never fed to the engine.
# ⚠ U+0911 (ऑ) was MISSED in the first pass (2026-09-28) — the lexicon kept 61
# ऑ rows (ऑफिस, ऑनलाइन …) whose phones were broken (the engine DROPS ऑ), so it
# is now included here and in _zt_generate._NON_NEPALI_CHARS.
HINDI_BLEED = re.compile(r"[\u0958-\u095e\u093c\u0945\u0949\u0911\u0931]")
HREF = re.compile(r"""href\s*=\s*["']([^"']+)["']""", re.I)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        cenc = (r.headers.get("Content-Encoding") or "").lower()
    # Some portals (techpana.com) send a gzip body even though urllib did not
    # advertise Accept-Encoding. Decode it or the page is 0 Devanagari tokens.
    if raw[:2] == b"\x1f\x8b" or "gzip" in cenc:
        try:
            raw = gzip.decompress(raw)
        except OSError:
            pass
    elif "deflate" in cenc:
        try:
            raw = zlib.decompress(raw)
        except zlib.error:
            try:
                raw = zlib.decompress(raw, -zlib.MAX_WBITS)
            except zlib.error:
                pass
    for enc in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "ignore")


def words(html_text):
    """Return (devanagari_words, latin_ignored, hindi_ignored) from a page."""
    html_text = SCRIPT.sub(" ", html_text)
    text = html.unescape(TAG.sub(" ", html_text))
    found, hindi = [], []
    for tok in DEV.findall(text):
        tok = NONWORD.sub("", tok)
        tok = DANDA.sub("", tok)             # strip । ॥ (owner directive 2026-09-25)
        tok = _canon(tok)                    # canonical form (NFC + matra order)
        if len(tok) >= 3:
            if HINDI_BLEED.search(tok):
                # Hindi-orthography bleed (nukta / candra vowel) -> dropped at source.
                hindi.append(tok)
            else:
                found.append(tok)
    ignored = [t for t in LATIN.findall(text) if len(t) >= 2]
    return found, ignored, hindi


def _bare_host(netloc):
    return netloc.lower()[4:] if netloc.lower().startswith("www.") else netloc.lower()


def article_links(html_text, base):
    """Same-host links that look like articles (path has a digit or >=2 segs).

    www. and bare host are treated as the same site: newsofnepal.com links its
    articles as `newsofnepal.com/2026/...` while the seed is `www.newsofnepal.com`,
    which previously yielded exactly one article link.
    """
    host = _bare_host(urllib.parse.urlsplit(base).netloc)
    seen, out = set(), []
    for h in HREF.findall(html_text):
        u = urllib.parse.urljoin(base, h)
        sp = urllib.parse.urlsplit(u)
        if sp.scheme not in ("http", "https") or _bare_host(sp.netloc) != host:
            continue
        path = sp.path.rstrip("/")
        segs = [s for s in path.split("/") if s]
        if not segs:
            continue
        # article-ish: at least two path segments, or a numeric id somewhere
        if len(segs) >= 2 or any(ch.isdigit() for ch in path):
            clean = urllib.parse.urlunsplit((sp.scheme, sp.netloc, sp.path, "", ""))
            if clean not in seen and clean != base:
                seen.add(clean)
                out.append(clean)
    return out


# Hub pages: homepages, section/category indexes and archive pagination. These
# are link-rich and are re-read every round to discover newly published pieces
# plus deeper archive pages.
HUB_PATH = re.compile(
    r"(?:^|/)(?:category|categories|section|sections|page|paged|opinion|ideas?|"
    r"editorial|columns?|feature|features?|think|analysis|sahitya|literature|"
    r"world|business|economy|sports?|technology|health|education|lifestyle|"
    r"entertainment|news)(?:/|$)", re.I)

_ASSET = re.compile(
    r"\.(?:css|js|mjs|png|jpe?g|gif|svg|webp|ico|bmp|pdf|docx?|xlsx?|zip|rar|"
    r"gz|mp3|mp4|avi|woff2?|ttf|eot|xml|json)(?:[?#]|$)", re.I)
_UTILITY = ("wp-admin", "wp-content", "wp-json", "wp-login", "xmlrpc",
            "/feed", "/tag/", "/author/", "/about", "/contact", "/privacy",
            "/advert", "/login", "/signup", "/subscribe", "cdn-cgi",
            "/search", "/page/0")


def page_links(html_text, base):
    """Same-host page links for a HUB (homepage/section/archive index).

    Unlike `article_links`, this keeps single-segment section URLs and archive
    pagination (`/page/2/`, `?page=3`) so the crawl can walk older long-form
    content instead of re-reading today's homepage. Assets and utility pages
    are dropped.
    """
    host = _bare_host(urllib.parse.urlsplit(base).netloc)
    seen, out = set(), []
    for h in HREF.findall(html_text):
        u = urllib.parse.urljoin(base, h)
        sp = urllib.parse.urlsplit(u)
        if sp.scheme not in ("http", "https") or _bare_host(sp.netloc) != host:
            continue
        low = (sp.path + "?" + sp.query).lower()
        if _ASSET.search(sp.path) or any(s in low for s in _UTILITY):
            continue
        if not sp.path.strip("/") and not sp.query:
            continue                      # the homepage itself
        # keep the query only when it is archive pagination; drop tracking junk
        query = sp.query if re.search(r"(?:^|&)(?:page|paged|start)=?\d+", sp.query) else ""
        clean = urllib.parse.urlunsplit((sp.scheme, sp.netloc, sp.path, query, ""))
        if clean not in seen and clean != base:
            seen.add(clean)
            out.append(clean)
    return out


def read_corpus_words(path):
    """Return the accumulated word list, or [] when the file does not exist.

    Kept deliberately simple/pure so the A3 data-loss guard is unit-testable
    without doing a network crawl.
    """
    if not path or not os.path.isfile(path):
        return []
    with io.open(path, encoding="utf-8") as fh:
        return [ln.rstrip("\r\n") for ln in fh]


def union_word_lists(existing, new):
    """`existing` + every word in `new` not already present, order-preserving.

    A3 DATA-LOSS GUARD (2026-11-12). Until this fix, `--out` was opened with
    "w" and written with ONLY the words seen in the current crawl, erasing the
    196,842 accumulated distinct words in audit/corpus_latest.txt. A crawl is
    additive evidence: it may ADD words, it may never DISCARD them. Blank and
    comment lines are ignored so a header in a hand-edited corpus is harmless.
    """
    out, seen = [], set()
    for w in list(existing) + list(new):
        if not w or w.startswith("#") or w in seen:
            continue
        seen.add(w)
        out.append(w)
    return out


def write_corpus(path, new_words, out_mode="union"):
    """Write this crawl's words into `path` WITHOUT losing accumulated words.

    Returns (final_words, snapshot_path, prior_count, lost_count). Pure apart
    from the two files it writes, so the A3 guard is testable with tmp_path and
    needs no network crawl. `out_mode="replace"` is the old destructive
    behaviour and is reachable only by explicit caller request.
    """
    out_dir = os.path.dirname(path) or "."
    os.makedirs(out_dir, exist_ok=True)
    if out_mode == "union":
        prior = read_corpus_words(path)
        final = union_word_lists(prior, new_words)
        lost = len(set(w for w in prior if w and not w.startswith("#")) -
                   set(final))
        if lost:
            raise RuntimeError("A3 union lost %d accumulated words" % lost)
    elif out_mode == "replace":
        prior, final, lost = [], list(new_words), 0
    else:
        raise ValueError("unknown out-mode: %s" % out_mode)
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(final) + "\n")
    # A10: a dated, never-overwritten snapshot doubles as the per-run manifest.
    stamp = time.strftime("%Y%m%d_%H%M%S")
    snap = os.path.join(out_dir, "corpus_snapshot_%s.txt" % stamp)
    with io.open(snap, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(final) + "\n")
    return final, snap, len(prior), lost


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=0,
                    help="max article links followed per page "
                         "(0 = homepages only)")
    ap.add_argument("--depth", type=int, default=1,
                    help="crawl depth: 1 = homepage->articles; "
                         "2 = also follow links found on articles")
    ap.add_argument("--max-pages", type=int, default=0,
                    help="hard cap on total article fetches (0 = unlimited)")
    ap.add_argument("--deadline", default="",
                    help="wall-clock HH:MM at which to STOP the crawl "
                         "('' = no limit). A page cap alone is not enough for "
                         "an overnight run: the measured rate varies with crawl "
                         "depth (~1.4-1.8 s/page deep vs ~1.1 shallow), so a "
                         "fixed --max-pages can overrun a downstream report. "
                         "This makes the crawl deadline-safe by construction.")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--out-mode", choices=("union", "replace"), default="union",
                    help="A3 guard (2026-11-12): 'union' (DEFAULT) merges the "
                         "words from this crawl into the accumulated corpus and "
                         "also writes a dated snapshot, so no word is ever "
                         "lost. 'replace' restores the old destructive "
                         "behaviour and must be requested EXPLICITLY.")
    ap.add_argument("--counts-out", default=COUNTS,
                    help="write word<TAB>token_count, sorted by descending "
                         "frequency. Pass '' to disable. The deduped --out "
                         "file is unchanged; this only ADDS frequency data.")
    ap.add_argument("--ignored", default=IGNORED)
    ap.add_argument("--hindi-ignored", default=HINDI_IGNORED,
                    help="log of Hindi-nukta tokens dropped at source")
    ap.add_argument("--sleep", type=float, default=0.2,
                    help="polite delay between fetches (s)")
    args = ap.parse_args()

    # Wall-clock stop, so a deep crawl can never overrun its downstream reader
    # no matter how many pages --max-pages asked for.
    stop_at = None
    if args.deadline:
        try:
            _hh, _mm = (int(x) for x in args.deadline.split(":"))
        except ValueError:
            sys.exit("--deadline must be HH:MM, got %r" % args.deadline)
        _t = time.localtime()
        stop_at = time.mktime((_t.tm_year, _t.tm_mon, _t.tm_mday,
                               _hh, _mm, 0, 0, 0, -1))
        if stop_at <= time.time():
            stop_at += 86400          # already past today -> tomorrow
        print("deadline: stop at %s" % args.deadline)

    seen, ordered = set(), []
    latin_seen, latin_ordered = set(), []
    hindi_seen, hindi_ordered = set(), []
    counts = collections.Counter()      # 2026-11-06: real token frequency
    ok, fail = 0, []
    articles = 0
    visited = set()

    def add(dev, latin, hindi):
        for w in dev:
            counts[w] += 1             # EVERY occurrence, not just the first
            if w not in seen:
                seen.add(w)
                ordered.append(w)
        for w in latin:
            if w.lower() not in latin_seen:
                latin_seen.add(w.lower())
                latin_ordered.append(w)
        for w in hindi:
            if w not in hindi_seen:
                hindi_seen.add(w)
                hindi_ordered.append(w)

    # Breadth-first crawl. Depth 1 = homepages -> their article links.
    # Depth 2 also follows links discovered on those articles, which is what
    # lifts the corpus past the ~1,580-article homepage-link ceiling.
    from collections import deque
    frontier = deque((u, 0) for u in SOURCES)
    while frontier:
        url, d = frontier.popleft()
        if url in visited:
            continue
        if args.max_pages and articles >= args.max_pages:
            break
        if stop_at is not None and time.time() >= stop_at:
            print("DEADLINE %s reached after %d articles"
                  % (args.deadline, articles))
            break
        visited.add(url)
        try:
            page = fetch(url)
        except Exception as e:                              # noqa: BLE001
            if d == 0:
                fail.append(url)
                print(f"FAIL {url} -> {e}")
            else:
                print(f"     skip {url} -> {e}")
            continue
        if d == 0:
            ok += 1
        else:
            articles += 1
        dev, latin, hindi = words(page)
        add(dev, latin, hindi)
        if d < args.depth and args.pages > 0:
            for u in article_links(page, url)[:args.pages]:
                if u not in visited:
                    frontier.append((u, d + 1))
        time.sleep(args.sleep)

    final, snap, prior_n, lost = write_corpus(args.out, ordered,
                                              args.out_mode)
    if args.out_mode == "union":
        print("corpus union       : %d prior + %d this run -> %d (lost %d)"
              % (prior_n, len(ordered), len(final), lost))
    else:
        print("WARNING: --out-mode replace DISCARDS the accumulated corpus")
    print("corpus snapshot    : %s" % snap)
    if args.counts_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.counts_out)),
                    exist_ok=True)
        with io.open(args.counts_out, "w", encoding="utf-8",
                     newline="\n") as f:
            f.write("# word\ttoken_count\t(from tools/scrape_corpus.py, "
                    "every occurrence counted)\n")
            for w, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
                f.write("%s\t%d\n" % (w, n))
        print("token counts       : %d tokens / %d distinct -> %s"
              % (sum(counts.values()), len(counts), args.counts_out))
    with io.open(args.ignored, "w", encoding="utf-8", newline="\n") as f:
        f.write("# Latin/English tokens EXCLUDED from the corpus (owner "
                "decision 2026-09-24).\n")
        f.write("# Recorded for audit only — never fed to the engine, never "
                "added to the lexicon.\n")
        f.write("\n".join(latin_ordered) + "\n")
    with io.open(args.hindi_ignored, "w", encoding="utf-8", newline="\n") as f:
        f.write("# Hindi-orthography tokens EXCLUDED from the corpus: nukta "
                "(क़ ख़ ग़ ज़ ड़ ढ़ फ़, owner ruling 2026-09-25) and candra "
                "vowels (ॅ ॉ, owner ruling 2026-09-28).\n")
        f.write("# Nepali writes बडा/सडक/तर्फ and हकी/रेकर्ड/डलर/स्टक; the "
                "nukta and candra spellings are Hindi-orthography bleeds.\n")
        f.write("# Recorded for audit only — never fed to the engine, never "
                "added to the lexicon.\n")
        f.write("\n".join(hindi_ordered) + "\n")

    print(f"sources ok/fail    : {ok}/{len(SOURCES)}")
    print(f"article pages      : {articles}")
    print(f"distinct words     : {len(ordered)}  (devanagari corpus)")
    print(f"latin ignored      : {len(latin_ordered)}  (dropped at source)")
    print(f"hindi bleed ignored: {len(hindi_ordered)}  (nukta+candra, dropped at source)")
    print(f"output             : {args.out}")
    print(f"ignored log        : {args.ignored}")
    print(f"hindi ignored log  : {args.hindi_ignored}")
    if ok == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
