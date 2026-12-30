import { useEffect, useRef } from "react";

/**
 * Canvas 平铺半透明斜向水印，不影响点击交互。
 * 飞书风格：极淡可见、阅读零干扰。
 */
export default function AuditWatermarkOverlay({
  text = "",
  opacity,
  fontSize = 14,
  angle = -28,
  gapX = 300,
  gapY = 200,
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

      let ctx;
      try {
        ctx = canvas.getContext("2d");
      } catch {
        return;
      }
      if (!ctx) return;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);

      const isDark = document.documentElement.classList.contains("dark");
      const resolvedOpacity =
        typeof opacity === "number" ? opacity : isDark ? 0.045 : 0.04;
      ctx.globalAlpha = resolvedOpacity;
      ctx.fillStyle = isDark ? "#8F959E" : "#C9CDD4";
      ctx.font = `${fontSize}px "PingFang SC", "Hiragino Sans GB", "Segoe UI", sans-serif`;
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
    const mo = new MutationObserver(paint);
    mo.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["class", "data-theme"],
    });
    return () => {
      window.removeEventListener("resize", paint);
      mo.disconnect();
    };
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
