/**
 * Item photo helpers (post-v1): authenticated blob fetch hook and the
 * client-side downscale step that keeps uploads inside the JSON body cap.
 * Kept out of the component file so Fast Refresh stays happy.
 *
 * Item photos are shown via data: URLs, not blob: object URLs: headless
 * Chromium on this host cannot load blob: URLs at all (EncodingError /
 * Failed to fetch even for freshly created valid blobs), while data: URLs
 * decode fine. Photos are capped at 700 KB, so the ~950 KB strings are
 * cheap for a local app — and there is no revoke lifecycle to get wrong.
 * The cache is bounded by the number of photographed items;
 * invalidateItemPhoto() refreshes one entry after edits.
 */
import { useEffect, useState } from "react";
import { api } from "../../api/client";

export const PHOTO_MAX_BYTES = 700_000;
export const PHOTO_MAX_DIM = 1024;

const photoCache = new Map<number, string>();
const inflight = new Map<number, Promise<string | null>>();

function blobToDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const fr = new FileReader();
    fr.onload = () => resolve(String(fr.result));
    fr.onerror = () => reject(fr.error);
    fr.readAsDataURL(blob);
  });
}

/** Drop the cached image for an item (after upload/delete). */
export function invalidateItemPhoto(itemId: number): void {
  photoCache.delete(itemId);
  inflight.delete(itemId);
}

/** Data URL of the item's photo; null while loading or when absent. */
export function useItemPhotoUrl(itemId: number, enabled: boolean): string | null {
  const [url, setUrl] = useState<string | null>(
    enabled && itemId ? (photoCache.get(itemId) ?? null) : null,
  );
  useEffect(() => {
    if (!enabled || !itemId) {
      setUrl(null);
      return;
    }
    const cached = photoCache.get(itemId);
    if (cached) {
      setUrl(cached);
      return;
    }
    let cancelled = false;
    let pending = inflight.get(itemId);
    if (!pending) {
      pending = api
        .get<Blob>(`/items/${itemId}/photo`, { responseType: "blob" })
        .then((r) => blobToDataUrl(r.data))
        .then((dataUrl) => {
          photoCache.set(itemId, dataUrl);
          return dataUrl;
        })
        .catch(() => null)
        .finally(() => inflight.delete(itemId));
      inflight.set(itemId, pending);
    }
    void pending.then((u) => {
      if (!cancelled && u) setUrl(u);
    });
    return () => {
      cancelled = true;
    };
  }, [itemId, enabled]);
  return url;
}

/** Sentinel errors so the form can pick the right message. */
export class PhotoTooBigError extends Error {}
export class PhotoDecodeError extends Error {}

/**
 * Downscale + JPEG-compress a picked image and return its base64 body
 * (matching the backend ItemPhotoIn contract).
 */
export async function imageFileToPhoto(file: File): Promise<string> {
  let bmp: ImageBitmap;
  try {
    bmp = await createImageBitmap(file);
  } catch {
    throw new PhotoDecodeError();
  }
  try {
    const scale = Math.min(1, PHOTO_MAX_DIM / Math.max(bmp.width, bmp.height));
    const w = Math.max(1, Math.round(bmp.width * scale));
    const h = Math.max(1, Math.round(bmp.height * scale));
    const canvas = document.createElement("canvas");
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new PhotoDecodeError();
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, w, h);
    ctx.drawImage(bmp, 0, 0, w, h);
    const blob = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob(resolve, "image/jpeg", 0.85),
    );
    if (!blob) throw new PhotoDecodeError();
    if (blob.size > PHOTO_MAX_BYTES) throw new PhotoTooBigError();
    const bytes = new Uint8Array(await blob.arrayBuffer());
    let bin = "";
    for (const b of bytes) bin += String.fromCharCode(b);
    return btoa(bin);
  } finally {
    bmp.close();
  }
}
