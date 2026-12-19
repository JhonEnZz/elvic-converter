// Lightweight Web Worker for quick client-side ISO BMFF header peek (ftyp brands) before upload
self.onmessage = async (event: MessageEvent<{ file: File }>) => {
  const { file } = event.data;
  try {
    const headerSlice = await file.slice(0, 128).arrayBuffer();
    const bytes = new Uint8Array(headerSlice);
    let boxType = '';
    let majorBrand = '';
    if (bytes.length >= 12) {
      boxType = String.fromCharCode(bytes[4], bytes[5], bytes[6], bytes[7]);
      if (boxType === 'ftyp') {
        majorBrand = String.fromCharCode(bytes[8], bytes[9], bytes[10], bytes[11]).trim();
      }
    }
    self.postMessage({
      ok: true,
      name: file.name,
      size: file.size,
      firstBox: boxType || 'unknown',
      majorBrand: majorBrand || null,
    });
  } catch (err) {
    self.postMessage({ ok: false, error: String(err) });
  }
};
