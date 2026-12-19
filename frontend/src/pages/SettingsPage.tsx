import React, { useEffect, useState } from 'react';
import { Check, Save } from 'lucide-react';
import { apiClient } from '../api/client';
import type { AppSettings } from '../types/api';

interface SettingsPageProps {
  onSaved: () => void;
}

export const SettingsPage: React.FC<SettingsPageProps> = ({ onSaved }) => {
  const [form, setForm] = useState<AppSettings | null>(null);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiClient
      .getSettings()
      .then(setForm)
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form) return;
    setSaving(true);
    setSavedMsg(null);
    setError(null);
    try {
      const updated = await apiClient.saveSettings(form);
      setForm(updated);
      setSavedMsg('PENGATURAN DISIMPAN.');
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  if (!form) {
    return <p className="text-sm font-bold">Memuat pengaturan...</p>;
  }

  return (
    <div className="space-y-6 w-full max-w-5xl">
      <div className="border-b-[5px] border-black pb-4">
        <h2 className="text-3xl font-black uppercase">SETTINGS</h2>
        <p className="text-sm font-bold text-neutral-700 mt-1">
          Konfigurasi path binary lokal, batas ukuran file, chunk upload, dan direktori penyimpanan.
        </p>
      </div>

      <form onSubmit={handleSave} className="brutal-panel p-6 space-y-4 text-xs">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <Field
            label="Max Upload Size (MB)"
            type="number"
            value={String(form.max_upload_size_mb)}
            onChange={(val) => setForm({ ...form, max_upload_size_mb: Number(val) || 8192 })}
          />
          <Field
            label="Chunk Size (MB)"
            type="number"
            value={String(form.chunk_size_mb)}
            onChange={(val) => setForm({ ...form, chunk_size_mb: Number(val) || 8 })}
          />
          <Field
            label="GOP Sample Frames"
            type="number"
            value={String(form.gop_sample_frames)}
            onChange={(val) => setForm({ ...form, gop_sample_frames: Number(val) || 600 })}
          />
        </div>

        <Field
          label="Custom FFmpeg Path (opsional, kosongkan untuk auto-detect tools/)"
          value={form.ffmpeg_path || ''}
          onChange={(val) => setForm({ ...form, ffmpeg_path: val || null })}
        />
        <Field
          label="Custom FFprobe Path (opsional)"
          value={form.ffprobe_path || ''}
          onChange={(val) => setForm({ ...form, ffprobe_path: val || null })}
        />
        <Field
          label="Custom dovi_tool Path (opsional)"
          value={form.dovi_tool_path || ''}
          onChange={(val) => setForm({ ...form, dovi_tool_path: val || null })}
        />
        <Field
          label="Custom hdr10plus_tool Path (opsional)"
          value={form.hdr10plus_tool_path || ''}
          onChange={(val) => setForm({ ...form, hdr10plus_tool_path: val || null })}
        />
        <Field
          label="Output Directory"
          value={form.output_dir}
          onChange={(val) => setForm({ ...form, output_dir: val })}
        />
        <Field
          label="Temp Directory"
          value={form.temp_dir}
          onChange={(val) => setForm({ ...form, temp_dir: val })}
        />

        <label className="flex items-center gap-2 font-bold pt-1">
          <input
            type="checkbox"
            checked={form.auto_cleanup_temp}
            onChange={(e) => setForm({ ...form, auto_cleanup_temp: e.target.checked })}
            className="w-4 h-4 border-2 border-black accent-black"
          />
          <span>Otomatis bersihkan file temporary setelah chunked upload / analisis selesai</span>
        </label>

        {error && <p className="text-[#ff0000] font-black">{error}</p>}
        {savedMsg && (
          <p className="bg-[#00ff66] border-[3px] border-black p-2 font-black inline-flex items-center gap-1">
            <Check className="w-4 h-4" /> {savedMsg}
          </p>
        )}

        <div>
          <button
            type="submit"
            disabled={saving}
            className="brutal-button text-xs inline-flex items-center gap-1.5"
          >
            <Save className="w-4 h-4" />
            {saving ? 'Menyimpan...' : 'Simpan Pengaturan'}
          </button>
        </div>
      </form>
    </div>
  );
};

const Field: React.FC<{
  label: string;
  value: string;
  onChange: (val: string) => void;
  type?: string;
}> = ({ label, value, onChange, type = 'text' }) => (
  <div>
    <label className="block font-black uppercase mb-1">{label}</label>
    <input
      type={type}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="brutal-input w-full font-mono"
    />
  </div>
);
