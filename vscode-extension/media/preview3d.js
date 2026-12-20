/* 3DFreeland Free 3D Assets — in-webview Three.js GLB preview (vendored three r160, MIT).
 * Loaded as an ES module from media/browser.html; exposes window.DFPreview.load(uri, container).
 */
import * as THREE from './vendor/three/three.module.min.js';
import { GLTFLoader } from './vendor/three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from './vendor/three/addons/controls/OrbitControls.js';

let renderer = null;
let scene = null;
let camera = null;
let controls = null;
let host = null;
let current = null;
let loader = null;
let rafId = 0;
let resizeObserver = null;
let onWindowResize = null;

function disposeObject(obj) {
  if (!obj) return;
  obj.traverse((node) => {
    if (node.geometry && typeof node.geometry.dispose === 'function') node.geometry.dispose();
    const mats = Array.isArray(node.material) ? node.material : (node.material ? [node.material] : []);
    for (const m of mats) {
      for (const key of Object.keys(m)) {
        const val = m[key];
        if (val && val.isTexture && typeof val.dispose === 'function') val.dispose();
      }
      if (typeof m.dispose === 'function') m.dispose();
    }
  });
}

function resize() {
  if (!renderer || !host) return;
  const w = Math.max(host.clientWidth || 0, 160);
  const h = Math.max(host.clientHeight || 0, 120);
  renderer.setSize(w, h, false);
  if (camera) {
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
}

function animate() {
  rafId = requestAnimationFrame(animate);
  if (controls) controls.update();
  if (renderer && scene && camera) renderer.render(scene, camera);
}

function dispose() {
  if (rafId) cancelAnimationFrame(rafId);
  rafId = 0;
  if (resizeObserver) { try { resizeObserver.disconnect(); } catch (e) { /* ignore */ } resizeObserver = null; }
  if (onWindowResize) { window.removeEventListener('resize', onWindowResize); onWindowResize = null; }
  if (current && scene) { scene.remove(current); disposeObject(current); current = null; }
  if (controls) { try { controls.dispose(); } catch (e) { /* ignore */ } controls = null; }
  if (scene) { disposeObject(scene); scene = null; }
  if (renderer) {
    try { renderer.dispose(); } catch (e) { /* ignore */ }
    if (renderer.domElement && renderer.domElement.parentNode) renderer.domElement.parentNode.removeChild(renderer.domElement);
    renderer = null;
  }
  camera = null;
  loader = null;
  host = null;
}

function ensure(container) {
  if (renderer && host === container) return;
  dispose();
  host = container;
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.domElement.style.width = '100%';
  renderer.domElement.style.height = '100%';
  renderer.domElement.style.display = 'block';
  container.appendChild(renderer.domElement);

  scene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(42, 4 / 3, 0.01, 1000);
  camera.position.set(2, 1.5, 2.5);

  controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.autoRotate = true;
  controls.autoRotateSpeed = 0.8;
  controls.enablePan = true;

  const hemi = new THREE.HemisphereLight(0xffffff, 0x2a3348, 1.15);
  scene.add(hemi);
  const key = new THREE.DirectionalLight(0xffffff, 2.0);
  key.position.set(3, 6, 4);
  scene.add(key);
  const fill = new THREE.DirectionalLight(0x88aaff, 0.7);
  fill.position.set(-4, 2, -3);
  scene.add(fill);

  const grid = new THREE.GridHelper(10, 20, 0x3b4a6b, 0x232c40);
  if (grid.material) { grid.material.transparent = true; grid.material.opacity = 0.55; }
  scene.add(grid);
  scene.userData.grid = grid;

  loader = new GLTFLoader();
  resize();
  if (typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(() => resize());
    resizeObserver.observe(container);
  } else {
    onWindowResize = () => resize();
    window.addEventListener('resize', onWindowResize);
  }
  animate();
}

function countTriangles(root) {
  let tris = 0;
  root.traverse((node) => {
    if (!node.isMesh || !node.geometry) return;
    const g = node.geometry;
    if (g.index) tris += g.index.count / 3;
    else if (g.attributes && g.attributes.position) tris += g.attributes.position.count / 3;
    if (node.isInstancedMesh && node.count) tris *= node.count;
  });
  return Math.round(tris);
}

function load(url, container) {
  return new Promise((resolve, reject) => {
    if (!container) { reject(new Error('preview container missing')); return; }
    try {
      ensure(container);
    } catch (e) {
      reject(new Error('WebGL을 초기화할 수 없습니다: ' + (e && e.message ? e.message : e)));
      return;
    }
    loader.load(url, (gltf) => {
      try {
        if (current) { scene.remove(current); disposeObject(current); current = null; }
        const model = gltf.scene || (gltf.scenes && gltf.scenes[0]);
        if (!model) { reject(new Error('GLB에 장면이 없습니다')); return; }
        model.updateMatrixWorld(true);
        const box = new THREE.Box3().setFromObject(model);
        const center = box.getCenter(new THREE.Vector3());
        const size = box.getSize(new THREE.Vector3());
        // XY center → origin, bottom → y = 0
        model.position.x -= center.x;
        model.position.z -= center.z;
        model.position.y -= box.min.y;
        scene.add(model);
        current = model;

        const maxDim = Math.max(size.x, size.y, size.z, 0.01);
        const grid = scene.userData.grid;
        if (grid) {
          // keep the floor grid proportional to the asset footprint
          const footprint = Math.max(size.x, size.z, maxDim * 0.6);
          grid.scale.setScalar(Math.max(0.2, (footprint * 2.4) / 10));
          grid.position.y = 0;
        }
        camera.near = Math.max(maxDim / 1000, 0.001);
        camera.far = Math.max(maxDim * 200, 100);
        camera.updateProjectionMatrix();
        const dist = maxDim * 1.9;
        camera.position.set(dist * 0.75, Math.max(size.y * 0.65, maxDim * 0.55), dist * 0.95);
        controls.target.set(0, size.y * 0.45, 0);
        controls.minDistance = maxDim * 0.15;
        controls.maxDistance = maxDim * 8;
        controls.update();
        resize();
        resolve({
          triangles: countTriangles(model),
          size: { x: size.x, y: size.y, z: size.z },
          animations: (gltf.animations || []).length
        });
      } catch (e) {
        reject(new Error('미리보기 준비 실패: ' + (e && e.message ? e.message : e)));
      }
    }, undefined, (err) => {
      reject(new Error('GLB 로드 실패: ' + (err && err.message ? err.message : err)));
    });
  });
}

window.DFPreview = { load, dispose, version: '1.0.0' };
