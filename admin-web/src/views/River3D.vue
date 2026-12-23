<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { PointerLockControls } from 'three/addons/controls/PointerLockControls.js'

const viewport = ref(null)
const fileInput = ref(null)
const heightmapInput = ref(null)
const mapInput = ref(null)
const dxfInput = ref(null)
const pdfInput = ref(null)
const pipePdfInput = ref(null)
const pipeCalibInput = ref(null)
const pipeLoading = ref(false)
const PIPE_SAMPLE_URL = '/demo/jiangsi-park-leak-map-2026-05-26.pdf'
const showPoints = ref(true)
const showWater = ref(true)
const showBanks = ref(true)
const placementMode = ref(false)
const placementType = ref('tree')
const annotationMode = ref(false)
const annotationText = ref('')
const annotationType = ref('custom')
const annotations = ref([])
const flyMode = ref(false)
const weatherMode = ref('clear')
const timeOfDay = ref('dusk')
const selectedPoint = ref(null)
const sceneMode = ref('demo')
const sceneError = ref('')
const fileName = ref('')
const modelParams = reactive({
  length: 200,
  width: 70,
  channelWidth: 26,
  depth: 4.5,
  waterLevel: 5,
  meander: 8,
  density: 120
})
const appliedParams = ref({ ...modelParams })
const sceneStats = ref({ points: 0, length: 0, width: 0, minElevation: 0, maxElevation: 0 })
const pointLabel = computed(() => sceneMode.value === 'demo' ? '模拟采样点' : '导入点数')
const sourceLabel = computed(() => sceneMode.value === 'demo' ? '参数生成 · 模拟数据' : fileName.value)

let scene
let camera
let renderer
let controls
let pointCloud
let terrainSurface
let waterSurface
let bankLines
let gridHelper
let marker
let resizeObserver
let animationFrame
let pointerStart
let sunLight
let hemisphereLight
let sky
let vegetationGroup
let cityGroup
let bedGroup
let urbanGroup
let userGroup
let annotationGroup
let pointerControls
let onKeyDownHandler
let onKeyUpHandler
const flyKeys = {}
let weatherGroup
let rain
let snow
let fireflies
let flythroughCurve
let flythroughActive = false
let flythroughT = 0
let lastFrameTime = 0
let groundTexture
let currentHeightmap = null
let currentMap = null
let dxfGroup = null
let cadBuildingCount = 0
let pipeGroup = null
let pipeFiles = null
let pipeCounts = null
let pulseMarkers = []
let imageRiverData = null
let imageBridgePoints = []
let waterUniforms
let buildingWindowMaterial
let lampMaterial
let mistGroup
let currentSpan = 200
const currentCenter = new THREE.Vector3()
const flyVelocity = new THREE.Vector3()
const raycaster = new THREE.Raycaster()
const pointer = new THREE.Vector2()
const MAX_FILE_BYTES = 20 * 1024 * 1024
const MAX_IMPORTED_POINTS = 250000

const ANNOTATION_TYPES = {
  depth: { key: 'depth', label: '深水区', color: '#2b7cd6', icon: '💧' },
  shoal: { key: 'shoal', label: '浅滩', color: '#d9a53a', icon: '🏝' },
  bridge: { key: 'bridge', label: '桥', color: '#8a6fd1', icon: '🌉' },
  bend: { key: 'bend', label: '弯道', color: '#e0783a', icon: '🌀' },
  upstream: { key: 'upstream', label: '上游', color: '#3fae6a', icon: '⛰' },
  downstream: { key: 'downstream', label: '下游', color: '#3fae6a', icon: '🌊' },
  custom: { key: 'custom', label: '自定义', color: '#536d77', icon: '📍' }
}
const annotationTypeList = Object.values(ANNOTATION_TYPES)

function mulberry32(seed) {
  let a = seed >>> 0
  return function () {
    a |= 0
    a = (a + 0x6D2B79F5) | 0
    let t = Math.imul(a ^ (a >>> 15), 1 | a)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

function hash2(ix, iz, seed) {
  let n = (Math.imul(ix, 374761393) + Math.imul(iz, 668265263) + Math.imul(seed, 1274126177)) | 0
  n = Math.imul(n ^ (n >>> 13), 1274126177)
  n = (n ^ (n >>> 16)) >>> 0
  return n / 4294967295
}

function valueNoise(x, z, seed) {
  const ix = Math.floor(x)
  const iz = Math.floor(z)
  const fx = x - ix
  const fz = z - iz
  const ux = fx * fx * (3 - 2 * fx)
  const uz = fz * fz * (3 - 2 * fz)
  const a = hash2(ix, iz, seed)
  const b = hash2(ix + 1, iz, seed)
  const c = hash2(ix, iz + 1, seed)
  const d = hash2(ix + 1, iz + 1, seed)
  return a + (b - a) * ux + (c - a) * uz + (a - b - c + d) * ux * uz
}

function fbm(x, z, seed, octaves = 4, lacunarity = 2.05, gain = 0.5) {
  let amp = 1
  let freq = 1
  let sum = 0
  let norm = 0
  for (let i = 0; i < octaves; i += 1) {
    sum += amp * valueNoise(x * freq, z * freq, seed + i * 101)
    norm += amp
    amp *= gain
    freq *= lacunarity
  }
  return sum / norm
}

function demoHeight(x, z, params) {
  const length = params.length
  const halfChannel = params.channelWidth / 2
  const bend = 2 * Math.PI * x / length
  const center = params.meander * (
    0.64 * Math.sin(bend * 1.25) +
    0.24 * Math.sin(bend * 2.7 + 0.8) +
    0.12 * Math.sin(bend * 4.1 + 1.6)
  )
  const localHalfWidth = halfChannel * (
    1 + 0.13 * Math.sin(bend * 1.7 + 0.4) + 0.06 * Math.sin(bend * 3.2)
  )
  const q = Math.abs(z - center) / localHalfWidth
  const waterline = params.waterLevel - 0.7 * x / length +
    0.2 * Math.sin(bend * 0.55) + 0.11 * Math.sin(bend * 2.1)
  const fineNoise = 0.12 * Math.sin(x * 0.47 + z * 0.33) +
    0.08 * Math.sin(x * 0.19 - z * 0.57) +
    0.04 * Math.sin(x * 1.17 + z * 0.91)
  const relief = (fbm(x * 0.045, z * 0.045, 7) - 0.5) * 1.4 +
    (fbm(x * 0.12, z * 0.12, 23) - 0.5) * 0.55

  if (q < 1) {
    const channelBed = waterline - params.depth * Math.pow(1 - q * q, 0.68)
    const barCenter = 0.32 + 0.08 * Math.sin(bend * 2.3)
    const bar = 0.48 * Math.exp(-Math.pow((q - barCenter) / 0.13, 2)) *
      Math.pow(Math.sin(bend * 1.5 + 0.5), 2)
    const bedRough = (fbm(x * 0.5, z * 0.5, 41) - 0.5) * 0.28 * (1 - Math.abs(q) * 0.6)
    return channelBed + bar + bedRough + fineNoise * 0.6
  }

  const bankDistance = (q - 1) * localHalfWidth
  const bankRise = 1.7 * (1 - Math.exp(-bankDistance / 2.8))
  const floodplain = 0.3 * Math.sin(bend * 0.8 + z * 0.025) +
    0.22 * Math.sin(x * 0.06 + z * 0.09)
  const terrace = 0.35 * Math.exp(-Math.pow((bankDistance - 4.2) / 1.1, 2))
  return waterline + bankRise + terrace + floodplain + relief + fineNoise * 0.5
}

const EARTH_STOPS = [
  [0.0, 0x2f6b52],
  [0.25, 0x6f8a4f],
  [0.5, 0xb09a62],
  [0.72, 0x7fa258],
  [1.0, 0x8f9a92]
]

function sampleEarthRamp(t) {
  const color = new THREE.Color()
  let lower = EARTH_STOPS[0]
  let upper = EARTH_STOPS[EARTH_STOPS.length - 1]
  for (let i = 0; i < EARTH_STOPS.length - 1; i += 1) {
    if (t >= EARTH_STOPS[i][0] && t <= EARTH_STOPS[i + 1][0]) {
      lower = EARTH_STOPS[i]
      upper = EARTH_STOPS[i + 1]
      break
    }
  }
  const span = upper[0] - lower[0] || 1
  const local = THREE.MathUtils.clamp((t - lower[0]) / span, 0, 1)
  return color.setHex(lower[1]).lerp(new THREE.Color(upper[1]), local)
}

function pointColor(height, minHeight, maxHeight) {
  const ratio = THREE.MathUtils.clamp((height - minHeight) / (maxHeight - minHeight || 1), 0, 1)
  return sampleEarthRamp(ratio)
}

function demoColor(elevation, params) {
  const rel = elevation - params.waterLevel
  const depth = Math.max(1, params.depth)
  const color = new THREE.Color()
  if (rel < -0.6 * depth) color.setHex(0x56664a)
  else if (rel < -0.18 * depth) color.setHex(0x68784f)
  else if (rel < 0) color.setHex(0x8a8558)
  else if (rel < 0.2) color.setHex(0x967a4e)
  else if (rel < 0.55) color.setHex(0xb6a678)
  else if (rel < 1.5) color.setHex(0x7fa258)
  else if (rel < 2.6) color.setHex(0x5f8846)
  else color.setHex(0x8a9793)
  return color
}

function disposeLayer(layer) {
  if (!layer) return
  scene.remove(layer)
  layer.geometry?.dispose()
  if (Array.isArray(layer.material)) layer.material.forEach((material) => material.dispose())
  else layer.material?.dispose()
}

function disposeObject(root) {
  if (!root) return
  root.traverse((object) => {
    object.geometry?.dispose()
    if (Array.isArray(object.material)) object.material.forEach((material) => material.dispose())
    else object.material?.dispose()
  })
  scene.remove(root)
}

function clearDataLayers() {
  disposeLayer(terrainSurface)
  disposeLayer(pointCloud)
  disposeLayer(waterSurface)
  disposeObject(bankLines)
  disposeObject(vegetationGroup)
  disposeObject(cityGroup)
  disposeObject(bedGroup)
  disposeObject(urbanGroup)
  disposeObject(userGroup)
  disposeObject(annotationGroup)
  disposeLayer(fireflies)
  disposeObject(mistGroup)
  disposeObject(weatherGroup)
  disposeObject(dxfGroup)
  dxfGroup = null
  disposeObject(pipeGroup)
  pipeGroup = null
  pulseMarkers = []
  fireflies = null
  mistGroup = null
  weatherGroup = null
  rain = null
  snow = null
  terrainSurface = null
  pointCloud = null
  waterSurface = null
  bankLines = null
  vegetationGroup = null
  cityGroup = null
  bedGroup = null
  urbanGroup = null
  userGroup = null
  annotationGroup = null
  annotations.value = []
  selectedPoint.value = null
  if (marker) marker.visible = false
}

function buildPointCloud(points, bounds, isDemo) {
  const positions = new Float32Array(points.length * 3)
  const colors = new Float32Array(points.length * 3)
  const sourceCoordinates = new Float64Array(points.length * 3)
  const minElevation = bounds.minElevation
  const elevationRange = bounds.maxElevation - minElevation || 1
  const largestSpan = Math.max(bounds.length, bounds.width, elevationRange)
  const lift = isDemo ? Math.max(0.2, largestSpan * 0.006) : 0

  points.forEach((point, index) => {
    const offset = index * 3
    positions[offset] = point.x - bounds.centerX
    positions[offset + 1] = point.elevation - minElevation + lift
    positions[offset + 2] = point.y - bounds.centerY
    sourceCoordinates[offset] = point.x
    sourceCoordinates[offset + 1] = point.y
    sourceCoordinates[offset + 2] = point.elevation

    const color = isDemo
      ? demoColor(point.elevation, appliedParams.value)
      : pointColor(point.elevation, minElevation, bounds.maxElevation)
    colors[offset] = color.r
    colors[offset + 1] = color.g
    colors[offset + 2] = color.b
  })

  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3))
  geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3))
  geometry.computeBoundingSphere()

  const pointSizeScale = points.length < 5000 ? 90 : 260
  pointCloud = new THREE.Points(
    geometry,
    new THREE.PointsMaterial({
      size: THREE.MathUtils.clamp(largestSpan / pointSizeScale, 0.16, 0.6),
      vertexColors: true,
      sizeAttenuation: true,
      transparent: true,
      opacity: 0.9,
      depthWrite: false
    })
  )
  pointCloud.userData.sourceCoordinates = sourceCoordinates
  pointCloud.userData.isDemo = isDemo
  scene.add(pointCloud)
}

function createDemoPoints(params) {
  const xCount = THREE.MathUtils.clamp(Math.round(params.length * params.density / 100), 80, 400)
  const zCount = THREE.MathUtils.clamp(Math.round(params.width * params.density / 100), 50, 250)
  const points = []
  let minElevation = Infinity
  let maxElevation = -Infinity
  let minX = Infinity
  let maxX = -Infinity
  let minZ = Infinity
  let maxZ = -Infinity

  for (let ix = 0; ix < xCount; ix += 1) {
    const x = params.length * ix / (xCount - 1)
    for (let iz = 0; iz < zCount; iz += 1) {
      const z = -params.width / 2 + params.width * iz / (zCount - 1)
      const elevation = demoHeight(x, z, params)
      points.push({ x, y: z, elevation })
      minElevation = Math.min(minElevation, elevation)
      maxElevation = Math.max(maxElevation, elevation)
      minX = Math.min(minX, x)
      maxX = Math.max(maxX, x)
      minZ = Math.min(minZ, z)
      maxZ = Math.max(maxZ, z)
    }
  }

  return {
    points,
    bounds: {
      minElevation,
      maxElevation,
      centerX: (minX + maxX) / 2,
      centerY: (minZ + maxZ) / 2,
      length: maxX - minX,
      width: maxZ - minZ,
      xCount,
      zCount
    }
  }
}

function makeGroundTexture() {
  const size = 256
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = size
  const ctx = canvas.getContext('2d')
  ctx.fillStyle = '#9aa886'
  ctx.fillRect(0, 0, size, size)

  const rand = mulberry32(20231215)
  for (let i = 0; i < 5200; i += 1) {
    const x = rand() * size
    const y = rand() * size
    const v = 96 + Math.floor(rand() * 70)
    ctx.fillStyle = `rgba(${v},${v + 8},${v - 14},${0.05 + rand() * 0.12})`
    ctx.fillRect(x, y, 1.5, 1.5)
  }
  for (let i = 0; i < 1100; i += 1) {
    const x = rand() * size
    const y = rand() * size
    const g = 90 + Math.floor(rand() * 60)
    ctx.strokeStyle = `rgba(${Math.round(g * 0.62)},${g},${Math.round(g * 0.5)},${0.05 + rand() * 0.08})`
    ctx.lineWidth = 1
    ctx.beginPath()
    ctx.moveTo(x, y)
    ctx.lineTo(x + (rand() * 3 - 1.5), y - 2 - rand() * 3)
    ctx.stroke()
  }

  const texture = new THREE.CanvasTexture(canvas)
  texture.wrapS = THREE.RepeatWrapping
  texture.wrapT = THREE.RepeatWrapping
  texture.colorSpace = THREE.SRGBColorSpace
  texture.anisotropy = 4
  return texture
}

function addTerrainMesh(params, bounds) {
  const xCount = bounds.xCount
  const zCount = bounds.zCount
  const positions = new Float32Array(xCount * zCount * 3)
  const colors = new Float32Array(xCount * zCount * 3)
  const heights = new Float32Array(xCount * zCount)
  const uvs = new Float32Array(xCount * zCount * 2)
  const indices = []
  const minElevation = bounds.minElevation

  for (let ix = 0; ix < xCount; ix += 1) {
    const x = params.length * ix / (xCount - 1)
    for (let iz = 0; iz < zCount; iz += 1) {
      const z = -params.width / 2 + params.width * iz / (zCount - 1)
      const elevation = demoHeight(x, z, params)
      const index = ix * zCount + iz
      heights[index] = elevation
      positions[index * 3] = x - bounds.centerX
      positions[index * 3 + 1] = elevation - minElevation
      positions[index * 3 + 2] = z - bounds.centerY
      uvs[index * 2] = ix / (xCount - 1)
      uvs[index * 2 + 1] = iz / (zCount - 1)
    }
  }

  for (let ix = 0; ix < xCount; ix += 1) {
    for (let iz = 0; iz < zCount; iz += 1) {
      const index = ix * zCount + iz
      const color = demoColor(heights[index], params)
      colors[index * 3] = color.r
      colors[index * 3 + 1] = color.g
      colors[index * 3 + 2] = color.b

      if (ix < xCount - 1 && iz < zCount - 1) {
        const a = ix * zCount + iz
        const b = (ix + 1) * zCount + iz
        indices.push(a, b, a + 1, b, b + 1, a + 1)
      }
    }
  }

  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3))
  geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3))
  geometry.setAttribute('uv', new THREE.BufferAttribute(uvs, 2))
  geometry.setIndex(indices)
  geometry.computeVertexNormals()

  if (!groundTexture) groundTexture = makeGroundTexture()
  const repeatX = Math.max(4, Math.round(bounds.length / 18))
  const repeatZ = Math.max(4, Math.round(bounds.width / 18))
  groundTexture.repeat.set(repeatX, repeatZ)

  terrainSurface = new THREE.Mesh(
    geometry,
    new THREE.MeshStandardMaterial({
      map: groundTexture,
      bumpMap: groundTexture,
      bumpScale: 0.16,
      vertexColors: true,
      roughness: 0.96,
      metalness: 0,
      side: THREE.FrontSide
    })
  )
  terrainSurface.receiveShadow = true
  scene.add(terrainSurface)
}

function addWater(params, bounds) {
  const segments = Math.min(360, Math.max(180, Math.round(params.length * 1.5)))
  const across = 10
  const positions = new Float32Array((segments + 1) * (across + 1) * 3)
  const edges = new Float32Array((segments + 1) * (across + 1))
  const depths = new Float32Array((segments + 1) * (across + 1))
  const indices = []

  for (let i = 0; i <= segments; i += 1) {
    const x = params.length * i / segments
    const bend = 2 * Math.PI * x / params.length
    const center = params.meander * (
      0.64 * Math.sin(bend * 1.25) +
      0.24 * Math.sin(bend * 2.7 + 0.8) +
      0.12 * Math.sin(bend * 4.1 + 1.6)
    )
    const halfWidth = params.channelWidth / 2 * 0.82 *
      (1 + 0.13 * Math.sin(bend * 1.7 + 0.4) + 0.06 * Math.sin(bend * 3.2))
    for (let j = 0; j <= across; j += 1) {
      const t = j / across
      const z = center + (t * 2 - 1) * halfWidth
      const vertexIndex = i * (across + 1) + j
      const offset = vertexIndex * 3
      positions[offset] = x - bounds.centerX
      positions[offset + 1] = params.waterLevel - bounds.minElevation + 0.05
      positions[offset + 2] = z - bounds.centerY
      edges[vertexIndex] = 1 - Math.abs(t * 2 - 1)
      depths[vertexIndex] = Math.max(0.05, params.waterLevel - demoHeight(x, z, params))
    }
  }

  for (let i = 0; i < segments; i += 1) {
    for (let j = 0; j < across; j += 1) {
      const a = i * (across + 1) + j
      const b = a + (across + 1)
      indices.push(a, b, a + 1, b, b + 1, a + 1)
    }
  }

  waterUniforms = {
    uTime: { value: 0 },
    uSunDir: { value: new THREE.Vector3(-0.47, 0.62, 0.32).normalize() },
    uDeepColor: { value: new THREE.Color(0x0c4448) },
    uShallowColor: { value: new THREE.Color(0x5fb0a2) },
    uSunColor: { value: new THREE.Color(0xffecc9) },
    uOpacity: { value: 0.95 }
  }

  const vertexShader = `
    uniform float uTime;
    attribute float aEdge;
    attribute float aDepth;
    varying vec3 vNormalW;
    varying vec3 vWorldPos;
    varying vec3 vViewDir;
    varying float vFoam;
    varying float vEdge;
    varying float vDepth;
    void main() {
      vec3 pos = position;
      float t = uTime;
      float w1 = sin(pos.x * 0.35 - t * 1.2);
      float w2 = 0.5 * sin(pos.x * 0.9 + pos.z * 0.4 - t * 2.4);
      float w3 = 0.6 * sin(pos.z * 0.7 + t * 1.6);
      float h = 0.05 * w1 + 0.035 * w2 + 0.03 * w3;
      pos.y += h;

      float dhdx = 0.05 * 0.35 * cos(pos.x * 0.35 - t * 1.2)
                 + 0.035 * 0.9 * cos(pos.x * 0.9 + pos.z * 0.4 - t * 2.4);
      float dhdz = 0.035 * 0.4 * cos(pos.x * 0.9 + pos.z * 0.4 - t * 2.4)
                 + 0.03 * 0.7 * cos(pos.z * 0.7 + t * 1.6);
      vec3 n = normalize(vec3(-dhdx, 1.0, -dhdz));

      vec4 world = modelMatrix * vec4(pos, 1.0);
      vWorldPos = world.xyz;
      vNormalW = normalize(mat3(modelMatrix) * n);
      vViewDir = cameraPosition - world.xyz;
      vFoam = smoothstep(0.25, 0.6, w2 * 0.5 + 0.5) * (0.55 + 0.45 * sin(t * 0.6 + pos.x * 1.7));
      vEdge = aEdge;
      vDepth = aDepth;
      gl_Position = projectionMatrix * viewMatrix * world;
    }
  `
  const fragmentShader = `
    uniform float uTime;
    uniform vec3 uSunDir;
    uniform vec3 uDeepColor;
    uniform vec3 uShallowColor;
    uniform vec3 uSunColor;
    uniform float uOpacity;
    varying vec3 vNormalW;
    varying vec3 vWorldPos;
    varying vec3 vViewDir;
    varying float vFoam;
    varying float vEdge;
    varying float vDepth;

    float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123); }
    float vnoise(vec2 p) {
      vec2 i = floor(p);
      vec2 f = fract(p);
      f = f * f * (3.0 - 2.0 * f);
      return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
                 mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
    }

    vec3 skyGradient(vec3 d) {
      float h = clamp(normalize(d).y, -0.05, 1.0);
      vec3 horizon = vec3(0.86, 0.82, 0.72);
      vec3 mid = vec3(0.62, 0.76, 0.85);
      vec3 top = vec3(0.35, 0.55, 0.80);
      vec3 col = mix(horizon, mid, smoothstep(0.0, 0.4, h));
      col = mix(col, top, smoothstep(0.4, 1.0, h));
      float sun = max(dot(normalize(d), uSunDir), 0.0);
      col += vec3(1.0, 0.9, 0.72) * pow(sun, 300.0) * 1.4;
      col += vec3(1.0, 0.75, 0.5) * pow(sun, 24.0) * 0.1;
      return col;
    }

    void main() {
      vec3 N = normalize(vNormalW);
      vec2 ruv = vWorldPos.xz * 1.8;
      float r1 = vnoise(ruv + vec2(uTime * 1.4, uTime * 0.5));
      float r2 = vnoise(ruv + vec2(-uTime * 1.1, 7.3));
      N = normalize(vec3(N.x + (r1 - 0.5) * 0.28, N.y, N.z + (r2 - 0.5) * 0.28));

      vec3 V = normalize(vViewDir);
      float ndv = max(dot(N, V), 0.0);
      float fresnel = pow(1.0 - ndv, 3.5);

      float depthNorm = clamp(vDepth / 4.5, 0.0, 1.0);
      vec3 base = mix(uShallowColor, uDeepColor, depthNorm);

      vec3 R = reflect(-V, N);
      vec3 refl = skyGradient(R);
      float skylineRefl = smoothstep(0.0, 0.16, R.y);
      refl = mix(refl * 0.55, refl, skylineRefl);
      float reflMix = 0.12 + fresnel * 0.78 + depthNorm * 0.08;
      vec3 col = mix(base, refl, reflMix);

      vec3 H = normalize(uSunDir + V);
      float spec = pow(max(dot(N, H), 0.0), 320.0) * 3.0;
      spec += pow(max(dot(N, uSunDir), 0.0), 60.0) * 0.25;
      float streak = pow(max(dot(R, uSunDir), 0.0), 8.0) * 0.35;
      float sparkle = vnoise(vWorldPos.xz * 7.0 + vec2(uTime * 2.8, uTime * 1.3));
      col += uSunColor * (spec + streak) * (0.55 + sparkle * 0.9);

      col = mix(col, vec3(0.95, 0.96, 0.97), clamp(vFoam, 0.0, 1.0) * 0.55);

      float shoreFoam = smoothstep(0.5, 0.95, vEdge) * (0.75 + 0.25 * sin(uTime * 1.4 + vWorldPos.x * 0.6));
      col = mix(col, vec3(0.96, 0.97, 0.98), shoreFoam * 0.5);

      float riffle = (1.0 - depthNorm) * smoothstep(0.35, 0.85, vnoise(vWorldPos.xz * 3.0 + vec2(uTime * 1.2, uTime * 0.4)));
      col = mix(col, vec3(0.94, 0.95, 0.96), riffle * 0.28);

      float alpha = mix(0.55, 0.94, depthNorm) * uOpacity;
      gl_FragColor = vec4(col, alpha);
    }
  `

  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3))
  geometry.setAttribute('aEdge', new THREE.BufferAttribute(edges, 1))
  geometry.setAttribute('aDepth', new THREE.BufferAttribute(depths, 1))
  geometry.setIndex(indices)

  waterSurface = new THREE.Mesh(
    geometry,
    new THREE.ShaderMaterial({
      uniforms: waterUniforms,
      vertexShader,
      fragmentShader,
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide
    })
  )
  waterSurface.visible = showWater.value
  waterSurface.renderOrder = 1
  scene.add(waterSurface)
}

function addBanks(params, bounds) {
  bankLines = new THREE.Group()
  for (const side of [-1, 1]) {
    const points = []
    for (let i = 0; i <= 240; i += 1) {
      const x = params.length * i / 240
      const bend = 2 * Math.PI * x / params.length
      const center = params.meander * (
        0.64 * Math.sin(bend * 1.25) +
        0.24 * Math.sin(bend * 2.7 + 0.8) +
        0.12 * Math.sin(bend * 4.1 + 1.6)
      )
      const halfWidth = params.channelWidth / 2 *
        (1 + 0.13 * Math.sin(bend * 1.7 + 0.4) + 0.06 * Math.sin(bend * 3.2))
      const z = center + side * halfWidth
      points.push(new THREE.Vector3(
        x - bounds.centerX,
        demoHeight(x, z, params) - bounds.minElevation + 0.08,
        z - bounds.centerY
      ))
    }
    const curve = new THREE.CatmullRomCurve3(points)
    bankLines.add(new THREE.Line(
      new THREE.BufferGeometry().setFromPoints(curve.getPoints(360)),
      new THREE.LineBasicMaterial({ color: 0x597c68, transparent: true, opacity: 0.92 })
    ))
  }
  bankLines.visible = showBanks.value
  scene.add(bankLines)
}

function setInstanceTransform(mesh, index, x, y, z, scale, rotY) {
  const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(0, rotY, 0))
  const s = new THREE.Vector3().setScalar(scale)
  const m = new THREE.Matrix4().compose(new THREE.Vector3(x, y, z), q, s)
  mesh.setMatrixAt(index, m)
}

function addVegetation(params, bounds) {
  vegetationGroup = new THREE.Group()
  const rand = mulberry32(975310)
  const centerX = bounds.centerX
  const centerY = bounds.centerY
  const minElevation = bounds.minElevation

  const treeCount = 36
  const trunkGeometry = new THREE.CylinderGeometry(0.16, 0.26, 1.6, 6)
  trunkGeometry.translate(0, 0.8, 0)
  const canopyGeometry = new THREE.ConeGeometry(1.25, 3.1, 7)
  canopyGeometry.translate(0, 1.35, 0)
  const trunkMaterial = new THREE.MeshStandardMaterial({ color: 0x6a4d33, roughness: 0.9 })
  const canopyMaterial = new THREE.MeshStandardMaterial({ color: 0x4c7a3c, roughness: 0.85 })

  const trunks = new THREE.InstancedMesh(trunkGeometry, trunkMaterial, treeCount)
  const canopies = new THREE.InstancedMesh(canopyGeometry, canopyMaterial, treeCount)
  trunks.castShadow = true
  canopies.castShadow = true

  const rockCount = 40
  const rockGeometry = new THREE.IcosahedronGeometry(0.5, 0)
  const rockMaterial = new THREE.MeshStandardMaterial({ color: 0x8f9a97, roughness: 0.92 })
  const rocks = new THREE.InstancedMesh(rockGeometry, rockMaterial, rockCount)
  rocks.castShadow = true

  const grassCount = 300
  const grassGeometry = new THREE.ConeGeometry(0.14, 0.6, 4)
  grassGeometry.translate(0, 0.3, 0)
  const grassMaterial = new THREE.MeshStandardMaterial({ color: 0x7f9c46, roughness: 0.9 })
  const grass = new THREE.InstancedMesh(grassGeometry, grassMaterial, grassCount)

  const maxAttempts = 3200
  let treeIndex = 0
  let rockIndex = 0
  let grassIndex = 0
  let attempts = 0

  while (treeIndex < treeCount && attempts < maxAttempts) {
    attempts += 1
    const x = rand() * params.length
    const z = -params.width / 2 + rand() * params.width
    const bend = 2 * Math.PI * x / params.length
    const center = params.meander * (
      0.64 * Math.sin(bend * 1.25) +
      0.24 * Math.sin(bend * 2.7 + 0.8) +
      0.12 * Math.sin(bend * 4.1 + 1.6)
    )
    const halfWidth = params.channelWidth / 2 *
      (1 + 0.13 * Math.sin(bend * 1.7 + 0.4) + 0.06 * Math.sin(bend * 3.2))
    const q = Math.abs(z - center) / halfWidth
    if (q < 1.3 || q > 1.8) continue
    const elevation = demoHeight(x, z, params)
    if (elevation < params.waterLevel + 0.35) continue

    const scale = 0.7 + rand() * 0.9
    const rotY = rand() * Math.PI * 2
    setInstanceTransform(trunks, treeIndex, x - centerX, elevation - minElevation, z - centerY, scale, rotY)
    setInstanceTransform(canopies, treeIndex, x - centerX, elevation - minElevation, z - centerY, scale, rotY)
    treeIndex += 1
  }

  attempts = 0
  while (rockIndex < rockCount && attempts < maxAttempts) {
    attempts += 1
    const x = rand() * params.length
    const z = -params.width / 2 + rand() * params.width
    const bend = 2 * Math.PI * x / params.length
    const center = params.meander * (
      0.64 * Math.sin(bend * 1.25) +
      0.24 * Math.sin(bend * 2.7 + 0.8) +
      0.12 * Math.sin(bend * 4.1 + 1.6)
    )
    const halfWidth = params.channelWidth / 2 *
      (1 + 0.13 * Math.sin(bend * 1.7 + 0.4) + 0.06 * Math.sin(bend * 3.2))
    const q = Math.abs(z - center) / halfWidth
    if (q < 1.1) continue
    const elevation = demoHeight(x, z, params)
    if (elevation < params.waterLevel + 0.2) continue

    const scale = 0.3 + rand() * 0.55
    const rotY = rand() * Math.PI * 2
    const q4 = new THREE.Quaternion().setFromEuler(new THREE.Euler(rand() * 0.6, rotY, rand() * 0.6))
    const m = new THREE.Matrix4().compose(
      new THREE.Vector3(x - centerX, elevation - minElevation - 0.12, z - centerY),
      q4,
      new THREE.Vector3(scale * (0.7 + rand() * 0.6), scale * (0.5 + rand() * 0.4), scale * (0.7 + rand() * 0.6))
    )
    rocks.setMatrixAt(rockIndex, m)
    rockIndex += 1
  }

  attempts = 0
  while (grassIndex < grassCount && attempts < maxAttempts) {
    attempts += 1
    const x = rand() * params.length
    const z = -params.width / 2 + rand() * params.width
    const bend = 2 * Math.PI * x / params.length
    const center = params.meander * (
      0.64 * Math.sin(bend * 1.25) +
      0.24 * Math.sin(bend * 2.7 + 0.8) +
      0.12 * Math.sin(bend * 4.1 + 1.6)
    )
    const halfWidth = params.channelWidth / 2 *
      (1 + 0.13 * Math.sin(bend * 1.7 + 0.4) + 0.06 * Math.sin(bend * 3.2))
    const q = Math.abs(z - center) / halfWidth
    if (q < 1.3 || q > 1.9) continue
    const elevation = demoHeight(x, z, params)
    if (elevation < params.waterLevel + 0.25 || elevation > params.waterLevel + 2.8) continue

    const scale = 0.5 + rand() * 0.9
    const rotY = rand() * Math.PI * 2
    setInstanceTransform(grass, grassIndex, x - centerX, elevation - minElevation, z - centerY, scale, rotY)
    grassIndex += 1
  }

  trunks.instanceMatrix.needsUpdate = true
  canopies.instanceMatrix.needsUpdate = true
  rocks.instanceMatrix.needsUpdate = true
  grass.instanceMatrix.needsUpdate = true
  vegetationGroup.add(trunks, canopies, rocks, grass)
  scene.add(vegetationGroup)
}

function makeBuildingTextures() {
  const size = 256
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = size
  const ctx = canvas.getContext('2d')
  ctx.fillStyle = '#c8ccd3'
  ctx.fillRect(0, 0, size, size)

  const emissiveCanvas = document.createElement('canvas')
  emissiveCanvas.width = emissiveCanvas.height = size
  const emissiveCtx = emissiveCanvas.getContext('2d')
  emissiveCtx.fillStyle = '#000000'
  emissiveCtx.fillRect(0, 0, size, size)

  const rand = mulberry32(13579)
  const cols = 6
  const rows = 16
  const cw = size / cols
  const ch = size / rows
  for (let r = 0; r < rows; r += 1) {
    for (let c = 0; c < cols; c += 1) {
      const x = c * cw + cw * 0.18
      const y = r * ch + ch * 0.22
      const ww = cw * 0.64
      const hh = ch * 0.56
      if (rand() < 0.34) {
        const lit = rand() < 0.55 ? '#ffd98a' : '#cfe8ff'
        ctx.fillStyle = lit
        ctx.fillRect(x, y, ww, hh)
        emissiveCtx.fillStyle = lit
        emissiveCtx.fillRect(x, y, ww, hh)
      } else {
        ctx.fillStyle = '#59697a'
        ctx.fillRect(x, y, ww, hh)
      }
    }
  }

  const map = new THREE.CanvasTexture(canvas)
  map.wrapS = map.wrapT = THREE.RepeatWrapping
  map.colorSpace = THREE.SRGBColorSpace
  const emissive = new THREE.CanvasTexture(emissiveCanvas)
  emissive.wrapS = emissive.wrapT = THREE.RepeatWrapping
  return { map, emissive }
}

function addCity(params, bounds) {
  cityGroup = new THREE.Group()
  const rand = mulberry32(246813579)
  const centerX = bounds.centerX
  const centerY = bounds.centerY
  const minElevation = bounds.minElevation

  const tex = makeBuildingTextures()
  const buildingGeometry = new THREE.BoxGeometry(1, 1, 1)
  buildingGeometry.translate(0, 0.5, 0)
  const buildingWindowMaterial = new THREE.MeshStandardMaterial({
    map: tex.map,
    emissiveMap: tex.emissive,
    emissive: 0xffffff,
    emissiveIntensity: 0.5,
    roughness: 0.85,
    metalness: 0.1
  })

  const buildingCount = 130
  const buildings = new THREE.InstancedMesh(buildingGeometry, buildingWindowMaterial, buildingCount)
  buildings.castShadow = true
  buildings.receiveShadow = true

  const color = new THREE.Color()
  const quat = new THREE.Quaternion()
  const euler = new THREE.Euler()
  const scale = new THREE.Vector3()
  const position = new THREE.Vector3()
  const matrix = new THREE.Matrix4()

  let placed = 0
  let attempts = 0
  const maxAttempts = 3200
  while (placed < buildingCount && attempts < maxAttempts) {
    attempts += 1
    const x = rand() * params.length
    const z = -params.width / 2 + rand() * params.width
    const bend = 2 * Math.PI * x / params.length
    const center = params.meander * (
      0.64 * Math.sin(bend * 1.25) +
      0.24 * Math.sin(bend * 2.7 + 0.8) +
      0.12 * Math.sin(bend * 4.1 + 1.6)
    )
    const halfWidth = params.channelWidth / 2 *
      (1 + 0.13 * Math.sin(bend * 1.7 + 0.4) + 0.06 * Math.sin(bend * 3.2))
    const q = Math.abs(z - center) / halfWidth
    if (q < 1.6 || q > 4.6) continue
    const elevation = demoHeight(x, z, params)
    if (elevation < params.waterLevel + 0.8) continue

    const w = 3 + rand() * 4.5
    const d = 3 + rand() * 4.5
    const h = 5 + Math.pow(rand(), 2.2) * 30
    euler.set(0, rand() * Math.PI * 2, 0)
    quat.setFromEuler(euler)
    scale.set(w, h, d)
    position.set(x - centerX, elevation - minElevation, z - centerY)
    matrix.compose(position, quat, scale)
    buildings.setMatrixAt(placed, matrix)

    const tint = 0.7 + rand() * 0.3
    color.setRGB(tint * 0.85, tint * 0.9, tint)
    buildings.setColorAt(placed, color)
    placed += 1
  }

  for (let i = placed; i < buildingCount; i += 1) {
    matrix.makeScale(0, 0, 0)
    buildings.setMatrixAt(i, matrix)
  }
  buildings.instanceMatrix.needsUpdate = true
  if (buildings.instanceColor) buildings.instanceColor.needsUpdate = true

  const towerCount = 18
  const towerGeometry = new THREE.BoxGeometry(1, 1, 1)
  towerGeometry.translate(0, 0.5, 0)
  const towerMaterial = new THREE.MeshStandardMaterial({
    color: 0x5a7d8c,
    roughness: 0.25,
    metalness: 0.75
  })
  const towers = new THREE.InstancedMesh(towerGeometry, towerMaterial, towerCount)
  towers.castShadow = true
  towers.receiveShadow = true

  let towerPlaced = 0
  attempts = 0
  while (towerPlaced < towerCount && attempts < maxAttempts) {
    attempts += 1
    const x = rand() * params.length
    const z = -params.width / 2 + rand() * params.width
    const bend = 2 * Math.PI * x / params.length
    const center = params.meander * (
      0.64 * Math.sin(bend * 1.25) +
      0.24 * Math.sin(bend * 2.7 + 0.8) +
      0.12 * Math.sin(bend * 4.1 + 1.6)
    )
    const halfWidth = params.channelWidth / 2 *
      (1 + 0.13 * Math.sin(bend * 1.7 + 0.4) + 0.06 * Math.sin(bend * 3.2))
    const q = Math.abs(z - center) / halfWidth
    if (q < 1.8 || q > 4.4) continue
    const elevation = demoHeight(x, z, params)
    if (elevation < params.waterLevel + 0.8) continue

    const w = 4 + rand() * 3
    const d = 4 + rand() * 3
    const h = 20 + rand() * 25
    euler.set(0, rand() * Math.PI * 2, 0)
    quat.setFromEuler(euler)
    scale.set(w, h, d)
    position.set(x - centerX, elevation - minElevation, z - centerY)
    matrix.compose(position, quat, scale)
    towers.setMatrixAt(towerPlaced, matrix)

    const tint = 0.75 + rand() * 0.25
    color.setRGB(tint * 0.68, tint * 0.85, tint)
    towers.setColorAt(towerPlaced, color)
    towerPlaced += 1
  }
  for (let i = towerPlaced; i < towerCount; i += 1) {
    matrix.makeScale(0, 0, 0)
    towers.setMatrixAt(i, matrix)
  }
  towers.instanceMatrix.needsUpdate = true
  if (towers.instanceColor) towers.instanceColor.needsUpdate = true

  cityGroup.add(buildings, towers)
  scene.add(cityGroup)
}

function addRiverbed(params, bounds) {
  bedGroup = new THREE.Group()
  const rand = mulberry32(11223344)
  const centerX = bounds.centerX
  const centerY = bounds.centerY
  const minElevation = bounds.minElevation

  const pebbleCount = 150
  const pebbleGeometry = new THREE.IcosahedronGeometry(0.32, 0)
  const pebbleMaterial = new THREE.MeshStandardMaterial({ color: 0x8a8378, roughness: 0.85, metalness: 0 })
  const pebbles = new THREE.InstancedMesh(pebbleGeometry, pebbleMaterial, pebbleCount)
  pebbles.receiveShadow = true

  const color = new THREE.Color()
  const quat = new THREE.Quaternion()
  const euler = new THREE.Euler()
  const scale = new THREE.Vector3()
  const position = new THREE.Vector3()
  const matrix = new THREE.Matrix4()

  let placed = 0
  let attempts = 0
  const maxAttempts = 3000
  while (placed < pebbleCount && attempts < maxAttempts) {
    attempts += 1
    const x = rand() * params.length
    const z = -params.width / 2 + rand() * params.width
    const bend = 2 * Math.PI * x / params.length
    const center = params.meander * (
      0.64 * Math.sin(bend * 1.25) +
      0.24 * Math.sin(bend * 2.7 + 0.8) +
      0.12 * Math.sin(bend * 4.1 + 1.6)
    )
    const halfWidth = params.channelWidth / 2 *
      (1 + 0.13 * Math.sin(bend * 1.7 + 0.4) + 0.06 * Math.sin(bend * 3.2))
    const q = Math.abs(z - center) / halfWidth
    if (q < 0.35 || q > 0.92) continue
    const elevation = demoHeight(x, z, params)
    if (elevation > params.waterLevel - 0.15) continue

    const s = 0.18 + rand() * 0.4
    euler.set(rand() * 0.6, rand() * Math.PI * 2, rand() * 0.6)
    quat.setFromEuler(euler)
    scale.set(s, s * 0.55, s)
    position.set(x - centerX, elevation - minElevation + s * 0.12, z - centerY)
    matrix.compose(position, quat, scale)
    pebbles.setMatrixAt(placed, matrix)

    const tint = 0.6 + rand() * 0.4
    color.setRGB(tint * 0.52, tint * 0.5, tint * 0.46)
    pebbles.setColorAt(placed, color)
    placed += 1
  }
  for (let i = placed; i < pebbleCount; i += 1) {
    matrix.makeScale(0, 0, 0)
    pebbles.setMatrixAt(i, matrix)
  }
  pebbles.instanceMatrix.needsUpdate = true
  if (pebbles.instanceColor) pebbles.instanceColor.needsUpdate = true
  bedGroup.add(pebbles)
  scene.add(bedGroup)
}

function addUrban(params, bounds) {
  urbanGroup = new THREE.Group()
  const centerX = bounds.centerX
  const centerY = bounds.centerY
  const minElevation = bounds.minElevation

  // 1) 滨水道路（两岸各一条，沿河道弯曲）
  const roadSegments = 240
  const roadMaterial = new THREE.MeshStandardMaterial({ color: 0x4a4f55, roughness: 0.92, metalness: 0 })
  for (const side of [-1, 1]) {
    const positions = new Float32Array((roadSegments + 1) * 2 * 3)
    const indices = []
    for (let i = 0; i <= roadSegments; i += 1) {
      const x = params.length * i / roadSegments
      const bend = 2 * Math.PI * x / params.length
      const center = params.meander * (
        0.64 * Math.sin(bend * 1.25) +
        0.24 * Math.sin(bend * 2.7 + 0.8) +
        0.12 * Math.sin(bend * 4.1 + 1.6)
      )
      const halfWidth = params.channelWidth / 2 *
        (1 + 0.13 * Math.sin(bend * 1.7 + 0.4) + 0.06 * Math.sin(bend * 3.2))
      const roadCenterZ = center + side * halfWidth * 1.3
      for (let e = 0; e < 2; e += 1) {
        const z = roadCenterZ + (e === 0 ? -1.8 : 1.8)
        const y = demoHeight(x, z, params) - minElevation + 0.05
        const offset = (i * 2 + e) * 3
        positions[offset] = x - centerX
        positions[offset + 1] = y
        positions[offset + 2] = z - centerY
      }
      if (i < roadSegments) {
        const a = i * 2
        const b = a + 2
        indices.push(a, b, a + 1, b, b + 1, a + 1)
      }
    }
    const geo = new THREE.BufferGeometry()
    geo.setAttribute('position', new THREE.BufferAttribute(positions, 3))
    geo.setIndex(indices)
    geo.computeVertexNormals()
    const road = new THREE.Mesh(geo, roadMaterial)
    road.receiveShadow = true
    urbanGroup.add(road)
  }

  // 2) 路灯（沿路交替布置，带发光灯头）
  const lightCount = 24
  const poleGeometry = new THREE.CylinderGeometry(0.12, 0.16, 5, 6)
  poleGeometry.translate(0, 2.5, 0)
  const poleMaterial = new THREE.MeshStandardMaterial({ color: 0x50555b, roughness: 0.5, metalness: 0.6 })
  const lampGeometry = new THREE.SphereGeometry(0.42, 8, 6)
  lampGeometry.translate(0, 5.2, 0)
  lampMaterial = new THREE.MeshStandardMaterial({
    color: 0xffe9b0, emissive: 0xffd27a, emissiveIntensity: 1.8, roughness: 0.4
  })
  const poles = new THREE.InstancedMesh(poleGeometry, poleMaterial, lightCount)
  const lamps = new THREE.InstancedMesh(lampGeometry, lampMaterial, lightCount)

  const m = new THREE.Matrix4()
  const v = new THREE.Vector3()
  const s = new THREE.Vector3()
  const qid = new THREE.Quaternion()
  for (let i = 0; i < lightCount; i += 1) {
    const x = params.length * (0.08 + 0.84 * (i / (lightCount - 1)))
    const bend = 2 * Math.PI * x / params.length
    const center = params.meander * (
      0.64 * Math.sin(bend * 1.25) +
      0.24 * Math.sin(bend * 2.7 + 0.8) +
      0.12 * Math.sin(bend * 4.1 + 1.6)
    )
    const halfWidth = params.channelWidth / 2 *
      (1 + 0.13 * Math.sin(bend * 1.7 + 0.4) + 0.06 * Math.sin(bend * 3.2))
    const side = i % 2 === 0 ? -1 : 1
    const z = center + side * halfWidth * 1.3
    const y = demoHeight(x, z, params) - minElevation
    v.set(x - centerX, y, z - centerY)
    qid.identity()
    s.setScalar(0.8 + ((i * 37) % 10) / 25)
    m.compose(v, qid, s)
    poles.setMatrixAt(i, m)
    lamps.setMatrixAt(i, m)
  }
  poles.instanceMatrix.needsUpdate = true
  lamps.instanceMatrix.needsUpdate = true
  urbanGroup.add(poles, lamps)

  // 3) 跨河桥（两座）
  const bridgeXs = [55, 145]
  const deckMaterial = new THREE.MeshStandardMaterial({ color: 0x878c94, roughness: 0.7, metalness: 0.2 })
  const pierMaterial = new THREE.MeshStandardMaterial({ color: 0x767b82, roughness: 0.8, metalness: 0 })
  const railMaterial = new THREE.MeshStandardMaterial({ color: 0x63686f, roughness: 0.7, metalness: 0.3 })
  for (const bx of bridgeXs) {
    const bend = 2 * Math.PI * bx / params.length
    const center = params.meander * (
      0.64 * Math.sin(bend * 1.25) +
      0.24 * Math.sin(bend * 2.7 + 0.8) +
      0.12 * Math.sin(bend * 4.1 + 1.6)
    )
    const halfWidth = params.channelWidth / 2 *
      (1 + 0.13 * Math.sin(bend * 1.7 + 0.4) + 0.06 * Math.sin(bend * 3.2))
    const deckY = params.waterLevel - minElevation + 3.6

    const deck = new THREE.Mesh(new THREE.BoxGeometry(5, 0.5, params.width + 12), deckMaterial)
    deck.position.set(bx - centerX, deckY, -centerY)
    deck.castShadow = true
    deck.receiveShadow = true
    urbanGroup.add(deck)

    for (const rx of [-2.2, 2.2]) {
      const rail = new THREE.Mesh(new THREE.BoxGeometry(0.22, 1.0, params.width + 12), railMaterial)
      rail.position.set(bx - centerX + rx, deckY + 0.75, -centerY)
      rail.castShadow = true
      urbanGroup.add(rail)
    }

    for (const off of [-0.5, 0, 0.5]) {
      const pz = center + off * halfWidth * 2
      const bedY = demoHeight(bx, pz, params) - minElevation
      const pierH = Math.max(0.6, deckY - bedY)
      const pier = new THREE.Mesh(new THREE.CylinderGeometry(0.5, 0.62, pierH, 8), pierMaterial)
      pier.position.set(bx - centerX, bedY + pierH / 2, pz - centerY)
      pier.castShadow = true
      pier.receiveShadow = true
      urbanGroup.add(pier)
    }
  }

  scene.add(urbanGroup)
}

function placeObject(type, point) {
  if (!userGroup) return
  const base = (color, extra = {}) => new THREE.MeshStandardMaterial({ color, roughness: 0.9, metalness: 0, ...extra })
  const pos = point.clone()
  const p = appliedParams.value
  if (p) {
    const waterY = p.waterLevel - sceneStats.value.minElevation
    if (pos.y < waterY) pos.y = waterY + 0.3
  }

  let object
  let lift = 0
  if (type === 'tree') {
    object = new THREE.Group()
    const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.35, 0.5, 3.2, 6), base(0x6a4d33))
    trunk.position.y = 1.6
    const canopy = new THREE.Mesh(new THREE.ConeGeometry(2.6, 6.2, 7), base(0x4c7a3c))
    canopy.position.y = 5.6
    object.add(trunk, canopy)
    object.scale.setScalar(1.1 + Math.random() * 0.7)
  } else if (type === 'building') {
    const h = 10 + Math.random() * 22
    const geo = new THREE.BoxGeometry(6, h, 6)
    geo.translate(0, h / 2, 0)
    object = new THREE.Mesh(geo, base(0x8a94a0, { roughness: 0.7 }))
  } else if (type === 'light') {
    object = new THREE.Group()
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.18, 6, 6), base(0x50555b, { metalness: 0.6, roughness: 0.4 }))
    pole.position.y = 3
    const lamp = new THREE.Mesh(new THREE.SphereGeometry(0.5, 8, 6), new THREE.MeshStandardMaterial({ color: 0xffe9b0, emissive: 0xffd27a, emissiveIntensity: 1.8, roughness: 0.4 }))
    lamp.position.y = 6.3
    object.add(pole, lamp)
  } else {
    object = new THREE.Mesh(new THREE.IcosahedronGeometry(1.0, 0), base(0x8f9a97))
    const sc = 0.9 + Math.random() * 1.2
    object.scale.setScalar(sc)
    lift = 0.4 * sc
  }
  object.position.copy(pos)
  object.position.y += lift
  object.traverse((o) => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true } })
  userGroup.add(object)
}

function disposePlaced(obj) {
  obj.traverse((o) => {
    o.geometry?.dispose()
    if (Array.isArray(o.material)) o.material.forEach((m) => m.dispose())
    else o.material?.dispose()
  })
}

function undoPlacement() {
  if (!userGroup || !userGroup.children.length) return
  const last = userGroup.children[userGroup.children.length - 1]
  userGroup.remove(last)
  disposePlaced(last)
}

function clearPlacements() {
  if (!userGroup) return
  while (userGroup.children.length) {
    const o = userGroup.children[userGroup.children.length - 1]
    userGroup.remove(o)
    disposePlaced(o)
  }
}

function togglePlacement() {
  placementMode.value = !placementMode.value
  if (placementMode.value) {
    annotationMode.value = false
    selectedPoint.value = null
  }
}

function toggleAnnotation() {
  annotationMode.value = !annotationMode.value
  if (annotationMode.value) {
    placementMode.value = false
    selectedPoint.value = null
  }
}

function makeGlowTexture() {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 64
  const ctx = canvas.getContext('2d')
  const g = ctx.createRadialGradient(32, 32, 0, 32, 32, 32)
  g.addColorStop(0, 'rgba(255, 250, 220, 1)')
  g.addColorStop(0.35, 'rgba(255, 240, 180, 0.55)')
  g.addColorStop(1, 'rgba(255, 240, 180, 0)')
  ctx.fillStyle = g
  ctx.fillRect(0, 0, 64, 64)
  return new THREE.CanvasTexture(canvas)
}

function addFireflies(params, bounds) {
  const count = 70
  const positions = new Float32Array(count * 3)
  const phases = new Float32Array(count)
  const rand = mulberry32(424242)
  for (let i = 0; i < count; i += 1) {
    const sx = rand() * params.length
    const sz = -params.width / 2 + rand() * params.width
    positions[i * 3] = sx - bounds.centerX
    positions[i * 3 + 1] = demoHeight(sx, sz, params) - bounds.minElevation + 1.5 + rand() * 5
    positions[i * 3 + 2] = sz - bounds.centerY
    phases[i] = rand() * Math.PI * 2
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3))
  const span = Math.max(bounds.length, bounds.width, 20)
  fireflies = new THREE.Points(geometry, new THREE.PointsMaterial({
    map: makeGlowTexture(),
    color: 0xffe9a0,
    size: span * 0.009,
    transparent: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    sizeAttenuation: true
  }))
  fireflies.userData.phases = phases
  fireflies.userData.base = positions.slice()
  fireflies.visible = timeOfDay.value === 'dusk' || timeOfDay.value === 'night'
  scene.add(fireflies)
}

function addMist(params, bounds) {
  mistGroup = new THREE.Group()
  const rand = mulberry32(555666)
  const texture = makeGlowTexture()
  const waterY = params.waterLevel - bounds.minElevation
  for (let i = 0; i < 16; i += 1) {
    const sx = rand() * params.length
    const c = channelCenter(sx, params)
    const z = c + (rand() - 0.5) * params.channelWidth * 0.9
    const material = new THREE.SpriteMaterial({
      map: texture,
      color: 0xeaf4f8,
      transparent: true,
      opacity: 0.12 + rand() * 0.08,
      depthWrite: false,
      blending: THREE.NormalBlending
    })
    const sprite = new THREE.Sprite(material)
    const size = 16 + rand() * 24
    sprite.position.set(sx - bounds.centerX, waterY + 0.8, z - bounds.centerY)
    sprite.scale.set(size, size * 0.5, 1)
    sprite.userData.baseX = sx - bounds.centerX
    sprite.userData.baseZ = z - bounds.centerY
    sprite.userData.phase = rand() * Math.PI * 2
    sprite.userData.baseOpacity = 0.12 + rand() * 0.08
    mistGroup.add(sprite)
  }
  scene.add(mistGroup)
}

function toggleFlyMode() {
  if (flyMode.value) {
    flyMode.value = false
    controls.enabled = true
    pointerControls?.unlock()
    return
  }
  if (!pointerControls) {
    pointerControls = new PointerLockControls(camera, renderer.domElement)
    pointerControls.addEventListener('lock', () => {
      flyMode.value = true
      controls.enabled = false
    })
    pointerControls.addEventListener('unlock', () => {
      flyMode.value = false
      controls.enabled = true
    })
  }
  flythroughActive = false
  placementMode.value = false
  annotationMode.value = false
  flyVelocity.set(0, 0, 0)
  controls.enabled = false
  pointerControls.lock()
}

function updateFly(dt) {
  if (!camera) return
  const forward = new THREE.Vector3()
  camera.getWorldDirection(forward)
  const right = new THREE.Vector3().crossVectors(forward, camera.up).normalize()

  const wish = new THREE.Vector3()
  if (flyKeys.KeyW || flyKeys.ArrowUp) wish.add(forward)
  if (flyKeys.KeyS || flyKeys.ArrowDown) wish.sub(forward)
  if (flyKeys.KeyA || flyKeys.ArrowLeft) wish.sub(right)
  if (flyKeys.KeyD || flyKeys.ArrowRight) wish.add(right)
  if (flyKeys.Space || flyKeys.KeyR) wish.y += 1
  if (flyKeys.ShiftLeft || flyKeys.KeyF) wish.y -= 1

  if (wish.lengthSq() > 0) wish.normalize().multiplyScalar(48)
  flyVelocity.lerp(wish, 1 - Math.exp(-7 * dt))
  camera.position.addScaledVector(flyVelocity, dt)
}

function startFlythrough() {
  const p = appliedParams.value
  const b = sceneStats.value
  if (!p || !b.length) return
  const points = []
  const steps = 140
  const waterY = p.waterLevel - b.minElevation
  for (let i = 0; i <= steps; i += 1) {
    const t = i / steps
    const x = p.length * t
    const z = channelCenter(x, p)
    const terrainY = demoHeight(x, z, p) - b.minElevation
    const h = 8 + 26 * Math.abs(Math.cos(Math.PI * t))
    const dip = Math.min(1, Math.exp(-Math.pow((x - 55) / 9, 2)) + Math.exp(-Math.pow((x - 145) / 9, 2)))
    const y = (terrainY + h) * (1 - dip) + (waterY + 1.7) * dip
    points.push(new THREE.Vector3(x - b.length / 2, y, z))
  }
  flythroughCurve = new THREE.CatmullRomCurve3(points)
  flythroughT = 0
  flythroughActive = true
  flyMode.value = false
  placementMode.value = false
  annotationMode.value = false
  pointerControls?.unlock()
  controls.enabled = false
}

function updateFlythrough(dt) {
  if (!flythroughCurve) return
  flythroughT += dt / 30
  if (flythroughT >= 1) {
    flythroughActive = false
    controls.enabled = true
    return
  }
  const pos = flythroughCurve.getPointAt(flythroughT)
  const look = flythroughCurve.getPointAt(Math.min(1, flythroughT + 0.015))
  camera.position.copy(pos)
  camera.lookAt(look)
  controls.target.copy(look)
  controls.update()
}

function updateFireflies(t) {
  if (!fireflies || !fireflies.visible) return
  const pos = fireflies.geometry.attributes.position
  const phases = fireflies.userData.phases
  const base = fireflies.userData.base
  for (let i = 0; i < phases.length; i += 1) {
    pos.array[i * 3] = base[i * 3] + Math.cos(t * 0.5 + phases[i]) * 0.9
    pos.array[i * 3 + 1] = base[i * 3 + 1] + Math.sin(t * 0.8 + phases[i]) * 1.6
    pos.array[i * 3 + 2] = base[i * 3 + 2] + Math.sin(t * 0.4 + phases[i] * 1.7) * 0.9
  }
  pos.needsUpdate = true
}

function updateMist(t) {
  if (!mistGroup) return
  for (const s of mistGroup.children) {
    s.position.x = s.userData.baseX + Math.cos(t * 0.25 + s.userData.phase) * 3
    s.position.z = s.userData.baseZ + Math.sin(t * 0.2 + s.userData.phase) * 3
    s.material.opacity = s.userData.baseOpacity + 0.04 * Math.sin(t * 0.5 + s.userData.phase)
  }
}

function makeRainTexture() {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 64
  const ctx = canvas.getContext('2d')
  const g = ctx.createLinearGradient(0, 0, 0, 64)
  g.addColorStop(0, 'rgba(190, 215, 235, 0)')
  g.addColorStop(0.5, 'rgba(190, 215, 235, 0.95)')
  g.addColorStop(1, 'rgba(190, 215, 235, 0)')
  ctx.fillStyle = g
  ctx.fillRect(30, 0, 5, 64)
  return new THREE.CanvasTexture(canvas)
}

function addWeather(params, bounds) {
  weatherGroup = new THREE.Group()
  const span = Math.max(bounds.length, bounds.width, 20)
  const rangeX = bounds.length * 1.5
  const rangeZ = bounds.width * 1.5
  const topY = span * 1.4
  const rand = mulberry32(778899)

  const rainCount = 1600
  const rainPos = new Float32Array(rainCount * 3)
  const rainSpeed = new Float32Array(rainCount)
  for (let i = 0; i < rainCount; i += 1) {
    rainPos[i * 3] = (rand() - 0.5) * rangeX
    rainPos[i * 3 + 1] = rand() * topY
    rainPos[i * 3 + 2] = (rand() - 0.5) * rangeZ
    rainSpeed[i] = 45 + rand() * 25
  }
  const rainGeo = new THREE.BufferGeometry()
  rainGeo.setAttribute('position', new THREE.BufferAttribute(rainPos, 3))
  rain = new THREE.Points(rainGeo, new THREE.PointsMaterial({
    map: makeRainTexture(),
    color: 0xbfd4e8,
    size: span * 0.025,
    transparent: true,
    opacity: 0.5,
    depthWrite: false,
    sizeAttenuation: true
  }))
  rain.userData.speeds = rainSpeed
  rain.userData.count = rainCount
  rain.userData.topY = topY
  rain.userData.rangeX = rangeX
  rain.userData.rangeZ = rangeZ
  rain.frustumCulled = false

  const snowCount = 700
  const snowPos = new Float32Array(snowCount * 3)
  const snowPhase = new Float32Array(snowCount)
  for (let i = 0; i < snowCount; i += 1) {
    snowPos[i * 3] = (rand() - 0.5) * rangeX
    snowPos[i * 3 + 1] = rand() * topY
    snowPos[i * 3 + 2] = (rand() - 0.5) * rangeZ
    snowPhase[i] = rand() * Math.PI * 2
  }
  const snowGeo = new THREE.BufferGeometry()
  snowGeo.setAttribute('position', new THREE.BufferAttribute(snowPos, 3))
  snow = new THREE.Points(snowGeo, new THREE.PointsMaterial({
    map: makeGlowTexture(),
    color: 0xffffff,
    size: span * 0.02,
    transparent: true,
    opacity: 0.85,
    depthWrite: false,
    sizeAttenuation: true
  }))
  snow.userData.phases = snowPhase
  snow.userData.count = snowCount
  snow.userData.topY = topY
  snow.userData.rangeX = rangeX
  snow.userData.rangeZ = rangeZ
  snow.userData.base = snowPos.slice()
  snow.frustumCulled = false

  weatherGroup.add(rain, snow)
  scene.add(weatherGroup)
  applyWeatherVisibility()
}

function updateWeather(dt) {
  if (!rain || !snow) return
  const t = performance.now() / 1000

  if (weatherMode.value === 'rain' && rain.visible) {
    const pos = rain.geometry.attributes.position
    const speeds = rain.userData.speeds
    for (let i = 0; i < rain.userData.count; i += 1) {
      pos.array[i * 3 + 1] -= speeds[i] * dt
      pos.array[i * 3] += 1.6 * dt
      if (pos.array[i * 3 + 1] < -0.5) {
        pos.array[i * 3 + 1] = rain.userData.topY
        pos.array[i * 3] = (Math.random() - 0.5) * rain.userData.rangeX
        pos.array[i * 3 + 2] = (Math.random() - 0.5) * rain.userData.rangeZ
      }
    }
    pos.needsUpdate = true
  }

  if (weatherMode.value === 'snow' && snow.visible) {
    const pos = snow.geometry.attributes.position
    const phases = snow.userData.phases
    const base = snow.userData.base
    for (let i = 0; i < snow.userData.count; i += 1) {
      pos.array[i * 3 + 1] -= 3.5 * dt
      pos.array[i * 3] = base[i * 3] + Math.sin(t * 1.4 + phases[i]) * 1.2
      pos.array[i * 3 + 2] = base[i * 3 + 2] + Math.cos(t * 1.1 + phases[i]) * 1.0
      if (pos.array[i * 3 + 1] < -0.5) {
        pos.array[i * 3 + 1] = snow.userData.topY
        base[i * 3] = (Math.random() - 0.5) * snow.userData.rangeX
        base[i * 3 + 2] = (Math.random() - 0.5) * snow.userData.rangeZ
      }
    }
    pos.needsUpdate = true
  }
}

function applyWeatherVisibility() {
  if (rain) rain.visible = weatherMode.value === 'rain'
  if (snow) snow.visible = weatherMode.value === 'snow'
}

function setWeather(name) {
  weatherMode.value = name
  applyWeatherVisibility()
}

function makeLabelTexture(text, type = 'custom') {
  const cfg = ANNOTATION_TYPES[type] || ANNOTATION_TYPES.custom
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d')
  const font = 'bold 24px "Microsoft YaHei", sans-serif'
  const fullText = `${cfg.icon} ${text}`
  ctx.font = font
  const pad = 16
  const tw = Math.max(28, ctx.measureText(fullText).width)
  const w = Math.ceil(tw + pad * 2)
  const h = 42
  canvas.width = w
  canvas.height = h + 10
  const r = h / 2
  const pill = () => {
    ctx.beginPath()
    if (ctx.roundRect) ctx.roundRect(0, 0, w, h, r)
    else ctx.rect(0, 0, w, h)
  }
  pill()
  ctx.fillStyle = cfg.color
  ctx.fill()
  ctx.lineWidth = 2
  ctx.strokeStyle = 'rgba(255,255,255,0.9)'
  ctx.stroke()
  ctx.beginPath()
  ctx.moveTo(w / 2 - 7, h)
  ctx.lineTo(w / 2 + 7, h)
  ctx.lineTo(w / 2, h + 9)
  ctx.closePath()
  ctx.fillStyle = cfg.color
  ctx.fill()
  ctx.fillStyle = '#ffffff'
  ctx.font = font
  ctx.textBaseline = 'middle'
  ctx.textAlign = 'center'
  ctx.fillText(fullText, w / 2, h / 2 + 1)
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  return { texture, aspect: w / (h + 10) }
}

function createAnnotation(text, point, type = 'custom') {
  if (!annotationGroup) return
  const cfg = ANNOTATION_TYPES[type] || ANNOTATION_TYPES.custom
  const span = Math.max(sceneStats.value.length, sceneStats.value.width, 20)
  const labelH = Math.min(16, Math.max(4.5, span * 0.045))
  const id = `a${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`

  const anchor = new THREE.Mesh(
    new THREE.SphereGeometry(labelH * 0.13, 12, 10),
    new THREE.MeshBasicMaterial({ color: cfg.color })
  )
  anchor.position.copy(point)
  anchor.renderOrder = 9
  anchor.userData.id = id
  annotationGroup.add(anchor)

  const { texture, aspect } = makeLabelTexture(text, type)
  const material = new THREE.SpriteMaterial({ map: texture, transparent: true, depthTest: false, depthWrite: false })
  const sprite = new THREE.Sprite(material)
  sprite.scale.set(aspect * labelH, labelH, 1)
  sprite.position.copy(point)
  sprite.position.y += labelH * 0.5
  sprite.renderOrder = 10
  sprite.userData.id = id
  annotationGroup.add(sprite)

  annotations.value.push({ id, type, text, x: point.x.toFixed(1), y: point.y.toFixed(1), z: point.z.toFixed(1) })
}

function placeAnnotation(point) {
  const cfg = ANNOTATION_TYPES[annotationType.value] || ANNOTATION_TYPES.custom
  const text = annotationText.value.trim() || cfg.label
  createAnnotation(text, point, annotationType.value)
}

function channelCenter(x, p) {
  const bend = 2 * Math.PI * x / p.length
  return p.meander * (
    0.64 * Math.sin(bend * 1.25) +
    0.24 * Math.sin(bend * 2.7 + 0.8) +
    0.12 * Math.sin(bend * 4.1 + 1.6)
  )
}

function autoAnnotate() {
  if (!annotationGroup) return
  annotations.value.slice().forEach((a) => deleteAnnotation(a.id))

  if (sceneMode.value === 'heightmap' && imageRiverData) {
    autoAnnotateImage()
    return
  }
  if (!appliedParams.value) return

  const p = appliedParams.value
  const b = sceneStats.value
  const centerX = b.length / 2
  const minElev = b.minElevation
  const toPoint = (x, z, elev) => new THREE.Vector3(x - centerX, elev - minElev, z)

  let deep = null
  let shoal = null
  for (let x = 0; x <= p.length; x += 1) {
    for (let z = -p.width / 2; z <= p.width / 2; z += 0.8) {
      const elev = demoHeight(x, z, p)
      const depth = p.waterLevel - elev
      if (!deep || depth > deep.depth) deep = { x, z, depth, elev }
      if (depth > 0.05 && (!shoal || depth < shoal.depth)) shoal = { x, z, depth, elev }
    }
  }

  const peaks = []
  let prev = channelCenter(0, p)
  for (let x = 1; x < p.length; x += 1) {
    const cur = channelCenter(x, p)
    const next = channelCenter(x + 1, p)
    if (Math.abs(cur) >= Math.abs(prev) && Math.abs(cur) >= Math.abs(next) && Math.abs(cur) > 1.5) {
      peaks.push({ x, z: cur })
    }
    prev = cur
  }
  peaks.sort((a, b) => Math.abs(b.z) - Math.abs(a.z))
  const bends = peaks.slice(0, 3)

  const list = []
  if (deep) list.push({ text: `深水区 ${deep.depth.toFixed(1)}m`, type: 'depth', point: toPoint(deep.x, deep.z, deep.elev) })
  if (shoal) list.push({ text: '浅滩', type: 'shoal', point: toPoint(shoal.x, shoal.z, shoal.elev) })
  const bridgeXs = [55, 145]
  bridgeXs.forEach((bx, i) => {
    const c = channelCenter(bx, p)
    list.push({ text: `${i + 1}号桥`, type: 'bridge', point: toPoint(bx, c, demoHeight(bx, c, p)) })
  })
  bends.forEach((bd) => {
    list.push({ text: '弯道', type: 'bend', point: toPoint(bd.x, bd.z, demoHeight(bd.x, bd.z, p)) })
  })
  list.push({ text: '上游', type: 'upstream', point: toPoint(0, channelCenter(0, p), demoHeight(0, channelCenter(0, p), p)) })
  list.push({ text: '下游', type: 'downstream', point: toPoint(p.length, channelCenter(p.length, p), demoHeight(p.length, channelCenter(p.length, p), p)) })

  list.forEach((it) => createAnnotation(it.text, it.point, it.type))
}

function autoAnnotateImage() {
  const { grid, size, maskArr, heightArr } = imageRiverData
  const half = size / 2
  const worldX = (gx) => (gx / (grid - 1) - 0.5) * size
  const worldZ = (gy) => (gy / (grid - 1) - 0.5) * size
  const toPoint = (gx, gy) => new THREE.Vector3(worldX(gx), heightArr[gy * grid + gx], worldZ(gy))

  // 收集水域单元（保证每个标注都真实落在河上）
  const waterCells = []
  let minGx = grid
  let maxGx = 0
  let minGy = grid
  let maxGy = 0
  let sumX = 0
  let sumY = 0
  for (let gy = 0; gy < grid; gy += 1) {
    for (let gx = 0; gx < grid; gx += 1) {
      if (maskArr[gy * grid + gx] > 0.5) {
        waterCells.push({ gx, gy })
        minGx = Math.min(minGx, gx)
        maxGx = Math.max(maxGx, gx)
        minGy = Math.min(minGy, gy)
        maxGy = Math.max(maxGy, gy)
        sumX += gx
        sumY += gy
      }
    }
  }
  if (waterCells.length < 20) return
  const cx = sumX / waterCells.length
  const cy = sumY / waterCells.length
  const spanX = maxGx - minGx
  const spanY = maxGy - minGy
  const list = []

  // 主河道：离水域质心最近的水域单元
  let main = waterCells[0]
  let bestD = Infinity
  for (const c of waterCells) {
    const d = (c.gx - cx) * (c.gx - cx) + (c.gy - cy) * (c.gy - cy)
    if (d < bestD) { bestD = d; main = c }
  }
  list.push({ text: '主河道', type: 'depth', point: toPoint(main.gx, main.gy) })

  // 上游/下游：主轴方向上最远端的两个水域单元
  let up = waterCells[0]
  let down = waterCells[0]
  for (const c of waterCells) {
    if (spanX >= spanY) {
      if (c.gx < up.gx) up = c
      if (c.gx > down.gx) down = c
    } else {
      if (c.gy < up.gy) up = c
      if (c.gy > down.gy) down = c
    }
  }
  list.push({ text: '上游', type: 'upstream', point: toPoint(up.gx, up.gy) })
  list.push({ text: '下游', type: 'downstream', point: toPoint(down.gx, down.gy) })

  // 浅滩：水域边缘过渡带
  let shoal = null
  outer:
  for (let gy = minGy; gy <= maxGy; gy += 1) {
    for (let gx = minGx; gx <= maxGx; gx += 1) {
      const m = maskArr[gy * grid + gx]
      if (m > 0.25 && m < 0.7) {
        shoal = { gx, gy }
        break outer
      }
    }
  }
  if (shoal) list.push({ text: '浅滩', type: 'shoal', point: toPoint(shoal.gx, shoal.gy) })

  // 弯道：主轴中心线平滑后的拐点（方向反转处）
  const bends = []
  const scanCenters = (major) => {
    const centers = []
    for (let k = major ? minGx : minGy; k <= (major ? maxGx : maxGy); k += 1) {
      let s = 0
      let c = 0
      if (major) {
        for (let gy = minGy; gy <= maxGy; gy += 1) {
          if (maskArr[gy * grid + k] > 0.5) { s += gy; c += 1 }
        }
        if (c) centers.push({ gx: k, gy: s / c })
      } else {
        for (let gx = minGx; gx <= maxGx; gx += 1) {
          if (maskArr[k * grid + gx] > 0.5) { s += gx; c += 1 }
        }
        if (c) centers.push({ gy: k, gx: s / c })
      }
    }
    // 3 点滑动平均平滑
    const sm = centers.map((c, i) => {
      let s = 0
      let n = 0
      for (let j = Math.max(0, i - 3); j <= Math.min(centers.length - 1, i + 3); j += 1) {
        s += major ? centers[j].gy : centers[j].gx
        n += 1
      }
      return { gx: c.gx, gy: c.gy, val: s / n }
    })
    for (let i = 1; i < sm.length - 1; i += 1) {
      const d1 = sm[i].val - sm[i - 1].val
      const d2 = sm[i + 1].val - sm[i].val
      const amp = Math.abs(sm[i].val - (sm[i - 1].val + sm[i + 1].val) / 2)
      if (d1 * d2 < 0 && amp > 1.5) bends.push({ gx: sm[i].gx, gy: sm[i].gy, amp })
    }
  }
  scanCenters(spanX >= spanY)
  bends.sort((a, b) => b.amp - a.amp)
  bends.slice(0, 3).forEach((b) => list.push({ text: '弯道', type: 'bend', point: toPoint(b.gx, b.gy) }))

  // 桥：道路跨河处（浮在桥面高度）
  imageBridgePoints.slice(0, 4).forEach((bp, i) => {
    const gx = Math.max(0, Math.min(grid - 1, Math.round((bp.x + half) / size * (grid - 1))))
    const gy = Math.max(0, Math.min(grid - 1, Math.round((bp.z + half) / size * (grid - 1))))
    list.push({ text: `${i + 1}号桥`, type: 'bridge', point: new THREE.Vector3(worldX(gx), 4.2, worldZ(gy)) })
  })

  list.forEach((it) => createAnnotation(it.text, it.point, it.type))
}

function deleteAnnotation(id) {
  if (!annotationGroup) return
  const toRemove = annotationGroup.children.filter((c) => c.userData?.id === id)
  toRemove.forEach((child) => {
    annotationGroup.remove(child)
    child.material?.map?.dispose()
    child.material?.dispose()
    child.geometry?.dispose()
  })
  annotations.value = annotations.value.filter((a) => a.id !== id)
}

const TIME_MODES = {
  day: {
    skyTop: 0x5aa7e0, skyMid: 0xa8d9ee, skyHorizon: 0xeef3f0,
    sunDir: [-0.3, 0.85, 0.4], sunColor: 0xfff4e0, sunIntensity: 3.0,
    hemiSky: 0xffffff, hemiGround: 0x9aa0a0, hemiIntensity: 2.2,
    fogColor: 0xdceef5, exposure: 1.15, buildingGlow: 0.25, lampGlow: 0.8, stars: 0
  },
  dusk: {
    skyTop: 0x4f8fc9, skyMid: 0xa8d2e8, skyHorizon: 0xf2e7d0,
    sunDir: [-0.47, 0.62, 0.32], sunColor: 0xffdfae, sunIntensity: 2.8,
    hemiSky: 0xfff1dd, hemiGround: 0x8b8577, hemiIntensity: 1.9,
    fogColor: 0xd8e9f2, exposure: 1.18, buildingGlow: 0.5, lampGlow: 1.8, stars: 0
  },
  night: {
    skyTop: 0x070f20, skyMid: 0x16233c, skyHorizon: 0x27344f,
    sunDir: [-0.4, 0.18, 0.3], sunColor: 0x7f92c8, sunIntensity: 0.5,
    hemiSky: 0x223355, hemiGround: 0x14141e, hemiIntensity: 0.85,
    fogColor: 0x0b1322, exposure: 1.0, buildingGlow: 1.5, lampGlow: 2.6, stars: 1
  }
}

function applyTimeOfDay() {
  const mode = TIME_MODES[timeOfDay.value] || TIME_MODES.dusk
  const sunDir = new THREE.Vector3(mode.sunDir[0], mode.sunDir[1], mode.sunDir[2]).normalize()

  if (sky?.material?.uniforms) {
    sky.material.uniforms.uTop.value.setHex(mode.skyTop)
    sky.material.uniforms.uMid.value.setHex(mode.skyMid)
    sky.material.uniforms.uHorizon.value.setHex(mode.skyHorizon)
    sky.material.uniforms.uSunDir.value.copy(sunDir)
    if (sky.material.uniforms.uStars) sky.material.uniforms.uStars.value = mode.stars
  }
  if (sunLight) {
    sunLight.color.setHex(mode.sunColor)
    sunLight.intensity = mode.sunIntensity
    sunLight.position.set(
      currentCenter.x + sunDir.x * currentSpan * 1.5,
      currentCenter.y + sunDir.y * currentSpan * 1.5,
      currentCenter.z + sunDir.z * currentSpan * 1.5
    )
    sunLight.target.position.copy(currentCenter)
    sunLight.target.updateMatrixWorld()
  }
  if (hemisphereLight) {
    hemisphereLight.color.setHex(mode.hemiSky)
    hemisphereLight.groundColor.setHex(mode.hemiGround)
    hemisphereLight.intensity = mode.hemiIntensity
  }
  if (scene) {
    if (scene.background) scene.background.setHex(mode.fogColor)
    if (scene.fog) scene.fog.color.setHex(mode.fogColor)
  }
  if (renderer) renderer.toneMappingExposure = mode.exposure
  if (waterUniforms) waterUniforms.uSunDir.value.copy(sunDir)
  if (buildingWindowMaterial) buildingWindowMaterial.emissiveIntensity = mode.buildingGlow
  if (lampMaterial) lampMaterial.emissiveIntensity = mode.lampGlow
  if (fireflies) fireflies.visible = timeOfDay.value === 'dusk' || timeOfDay.value === 'night'
}

function setCameraPreset(name) {
  if (!camera || !controls) return
  const b = sceneStats.value
  const span = Math.max(b.length, b.width, b.maxElevation - b.minElevation, 20)
  const center = new THREE.Vector3(0, Math.max(0, (b.maxElevation - b.minElevation) * 0.25), 0)
  if (name === 'bird') {
    camera.position.set(center.x, center.y + span * 1.7, center.z + 0.01)
  } else if (name === 'river') {
    camera.position.set(center.x + span * 0.05, center.y + span * 0.14, center.z + span * 1.0)
  } else if (name === 'bridge') {
    camera.position.set(center.x + span * 0.55, center.y + span * 0.12, center.z + span * 0.55)
  }
  controls.target.copy(center)
  controls.update()
}

function updateGrid(bounds) {
  const size = Math.max(bounds.length, bounds.width) * 1.25
  gridHelper.scale.setScalar(size / 240)
  gridHelper.position.y = -0.35
  gridHelper.material.opacity = 0.32
}

function frameScene(bounds) {
  const center = new THREE.Vector3(0, Math.max(0, (bounds.maxElevation - bounds.minElevation) * 0.25), 0)
  const span = Math.max(bounds.length, bounds.width, bounds.maxElevation - bounds.minElevation, 20)
  controls.target.copy(center)
  camera.position.set(center.x + span * 0.88, center.y + span * 0.78, center.z + span * 1.08)
  camera.near = Math.max(0.1, span / 2000)
  camera.far = span * 14
  camera.updateProjectionMatrix()
  currentCenter.copy(center)
  currentSpan = span
  if (scene.fog) {
    scene.fog.near = span * 1.2
    scene.fog.far = span * 3.6
  }
  if (sky) {
    sky.position.copy(center)
    sky.scale.setScalar((span * 7) / 2000)
  }
  if (sunLight) {
    const half = span * 0.8
    sunLight.shadow.camera.left = -half
    sunLight.shadow.camera.right = half
    sunLight.shadow.camera.top = half
    sunLight.shadow.camera.bottom = -half
    sunLight.shadow.camera.near = span * 0.02
    sunLight.shadow.camera.far = span * 5
    sunLight.shadow.camera.updateProjectionMatrix()
    sunLight.position.set(center.x - span * 0.7, center.y + span * 1.5, center.z + span * 0.45)
    sunLight.target.position.copy(center)
    sunLight.target.updateMatrixWorld()
  }
  controls.minDistance = span * 0.16
  controls.maxDistance = span * 6
  controls.update()
}

function updateStats(points, bounds) {
  sceneStats.value = {
    points: points.length,
    length: bounds.length,
    width: bounds.width,
    minElevation: bounds.minElevation,
    maxElevation: bounds.maxElevation
  }
}

function renderDemo(params = appliedParams.value) {
  clearDataLayers()
  const { points, bounds } = createDemoPoints(params)
  addTerrainMesh(params, bounds)
  buildPointCloud(points, bounds, true)
  addWater(params, bounds)
  addRiverbed(params, bounds)
  addBanks(params, bounds)
  addVegetation(params, bounds)
  addCity(params, bounds)
  addUrban(params, bounds)
  addFireflies(params, bounds)
  addMist(params, bounds)
  addWeather(params, bounds)
  userGroup = new THREE.Group()
  scene.add(userGroup)
  annotationGroup = new THREE.Group()
  scene.add(annotationGroup)
  annotations.value = []
  updateGrid(bounds)
  updateStats(points, bounds)
  sceneMode.value = 'demo'
  fileName.value = ''
  frameScene(bounds)
  applyTimeOfDay()
}

function validateParams() {
  const limits = {
    length: [30, 1000],
    width: [20, 300],
    channelWidth: [5, 120],
    depth: [1, 40],
    waterLevel: [0, 50],
    meander: [0, 60],
    density: [40, 300]
  }
  for (const [key, [min, max]] of Object.entries(limits)) {
    const value = Number(modelParams[key])
    if (!Number.isFinite(value) || value < min || value > max) {
      return `参数范围不正确：请检查 ${key}（${min}–${max}）。`
    }
  }
  if (modelParams.channelWidth >= modelParams.width) {
    return '河槽宽度必须小于河谷场景宽度。'
  }
  return ''
}

function applyModelParams() {
  sceneError.value = validateParams()
  if (sceneError.value) return
  appliedParams.value = { ...modelParams }
  renderDemo(appliedParams.value)
}

function openFilePicker() {
  fileInput.value?.click()
}

function parsePointFile(text) {
  const rows = text.replace(/^\uFEFF/, '').split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line && !line.startsWith('#'))
  if (!rows.length) throw new Error('文件中没有可读取的数据。')

  const splitRow = (line) => line.split(/[,;\t ]+/).map((value) => value.trim().replace(/^["']|["']$/g, ''))
  const first = splitRow(rows[0])
  const hasHeader = first.some((value) => value !== '' && !Number.isFinite(Number(value)))
  let xIndex = 0
  let yIndex = 1
  let elevationIndex = 2
  let startAt = 0

  if (hasHeader) {
    const names = first.map((value) => value.toLowerCase())
    const findIndex = (candidates) => names.findIndex((name) =>
      candidates.some((candidate) => name === candidate || name.includes(candidate))
    )
    const xHeader = findIndex(['x', 'easting', 'east', 'longitude', 'lon', '横坐标', '东坐标'])
    const yHeader = findIndex(['northing', 'north', 'latitude', 'lat', 'y', '纵坐标', '北坐标'])
    const zHeader = findIndex(['elevation', 'height', 'altitude', '高程', '标高', 'z'])
    if (xHeader >= 0) xIndex = xHeader
    if (yHeader >= 0) yIndex = yHeader
    if (zHeader >= 0) elevationIndex = zHeader
    startAt = 1
  }

  const points = []
  let minX = Infinity
  let maxX = -Infinity
  let minY = Infinity
  let maxY = -Infinity
  let minElevation = Infinity
  let maxElevation = -Infinity
  let rejected = 0

  for (let i = startAt; i < rows.length; i += 1) {
    const values = splitRow(rows[i])
    const x = Number(values[xIndex])
    const y = Number(values[yIndex])
    const elevation = Number(values[elevationIndex])
    if (![x, y, elevation].every(Number.isFinite)) {
      rejected += 1
      continue
    }
    points.push({ x, y, elevation })
    minX = Math.min(minX, x)
    maxX = Math.max(maxX, x)
    minY = Math.min(minY, y)
    maxY = Math.max(maxY, y)
    minElevation = Math.min(minElevation, elevation)
    maxElevation = Math.max(maxElevation, elevation)
    if (points.length > MAX_IMPORTED_POINTS) {
      throw new Error(`点数超过上限 ${MAX_IMPORTED_POINTS.toLocaleString()}，请先抽稀后再导入。`)
    }
  }
  if (points.length < 3) throw new Error('至少需要 3 行有效 XYZ 数据。')

  return {
    points,
    rejected,
    bounds: {
      minElevation,
      maxElevation,
      centerX: (minX + maxX) / 2,
      centerY: (minY + maxY) / 2,
      length: maxX - minX,
      width: maxY - minY
    }
  }
}

async function loadPointFile(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  sceneError.value = ''
  if (file.size > MAX_FILE_BYTES) {
    sceneError.value = '文件不能超过 20 MB；大型点云请先抽稀或转为分块格式。'
    return
  }

  try {
    const parsed = parsePointFile(await file.text())
    clearDataLayers()
    buildPointCloud(parsed.points, parsed.bounds, false)
    updateGrid(parsed.bounds)
    updateStats(parsed.points, parsed.bounds)
    sceneMode.value = 'imported'
    fileName.value = `${file.name} · ${parsed.points.length.toLocaleString()} 点`
    showWater.value = false
    showBanks.value = false
    selectedPoint.value = null
    frameScene(parsed.bounds)
    if (parsed.rejected) {
      sceneError.value = `已导入 ${parsed.points.length.toLocaleString()} 个点，忽略 ${parsed.rejected} 行无效数据。`
    }
  } catch (error) {
    sceneError.value = error instanceof Error ? error.message : '读取点云文件失败。'
  }
}

function downloadExample() {
  const sample = 'X,Y,Z\\n0,0,3.8\\n10,0,2.4\\n20,1,1.9\\n30,2,2.1\\n40,4,3.2\\n50,5,4.0\\n'
  const url = URL.createObjectURL(new Blob([sample], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'river-point-cloud-example.csv'
  link.click()
  URL.revokeObjectURL(url)
}

function imageToCanvas(file) {
  const url = URL.createObjectURL(file)
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.onload = () => { URL.revokeObjectURL(url); resolve(img) }
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('图片读取失败')) }
    img.src = url
  })
}

const IMAGE_WATER_VERT = `
  uniform float uTime;
  attribute float aDepth;
  attribute float aEdge;
  varying vec3 vNormalW;
  varying vec3 vWorldPos;
  varying vec3 vViewDir;
  varying float vEdge;
  varying float vDepth;
  void main() {
    vec3 pos = position;
    float t = uTime;
    float h = 0.06 * sin(pos.x * 0.4 - t * 1.3)
            + 0.04 * sin(pos.x * 0.9 + pos.z * 0.5 - t * 2.1)
            + 0.03 * sin(pos.z * 0.7 + t * 1.5);
    pos.y += h;
    float dhdx = 0.06 * 0.4 * cos(pos.x * 0.4 - t * 1.3)
               + 0.04 * 0.9 * cos(pos.x * 0.9 + pos.z * 0.5 - t * 2.1);
    float dhdz = 0.04 * 0.5 * cos(pos.x * 0.9 + pos.z * 0.5 - t * 2.1)
               + 0.03 * 0.7 * cos(pos.z * 0.7 + t * 1.5);
    vec3 n = normalize(vec3(-dhdx, 1.0, -dhdz));
    vec4 world = modelMatrix * vec4(pos, 1.0);
    vWorldPos = world.xyz;
    vNormalW = normalize(mat3(modelMatrix) * n);
    vViewDir = cameraPosition - world.xyz;
    vEdge = aEdge;
    vDepth = aDepth;
    gl_Position = projectionMatrix * viewMatrix * world;
  }
`

const IMAGE_WATER_FRAG = `
  uniform float uTime;
  uniform vec3 uSunDir;
  uniform vec3 uDeepColor;
  uniform vec3 uShallowColor;
  uniform vec3 uSunColor;
  uniform float uOpacity;
  varying vec3 vNormalW;
  varying vec3 vWorldPos;
  varying vec3 vViewDir;
  varying float vEdge;
  varying float vDepth;

  float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123); }
  float vnoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
               mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
  }

  void main() {
    vec3 N = normalize(vNormalW);
    vec2 ruv = vWorldPos.xz * 1.8;
    float r1 = vnoise(ruv + vec2(uTime * 1.4, uTime * 0.5));
    float r2 = vnoise(ruv + vec2(-uTime * 1.1, 7.3));
    N = normalize(vec3(N.x + (r1 - 0.5) * 0.28, N.y, N.z + (r2 - 0.5) * 0.28));

    vec3 V = normalize(vViewDir);
    float ndv = max(dot(N, V), 0.0);
    float fresnel = pow(1.0 - ndv, 3.5);

    float depthNorm = clamp(vDepth / 6.0, 0.0, 1.0);
    vec3 base = mix(uShallowColor, uDeepColor, depthNorm);

    vec3 R = reflect(-V, N);
    vec3 refl = mix(vec3(0.55, 0.70, 0.85), vec3(0.86, 0.82, 0.72), clamp(R.y * 0.5 + 0.5, 0.0, 1.0));
    float reflMix = 0.12 + fresnel * 0.78 + depthNorm * 0.08;
    vec3 col = mix(base, refl, reflMix);

    vec3 H = normalize(uSunDir + V);
    float spec = pow(max(dot(N, H), 0.0), 320.0) * 3.0
               + pow(max(dot(N, uSunDir), 0.0), 60.0) * 0.25;
    col += uSunColor * spec;

    float shoreFoam = smoothstep(0.35, 0.8, vEdge) * (0.7 + 0.3 * sin(uTime * 1.4 + vWorldPos.x * 0.6));
    col = mix(col, vec3(0.96, 0.97, 0.98), shoreFoam * 0.45);

    float alpha = mix(0.5, 0.92, depthNorm) * uOpacity;
    gl_FragColor = vec4(col, alpha);
  }
`

function buildHeightmapTerrain(img) {
  const grid = 200
  const size = 240
  const span = 45
  const bed = 0
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = grid
  const ctx = canvas.getContext('2d')
  ctx.drawImage(img, 0, 0, grid, grid)
  const px = ctx.getImageData(0, 0, grid, grid).data

  // 每个像素的“水性”分数：偏蓝或偏暗更可能是水
  const wet = new Float32Array(grid * grid)
  for (let i = 0; i < grid * grid; i += 1) {
    const r = px[i * 4]
    const g = px[i * 4 + 1]
    const b = px[i * 4 + 2]
    const bright = (r + g + b) / 3
    wet[i] = (b - Math.max(r, g)) * 0.8 + (135 - bright) * 0.6
  }

  // 两次盒式模糊，去掉噪点、连通河道
  const blur = (src) => {
    const dst = new Float32Array(grid * grid)
    for (let y = 0; y < grid; y += 1) {
      for (let x = 0; x < grid; x += 1) {
        let s = 0
        let n = 0
        for (let dy = -1; dy <= 1; dy += 1) {
          for (let dx = -1; dx <= 1; dx += 1) {
            const xx = x + dx
            const yy = y + dy
            if (xx >= 0 && xx < grid && yy >= 0 && yy < grid) { s += src[yy * grid + xx]; n += 1 }
          }
        }
        dst[y * grid + x] = s / n
      }
    }
    return dst
  }
  let w = blur(blur(wet))

  // 归一化后按固定阈值切水，保证河道稳定可见
  let mn = Infinity
  let mx = -Infinity
  for (let i = 0; i < grid * grid; i += 1) {
    if (w[i] < mn) mn = w[i]
    if (w[i] > mx) mx = w[i]
  }
  const range = mx - mn || 1
  let waterCells = 0
  for (let i = 0; i < grid * grid; i += 1) {
    if ((w[i] - mn) / range > 0.5) waterCells += 1
  }
  const waterFraction = waterCells / (grid * grid)
  const thresh = 0.5
  const soft = 0.18

  const positions = new Float32Array(grid * grid * 3)
  const uvs = new Float32Array(grid * grid * 2)
  const maskArr = new Float32Array(grid * grid)
  const heightArr = new Float32Array(grid * grid)
  const brightArr = new Float32Array(grid * grid)
  const greenArr = new Float32Array(grid * grid)
  const indices = []
  let greenCount = 0
  let grayCount = 0
  for (let y = 0; y < grid; y += 1) {
    for (let x = 0; x < grid; x += 1) {
      const i = y * grid + x
      const waterMask = THREE.MathUtils.clamp((((w[i] - mn) / range) - thresh) / soft, 0, 1) // 1=水, 0=岸
      const r = px[i * 4]
      const g = px[i * 4 + 1]
      const b = px[i * 4 + 2]
      const bright = (r + g + b) / 3
      const landRise = 12 + ((255 - bright) / 255) * (span - 12) // 岸地高程
      const h = bed + (1 - waterMask) * landRise
      maskArr[i] = waterMask
      heightArr[i] = h
      brightArr[i] = bright
      greenArr[i] = (g - Math.max(r, b)) / 255
      if (g - Math.max(r, b) > 18) greenCount += 1
      if (Math.max(r, g, b) - Math.min(r, g, b) < 26 && bright > 55 && bright < 225) grayCount += 1
      positions[i * 3] = (x / (grid - 1) - 0.5) * size
      positions[i * 3 + 1] = h
      positions[i * 3 + 2] = (y / (grid - 1) - 0.5) * size
      uvs[i * 2] = x / (grid - 1)
      uvs[i * 2 + 1] = y / (grid - 1)
      if (x < grid - 1 && y < grid - 1) {
        const a = i
        const b = i + 1
        const c = i + grid
        const d = i + grid + 1
        indices.push(a, b, c, b, d, c)
      }
    }
  }

  const geo = new THREE.BufferGeometry()
  geo.setAttribute('position', new THREE.BufferAttribute(positions, 3))
  geo.setAttribute('uv', new THREE.BufferAttribute(uvs, 2))
  geo.setIndex(indices)
  geo.computeVertexNormals()

  disposeLayer(terrainSurface)
  disposeLayer(waterSurface)
  disposeObject(vegetationGroup)
  disposeObject(cityGroup)
  disposeObject(urbanGroup)
  disposeObject(bedGroup)

  terrainSurface = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 1, metalness: 0 }))
  terrainSurface.receiveShadow = true
  scene.add(terrainSurface)

  // 用原图作地表纹理，让河道与图片位置对齐
  const tex = new THREE.CanvasTexture(img)
  tex.colorSpace = THREE.SRGBColorSpace
  terrainSurface.material.map = tex
  terrainSurface.material.needsUpdate = true

  // 河道水面：与模拟河道同样的动态水 shader，沿识别出的水域凹陷处铺开
  const waterY = 2
  const wPositions = new Float32Array(grid * grid * 3)
  const wDepth = new Float32Array(grid * grid)
  const wEdge = new Float32Array(grid * grid)
  for (let y = 0; y < grid; y += 1) {
    for (let x = 0; x < grid; x += 1) {
      const i = y * grid + x
      wPositions[i * 3] = (x / (grid - 1) - 0.5) * size
      wPositions[i * 3 + 1] = waterY
      wPositions[i * 3 + 2] = (y / (grid - 1) - 0.5) * size
      wDepth[i] = Math.max(0, (waterY - heightArr[i]) * 3)
      wEdge[i] = maskArr[i]
    }
  }

  waterUniforms = {
    uTime: { value: 0 },
    uSunDir: { value: new THREE.Vector3(-0.47, 0.62, 0.32).normalize() },
    uDeepColor: { value: new THREE.Color(0x0c4448) },
    uShallowColor: { value: new THREE.Color(0x5fb0a2) },
    uSunColor: { value: new THREE.Color(0xffecc9) },
    uOpacity: { value: 0.95 }
  }

  const wgeo = new THREE.BufferGeometry()
  wgeo.setAttribute('position', new THREE.BufferAttribute(wPositions, 3))
  wgeo.setAttribute('aDepth', new THREE.BufferAttribute(wDepth, 1))
  wgeo.setAttribute('aEdge', new THREE.BufferAttribute(wEdge, 1))
  wgeo.setIndex(indices)

  waterSurface = new THREE.Mesh(
    wgeo,
    new THREE.ShaderMaterial({
      uniforms: waterUniforms,
      vertexShader: IMAGE_WATER_VERT,
      fragmentShader: IMAGE_WATER_FRAG,
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide
    })
  )
  waterSurface.visible = showWater.value
  waterSurface.renderOrder = 1
  scene.add(waterSurface)

  // 依据图片实际内容生成对应场景：城市→道路建筑，山川田地→植被
  const landType = greenCount > grayCount ? 'nature' : 'city'
  buildProceduralScenery(landType, maskArr, brightArr, greenArr, heightArr, grid, size)
  imageRiverData = { grid, size, maskArr, heightArr, landType }
  return waterFraction
}

function buildProceduralCity(maskArr, brightArr, heightArr, grid, size) {
  disposeObject(cityGroup)
  cityGroup = new THREE.Group()
  imageBridgePoints = []

  const rng = mulberry32(987654321)
  const half = size / 2
  const blocksPerSide = 10
  const blockCells = Math.floor(grid / blocksPerSide)
  const blockWorld = size / blocksPerSide
  const roadWidth = 3
  const bridgeY = 4.2

  const worldX = (gx) => (gx / (grid - 1) - 0.5) * size
  const worldZ = (gy) => (gy / (grid - 1) - 0.5) * size
  const gIndex = (world) => Math.max(0, Math.min(grid - 1, Math.round((world + half) / size * (grid - 1))))
  const sampleH = (wx, wz) => heightArr[gIndex(wz) * grid + gIndex(wx)]
  const sampleW = (wx, wz) => maskArr[gIndex(wz) * grid + gIndex(wx)]

  // 街区水域占比与平均亮度
  const blockWater = new Float32Array(blocksPerSide * blocksPerSide)
  const blockBright = new Float32Array(blocksPerSide * blocksPerSide)
  for (let by = 0; by < blocksPerSide; by += 1) {
    for (let bx = 0; bx < blocksPerSide; bx += 1) {
      let wsum = 0
      let bsum = 0
      let n = 0
      for (let cy = 0; cy < blockCells; cy += 1) {
        for (let cx = 0; cx < blockCells; cx += 1) {
          const i = (by * blockCells + cy) * grid + (bx * blockCells + cx)
          wsum += maskArr[i]
          bsum += brightArr[i]
          n += 1
        }
      }
      const idx = by * blocksPerSide + bx
      blockWater[idx] = wsum / n
      blockBright[idx] = bsum / n
    }
  }

  // 建筑（InstancedMesh）
  const tex = makeBuildingTextures()
  const buildingGeometry = new THREE.BoxGeometry(1, 1, 1)
  buildingGeometry.translate(0, 0.5, 0)
  const buildingMaterial = new THREE.MeshStandardMaterial({
    map: tex.map,
    emissiveMap: tex.emissive,
    emissive: 0xffffff,
    emissiveIntensity: 0.5,
    roughness: 0.85,
    metalness: 0.1
  })
  const maxBuildings = blocksPerSide * blocksPerSide * 4
  const buildings = new THREE.InstancedMesh(buildingGeometry, buildingMaterial, maxBuildings)
  buildings.castShadow = true
  buildings.receiveShadow = true

  const color = new THREE.Color()
  const quat = new THREE.Quaternion()
  const euler = new THREE.Euler()
  const scale = new THREE.Vector3()
  const position = new THREE.Vector3()
  const matrix = new THREE.Matrix4()

  let placed = 0
  for (let by = 0; by < blocksPerSide; by += 1) {
    for (let bx = 0; bx < blocksPerSide; bx += 1) {
      const idx = by * blocksPerSide + bx
      if (blockWater[idx] > 0.35) continue // 水域街区跳过
      const density = Math.max(0.2, blockBright[idx] / 255)
      const count = 2 + Math.round(density * 2)
      for (let k = 0; k < count && placed < maxBuildings; k += 1) {
        const gx = bx * blockCells + 2 + Math.floor(rng() * Math.max(1, blockCells - 4))
        const gy = by * blockCells + 2 + Math.floor(rng() * Math.max(1, blockCells - 4))
        if (maskArr[gy * grid + gx] > 0.3) continue // 落在水里就跳过
        const w = 3 + rng() * 5
        const d = 3 + rng() * 5
        const h = 6 + density * (10 + rng() * 22)
        euler.set(0, rng() * Math.PI * 2, 0)
        quat.setFromEuler(euler)
        scale.set(w, h, d)
        position.set(worldX(gx), heightArr[gy * grid + gx], worldZ(gy))
        matrix.compose(position, quat, scale)
        buildings.setMatrixAt(placed, matrix)
        const tint = 0.72 + rng() * 0.28
        color.setRGB(tint * 0.85, tint * 0.9, tint)
        buildings.setColorAt(placed, color)
        placed += 1
      }
    }
  }
  for (let i = placed; i < maxBuildings; i += 1) {
    matrix.makeScale(0, 0, 0)
    buildings.setMatrixAt(i, matrix)
  }
  buildings.instanceMatrix.needsUpdate = true
  if (buildings.instanceColor) buildings.instanceColor.needsUpdate = true
  cityGroup.add(buildings)

  // 道路：街区边界的暗色条带，随地形起伏，过河处抬成桥面
  const roadMaterial = new THREE.MeshStandardMaterial({ color: 0x3a3d42, roughness: 0.94, metalness: 0 })
  const segs = 40
  const addStrip = (axis, fixed) => {
    const positions = new Float32Array((segs + 1) * 2 * 3)
    const indices = []
    for (let s = 0; s <= segs; s += 1) {
      const t = -half + (size * s) / segs
      const wx = axis === 'x' ? t : fixed
      const wz = axis === 'z' ? t : fixed
      for (let e = 0; e < 2; e += 1) {
        const off = e === 0 ? -roadWidth / 2 : roadWidth / 2
        const px = axis === 'x' ? wx : wx + off
        const pz = axis === 'z' ? wz : wz + off
        const isWater = sampleW(px, pz) > 0.5
        const o = (s * 2 + e) * 3
        positions[o] = px
        positions[o + 1] = isWater ? bridgeY : sampleH(px, pz) + 0.08
        positions[o + 2] = pz
      }
      if (s < segs) {
        const a = s * 2
        const b = a + 2
        indices.push(a, b, a + 1, b, b + 1, a + 1)
      }
    }
    const geo = new THREE.BufferGeometry()
    geo.setAttribute('position', new THREE.BufferAttribute(positions, 3))
    geo.setIndex(indices)
    geo.computeVertexNormals()
    const road = new THREE.Mesh(geo, roadMaterial)
    road.receiveShadow = true
    cityGroup.add(road)

    // 桥：道路中心线横跨水面的区段，取中点作为桥位
    if (imageBridgePoints.length < 4) {
      let runStart = null
      let runEnd = null
      for (let s = 0; s <= segs; s += 1) {
        const t = -half + (size * s) / segs
        const cx = axis === 'x' ? t : fixed
        const cz = axis === 'z' ? t : fixed
        if (sampleW(cx, cz) > 0.5) {
          if (runStart === null) runStart = s
        } else if (runStart !== null) {
          runEnd = s - 1
          break
        }
      }
      if (runStart !== null) {
        if (runEnd === null) runEnd = segs
        const sm = (runStart + runEnd) / 2
        const tm = -half + (size * sm) / segs
        imageBridgePoints.push({
          x: axis === 'x' ? tm : fixed,
          z: axis === 'z' ? tm : fixed
        })
      }
    }
  }

  for (let i = 0; i <= blocksPerSide; i += 1) {
    const coord = -half + i * blockWorld
    addStrip('z', coord) // 竖路（固定 x）
    addStrip('x', coord) // 横路（固定 z）
  }

  scene.add(cityGroup)
}

function buildProceduralScenery(landType, maskArr, brightArr, greenArr, heightArr, grid, size) {
  imageBridgePoints = []
  if (landType === 'city') {
    buildProceduralCity(maskArr, brightArr, heightArr, grid, size)
  } else {
    buildProceduralNature(maskArr, greenArr, heightArr, grid, size)
  }
}

function buildProceduralNature(maskArr, greenArr, heightArr, grid, size) {
  disposeObject(vegetationGroup)
  vegetationGroup = new THREE.Group()

  const rng = mulberry32(1123581321)
  const worldX = (gx) => (gx / (grid - 1) - 0.5) * size
  const worldZ = (gy) => (gy / (grid - 1) - 0.5) * size

  const trunkGeo = new THREE.CylinderGeometry(0.14, 0.2, 1, 6)
  trunkGeo.translate(0, 0.5, 0)
  const trunkMat = new THREE.MeshStandardMaterial({ color: 0x6b4a2f, roughness: 0.9, metalness: 0 })
  const leafGeo = new THREE.ConeGeometry(1.4, 3, 8)
  leafGeo.translate(0, 2.5, 0)
  const leafMat = new THREE.MeshStandardMaterial({ color: 0x3f7d3a, roughness: 0.9, metalness: 0 })

  const maxTrees = 900
  const trunks = new THREE.InstancedMesh(trunkGeo, trunkMat, maxTrees)
  const leaves = new THREE.InstancedMesh(leafGeo, leafMat, maxTrees)
  trunks.castShadow = true
  leaves.castShadow = true

  const matrix = new THREE.Matrix4()
  const euler = new THREE.Euler()
  const quat = new THREE.Quaternion()
  const scale = new THREE.Vector3()
  const position = new THREE.Vector3()
  const color = new THREE.Color()

  let placed = 0
  const stride = 2
  for (let gy = 0; gy < grid && placed < maxTrees; gy += stride) {
    for (let gx = 0; gx < grid && placed < maxTrees; gx += stride) {
      const i = gy * grid + gx
      if (maskArr[i] > 0.3) continue
      const green = greenArr[i]
      if (green < 0.04) continue
      if (rng() > green * 1.6) continue
      const s = 0.7 + rng() * 1.4
      euler.set(0, rng() * Math.PI * 2, 0)
      quat.setFromEuler(euler)
      scale.set(s, s * (0.8 + rng() * 0.6), s)
      position.set(worldX(gx) + (rng() - 0.5) * 2, heightArr[i], worldZ(gy) + (rng() - 0.5) * 2)
      matrix.compose(position, quat, scale)
      trunks.setMatrixAt(placed, matrix)
      leaves.setMatrixAt(placed, matrix)
      const tint = 0.72 + rng() * 0.28
      color.setRGB(tint * 0.2, tint * 0.5, tint * 0.18)
      leaves.setColorAt(placed, color)
      placed += 1
    }
  }
  for (let i = placed; i < maxTrees; i += 1) {
    matrix.makeScale(0, 0, 0)
    trunks.setMatrixAt(i, matrix)
    leaves.setMatrixAt(i, matrix)
  }
  trunks.instanceMatrix.needsUpdate = true
  leaves.instanceMatrix.needsUpdate = true
  if (leaves.instanceColor) leaves.instanceColor.needsUpdate = true
  vegetationGroup.add(trunks, leaves)
  scene.add(vegetationGroup)
}

async function loadHeightmap(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  try {
    const img = await imageToCanvas(file)
    currentHeightmap = img
    const waterFraction = buildHeightmapTerrain(img)
    sceneMode.value = 'heightmap'
    showPoints.value = false
    showWater.value = true
    fileName.value = `${file.name} · 图片地形`
    const landLabel = imageRiverData.landType === 'city' ? '城市（道路+建筑）' : '山川田地（植被）'
    sceneError.value = waterFraction > 0.03
      ? `识别水域约 ${Math.round(waterFraction * 100)}%，场景：${landLabel}。`
      : `未识别到明显水域，场景：${landLabel}（河可能不明显）。`
    frameScene({ length: 240, width: 240, minElevation: 0, maxElevation: 45 })
  } catch (e) {
    sceneError.value = '图片解析失败，请换一张航拍/卫星图。'
  }
}

async function loadMap(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  try {
    const img = await imageToCanvas(file)
    currentMap = img
    const tex = new THREE.CanvasTexture(img)
    tex.colorSpace = THREE.SRGBColorSpace
    if (terrainSurface) {
      terrainSurface.material.map = tex
      terrainSurface.material.needsUpdate = true
    }
    sceneError.value = ''
  } catch (e) {
    sceneError.value = '地图图解析失败。'
  }
}

function restoreDemo() {
  currentHeightmap = null
  currentMap = null
  showPoints.value = true
  showWater.value = true
  showBanks.value = true
  renderDemo(appliedParams.value)
  sceneError.value = '已恢复默认演示河道。'
}

/* ------------------------------------------------------------ CAD（DXF）建模 */
const DXF_COLORS = [0x4c8fd4, 0xe0783a, 0x3fae6a, 0x8a6fd1, 0xd9a53a, 0xe0608a, 0x2b7cd6, 0x6b8ba4]

function dxfLayerColor(layer) {
  let h = 0
  const s = String(layer || '0')
  for (let i = 0; i < s.length; i += 1) h = (h * 31 + s.charCodeAt(i)) >>> 0
  return DXF_COLORS[h % DXF_COLORS.length]
}

function makeDxfTextSprite(text) {
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d')
  const font = 'bold 18px "Microsoft YaHei", sans-serif'
  ctx.font = font
  const w = Math.max(24, Math.ceil(ctx.measureText(String(text)).width) + 18)
  const h = 30
  canvas.width = w
  canvas.height = h
  ctx.font = font
  ctx.fillStyle = 'rgba(20,32,44,0.88)'
  ctx.beginPath()
  if (ctx.roundRect) ctx.roundRect(0, 0, w, h, 7)
  else ctx.rect(0, 0, w, h)
  ctx.fill()
  ctx.fillStyle = '#ffffff'
  ctx.textBaseline = 'middle'
  ctx.textAlign = 'center'
  ctx.fillText(String(text), w / 2, h / 2 + 1)
  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false }))
  sprite.scale.set((w / h) * 4, 4, 1)
  return sprite
}

function _isClosedPolyline(pts) {
  if (pts.length < 3) return false
  const a = pts[0]
  const b = pts[pts.length - 1]
  const dx = a[0] - b[0]
  const dy = a[1] - b[1]
  return (dx * dx + dy * dy) < 1e-6
}

function shoelaceArea(pts) {
  let s = 0
  for (let i = 0; i < pts.length; i += 1) {
    const a = pts[i]
    const b = pts[(i + 1) % pts.length]
    s += a[0] * b[1] - b[0] * a[1]
  }
  return s / 2
}

/** 从一堆散线段里检测闭合环（建筑轮廓）：端点吸附 + 找「每个顶点度数=2」的连通分量。 */
function detectClosedLoops(segments, snapTol) {
  const keyOf = (x, y) => `${Math.round(x / snapTol)},${Math.round(y / snapTol)}`
  const ptMap = new Map()
  const adj = new Map()
  for (const [x1, y1, x2, y2] of segments) {
    const a = keyOf(x1, y1)
    const b = keyOf(x2, y2)
    if (a === b) continue
    ptMap.set(a, { x: x1, y: y1 })
    ptMap.set(b, { x: x2, y: y2 })
    if (!adj.has(a)) adj.set(a, new Set())
    if (!adj.has(b)) adj.set(b, new Set())
    adj.get(a).add(b)
    adj.get(b).add(a)
  }

  const loops = []
  const visited = new Set()
  for (const start of ptMap.keys()) {
    if (visited.has(start)) continue
    const comp = []
    const stack = [start]
    visited.add(start)
    while (stack.length) {
      const k = stack.pop()
      comp.push(k)
      for (const nb of adj.get(k) || []) {
        if (!visited.has(nb)) { visited.add(nb); stack.push(nb) }
      }
    }
    if (comp.length >= 3 && comp.every((k) => (adj.get(k)?.size || 0) === 2)) {
      const ordered = [comp[0]]
      const seen = new Set([comp[0]])
      let cur = comp[0]
      while (ordered.length < comp.length) {
        const next = [...(adj.get(cur) || [])].find((n) => !seen.has(n))
        if (next === undefined) break
        seen.add(next)
        ordered.push(next)
        cur = next
      }
      if (ordered.length === comp.length) {
        loops.push(ordered.map((k) => ptMap.get(k)))
      }
    }
  }
  return loops
}

function buildDxfModel(data) {
  clearDataLayers()
  dxfGroup = new THREE.Group()
  const { polylines = [], circles = [], points = [], bounds } = data
  if (!bounds) {
    sceneError.value = 'DXF 里没有可建模的几何（线段 / 圆 / 点）。'
    return
  }

  const cx = (bounds.minX + bounds.maxX) / 2
  const cy = (bounds.minY + bounds.maxY) / 2
  const span = Math.max(bounds.maxX - bounds.minX, bounds.maxY - bounds.maxY, 1)
  const scale = 200 / span
  const minZ = bounds.minZ
  const toX = (x) => (x - cx) * scale
  const toY = (y) => (y - cy) * scale
  const toZ = (z) => (z - minZ) * scale
  let maxH = 4

  // 地面
  const ground = new THREE.Mesh(
    new THREE.PlaneGeometry(320, 320),
    new THREE.MeshStandardMaterial({ color: 0x30353b, roughness: 0.95, metalness: 0 })
  )
  ground.rotation.x = -Math.PI / 2
  ground.position.y = -0.6
  ground.receiveShadow = true
  dxfGroup.add(ground)

  // 折线：开放 → 管道（管）；闭合（显式或散线拼成）→ 立体建筑
  const pipeMats = {}
  const openLines = []
  const buildingPolys = []   // 2D 多边形 [x,y][]
  const rawSegments = []     // 散线段，用于检测闭合环
  for (const pl of polylines) {
    const pts = pl.points
    if (!pts || pts.length < 2) continue
    if ((pl.closed || _isClosedPolyline(pts)) && pts.length >= 4) {
      buildingPolys.push(pts.map((p) => [toX(p[0]), toY(p[1])]))
      continue
    }
    openLines.push(pl)
    for (let i = 0; i < pts.length - 1; i += 1) {
      rawSegments.push([toX(pts[i][0]), toY(pts[i][1]), toX(pts[i + 1][0]), toY(pts[i + 1][1])])
    }
  }
  // 散线段端点吸附后拼回的闭合环，也算建筑轮廓
  for (const loop of detectClosedLoops(rawSegments, 0.5)) buildingPolys.push(loop)

  for (const pl of openLines) {
    const pts = pl.points.map((p) => new THREE.Vector3(toX(p[0]), toZ(p[2]), toY(p[1])))
    if (pts.length < 2) continue
    for (const p of pts) maxH = Math.max(maxH, p.y)
    let mat = pipeMats[pl.layer]
    if (!mat) {
      mat = new THREE.MeshStandardMaterial({ color: dxfLayerColor(pl.layer), roughness: 0.45, metalness: 0.35 })
      pipeMats[pl.layer] = mat
    }
    try {
      const curve = new THREE.CatmullRomCurve3(pts)
      const tube = new THREE.Mesh(new THREE.TubeGeometry(curve, Math.min(96, pts.length * 10), 0.7, 8, false), mat)
      tube.castShadow = true
      dxfGroup.add(tube)
    } catch (e) { /* 异常折线跳过 */ }
  }

  // 闭合轮廓 → 立体建筑（2.5D 挤出，高度按位置确定性变化）
  const buildingMat = new THREE.MeshStandardMaterial({ color: 0xcdd4dc, roughness: 0.78, metalness: 0.1 })
  cadBuildingCount = 0
  for (const pts of buildingPolys) {
    if (pts.length < 4) continue
    const area = Math.abs(shoelaceArea(pts))
    if (area < 4) continue
    let cx = 0
    let cy = 0
    for (const p of pts) { cx += p[0]; cy += p[1] }
    cx /= pts.length
    cy /= pts.length
    const height = 6 + hash2(Math.round(cx * 10), Math.round(cy * 10), 42) * 22
    const shape = new THREE.Shape()
    shape.moveTo(pts[0][0], pts[0][1])
    for (let i = 1; i < pts.length; i += 1) shape.lineTo(pts[i][0], pts[i][1])
    shape.closePath()
    const geo = new THREE.ExtrudeGeometry(shape, { depth: height, bevelEnabled: false })
    geo.rotateX(-Math.PI / 2)
    const mesh = new THREE.Mesh(geo, buildingMat)
    mesh.castShadow = true
    mesh.receiveShadow = true
    dxfGroup.add(mesh)
    cadBuildingCount += 1
    maxH = Math.max(maxH, height)
  }

  // 检查井：圆 → 圆柱
  for (const c of circles) {
    const r = Math.max(0.5, c.r * scale * 0.6)
    const cyl = new THREE.Mesh(
      new THREE.CylinderGeometry(r, r, 2.2, 16),
      new THREE.MeshStandardMaterial({ color: 0x6b7280, roughness: 0.55, metalness: 0.5 })
    )
    cyl.position.set(toX(c.x), toZ(c.z) + 1.1, toY(c.y))
    cyl.castShadow = true
    dxfGroup.add(cyl)
    maxH = Math.max(maxH, toZ(c.z) + 2.2)
  }

  // 节点：点 → 球
  for (const p of points) {
    const s = new THREE.Mesh(
      new THREE.SphereGeometry(0.9, 10, 8),
      new THREE.MeshStandardMaterial({ color: 0xffc53d, emissive: 0x332200, roughness: 0.4 })
    )
    s.position.set(toX(p.x), toZ(p.z) + 0.5, toY(p.y))
    dxfGroup.add(s)
    maxH = Math.max(maxH, toZ(p.z) + 1)
  }

  // 文字/题注不再上模型（多为尺寸、标题、说明等噪声），只保留几何
  scene.add(dxfGroup)
  const b = { length: span * scale, width: span * scale, minElevation: 0, maxElevation: Math.max(20, maxH) }
  updateStats(points.length + polylines.length + circles.length, b)
  updateGrid(b)
  frameScene(b)
}

async function loadDxf(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  sceneError.value = ''
  try {
    const buf = await file.arrayBuffer()
    const res = await fetch('/agent/api/dxf/parse', {
      method: 'POST',
      headers: { 'content-type': 'application/dxf' },
      body: buf
    })
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || data.message || 'DXF 解析失败')
    buildDxfModel(data)
    sceneMode.value = 'dxf'
    showPoints.value = false
    showWater.value = false
    showBanks.value = false
    fileName.value = `${file.name} · DXF`
    const c = data.counts || {}
    sceneError.value = `已解析：管道/线 ${c.polylines || 0} 条 · 圆 ${c.circles || 0} 个 · 节点 ${c.points || 0} 个 · 立体建筑 ${cadBuildingCount} 栋（已忽略文字/题注 ${c.texts || 0} 处）`
  } catch (e) {
    sceneError.value = e instanceof Error ? e.message : 'DXF 解析失败'
  }
}

async function loadPdf(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  sceneError.value = ''
  try {
    const buf = await file.arrayBuffer()
    const res = await fetch('/agent/api/pdf/parse', {
      method: 'POST',
      headers: { 'content-type': 'application/pdf' },
      body: buf
    })
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || data.message || 'PDF 解析失败')
    buildDxfModel(data)
    sceneMode.value = 'dxf'
    showPoints.value = false
    showWater.value = false
    showBanks.value = false
    fileName.value = `${file.name} · PDF`
    const c = data.counts || {}
    sceneError.value = `已提取：矢量线 ${c.polylines || 0} 条 · 立体建筑 ${cadBuildingCount} 栋（已忽略文字/题注 ${c.texts || 0} 处）`
  } catch (e) {
    sceneError.value = e instanceof Error ? e.message : 'PDF 解析失败'
  }
}

/* -------------------------------------------- 给水管网漏点定位图：上传 + 建模 + 下载 */
function base64ToImage(b64, mime = 'image/png') {
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.onload = () => resolve(img)
    img.onerror = () => reject(new Error('底图加载失败'))
    img.src = `data:${mime};base64,${b64}`
  })
}

function makePipeLabel(text, accent = '#7a4ee8', scale = 1) {
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d')
  const font = '700 44px "Microsoft YaHei", "PingFang SC", sans-serif'
  ctx.font = font
  const paddingX = 26
  const textWidth = Math.ceil(ctx.measureText(text).width)
  canvas.width = Math.max(220, textWidth + paddingX * 2)
  canvas.height = 92
  const c = canvas.getContext('2d')
  c.font = font
  c.textBaseline = 'middle'
  c.fillStyle = 'rgba(14, 29, 44, .88)'
  c.beginPath()
  c.roundRect(3, 7, canvas.width - 6, canvas.height - 14, 22)
  c.fill()
  c.strokeStyle = accent
  c.lineWidth = 5
  c.stroke()
  c.fillStyle = '#ffffff'
  c.fillText(text, paddingX, canvas.height / 2 + 2)
  const texture = new THREE.CanvasTexture(canvas)
  texture.colorSpace = THREE.SRGBColorSpace
  texture.minFilter = THREE.LinearFilter
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({
    map: texture,
    transparent: true,
    depthTest: false,
    depthWrite: false
  }))
  const spriteHeight = scale * 0.72
  sprite.scale.set(spriteHeight * canvas.width / canvas.height, spriteHeight, 1)
  sprite.renderOrder = 20
  return sprite
}

function addPipeContextBuildings(group, groundBounds, pipes, extent, toX, toZ) {
  if (!groundBounds) return
  const width = groundBounds.maxX - groundBounds.minX
  const height = groundBounds.maxY - groundBounds.minY
  const specs = [
    [0.16, 0.16, 0.09, 0.055, 0.044], [0.15, 0.34, 0.11, 0.06, 0.068],
    [0.17, 0.53, 0.10, 0.065, 0.052], [0.15, 0.72, 0.12, 0.06, 0.078],
    [0.19, 0.88, 0.085, 0.05, 0.055], [0.82, 0.15, 0.10, 0.055, 0.064],
    [0.84, 0.32, 0.085, 0.06, 0.046], [0.82, 0.50, 0.12, 0.065, 0.086],
    [0.85, 0.69, 0.09, 0.06, 0.058], [0.80, 0.86, 0.11, 0.055, 0.072],
    [0.39, 0.08, 0.075, 0.045, 0.050], [0.62, 0.09, 0.08, 0.05, 0.062],
    [0.38, 0.91, 0.08, 0.045, 0.056], [0.61, 0.92, 0.075, 0.045, 0.048]
  ]
  const palette = [0xaebdca, 0x95aebe, 0xc5c0b3, 0x8fa5b4, 0xb8c6cf]
  const distanceToPipes = (x, y) => {
    let best = Infinity
    for (const line of pipes) {
      for (let i = 0; i < line.length - 1; i += 1) {
        const a = line[i], b = line[i + 1]
        const dx = b[0] - a[0], dy = b[1] - a[1]
        const denom = dx * dx + dy * dy || 1
        const t = THREE.MathUtils.clamp(((x - a[0]) * dx + (y - a[1]) * dy) / denom, 0, 1)
        best = Math.min(best, Math.hypot(x - (a[0] + dx * t), y - (a[1] + dy * t)))
      }
    }
    return best
  }
  let count = 0
  specs.forEach((spec, index) => {
    const [u, v, wRatio, dRatio, hRatio] = spec
    const x = groundBounds.minX + width * u
    const y = groundBounds.minY + height * v
    const bw = width * wRatio
    const bd = height * dRatio
    const bh = extent * hRatio
    if (distanceToPipes(x, y) < Math.max(bw, bd) * 0.52 + extent * 0.035) return
    const color = palette[index % palette.length]
    const bodyMat = new THREE.MeshStandardMaterial({
      color,
      roughness: 0.62,
      metalness: 0.08,
      emissive: 0x1b2e3d,
      emissiveIntensity: 0.18
    })
    const body = new THREE.Mesh(new THREE.BoxGeometry(bw, bh, bd), bodyMat)
    body.position.set(toX(x), bh / 2, toZ(y))
    body.castShadow = true
    body.receiveShadow = true
    group.add(body)
    const roof = new THREE.Mesh(
      new THREE.BoxGeometry(bw * 1.06, Math.max(0.8, bh * 0.055), bd * 1.06),
      new THREE.MeshStandardMaterial({ color: 0xe2e8ec, roughness: 0.7, metalness: 0.05 })
    )
    roof.position.set(toX(x), bh + Math.max(0.4, bh * 0.027), toZ(y))
    group.add(roof)
    const edge = new THREE.LineSegments(
      new THREE.EdgesGeometry(new THREE.BoxGeometry(bw, bh, bd)),
      new THREE.LineBasicMaterial({ color: 0x50697c, transparent: true, opacity: 0.48 })
    )
    edge.position.copy(body.position)
    group.add(edge)
    // 横向窗带让体块方向和高低更清晰
    const bandCount = bh > extent * 0.065 ? 3 : 2
    for (let band = 1; band <= bandCount; band += 1) {
      const strip = new THREE.Mesh(
        new THREE.BoxGeometry(bw * 0.92, Math.max(0.35, bh * 0.045), bd * 1.018),
        new THREE.MeshBasicMaterial({ color: 0x4f7f9f, transparent: true, opacity: 0.55 })
      )
      strip.position.set(toX(x), bh * band / (bandCount + 1), toZ(y))
      group.add(strip)
    }
    count += 1
  })
  return count
}

function buildPipeModel(data) {
  clearDataLayers()
  const group = new THREE.Group()
  pipeGroup = group
  pipeFiles = data.files || null
  pipeCounts = data.counts || null

  const pipes = data.pipes || []
  const nodes = data.nodes || {}
  const leaks = data.leaks || []
  const actualDepth = Number(data.depth_m || 1.2)

  let minX = Infinity
  let maxX = -Infinity
  let minY = Infinity
  let maxY = -Infinity
  for (const pl of pipes) {
    for (const p of pl) {
      minX = Math.min(minX, p[0]); maxX = Math.max(maxX, p[0])
      minY = Math.min(minY, p[1]); maxY = Math.max(maxY, p[1])
    }
  }
  for (const k in nodes) {
    minX = Math.min(minX, nodes[k].x); maxX = Math.max(maxX, nodes[k].x)
    minY = Math.min(minY, nodes[k].y); maxY = Math.max(maxY, nodes[k].y)
  }
  if (!Number.isFinite(minX)) { minX = 0; maxX = 100; minY = 0; maxY = 100 }
  const cx = (minX + maxX) / 2
  const cy = (minY + maxY) / 2
  const extent = Math.max(maxX - minX, maxY - minY, 1)
  const spanX = Math.max(maxX - minX, 1)
  const spanY = Math.max(maxY - minY, 1)
  const toX = (x) => x - cx
  const toZ = (y) => -(y - cy)
  const verticalScale = THREE.MathUtils.clamp(extent / 36, 2.5, 10)
  const depth = actualDepth * verticalScale
  const visualR = THREE.MathUtils.clamp(extent * 0.008, 1.1, 5.0)
  const nodeTop = Math.max(2.2, extent * 0.028)
  const leakTop = Math.max(3.0, extent * 0.043)
  const labelSize = Math.max(2.2, extent * 0.028)

  const gb = data.ground?.bounds_m
  const groundWidth = gb ? gb.maxX - gb.minX : spanX
  const groundHeight = gb ? gb.maxY - gb.minY : spanY
  const groundCenterX = gb ? (gb.minX + gb.maxX) / 2 : cx
  const groundCenterY = gb ? (gb.minY + gb.maxY) / 2 : cy
  const reliefAmp = Math.min(2.0, Math.max(0.35, extent * 0.006))
  const cadLift = reliefAmp + 0.55

  // 地形基座：即使底图尚未加载，也能看到有厚度的三维场地
  const terrainSlab = Math.max(2.2, extent * 0.026)
  const terrainBase = new THREE.Mesh(
    new THREE.BoxGeometry(groundWidth, terrainSlab, groundHeight),
    new THREE.MeshStandardMaterial({ color: 0x7f9586, roughness: 0.92, metalness: 0 })
  )
  terrainBase.position.set(
    toX(groundCenterX),
    -depth - terrainSlab / 2 - Math.max(1.1, extent * 0.012),
    toZ(groundCenterY)
  )
  terrainBase.receiveShadow = true
  group.add(terrainBase)

  // 地面底图：带轻微起伏的三维地形表面，半透明以看到地下管网
  const groundB64 = data.ground?.data_base64 || data.ground?.png_base64
  if (groundB64) {
    base64ToImage(groundB64, data.ground?.mime || 'image/png').then((img) => {
      if (pipeGroup !== group) return
      const tex = new THREE.CanvasTexture(img)
      tex.colorSpace = THREE.SRGBColorSpace
      tex.anisotropy = 4
      const terrainGeometry = new THREE.PlaneGeometry(
        groundWidth,
        groundHeight,
        44,
        62
      )
      const positions = terrainGeometry.attributes.position
      for (let i = 0; i < positions.count; i += 1) {
        const u = THREE.MathUtils.clamp(positions.getX(i) / groundWidth + 0.5, 0, 1)
        const v = THREE.MathUtils.clamp(positions.getY(i) / groundHeight + 0.5, 0, 1)
        const fade = Math.sin(Math.PI * u) * Math.sin(Math.PI * v)
        const relief = (
          Math.sin(u * Math.PI * 5.2 + v * 2.1) * 0.52 +
          Math.cos(v * Math.PI * 7.4 - u * 3.2) * 0.32 +
          Math.sin((u + v) * Math.PI * 11) * 0.16
        ) * reliefAmp * fade
        positions.setZ(i, relief)
      }
      positions.needsUpdate = true
      terrainGeometry.computeVertexNormals()
      const plane = new THREE.Mesh(
        terrainGeometry,
        new THREE.MeshStandardMaterial({
          map: tex,
          transparent: true,
          opacity: 0.42,
          roughness: 1,
          side: THREE.DoubleSide,
          depthWrite: false
        })
      )
      plane.rotation.x = -Math.PI / 2
      plane.position.set(toX(groundCenterX), 0, toZ(groundCenterY))
      plane.renderOrder = 1
      group.add(plane)
    }).catch(() => {})
  }

  // 真实 CAD 矢量线稿：来自 PDF 的灰色线对象，不用程序臆造建筑替代。
  const cadSegments = data.cad_lines || []
  if (cadSegments.length) {
    const positions = new Float32Array(cadSegments.length * 6)
    cadSegments.forEach((segment, index) => {
      const a = segment[0], b = segment[1]
      positions[index * 6] = toX(a[0])
      positions[index * 6 + 1] = cadLift
      positions[index * 6 + 2] = toZ(a[1])
      positions[index * 6 + 3] = toX(b[0])
      positions[index * 6 + 4] = cadLift
      positions[index * 6 + 5] = toZ(b[1])
    })
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3))
    const cadLines = new THREE.LineSegments(
      geometry,
      new THREE.LineBasicMaterial({ color: 0x355b78, transparent: true, opacity: 0.82 })
    )
    cadLines.renderOrder = 2
    group.add(cadLines)
  }

  // 图中识别的真实圆形场地（莲花广场）：按米制半径生成平台和同心圆环。
  ;(data.circles || []).forEach((circle) => {
    const radii = (circle.radii || []).filter((r) => r > 0).sort((a, b) => a - b)
    if (!radii.length) return
    const outer = radii[radii.length - 1]
    const [mx, my] = circle.center || [0, 0]
    const platformHeight = Math.max(0.5, extent * 0.008)
    const platform = new THREE.Mesh(
      new THREE.CylinderGeometry(outer, outer * 1.015, platformHeight, 72),
      new THREE.MeshStandardMaterial({ color: 0xb8c9d0, roughness: 0.82, metalness: 0.04 })
    )
    platform.position.set(toX(mx), cadLift + platformHeight / 2, toZ(my))
    platform.receiveShadow = true
    group.add(platform)
    radii.forEach((radius, index) => {
      const ring = new THREE.Mesh(
        new THREE.TorusGeometry(radius, Math.max(0.16, extent * 0.0018), 10, 72),
        new THREE.MeshStandardMaterial({
          color: index === radii.length - 1 ? 0x314f69 : 0x5c7890,
          emissive: 0x19344d,
          emissiveIntensity: 0.25,
          roughness: 0.55
        })
      )
      ring.rotation.x = Math.PI / 2
      ring.position.set(toX(mx), cadLift + platformHeight + 0.08, toZ(my))
      group.add(ring)
    })
    const circleLabel = makePipeLabel(
      `${circle.name || '圆形场地'} · 同心圆 ${radii.length} 层`,
      '#6fc3ff',
      labelSize * 0.86
    )
    circleLabel.position.set(toX(mx), cadLift + labelSize * 1.2, toZ(my))
    group.add(circleLabel)
  })

  // 地表与地下参考网格，突出垂向空间关系
  const surfaceGrid = new THREE.GridHelper(extent * 1.08, 24, 0x5c8da3, 0xb7cbd3)
  surfaceGrid.position.y = 0.08
  surfaceGrid.material.transparent = true
  surfaceGrid.material.opacity = 0.2
  surfaceGrid.material.depthWrite = false
  group.add(surfaceGrid)
  const depthGrid = new THREE.GridHelper(extent * 1.08, 24, 0x2d7bd1, 0x7bb6ff)
  depthGrid.position.y = -depth
  depthGrid.material.transparent = true
  depthGrid.material.opacity = 0.24
  depthGrid.material.depthWrite = false
  group.add(depthGrid)

  // 管道（圆管）
  const pipeMat = new THREE.MeshStandardMaterial({
    color: 0x10d7b0,
    emissive: 0x007a64,
    emissiveIntensity: 0.72,
    roughness: 0.3,
    metalness: 0.35
  })
  const pipeTraceMat = new THREE.MeshBasicMaterial({ color: 0x16f0b8 })
  for (const pl of pipes) {
    if (!pl || pl.length < 2) continue
    const pts = pl.map((p) => new THREE.Vector3(toX(p[0]), (p[2] ?? -actualDepth) * verticalScale, toZ(p[1])))
    const curve = new THREE.CatmullRomCurve3(pts, false, 'centripetal')
    const tube = new THREE.Mesh(
      new THREE.TubeGeometry(curve, THREE.MathUtils.clamp(pts.length * 10, 24, 220), visualR, 12, false),
      pipeMat
    )
    tube.castShadow = true
    tube.renderOrder = 3
    group.add(tube)
    // 地表投影：即使视角较俯，也能清楚看到与图纸一致的绿色管网走向
    const tracePts = pts.map((point) => new THREE.Vector3(point.x, cadLift + 0.32, point.z))
    const traceCurve = new THREE.CatmullRomCurve3(tracePts, false, 'centripetal')
    const trace = new THREE.Mesh(
      new THREE.TubeGeometry(traceCurve, THREE.MathUtils.clamp(pts.length * 10, 24, 220), visualR * 0.19, 8, false),
      pipeTraceMat
    )
    trace.renderOrder = 5
    group.add(trace)
  }

  // 节点（声呐棒）：竖杆从地下伸到地上，带顶球，突出纵向 3D
  const nodeMat = new THREE.MeshStandardMaterial({ color: 0xc03dff, emissive: 0x5a087d, emissiveIntensity: 0.55, roughness: 0.35, metalness: 0.1 })
  const rodGeo = new THREE.CylinderGeometry(visualR * 0.35, visualR * 0.35, nodeTop + depth, 10)
  rodGeo.translate(0, (nodeTop - depth) / 2, 0)
  const nodeBaseGeo = new THREE.RingGeometry(visualR * 1.3, visualR * 1.8, 24)
  let nodeIndex = 0
  for (const k in nodes) {
    const n = nodes[k]
    const rod = new THREE.Mesh(rodGeo, nodeMat)
    rod.position.set(toX(n.x), 0, toZ(n.y))
    group.add(rod)
    const tip = new THREE.Mesh(new THREE.SphereGeometry(visualR * 1.35, 14, 10), nodeMat)
    tip.position.set(toX(n.x), nodeTop + 0.1, toZ(n.y))
    group.add(tip)
    const base = new THREE.Mesh(nodeBaseGeo, new THREE.MeshBasicMaterial({ color: 0xc03dff, transparent: true, opacity: 0.7, side: THREE.DoubleSide }))
    base.rotation.x = -Math.PI / 2
    base.position.set(toX(n.x), 0.1, toZ(n.y))
    group.add(base)
    const label = makePipeLabel(k, '#d45cff', labelSize)
    const side = nodeIndex % 2 === 0 ? -1 : 1
    label.position.set(
      toX(n.x) + side * Math.max(labelSize * 0.9, spanX * 0.055),
      nodeTop + labelSize * (0.5 + (nodeIndex % 3) * 0.2),
      toZ(n.y)
    )
    group.add(label)
    nodeIndex += 1
  }

  // 漏点：吴阔定位红色、人工定位蓝色，均用竖旗 + 脉冲球 + 标签
  const wukuoMat = new THREE.MeshStandardMaterial({ color: 0xff332d, emissive: 0x9c0800, emissiveIntensity: 0.8, roughness: 0.28 })
  const manualMat = new THREE.MeshStandardMaterial({ color: 0x2f7df6, emissive: 0x003aa8, emissiveIntensity: 0.8, roughness: 0.28 })
  const poleGeo = new THREE.CylinderGeometry(visualR * 0.28, visualR * 0.28, leakTop + depth, 8)
  poleGeo.translate(0, (leakTop - depth) / 2, 0)
  const leakBaseGeo = new THREE.RingGeometry(visualR * 1.5, visualR * 2.15, 24)
  for (const lk of leaks) {
    const p = lk.point
    const manual = lk.type === 'leak_manual'
    const mat = manual ? manualMat : wukuoMat
    const accent = manual ? '#4a91ff' : '#ff5148'
    const pole = new THREE.Mesh(poleGeo, mat)
    pole.position.set(toX(p[0]), 0, toZ(p[1]))
    group.add(pole)
    const ball = new THREE.Mesh(new THREE.SphereGeometry(visualR * (manual ? 1.35 : 1.65), 14, 10), mat)
    ball.position.set(toX(p[0]), leakTop + 0.12, toZ(p[1]))
    group.add(ball)
    const base = new THREE.Mesh(leakBaseGeo, new THREE.MeshBasicMaterial({ color: manual ? 0x2f7df6 : 0xff332d, transparent: true, opacity: 0.8, side: THREE.DoubleSide }))
    base.rotation.x = -Math.PI / 2
    base.position.set(toX(p[0]), 0.12, toZ(p[1]))
    group.add(base)
    pulseMarkers.push({ mesh: ball, base: visualR * 1.5, phase: Math.random() * 6.28 })
    const name = lk.name || (manual ? '人工定位' : '吴阔定位')
    const distance = lk.distance_m != null ? ` · ${lk.distance_m}m` : ''
    const label = makePipeLabel(`${name}${distance}`, accent, labelSize * 1.06)
    label.position.set(
      toX(p[0]) + (manual ? 1 : -1) * Math.max(labelSize * 1.15, spanX * 0.07),
      leakTop + labelSize * (manual ? 0.25 : 0.92),
      toZ(p[1])
    )
    group.add(label)
  }

  // 环境体块（建筑/亭子/园路/广场/保护区/设施，JSON 勾绘，米制坐标）
  const envColors = { building: 0xd0d6dd, road: 0x8a9099, plaza: 0xb9bfc7, facility: 0x3aa06a, pavilion: 0xc8a05a, boundary: 0x66b8e8 }
  const envHeights = { building: 8, road: 0.25, plaza: 0.2, facility: 1.5, pavilion: 4, boundary: 1.5 }
  for (const env of data.environment || []) {
    const type = env.type || 'facility'
    const color = envColors[type] || 0xcccccc
    if (env.point) {
      const p = env.point
      const m = new THREE.Mesh(new THREE.SphereGeometry(visualR * 2, 8, 8), new THREE.MeshStandardMaterial({ color }))
      m.position.set(toX(p[0]), 0.5, toZ(p[1]))
      group.add(m)
      continue
    }
    const pts = (env.points || []).map((p) => [toX(p[0]), toZ(p[1])])
    if (pts.length < 3) continue
    const h = envHeights[type] || 2
    const shape = new THREE.Shape()
    shape.moveTo(pts[0][0], pts[0][1])
    for (let i = 1; i < pts.length; i += 1) shape.lineTo(pts[i][0], pts[i][1])
    shape.closePath()
    const geo = new THREE.ExtrudeGeometry(shape, { depth: h, bevelEnabled: false })
    geo.rotateX(-Math.PI / 2)
    const mesh = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color, roughness: 0.7 }))
    mesh.castShadow = true
    mesh.receiveShadow = true
    group.add(mesh)
  }

  const depthLabel = makePipeLabel(`管顶相对埋深 ${actualDepth.toFixed(1)}m · 纵向上视放大 ×${verticalScale.toFixed(1)}`, '#36a9d8', labelSize * 0.92)
  depthLabel.position.set(-spanX * 0.36, -depth - labelSize * 0.4, spanY * 0.38)
  group.add(depthLabel)
  scene.add(group)
  const b = { length: spanX, width: spanY, minElevation: -depth - labelSize, maxElevation: leakTop + labelSize }
  updateStats(pipes.reduce((n, pl) => n + pl.length, 0), b)
  updateGrid(b)
  frameScene(b)
}

async function parsePipeFile(file) {
  if (!file) return
  pipeLoading.value = true
  sceneError.value = '正在解析管网图…'
  try {
    const form = new FormData()
    form.append('file', file)
    const calibFile = pipeCalibInput.value?.files?.[0]
    if (calibFile) form.append('calib', await calibFile.text())
    const res = await fetch('/agent/api/pipe/parse', { method: 'POST', body: form })
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || data.message || '管网图解析失败')
    sceneMode.value = 'pipe'
    showPoints.value = false
    showWater.value = false
    showBanks.value = false
    fileName.value = `${file.name} · 管网`
    buildPipeModel(data)
    const c = data.counts || {}
    const kind = data.auto ? 'CAD 矢量自动识别' : '校准数据建模'
    sceneError.value = `已解析（${kind}）：管段 ${c.segments || 0} 条 · 节点 ${Object.keys(data.nodes || {}).length} 个 · 定位点 ${c.leaks || 0} 个 · 点云 ${c.points || 0} 点`
  } catch (e) {
    console.error('[pipe-3d]', e)
    sceneError.value = e instanceof Error ? `管网建模失败：${e.message}` : '管网图解析失败'
  } finally {
    pipeLoading.value = false
  }
}

async function loadPipeDrawing(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  await parsePipeFile(file)
}

async function loadSamplePipeDrawing() {
  if (pipeLoading.value) return
  pipeLoading.value = true
  sceneError.value = '正在载入江寺公园漏点定位图…'
  try {
    const res = await fetch(PIPE_SAMPLE_URL)
    if (!res.ok) throw new Error(`示例图纸加载失败（${res.status}）`)
    const blob = await res.blob()
    const file = new File([blob], '江寺公园漏点定位图2026.05.26.pdf', { type: 'application/pdf' })
    await parsePipeFile(file)
  } catch (e) {
    sceneError.value = e instanceof Error ? e.message : '示例图纸加载失败'
    pipeLoading.value = false
  }
}

function downloadText(filename, content) {
  const blob = new Blob([content], { type: 'text/plain;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

function downloadPipeFile(kind) {
  if (!pipeFiles || !pipeFiles[kind]) return
  const names = { obj: 'pipe_network.obj', ply: 'pipe_cloud.ply', pcd: 'pipe_cloud.pcd' }
  downloadText(names[kind], pipeFiles[kind])
}

function addSky() {
  const geometry = new THREE.SphereGeometry(2000, 32, 16)
  const material = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    depthWrite: false,
    fog: false,
    uniforms: {
      uTop: { value: new THREE.Color(0x4f8fc9) },
      uMid: { value: new THREE.Color(0xa8d2e8) },
      uHorizon: { value: new THREE.Color(0xf2e7d0) },
      uSunDir: { value: new THREE.Vector3(-0.47, 0.62, 0.32).normalize() },
      uTime: { value: 0 },
      uStars: { value: 0 }
    },
    vertexShader: `
      varying vec3 vDir;
      void main() {
        vDir = normalize(position);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      uniform vec3 uTop;
      uniform vec3 uMid;
      uniform vec3 uHorizon;
      uniform vec3 uSunDir;
      uniform float uTime;
      uniform float uStars;
      varying vec3 vDir;

      float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123); }
      float vnoise(vec2 p) {
        vec2 i = floor(p);
        vec2 f = fract(p);
        f = f * f * (3.0 - 2.0 * f);
        float a = hash(i);
        float b = hash(i + vec2(1.0, 0.0));
        float c = hash(i + vec2(0.0, 1.0));
        float d = hash(i + vec2(1.0, 1.0));
        return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
      }
      float fbm(vec2 p) {
        float v = 0.0;
        float a = 0.5;
        for (int i = 0; i < 5; i++) {
          v += a * vnoise(p);
          p = p * 2.03 + vec2(17.3, 9.1);
          a *= 0.5;
        }
        return v;
      }

      void main() {
        vec3 d = normalize(vDir);
        float h = clamp(d.y, -0.05, 1.0);
        vec3 col = mix(uHorizon, uMid, smoothstep(0.0, 0.42, h));
        col = mix(col, uTop, smoothstep(0.42, 1.0, h));

        float sun = max(dot(d, uSunDir), 0.0);
        col += vec3(1.0, 0.9, 0.72) * pow(sun, 400.0) * 1.8;
        col += vec3(1.0, 0.78, 0.5) * pow(sun, 26.0) * 0.14;

        if (d.y > 0.03) {
          vec2 cuv = d.xz / (d.y + 0.12) * 0.9 + vec2(uTime * 0.012, uTime * 0.004);
          float n = fbm(cuv);
          float cloud = smoothstep(0.55, 0.78, n);
          float fade = smoothstep(0.03, 0.55, d.y);
          vec3 cloudCol = mix(vec3(0.92, 0.94, 0.97), vec3(1.0, 0.98, 0.94), smoothstep(0.6, 0.9, n));
          col = mix(col, cloudCol, cloud * 0.72 * fade);
        }

        if (uStars > 0.5 && d.y > 0.02) {
          vec2 cell = floor(d.xz / (d.y + 0.25) * 60.0);
          float s = hash(cell);
          float star = step(0.995, s);
          float twinkle = 0.55 + 0.45 * sin(uTime * 2.5 + s * 41.0);
          col += vec3(0.9, 0.95, 1.0) * star * twinkle * 0.9;
        }

        gl_FragColor = vec4(col, 1.0);
      }
    `
  })
  sky = new THREE.Mesh(geometry, material)
  sky.renderOrder = -1
  sky.frustumCulled = false
  scene.add(sky)
}

function initScene() {
  if (!viewport.value) return
  scene = new THREE.Scene()
  scene.background = new THREE.Color(0xd8e9f2)
  scene.fog = new THREE.Fog(0xd8e9f2, 245, 410)

  camera = new THREE.PerspectiveCamera(42, 1, 0.1, 12000)
  camera.position.set(174, 132, 194)

  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.18
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = THREE.PCFShadowMap
  renderer.domElement.className = 'river-canvas'
  renderer.domElement.setAttribute('aria-label', '可交互的三维河道点云场景')
  viewport.value.appendChild(renderer.domElement)

  hemisphereLight = new THREE.HemisphereLight(0xfff1dd, 0x8b8577, 1.9)
  scene.add(hemisphereLight)
  sunLight = new THREE.DirectionalLight(0xffdfae, 2.8)
  sunLight.position.set(-80, 140, 50)
  sunLight.castShadow = true
  sunLight.shadow.mapSize.set(2048, 2048)
  sunLight.shadow.camera.near = 1
  sunLight.shadow.camera.far = 600
  sunLight.shadow.bias = -0.0004
  sunLight.shadow.normalBias = 0.6
  scene.add(sunLight)
  scene.add(sunLight.target)

  addSky()

  gridHelper = new THREE.GridHelper(240, 24, 0xa5b7bc, 0xcbd6d8)
  gridHelper.material.transparent = true
  gridHelper.material.opacity = 0.4
  scene.add(gridHelper)

  marker = new THREE.Mesh(
    new THREE.SphereGeometry(1.05, 16, 12),
    new THREE.MeshBasicMaterial({ color: 0xf05e47 })
  )
  marker.visible = false
  scene.add(marker)

  controls = new OrbitControls(camera, renderer.domElement)
  controls.enableDamping = true
  controls.dampingFactor = 0.06
  controls.maxPolarAngle = Math.PI * 0.48
  controls.update()

  onKeyDownHandler = (e) => { flyKeys[e.code] = true }
  onKeyUpHandler = (e) => { flyKeys[e.code] = false }
  window.addEventListener('keydown', onKeyDownHandler)
  window.addEventListener('keyup', onKeyUpHandler)

  raycaster.params.Points.threshold = 1.2
  resizeObserver = new ResizeObserver(resizeScene)
  resizeObserver.observe(viewport.value)
  resizeScene()
  renderDemo(appliedParams.value)
  renderLoop()
}

function resizeScene() {
  if (!renderer || !camera || !viewport.value) return
  const { width, height } = viewport.value.getBoundingClientRect()
  if (!width || !height) return
  renderer.setSize(width, height, false)
  camera.aspect = width / height
  camera.updateProjectionMatrix()
}

function renderLoop() {
  if (!renderer || !scene || !camera) return
  animationFrame = requestAnimationFrame(renderLoop)
  const now = performance.now() / 1000
  const dt = Math.min(0.1, now - (lastFrameTime || now))
  lastFrameTime = now
  if (waterUniforms) waterUniforms.uTime.value = now
  if (sky?.material?.uniforms?.uTime) sky.material.uniforms.uTime.value = now
  if (flythroughActive) updateFlythrough(dt)
  else if (flyMode.value) updateFly(dt)
  else controls?.update()
  updateFireflies(now)
  updateMist(now)
  updateWeather(dt)
  updatePulseMarkers(now)
  renderer.render(scene, camera)
}

function updatePulseMarkers(now) {
  for (const m of pulseMarkers) {
    const t = Math.sin(now * 3 + m.phase)
    const s = 1 + 0.35 * t
    m.mesh.scale.setScalar(s)
    if (m.mesh.material) m.mesh.material.emissiveIntensity = 0.6 + 0.9 * (0.5 + 0.5 * t)
  }
}

function resetView() {
  if (!camera || !controls) return
  const bounds = sceneStats.value
  frameScene({
    length: bounds.length,
    width: bounds.width,
    minElevation: bounds.minElevation,
    maxElevation: bounds.maxElevation
  })
  selectedPoint.value = null
  if (marker) marker.visible = false
}

function inspectPoint(event) {
  if (!renderer || !camera || !pointerStart) return
  if (flyMode.value || flythroughActive) return
  const moved = Math.hypot(event.clientX - pointerStart.x, event.clientY - pointerStart.y)
  pointerStart = null
  if (moved > 8) return

  const rect = renderer.domElement.getBoundingClientRect()
  pointer.set(
    ((event.clientX - rect.left) / rect.width) * 2 - 1,
    -((event.clientY - rect.top) / rect.height) * 2 + 1
  )
  raycaster.setFromCamera(pointer, camera)

  if (annotationMode.value) {
    const targets = [terrainSurface, waterSurface].filter(Boolean)
    const hit = raycaster.intersectObjects(targets, false)[0]
    if (hit) placeAnnotation(hit.point)
    return
  }

  if (placementMode.value) {
    const hit = raycaster.intersectObject(terrainSurface)[0]
    if (hit) placeObject(placementType.value, hit.point)
    return
  }

  if (!pointCloud || !showPoints.value) return
  const hit = raycaster.intersectObject(pointCloud)[0]
  if (!hit || hit.index === undefined) return

  const coords = pointCloud.userData.sourceCoordinates
  const offset = hit.index * 3
  selectedPoint.value = {
    index: hit.index + 1,
    x: coords[offset].toFixed(3),
    y: coords[offset + 1].toFixed(3),
    elevation: coords[offset + 2].toFixed(3)
  }
  marker.position.copy(hit.point)
  marker.visible = true
}

function togglePoints() {
  showPoints.value = !showPoints.value
  if (pointCloud) pointCloud.visible = showPoints.value
  if (!showPoints.value) {
    selectedPoint.value = null
    if (marker) marker.visible = false
  }
}

function toggleWater() {
  if (sceneMode.value === 'imported') return
  showWater.value = !showWater.value
  if (waterSurface) waterSurface.visible = showWater.value
}

function toggleBanks() {
  if (sceneMode.value === 'imported') return
  showBanks.value = !showBanks.value
  if (bankLines) bankLines.visible = showBanks.value
}

onMounted(initScene)
onBeforeUnmount(() => {
  cancelAnimationFrame(animationFrame)
  resizeObserver?.disconnect()
  controls?.dispose()
  pointerControls?.dispose()
  window.removeEventListener('keydown', onKeyDownHandler)
  window.removeEventListener('keyup', onKeyUpHandler)
  if (scene) {
    scene.traverse((object) => {
      object.geometry?.dispose()
      if (Array.isArray(object.material)) object.material.forEach((material) => material.dispose())
      else object.material?.dispose()
    })
  }
  groundTexture?.dispose()
  renderer?.dispose()
})
</script>

<template>
  <div class="river-page">
    <section class="summary-row">
      <div class="intro">
        <div class="eyebrow"><span class="live-dot" />三维空间预览</div>
        <h2>河道点云场景</h2>
        <p>带动态水面、植被与岸线地形的可交互河道，支持旋转、缩放和点位查看。</p>
      </div>
      <div class="demo-note" :class="{ imported: sceneMode === 'imported' }">
        <span>{{ sceneMode === 'demo' ? '模拟数据' : '实测点云' }}</span>
        {{ sceneMode === 'demo' ? '可调整参数生成；非真实测绘成果' : fileName }}
      </div>
    </section>

    <section class="stats">
      <article class="stat-card">
        <span class="stat-icon cyan">点</span>
        <div><small>{{ pointLabel }}</small><strong>{{ sceneStats.points.toLocaleString() }} <i>点</i></strong></div>
      </article>
      <article class="stat-card">
        <span class="stat-icon blue">↔</span>
        <div><small>河道长度</small><strong>{{ sceneStats.length.toFixed(1) }} <i>m</i></strong></div>
      </article>
      <article class="stat-card">
        <span class="stat-icon green">⌁</span>
        <div><small>横向跨度</small><strong>{{ sceneStats.width.toFixed(1) }} <i>m</i></strong></div>
      </article>
      <article class="stat-card">
        <span class="stat-icon amber">⌖</span>
        <div><small>高程范围</small><strong>{{ sceneStats.minElevation.toFixed(2) }}–{{ sceneStats.maxElevation.toFixed(2) }} <i>m</i></strong></div>
      </article>
    </section>

    <section class="controls-card">
      <div class="controls-heading">
        <div>
          <strong>调整河道模型</strong>
          <span>修改参数后点击“应用”，场景将重新生成</span>
        </div>
        <span class="data-mode">参数建模 · 非实测</span>
      </div>
      <form class="parameter-grid" @submit.prevent="applyModelParams">
        <label>河道长度 <span>m</span><input v-model.number="modelParams.length" type="number" min="30" max="1000" step="10"></label>
        <label>场景宽度 <span>m</span><input v-model.number="modelParams.width" type="number" min="20" max="300" step="5"></label>
        <label>河槽宽度 <span>m</span><input v-model.number="modelParams.channelWidth" type="number" min="5" max="120" step="1"></label>
        <label>河床深度 <span>m</span><input v-model.number="modelParams.depth" type="number" min="1" max="40" step="0.5"></label>
        <label>水位高程 <span>m</span><input v-model.number="modelParams.waterLevel" type="number" min="0" max="50" step="0.5"></label>
        <label>弯道幅度 <span>m</span><input v-model.number="modelParams.meander" type="number" min="0" max="60" step="1"></label>
        <label>采样密度 <span>点/100m</span><input v-model.number="modelParams.density" type="number" min="40" max="300" step="10"></label>
        <button class="apply-button" type="submit">应用参数</button>
      </form>

      <div class="import-row">
        <div class="import-copy">
          <strong>或导入真实点云</strong>
          <span>CSV / XYZ / TXT，每行 X,Y,Z（Z 为高程）；最多 250,000 点、20 MB</span>
        </div>
        <input ref="fileInput" class="file-input" type="file" accept=".csv,.xyz,.txt,text/plain,text/csv" @change="loadPointFile">
        <button class="upload-button" type="button" @click="openFilePicker">选择点云文件</button>
        <button class="example-button" type="button" @click="downloadExample">下载示例 CSV</button>
      </div>
      <div class="import-row">
        <div class="import-copy">
          <strong>或图片生成三维河道</strong>
          <span>导入航拍/卫星图：识别河道生成水面，并按图片内容自动生成场景（城市→道路建筑 / 山川田地→植被）</span>
        </div>
        <input ref="heightmapInput" class="file-input" type="file" accept="image/*" @change="loadHeightmap">
        <button class="upload-button" type="button" @click="heightmapInput?.click()">导入图片</button>
        <input ref="mapInput" class="file-input" type="file" accept="image/*" @change="loadMap">
        <button class="example-button" type="button" @click="mapInput?.click()">另贴纹理</button>
        <button class="apply-button" type="button" @click="restoreDemo">恢复默认河道</button>
      </div>
      <div class="import-row">
        <div class="import-copy">
          <strong>或导入 CAD（DXF）建模</strong>
          <span>解析 DXF 线段/多段线/圆弧为管道、圆为检查井、文字为标注（后端 ezdxf 精确解析）</span>
        </div>
        <input ref="dxfInput" class="file-input" type="file" accept=".dxf,.DXF" @change="loadDxf">
        <button class="upload-button" type="button" @click="dxfInput?.click()">导入 DXF</button>
        <button class="apply-button" type="button" @click="restoreDemo">恢复默认河道</button>
      </div>
      <div class="import-row">
        <div class="import-copy">
          <strong>或导入 PDF（含 CAD 矢量）</strong>
          <span>提取 PDF 里的矢量线/圆弧/矩形为管线、文字为标注（扫描件只能当图片，抽不出线）</span>
        </div>
        <input ref="pdfInput" class="file-input" type="file" accept=".pdf,.PDF" @change="loadPdf">
        <button class="upload-button" type="button" @click="pdfInput?.click()">导入 PDF</button>
        <button class="apply-button" type="button" @click="restoreDemo">恢复默认河道</button>
      </div>
      <div class="import-row">
        <div class="import-copy">
          <strong>或导入给水管网漏点定位图</strong>
          <span>上传江寺公园这类 CAD/扫描 PDF：自动识别绿色管线、声呐节点、吴阔/人工定位点 → 三维地下管网，可下载 OBJ/PLY/PCD</span>
        </div>
        <input ref="pipePdfInput" class="file-input" type="file" accept=".pdf,.PDF" @change="loadPipeDrawing">
        <button class="upload-button" type="button" :disabled="pipeLoading" @click="pipePdfInput?.click()">导入管网 PDF</button>
        <button class="apply-button sample-pipe-button" type="button" :disabled="pipeLoading" @click="loadSamplePipeDrawing">
          {{ pipeLoading ? '正在解析…' : '加载江寺公园示例' }}
        </button>
        <input ref="pipeCalibInput" class="file-input" type="file" accept=".json,.JSON">
        <button class="example-button" type="button" @click="pipeCalibInput?.click()">选校准 JSON</button>
        <button class="apply-button" type="button" @click="restoreDemo">恢复默认河道</button>
      </div>
      <div v-if="pipeFiles" class="import-row">
        <div class="import-copy"><strong>下载三维成果</strong><span>管网网格 + 点云（含 pipe/logger/leak 语义类）</span></div>
        <button class="upload-button" type="button" @click="downloadPipeFile('obj')">下载 OBJ</button>
        <button class="example-button" type="button" @click="downloadPipeFile('ply')">下载 PLY</button>
        <button class="example-button" type="button" @click="downloadPipeFile('pcd')">下载 PCD</button>
      </div>
      <p v-if="sceneError" class="scene-error" role="status">{{ sceneError }}</p>
    </section>

    <section class="viewer-card">
      <header class="viewer-toolbar">
        <div class="scene-name">
          <span class="scene-mark">河</span>
          <div><strong>{{ sceneMode === 'demo' ? '参数化河道模型' : sceneMode === 'heightmap' ? '图片生成地形' : sceneMode === 'dxf' ? 'CAD 建模' : sceneMode === 'pipe' ? '给水管网模型' : '实测点云' }}</strong><small>{{ sourceLabel }} · 单位：m</small></div>
        </div>
        <div class="toolbar-actions">
          <button :class="{ active: showPoints }" @click="togglePoints"><span class="tiny-dot" />点云</button>
          <button :class="{ active: showWater }" :disabled="sceneMode === 'imported'" @click="toggleWater"><span class="water-icon" />水面</button>
          <button :class="{ active: showBanks }" :disabled="sceneMode === 'imported'" @click="toggleBanks"><span class="bank-icon" />岸线</button>
          <button :class="{ active: placementMode }" :disabled="sceneMode === 'imported'" @click="togglePlacement"><span class="place-icon" />放置</button>
          <button :class="{ active: annotationMode }" :disabled="sceneMode === 'imported'" @click="toggleAnnotation"><span class="annot-icon" />标注</button>
          <button :disabled="sceneMode === 'imported'" @click="autoAnnotate"><span class="ai-icon" />AI 标注</button>
          <span class="toolbar-sep" />
          <button :class="{ active: timeOfDay === 'day' }" @click="timeOfDay = 'day'; applyTimeOfDay()">☀ 白天</button>
          <button :class="{ active: timeOfDay === 'dusk' }" @click="timeOfDay = 'dusk'; applyTimeOfDay()">🌇 黄昏</button>
          <button :class="{ active: timeOfDay === 'night' }" @click="timeOfDay = 'night'; applyTimeOfDay()">🌙 夜晚</button>
          <button :class="{ active: weatherMode === 'clear' }" @click="setWeather('clear')">🌤 晴</button>
          <button :class="{ active: weatherMode === 'rain' }" @click="setWeather('rain')">🌧 雨</button>
          <button :class="{ active: weatherMode === 'snow' }" @click="setWeather('snow')">❄ 雪</button>
          <span class="toolbar-sep" />
          <button @click="setCameraPreset('bird')">鸟瞰</button>
          <button @click="setCameraPreset('river')">沿河</button>
          <button :class="{ active: flyMode }" :disabled="sceneMode === 'imported'" @click="toggleFlyMode">✈ 漫游</button>
          <button :disabled="sceneMode === 'imported'" @click="startFlythrough">🎬 穿越</button>
          <button class="reset-button" @click="resetView"><span>⟲</span>重置</button>
        </div>
      </header>

      <div class="scene-wrap">
        <div ref="viewport" class="scene-viewport" @pointerdown="pointerStart = { x: $event.clientX, y: $event.clientY }"
             @pointerup="inspectPoint" />
        <div class="scene-badge"><span />{{ sceneMode === 'demo' ? '参数化地形 · 模拟' : sceneMode === 'pipe' ? '江寺公园地下管网 · 三维空间' : '导入点云 · 高程着色' }}</div>
        <div class="scene-axis">N <b>↑</b><span>河道走向</span></div>
        <div class="color-legend">
          <strong>高程着色 / {{ sceneStats.minElevation.toFixed(1) }}–{{ sceneStats.maxElevation.toFixed(1) }} m</strong>
          <div class="gradient-bar" />
          <div class="gradient-labels"><span>低</span><span>高</span></div>
        </div>
        <div v-if="selectedPoint" class="point-card">
          <button class="close-point" aria-label="关闭点位信息" @click="selectedPoint = null; marker.visible = false">×</button>
          <strong>采样点 #{{ selectedPoint.index.toLocaleString() }}</strong>
          <span>X {{ selectedPoint.x }} m</span>
          <span>Y {{ selectedPoint.y }} m</span>
          <span>Z / 高程 {{ selectedPoint.elevation }} m</span>
        </div>
        <div v-if="flyMode" class="scene-help"><span>WASD</span>移动 <i /> <span>空格/Shift</span>升降 <i /> <span>鼠标</span>看方向 <i /> <span>Esc</span>退出</div>
        <div v-else class="scene-help"><span>左键拖动</span>旋转 <i /> <span>滚轮</span>缩放 <i /> <span>点击点云</span>查看坐标</div>
        <div v-if="placementMode" class="placement-palette">
          <button :class="{ active: placementType === 'tree' }" @click="placementType = 'tree'">🌳 树</button>
          <button :class="{ active: placementType === 'building' }" @click="placementType = 'building'">🏢 楼</button>
          <button :class="{ active: placementType === 'light' }" @click="placementType = 'light'">💡 路灯</button>
          <button :class="{ active: placementType === 'rock' }" @click="placementType = 'rock'">🪨 岩石</button>
          <button @click="undoPlacement">↩ 撤销</button>
          <button @click="clearPlacements">🗑 清除</button>
          <span class="palette-hint">点击地形放置，可撤销/清除</span>
        </div>
        <div v-if="annotationMode" class="annotation-panel">
          <input v-model="annotationText" type="text" placeholder="输入标注文字（可留空用类型名）" maxlength="20" />
          <div class="annot-type-row">
            <button v-for="t in annotationTypeList" :key="t.key"
                    :class="{ active: annotationType === t.key }"
                    :style="annotationType === t.key ? { background: t.color, borderColor: t.color, color: '#fff' } : {}"
                    @click="annotationType = t.key">{{ t.icon }} {{ t.label }}</button>
          </div>
          <span class="palette-hint">点击河道或地形放置标注</span>
        </div>
        <div v-if="annotations.length" class="annotation-list">
          <strong>标注 ({{ annotations.length }})</strong>
          <div v-for="a in annotations" :key="a.id" class="annotation-item">
            <i class="annot-dot" :style="{ background: (ANNOTATION_TYPES[a.type] || ANNOTATION_TYPES.custom).color }" />
            <span :title="`X ${a.x} · Y ${a.y} · Z ${a.z}`">{{ a.text }}</span>
            <button @click="deleteAnnotation(a.id)" aria-label="删除标注">×</button>
          </div>
          <div class="annotation-legend">
            <span v-for="t in annotationTypeList" :key="t.key"><i :style="{ background: t.color }" />{{ t.label }}</span>
          </div>
        </div>
      </div>
    </section>

    <section class="below-row">
      <div class="info-card">
        <div class="info-icon">i</div>
        <div>
          <strong>{{ sceneMode === 'demo' ? '当前显示参数化模拟地形' : sceneMode === 'pipe' ? '当前显示地下管网三维模型' : '当前显示导入的原始点位' }}</strong>
          <p v-if="sceneMode === 'demo'">模拟形态用于交互预览，不替代真实地形；调整河槽宽度、深度和弯道幅度可立即查看变化。</p>
          <p v-else-if="sceneMode === 'pipe'">绿色圆管位于地面以下，亮色轨迹为同源管网投影；深蓝线稿来自 PDF 的真实 CAD 矢量，圆形平台对应图中莲花广场同心圆。紫色为声呐节点，红色为吴阔定位点，蓝色为人工定位点。</p>
          <p v-else>导入点云使用原始 XYZ 坐标，不自动补面或推断水面；水面/岸线仅在参数模拟模式中提供。</p>
        </div>
      </div>
      <div class="layer-card">
        <span class="layer-title">当前图层</span>
        <span><i class="legend-point" />地形点云</span>
        <span v-if="sceneMode === 'demo'"><i class="legend-water" />动态水面</span>
        <span v-if="sceneMode === 'demo'"><i class="legend-bank" />河岸边界</span>
        <span v-if="sceneMode === 'demo'"><i class="legend-tree" />植被 / 岩石</span>
        <span v-if="sceneMode === 'demo'"><i class="legend-building" />城市建筑</span>
        <span v-if="sceneMode === 'demo'"><i class="legend-road" />道路 / 桥梁</span>
        <span v-if="sceneMode === 'pipe'"><i class="legend-pipe" />地下管线</span>
        <span v-if="sceneMode === 'pipe'"><i class="legend-cad" />CAD 实际线稿</span>
        <span v-if="sceneMode === 'pipe'"><i class="legend-circle" />圆形广场</span>
        <span v-if="sceneMode === 'pipe'"><i class="legend-node" />声呐节点</span>
        <span v-if="sceneMode === 'pipe'"><i class="legend-leak" />吴阔定位</span>
        <span v-if="sceneMode === 'pipe'"><i class="legend-manual" />人工定位</span>
      </div>
    </section>
  </div>
</template>

<style scoped>
.river-page { max-width: 1540px; margin: 0 auto; color: #1b2f3d; }
.summary-row { display: flex; align-items: flex-end; justify-content: space-between; gap: 20px; margin-bottom: 16px; }
.eyebrow { display: flex; align-items: center; gap: 7px; color: #3b8c91; font-size: 11px; font-weight: 700; letter-spacing: .8px; text-transform: uppercase; }
.live-dot { width: 7px; height: 7px; border-radius: 50%; background: #45b995; box-shadow: 0 0 0 4px #45b99522; }
.intro h2 { margin: 7px 0 4px; font-size: 21px; letter-spacing: -.4px; }
.intro p { margin: 0; color: #70818b; font-size: 12.5px; }
.demo-note { display: flex; align-items: center; gap: 9px; color: #75858e; font-size: 11.5px; padding-bottom: 3px; }
.demo-note span { padding: 4px 8px; color: #997321; background: #fff6db; border: 1px solid #f4e8bd; border-radius: 5px; font-size: 10px; font-weight: 700; }
.demo-note.imported span { color: #267c5b; background: #e8f7ef; border-color: #ccebd9; }

.stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 14px; }
.stat-card { display: flex; align-items: center; gap: 12px; min-height: 72px; padding: 13px 15px; background: #fff; border: 1px solid #e7edf0; border-radius: 10px; box-shadow: 0 2px 6px #19344a05; }
.stat-icon { width: 34px; height: 34px; display: grid; place-items: center; border-radius: 9px; font-weight: 700; font-size: 13px; }
.stat-icon.cyan { color: #278e9d; background: #e7f7f8; }
.stat-icon.blue { color: #427ac2; background: #edf3fd; font-size: 20px; }
.stat-icon.green { color: #4a9b71; background: #eaf6ed; font-size: 20px; }
.stat-icon.amber { color: #bd8c30; background: #fff6e3; font-size: 19px; }
.stat-card small { display: block; color: #83919a; font-size: 11px; margin-bottom: 3px; }
.stat-card strong { display: block; font-size: 17px; font-weight: 700; letter-spacing: -.2px; font-variant-numeric: tabular-nums; }
.stat-card strong i { color: #87949c; font-size: 10px; font-style: normal; font-weight: 500; margin-left: 2px; }

.controls-card { margin-bottom: 14px; padding: 15px 16px 13px; background: #fff; border: 1px solid #e3eaed; border-radius: 10px; box-shadow: 0 2px 8px #19344a05; }
.controls-heading { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 13px; }
.controls-heading strong { display: block; color: #334d59; font-size: 12.5px; }
.controls-heading span:not(.data-mode) { display: block; margin-top: 3px; color: #89979e; font-size: 10.5px; }
.data-mode { padding: 5px 8px; color: #98762c; background: #fff7e2; border-radius: 5px; font-size: 10px; white-space: nowrap; }
.parameter-grid { display: grid; grid-template-columns: repeat(4, minmax(90px, 1fr)) auto; align-items: end; gap: 10px; }
.parameter-grid label { display: grid; grid-template-columns: 1fr auto; gap: 5px 4px; color: #657b84; font-size: 10.5px; }
.parameter-grid label span { color: #9aa6ab; font-size: 9px; }
.parameter-grid input { grid-column: 1 / -1; width: 100%; height: 32px; padding: 0 8px; color: #334d59; background: #fbfcfd; border: 1px solid #dfe7ea; border-radius: 6px; outline: none; font: inherit; font-size: 12px; font-variant-numeric: tabular-nums; }
.parameter-grid input:focus { border-color: #64a7ad; box-shadow: 0 0 0 3px #64a7ad1a; }
.apply-button, .upload-button, .example-button { height: 32px; padding: 0 12px; border: 1px solid #dce6e9; border-radius: 6px; font: inherit; font-size: 11px; white-space: nowrap; cursor: pointer; }
.apply-button { color: #fff; background: #347d83; border-color: #347d83; }
.apply-button:hover { background: #286d73; }
.import-row { display: flex; align-items: center; gap: 8px; margin-top: 13px; padding-top: 12px; border-top: 1px solid #edf1f2; }
.import-copy { display: grid; gap: 3px; margin-right: auto; }
.import-copy strong { color: #536d77; font-size: 10.5px; }
.import-copy span { color: #89979e; font-size: 9.5px; }
.file-input { display: none; }
.upload-button { color: #356a72; background: #f0f8f8; border-color: #d8ebeb; }
.upload-button:hover, .example-button:hover { background: #f6fafb; border-color: #bfd4d9; }
.example-button { color: #647a83; background: #fff; }
.sample-pipe-button { color: #fff; background: #7552d6; border-color: #7552d6; }
.sample-pipe-button:hover { background: #6240c0; }
.upload-button:disabled, .apply-button:disabled, .example-button:disabled { opacity: .55; cursor: wait; }
.scene-error { margin: 10px 0 0; padding: 8px 10px; color: #a44f35; background: #fff3ed; border-radius: 6px; font-size: 10.5px; }

.viewer-card { overflow: hidden; background: #fff; border: 1px solid #e1e9ec; border-radius: 11px; box-shadow: 0 5px 18px #17344808; }
.viewer-toolbar { min-height: 58px; display: flex; align-items: center; justify-content: space-between; gap: 14px; padding: 9px 16px; border-bottom: 1px solid #edf1f2; }
.scene-name { display: flex; align-items: center; gap: 10px; }
.scene-mark { width: 32px; height: 32px; display: grid; place-items: center; border-radius: 8px; color: #247e87; background: #e7f7f5; font-weight: 700; }
.scene-name strong { display: block; font-size: 12.5px; }
.scene-name small { display: block; margin-top: 2px; color: #89979e; font-size: 10px; }
.toolbar-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 5px; }
.toolbar-sep { width: 1px; height: 18px; background: #e2e9ec; margin: 0 2px; }
.toolbar-actions button { height: 30px; display: inline-flex; align-items: center; gap: 6px; padding: 0 10px; color: #819099; background: #fff; border: 1px solid transparent; border-radius: 6px; font: inherit; font-size: 11px; cursor: pointer; }
.toolbar-actions button:hover { color: #3b6973; background: #f7fafb; }
.toolbar-actions button.active { color: #336c74; background: #eff8f8; border-color: #e0efef; }
.toolbar-actions button:disabled { opacity: .42; cursor: not-allowed; }
.tiny-dot { width: 7px; height: 7px; border-radius: 50%; background: #36a5b1; box-shadow: 0 0 0 2px #36a5b122; }
.water-icon { width: 12px; height: 6px; border-top: 2px solid #54bfd0; border-bottom: 2px solid #54bfd088; transform: skewX(-24deg); }
.bank-icon { width: 10px; height: 8px; border-top: 2px solid #729884; border-left: 2px solid #729884; transform: skew(-25deg); }
.place-icon { width: 8px; height: 8px; border: 2px solid #c9802f; border-radius: 2px; }
.annot-icon { width: 9px; height: 9px; border-radius: 50% 50% 50% 0; background: #d08b3e; transform: rotate(-45deg); }
.ai-icon { width: 9px; height: 9px; background: #7a5fe0; transform: rotate(45deg); border-radius: 2px; box-shadow: 0 0 0 2px #7a5fe022; }
.toolbar-actions .reset-button { margin-left: 5px; color: #496574; border-color: #e2e9ec; }
.reset-button span { font-size: 17px; line-height: 1; }

.scene-wrap { position: relative; height: min(58vh, 570px); min-height: 400px; background: #eaf2f3; }
.scene-viewport { position: absolute; inset: 0; overflow: hidden; touch-action: none; }
.scene-viewport :deep(canvas) { display: block; width: 100%; height: 100%; }
.scene-badge { position: absolute; top: 14px; left: 15px; display: flex; align-items: center; gap: 7px; padding: 7px 10px; color: #52717b; background: #ffffffc9; border: 1px solid #ffffff; border-radius: 6px; box-shadow: 0 2px 8px #28434a0c; font-size: 10px; pointer-events: none; }
.scene-badge span { width: 6px; height: 6px; border-radius: 50%; background: #42aeb3; }
.scene-axis { position: absolute; top: 14px; right: 16px; display: grid; justify-items: center; color: #789098; font-size: 10px; pointer-events: none; }
.scene-axis b { color: #3d7f87; font-size: 17px; line-height: 1.1; }
.scene-axis span { margin-top: 3px; font-size: 9px; }
.color-legend { position: absolute; left: 15px; bottom: 45px; width: 112px; padding: 10px; color: #647a83; background: #ffffffd9; border: 1px solid #fff; border-radius: 7px; box-shadow: 0 2px 8px #28434a0c; pointer-events: none; }
.color-legend strong { display: block; margin-bottom: 8px; color: #4c646e; font-size: 10px; }
.gradient-bar { height: 7px; border-radius: 5px; background: linear-gradient(90deg, #2f6b52, #6f8a4f, #b09a62, #7fa258, #8f9a92); }
.gradient-labels { display: flex; justify-content: space-between; margin-top: 4px; color: #93a0a5; font-size: 9px; }
.point-card { position: absolute; top: 51px; right: 15px; min-width: 155px; display: grid; gap: 5px; padding: 11px 13px; color: #71838b; background: #fffffff0; border: 1px solid #fff; border-radius: 8px; box-shadow: 0 5px 18px #1c3e4c18; font-size: 10px; pointer-events: none; }
.point-card strong { margin-bottom: 2px; color: #334e5b; font-size: 11px; }
.close-point { position: absolute; top: 5px; right: 7px; color: #85959c; background: transparent; border: 0; font-size: 17px; cursor: pointer; pointer-events: auto; }
.scene-help { position: absolute; left: 50%; bottom: 12px; display: flex; align-items: center; gap: 5px; padding: 7px 11px; color: #819098; background: #ffffffc9; border: 1px solid #ffffff; border-radius: 20px; transform: translateX(-50%); white-space: nowrap; font-size: 9.5px; pointer-events: none; }
.scene-help span { color: #526e78; font-weight: 700; }
.scene-help i { height: 10px; border-left: 1px solid #d5dfe1; margin: 0 4px; }
.placement-palette { position: absolute; top: 14px; left: 50%; transform: translateX(-50%); display: flex; align-items: center; gap: 6px; padding: 7px 10px; background: #fffffff2; border: 1px solid #ffffff; border-radius: 8px; box-shadow: 0 4px 16px #1c3e4c22; }
.placement-palette button { height: 26px; padding: 0 9px; border: 1px solid #e3e9ec; border-radius: 5px; background: #fff; color: #5a7079; font: inherit; font-size: 11px; cursor: pointer; white-space: nowrap; }
.placement-palette button:hover { background: #f6fafb; }
.placement-palette button.active { color: #c9802f; background: #fff6ec; border-color: #f0d9c0; }
.palette-hint { color: #93a0a5; font-size: 9.5px; margin-left: 2px; white-space: nowrap; }
.annotation-panel { position: absolute; top: 14px; left: 50%; transform: translateX(-50%); display: grid; gap: 6px; padding: 8px 10px; background: #fffffff2; border: 1px solid #ffffff; border-radius: 8px; box-shadow: 0 4px 16px #1c3e4c22; }
.annotation-panel input { height: 28px; width: 260px; padding: 0 10px; border: 1px solid #dfe7ea; border-radius: 5px; color: #334d59; font: inherit; font-size: 12px; outline: none; }
.annotation-panel input:focus { border-color: #c9802f; }
.annot-type-row { display: flex; flex-wrap: wrap; gap: 4px; }
.annot-type-row button { height: 24px; padding: 0 8px; border: 1px solid #e3e9ec; border-radius: 5px; background: #fff; color: #5a7079; font: inherit; font-size: 11px; cursor: pointer; white-space: nowrap; }
.annot-type-row button:hover { background: #f6fafb; }
.annotation-list { position: absolute; left: 15px; top: 52px; max-width: 190px; max-height: calc(100% - 130px); overflow: auto; display: grid; gap: 6px; padding: 10px; background: #ffffffdd; border: 1px solid #ffffff; border-radius: 8px; box-shadow: 0 4px 16px #1c3e4c22; }
.annotation-list strong { color: #4c646e; font-size: 10.5px; }
.annotation-item { display: flex; align-items: center; justify-content: space-between; gap: 6px; color: #536d77; font-size: 10.5px; background: #f3f7f8; border-radius: 5px; padding: 4px 6px; }
.annotation-item span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.annotation-item button { width: 16px; height: 16px; display: grid; place-items: center; border: 0; background: transparent; color: #8a979d; font-size: 14px; cursor: pointer; line-height: 1; }
.annotation-item button:hover { color: #c04f3c; }
.annot-dot { width: 8px; height: 8px; border-radius: 50%; flex: 0 0 auto; }
.annotation-legend { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 4px; padding-top: 6px; border-top: 1px solid #edf1f2; }
.annotation-legend span { display: inline-flex; align-items: center; gap: 3px; color: #8a979d; font-size: 9px; }
.annotation-legend i { width: 7px; height: 7px; border-radius: 50%; }

.below-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: stretch; gap: 12px; margin-top: 12px; }
.info-card, .layer-card { display: flex; align-items: center; gap: 11px; padding: 12px 14px; background: #fff; border: 1px solid #e7edf0; border-radius: 9px; }
.info-icon { width: 22px; height: 22px; display: grid; flex: 0 0 auto; place-items: center; border-radius: 50%; color: #558995; background: #eaf5f5; font-family: Georgia, serif; font-weight: 700; font-style: italic; }
.info-card strong { display: block; margin-bottom: 3px; color: #536d77; font-size: 10.5px; }
.info-card p { margin: 0; color: #839098; font-size: 10px; line-height: 1.5; }
.layer-card { gap: 13px; color: #71838b; white-space: nowrap; font-size: 10px; }
.layer-title { color: #536a74; font-weight: 700; }
.layer-card span:not(.layer-title) { display: inline-flex; align-items: center; gap: 5px; }
.legend-point { width: 7px; height: 7px; border-radius: 50%; background: #43a9b3; }
.legend-water { width: 10px; height: 6px; border-radius: 2px; background: #3f9aa2; }
.legend-bank { width: 9px; height: 2px; background: #729884; }
.legend-tree { width: 0; height: 0; border-left: 5px solid transparent; border-right: 5px solid transparent; border-bottom: 9px solid #4c7a3c; }
.legend-building { width: 8px; height: 10px; background: #9aa3ad; border-radius: 1px; }
.legend-road { width: 10px; height: 3px; border-radius: 2px; background: #4a4f55; }
.legend-pipe { width: 13px; height: 4px; border-radius: 3px; background: #16d9b2; box-shadow: 0 0 0 2px #16d9b22e; }
.legend-cad { width: 12px; height: 2px; background: #355b78; transform: rotate(-18deg); }
.legend-circle { width: 10px; height: 10px; border: 2px solid #5c7890; border-radius: 50%; }
.legend-node { width: 8px; height: 8px; border-radius: 50%; background: #c03dff; }
.legend-leak { width: 8px; height: 8px; border-radius: 50%; background: #ff332d; }
.legend-manual { width: 8px; height: 8px; border-radius: 50%; background: #2f7df6; }

@media (max-width: 1050px) {
  .below-row { grid-template-columns: 1fr; }
  .layer-card { flex-wrap: wrap; }
  .parameter-grid { grid-template-columns: repeat(4, minmax(80px, 1fr)); }
  .apply-button { grid-column: 1 / -1; }
}
@media (max-width: 760px) {
  .summary-row { align-items: flex-start; flex-direction: column; gap: 10px; }
  .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
  .stat-card { min-height: 64px; padding: 10px; gap: 9px; }
  .stat-icon { width: 30px; height: 30px; }
  .stat-card strong { font-size: 15px; }
  .viewer-toolbar { align-items: flex-start; flex-direction: column; padding: 11px; }
  .toolbar-actions { width: 100%; flex-wrap: wrap; }
  .toolbar-actions button { padding: 0 8px; }
  .toolbar-actions .reset-button { margin-left: auto; }
  .controls-card { padding: 12px; }
  .parameter-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .apply-button { grid-column: 1 / -1; }
  .import-row { align-items: flex-start; flex-wrap: wrap; }
  .import-copy { width: 100%; margin-bottom: 4px; }
  .scene-wrap { height: 55vh; min-height: 360px; }
  .scene-help { bottom: 9px; max-width: calc(100% - 24px); font-size: 8px; }
  .color-legend { bottom: 43px; }
  .layer-card { gap: 9px; }
}
</style>
