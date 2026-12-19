import React, { useEffect, useRef, useState } from 'react';
import { Download, KeyRound, Loader2, Lock, LogOut, UploadCloud, Zap } from 'lucide-react';

type Phase = 'idle' | 'uploading' | 'processing' | 'done' | 'error';

const SESSION_KEY = 'elvic_session_token';

async function j<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      msg = (await res.json()).detail || msg;
    } catch {
      /* ignore */
    }
    throw new Error(msg);
  }
  return res.json();
}

export const QuickConvertPage: React.FC = () => {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [sessionToken, setSessionToken] = useState<string>(() => sessionStorage.getItem(SESSION_KEY) || '');
  const [tokenInput, setTokenInput] = useState('');
  const [authError, setAuthError] = useState('');
  const [authBusy, setAuthBusy] = useState(false);

  const [file, setFile] = useState<File | null>(null);
  const [silentTail, setSilentTail] = useState(true);
  const [phase, setPhase] = useState<Phase>('idle');
  const [progress, setProgress] = useState(0);
  const [stage, setStage] = useState('');
  const [jobId, setJobId] = useState<string | null>(null);
  const [resultName, setResultName] = useState('');
  const [error, setError] = useState('');
  const [dragging, setDragging] = useState(false);

  const handleAuth = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!tokenInput.trim()) return;
    setAuthError('');
    setAuthBusy(true);
    try {
      const res = await j<{ ok: boolean; session_token: string }>(
        await fetch('/api/convert/auth', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ token: tokenInput.trim() }),
        })
      );
      sessionStorage.setItem(SESSION_KEY, res.session_token);
      setSessionToken(res.session_token);
      setTokenInput('');
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : 'Token salah.');
    } finally {
      setAuthBusy(false);
    }
  };

  const handleLogout = () => {
    sessionStorage.removeItem(SESSION_KEY);
    setSessionToken('');
    setFile(null);
    setPhase('idle');
    setJobId(null);
  };

  useEffect(() => {
    if (phase !== 'processing' || !jobId || !sessionToken) return;
    const t = setInterval(async () => {
      try {
        const s = await j<any>(
          await fetch(`/api/convert/status/${jobId}`, {
            headers: { 'X-Elvic-Token': sessionToken },
          })
        );
        setProgress(Math.round(s.progress));
        setStage(s.stage + (s.speed ? ` • ${s.speed}` : ''));
        if (s.status === 'completed') {
          setResultName(s.result?.output_file_name || 'video.mp4');
          setPhase('done');
        } else if (s.status === 'failed' || s.status === 'cancelled') {
          setError(s.error || 'Proses gagal.');
          setPhase('error');
        }
      } catch (e) {
        setError(String(e));
        setPhase('error');
      }
    }, 1000);
    return () => clearInterval(t);
  }, [phase, jobId, sessionToken]);

  const start = async () => {
    if (!file || !sessionToken) return;
    setError('');
    setPhase('uploading');
    setProgress(0);
    try {
      const init = await j<{ upload_id: string; chunk_size_bytes: number }>(
        await fetch('/api/convert/init', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-Elvic-Token': sessionToken,
          },
          body: JSON.stringify({ file_name: file.name, file_size: file.size }),
        })
      );
      const total = Math.max(1, Math.ceil(file.size / init.chunk_size_bytes));
      for (let i = 0; i < total; i++) {
        const fd = new FormData();
        fd.append('upload_id', init.upload_id);
        fd.append('index', String(i));
        fd.append('file', file.slice(i * init.chunk_size_bytes, (i + 1) * init.chunk_size_bytes), 'c');
        await j(
          await fetch('/api/convert/chunk', {
            method: 'POST',
            headers: { 'X-Elvic-Token': sessionToken },
            body: fd,
          })
        );
        setProgress(Math.round(((i + 1) / total) * 100));
        setStage(`Upload ${i + 1}/${total}`);
      }
      const job = await j<any>(
        await fetch('/api/convert/start', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-Elvic-Token': sessionToken,
          },
          body: JSON.stringify({
            upload_id: init.upload_id,
            total_chunks: total,
            quality: 'universal',
            silent_tail: silentTail,
          }),
        })
      );
      setJobId(job.id);
      setProgress(0);
      setPhase('processing');
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      if (msg.includes('401') || msg.toLowerCase().includes('token')) {
        handleLogout();
      }
      setError(msg);
      setPhase('error');
    }
  };

  const reset = () => {
    setFile(null);
    setPhase('idle');
    setJobId(null);
    setProgress(0);
    setError('');
  };

  const busy = phase === 'uploading' || phase === 'processing';

  if (!sessionToken) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center p-6">
        <div className="w-full max-w-md space-y-6">
          <div className="text-center">
            <h1 className="text-3xl font-black uppercase tracking-tight">
              ELVIC TRANSCODE VIDEO CONVERTER
            </h1>
            <p className="text-xs font-bold uppercase mt-1">
              TIKTOK &amp; INSTAGRAM REELS VIDEO CONVERTER
            </p>
          </div>

          <form onSubmit={handleAuth} className="brutal-card bg-[#ffff00] space-y-4">
            <div className="flex items-center gap-2 text-base font-black uppercase">
              <Lock className="w-5 h-5" />
              <span>SUBMIT YOUR TOKEN</span>
            </div>
            <p className="text-xs font-bold">
              Masukkan token akses untuk menggunakan converter.
            </p>
            <input
              type="password"
              value={tokenInput}
              onChange={(e) => setTokenInput(e.target.value)}
              placeholder="Masukkan token..."
              className="brutal-input w-full font-mono text-sm"
              autoFocus
            />
            {authError && (
              <div className="bg-[#ff0000] text-white border-[3px] border-black p-2.5 text-xs font-black">
                {authError}
              </div>
            )}
            <button
              type="submit"
              disabled={authBusy || !tokenInput.trim()}
              className="brutal-button w-full flex items-center justify-center gap-2 text-xs"
            >
              <KeyRound className="w-4 h-4" />
              {authBusy ? 'MEMVERIFIKASI...' : 'SUBMIT TOKEN'}
            </button>
          </form>

          <FooterOwner />
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex flex-col items-center justify-center p-6">
      <div className="w-full max-w-2xl space-y-6">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h1 className="text-3xl sm:text-4xl font-black uppercase tracking-tight">
              ELVIC TRANSCODE VIDEO CONVERTER
            </h1>
            <p className="text-xs font-bold mt-1 uppercase">
              UPLOAD 1 VIDEO → TRANSCODE OTOMATIS (SMOOTH, CERAH, DETAIL) → DOWNLOAD
            </p>
          </div>
          <button
            onClick={handleLogout}
            title="Kunci / Keluar"
            className="brutal-btn-alt text-xs flex items-center gap-1.5 shrink-0"
          >
            <LogOut className="w-3.5 h-3.5" />
            LOCK
          </button>
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            if (!busy && e.dataTransfer.files[0]) setFile(e.dataTransfer.files[0]);
          }}
          onClick={() => !busy && inputRef.current?.click()}
          className={`border-[5px] border-black shadow-[10px_10px_0_#000] p-10 text-center cursor-pointer ${
            dragging ? 'bg-[#00ffff]' : 'bg-[#ffff00]'
          }`}
        >
          <input
            ref={inputRef}
            type="file"
            accept=".mp4,.mov,.m4v,.mkv,.webm"
            className="hidden"
            onChange={(e) => {
              if (e.target.files?.[0]) setFile(e.target.files[0]);
              e.target.value = '';
            }}
          />
          <UploadCloud className="w-12 h-12 mx-auto mb-3" />
          <p className="text-lg font-black uppercase break-all">{file ? file.name : 'DROP / PILIH VIDEO'}</p>
          {file && (
            <p className="text-xs font-mono font-bold mt-1">{(file.size / 1048576).toFixed(1)} MB</p>
          )}
        </div>

        <div className="brutal-panel p-5 space-y-4 text-xs">
          <div className="bg-[#00ff66] border-[3px] border-black p-3 font-bold">
            Mode otomatis: mempertahankan resolusi asli (hingga 4K), frame rate halus (hingga 60fps),
            warna lebih cerah &amp; detail tajam untuk TikTok &amp; Instagram.
          </div>

          <label className="flex items-center gap-2 font-black uppercase">
            <input
              type="checkbox"
              checked={silentTail}
              disabled={busy}
              onChange={(e) => setSilentTail(e.target.checked)}
              className="w-4 h-4 accent-black"
            />
            Silent-Tail (ekor audio senyap 0.35s)
          </label>

          {phase === 'done' ? (
            <div className="flex flex-wrap gap-3">
              <a
                href={`/api/convert/download/${jobId}?token=${encodeURIComponent(sessionToken)}`}
                className="brutal-button flex items-center gap-2"
              >
                <Download className="w-4 h-4" /> DOWNLOAD {resultName}
              </a>
              <button onClick={reset} className="brutal-btn-alt">
                VIDEO BARU
              </button>
            </div>
          ) : (
            <button
              onClick={start}
              disabled={!file || busy}
              className="brutal-button w-full flex items-center justify-center gap-2 text-sm"
            >
              {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Zap className="w-4 h-4" />}
              {busy ? 'MEMPROSES...' : 'CONVERT SEKARANG'}
            </button>
          )}

          {busy && (
            <div>
              <div className="flex justify-between font-black uppercase mb-1">
                <span>
                  {phase === 'uploading' ? 'UPLOAD' : 'ENCODING'} — {stage}
                </span>
                <span className="font-mono">{progress}%</span>
              </div>
              <div className="h-5 bg-white border-[3px] border-black">
                <div className="h-full bg-[#ff0000] transition-all" style={{ width: `${progress}%` }} />
              </div>
            </div>
          )}

          {phase === 'error' && (
            <div className="bg-[#ff0000] text-white border-[3px] border-black p-3 font-black">
              {error}{' '}
              <button onClick={reset} className="underline ml-2">
                ULANGI
              </button>
            </div>
          )}
        </div>

        <FooterOwner />
      </div>
    </div>
  );
};

const FooterOwner: React.FC = () => (
  <div className="brutal-panel bg-white p-3 flex flex-wrap items-center justify-between gap-2 text-xs font-black uppercase">
    <span>ELVIC TRANSCODE VIDEO CONVERTER</span>
    <a
      href="https://instagram.com/jhon_enzz"
      target="_blank"
      rel="noreferrer"
      className="bg-[#00ffff] border-[2px] border-black px-2.5 py-1 hover:bg-[#ffff00]"
    >
      OWNER &amp; BUSINESS: @jhon_enzz
    </a>
  </div>
);
