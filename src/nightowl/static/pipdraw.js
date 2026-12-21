// Draws one frame of the floating picture-in-picture window onto a canvas: the camera picture (with the zoom saved on Live) and a few lines of text on top.
export const W = 640, H = 360;

// The part of the picture to show: 1/zoom of its width and height, centered on the saved point, never outside the picture.
export function cropRect(iw, ih, v) {
  const sw = iw / v.z, sh = ih / v.z;
  return [(iw - sw) * v.x, (ih - sh) * v.y, sw, sh];
}

// info: { nums: ["118 bpm", "98 %"], right: ["Asleep"], bottom: "movement 3:35 PM", alert: "", cry: false (red frame), stale: false }
export function paint(ctx, img, v, info) {
  ctx.fillStyle = "#000"; ctx.fillRect(0, 0, W, H);
  if (img) { const [sx, sy, sw, sh] = cropRect(img.naturalWidth || img.width, img.naturalHeight || img.height, v); ctx.drawImage(img, sx, sy, sw, sh, 0, 0, W, H); }
  const bar = (y, h, from, to) => { const g = ctx.createLinearGradient(0, y, 0, y + h); g.addColorStop(0, from); g.addColorStop(1, to); ctx.fillStyle = g; ctx.fillRect(0, y, W, h); };
  bar(0, 96, "rgba(0,0,0,.75)", "rgba(0,0,0,0)"); bar(H - 56, 56, "rgba(0,0,0,0)", "rgba(0,0,0,.75)");
  ctx.fillStyle = "#fff"; ctx.globalAlpha = info.stale ? .5 : 1; ctx.textBaseline = "top";
  ctx.font = "bold 44px sans-serif"; ctx.textAlign = "left"; ctx.fillText(info.nums.join("  "), 16, 12, 400);
  ctx.font = "20px sans-serif"; ctx.textAlign = "right"; info.right.forEach((t, i) => ctx.fillText(t, W - 16, 14 + i * 26, 240));
  ctx.globalAlpha = 1;
  if (info.alert) { ctx.fillStyle = "rgba(255,90,74,.9)"; ctx.fillRect(16, 70, W - 32, 34); ctx.fillStyle = "#fff"; ctx.font = "bold 20px sans-serif"; ctx.textAlign = "center"; ctx.fillText(info.alert, W / 2, 76, W - 48); }
  ctx.fillStyle = "#fff"; ctx.font = "20px sans-serif"; ctx.textAlign = "left"; ctx.textBaseline = "bottom"; ctx.fillText(info.bottom, 16, H - 10, W - 32);
  if (info.cry) { ctx.strokeStyle = "#ff3b30"; ctx.lineWidth = 10; ctx.strokeRect(5, 5, W - 10, H - 10); }   // crying heard in the last two minutes
}
