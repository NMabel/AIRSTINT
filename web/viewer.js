'use strict';
/* WheelView: the one 3D wheel every page can use (three.js, the same .glb the headset shows).
   There is a single viewer, so the model is loaded and kept in memory once. A page asks for it with
     WheelView.sync(model)            load the wheel the app describes (S.wheel or S.ctl.wheel.model); returns 'ready' | 'loading' | 'failed' | 'none'
     WheelView.mount(host, options)   put the canvas inside host; options: { active() -> bool, onPick(id), onHover(id, event), glow: [r,g,b], follow, frame }
     WheelView.setTags(items)         a badge over each control: [{ id, text, title, kind, state }]; the badges follow the controls as the wheel is turned.
                                      A control on the side of the wheel facing you gets a small dot (its label opens on hover, when picked or when zoomed in);
                                      one on the far side (the paddles, seen from the front) gets a callout outside the rim with a line to where it is.
     WheelView.setTagMode('all' | 'open' | 'off')   which badges show: all, only those with no input yet, or none
     WheelView.select(id) / hover(id) / play(id) / playAll() / view(name) / look(shading, opacity)
   The model is shown as the file has it, inside a group that applies the app's own "fit" (centre, scale, which axis is the steering axis, flip,
   roll). So the scene is in the fitted units the rig is written in (+Z towards the driver, the wheel 1.0 wide) and every part moves exactly as
   rig_motion.py says: a button pushes along its axis, a paddle swings about its hinge, a dial twists about its own axis. */
const WheelView = (() => {
  const GLOW_SELECTED = [0.10, 0.28, 0.55];             // rig_motion.HIGHLIGHT
  const GLOW_LINKED = [0.42, 0.26, 0.02];
  const PRESS_S = 0.05, RELEASE_S = 0.10, FLASH_S = 0.30;
  const sanitize = n => String(n).replace(/\s/g, '_').replace(/[\[\]\.:\/]/g, '');   // how three.js renames a node
  const api = {
    ok: false, status: 'none', sync: () => 'none', mount() {}, release() {}, setTags() {}, select() {}, hover() {}, play() {}, playAll: () => 0, view() {}, look() {},
    setFollow() {}, has: () => false, ids: () => [], onStatus() {}, setTagMode() {}, ledLook() {}, sweepLeds() {}
  };
  if (!window.THREE || !THREE.OrbitControls) return api;
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true }); } catch (e) { return api; }
  api.ok = true;
  if (THREE.ColorManagement) THREE.ColorManagement.legacyMode = false;
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.outputEncoding = THREE.sRGBEncoding;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.95;
  renderer.domElement.style.visibility = 'hidden';
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(30, 1.32, 0.01, 20);
  camera.position.set(0, 0.02, 0.66);
  const controls = new THREE.OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true; controls.dampingFactor = 0.08; controls.enablePan = false;
  controls.minDistance = 0.28; controls.maxDistance = 1.4; controls.rotateSpeed = 0.7;
  if (THREE.RoomEnvironment) { const pm = new THREE.PMREMGenerator(renderer); scene.environment = pm.fromScene(new THREE.RoomEnvironment(), 0.04).texture; }
  scene.add(new THREE.HemisphereLight(0xdfe6f0, 0x0a0b0d, 0.25));
  const key = new THREE.DirectionalLight(0xffffff, 1.5); key.position.set(0.5, 0.7, 0.9); scene.add(key);
  const rim = new THREE.DirectionalLight(0xc9d3e2, 1.6); rim.position.set(-0.8, 0.3, -0.7); scene.add(rim);
  const fill = new THREE.DirectionalLight(0xffffff, 0.25); fill.position.set(-0.6, -0.4, 0.6); scene.add(fill);
  const steerRoot = new THREE.Group(); scene.add(steerRoot);
  const FRAME = 0.3;                                   // the wheel is shown 30 cm wide whatever its real size (the 3D view is for looking)
  let current = null, camTween = null, selected = null, hovered = null, follow = false, lastT = 0, shading = 'lit', lastOpacity = 1;
  let host = null, opts = {}, layer = null, lines = null, tagKey = '', tagList = [], tagMode = 'all', moved = false;
  let loadedUrl = null, loading = false, failedUrl = null;
  const listeners = [];
  const states = new Map();                            // control id -> 'sel' | 'link' | 'set' | 'empty', from the tags the page gave

  /* ---- the same maths as rig_motion.part_transform, in fitted units ---- */
  const V3 = a => new THREE.Vector3(a[0], a[1], a[2]);
  function motionMatrix(c, amount, mpu) {
    const m = c.motion || {}, T = new THREE.Matrix4();
    if (!amount) return null;
    if (m.type === 'push' || m.type === 'pull') {
      const d = (m.travel_mm || (m.type === 'push' ? 1.5 : 8)) / 1000 / mpu * amount;
      const axis = m.type === 'push' ? V3(m.axis || [0, 0, -1]).normalize() : new THREE.Vector3(0, 0, 1);
      return T.makeTranslation(axis.x * d, axis.y * d, axis.z * d);
    }
    const about = (axis, degrees, p) => {
      const r = new THREE.Matrix4().makeRotationAxis(V3(axis).normalize(), degrees * Math.PI / 180 * amount);
      return new THREE.Matrix4().makeTranslation(p[0], p[1], p[2]).multiply(r).multiply(new THREE.Matrix4().makeTranslation(-p[0], -p[1], -p[2]));
    };
    if (m.type === 'swing') return about(m.axis, m.degrees || 10, m.pivot);
    if (m.type === 'twist') return about(m.axis || [0, 0, 1], m.degrees || 15, c.pivot);
    return null;
  }

  let haloTex = null;
  function haloTexture() {
    if (haloTex) return haloTex;
    const cv = document.createElement('canvas'); cv.width = cv.height = 64;
    const g = cv.getContext('2d'), r = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    r.addColorStop(0, 'rgba(255,255,255,1)'); r.addColorStop(0.25, 'rgba(255,255,255,.45)'); r.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = r; g.fillRect(0, 0, 64, 64);
    return (haloTex = new THREE.CanvasTexture(cv));
  }
  /* the rev lights: shown at all, how strongly they glow (1 = the model's colour), the halo around a lit one (0..1); a short sweep up the rev range shows them */
  let led = { on: true, glow: 1, bloom: 0.5 }, sweepT0 = 0;
  api.ledLook = (on, glow, bloom) => { led = { on: !!on, glow: Math.max(0, glow), bloom: Math.max(0, bloom) }; };
  api.sweepLeds = () => { sweepT0 = performance.now(); };

  function build(gltf, rig) {
    const F = new THREE.Matrix4().fromArray(rig.fit);
    const fit = new THREE.Group(); fit.matrixAutoUpdate = false; fit.matrix.copy(F); fit.add(gltf.scene);
    const outer = new THREE.Group(); outer.scale.setScalar(FRAME); outer.add(fit);
    steerRoot.add(outer); outer.updateMatrixWorld(true);
    const byName = new Map();
    gltf.scene.traverse(o => { if (o.name) { const k = sanitize(o.name); (byName.get(k) || byName.set(k, []).get(k)).push(o); } });
    const inv = new THREE.Matrix4().copy(outer.matrixWorld).invert();
    const ctl = new Map();
    rig.controls.forEach(c => {
      const nodes = [...new Set(c.names.flatMap(n => byName.get(sanitize(n)) || []))];
      // a node whose parent is also moving by this control would move twice: keep only the outermost ones
      const top = nodes.filter(o => { for (let p = o.parent; p; p = p.parent) if (nodes.includes(p)) return false; return true; });
      const items = top.map(o => {
        const A = new THREE.Matrix4().copy(inv).multiply(o.parent.matrixWorld);          // fitted <- the parent's raw frame
        o.matrixAutoUpdate = false;
        return { o, L0: o.matrix.clone(), A, Ai: new THREE.Matrix4().copy(A).invert() };
      });
      const meshes = [];
      top.forEach(o => o.traverse(x => { if (x.isMesh) { x.material = Array.isArray(x.material) ? x.material.map(mm => mm.clone()) : x.material.clone(); meshes.push(x); } }));
      // where the control sits at rest, in the wheel's own units: the middle of its parts (a badge goes here)
      const box = new THREE.Box3(); top.forEach(o => box.expandByObject(o));
      const centre = box.isEmpty() ? V3(c.pivot || [0, 0, 0]) : box.getCenter(new THREE.Vector3()).applyMatrix4(inv);
      const entry = { c, items, meshes, amount: 0, target: 0, turns: 0, turnTarget: 0, flash: 0, script: null, level: 0, centre, halo: null };
      if (c.kind === 'rev_led') {                       // the bloom: a soft additive glow in the light's own colour, over the light
        entry.halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: haloTexture(), blending: THREE.AdditiveBlending, transparent: true, depthWrite: false, depthTest: false, opacity: 0 }));
        entry.halo.position.copy(centre); entry.halo.renderOrder = 20; entry.halo.visible = false; outer.add(entry.halo);
      }
      ctl.set(c.id, entry);
    });
    // a control mounted behind the face (the paddles) is hidden from the front: it gets a callout there, not a badge on the face
    const faceZ = median([...ctl.values()].filter(s => s.c.kind !== 'paddle').map(s => s.centre.z));
    ctl.forEach(s => { s.rear = s.c.kind === 'paddle' || s.centre.z < faceZ - 0.05; });
    return { root: outer, ctl, mpu: rig.mpu };
  }
  function median(a) { if (!a.length) return 0; a = a.slice().sort((x, y) => x - y); return a[a.length >> 1]; }
  function set(m) {
    if (current) steerRoot.remove(current.root);
    current = m; selected = hovered = null;
    if (m) { const mode = shading; shading = null; applyShading(mode); }
    viewTo('front', true);
    placeTags(true);
  }
  /* Shading: 'lit' is the model's own materials under the room light; 'flat' draws just each material's colour and texture, with no light
     (what the setting does in the headset: cheaper, and the plain texture). Both variants of a material are kept, so switching is instant. */
  function flatOf(mm) {
    if (!mm.isMeshStandardMaterial && !mm.isMeshPhysicalMaterial) return mm;
    const b = new THREE.MeshBasicMaterial({ map: mm.map, color: mm.color.clone(), alphaMap: mm.alphaMap, side: mm.side, vertexColors: mm.vertexColors,
      transparent: mm.userData.baseT != null ? mm.userData.baseT : mm.transparent, opacity: mm.userData.baseOp != null ? mm.userData.baseOp : mm.opacity });
    b.userData.baseColor = mm.color.clone();
    return b;
  }
  function applyShading(mode) {
    if (!current || mode === shading) return;
    shading = mode;
    current.root.traverse(x => {
      if (!x.isMesh) return;
      if (!x.userData.lit) x.userData.lit = x.material;
      if (mode === 'flat' && !x.userData.flat) x.userData.flat = Array.isArray(x.userData.lit) ? x.userData.lit.map(flatOf) : flatOf(x.userData.lit);
      x.material = mode === 'flat' ? x.userData.flat : x.userData.lit;
    });
    opacity(lastOpacity);
  }
  const VIEWS = { front: [0, 0.02, 0.66], side: [0.6, 0.06, 0.2], back: [0, 0.06, -0.66], top: [0, 0.6, 0.26] };
  const calmNow = () => (typeof calm === 'function' ? calm() : false);
  /* How far the camera stands so the whole wheel (plus the page's own margin, opts.frame = half the room it wants, in wheel widths) fits the box
     whatever its shape: 1 is the classic distance of the Wheel page. */
  function fitScale() {
    const half = (opts.frame || 0.17) / Math.tan(camera.fov * Math.PI / 360);
    return Math.max(1, half / Math.min(1, camera.aspect) / 0.66);
  }
  function viewTo(v, now) {
    const k = fitScale();
    controls.minDistance = 0.28 * k; controls.maxDistance = 1.4 * k;
    const to = new THREE.Vector3(...(VIEWS[v] || VIEWS.front)).multiplyScalar(k);
    if (v === 'front' || !v) moved = false;
    if (now || calmNow()) { camera.position.copy(to); controls.target.set(0, 0, 0); controls.update(); return; }
    camTween = { from: camera.position.clone(), to, t0: performance.now() };
  }
  function opacity(o) {
    lastOpacity = o;
    if (!current) return;
    current.root.traverse(x => {
      if (!x.isMesh) return;
      (Array.isArray(x.material) ? x.material : [x.material]).forEach(mm => {
        if (mm.userData.baseOp == null) { mm.userData.baseOp = mm.opacity; mm.userData.baseT = mm.transparent; }
        mm.opacity = mm.userData.baseOp * o; mm.transparent = mm.userData.baseT || o < 1; mm.needsUpdate = true;
      });
    });
  }

  /* ---- loading: one model at a time, kept until the file changes ---- */
  function notify() { listeners.forEach(f => { try { f(api.status); } catch (e) { console.error(e); } }); }
  function load(url, rigUrl, done, fail) {
    fetch(rigUrl).then(r => { if (!r.ok) throw new Error('rig ' + r.status); return r.json(); }).then(rig => {
      new THREE.GLTFLoader().load(url, gltf => { try { const m = build(gltf, rig); set(m); done(m); } catch (e) { fail(e); } }, undefined, err => fail(err));
    }).catch(fail);
  }
  api.sync = w => {
    const url = w && w.glb && w.rigkey ? `model.glb?r=${w.rev}|${w.rigkey}` : null;
    const want = !!(w && w.custom && url && failedUrl !== url);
    if (want) {
      if (loadedUrl !== url && !loading) {
        loading = true; api.status = 'loading'; notify();
        load(`model.glb?r=${w.rev}`, `img/rig.json?k=${w.rigkey}`, () => { loadedUrl = url; loading = false; failedUrl = null; api.status = 'ready'; notify(); }, err => {
          loading = false; failedUrl = url; api.status = 'failed'; console.error(err); notify();
        });
      }
    } else if (loadedUrl) { set(null); loadedUrl = null; }
    api.status = want ? (loadedUrl === url ? 'ready' : 'loading') : (url && failedUrl === url ? 'failed' : 'none');
    return api.status;
  };
  api.onStatus = f => listeners.push(f);

  api.has = id => !!(current && current.ctl.has(id));
  api.ids = () => current ? [...current.ctl.keys()] : [];
  api.select = id => { selected = id; };
  api.hover = id => { hovered = id; };
  /* play a part the way the app's own demo does: buttons and paddles press and release, dials turn, lights light */
  api.play = id => {
    const s = current && current.ctl.get(id); if (!s) return;
    s.script = { t0: performance.now() };
  };
  api.playAll = () => { const ids = api.ids(); ids.forEach((id, i) => setTimeout(() => api.play(id), i * 220)); return ids.length; };
  api.view = v => viewTo(v);
  api.look = (mode, o) => {
    const m = mode === 'flat' ? 'flat' : 'lit';
    if (current) applyShading(m); else shading = m;
    if (o != null) opacity(o);
  };
  api.setFollow = f => { follow = f; };
  api.info = () => ({ distance: +camera.position.distanceTo(controls.target).toFixed(3), zoomOn: controls.enableZoom, aspect: +camera.aspect.toFixed(3) });

  /* ---- the canvas moves into whichever page is showing it ---- */
  const holder = document.createElement('div'); holder.style.display = 'none'; document.body.appendChild(holder); holder.appendChild(renderer.domElement);
  const watcher = new ResizeObserver(() => resize());
  let sized = [0, 0];
  function resize() {
    if (!host) return;
    const w = host.clientWidth, h = host.clientHeight; if (!w || !h || (w === sized[0] && h === sized[1])) return;
    sized = [w, h];
    renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix();
    if (!moved) viewTo('front', true);
    placeTags(true);
  }
  api.mount = (el, o) => {
    opts = o || {};
    if (host !== el) {
      api.release(host);
      host = el;
      el.insertBefore(renderer.domElement, el.querySelector('.vp-top') || el.firstChild);
      sized = [0, 0];
      layer = el.querySelector('.tags3d');
      if (!layer) { layer = document.createElement('div'); layer.className = 'tags3d'; el.appendChild(layer); }
      watcher.observe(el);
      tagKey = ''; layer.innerHTML = '';
      viewTo('front', true);
    }
    follow = !!opts.follow;
    renderer.domElement.style.visibility = 'visible';
    resize();
  };
  api.release = el => {
    if (!host || (el && el !== host)) return;
    watcher.unobserve(host);
    renderer.domElement.style.visibility = 'hidden'; holder.appendChild(renderer.domElement);
    if (layer) layer.innerHTML = '';
    host = layer = lines = null; tagKey = ''; tagList = [];
  };

  /* ---- badges over the controls ---- */
  const NSVG = 'http://www.w3.org/2000/svg';
  api.setTagMode = m => { tagMode = m === 'open' || m === 'off' ? m : 'all'; if (layer) layer.dataset.labels = tagMode; placeTags(true); };
  api.setTags = items => {
    const k = JSON.stringify(items);
    states.clear(); items.forEach(t => states.set(t.id, t.state));
    if (!layer || k === tagKey) return;
    tagKey = k; tagList = [];
    layer.innerHTML = '<svg class="lines" aria-hidden="true"></svg>' + items.map(t => `<button class="hs tg" data-kind="${esc(t.kind || '')}" data-state="${esc(t.state || '')}" data-id="${esc(t.id)}" title="${esc(t.title || '')}" aria-label="${esc(t.title || t.text)}"><span>${esc(t.text)}</span></button>`).join('');
    lines = layer.querySelector('svg');
    layer.dataset.labels = tagMode;
    tagList = [...layer.querySelectorAll('.tg')].map(el => {
      const line = document.createElementNS(NSVG, 'line'), ring = document.createElementNS(NSVG, 'circle');
      ring.setAttribute('r', 5); lines.append(line, ring);
      return { el, id: el.dataset.id, state: el.dataset.state, line, ring };
    });
    placeTags(true);
  };
  const pt = new THREE.Vector3(), pc = new THREE.Vector3(), toCam = new THREE.Vector3();
  let lastCam = '';
  function placeTags(force) {
    if (!host || !layer || !tagList.length) return;
    const sig = (current ? camera.position.toArray().map(n => n.toFixed(4)).join() + steerRoot.rotation.z.toFixed(3) : '') + '|' + selected + '|' + tagMode;
    if (!force && sig === lastCam) return;
    lastCam = sig;
    const w = host.clientWidth, h = host.clientHeight, mw = current ? current.root.matrixWorld : steerRoot.matrixWorld;
    toCam.copy(camera.position).sub(controls.target);
    const dist = toCam.length(); toCam.normalize();
    const frontSide = toCam.z >= 0, edgeOn = Math.abs(toCam.z) < 0.3;
    layer.classList.toggle('zoomed', dist < 0.7 * fitScale() * 0.66);
    // the wheel's rim on screen: its centre, and how far its edge is (the wheel is 1.0 wide, so its radius is 0.5)
    pc.set(0, 0, 0).applyMatrix4(mw).project(camera);
    pt.set(0.5, 0, 0).applyMatrix4(mw).project(camera);
    const cx = (pc.x * 0.5 + 0.5) * w, rim = Math.abs((pt.x - pc.x) * 0.5 * w);
    const callouts = { '-1': [], '1': [] };
    tagList.forEach(t => {
      const s = current && current.ctl.get(t.id), isSel = t.id === selected;
      t.line.style.display = t.ring.style.display = 'none';
      if (!s || tagMode === 'off' || (tagMode === 'open' && t.state !== 'empty' && !isSel) || (edgeOn && !isSel)) { t.el.style.display = 'none'; return; }
      pt.copy(s.centre).applyMatrix4(mw).project(camera);
      if (pt.z >= 1) { t.el.style.display = 'none'; return; }
      t.px = (pt.x * 0.5 + 0.5) * w; t.py = (-pt.y * 0.5 + 0.5) * h;
      const hidden = s.rear === frontSide;                    // on the far side of the wheel from where you look
      t.el.dataset.mode = hidden ? 'callout' : 'dot';
      t.el.style.display = '';
      if (!hidden) { t.el.style.left = t.px.toFixed(1) + 'px'; t.el.style.top = t.py.toFixed(1) + 'px'; return; }
      callouts[t.px >= cx ? '1' : '-1'].push(t);
    });
    // the callouts stand just outside the rim on their own side, kept apart, each joined to where its control really is
    [-1, 1].forEach(side => {
      let last = -1e9;
      callouts[side].sort((a, b) => a.py - b.py).forEach(t => {
        const half = (t.el.offsetWidth || 36) / 2;
        const x = Math.max(half + 4, Math.min(w - half - 4, cx + side * (rim + half + 14)));
        let y = Math.max(22, Math.min(h - 22, t.py));
        if (y < last + 32) y = last + 32;
        last = y;
        t.el.style.left = x.toFixed(1) + 'px'; t.el.style.top = y.toFixed(1) + 'px';
        t.line.setAttribute('x1', (x - side * half).toFixed(1)); t.line.setAttribute('y1', y.toFixed(1)); t.line.setAttribute('x2', t.px.toFixed(1)); t.line.setAttribute('y2', t.py.toFixed(1));
        t.ring.setAttribute('cx', t.px.toFixed(1)); t.ring.setAttribute('cy', t.py.toFixed(1));
        t.line.style.display = t.ring.style.display = '';
        t.line.setAttribute('class', 'ld ' + t.state); t.ring.setAttribute('class', 'ld-dot ' + t.state);
      });
    });
  }
  const tagEvent = (e, fn) => { const b = e.target.closest && e.target.closest('.tg'); if (b) fn(b.dataset.id, b); };
  document.addEventListener('click', e => { if (host && host.contains(e.target)) tagEvent(e, id => opts.onPick && opts.onPick(id)); });
  document.addEventListener('mouseover', e => { if (host && host.contains(e.target)) tagEvent(e, id => { hovered = id; opts.onHover && opts.onHover(id, e); }); });
  document.addEventListener('mouseout', e => { if (host && host.contains(e.target)) tagEvent(e, () => { hovered = null; opts.onHover && opts.onHover(null, e); }); });

  /* ---- picking in the 3D view itself ---- */
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  let downAt = null;
  function pick(e) {
    if (!current) return null;
    const r = renderer.domElement.getBoundingClientRect();
    ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ndc, camera);
    const meshes = []; current.ctl.forEach((s, id) => s.meshes.forEach(m => { m.userData.pid = id; meshes.push(m); }));
    const hit = ray.intersectObjects(meshes, false)[0];
    return hit ? hit.object.userData.pid : null;
  }
  controls.enableZoom = false;                         // the page scrolls over the view; scrolling zooms only after you click or drag in it
  renderer.domElement.addEventListener('pointerdown', e => { downAt = [e.clientX, e.clientY]; controls.enableZoom = true; moved = true; });
  renderer.domElement.addEventListener('wheel', () => { moved = true; }, { passive: true });
  renderer.domElement.addEventListener('pointermove', e => {
    if (e.buttons) return;
    const id = pick(e);
    if (id !== hovered) hovered = id;
    if (opts.onHover) opts.onHover(id, e);
    renderer.domElement.style.cursor = id ? 'pointer' : '';
  });
  renderer.domElement.addEventListener('pointerleave', e => { hovered = null; controls.enableZoom = false; if (opts.onHover) opts.onHover(null, e); });
  renderer.domElement.addEventListener('pointerup', e => {
    if (!downAt || Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 4) return;
    const id = pick(e); if (id && opts.onPick) opts.onPick(id);
  });

  /* ---- every frame ---- */
  const tmp = new THREE.Matrix4();
  function animate(dt, now) {
    const glowSel = opts.glow || GLOW_SELECTED;
    const sweeping = sweepT0 && now - sweepT0 < 2600, revNow = sweeping ? 1 - Math.abs(((now - sweepT0) / 2600) * 2 - 1) : 0;
    if (sweepT0 && !sweeping) sweepT0 = 0;
    current.ctl.forEach((s, id) => {
      const kind = s.c.kind;
      if (kind === 'rev_led' && sweeping && !s.script) s.target = revNow >= (s.c.fraction == null ? 1 : s.c.fraction) - 1e-6 ? 1 : 0;
      else if (kind === 'rev_led' && !sweeping && !s.script) s.target = 0;
      if (s.script) {                                   // the demo of one part, as rig_motion.demo: pressed for a beat, a dial turns and comes back
        const d = (now - s.script.t0) / 1000;
        if (kind === 'encoder') s.turnTarget = d < 0.5 ? 3 : d < 1.0 ? -3 : 0;
        else if (kind === 'rev_led' || kind === 'status_led') s.target = d < 0.6 ? 1 : 0;
        else s.target = d < 0.45 ? 1 : 0;
        if (d > 1.4) { s.script = null; s.target = 0; s.turnTarget = 0; }
      }
      if (kind === 'encoder') s.turns += (s.turnTarget - s.turns) * Math.min(1, dt * 12);
      else { const rate = dt / (s.target > s.amount ? PRESS_S : RELEASE_S); s.amount = s.target > s.amount ? Math.min(s.target, s.amount + rate) : Math.max(s.target, s.amount - rate); }
      if (kind === 'button' || kind === 'dpad') s.flash = Math.max(s.amount, s.flash - dt / FLASH_S);
      // where the parts are
      const amount = kind === 'encoder' ? s.turns : kind === 'rev_led' || kind === 'status_led' ? 0 : s.amount;
      const T = Math.abs(amount) > 1e-4 ? motionMatrix(s.c, amount, current.mpu) : null;
      s.items.forEach(it => {
        if (T) { tmp.copy(it.Ai).multiply(T).multiply(it.A).multiply(it.L0); it.o.matrix.copy(tmp); } else it.o.matrix.copy(it.L0);
        it.o.matrixWorldNeedsUpdate = true;
      });
      // the glow: a chosen part is picked out, one that already has an input is warm, a pressed button flashes grey, a light shows its own colour
      let rgb = [0, 0, 0];
      if (id === selected) rgb = glowSel;
      else if (id === hovered) rgb = glowSel.map(v => v * 0.5);
      else if (states.get(id) === 'link') rgb = GLOW_LINKED;
      if (s.flash > 0.01 && (kind === 'button' || kind === 'dpad')) rgb = rgb.map((v, i) => Math.min(1, v + [0.65, 0.65, 0.68][i] * s.flash * 0.6));
      let lit = (kind === 'rev_led' || kind === 'status_led') ? s.amount : 0;
      if (kind === 'rev_led') lit = led.on ? lit : 0;
      const gain = kind === 'rev_led' ? led.glow : 1;
      if (s.halo) {                                      // the bloom
        const on = lit > 0.01 && led.bloom > 0.01;
        s.halo.visible = on;
        if (on) {
          const mm = s.meshes[0] && (Array.isArray(s.meshes[0].material) ? s.meshes[0].material[0] : s.meshes[0].material);
          const col = mm && (mm.userData.baseColor || mm.color);
          if (col) s.halo.material.color.copy(col).multiplyScalar(1.4).addScalar(0.15);
          s.halo.material.opacity = Math.min(1, lit * led.bloom * (0.35 + 0.65 * Math.min(1.5, gain)));
          s.halo.scale.setScalar(0.04 + 0.11 * led.bloom);
        }
      }
      s.meshes.forEach(m => (Array.isArray(m.material) ? m.material : [m.material]).forEach(mm => {
        if (!mm.emissive) {                                // flat shading has no emissive: lighten the colour instead
          if (mm.userData.baseColor) { const add = lit > 0.01 ? [0.5 * lit * gain, 0.5 * lit * gain, 0.5 * lit * gain] : rgb; mm.color.setRGB(Math.min(1, mm.userData.baseColor.r + add[0]), Math.min(1, mm.userData.baseColor.g + add[1]), Math.min(1, mm.userData.baseColor.b + add[2])); }
          return;
        }
        if (lit > 0.01 && mm.color && gain > 0.001) { mm.emissive.copy(mm.color).multiplyScalar(1.15 * lit * gain); mm.emissiveIntensity = 1.6; }
        else { mm.emissive.setRGB(rgb[0], rgb[1], rgb[2]); mm.emissiveIntensity = 1; }
      }));
    });
  }
  function tick(now) {
    requestAnimationFrame(tick);
    const dt = Math.min(0.1, (now - lastT) / 1000); lastT = now;
    if (!host || !(opts.active ? opts.active() : true) || document.hidden || !current) return;
    if (camTween) {
      const k = Math.min(1, (now - camTween.t0) / 650), e = 1 - Math.pow(1 - k, 3);
      camera.position.lerpVectors(camTween.from, camTween.to, e); controls.target.set(0, 0, 0);
      if (k >= 1) camTween = null;
    }
    controls.update();
    steerRoot.rotation.z = follow ? -(window.easedAngle ? window.easedAngle() : 0) * Math.PI / 180 : steerRoot.rotation.z * 0.9;
    animate(dt, now);
    placeTags(false);
    renderer.render(scene, camera);
  }
  requestAnimationFrame(tick);
  return api;
})();
