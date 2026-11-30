import type { ClientUploadMetadata } from "@/lib/api-client";

const DATA_SAVER_MAX_DIM = 1600;
const DATA_SAVER_QUALITY = 0.82;
const DATA_SAVER_MIN_BYTES = 350 * 1024;

function readUint16(view: DataView, offset: number, littleEndian: boolean): number {
  return view.getUint16(offset, littleEndian);
}

function readUint32(view: DataView, offset: number, littleEndian: boolean): number {
  return view.getUint32(offset, littleEndian);
}

function readAscii(view: DataView, offset: number, length: number): string {
  let out = "";
  for (let i = 0; i < length; i += 1) {
    const code = view.getUint8(offset + i);
    if (code === 0) {
      break;
    }
    out += String.fromCharCode(code);
  }
  return out;
}

function parseExifDate(raw: string, offsetStr?: string): { iso: string; offsetMinutes: number } | null {
  const m = raw.trim().match(/^(\d{4}):(\d{2}):(\d{2}) (\d{2}):(\d{2}):(\d{2})$/);
  if (!m) {
    return null;
  }
  const [, y, mo, d, h, mi, s] = m;
  let offsetMinutes = 0;
  let suffix = "Z";
  if (offsetStr) {
    const om = offsetStr.trim().match(/^([+-])(\d{2}):(\d{2})$/);
    if (om) {
      const sign = om[1] === "+" ? 1 : -1;
      offsetMinutes = sign * (Number(om[2]) * 60 + Number(om[3]));
      suffix = `${om[1]}${om[2]}:${om[3]}`;
    }
  }
  const parsed = new Date(`${y}-${mo}-${d}T${h}:${mi}:${s}${suffix}`);
  if (Number.isNaN(parsed.getTime())) {
    return null;
  }
  return { iso: parsed.toISOString(), offsetMinutes };
}

function readRational(view: DataView, offset: number, littleEndian: boolean): number | null {
  const num = readUint32(view, offset, littleEndian);
  const den = readUint32(view, offset + 4, littleEndian);
  if (!den) {
    return null;
  }
  return num / den;
}

function readGpsDms(view: DataView, valueOffset: number, littleEndian: boolean, ref: string): number | null {
  const deg = readRational(view, valueOffset, littleEndian);
  const min = readRational(view, valueOffset + 8, littleEndian);
  const sec = readRational(view, valueOffset + 16, littleEndian);
  if (deg === null || min === null || sec === null) {
    return null;
  }
  let dec = deg + min / 60 + sec / 3600;
  if (ref === "S" || ref === "W") {
    dec = -Math.abs(dec);
  }
  if (dec < -180 || dec > 180) {
    return null;
  }
  return Math.round(dec * 1e7) / 1e7;
}

/**
 * Lightweight browser-side JPEG EXIF extractor so Data Saver canvas resizing
 * preserves capture timestamps and GPS coordinates.
 */
async function extractJpegExifHint(file: File): Promise<ClientUploadMetadata | null> {
  const nameLower = file.name.toLowerCase();
  if (!nameLower.endsWith(".jpg") && !nameLower.endsWith(".jpeg") && file.type !== "image/jpeg") {
    return null;
  }

  try {
    const slice = await file.slice(0, 524288).arrayBuffer();
    const view = new DataView(slice);
    if (view.byteLength < 12 || view.getUint16(0, false) !== 0xffd8) {
      return null;
    }

    let offset = 2;
    let tiffStart = -1;
    while (offset + 4 < view.byteLength) {
      const marker = view.getUint16(offset, false);
      offset += 2;
      if (marker === 0xffda || marker === 0xffd9) {
        break;
      }
      if (marker === 0xffe1) {
        if (offset + 8 < view.byteLength && readAscii(view, offset + 2, 4) === "Exif") {
          tiffStart = offset + 8;
          break;
        }
      }
      if ((marker & 0xff00) !== 0xff00) {
        break;
      }
      const segLen = view.getUint16(offset, false);
      if (segLen < 2) {
        break;
      }
      offset += segLen;
    }

    if (tiffStart < 0 || tiffStart + 8 >= view.byteLength) {
      return null;
    }

    const little = view.getUint16(tiffStart, false) === 0x4949;
    const ifd0Offset = tiffStart + readUint32(view, tiffStart + 4, little);
    if (ifd0Offset + 2 >= view.byteLength) {
      return null;
    }

    let exifIfdOffset: number | null = null;
    let gpsIfdOffset: number | null = null;
    let dateTimeFallback: string | undefined;

    const readIfdString = (entryOffset: number, count: number): string | undefined => {
      if (count <= 4) {
        return readAscii(view, entryOffset + 8, count);
      }
      const rel = readUint32(view, entryOffset + 8, little);
      const abs = tiffStart + rel;
      if (abs + count <= view.byteLength) {
        return readAscii(view, abs, count);
      }
      return undefined;
    };

    const entries0 = readUint16(view, ifd0Offset, little);
    for (let i = 0; i < entries0; i += 1) {
      const e = ifd0Offset + 2 + i * 12;
      if (e + 12 > view.byteLength) {
        break;
      }
      const tag = readUint16(view, e, little);
      const count = readUint32(view, e + 4, little);
      if (tag === 0x0132) {
        dateTimeFallback = readIfdString(e, count);
      } else if (tag === 0x8769) {
        exifIfdOffset = tiffStart + readUint32(view, e + 8, little);
      } else if (tag === 0x8825) {
        gpsIfdOffset = tiffStart + readUint32(view, e + 8, little);
      }
    }

    let dateTimeOrig: string | undefined;
    let offsetOrig: string | undefined;
    if (exifIfdOffset && exifIfdOffset + 2 < view.byteLength) {
      const n = readUint16(view, exifIfdOffset, little);
      for (let i = 0; i < n; i += 1) {
        const e = exifIfdOffset + 2 + i * 12;
        if (e + 12 > view.byteLength) {
          break;
        }
        const tag = readUint16(view, e, little);
        const count = readUint32(view, e + 4, little);
        if (tag === 0x9003) {
          dateTimeOrig = readIfdString(e, count);
        } else if (tag === 0x9011) {
          offsetOrig = readIfdString(e, count);
        }
      }
    }

    let lat: number | null = null;
    let lon: number | null = null;
    if (gpsIfdOffset && gpsIfdOffset + 2 < view.byteLength) {
      let latRef = "N";
      let lonRef = "E";
      let latValOff: number | null = null;
      let lonValOff: number | null = null;
      const n = readUint16(view, gpsIfdOffset, little);
      for (let i = 0; i < n; i += 1) {
        const e = gpsIfdOffset + 2 + i * 12;
        if (e + 12 > view.byteLength) {
          break;
        }
        const tag = readUint16(view, e, little);
        const count = readUint32(view, e + 4, little);
        if (tag === 1) {
          latRef = readIfdString(e, count) || "N";
        } else if (tag === 2) {
          latValOff = tiffStart + readUint32(view, e + 8, little);
        } else if (tag === 3) {
          lonRef = readIfdString(e, count) || "E";
        } else if (tag === 4) {
          lonValOff = tiffStart + readUint32(view, e + 8, little);
        }
      }
      if (latValOff && latValOff + 24 <= view.byteLength) {
        lat = readGpsDms(view, latValOff, little, latRef);
      }
      if (lonValOff && lonValOff + 24 <= view.byteLength) {
        lon = readGpsDms(view, lonValOff, little, lonRef);
      }
    }

    const parsedDate = parseExifDate(dateTimeOrig || dateTimeFallback || "", offsetOrig);
    if (!parsedDate && lat === null && lon === null) {
      return null;
    }
    return {
      filename: file.name,
      captured_at_utc: parsedDate?.iso ?? null,
      captured_tz_offset_minutes: parsedDate?.offsetMinutes ?? null,
      latitude: lat,
      longitude: lon,
    };
  } catch {
    return null;
  }
}

export async function preparePhotoForUpload(
  file: File,
  dataSaverEnabled: boolean,
): Promise<{ file: File; metadata: ClientUploadMetadata | null }> {
  if (!dataSaverEnabled) {
    return { file, metadata: null };
  }

  const lower = file.name.toLowerCase();
  const isVideo =
    file.type.startsWith("video/") ||
    lower.endsWith(".mp4") ||
    lower.endsWith(".mov") ||
    lower.endsWith(".m4v") ||
    lower.endsWith(".webm");
  const isHeic =
    lower.endsWith(".heic") ||
    lower.endsWith(".heif") ||
    file.type === "image/heic" ||
    file.type === "image/heif";
  if (isVideo || isHeic || file.size <= DATA_SAVER_MIN_BYTES) {
    return { file, metadata: null };
  }

  const exifHint = await extractJpegExifHint(file);

  try {
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, DATA_SAVER_MAX_DIM / Math.max(bitmap.width, bitmap.height));
    const targetW = Math.max(1, Math.round(bitmap.width * scale));
    const targetH = Math.max(1, Math.round(bitmap.height * scale));

    const canvas = document.createElement("canvas");
    canvas.width = targetW;
    canvas.height = targetH;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      bitmap.close();
      return { file, metadata: exifHint };
    }
    ctx.drawImage(bitmap, 0, 0, targetW, targetH);
    bitmap.close();

    const blob = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob(resolve, "image/webp", DATA_SAVER_QUALITY),
    );
    if (!blob || blob.size >= file.size) {
      return { file, metadata: exifHint };
    }

    const baseName = file.name.replace(/\.[^.]+$/, "");
    const compressedFile = new File([blob], `${baseName}.webp`, { type: "image/webp" });
    return {
      file: compressedFile,
      metadata: exifHint ? { ...exifHint, filename: compressedFile.name } : null,
    };
  } catch {
    return { file, metadata: exifHint };
  }
}
