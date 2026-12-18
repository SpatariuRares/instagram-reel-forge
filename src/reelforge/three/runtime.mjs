// The scenes of the scene3d slides: each <canvas data-scene> gets its own WebGL renderer, one
// model per instance (an instance never shares state with another, even of the same model) and
// is drawn from the time HyperFrames seeks to. What a frame shows depends only on that time, so
// frames can be drawn in any order: a still (data-scene "still") always shows its `at`.
import * as THREE from 'three'

const ready = window.__reelforgeThreeReady || (() => {})

// The controls with one nesting level flattened, and back: {face: {pupil}} <-> face.pupil.
const flat = (controls, prefix = '') =>
  Object.entries(controls || {}).reduce((found, [key, value]) => {
    if (value && typeof value === 'object' && !Array.isArray(value) && !prefix)
      Object.assign(found, flat(value, key + '.'))
    else found[prefix + key] = value
    return found
  }, {})
const nested = (controls) => {
  const found = {}
  for (const [key, value] of Object.entries(controls)) {
    const [head, tail] = key.split('.', 2)
    if (tail === undefined) found[head] = value
    else (found[head] = typeof found[head] === 'object' ? found[head] : {})[tail] = value
  }
  return found
}

// The controls of an instance at `time` (seconds from the start of its scene): its own, then
// for each control with keyframes the value between the two around `time`. Numbers move in a
// straight line between them, any other value changes when its keyframe is reached.
export function controlsAt(instance, time) {
  const found = { ...flat(instance.defaults), ...flat(instance.controls) }
  const keyframes = (instance.keyframes || []).map((k) => ({ time: k.time, controls: flat(k.controls) }))
  const names = new Set(keyframes.flatMap((k) => Object.keys(k.controls)))
  for (const name of names) {
    const keys = keyframes.filter((k) => name in k.controls)
    const next = keys.findIndex((k) => k.time > time)
    if (next === 0) found[name] = keys[0].controls[name]
    else if (next === -1) found[name] = keys.at(-1).controls[name]
    else {
      const [a, b] = [keys[next - 1], keys[next]]
      const [from, to] = [a.controls[name], b.controls[name]]
      found[name] =
        typeof from === 'number' && typeof to === 'number'
          ? from + ((to - from) * (time - a.time)) / (b.time - a.time)
          : from
    }
  }
  return nested(found)
}

const radians = (degrees) => (degrees * Math.PI) / 180
// The modules named by the page are relative to the page, not to this file.
const fromPage = (path) => new URL(path, document.baseURI).href

async function mount(canvas) {
  const spec = JSON.parse(canvas.dataset.scene)
  const width = canvas.clientWidth || canvas.width
  const height = canvas.clientHeight || canvas.height
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, preserveDrawingBuffer: true })
  renderer.setPixelRatio(1)
  renderer.setSize(width, height, false)
  renderer.setClearColor(0x000000, 0)
  // One unit is one pixel of the canvas, the origin its centre, y up.
  const camera = new THREE.OrthographicCamera(-width / 2, width / 2, height / 2, -height / 2, 1, 10000)
  camera.position.z = 5000
  const scene = new THREE.Scene()
  if (spec.stage) (await import(spec.stage)).illuminate(scene)
  else {
    scene.add(new THREE.HemisphereLight(0xffffff, 0x444444, 2))
    const key = new THREE.DirectionalLight(0xffffff, 2)
    key.position.set(300, 500, 1000)
    scene.add(key)
  }
  const instances = []
  for (const instance of spec.instances) {
    const { createModel } = await import(fromPage(instance.module))
    const model = createModel(controlsAt(instance, 0))
    const holder = new THREE.Group()
    holder.add(model.root)
    holder.position.set(...(instance.position || [0, 0, 0]))
    holder.rotation.set(...(instance.rotation || [0, 0, 0]).map(radians))
    holder.scale.setScalar(instance.scale ?? 1)
    scene.add(holder)
    instances.push([instance, model])
  }
  const section = canvas.closest('[data-start]')
  return (time) => {
    const local = spec.still ? spec.at : Math.max(0, time - Number(section?.dataset.start || 0))
    for (const [instance, model] of instances) model.update(controlsAt(instance, local))
    renderer.render(scene, camera)
  }
}

let draws = []
let last = 0
const drawAll = (time) => {
  last = time
  for (const draw of draws) draw(time)
}
window.addEventListener('hf-seek', (event) => drawAll(Number(event.detail?.time) || 0))
draws = await Promise.all([...document.querySelectorAll('canvas[data-scene]')].map(mount))
drawAll(last)
ready()
