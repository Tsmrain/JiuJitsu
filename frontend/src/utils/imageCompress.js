/**
 * Compresses and resizes an image File client-side into a compact Data URL.
 * Ensures large smartphone gallery photos (e.g. 5-15 MB) upload reliably without hitting size limits.
 */
export async function compressImageToDataUrl(
  file,
  {
    maxDimension = 640,
    quality = 0.82,
    maxInputBytes = 25 * 1024 * 1024,
    preserveTransparency = false,
  } = {}
) {
  if (!file) {
    throw new Error('No se seleccionó ningún archivo.');
  }
  if (file.size > maxInputBytes) {
    throw new Error('La imagen supera el máximo permitido de 25 MB.');
  }

  const objectUrl = URL.createObjectURL(file);
  try {
    const img = await new Promise((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = () => reject(new Error('No se pudo leer la imagen seleccionada.'));
      el.src = objectUrl;
    });

    const srcWidth = img.naturalWidth || img.width || 1;
    const srcHeight = img.naturalHeight || img.height || 1;
    const scale = Math.min(1, maxDimension / Math.max(srcWidth, srcHeight));
    const targetWidth = Math.max(1, Math.round(srcWidth * scale));
    const targetHeight = Math.max(1, Math.round(srcHeight * scale));

    const canvas = document.createElement('canvas');
    canvas.width = targetWidth;
    canvas.height = targetHeight;
    const ctx = canvas.getContext('2d');
    if (!ctx) {
      throw new Error('El navegador no soporta procesamiento de imágenes.');
    }
    ctx.drawImage(img, 0, 0, targetWidth, targetHeight);

    const preferAlpha = preserveTransparency && (file.type === 'image/png' || file.type === 'image/webp');
    if (preferAlpha) {
      const pngOrWebp = canvas.toDataURL('image/webp', quality);
      if (pngOrWebp.startsWith('data:image/webp') && pngOrWebp.length < 450 * 1024) {
        return pngOrWebp;
      }
      const png = canvas.toDataURL('image/png');
      if (png.length < 450 * 1024) {
        return png;
      }
    }

    let q = quality;
    let dataUrl = canvas.toDataURL('image/jpeg', q);
    while (dataUrl.length > 750 * 1024 && q > 0.5) {
      q -= 0.1;
      dataUrl = canvas.toDataURL('image/jpeg', q);
    }
    return dataUrl;
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
}
