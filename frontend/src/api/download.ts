/**
 * Blob download helper behind ExportButton (T-608). Reads the filename
 * from Content-Disposition when the backend sends one.
 */
import { api } from "./client";

function filenameFromDisposition(header: string | undefined, fallback: string): string {
  if (!header) return fallback;
  const utf8 = /filename\*=UTF-8''([^;]+)/i.exec(header);
  if (utf8?.[1]) {
    try {
      return decodeURIComponent(utf8[1]);
    } catch {
      /* fall through */
    }
  }
  const plain = /filename="?([^";]+)"?/i.exec(header);
  return plain?.[1] ?? fallback;
}

export async function downloadFile(
  path: string,
  params: Record<string, unknown> | undefined,
  fallbackName: string,
): Promise<string> {
  const res = await api.get<Blob>(path, {
    params,
    responseType: "blob",
    timeout: 120_000, // big exports are slow; do not inherit the 15 s default
  });
  const name = filenameFromDisposition(res.headers["content-disposition"], fallbackName);
  const url = URL.createObjectURL(res.data);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
  return name;
}
