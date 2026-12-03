// The one place that saves a file from the browser: a temporary link with the download attribute, clicked once.
// Revoking the object URL is delayed so a slow browser has started the save first.

/** Save a blob as a file download (browser only). */
export function downloadBlob(blob: Blob, filename: string, revokeMs = 10000): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.style.display = 'none';
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), revokeMs);
}

/** Save text or bytes as a file download. */
export function downloadData(filename: string, data: BlobPart, type: string, revokeMs?: number): void {
  downloadBlob(new Blob([data], { type }), filename, revokeMs);
}
