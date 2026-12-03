import { describe, expect, it } from "vitest";
import { DEFAULT_PALETTE } from "./furniture";
import { paletteFrom } from "./palette";

describe("paletteFrom", () => {
  it("uses the defaults with no specs", () => {
    expect(paletteFrom(undefined)).toEqual(DEFAULT_PALETTE);
  });

  it("takes a dark brand colour as accent, a light one as fabric, and timber from finishes", () => {
    const p = paletteFrom({
      brand: { primary_colours: [
        { name: "Deep Plum", hex: "#5b2a4e", usage: "" },
        { name: "Warm Cream", hex: "#f3ead8", usage: "" },
      ] },
      finishes: { kitchen_cabinets: { description: "oak veneer", hex: "#b08a5e" }, floor: "tiles" },
    });
    expect(p.accent).toBe("#5b2a4e");
    expect(p.fabric).toBe("#f3ead8");
    expect(p.kitchen).toBe("#b08a5e");
  });
});
