import { describe, expect, it } from "vitest";
import { creep } from "./progress";

describe("creep", () => {
  it("starts at the real value", () => expect(creep(10, 0)).toBe(10));
  it("keeps moving but slows down", () => {
    const a = creep(10, 10) - 10, b = creep(10, 20) - creep(10, 10);
    expect(a).toBeGreaterThan(0);
    expect(b).toBeGreaterThan(0);
    expect(b).toBeLessThan(a);
  });
  it("never passes 15 points ahead or 95", () => {
    expect(creep(10, 10_000)).toBeLessThanOrEqual(25);
    expect(creep(90, 10_000)).toBeLessThanOrEqual(95);
    expect(creep(97, 50)).toBe(97);
  });
});
