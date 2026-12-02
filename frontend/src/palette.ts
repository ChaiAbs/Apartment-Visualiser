import { DEFAULT_PALETTE, type Palette } from "./furniture";
import type { Specs } from "./types";

const lum = (hex: string) => {
  const n = parseInt(hex.replace("#", "").slice(0, 6), 16);
  if (Number.isNaN(n)) return 0.5;
  const [r, g, b] = [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
};

const isHex = (h?: string): h is string => !!h && /^#[0-9a-f]{6}$/i.test(h);

/**
 * Furniture colours from the brand guide and the finishes read from the photos:
 * a darker brand colour for cushions and throws, a light one for fabric, and
 * timber from any joinery / timber finish.
 */
export function paletteFrom(specs?: Specs): Palette {
  const brand = (specs?.brand?.primary_colours ?? []).map((c) => c.hex).filter(isHex);
  const accent = brand.find((h) => lum(h) < 0.55 && lum(h) > 0.08);
  const fabric = brand.find((h) => lum(h) > 0.75);
  let wood: string | undefined;
  for (const [key, f] of Object.entries(specs?.finishes ?? {})) {
    if (typeof f === "object" && isHex(f.hex) && /joinery|timber|wood|cabinet|oak/i.test(key + " " + (f.description ?? ""))) {
      wood = f.hex;
      break;
    }
  }
  return {
    ...DEFAULT_PALETTE,
    ...(accent && { accent }),
    ...(fabric && { fabric }),
    ...(wood && { wood }),
  };
}
