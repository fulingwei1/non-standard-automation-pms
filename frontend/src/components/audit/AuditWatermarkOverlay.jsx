import { useEffect, useRef } from "react";

/**
 * Canvas 平铺半透明斜向水印，不影响点击交互。
 * text 建议含租户/访客/日期。
 */
export default function AuditWatermarkOverlay({
  text = "",
  opacity = 0.12,
  fontSize = 16,
  angle = -28,
  gapX = 280,
  gapY = 180,
  className = "",
}) {
  const canvasRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !text) return undefined;

    const paint = () => {
      const parent = canvas.parentElement;
      const width = parent?.clientWidth || window.innerWidth;
      const height = parent?.clientHeight || window.innerHeight;
      const dpr = window.devicePixelRatio || 1;
      canvas.width = Math.max(1, Math.floor(width * dpr));
      canvas.height = Math.max(1, Math.floor(height * dpr));
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;

      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);
      ctx.globalAlpha = opacity;
      ctx.fillStyle = "#334155";
      ctx.font = `${fontSize}px "Segoe UI", "PingFang SC", sans-serif`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";

      const rad = (angle * Math.PI) / 180;
      for (let y = -gapY; y < height + gapY; y += gapY) {
        for (let x = -gapX; x < width + gapX; x += gapX) {
          ctx.save();
          ctx.translate(x, y);
          ctx.rotate(rad);
          ctx.fillText(text, 0, 0);
          ctx.restore();
        }
      }
    };

    paint();
    window.addEventListener("resize", paint);
    return () => window.removeEventListener("resize", paint);
  }, [text, opacity, fontSize, angle, gapX, gapY]);

  if (!text) return null;

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      data-testid="audit-watermark-overlay"
      className={`pointer-events-none absolute inset-0 z-10 ${className}`}
    />
  );
}
