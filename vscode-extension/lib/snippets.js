'use strict';
/*
 * Code snippet generator for the 3DFreeland VS Code extension.
 * Inserts ready-to-run model-loading code with the CC BY 4.0 attribution header
 * for Three.js, React Three Fiber, Babylon.js, A-Frame and HTML <model-viewer>.
 */

const FRAMEWORKS = [
  { id: 'three', label: 'Three.js (ES modules)', language: 'javascript', formats: ['GLB', 'OBJ', 'STL'] },
  { id: 'r3f', label: 'React Three Fiber', language: 'typescriptreact', formats: ['GLB', 'OBJ', 'STL'] },
  { id: 'babylon', label: 'Babylon.js', language: 'javascript', formats: ['GLB', 'OBJ', 'STL'] },
  { id: 'aframe', label: 'A-Frame', language: 'html', formats: ['GLB', 'OBJ'] },
  { id: 'model-viewer', label: 'HTML <model-viewer>', language: 'html', formats: ['GLB'] }
];

function frameworkById(id) {
  return FRAMEWORKS.find((f) => f.id === id) || null;
}
function frameworksFor(format) {
  const fmt = String(format || 'GLB').toUpperCase();
  return FRAMEWORKS.filter((f) => f.formats.includes(fmt));
}

function posixPath(p) {
  let s = String(p || '').replace(/\\/g, '/');
  if (!s) return '';
  if (!s.startsWith('.') && !s.startsWith('/') && !/^[A-Za-z]+:/.test(s)) s = './' + s;
  return s;
}
function jsString(p) {
  return posixPath(p).replace(/'/g, "\\'");
}
function jsRaw(s) {
  return String(s || '').replace(/'/g, "\\'");
}
function htmlAttr(p) {
  return String(p === null || p === undefined ? '' : p).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}
function htmlAttrPath(p) {
  return htmlAttr(posixPath(p));
}
function htmlText(s) {
  return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function headerComment(asset, style) {
  const ko = asset.title_ko || asset.title_en || asset.id;
  const en = asset.title_en || ko;
  const lines = [
    '"' + ko + '" (' + en + ') — 3DFreeland',
    'Author: ' + asset.author + ' · License: ' + asset.license_id + ' (' + asset.license_url + ') — attribution required',
    'Source: ' + asset.page_url
  ];
  if (style === 'html') return '<!--\n' + lines.map((l) => '  ' + l).join('\n') + '\n-->';
  return lines.map((l) => '// ' + l).join('\n');
}

function dirAndFile(filePath) {
  const p = posixPath(filePath);
  const i = p.lastIndexOf('/');
  if (i < 0) return ['./', p];
  return [p.slice(0, i + 1), p.slice(i + 1)];
}

function mtlPathFor(filePath) {
  return posixPath(filePath).replace(/\.obj$/i, '.mtl');
}

function generateThree(asset, format, filePath) {
  const p = jsString(filePath);
  const lines = [headerComment(asset, 'js'), ''];
  if (format === 'GLB') {
    lines.push(
      "import * as THREE from 'three';",
      "import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';",
      '',
      'const loader = new GLTFLoader();',
      "loader.load('" + p + "', (gltf) => {",
      '  const model = gltf.scene;',
      '  // Place the asset with its base on the ground (y = 0)',
      '  const box = new THREE.Box3().setFromObject(model);',
      '  model.position.y -= box.min.y;',
      '  scene.add(model);',
      '});'
    );
  } else if (format === 'OBJ') {
    lines.push(
      "import * as THREE from 'three';",
      "import { OBJLoader } from 'three/addons/loaders/OBJLoader.js';",
      "import { MTLLoader } from 'three/addons/loaders/MTLLoader.js';",
      '',
      'const mtlLoader = new MTLLoader();',
      "mtlLoader.load('" + jsString(mtlPathFor(filePath)) + "', (materials) => {",
      '  materials.preload();',
      '  const objLoader = new OBJLoader();',
      '  objLoader.setMaterials(materials);',
      "  objLoader.load('" + p + "', (model) => {",
      '    const box = new THREE.Box3().setFromObject(model);',
      '    model.position.y -= box.min.y;',
      '    scene.add(model);',
      '  });',
      '});'
    );
  } else if (format === 'STL') {
    lines.push(
      "import * as THREE from 'three';",
      "import { STLLoader } from 'three/addons/loaders/STLLoader.js';",
      '',
      "new STLLoader().load('" + p + "', (geometry) => {",
      '  geometry.computeVertexNormals();',
      '  const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({',
      '    color: 0xb8c4d9, roughness: 0.7, metalness: 0.05',
      '  }));',
      '  const box = new THREE.Box3().setFromObject(mesh);',
      '  mesh.position.y -= box.min.y;',
      '  scene.add(mesh);',
      '});'
    );
  } else {
    return null;
  }
  return { code: lines.join('\n'), language: 'javascript' };
}

function generateR3F(asset, format, filePath) {
  const p = jsString(filePath);
  const lines = [headerComment(asset, 'js'), ''];
  if (format === 'GLB') {
    lines.push(
      "import { useGLTF } from '@react-three/drei';",
      '',
      '// npm i three @react-three/fiber @react-three/drei',
      'export function AssetModel(props) {',
      "  const { scene } = useGLTF('" + p + "');",
      '  return <primitive object={scene} {...props} />;',
      '}',
      '',
      "useGLTF.preload('" + p + "');"
    );
  } else if (format === 'OBJ') {
    lines.push(
      "import { useMemo } from 'react';",
      "import { useLoader } from '@react-three/fiber';",
      "import { OBJLoader } from 'three/addons/loaders/OBJLoader.js';",
      "import { MTLLoader } from 'three/addons/loaders/MTLLoader.js';",
      '',
      '// npm i three @react-three/fiber',
      'export function AssetModel(props) {',
      "  const materials = useLoader(MTLLoader, '" + jsString(mtlPathFor(filePath)) + "');",
      "  const object = useLoader(OBJLoader, '" + p + "');",
      '  useMemo(() => {',
      '    materials.preload();',
      '    object.setMaterials(materials);',
      '  }, [materials, object]);',
      '  return <primitive object={object} {...props} />;',
      '}'
    );
  } else if (format === 'STL') {
    lines.push(
      "import { useLoader } from '@react-three/fiber';",
      "import { STLLoader } from 'three/addons/loaders/STLLoader.js';",
      '',
      '// npm i three @react-three/fiber',
      'export function AssetModel(props) {',
      "  const geometry = useLoader(STLLoader, '" + p + "');",
      '  return (',
      '    <mesh geometry={geometry} {...props}>',
      '      <meshStandardMaterial color="#b8c4d9" roughness={0.7} metalness={0.05} />',
      '    </mesh>',
      '  );',
      '}'
    );
  } else {
    return null;
  }
  return { code: lines.join('\n'), language: 'typescriptreact' };
}

function generateBabylon(asset, format, filePath) {
  const [dir, file] = dirAndFile(filePath);
  const lines = [headerComment(asset, 'js'), ''];
  if (format === 'GLB') {
    lines.push(
      "import * as BABYLON from '@babylonjs/core';",
      '',
      "const result = await BABYLON.SceneLoader.ImportMeshAsync('', '" + jsString(dir) + "', '" + jsRaw(file) + "', scene);",
      'result.meshes[0].position.y = 0; // base on the ground'
    );
  } else if (format === 'OBJ') {
    lines.push(
      "import * as BABYLON from '@babylonjs/core';",
      "import '@babylonjs/loaders/OBJ'; // npm i @babylonjs/core @babylonjs/loaders",
      '',
      "const result = await BABYLON.SceneLoader.ImportMeshAsync('', '" + jsString(dir) + "', '" + jsRaw(file) + "', scene);",
      'result.meshes[0].position.y = 0; // base on the ground (MTL + textures must sit next to the OBJ)'
    );
  } else if (format === 'STL') {
    lines.push(
      "import * as BABYLON from '@babylonjs/core';",
      "import '@babylonjs/loaders/STL'; // npm i @babylonjs/core @babylonjs/loaders",
      '',
      "const result = await BABYLON.SceneLoader.ImportMeshAsync('', '" + jsString(dir) + "', '" + jsRaw(file) + "', scene);",
      'result.meshes[0].position.y = 0; // base on the ground'
    );
  } else {
    return null;
  }
  return { code: lines.join('\n'), language: 'javascript' };
}

function generateAFrame(asset, format, filePath) {
  const lines = [headerComment(asset, 'html')];
  if (format === 'GLB') {
    const itemId = 'df-asset-' + String(asset.id || 'model').replace(/[^A-Za-z0-9-]/g, '-');
    lines.push(
      '<!-- A-Frame 1.5+ — put <a-asset-item> inside <a-assets> and <a-gltf-model> inside <a-scene> -->',
      '<a-asset-item id="' + itemId + '" src="' + htmlAttrPath(filePath) + '"></a-asset-item>',
      '<a-gltf-model src="#' + itemId + '" position="0 0 0"></a-gltf-model>'
    );
  } else if (format === 'OBJ') {
    lines.push(
      '<!-- A-Frame — requires <script src="https://aframe.io/releases/1.5.0/aframe.min.js"></script> -->',
      '<a-obj-model src="' + htmlAttrPath(filePath) + '" mtl="' + htmlAttrPath(mtlPathFor(filePath)) + '"></a-obj-model>'
    );
  } else {
    return null;
  }
  return { code: lines.join('\n'), language: 'html' };
}

function generateModelViewer(asset, format, filePath) {
  if (format !== 'GLB') return null;
  const alt = htmlAttr(asset.title_ko || asset.title_en || asset.id);
  return {
    language: 'html',
    code: [
      headerComment(asset, 'html'),
      '<script type="module" src="https://ajax.googleapis.com/ajax/libs/model-viewer/4.0.0/model-viewer.min.js"></script>',
      '<model-viewer src="' + htmlAttrPath(filePath) + '" alt="' + alt + '" camera-controls touch-action="pan-y"',
      '  shadow-intensity="1" exposure="1" style="width:100%; height:480px;"></model-viewer>'
    ].join('\n')
  };
}

/**
 * Generate a snippet.
 * @param {string} framework one of FRAMEWORKS ids
 * @param {{asset: object, format: string, filePath: string}} opts
 *   asset: summary from catalog.summaryOf (or raw asset); format: GLB|OBJ|STL; filePath: path used in code
 * @returns {{code: string, language: string}|null} null when the framework cannot load the format
 */
function generate(framework, opts) {
  const fmt = String((opts && opts.format) || 'GLB').toUpperCase();
  const asset = opts.asset || {};
  const filePath = opts.filePath || ((asset.id || 'model') + '.' + fmt.toLowerCase());
  switch (framework) {
    case 'three': return generateThree(asset, fmt, filePath);
    case 'r3f': return generateR3F(asset, fmt, filePath);
    case 'babylon': return generateBabylon(asset, fmt, filePath);
    case 'aframe': return generateAFrame(asset, fmt, filePath);
    case 'model-viewer': return generateModelViewer(asset, fmt, filePath);
    default: return null;
  }
}

module.exports = { FRAMEWORKS, frameworkById, frameworksFor, generate, headerComment, posixPath, jsString, jsRaw };
