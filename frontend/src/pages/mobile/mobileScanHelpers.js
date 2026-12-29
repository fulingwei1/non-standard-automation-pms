/**
 * Shared mobile workshop scan helpers:
 * - camera BarcodeDetector with safe degrade
 * - PDA/bluetooth scanner Enter submit
 * - image compress for exception photos
 */
import {
  getCameraScanUnavailableMessage,
  hasBarcodeDetector,
} from "./mobileScanStartHelpers";

export { getCameraScanUnavailableMessage, hasBarcodeDetector };

export const detectBarcodeFromFile = async (file, windowLike = window) => {
  if (!file) {
    return { ok: false, error: "未选择图片" };
  }
  const unavailable = getCameraScanUnavailableMessage(windowLike, windowLike.navigator);
  if (unavailable) {
    return { ok: false, error: unavailable, degraded: true };
  }
  try {
    const detector = new windowLike.BarcodeDetector({
      formats: ["qr_code", "code_128", "code_39", "ean_13", "ean_8"],
    });
    const bitmap = await createImageBitmap(file);
    const results = await detector.detect(bitmap);
    const rawValue = results?.[0]?.rawValue;
    if (!rawValue) {
      return { ok: false, error: "未识别到二维码/条码，请重试或手动输入" };
    }
    return { ok: true, rawValue: String(rawValue).trim() };
  } catch (_error) {
    return { ok: false, error: "扫码失败，请手动输入编码" };
  }
};

export const handleScannerKeyDown = (event, onSubmit) => {
  if (event?.key === "Enter") {
    event.preventDefault?.();
    onSubmit?.(event.target?.value ?? "");
    return true;
  }
  return false;
};

export const navigateFromScanResult = (navigate, result) => {
  if (!result) {
    return false;
  }
  if (result.navigate_to) {
    navigate(result.navigate_to);
    return true;
  }
  if (result.scan_type === "WO" && result.entity_id) {
    navigate(`/mobile/scan-start?workOrderId=${result.entity_id}`);
    return true;
  }
  if (result.scan_type === "WS" && result.entity_id) {
    const code = encodeURIComponent(result.code || "");
    navigate(
      `/mobile/exception-report?workstationId=${result.entity_id}&workstationCode=${code}`,
    );
    return true;
  }
  if (result.scan_type === "MAT" && result.entity_id) {
    navigate(`/mobile/shortage-report?materialId=${result.entity_id}`);
    return true;
  }
  return false;
};

/** Compress image file for upload; falls back to original on failure. */
export const compressImageFile = (
  file,
  { maxWidth = 1280, quality = 0.72 } = {},
) =>
  new Promise((resolve) => {
    if (!file || !file.type?.startsWith("image/")) {
      resolve(file);
      return;
    }
    const reader = new FileReader();
    reader.onerror = () => resolve(file);
    reader.onload = () => {
      const img = new Image();
      img.onerror = () => resolve(file);
      img.onload = () => {
        const scale = Math.min(1, maxWidth / (img.width || maxWidth));
        const width = Math.max(1, Math.round((img.width || maxWidth) * scale));
        const height = Math.max(1, Math.round((img.height || maxWidth) * scale));
        const canvas = document.createElement("canvas");
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext("2d");
        if (!ctx) {
          resolve(file);
          return;
        }
        ctx.drawImage(img, 0, 0, width, height);
        canvas.toBlob(
          (blob) => {
            if (!blob) {
              resolve(file);
              return;
            }
            const name = (file.name || "photo.jpg").replace(/\.\w+$/, ".jpg");
            resolve(new File([blob], name, { type: "image/jpeg" }));
          },
          "image/jpeg",
          quality,
        );
      };
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  });

export const readImagePreview = (file) =>
  new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = (event) => resolve(event.target?.result);
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });

export const unwrapApiData = (res) => res?.data?.data ?? res?.data ?? res;

export const extractErrorMessage = (error, fallback = "请求失败") => {
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string") {
    return detail;
  }
  if (Array.isArray(detail)) {
    return detail.map((item) => item?.msg || JSON.stringify(item)).join("; ");
  }
  return error?.message || fallback;
};
