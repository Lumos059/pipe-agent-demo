import * as THREE from 'three'

let renderer
let scene
let camera
let canvas
let model
let annotations = []
let annotationGroup
let width = 1200
let height = 700
let yaw = -0.42
let pitch = 0.43
let zoom = 1.12
let renderQueued = false
let target = new THREE.Vector3()

function world(x, y, elevation = 0) {
  return new THREE.Vector3(x - model.cx, elevation, -(y - model.cy))
}

function scheduleRender() {
  if (renderQueued) return
  renderQueued = true
  setTimeout(() => {
    renderQueued = false
    renderFrame()
  }, 0)
}

function renderFrame() {
  if (!renderer || !scene || !camera) return
  const radius = model.extent * 2.05 / zoom
  camera.position.set(
    target.x + radius * Math.cos(pitch) * Math.sin(yaw),
    target.y + radius * Math.sin(pitch),
    target.z + radius * Math.cos(pitch) * Math.cos(yaw)
  )
  camera.lookAt(target)
  camera.updateMatrixWorld()
  camera.updateProjectionMatrix()
  renderer.render(scene, camera)
  const points = annotations.map((item) => {
    const v = new THREE.Vector3(Number(item.x), Number(item.y), Number(item.z)).project(camera)
    return {
      id: item.id,
      type: item.type,
      text: item.text,
      x: (v.x * 0.5 + 0.5) * width,
      y: (-v.y * 0.5 + 0.5) * height,
      visible: v.z > -1 && v.z < 1
    }
  })
  canvas.convertToBlob({ type: 'image/png' })
    .then((blob) => self.postMessage({ type: 'frameBlob', blob, points }))
    .catch((error) => self.postMessage({ type: 'error', message: error?.message || String(error) }))
}

function addBuilding(group, building, index) {
  const palette = [0x9fb4c3, 0xb7c4cc, 0xc6bba8, 0x8fa9b8, 0xa9bcc5]
  const shape = new THREE.Shape()
  building.points.forEach(([x, y], i) => {
    const px = x - model.cx
    const py = y - model.cy
    if (i === 0) shape.moveTo(px, py)
    else shape.lineTo(px, py)
  })
  shape.closePath()
  const h = Math.max(1.2, Number(building.height_m || 4))
  const geometry = new THREE.ExtrudeGeometry(shape, { depth: h, bevelEnabled: false })
  geometry.rotateX(-Math.PI / 2)
  const body = new THREE.Mesh(
    geometry,
    new THREE.MeshStandardMaterial({ color: palette[index % palette.length], roughness: 0.68, metalness: 0.06 })
  )
  body.position.y = model.cadLift
  body.castShadow = true
  body.receiveShadow = true
  group.add(body)
  const roof = new THREE.Mesh(
    new THREE.ExtrudeGeometry(shape, { depth: Math.max(0.25, h * 0.055), bevelEnabled: false }),
    new THREE.MeshStandardMaterial({ color: 0xe4eaed, roughness: 0.72 })
  )
  roof.geometry.rotateX(-Math.PI / 2)
  roof.position.y = model.cadLift + h
  group.add(roof)
  const edges = new THREE.LineSegments(
    new THREE.EdgesGeometry(geometry),
    new THREE.LineBasicMaterial({ color: 0x36556c, transparent: true, opacity: 0.62 })
  )
  edges.position.y = model.cadLift + 0.02
  group.add(edges)
}

function buildScene(data) {
  scene = new THREE.Scene()
  scene.background = new THREE.Color(0xe8d8b7)
  const aspect = width / height
  camera = new THREE.PerspectiveCamera(42, aspect, Math.max(0.05, data.counts ? 0.1 : 0.1), 100000)
  const hemi = new THREE.HemisphereLight(0xfffbf0, 0x8b8577, 2.0)
  scene.add(hemi)
  const sun = new THREE.DirectionalLight(0xfff1d6, 3.1)
  sun.position.set(-120, 220, 90)
  sun.castShadow = true
  sun.shadow.mapSize.set(1024, 1024)
  sun.shadow.camera.left = -model.extent * 1.2
  sun.shadow.camera.right = model.extent * 1.2
  sun.shadow.camera.top = model.extent * 1.2
  sun.shadow.camera.bottom = -model.extent * 1.2
  sun.shadow.camera.near = 1
  sun.shadow.camera.far = model.extent * 8
  scene.add(sun)
  scene.add(sun.target)
  const grid = new THREE.GridHelper(model.extent * 1.05, 24, 0x79b8a3, 0xb9d5ca)
  grid.position.y = 0.04
  grid.material.transparent = true
  grid.material.opacity = 0.28
  scene.add(grid)

  const ground = new THREE.Mesh(
    new THREE.BoxGeometry(model.groundW, Math.max(2.2, model.extent * 0.026), model.groundH),
    new THREE.MeshStandardMaterial({ color: 0x879b89, roughness: 1 })
  )
  ground.position.set(
    model.groundCenterX - model.cx,
    -model.depth - model.extent * 0.015,
    -(model.groundCenterY - model.cy)
  )
  ground.receiveShadow = true
  scene.add(ground)

  model.cadLines.slice(0, 400).forEach(([a, b]) => {
    const geom = new THREE.BufferGeometry().setFromPoints([
      world(a[0], a[1], model.cadLift),
      world(b[0], b[1], model.cadLift)
    ])
    const line = new THREE.Line(geom, new THREE.LineBasicMaterial({ color: 0x355b78, transparent: true, opacity: 0.58 }))
    scene.add(line)
  })

  model.buildings.forEach((building, index) => addBuilding(scene, building, index))

  model.circles.forEach((circle) => {
    const radii = (circle.radii || []).slice().sort((a, b) => a - b)
    const [mx, my] = circle.center || [0, 0]
    let topY = model.cadLift
    ;[...radii].reverse().forEach((radius, ri) => {
      const h = Math.max(0.45, model.extent * 0.005)
      const tier = new THREE.Mesh(
        new THREE.CylinderGeometry(radius, radius * 1.015, h, 64),
        new THREE.MeshStandardMaterial({ color: ri % 2 ? 0xc4d3d8 : 0xb5c6ce, roughness: 0.75 })
      )
      const p = world(mx, my, topY + h / 2)
      tier.position.copy(p)
      tier.castShadow = true
      scene.add(tier)
      const ring = new THREE.Mesh(
        new THREE.TorusGeometry(radius, Math.max(0.18, model.extent * 0.002), 8, 64),
        new THREE.MeshStandardMaterial({ color: 0x385b76, roughness: 0.5 })
      )
      ring.rotation.x = Math.PI / 2
      ring.position.copy(world(mx, my, topY + h + 0.08))
      scene.add(ring)
      topY += h
    })
    const pool = new THREE.Mesh(
      new THREE.CylinderGeometry(radii[0] * 0.55, radii[0] * 0.55, 0.35, 40),
      new THREE.MeshStandardMaterial({ color: 0x41b9d5, emissive: 0x0a6076, emissiveIntensity: 0.5 })
    )
    pool.position.copy(world(mx, my, topY + 0.18))
    scene.add(pool)
  })

  const pipeMat = new THREE.MeshStandardMaterial({
    color: 0x8ee8d3,
    emissive: 0x14574d,
    emissiveIntensity: 0.28,
    roughness: 0.28,
    metalness: 0.08,
    transparent: true,
    opacity: 0.94
  })
  const pipeGlowMat = new THREE.MeshBasicMaterial({
    color: 0x8ff0dc,
    transparent: true,
    opacity: 0.16,
    depthWrite: false
  })
  const traceMat = new THREE.MeshBasicMaterial({ color: 0x69d9c5, transparent: true, opacity: 0.9 })
  model.pipes.forEach((line) => {
    if (!line || line.length < 2) return
    const pts = line.map((p) => world(p[0], p[1], (p[2] ?? -model.actualDepth) * model.verticalScale))
    const curve = new THREE.CatmullRomCurve3(pts, false, 'centripetal')
    const tube = new THREE.Mesh(new THREE.TubeGeometry(curve, Math.min(180, Math.max(24, pts.length * 12)), model.pipeR, 14, false), pipeMat)
    tube.castShadow = true
    scene.add(tube)
    const glow = new THREE.Mesh(
      new THREE.TubeGeometry(curve, Math.min(180, Math.max(24, pts.length * 12)), model.pipeR * 1.42, 12, false),
      pipeGlowMat
    )
    glow.renderOrder = 4
    scene.add(glow)
    const traceCurve = new THREE.CatmullRomCurve3(
      line.map((p) => world(p[0], p[1], model.cadLift + 0.5)), false, 'centripetal'
    )
    const trace = new THREE.Mesh(
      new THREE.TubeGeometry(traceCurve, Math.min(180, Math.max(24, pts.length * 12)), model.pipeR * 0.26, 10, false),
      traceMat
    )
    trace.renderOrder = 5
    scene.add(trace)
  })

  const nodeMat = new THREE.MeshStandardMaterial({ color: 0xc03dff, emissive: 0x5a087d, emissiveIntensity: 0.5, roughness: 0.3 })
  Object.values(model.nodes).forEach((node) => {
    const bottom = world(node.x, node.y, -model.depth)
    const top = world(node.x, node.y, model.cadLift + 5)
    scene.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([bottom, top]), new THREE.LineBasicMaterial({ color: 0xbc3ee8 })))
    const ball = new THREE.Mesh(new THREE.SphereGeometry(model.markerR * 1.05, 16, 12), nodeMat)
    ball.position.copy(top)
    ball.castShadow = true
    scene.add(ball)
  })

  model.leaks.forEach((leak) => {
    const manual = leak.type === 'leak_manual'
    const mat = new THREE.MeshStandardMaterial({
      color: manual ? 0x2f7df6 : 0xff332d,
      emissive: manual ? 0x003aa8 : 0x9c0800,
      emissiveIntensity: 0.8,
      roughness: 0.25
    })
    const p = leak.point
    const bottom = world(p[0], p[1], -model.depth)
    const top = world(p[0], p[1], model.cadLift + 7.5)
    scene.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([bottom, top]), new THREE.LineBasicMaterial({ color: manual ? 0x2f7df6 : 0xff332d })))
    const ball = new THREE.Mesh(new THREE.SphereGeometry(model.markerR * 1.5, 18, 14), mat)
    ball.position.copy(top)
    ball.castShadow = true
    scene.add(ball)
    const base = new THREE.Mesh(
      new THREE.RingGeometry(model.markerR * 1.5, model.markerR * 2.2, 24),
      new THREE.MeshBasicMaterial({ color: manual ? 0x2f7df6 : 0xff332d, side: THREE.DoubleSide })
    )
    base.rotation.x = -Math.PI / 2
    base.position.copy(world(p[0], p[1], model.cadLift + 0.15))
    scene.add(base)
  })

  annotationGroup = new THREE.Group()
  scene.add(annotationGroup)
  rebuildAnnotations()

  if (data.ground?.data_base64) {
    fetch(`data:${data.ground.mime || 'image/png'};base64,${data.ground.data_base64}`)
      .then((res) => res.blob())
      .then((blob) => createImageBitmap(blob))
      .then((bitmap) => {
        const texture = new THREE.Texture(bitmap)
        texture.colorSpace = THREE.SRGBColorSpace
        texture.needsUpdate = true
        const plane = new THREE.Mesh(
          new THREE.PlaneGeometry(model.groundW, model.groundH),
          new THREE.MeshBasicMaterial({ map: texture, transparent: true, opacity: 0.64, side: THREE.DoubleSide, depthWrite: false })
        )
        plane.rotation.x = -Math.PI / 2
        plane.position.copy(world(model.groundCenterX, model.groundCenterY, 0))
        scene.add(plane)
        scheduleRender()
      })
      .catch(() => {})
  }
}

function rebuildAnnotations() {
  if (!annotationGroup) return
  while (annotationGroup.children.length) {
    const child = annotationGroup.children.pop()
    child.geometry?.dispose()
    child.material?.dispose()
  }
  annotations.forEach((item) => {
    const color = item.type === 'leak' ? 0xdf5547
      : item.type === 'plaza' ? 0x2b9cae
        : item.type === 'building' ? 0x4d78a8
          : item.type === 'pipe' ? 0x13b88a
            : item.type === 'facility' ? 0x7b62c9
              : 0x536d77
    const marker = new THREE.Mesh(
      new THREE.SphereGeometry(model.markerR * 0.5, 12, 10),
      new THREE.MeshBasicMaterial({ color })
    )
    marker.position.set(Number(item.x), Number(item.y), Number(item.z))
    annotationGroup.add(marker)
  })
}

async function init(data) {
  width = Math.max(640, Math.round(data.width || 1200))
  height = Math.max(360, Math.round(data.height || 700))
  canvas = new OffscreenCanvas(width, height)
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false, preserveDrawingBuffer: true })
  renderer.setPixelRatio(1)
  renderer.setSize(width, height, false)
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  renderer.toneMappingExposure = 1.16
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = THREE.PCFSoftShadowMap

  const payload = data.data
  const pipes = payload.pipes || []
  const nodes = payload.nodes || {}
  const xs = pipes.flat().map((p) => p[0]).concat(Object.values(nodes).map((n) => n.x))
  const ys = pipes.flat().map((p) => p[1]).concat(Object.values(nodes).map((n) => n.y))
  const minX = Math.min(...xs), maxX = Math.max(...xs)
  const minY = Math.min(...ys), maxY = Math.max(...ys)
  const cx = (minX + maxX) / 2, cy = (minY + maxY) / 2
  const spanX = Math.max(maxX - minX, 1), spanY = Math.max(maxY - minY, 1)
  const extent = Math.max(spanX, spanY, 1)
  const gb = payload.ground?.bounds_m || { minX, maxX, minY, maxY }
  const verticalScale = THREE.MathUtils.clamp(extent / 36, 2.5, 10)
  model = {
    cx, cy, spanX, spanY, extent,
    pipes, nodes, leaks: payload.leaks || [],
    buildings: payload.buildings || [], circles: payload.circles || [],
    cadLines: payload.cad_lines || [],
    actualDepth: Number(payload.depth_m || 1.2),
    verticalScale, depth: Number(payload.depth_m || 1.2) * verticalScale,
    cadLift: Math.min(2.0, Math.max(0.35, extent * 0.006)) + 0.55,
    pipeR: THREE.MathUtils.clamp(extent * 0.014, 1.8, 6.5),
    markerR: THREE.MathUtils.clamp(extent * 0.006, 1.05, 2.7),
    groundBounds: gb,
    groundW: gb.maxX - gb.minX, groundH: gb.maxY - gb.minY,
    groundCenterX: (gb.minX + gb.maxX) / 2, groundCenterY: (gb.minY + gb.maxY) / 2
  }
  target.set(0, -model.depth * 0.15, 0)
  buildScene(payload)
  renderFrame()
}

self.onmessage = (event) => {
  const msg = event.data || {}
  if (msg.type === 'init') {
    init(msg).catch((error) => self.postMessage({ type: 'error', message: error?.message || String(error) }))
  } else if (msg.type === 'orbit' && model) {
    yaw += msg.dx * 0.008
    pitch = THREE.MathUtils.clamp(pitch - msg.dy * 0.006, 0.18, 1.35)
    scheduleRender()
  } else if (msg.type === 'zoom' && model) {
    zoom = THREE.MathUtils.clamp(zoom * (msg.deltaY > 0 ? 0.9 : 1.1), 0.45, 3.2)
    scheduleRender()
  } else if (msg.type === 'reset' && model) {
    yaw = -0.42; pitch = 0.43; zoom = 1.12
    scheduleRender()
  } else if (msg.type === 'preset' && model) {
    if (msg.name === 'bird') { yaw = -0.62; pitch = 1.05; zoom = 1.05 }
    else { yaw = 0; pitch = 0.46; zoom = 1.15 }
    scheduleRender()
  } else if (msg.type === 'annotations' && model) {
    annotations = msg.items || []
    rebuildAnnotations()
    scheduleRender()
  } else if (msg.type === 'pick' && model) {
    const rectW = msg.rectW || width, rectH = msg.rectH || height
    const ndc = new THREE.Vector2((msg.x / rectW) * 2 - 1, -(msg.y / rectH) * 2 + 1)
    const ray = new THREE.Raycaster()
    ray.setFromCamera(ndc, camera)
    const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), -model.cadLift)
    const hit = new THREE.Vector3()
    if (ray.ray.intersectPlane(plane, hit)) {
      self.postMessage({ type: 'picked', x: hit.x, y: hit.y, z: hit.z })
    }
  } else if (msg.type === 'resize' && model) {
    width = Math.max(640, Math.round(msg.width))
    height = Math.max(360, Math.round(msg.height))
    canvas.width = width
    canvas.height = height
    renderer.setSize(width, height, false)
    camera.aspect = width / height
    camera.updateProjectionMatrix()
    scheduleRender()
  }
}
