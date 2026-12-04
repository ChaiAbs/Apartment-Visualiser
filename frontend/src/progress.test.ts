import { describe, expect, it } from "vitest";
import { capFor, creep, overall, phaseOf } from "./progress";

describe("overall", () => {
  it("fills the 3D model section (plan, then brand & photos), then renders", () => {
    expect(overall("prepare", 0, false)).toBe(0);
    expect(overall("prepare", 20, true)).toBe(15);
    expect(overall("prepare", 100, true)).toBe(40);
    expect(overall("render", 0, true)).toBe(40);
    expect(overall("render", 100, true)).toBe(100);
  });
  it("never goes backwards between sections", () => {
    expect(overall("prepare", 20, true)).toBeGreaterThanOrEqual(overall("prepare", 19, false));
    expect(overall("render", 3, true)).toBeGreaterThan(overall("prepare", 95, true));
  });
  it("names the phase from what's actually done", () => {
    expect(phaseOf("prepare", false)).toBe("plan");
    expect(phaseOf("prepare", true)).toBe("style");
    expect(phaseOf("render", true)).toBe("renders");
  });
});

describe("creep", () => {
  it("starts at the real value", () => expect(creep(10, 0)).toBe(10));
  it("keeps moving but slows down", () => {
    const a = creep(10, 10) - 10, b = creep(10, 20) - creep(10, 10);
    expect(a).toBeGreaterThan(0);
    expect(b).toBeGreaterThan(0);
    expect(b).toBeLessThan(a);
  });
  it("never passes 10 points ahead or into the next section", () => {
    expect(creep(10, 10_000)).toBeLessThanOrEqual(20);
    expect(creep(10, 10_000, capFor("plan"))).toBeLessThan(15);
    expect(creep(35, 10_000, capFor("style"))).toBeLessThan(40);
    expect(creep(97, 50)).toBe(97);
  });
});
