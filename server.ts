import express from 'express';
import { spawn, ChildProcessWithoutNullStreams } from 'node:child_process';
import readline from 'node:readline';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const PORT = Number(process.env.PORT) || 3000;
const IS_PROD = process.env.NODE_ENV === 'production';

interface PendingRequest {
  resolve: (data: unknown) => void;
  reject: (err: Error) => void;
  timer: NodeJS.Timeout;
}

class NspcPythonBridge {
  private proc: ChildProcessWithoutNullStreams | null = null;
  private readyPromise: Promise<void> | null = null;
  private pending = new Map<number, PendingRequest>();
  private nextId = 1;
  private stderrBuf = '';

  private start(): Promise<void> {
    if (this.readyPromise) return this.readyPromise;

    this.readyPromise = new Promise<void>((resolve, reject) => {
      const workerPath = path.join(__dirname, 'scripts', 'nspc_worker.py');
      const proc = spawn('python3', ['-u', workerPath], {
        cwd: __dirname,
        env: { ...process.env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8' },
        stdio: ['pipe', 'pipe', 'pipe'],
      });
      this.proc = proc;
      this.stderrBuf = '';

      let settled = false;
      const startupTimer = setTimeout(() => {
        if (!settled) {
          settled = true;
          reject(new Error('NSPC Python worker startup timed out'));
          proc.kill();
        }
      }, 20000);

      const rl = readline.createInterface({ input: proc.stdout });
      rl.on('line', (line) => {
        if (!line.trim()) return;
        try {
          const msg = JSON.parse(line);
          if (!settled && msg.ready) {
            settled = true;
            clearTimeout(startupTimer);
            resolve();
            return;
          }
          const req = this.pending.get(msg.id);
          if (req) {
            clearTimeout(req.timer);
            this.pending.delete(msg.id);
            if (msg.ok) {
              req.resolve(msg.data);
            } else {
              req.reject(new Error(msg.error || 'NSPC engine error'));
            }
          }
        } catch (err) {
          console.error('[nspc-worker] Failed to parse line:', err);
        }
      });

      proc.stderr.on('data', (chunk) => {
        this.stderrBuf += chunk.toString('utf-8');
        if (this.stderrBuf.length > 4000) {
          this.stderrBuf = this.stderrBuf.slice(-4000);
        }
      });

      proc.on('error', (err) => {
        clearTimeout(startupTimer);
        if (!settled) {
          settled = true;
          reject(err);
        }
        this.failAll(err);
      });

      proc.on('exit', (code, signal) => {
        clearTimeout(startupTimer);
        const err = new Error(
          `NSPC Python worker exited (code=${code}, signal=${signal})${this.stderrBuf ? `: ${this.stderrBuf.trim()}` : ''}`
        );
        if (!settled) {
          settled = true;
          reject(err);
        }
        this.failAll(err);
      });
    });

    return this.readyPromise;
  }

  private failAll(err: Error) {
    this.proc = null;
    this.readyPromise = null;
    for (const req of this.pending.values()) {
      clearTimeout(req.timer);
      req.reject(err);
    }
    this.pending.clear();
  }

  async call<T>(action: string, payload: Record<string, unknown> = {}, timeoutMs = 15000): Promise<T> {
    await this.start();
    const proc = this.proc;
    if (!proc || proc.killed || !proc.stdin.writable) {
      this.readyPromise = null;
      await this.start();
    }
    const activeProc = this.proc;
    if (!activeProc || !activeProc.stdin.writable) {
      throw new Error('NSPC Python worker is unavailable');
    }

    const id = this.nextId++;
    return new Promise<T>((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`NSPC request "${action}" timed out`));
      }, timeoutMs);

      this.pending.set(id, {
        resolve: (data) => resolve(data as T),
        reject,
        timer,
      });

      activeProc.stdin.write(JSON.stringify({ id, action, payload }) + '\n', 'utf-8');
    });
  }

  shutdown() {
    if (this.proc && !this.proc.killed) {
      this.proc.kill();
    }
  }
}

const nspc = new NspcPythonBridge();

async function createServer() {
  const app = express();
  app.use(express.json({ limit: '256kb' }));

  // Health check
  app.get('/api/health', async (_req, res) => {
    try {
      const inv = await nspc.call<{ version: string; total_tokens: number }>('inventory');
      res.json({ ok: true, version: inv.version, total_tokens: inv.total_tokens });
    } catch (err) {
      res.status(503).json({ ok: false, error: err instanceof Error ? err.message : 'Engine unavailable' });
    }
  });

  // Phonemize Devanagari / mixed-script text through nspc.core.text.phonemize_text
  app.post('/api/phonemize', async (req, res) => {
    const rawText = typeof req.body?.text === 'string' ? req.body.text : '';
    if (rawText.length > 20000) {
      res.status(400).json({ error: 'Input text exceeds 20,000 character limit.' });
      return;
    }
    const mode = req.body?.mode === 'phonetic' ? 'phonetic' : 'default';
    const formal = Boolean(req.body?.formal);
    const debugClr = req.body?.debug_clr !== false;

    try {
      const data = await nspc.call('phonemize', {
        text: rawText,
        mode,
        formal,
        debug_clr: debugClr,
      });
      res.json(data);
    } catch (err) {
      res.status(500).json({ error: err instanceof Error ? err.message : 'Phonemization failed' });
    }
  });

  // Canonical inventory + dataset summary
  app.get('/api/inventory', async (_req, res) => {
    try {
      const data = await nspc.call('inventory');
      res.json(data);
    } catch (err) {
      res.status(500).json({ error: err instanceof Error ? err.message : 'Failed to load inventory' });
    }
  });

  // Searchable lexicon browser
  app.get('/api/lexicon', async (req, res) => {
    const q = typeof req.query.q === 'string' ? req.query.q.slice(0, 120) : '';
    const kind = typeof req.query.kind === 'string' ? req.query.kind : 'all';
    const limit = Math.min(Math.max(Number(req.query.limit) || 50, 1), 200);
    const offset = Math.max(Number(req.query.offset) || 0, 0);

    try {
      const data = await nspc.call('lexicon', { q, kind, limit, offset });
      res.json(data);
    } catch (err) {
      res.status(500).json({ error: err instanceof Error ? err.message : 'Failed to query lexicon' });
    }
  });

  // Searchable Gold truth vs live engine comparison
  app.get('/api/gold', async (req, res) => {
    const q = typeof req.query.q === 'string' ? req.query.q.slice(0, 120) : '';
    const onlyMismatch = req.query.only_mismatch === 'true';
    const limit = Math.min(Math.max(Number(req.query.limit) || 50, 1), 200);
    const offset = Math.max(Number(req.query.offset) || 0, 0);

    try {
      const data = await nspc.call('gold', { q, only_mismatch: onlyMismatch, limit, offset }, 30000);
      res.json(data);
    } catch (err) {
      res.status(500).json({ error: err instanceof Error ? err.message : 'Failed to query Gold dataset' });
    }
  });

  // Run nspc.selfcheck programmatically
  app.get('/api/selfcheck', async (_req, res) => {
    try {
      const data = await nspc.call('selfcheck', {}, 30000);
      res.json(data);
    } catch (err) {
      res.status(500).json({ error: err instanceof Error ? err.message : 'Self-check failed' });
    }
  });

  if (!IS_PROD) {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: { middlewareMode: true, hmr: false },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distDir = path.join(__dirname, 'dist');
    app.use(express.static(distDir));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(distDir, 'index.html'));
    });
  }

  const server = app.listen(PORT, '0.0.0.0', () => {
    console.log(`NSPC-Kit workbench listening on http://0.0.0.0:${PORT}`);
  });

  const cleanup = () => {
    nspc.shutdown();
    server.close(() => process.exit(0));
  };
  process.on('SIGTERM', cleanup);
  process.on('SIGINT', cleanup);
}

createServer().catch((err) => {
  console.error('Failed to start server:', err);
  process.exit(1);
});
