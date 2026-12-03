import * as THREE from "three";
import type { Piece } from "./types";

/**
 * Simple furniture built from boxes and cylinders, like an architect's model.
 * Every piece is built around its own centre on the floor: width along x,
 * depth along z, back at -d/2 and front at +d/2. The caller turns it with `rot`.
 */

export interface Palette {
  fabric: string;   // sofa, bedding
  accent: string;   // cushions, throws, rug
  wood: string;     // tables, frames
  white: string;    // bathroom
  kitchen: string;  // kitchen joinery
}

export const DEFAULT_PALETTE: Palette = {
  fabric: "#d9d4cc",
  accent: "#8a6f8f",
  wood: "#a57c52",
  white: "#f4f2ee",
  kitchen: "#e6e1da",
};

type Mats = Record<keyof Palette | "dark" | "stone" | "glass" | "green" | "metal", THREE.Material>;

function materials(p: Palette): Mats {
  const std = (color: string, roughness = 0.8) => new THREE.MeshStandardMaterial({ color, roughness });
  return {
    fabric: std(p.fabric, 0.95),
    accent: std(p.accent, 0.9),
    wood: std(p.wood, 0.7),
    white: std(p.white, 0.5),
    kitchen: std(p.kitchen, 0.5),
    dark: std("#2b2b2e", 0.4),
    stone: std("#e6e1da", 0.35),
    metal: std("#9a9ca0", 0.3),
    green: std("#5f7f4f", 0.9),
    glass: new THREE.MeshStandardMaterial({ color: "#cfe6ee", transparent: true, opacity: 0.35, roughness: 0.1 }),
  };
}

function add(g: THREE.Group, geo: THREE.BufferGeometry, mat: THREE.Material, x: number, y: number, z: number) {
  const m = new THREE.Mesh(geo, mat);
  m.position.set(x, y, z);
  m.castShadow = true;
  m.receiveShadow = true;
  g.add(m);
  return m;
}

/** A box sitting with its bottom at y. */
const block = (g: THREE.Group, mat: THREE.Material, w: number, h: number, d: number, x: number, y: number, z: number) =>
  add(g, new THREE.BoxGeometry(w, h, d), mat, x, y + h / 2, z);

const legs = (g: THREE.Group, mat: THREE.Material, w: number, d: number, h: number, inset = 0.05, t = 0.04) => {
  for (const sx of [-1, 1])
    for (const sz of [-1, 1]) block(g, mat, t, h, t, sx * (w / 2 - inset), 0, sz * (d / 2 - inset));
};

function chair(g: THREE.Group, m: Mats, x: number, z: number, facing: number) {
  const c = new THREE.Group();
  block(c, m.wood, 0.44, 0.04, 0.44, 0, 0.44, 0);
  legs(c, m.wood, 0.44, 0.44, 0.44, 0.03, 0.03);
  block(c, m.wood, 0.44, 0.42, 0.04, 0, 0.48, 0.2); // backrest on the far side from the table
  c.position.set(x, 0, z);
  c.rotation.y = facing;
  g.add(c);
}

const BUILD: Record<string, (g: THREE.Group, w: number, d: number, m: Mats, p: Piece) => void> = {
  bed(g, w, d, m) {
    block(g, m.wood, w, 0.28, d, 0, 0, 0);
    block(g, m.white, w - 0.06, 0.22, d - 0.12, 0, 0.28, 0.04);
    block(g, m.wood, w, 0.95, 0.08, 0, 0, -d / 2 + 0.04);
    for (const s of [-1, 1]) block(g, m.white, w / 2 - 0.12, 0.12, 0.34, s * (w / 4), 0.5, -d / 2 + 0.3);
    block(g, m.fabric, w - 0.02, 0.05, d * 0.55, 0, 0.5, d * 0.2);
    block(g, m.accent, w + 0.02, 0.06, 0.45, 0, 0.5, d / 2 - 0.35);
  },
  side_table(g, w, d, m) {
    block(g, m.wood, w, 0.5, d, 0, 0, 0);
    add(g, new THREE.CylinderGeometry(0.05, 0.07, 0.22, 16), m.metal, 0, 0.61, 0);
    add(g, new THREE.CylinderGeometry(0.1, 0.14, 0.16, 20), m.white, 0, 0.78, 0);
  },
  sofa(g, w, d, m) {
    block(g, m.fabric, w, 0.42, d, 0, 0, 0);
    block(g, m.fabric, w, 0.4, 0.2, 0, 0.42, -d / 2 + 0.1);
    for (const s of [-1, 1]) block(g, m.fabric, 0.18, 0.22, d, s * (w / 2 - 0.09), 0.42, 0);
    const seats = w > 1.8 ? 3 : 2;
    const sw = (w - 0.36) / seats;
    for (let i = 0; i < seats; i++)
      block(g, m.fabric, sw - 0.03, 0.12, d - 0.25, -w / 2 + 0.18 + sw * (i + 0.5), 0.42, 0.1);
    for (const s of [-1, 1]) block(g, m.accent, 0.4, 0.36, 0.12, s * (w / 2 - 0.45), 0.54, -d / 2 + 0.28);
  },
  coffee_table(g, w, d, m) {
    block(g, m.accent, w + 1.2, 0.01, d + 1.0, 0, 0, 0); // rug
    block(g, m.wood, w, 0.05, d, 0, 0.36, 0);
    legs(g, m.wood, w, d, 0.36);
  },
  tv_unit(g, w, d, m) {
    block(g, m.wood, w, 0.45, d, 0, 0, 0);
    block(g, m.dark, w * 0.75, 0.6, 0.05, 0, 0.6, -d / 2 + 0.08);
    block(g, m.metal, 0.2, 0.15, 0.15, 0, 0.45, -d / 2 + 0.12);
  },
  dining_set(g, w, d, m, p) {
    const tw = w - 0.9;
    const td = d - 0.9;
    block(g, m.wood, tw, 0.04, td, 0, 0.72, 0);
    legs(g, m.wood, tw, td, 0.72, 0.08, 0.06);
    const seats = p.seats ?? 4;
    const perSide = seats === 6 ? 3 : 2;
    for (let i = 0; i < perSide; i++) {
      const x = -tw / 2 + (tw / perSide) * (i + 0.5);
      chair(g, m, x, -td / 2 - 0.12, Math.PI);
      chair(g, m, x, td / 2 + 0.12, 0);
    }
  },
  kitchen_run(g, w, d, m) {
    block(g, m.kitchen, w, 0.86, d - 0.02, 0, 0, 0.01);
    block(g, m.stone, w, 0.04, d + 0.02, 0, 0.86, 0);
    block(g, m.metal, 0.55, 0.02, 0.4, -w * 0.15, 0.9, 0.04);    // sink
    block(g, m.dark, 0.6, 0.02, 0.5, w * 0.2, 0.9, 0.02);         // cooktop
    if (w > 2.4) block(g, m.metal, 0.7, 1.8, d, w / 2 - 0.35, 0, 0); // fridge
  },
  shower(g, w, d, m) {
    block(g, m.white, w, 0.06, d, 0, 0, 0);
    block(g, m.glass, 0.02, 1.0, d, w / 2 - 0.01, 0.06, 0);
    block(g, m.glass, w, 1.0, 0.02, 0, 0.06, d / 2 - 0.01);
    add(g, new THREE.CylinderGeometry(0.1, 0.1, 0.02, 16), m.metal, 0, 0.98, -d / 2 + 0.15);
  },
  vanity(g, w, d, m) {
    block(g, m.wood, w, 0.8, d, 0, 0, 0);
    block(g, m.white, w * 0.6, 0.12, d * 0.7, 0, 0.8, 0.02);
  },
  toilet(g, w, d, m) {
    block(g, m.white, w * 0.9, 0.4, 0.18, 0, 0.35, -d / 2 + 0.09);
    const bowl = add(g, new THREE.CylinderGeometry(0.19, 0.16, 0.4, 20), m.white, 0, 0.2, 0.08);
    bowl.scale.z = 1.3;
  },
  washer(g, w, d, m) {
    block(g, m.white, w, 0.85, d, 0, 0, 0);
    const door = add(g, new THREE.CylinderGeometry(0.17, 0.17, 0.03, 24), m.dark, 0, 0.42, d / 2);
    door.rotation.x = Math.PI / 2;
  },
  desk(g, w, d, m) {
    block(g, m.wood, w, 0.04, d, 0, 0.72, 0);
    legs(g, m.wood, w, d, 0.72);
    block(g, m.dark, 0.5, 0.32, 0.03, 0, 0.8, -d / 2 + 0.12);
  },
  chair(g, _w, _d, m) {
    chair(g, m, 0, 0, 0); // faces the desk behind it
  },
  outdoor_set(g, w, d, m) {
    add(g, new THREE.CylinderGeometry(0.4, 0.4, 0.04, 24), m.metal, 0, 0.72, 0);
    add(g, new THREE.CylinderGeometry(0.04, 0.04, 0.72, 8), m.metal, 0, 0.36, 0);
    chair(g, m, -w / 2 + 0.25, 0, -Math.PI / 2);
    chair(g, m, w / 2 - 0.25, 0, Math.PI / 2);
    void d;
  },
  plant(g, w, _d, m) {
    add(g, new THREE.CylinderGeometry(w * 0.4, w * 0.3, 0.4, 16), m.white, 0, 0.2, 0);
    add(g, new THREE.SphereGeometry(w * 0.55, 16, 12), m.green, 0, 0.75, 0);
  },
};

/** Build every piece into one group, in model coordinates. */
export function buildFurniture(pieces: Piece[], palette: Palette, floorY: number): THREE.Group {
  const m = materials(palette);
  const all = new THREE.Group();
  for (const p of pieces) {
    const build = BUILD[p.type];
    if (!build) continue;
    const g = new THREE.Group();
    build(g, p.w, p.d, m, p);
    g.position.set(p.x, floorY, p.z);
    g.rotation.y = p.rot;
    all.add(g);
  }
  return all;
}
