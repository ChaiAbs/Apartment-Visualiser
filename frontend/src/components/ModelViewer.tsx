import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { buildFurniture, DEFAULT_PALETTE, type Palette } from "../furniture";
import type { Model3D } from "../types";
import { Switch } from "./Switch";

interface Props {
  model: Model3D;
  floorColour?: string;
  wallColour?: string;
  palette?: Palette;
}

function label(text: string): THREE.Sprite {
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 64;
  const ctx = canvas.getContext("2d")!;
  ctx.font = "600 30px Inter, Arial, sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillStyle = "rgba(20,20,20,0.75)";
  const w = Math.min(250, ctx.measureText(text).width + 24);
  ctx.beginPath();
  ctx.roundRect((256 - w) / 2, 8, w, 48, 12);
  ctx.fill();
  ctx.fillStyle = "#fff";
  ctx.fillText(text, 128, 33);
  const sprite = new THREE.Sprite(
    new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(canvas), depthTest: false }),
  );
  sprite.scale.set(1.6, 0.4, 1);
  return sprite;
}

/** Draws the apartment from the walls read out of the PDF. Exact geometry, no AI. */
export function ModelViewer({
  model, floorColour = "#c8a27a", wallColour = "#f2efe9", palette = DEFAULT_PALETTE,
}: Props) {
  const host = useRef<HTMLDivElement>(null);
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
  // where the user left the camera, kept across rebuilds (e.g. the furniture switch)
  const viewRef = useRef<{ position: THREE.Vector3; target: THREE.Vector3; model: Model3D } | null>(null);
  const [furnished, setFurnished] = useState(true);
  const hasFurniture = (model.furniture?.length ?? 0) > 0;
  const wallHeight = 1.1;   // low walls, so you can see into every room

  useEffect(() => {
    const el = host.current!;
    const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.shadowMap.enabled = true;
    el.appendChild(renderer.domElement);
    rendererRef.current = renderer;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color("#1c1c1e");
    const [W, D] = model.size;
    const centre = new THREE.Vector3(W / 2, 0, D / 2);

    const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 200);
    camera.position.set(centre.x + W * 0.9, Math.max(W, D) * 1.1, centre.z + D * 1.1);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.target.copy(centre);
    const saved = viewRef.current;
    if (saved && saved.model === model) {
      camera.position.copy(saved.position);
      controls.target.copy(saved.target);
    }
    controls.maxPolarAngle = Math.PI / 2.1;
    controls.enableDamping = true;

    scene.add(new THREE.HemisphereLight("#ffffff", "#8a7a66", 2.2));
    const sun = new THREE.DirectionalLight("#fff6e8", 1.6);
    sun.position.set(centre.x - W * 0.4, 25, centre.z - D * 0.3);
    sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048);
    sun.shadow.bias = -0.0005;
    sun.shadow.normalBias = 0.03;
    Object.assign(sun.shadow.camera, { left: -20, right: 20, top: 20, bottom: -20 });
    sun.target.position.copy(centre);
    scene.add(sun, sun.target);

    const ground = new THREE.Mesh(
      new THREE.PlaneGeometry(W * 3, D * 3),
      new THREE.MeshStandardMaterial({ color: "#2a2a2d" }),
    );
    ground.rotation.x = -Math.PI / 2;
    ground.position.set(centre.x, -0.01, centre.z);
    ground.receiveShadow = true;
    scene.add(ground);

    const floorMat = new THREE.MeshStandardMaterial({ color: floorColour, roughness: 0.8 });
    const wallMat = new THREE.MeshStandardMaterial({ color: wallColour, roughness: 0.9 });
    const box = (x: number, z: number, w: number, d: number, h: number, mat: THREE.Material, casts: boolean) => {
      const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
      m.position.set(x + w / 2, h / 2, z + d / 2);
      m.castShadow = casts;
      m.receiveShadow = true;
      scene.add(m);
    };
    model.floor.forEach(([x, z, w, d]) => box(x, z, w, d, 0.04, floorMat, false));
    // terraces and balconies: wherever the plan draws outdoor paving
    const stoneMat = new THREE.MeshStandardMaterial({ color: "#d6d0c6", roughness: 0.95 });
    model.paving?.forEach(([x, z, w, d]) => box(x, z, w, d, 0.04, stoneMat, false));
    model.walls.forEach(([x, z, w, d]) => box(x, z, w, d, wallHeight, wallMat, true));
    if (furnished && model.furniture?.length) scene.add(buildFurniture(model.furniture, palette, 0.04));
    model.rooms.forEach((r) => {
      const s = label(r.name.toUpperCase());
      s.position.set(r.x, furnished ? 1.35 : 0.6, r.z);
      scene.add(s);
    });

    const resize = () => {
      const { clientWidth: w, clientHeight: h } = el;
      renderer.setSize(w, h);
      camera.aspect = w / Math.max(h, 1);
      camera.updateProjectionMatrix();
    };
    const ro = new ResizeObserver(resize);
    ro.observe(el);
    resize();

    let frame = 0;
    const tick = () => {
      controls.update();
      renderer.render(scene, camera);
      frame = requestAnimationFrame(tick);
    };
    tick();

    return () => {
      cancelAnimationFrame(frame);
      ro.disconnect();
      viewRef.current = { position: camera.position.clone(), target: controls.target.clone(), model };
      controls.dispose();
      renderer.dispose();
      scene.traverse((o) => {
        if (o instanceof THREE.Mesh) o.geometry.dispose();
      });
      el.removeChild(renderer.domElement);
    };
  }, [model, floorColour, wallColour, wallHeight, furnished, palette]);

  const snapshot = () => {
    const url = rendererRef.current?.domElement.toDataURL("image/png");
    if (!url) return;
    const a = document.createElement("a");
    a.href = url;
    a.download = "apartment-3d.png";
    a.click();
  };

  return (
    <div className="viewer">
      <div ref={host} className="viewer-canvas" />
      <div className="viewer-bar">
        <span>Drag to orbit · scroll to zoom</span>
        <span className="viewer-actions">
          {hasFurniture && <Switch label="Furniture" on={furnished} onChange={setFurnished} />}
          <button className="btn ghost small" onClick={snapshot}>Snapshot</button>
        </span>
      </div>
    </div>
  );
}
