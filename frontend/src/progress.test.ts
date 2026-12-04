import { describe, expect, it } from "vitest";
import { capFor, creep, overall, SPLIT } from "./progress";

describe("overall", () => {
  it("puts the 3D step in the first section and renders after it", () => {
    expect(overall("prepare", 0)).toBe(0);
    expect(overall("prepare", 100)).toBe(SPLIT);
    expect(overall("render", 0)).toBe(SPLIT);
    expect(overall("render", 100)).toBe(100);
  });
  it("never goes backwards moving from the 3D step to the renders", () => {
    expect(overall("render", 3)).toBeGreaterThan(overall("prepare", 95));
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
  it("never passes 10 points ahead or its cap", () => {
    expect(creep(10, 10_000)).toBeLessThanOrEqual(20);
    expect(creep(35, 10_000, capFor("prepare"))).toBeLessThan(SPLIT);
    expect(creep(97, 50)).toBe(97);
  });
});
