(function () {
  const root = document.getElementById("view-map");
  const DATA = window.FL_MAP_DATA;
  const saved = window.FL_MAP_EDITS || {};
  const outline = window.FL_MAP_OUTLINE || {};
  const E = { ui: saved.ui || {}, labels: saved.labels || {}, objs: saved.objs || {}, zones: saved.zones || {} };
  const T = {};
  for (const [k, t] of Object.entries(outline)) {
    if (!t) continue;
    T[k] = { pts: t.pts || [], closed: Boolean(t.closed), holes: (t.holes || []).map((h) => ({ pts: h.pts || [], closed: Boolean(h.closed) })) };
  }
  const LAYERS = { rock_smash: ["Rock blockages", "#e08a4a", "R"], cut_tree: ["Tree blockages", "#b5d64a", "C"], tree: ["Harvestable trees", "#7dce6a", "W"], npc: ["NPCs", "#5aa7ff", "N"], quest_npc: ["Quest givers", "#ffd23f", "!"], trainer: ["Trainers", "#ff5d5d", "T"], taxi: ["Taxis", "#2fd6c8", "X"], job_board: ["Job boards", "#c79bff", "J"], door: ["Entrances", "#f2f5fa", "⌂"], zone: ["Encounter zones", "#3ddc84", ""] };
  const ONE = { rock_smash: "Rock blockage", cut_tree: "Tree blockage", tree: "Harvestable tree", ore: "Ore", npc: "NPC", quest_npc: "Quest giver", trainer: "Trainer", taxi: "Taxi stop", job_board: "Job board", door: "Entrance", note: "Note" };
  const ZC = { Grass: "#4ade80", Cave: "#c4a484", Water: "#38bdf8", Rocky: "#f59e0b", Beach: "#fde68a", Mud: "#a16207", Den: "#c084fc", Enraged: "#ff3b3b" };
  const WATER_METHODS = new Set(["Fishing", "Rafting", "Surf"]);
  const AREA_LABELS = new Set(["Union Forest", "Union Beach", "New Bark Beach", "South Cherry Beach", "South Cherry Cape", "Old Bark Forest", "New Bark Woods", "South Union Forest", "Cherry Coast", "Cherrybay Coastline"]);
  const WATER_SOURCE = { "Cherry Coast": "Route 32" };
  const waterOnlyPlaces = (() => {
    const kinds = {};
    for (const map of Object.values(DATA.maps)) for (const z of map.zones || []) (kinds[z.p] ||= new Set()).add(z.type);
    return new Set(Object.entries(kinds).filter(([, types]) => types.size === 1 && types.has("Water")).map(([place]) => place));
  })();
  const spawnPlace = (z) => WATER_SOURCE[z.p] || z.p;
  const spawnTable = (z) => {
    const group = z && z.g && DATA.groups && DATA.groups[z.g];
    return group || DATA.spawns[spawnPlace(z)] || {};
  };
  const recordedMethods = (row) => {
    const nested = Array.isArray(row.n) ? row.n.flatMap((rule) => rule.m || []) : [];
    return [...new Set([...(row.m || []), ...nested].filter(Boolean))];
  };
  const waterEncounter = (place, row) => {
    const methods = recordedMethods(row);
    return !!row.water || methods.some((m) => WATER_METHODS.has(m)) || (!methods.length && !row.water && waterOnlyPlaces.has(place));
  };
  const zoneHasMon = (z, name) => {
    const place = spawnPlace(z), row = spawnTable(z)?.[name];
    if (!row) return false;
    return z.type === "Water" ? waterEncounter(place, row) : !row.water;
  };
  const on = Object.fromEntries(Object.keys(LAYERS).map((k) => [k, true]));
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  let started = false, mid = "0", M, img, s = 1, ox = 0, oy = 0, sel = null, hist = [], W = 0, H = 0, mon = "", cut = false, drag = null, res = [];
  let notes = [], placing = false;
  let pins = [], kinds = [], pinKind = "", placingPin = false, pickingPin = false;
  let seeingObjects = false, seenObject = "", routePlace = "";
  let traces = [], tracing = false, tracePlace = "", tracePts = [];
  let devMap = false, spawnNames = [], spawnMethods = {}, editMon = "", addAllMons = false;
  const TIME_CYCLES = ["DAWN", "DAY", "DUSK", "NIGHT"];
  const SHOPS = {
    "88|pokemart clerk": "Silph Co Department Store",
    "104|market clerk": "Violet Market",
    "8|market clerk": "Azalea Farmers Market",
    "28|pokemart clerk": "Cherrygrove Mart",
    "18|mechanic": "Bike Shop",
    "19|boathouse clerk": "Cherrygrove Boat House",
  };
  const shopStore = (o) => SHOPS[mid + "|" + String(nameOf(o) || "").trim().toLowerCase()] || "";
  const yen = (cost) => cost == null || cost === "" ? "" : "¥" + String(cost).replace(/,/g, "");
  const TILE = 128, TILE_PPT = 16, tiles = new Map(), nodeImgs = new Map();
  const nodeImg = (src) => {
    let im = nodeImgs.get(src);
    if (!im) { im = new Image(); im.onload = drawSoon; im.src = src; nodeImgs.set(src, im); }
    return im;
  };
  const nodeKind = (o) => o && (o.k === "tree" || o.k === "ore" || o.k === "cut_tree" || o.k === "rock_smash");
  const pinBox = (o) => {
    const im = o.img ? nodeImg(o.img) : null;
    const nw = im && im.naturalWidth ? im.naturalWidth : 32;
    const nh = im && im.naturalHeight ? im.naturalHeight : 32;
    const mag = s / TILE_PPT;
    const w = nw * mag, h = nh * mag;
    const x = X(Math.floor(o.x) + 0.5), y = Y(Math.floor(o.y) + 1);
    return { im, x: x - w / 2, y: y - h, w, h };
  };
  let cv, g, labelLayout = [];

  function shell() {
    if (root.querySelector(".browse")) return;
    root.innerHTML = `<div class="browse">
      <div class="browse-head">
        <div><h1 id="map-title"></h1><p id="map-meta" style="margin:4px 0 0"></p></div>
        <div class="map-bar">
          <button type="button" id="map-back" hidden>← Back</button>
          <button type="button" id="map-see-objects">See objects</button>
          <select id="map-sel" aria-label="Map"></select>
          <select id="map-time" aria-label="Time of day"><option value="">Any time</option><option>Dawn</option><option>Day</option><option>Dusk</option><option>Night</option></select>
          <select id="map-lvl" aria-label="Blockage level"><option value="99">All blockages</option><option value="10">Clearable at Lv 10</option><option value="20">Clearable at Lv 20</option><option value="35">Clearable at Lv 35</option></select>
          <div class="map-search"><input id="map-q" placeholder="Search NPC, place, Pokémon…" autocomplete="off"><div id="map-results"></div></div>
        </div>
      </div>
      <div class="map-layers" id="map-layers"></div>
      <div class="map-body">
        <div id="map-wrap"><canvas id="map-canvas"></canvas><div id="map-tip"></div><div id="map-legend"></div>
          <div class="map-zoom"><button type="button" id="map-zin" title="Zoom in">+</button><button type="button" id="map-zout" title="Zoom out">−</button><button type="button" id="map-fit" title="Fit map">⤢</button></div>
        </div>
        <aside id="map-side"></aside>
      </div>
    </div>`;
  }

  const partsOf = (z) => (z.parts && z.parts.length ? z.parts : [{ poly: z.poly || [], holes: z.holes || [] }]);
  const fitZone = (z) => {
    const pts = partsOf(z).flatMap((part) => part.poly || []);
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    z.b = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
    z.x = (z.b[0] + z.b[2]) / 2; z.y = (z.b[1] + z.b[3]) / 2;
  };
  const applyZones = () => {
    for (const [id, m] of Object.entries(DATA.maps)) m.zones.forEach((z, i) => {
      if (!z.parts || !z.parts.length) z.parts = [{ poly: (z.poly || []).map((p) => p.slice()), holes: z.holes || [] }];
      if (!z.base) z.base = partsOf(z).map((part) => ({ poly: part.poly.map((p) => p.slice()), holes: (part.holes || []).map((h) => h.map((p) => p.slice())) }));
      const savedPoly = E.zones[id + ":" + i]?.poly;
      if (savedPoly?.length > 2) z.parts = [{ poly: savedPoly.map((p) => p.slice()), holes: [] }];
      else z.parts = z.base.map((part) => ({ poly: part.poly.map((p) => p.slice()), holes: (part.holes || []).map((h) => h.map((p) => p.slice())) }));
      z.poly = z.parts[0].poly;
      fitZone(z); z.k = "zone"; z.n = (z.p || "Wild area") + " · " + z.type;
    });
  };
  const X = (x) => x * s + ox, Y = (y) => y * s + oy;
  const ui = (k, f) => E.ui[k] ?? f;
  const labelOf = (n) => E.labels[n] ?? n;
  const objKey = (o) => mid + ":" + M.objs.indexOf(o);
  const zoneKey = (z) => mid + ":" + M.zones.indexOf(z);
  const noteTitle = (text) => String(text || "").trim().split("\n")[0] || "Note";
  const noteObj = (row) => ({ k: "note", id: row.id, map: String(row.map), x: Number(row.x), y: Number(row.y), note: row.note || "", n: noteTitle(row.note) });
  const notesHere = () => notes.filter((n) => n.map === mid);
  const shownNote = (n) => on.note && n.map === mid && inPlay(n.x, n.y);
  const kindOf = (id) => kinds.find((row) => row.id === id) || null;
  const pinObj = (row) => {
    const kind = kindOf(row.kind) || {};
    return { pin: true, id: row.id, map: String(row.map), x: Number(row.x), y: Number(row.y), kind: row.kind, k: kind.k || "tree", n: kind.n || row.kind, tool: kind.tool, skill: kind.skill, lvl: kind.lvl, tier: kind.tier, img: kind.img };
  };
  const terrainOf = (place) => {
    const methods = new Set(Object.values(DATA.spawns[place] || {}).flatMap((row) => row.m || []));
    if (methods.has("Sand Tiles")) return "Beach";
    if (methods.has("Tall Grass") || methods.has("Trees")) return "Grass";
    if (methods.has("Enraged")) return "Enraged";
    return "Grass";
  };
  const traceObj = (row) => {
    const poly = (row.poly || []).map((p) => [Number(p[0]), Number(p[1])]);
    const z = { k: "zone", trace: true, id: row.id, map: String(row.map), p: row.place, type: terrainOf(row.place), ter: terrainOf(row.place), g: "trace:" + row.place, parts: [{ poly, holes: [] }], poly, n: row.place };
    fitZone(z);
    return z;
  };
  const tracesHere = () => traces.filter((z) => z.map === mid);
  const zonesHere = () => M.zones.concat(tracesHere());
  const tracedPlaces = () => new Set(traces.map((z) => z.p));
  const unzonedPlaces = () => {
    const zoned = new Set(Object.values(DATA.maps).flatMap((m) => (m.zones || []).map((z) => z.p)));
    return Object.keys(DATA.spawns).filter((p) => !zoned.has(p) && !tracedPlaces().has(p)).sort();
  };
  const pinsHere = () => pins.filter((n) => n.map === mid);
  const shownPin = (o) => o.k !== "ore" && on[o.k] && o.map === mid && inPlay(o.x, o.y) && !(o.lvl > +$("map-lvl").value);
  const objectInfo = (row) => [row.tool, row.skill && row.lvl ? `${row.skill} level ${row.lvl}` : row.skill, row.tier ? `Tier ${row.tier}` : ""].filter(Boolean).join(" · ");
  const nameOf = (o) => o.pin ? o.n : o.k === "note" ? noteTitle(o.note) : o.k === "zone" ? (E.zones[zoneKey(o)]?.n ?? o.n) : (E.objs[objKey(o)]?.n ?? o.n);
  const mapName = (id) => E.ui["map." + id] ?? DATA.maps[id].name;
  const pointIn = (p, x, y) => {
    let c = false;
    for (let i = 0, j = p.length - 1; i < p.length; j = i++) if ((p[i][1] > y) !== (p[j][1] > y) && x < (p[j][0] - p[i][0]) * (y - p[i][1]) / (p[j][1] - p[i][1]) + p[i][0]) c = !c;
    return c;
  };
  const holesOf = (id = mid) => ((T[id] && T[id].holes) || []).filter((h) => h && h.closed && h.pts && h.pts.length > 2);
  const inHole = (x, y) => holesOf().some((h) => pointIn(h.pts, x, y));
  const inPlay = (x, y) => {
    if (!cut) return true;
    const t = T[mid];
    if (t?.closed && !pointIn(t.pts, x, y)) return false;
    return !inHole(x, y);
  };
  const hiddenObj = (o) => o && o.k !== "zone" && !!(E.objs[mid + ":" + M.objs.indexOf(o)] || {}).hide;
  const shown = (o) => {
    if (hiddenObj(o)) return false;
    if (o.k === "ore" || !on[o.k]) return false;
    if (!inPlay(o.x, o.y)) return false;
    const t = $("map-time").value.toUpperCase();
    if (t && o.t && !o.t.includes(t)) return false;
    return !(o.lvl > +$("map-lvl").value);
  };
  const rad = () => Math.max(4, Math.min(10, s * 1.3));
  const viewBox = () => {
    const t = T[mid];
    if (cut && t?.closed) {
      const xs = t.pts.map((p) => p[0]), ys = t.pts.map((p) => p[1]);
      let minx = Math.min(...xs), miny = Math.min(...ys), maxx = Math.max(...xs), maxy = Math.max(...ys);
      if (mid === "0") {
        const pad = 40, [bx, by, bw, bh] = M.box;
        minx = Math.max(bx, minx - pad);
        miny = Math.max(by, miny - pad);
        maxx = Math.min(bx + bw, maxx + pad);
        maxy = Math.min(by + bh, maxy + pad);
      }
      return [minx, miny, maxx - minx, maxy - miny];
    }
    if (mid !== "0" && M.view) return M.view;
    return M.box;
  };

  function tileHitsPlay(cx, cy) {
    if (!cut) return true;
    const t = T[mid];
    if (!t?.closed) return true;
    for (let y = cy; y <= cy + TILE; y += 2) for (let x = cx; x <= cx + TILE; x += 2) if (inPlay(x + 0.5, y + 0.5)) return true;
    return false;
  }
  function tileImg(cx, cy) {
    const k = cx + "_" + cy;
    let im = tiles.get(k);
    if (!im) { im = new Image(); im.onload = drawSoon; im.src = "map/tiles/" + k + ".png?v=fac83ba51b"; tiles.set(k, im); }
    return im;
  }
  function drawMap() {
    const [bx, by, bw, bh] = M.box;
    if (mid !== "0") { if (img.complete) g.drawImage(img, X(bx), Y(by), bw * s, bh * s); return; }
    g.imageSmoothingEnabled = s < 4;
    if (img.complete) g.drawImage(img, X(bx), Y(by), bw * s, bh * s);
    if (s < 8) return;
    g.imageSmoothingEnabled = s < TILE_PPT;
    const x0 = Math.floor(((0 - ox) / s) / TILE) * TILE, y0 = Math.floor(((0 - oy) / s) / TILE) * TILE;
    const x1 = Math.ceil(((W - ox) / s) / TILE) * TILE, y1 = Math.ceil(((H - oy) / s) / TILE) * TILE;
    const keep = new Set();
    for (let cy = y0; cy < y1; cy += TILE) for (let cx = x0; cx < x1; cx += TILE) {
      if (cx + TILE < bx || cy + TILE < by || cx > bx + bw || cy > by + bh) continue;
      if (!tileHitsPlay(cx, cy)) continue;
      keep.add(cx + "_" + cy);
      const im = tileImg(cx, cy);
      if (im.complete && im.naturalWidth) g.drawImage(im, X(cx), Y(cy), TILE * s, TILE * s);
    }
    if (tiles.size > 280) for (const k of tiles.keys()) if (!keep.has(k)) tiles.delete(k);
  }

  const fogTex = document.createElement("canvas"), fogMask = document.createElement("canvas"), fogLayer = document.createElement("canvas");
  const fogSoft = document.createElement("canvas"), fogSoft2 = document.createElement("canvas"), frame = document.createElement("canvas");
  const content = document.createElement("canvas"), playMask = document.createElement("canvas");
  let fg = frame.getContext("2d"), cg = content.getContext("2d"), drawWait = 0;
  function fogHash(x, y) { const n = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return n - Math.floor(n); }
  function fogSmooth(t) { return t * t * (3 - 2 * t); }
  function fogNoise(x, y, period) {
    const x0 = Math.floor(x), y0 = Math.floor(y), fx = fogSmooth(x - x0), fy = fogSmooth(y - y0);
    const wrap = (v) => ((v % period) + period) % period;
    const sample = (ix, iy) => fogHash(wrap(ix), wrap(iy));
    const a = sample(x0, y0), b = sample(x0 + 1, y0), c = sample(x0, y0 + 1), d = sample(x0 + 1, y0 + 1);
    return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy;
  }
  const edgeNoise = new Float32Array(64 * 64);
  for (let y = 0; y < 64; y++) for (let x = 0; x < 64; x++) edgeNoise[y * 64 + x] = fogHash(x, y);
  function edgeNoiseAt(x, y) {
    const x0 = Math.floor(x), y0 = Math.floor(y), fx = fogSmooth(x - x0), fy = fogSmooth(y - y0);
    const ix = x0 & 63, iy = y0 & 63, ix1 = (ix + 1) & 63, iy1 = (iy + 1) & 63;
    const a = edgeNoise[iy * 64 + ix], b = edgeNoise[iy * 64 + ix1], c = edgeNoise[iy1 * 64 + ix], d = edgeNoise[iy1 * 64 + ix1];
    return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy;
  }
  function fogFbm(x, y) {
    let v = 0, amp = .5, freq = 1, norm = 0, period = 4;
    for (let i = 0; i < 5; i++) { v += amp * fogNoise(x * freq, y * freq, period); norm += amp; amp *= .52; freq *= 2; period *= 2; }
    return v / norm;
  }
  function buildFogTex() {
    const N = 512; fogTex.width = N; fogTex.height = N;
    const c = fogTex.getContext("2d"), image = c.createImageData(N, N), px = image.data;
    for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
      const u = x / N * 4, v = y / N * 4;
      const bank = fogFbm(u, v), puff = fogFbm(u * 2, v * 2);
      const t = Math.max(0, Math.min(1, bank * .62 + puff * .38));
      const i = (y * N + x) * 4;
      px[i] = 142 + (198 - 142) * t; px[i + 1] = 176 + (214 - 176) * t; px[i + 2] = 194 + (218 - 194) * t; px[i + 3] = 255;
    }
    c.putImageData(image, 0, 0);
  }
  let fogWorld = null, playWorld = null, maskKey = "", maskOrigin = [0, 0], maskSpan = [1, 1], fogBuiltS = 0, maskTimer = 0;
  function sizeCanvas(canvas, w, h) {
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  }
  function viewMap() { return [(0 - ox) / s, (0 - oy) / s, W / Math.max(s, .001), H / Math.max(s, .001)]; }
  function maskCovers(vx, vy, vw, vh) {
    return fogWorld && maskOrigin[0] <= vx && maskOrigin[1] <= vy && maskOrigin[0] + maskSpan[0] >= vx + vw && maskOrigin[1] + maskSpan[1] >= vy + vh;
  }
  function buildWorldMasks(t, holes, force) {
    const [vx, vy, vw, vh] = viewMap();
    if (fogWorld && playWorld && maskKey === mid && maskCovers(vx, vy, vw, vh) && !force) {
      if (Math.abs(fogBuiltS - s) < .0001) return;
      if (maskTimer) clearTimeout(maskTimer);
      maskTimer = setTimeout(() => { maskTimer = 0; if (!M) return; buildWorldMasks(T[mid], holesOf(), true); draw(); }, 80);
      return;
    }
    const feather = Math.max(18, Math.min(54, 16 + 10 * s));
    const [bx, by, bw, bh] = viewBox();
    const pad = Math.ceil(feather / Math.max(s, .2)) + Math.ceil(160 / Math.max(s, .2));
    const overview = vw >= bw * .85 && vh >= bh * .85;
    const x0 = Math.floor((overview ? Math.min(bx, vx) : vx) - pad);
    const y0 = Math.floor((overview ? Math.min(by, vy) : vy) - pad);
    const x1 = Math.ceil((overview ? Math.max(bx + bw, vx + vw) : vx + vw) + pad);
    const y1 = Math.ceil((overview ? Math.max(by + bh, vy + vh) : vy + vh) + pad);
    const ww = Math.max(1, x1 - x0), wh = Math.max(1, y1 - y0);
    const fogScale = Math.min(1, 720 / Math.max(ww, wh));
    const fw = Math.max(1, Math.round(ww * fogScale)), fh = Math.max(1, Math.round(wh * fogScale));
    maskOrigin = [x0, y0]; maskSpan = [ww, wh];
    if (!fogWorld) fogWorld = document.createElement("canvas");
    if (!playWorld) playWorld = document.createElement("canvas");
    sizeCanvas(fogMask, ww, wh); sizeCanvas(fogSoft, fw, fh); sizeCanvas(fogSoft2, fw, fh);
    sizeCanvas(playWorld, ww, wh); sizeCanvas(fogWorld, fw, fh);
    const m = fogMask.getContext("2d");
    m.setTransform(1, 0, 0, 1, 0, 0); m.clearRect(0, 0, ww, wh); m.fillStyle = "#fff";
    const path = (ctx, pts) => { ctx.beginPath(); pts.forEach((p, i) => ctx[i ? "lineTo" : "moveTo"](p[0] - x0, p[1] - y0)); ctx.closePath(); };
    if (t?.closed) {
      m.fillRect(0, 0, ww, wh);
      m.globalCompositeOperation = "destination-out";
      path(m, t.pts); m.fill();
      m.globalCompositeOperation = "source-over";
    }
    for (const h of holes) { path(m, h.pts); m.fill(); }
    const featherMap = feather / Math.max(s, .2);
    m.lineJoin = "round"; m.lineCap = "round"; m.strokeStyle = "#fff"; m.lineWidth = Math.max(1, featherMap * .42);
    if (t?.closed) { path(m, t.pts); m.stroke(); }
    for (const h of holes) { path(m, h.pts); m.stroke(); }
    const b = fogSoft.getContext("2d");
    b.setTransform(1, 0, 0, 1, 0, 0); b.imageSmoothingEnabled = true; b.filter = `blur(${Math.max(1, featherMap * fogScale * .55).toFixed(1)}px)`; b.clearRect(0, 0, fw, fh); b.drawImage(fogMask, 0, 0, fw, fh);
    const b2 = fogSoft2.getContext("2d", { willReadFrequently: true });
    b2.setTransform(1, 0, 0, 1, 0, 0); b2.imageSmoothingEnabled = true; b2.filter = `blur(${Math.max(1, featherMap * fogScale * .7).toFixed(1)}px)`; b2.clearRect(0, 0, fw, fh); b2.drawImage(fogSoft, 0, 0);
    const image = b2.getImageData(0, 0, fw, fh), px = image.data;
    const smooth = (a) => { a = Math.max(0, Math.min(1, a)); return a * a * (3 - 2 * a); };
    for (let y = 0; y < fh; y++) for (let x = 0; x < fw; x++) {
      const i = (y * fw + x) * 4, raw = px[i + 3];
      px[i] = 255; px[i + 1] = 255; px[i + 2] = 255;
      if (raw === 0 || raw === 255) { px[i + 3] = raw === 255 ? 255 : 0; continue; }
      let a = smooth((raw / 255 - .04) / .9);
      if (a > 0 && a < 1) {
        const n = edgeNoiseAt((x0 + x / fogScale) / 18, (y0 + y / fogScale) / 18);
        const edge = 1 - Math.abs(a * 2 - 1);
        a = Math.max(0, Math.min(1, a + (n - .5) * .72 * edge));
      }
      px[i + 3] = Math.round(a * 255);
    }
    b2.putImageData(image, 0, 0);
    const fogCtx = fogWorld.getContext("2d");
    fogCtx.setTransform(1, 0, 0, 1, 0, 0); fogCtx.clearRect(0, 0, fw, fh); fogCtx.drawImage(fogSoft2, 0, 0);
    const pm = playWorld.getContext("2d");
    pm.setTransform(1, 0, 0, 1, 0, 0); pm.clearRect(0, 0, ww, wh); pm.fillStyle = "#fff";
    if (t?.closed && t.pts.length > 2) { path(pm, t.pts); pm.fill(); }
    else pm.fillRect(0, 0, ww, wh);
    pm.globalCompositeOperation = "destination-out";
    for (const h of holes) { path(pm, h.pts); pm.fill(); }
    pm.globalCompositeOperation = "source-over";
    maskKey = mid;
    fogBuiltS = s;
  }
  function paintFog(t, holes) {
    buildWorldMasks(t, holes);
    const d = devicePixelRatio || 1;
    sizeCanvas(fogLayer, Math.max(1, Math.round(W * d)), Math.max(1, Math.round(H * d)));
    const f = fogLayer.getContext("2d");
    f.setTransform(d, 0, 0, d, 0, 0); f.clearRect(0, 0, W, H);
    const tile = Math.max(220, Math.min(480, Math.round(120 * s)));
    const x0 = ((Math.round(ox) % tile) + tile) % tile - tile, y0 = ((Math.round(oy) % tile) + tile) % tile - tile;
    f.imageSmoothingEnabled = true;
    for (let y = y0; y < H + tile; y += tile) for (let x = x0; x < W + tile; x += tile) f.drawImage(fogTex, x, y, tile + 1, tile + 1);
    f.globalCompositeOperation = "destination-in";
    f.drawImage(fogWorld, X(maskOrigin[0]), Y(maskOrigin[1]), maskSpan[0] * s, maskSpan[1] * s);
    f.globalCompositeOperation = "source-over";
    g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.drawImage(fogLayer, 0, 0); g.restore();
    g.setTransform(d, 0, 0, d, 0, 0); g.globalAlpha = 1;
  }
  function eraseHidden(t, holes) {
    buildWorldMasks(t, holes);
    const d = devicePixelRatio || 1;
    cg.save();
    cg.setTransform(d, 0, 0, d, 0, 0);
    cg.globalCompositeOperation = "destination-in";
    cg.imageSmoothingEnabled = true;
    cg.drawImage(playWorld, X(maskOrigin[0]), Y(maskOrigin[1]), playWorld.width * s, playWorld.height * s);
    cg.restore();
  }
  function drawSoon() {
    if (drawWait) return;
    drawWait = requestAnimationFrame(() => { drawWait = 0; draw(); });
  }
  function paintFrame() {
    const d = devicePixelRatio || 1; g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, W, H); g.fillStyle = mid === "0" ? "#a9c4d2" : "#000"; g.fillRect(0, 0, W, H);
    const t = T[mid], holes = holesOf(), clipped = cut && (t?.closed || holes.length);
    g.imageSmoothingEnabled = mid === "0" ? s < 4 : s < 16;
    if (content.width !== frame.width || content.height !== frame.height) {
      content.width = frame.width; content.height = frame.height;
      cg = content.getContext("2d");
    }
    const screenG = g;
    g = cg;
    try {
    g.setTransform(d, 0, 0, d, 0, 0);
    g.clearRect(0, 0, W, H);
    g.imageSmoothingEnabled = mid === "0" ? s < 4 : s < 16;
    drawMap();
    if (on.zone) {
      const groups = new Map(), hot = [];
      for (const z of zonesHere()) {
        if (X(z.b[2]) < 0 || Y(z.b[3]) < 0 || X(z.b[0]) > W || Y(z.b[1]) > H) continue;
        if (clipped && !inPlay(z.x, z.y) && !z.poly.some((p) => inPlay(p[0], p[1]))) continue;
        const hit = sel && sel.k === "zone" && sel === z, match = mon && zoneHasMon(z, mon);
        if (hit || match) { hot.push(z); continue; }
        if (!groups.has(z.type)) groups.set(z.type, []);
        groups.get(z.type).push(z);
      }
      const trace = (z) => {
        for (const part of partsOf(z)) {
          (part.poly || []).forEach((p, i) => g[i ? "lineTo" : "moveTo"](X(p[0]), Y(p[1])));
          g.closePath();
          for (const hole of part.holes || []) {
            hole.forEach((p, i) => g[i ? "lineTo" : "moveTo"](X(p[0]), Y(p[1])));
            g.closePath();
          }
        }
      };
      for (const [type, list] of groups) {
        g.beginPath();
        for (const z of list) trace(z);
        g.globalAlpha = mon ? .08 : .35; g.fillStyle = ZC[type]; g.fill("evenodd");
        g.globalAlpha = mon ? .2 : 1; g.strokeStyle = ZC[type]; g.lineWidth = 1; g.stroke(); g.globalAlpha = 1;
      }
      for (const z of hot) {
        const hit = sel && sel.k === "zone" && sel === z, match = mon && zoneHasMon(z, mon);
        g.beginPath(); trace(z);
        if (match) {
          g.globalAlpha = .82; g.fillStyle = "#ffe14a"; g.fill("evenodd");
          g.globalAlpha = 1; g.strokeStyle = "#111827"; g.lineWidth = 3; g.stroke();
          g.strokeStyle = "#fff7ae"; g.lineWidth = 1.5; g.stroke();
        } else {
          g.globalAlpha = .65; g.fillStyle = ZC[z.type]; g.fill("evenodd");
          g.globalAlpha = 1; g.strokeStyle = hit ? "#fff" : ZC[z.type]; g.lineWidth = hit ? 2 : 1; g.stroke();
        }
      }
      if (mon) {
        for (const z of hot) {
          if (!zoneHasMon(z, mon)) continue;
          const [mx, my] = zoneAnchor(z);
          if (clipped && !inPlay(mx, my)) continue;
          const x = X(mx), y = Y(my), size = Math.max(12, Math.min(20, 10 + s));
          g.beginPath();
          g.moveTo(x, y);
          g.lineTo(x - size * 0.55, y - size);
          g.lineTo(x + size * 0.55, y - size);
          g.closePath();
          g.fillStyle = "#ffe14a";
          g.strokeStyle = "#111827";
          g.lineWidth = 2;
          g.fill();
          g.stroke();
        }
      }
    }
    if (tracing && tracePts.length) {
      g.beginPath();
      tracePts.forEach((p, i) => g[i ? "lineTo" : "moveTo"](X(p[0]), Y(p[1])));
      g.strokeStyle = "#f6c453"; g.lineWidth = 2; g.stroke();
      for (const p of tracePts) { g.beginPath(); g.arc(X(p[0]), Y(p[1]), 4, 0, 7); g.fillStyle = "#f6c453"; g.fill(); }
    }
    const r = rad(); g.textAlign = "center"; g.textBaseline = "middle";
    const list = M.objs.filter(shown).sort((a, b) => (a === sel) - (b === sel));
    for (const o of list) {
      if (nodeKind(o)) continue;
      const x = X(o.x), y = Y(o.y); if (x < -20 || y < -20 || x > W + 20 || y > H + 20) continue;
      const rr = o === sel ? r + 4 : r; g.beginPath(); g.arc(x, y, rr, 0, 7); g.fillStyle = LAYERS[o.k][1]; g.fill();
      g.lineWidth = o === sel ? 3 : 1.5; g.strokeStyle = o === sel ? "#fff" : "#0b1422"; g.stroke();
      if (rr >= 8) { g.fillStyle = "#0b1422"; g.font = `700 ${rr + 2}px Segoe UI`; g.fillText(LAYERS[o.k][2], x, y + 1); }
    }
    const marks = list.filter(nodeKind).concat(pinsHere().filter(shownPin)).sort((a, b) => (a === sel) - (b === sel));
    const smooth = g.imageSmoothingEnabled;
    g.imageSmoothingEnabled = false;
    for (const o of marks) {
      const box = pinBox(o); if (box.x > W + 20 || box.y > H + 20 || box.x + box.w < -20 || box.y + box.h < -20) continue;
      if (box.im && box.im.complete && box.im.naturalWidth) g.drawImage(box.im, box.x, box.y, box.w, box.h);
      else { const rr = o === sel ? r + 4 : r; g.beginPath(); g.arc(X(o.x), Y(o.y), rr, 0, 7); g.fillStyle = LAYERS[o.k][1]; g.fill(); }
      if (o === sel) { g.strokeStyle = "#fff"; g.lineWidth = 2; g.strokeRect(box.x - 2, box.y - 2, box.w + 4, box.h + 4); }
    }
    g.imageSmoothingEnabled = smooth;
    const pins = notesHere().filter(shownNote).concat(sel?.k === "note" && sel.map === mid && !sel.id ? [sel] : []).sort((a, b) => (a === sel) - (b === sel));
    for (const o of pins) {
      const x = X(o.x), y = Y(o.y); if (x < -20 || y < -20 || x > W + 20 || y > H + 20) continue;
      const rr = o === sel ? r + 4 : r; g.beginPath(); g.arc(x, y, rr, 0, 7); g.fillStyle = LAYERS.note[1]; g.fill();
      g.lineWidth = o === sel ? 3 : 1.5; g.strokeStyle = o === sel ? "#fff" : "#0b1422"; g.stroke();
      if (rr >= 8) { g.fillStyle = "#0b1422"; g.font = `700 ${rr + 1}px Segoe UI`; g.fillText(LAYERS.note[2], x, y + 1); }
    }
    if (clipped) eraseHidden(t, holes);
    } finally { g = screenG; }
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.drawImage(content, 0, 0);
    g.setTransform(d, 0, 0, d, 0, 0);
    if (clipped) paintFog(t, holes);
    if (mid === "0" && s < 5) {
      g.font = "600 13px Segoe UI"; g.lineWidth = 4; g.strokeStyle = "rgba(7,13,22,.9)"; g.fillStyle = "#fff";
      labelLayout = layoutMapLabels(clipped);
      for (const item of labelLayout) {
        g.textAlign = item.area ? "center" : "left";
        g.textBaseline = item.area ? "middle" : "alphabetic";
        g.strokeText(item.name, item.sx, item.sy); g.fillText(item.name, item.sx, item.sy);
      }
      g.textAlign = "left"; g.textBaseline = "alphabetic";
    } else labelLayout = [];
  }
  function draw() {
    if (!g || !M) return;
    if (frame.width !== cv.width || frame.height !== cv.height) {
      frame.width = Math.max(1, cv.width); frame.height = Math.max(1, cv.height);
      fg = frame.getContext("2d");
    }
    if (cv.width < 2 || cv.height < 2) return;
    const screen = g;
    g = fg;
    try { paintFrame(); }
    finally { g = screen; }
    screen.setTransform(1, 0, 0, 1, 0, 0);
    screen.drawImage(frame, 0, 0);
  }
  function size() {
    const r = $("map-wrap").getBoundingClientRect(), d = devicePixelRatio || 1;
    ox += (r.width - W) / 2; oy += (r.height - H) / 2;
    W = r.width; H = r.height;
    const cw = Math.max(1, Math.round(W * d)), ch = Math.max(1, Math.round(H * d));
    if (cv.width !== cw || cv.height !== ch) { cv.width = cw; cv.height = ch; }
  }
  function fitScale() {
    const [bx, by, bw, bh] = viewBox();
    const pad = 24;
    return Math.min((W - pad * 2) / Math.max(bw, 1), (H - pad * 2) / Math.max(bh, 1)) * (mid === "0" && !pad ? .96 : 1);
  }
  function clampView() {
    if (!M) return;
    const minS = fitScale();
    if (s < minS) s = minS;
    const [bx, by, bw, bh] = viewBox();
    const margin = 18;
    const mapW = bw * s, mapH = bh * s;
    if (mapW <= W - margin * 2) ox = (W - mapW) / 2 - bx * s;
    else {
      const left = bx * s + ox, right = (bx + bw) * s + ox;
      if (left > margin) ox -= left - margin;
      if (right < W - margin) ox += (W - margin) - right;
    }
    if (mapH <= H - margin * 2) oy = (H - mapH) / 2 - by * s;
    else {
      const top = by * s + oy, bottom = (by + bh) * s + oy;
      if (top > margin) oy -= top - margin;
      if (bottom < H - margin) oy += (H - margin) - bottom;
    }
  }
  function fit() {
    const [bx, by, bw, bh] = viewBox();
    s = fitScale();
    center(bx + bw / 2, by + bh / 2);
  }
  function center(x, y) { ox = W / 2 - x * s; oy = H / 2 - y * s; clampView(); draw(); }
  function zoom(f, x = W / 2, y = H / 2) { const n = Math.max(fitScale(), Math.min(48, s * f)); ox = x - (x - ox) * n / s; oy = y - (y - oy) * n / s; s = n; clampView(); draw(); }
  function fillMaps() {
    $("map-sel").innerHTML = Object.entries(DATA.maps).sort((a, b) => a[0] === "0" ? -1 : b[0] === "0" ? 1 : a[1].name.localeCompare(b[1].name)).map(([i, m]) => `<option value="${i}">${esc(mapName(i))}</option>`).join("");
    $("map-sel").value = mid;
  }
  function openMap(id, at, keep = true) {
    if (!DATA.maps[id]) return;
    if (keep && M && id !== mid) hist.push({ mid, s, ox, oy });
    mid = id; M = DATA.maps[id]; sel = null; routePlace = ""; setPlacingPin(false); setTracing(false); setSeeingObjects(false);
    cut = !!T[id]?.closed || holesOf(id).length > 0;
    $("map-tip").style.display = "none";
    img = new Image(); img.onload = drawSoon; img.src = mid === "0" ? "map/overworld.png" : M.img;
    $("map-sel").value = id; $("map-title").textContent = mapName(id); $("map-back").hidden = !hist.length;
    refresh(); fit(); if (at && id === "0") { s = 6; center(at[0], at[1]); } side();
  }
  function refresh() {
    $("map-layers").innerHTML = Object.entries(LAYERS).map(([k, [n, c]]) => {
      const extra = pinsHere().filter((o) => o.k === k && inPlay(o.x, o.y)).length;
      const timed = (o) => { if (hiddenObj(o) || !inPlay(o.x, o.y)) return false; const t = $("map-time").value.toUpperCase(); if (t && o.t && !o.t.includes(t)) return false; return !(o.lvl > +$("map-lvl").value); };
      const cnt = k === "zone" ? zonesHere().length : k === "note" ? notesHere().filter((n) => inPlay(n.x, n.y)).length : M.objs.filter((o) => o.k === k && timed(o)).length + extra;
      const num = k === "zone" || k === "quest_npc" ? "" : ` <b>${cnt}</b>`;
      return cnt || k === "note" || k === "tree" ? `<button type="button" class="${on[k] ? "on" : ""}" data-l="${k}"><i style="background:${c}"></i><span>${esc(ui("layer." + k, n))}</span>${num}</button>` : "";
    }).join("");
    $("map-legend").innerHTML = on.zone ? [...new Set(zonesHere().map((z) => z.type))].map((t) => `<span><i class="map-sw" style="background:${ZC[t]}"></i><span>${esc(ui("terrain." + t, t))}</span></span>`).join("") : "";
    const n = M.objs.filter(shown).length + notesHere().filter(shownNote).length + pinsHere().filter(shownPin).length, auto = `${n} markers · ${new Set(zonesHere().map((z) => z.g)).size} encounter groups`;
    $("map-meta").textContent = ui("meta", auto); $("map-title").textContent = mapName(mid);
    size(); draw();
  }
  const row = (a, b) => b ? `<dt>${esc(a)}</dt><dd>${esc(b)}</dd>` : "";
  const cap = (t) => t[0] + t.slice(1).toLowerCase();
  function spawnRules(row) {
    const nested = Array.isArray(row && row.nest) ? row.nest : (Array.isArray(row && row.n) ? row.n : []);
    const rules = nested.map((rule) => ({
      t: [...new Set((rule.t || []).map((item) => String(item || "").toUpperCase()))].filter((item) => TIME_CYCLES.includes(item)),
      m: [...new Set(rule.m || [])].filter(Boolean),
    })).filter((rule) => rule.m.length);
    if (rules.length) return rules;
    return [{
      t: [...new Set(((row && row.t) || []).map((item) => String(item || "").toUpperCase()))].filter((item) => TIME_CYCLES.includes(item)),
      m: [...new Set((row && row.m) || [])].filter(Boolean),
    }];
  }
  function sideRules(z, row) {
    return spawnRules(row).map((rule) => ({
      t: rule.t,
      m: z.type === "Water" ? rule.m.filter((m) => WATER_METHODS.has(m)) : rule.m.filter((m) => !WATER_METHODS.has(m)),
    })).filter((rule) => rule.m.length);
  }
  function ruleAtTime(rule, when) {
    return !when || !rule.t || !rule.t.length || rule.t.includes(when);
  }
  function zoneMons(z, allTimes) {
    const ed = E.zones[zoneKey(z)] || {}, hide = new Set(ed.hide || []), methods = ed.methods || {};
    const names = ed.names || {};
    const place = spawnPlace(z);
    const table = spawnTable(z);
    const when = $("map-time") && $("map-time").value.toUpperCase();
    const timed = (v) => {
      if (allTimes || !when) return true;
      const rules = sideRules(z, v);
      if (!rules.length) return !v.t || !v.t.length || v.t.includes(when);
      return rules.some((rule) => ruleAtTime(rule, when));
    };
    const detail = (v) => {
      const rules = sideRules(z, v);
      const matching = allTimes || !when ? rules : rules.filter((rule) => ruleAtTime(rule, when));
      const shown = matching.length ? matching : rules;
      if (methods[v.src]) return [methods[v.src]];
      const lines = shown.map((rule) => {
        const method = rule.m.join(", ") || "Method not recorded";
        const times = (rule.t || []).map(cap).join(", ");
        return times ? times + ": " + method : method;
      }).filter(Boolean);
      if (lines.length) return lines;
      const recorded = [...new Set(v.m || [])].filter(Boolean);
      const fallback = z.type === "Water" ? recorded.filter((m) => WATER_METHODS.has(m)) : recorded;
      return [fallback.join(", ") || "Method not recorded"];
    };
    const base = Object.entries(table).filter(([n, v]) => !hide.has(n) && timed(v) && (z.type === "Water" ? waterEncounter(place, v) : !v.water)).map(([n, v]) => ({ n: names[n] || n, src: n, log: v.log, m: v.m, t: v.t, nest: v.n }));
    return base.concat((ed.extra || []).filter((x) => x.n && !hide.has(x.n)).map((x) => ({ ...x, src: x.n }))).map((v) => ({ ...v, m: detail(v) }));
  }
  function zonesForPlace(place) {
    const want = spawnPlace({ p: place });
    return Object.values(DATA.maps).flatMap((map) => (map.zones || []).filter((z) => z.p === place || spawnPlace(z) === want));
  }
  function mergeRouteRow(into, row) {
    const rules = spawnRules(row);
    for (const rule of rules) {
      const key = (rule.t || []).join(",") + "|" + (rule.m || []).join(",");
      if (!into.keys.has(key)) {
        into.keys.add(key);
        into.n.push({ t: [...(rule.t || [])], m: [...(rule.m || [])] });
      }
    }
    into.m = [...new Set(into.n.flatMap((rule) => rule.m || []))];
    const times = [...new Set(into.n.flatMap((rule) => rule.t || []))];
    into.t = into.n.some((rule) => !(rule.t && rule.t.length)) ? [] : times;
    if (row.log) into.log = row.log;
    if (row.water && into.n.every((rule) => (rule.m || []).every((m) => WATER_METHODS.has(m)))) into.water = 1;
    else delete into.water;
  }
  function routeMons(place, allTimes) {
    const when = $("map-time") && $("map-time").value.toUpperCase();
    const merged = {};
    const take = (name, row) => {
      if (!merged[name]) merged[name] = { n: [], m: [], t: [], keys: new Set() };
      mergeRouteRow(merged[name], row);
    };
    const zones = zonesForPlace(place);
    if (zones.length) {
      for (const z of zones) {
        const table = spawnTable(z);
        for (const [name, row] of Object.entries(table)) {
          if (z.type === "Water" ? waterEncounter(spawnPlace(z), row) : !row.water) take(name, row);
        }
      }
    } else {
      for (const [name, row] of Object.entries(DATA.spawns[spawnPlace({ p: place })] || DATA.spawns[place] || {})) take(name, row);
    }
    return Object.entries(merged).map(([name, row]) => {
      const rules = spawnRules({ n: row.n, m: row.m, t: row.t });
      const matching = allTimes || !when ? rules : rules.filter((rule) => ruleAtTime(rule, when));
      if (!allTimes && when && !matching.length) return null;
      const shown = matching.length ? matching : rules;
      const lines = shown.map((rule) => {
        const method = rule.m.join(", ") || "Method not recorded";
        const times = (rule.t || []).map(cap).join(", ");
        return times ? times + ": " + method : method;
      }).filter(Boolean);
      return { n: name, src: name, m: lines.length ? lines : ["Method not recorded"] };
    }).filter(Boolean).sort((a, b) => a.n.localeCompare(b.n, undefined, { sensitivity: "base" }));
  }
  function routePanel(place) {
    const mons = routeMons(place);
    return `<p><button type="button" class="map-clear" id="map-route-back">← Places</button></p>
      <h2>${esc(labelOf(place))}</h2>
      <h3>${esc(ui("route.mons", "Pokémon known on this route"))}</h3>
      ${mons.length ? mons.map((v) => `<div class="map-mon${monMethodLines(v).length > 1 ? " nested" : ""}" data-mon="${esc(v.src)}"><span>${esc(v.n)}</span>${monMethodsHtml(v)}</div>`).join("") : `<p>${esc(ui("zone.none", "No Pokémon recorded in this area yet."))}</p>`}
      <p class="map-zone-hint">Click a patch on the map for the Pokémon in that spot.</p>`;
  }
  function monMethodLines(v) {
    if (Array.isArray(v.m)) return v.m.filter(Boolean);
    return v.m ? [v.m] : [];
  }
  function monMethodsHtml(v) {
    const lines = monMethodLines(v);
    if (lines.length <= 1) return `<span>${esc(lines[0] || "")}</span>`;
    return `<span class="map-mon-methods">${lines.map((line) => `<span>${esc(line)}</span>`).join("")}</span>`;
  }
  function side() {
    const el = $("map-side");
    if (seeingObjects && !sel) {
      const chosen = kindOf(seenObject);
      if (chosen) {
        el.innerHTML = `<p><button type="button" id="map-objects-back">← Objects</button></p>
        <span class="map-pill" style="color:${(LAYERS[chosen.k] || ["", "#d7b56d"])[1]};background:#0b1422">${esc(chosen.group || ONE[chosen.k] || "Object")}</span>
        <h2 style="margin-top:10px">${esc(chosen.n)}</h2>
        ${chosen.img ? `<div class="map-sprite"><img src="${esc(chosen.img)}" alt=""></div>` : ""}
        <dl>${row("Tool", chosen.tool)}${row("Skill", chosen.skill && chosen.lvl ? `${chosen.skill} level ${chosen.lvl}` : chosen.skill)}${row("Tier", chosen.tier)}</dl>
        ${chosen.k === "ore" ? `<p>Ore spawns at random in caves, so the map does not mark an exact spot.</p>` : ""}`;
        return;
      }
      const groups = [];
      for (const row of kinds) {
        let group = groups.find((item) => item.name === row.group);
        if (!group) { group = { name: row.group, rows: [] }; groups.push(group); }
        group.rows.push(row);
      }
      el.innerHTML = `<h2>See objects</h2><p>These are the blockage, harvestable tree, and ore images, with the tool and level for each. Choosing one shows its details and does not place it on the map.</p>` + (groups.length ? groups.map((group) => `<h3>${esc(group.name)}</h3><div class="map-pin-list">${group.rows.map((row) => `<button type="button" data-see-object="${esc(row.id)}">${row.img ? `<img src="${esc(row.img)}" alt="">` : ""}<span>${esc(row.n)}${objectInfo(row) ? `<small>${esc(objectInfo(row))}</small>` : ""}</span></button>`).join("")}</div>`).join("") : `<p>Object images are not loaded yet.</p>`);
      return;
    }
    if (tracing) {
      const places = unzonedPlaces();
      el.innerHTML = `<h2>Trace area</h2><p>Pick an area that has no zone yet, then click the map to trace its outline. These traces stay on this computer until they are added to the map.</p><p id="map-trace-status">${tracePlace ? "Click the map to outline " + esc(tracePlace) + ". Use Finish when the outline is closed." : ""}</p>` + (places.length ? `<div class="map-pin-list">${places.map((p) => `<button type="button" class="${p === tracePlace ? "on" : ""}" data-trace="${esc(p)}">${esc(p)}</button>`).join("")}</div>` : `<p>Every known area already has a zone or a trace.</p>`) + (tracePlace ? `<div class="map-note-actions"><button type="button" id="map-trace-finish">Finish</button><button type="button" id="map-trace-undo">Undo point</button><button type="button" id="map-trace-cancel">Cancel</button></div>` : "");
      return;
    }
    if (!sel) {
      let h = "";
      if (routePlace && !mon) {
        el.innerHTML = routePanel(routePlace);
        return;
      }
      if (mon) {
        const ps = [...new Set([...Object.keys(DATA.spawns).filter((p) => DATA.spawns[p][mon]), ...Object.values(DATA.maps).flatMap((map) => (map.zones || []).filter((z) => spawnTable(z)[mon]).map((z) => spawnPlace(z)))])];
        h += `<h2>${esc(mon)}</h2><p>${esc(ui("mon.help", `Highlighted areas are places where ${mon} is known.`))}</p><div class="map-list">${ps.map((p) => `<button type="button" data-go="${esc(p)}"><span>${esc(labelOf(p))}</span><span>→</span></button>`).join("")}</div><p><button type="button" class="map-clear" id="map-clear">Clear highlight</button></p>`;
      } else {
        h = `<h2>${esc(mapName(mid))}</h2><p>${esc(ui("side.help", "Click a marker for details, or a colored encounter zone to see the Pokémon known in that area. See objects shows blockage, tree, and ore images. Double-click an entrance to go inside."))}</p>`;
        if (mid === "0") h += `<h3>${esc(ui("jump.title", "Jump to"))}</h3><div class="map-list">${jumpPlaces().map((p) => `<button type="button" data-go="${esc(p)}"><span>${esc(labelOf(p))}</span><span>→</span></button>`).join("")}</div>`;
        else {
          const ds = [...new Map(M.objs.filter((o) => o.to).map((o) => [o.to, o])).values()];
          if (ds.length) h += `<h3>${esc(ui("exits.title", "Exits"))}</h3><div class="map-list">${ds.map((o) => `<button type="button" data-door="${M.objs.indexOf(o)}">${esc(nameOf(o))}<span>→</span></button>`).join("")}</div>`;
        }
      }
      el.innerHTML = h; return;
    }
    const o = sel;
    if (o.k === "note") {
      el.innerHTML = `<span class="map-pill" style="color:${LAYERS.note[1]};background:#0b1422">Note</span>
      <h2 style="margin-top:10px">${esc(noteTitle(o.note))}</h2>
      <label class="map-note-label" for="map-note">Note</label>
      <textarea id="map-note" maxlength="2000" rows="6">${esc(o.note)}</textarea>
      <div class="map-note-actions"><button type="button" id="map-note-save">Save</button><button type="button" id="map-note-delete">${o.id ? "Delete" : "Cancel"}</button></div>
      <p id="map-note-status"></p>`;
      $("map-note").focus();
      return;
    }
    if (o.pin) {
      el.innerHTML = `<span class="map-pill" style="color:${LAYERS[o.k][1]};background:#0b1422">${esc(ui("one." + o.k, ONE[o.k]))}</span>
      <h2 style="margin-top:10px">${esc(o.n)}</h2>
      ${o.img ? `<div class="map-sprite"><img src="${esc(o.img)}" alt=""></div>` : ""}
      <dl>${row("Map", mapName(mid))}${row("Tool", o.tool)}${row("Skill", o.skill && o.lvl ? `${o.skill} level ${o.lvl}` : o.skill)}${row("Tier", o.tier)}</dl>
      <p>This marker stays on this computer until it is added to the map.</p>
      <div class="map-note-actions"><button type="button" id="map-pin-delete">Delete</button></div>
      <p id="map-pin-status"></p>`;
      return;
    }
    if (o.k === "zone") {
      const id = zoneKey(o), ed = E.zones[id] || {}, mons = zoneMons(o);
      el.innerHTML = `<span class="map-pill" style="color:${ZC[o.type]};background:#0b1422">${esc(ui("zone.pill." + o.type, o.type + " encounter zone"))}</span>
      <h2 style="margin-top:10px">${esc(ed.place ?? (o.p || "Wild area"))}</h2>
      <dl>${row("Terrain", ed.ter ?? o.ter)}</dl>
      ${ed.note ? `<p>${esc(ed.note)}</p>` : ""}
      <h3>${esc(ui("zone.mons", "Pokémon known in this " + (o.type || "encounter") + " patch"))}</h3>
      ${devMap && !o.trace ? zoneEditor(o, zoneMons(o, true)) : (mons.length ? mons.map((v) => `<div class="map-mon${monMethodLines(v).length > 1 ? " nested" : ""}" data-mon="${esc(v.src)}"><span>${esc(v.n)}</span>${monMethodsHtml(v)}</div>`).join("") : `<p>${esc(ui("zone.none", "No Pokémon recorded in this area yet."))}</p>`)}
      ${o.trace ? `<p>This area stays on this computer until it is added to the map.</p><div class="map-note-actions"><button type="button" id="map-trace-delete">Delete</button></div><p id="map-trace-status"></p>` : ""}`;
      return;
    }
    const person = ["npc", "quest_npc", "trainer"].includes(o.k), id = objKey(o), ed = E.objs[id] || {};
    el.innerHTML = `<span class="map-pill" style="color:${LAYERS[o.k][1]};background:#0b1422">${esc(ui("one." + o.k, ONE[o.k]))}</span>
    <h2 style="margin-top:10px">${esc(nameOf(o))}</h2>
    ${o.img ? `<div class="map-sprite"><img src="${esc(o.img)}" alt=""></div>` : ""}
    <dl>${row("Map", mapName(mid))}${row("Tool", ed.tool ?? o.tool)}${row("Skill", ed.skill ?? (o.skill && `${o.skill} level ${o.lvl}`))}${row("Tier", ed.tier ?? o.tier)}${row("Appears", person && (ed.appears ?? (o.t ? o.t.map(cap).join(", ") : "Any time")))}${row("Destination", ed.dest ?? o.dest)}</dl>
    ${ed.note ? `<p>${esc(ed.note)}</p>` : ""}
    ${o.k === "trainer" ? `<p>${esc(ui("trainer.help", "Team details aren't recorded."))}</p>` : ""}${o.k === "job_board" ? `<p>${esc(ui("job.help", "Jobs are posted on this board."))}</p>` : ""}
    ${shopStore(o) ? `<div class="map-stock" id="map-stock"><p>Loading inventory…</p></div>` : ""}
    ${o.to ? `<button type="button" data-door="${M.objs.indexOf(o)}">Enter ${esc(nameOf(o))} →</button>` : ""}`;
    if (shopStore(o)) loadStock(o);
  }
  function patchRules(o, species) {
    const row = (spawnTable(o) || {})[species] || {};
    const rules = sideRules(o, row);
    return rules.length ? rules : [{ t: [], m: defaultMethods(o) }];
  }
  function defaultMethods(o) {
    return (spawnMethods[o.type] || []).slice(0, 1);
  }
  function methodChoices(o, extra) {
    const names = [...(spawnMethods[o.type] || [])];
    for (const name of extra || []) if (name && !names.includes(name) && (o.type === "Water" ? WATER_METHODS.has(name) : !WATER_METHODS.has(name))) names.push(name);
    return names;
  }
  function methodBoxes(o, checked) {
    const on = new Set(checked || []);
    const names = methodChoices(o, checked);
    return `<div class="map-zone-methods" data-methods>${names.map((name) => `<label><input type="checkbox" value="${esc(name)}"${on.has(name) ? " checked" : ""}> ${esc(name)}</label>`).join("")}</div>`;
  }
  function timeBoxes(checked) {
    const on = new Set(checked || []);
    return `<div class="map-zone-methods" data-times>${TIME_CYCLES.map((name) => `<label><input type="checkbox" value="${name}"${on.has(name) ? " checked" : ""}> ${esc(cap(name))}</label>`).join("")}</div>`;
  }
  function rulesFrom(prefix) {
    const box = $(prefix);
    if (!box) return [];
    return [...box.querySelectorAll("[data-rule]")].map((card) => ({
      t: [...card.querySelectorAll("[data-times] input:checked")].map((box) => box.value),
      m: [...card.querySelectorAll("[data-methods] input:checked")].map((box) => box.value),
    }));
  }
  function rulesHtml(prefix, o, rules) {
    const list = rules.length ? rules : [{ t: [], m: defaultMethods(o) }];
    return `<div class="map-zone-rules" id="${prefix}">${list.map((rule, i) => `<div class="map-zone-rule" data-rule="${i}">
      <span class="map-note-label">Time</span>
      ${timeBoxes(rule.t)}
      <span class="map-note-label">Method</span>
      ${methodBoxes(o, rule.m)}
      ${list.length > 1 ? `<button type="button" data-remove-rule="${i}">Remove</button>` : ""}
    </div>`).join("")}
      <button type="button" data-add-rule="${esc(prefix)}">Add nested method</button>
      <p class="map-zone-hint">Leave every time unchecked for any time. Add a nested method when the time changes the method, such as Night with Trees and Day with Tall Grass.</p>
    </div>`;
  }
  function paintRules(prefix, o, rules) {
    const box = $(prefix);
    if (!box || !o) return;
    const wrap = document.createElement("div");
    wrap.innerHTML = rulesHtml(prefix, o, rules);
    box.replaceWith(wrap.firstElementChild);
  }
  function routeKnownNames(o) {
    const place = spawnPlace(o);
    const names = new Set(Object.keys(DATA.spawns[place] || {}));
    const groups = new Set();
    for (const map of Object.values(DATA.maps)) {
      for (const z of map.zones || []) if (spawnPlace(z) === place && z.g) groups.add(z.g);
    }
    for (const group of groups) {
      for (const name of Object.keys((DATA.groups && DATA.groups[group]) || {})) names.add(name);
    }
    return [...names].sort((a, b) => a.localeCompare(b, undefined, { sensitivity: "base" }));
  }
  function addableNames(o, here) {
    const pool = addAllMons ? spawnNames : routeKnownNames(o);
    return pool.filter((name) => !here.has(name));
  }
  function fillAddSelect(o) {
    const select = $("map-zone-add"), button = $("map-zone-add-btn");
    if (!select || !o) return;
    const here = new Set(zoneMons(o, true).map((v) => v.src));
    const addable = addableNames(o, here);
    select.innerHTML = addable.length ? addable.map((name) => `<option value="${esc(name)}">${esc(name)}</option>`).join("") : `<option value="">None left to add</option>`;
    if (button) button.disabled = !addable.length;
  }
  function zoneEditor(o, mons) {
    if (!devMap || o.trace) return "";
    const here = new Set(mons.map((v) => v.src));
    const addable = addableNames(o, here);
    if (editMon && !here.has(editMon)) editMon = "";
    const list = mons.length ? mons.map((v) => {
      const open = editMon === v.src;
      return `<div class="map-zone-entry${open ? " open" : ""}">
        <button type="button" class="map-mon${monMethodLines(v).length > 1 ? " nested" : ""}" data-edit-mon="${esc(v.src)}"><span>${esc(v.n)}</span>${monMethodsHtml(v)}</button>
        ${open ? `<div class="map-zone-edit">
          ${rulesHtml("map-zone-rules", o, patchRules(o, v.src))}
          <div class="map-note-actions"><button type="button" id="map-zone-save">Save</button><button type="button" id="map-zone-delete">Delete</button></div>
          <p class="map-zone-status"></p>
        </div>` : ""}
      </div>`;
    }).join("") : `<p>${esc(ui("zone.none", "No Pokémon recorded in this area yet."))}</p>`;
    return `${list}<div class="map-zone-edit">
      <label class="map-note-label" for="map-zone-add">Add Pokémon</label>
      <select id="map-zone-add">${addable.length ? addable.map((name) => `<option value="${esc(name)}">${esc(name)}</option>`).join("") : `<option value="">None left to add</option>`}</select>
      <label class="map-zone-all"><input type="checkbox" id="map-zone-add-all"${addAllMons ? " checked" : ""}> Select from all</label>
      ${rulesHtml("map-zone-add-rules", o, [{ t: [], m: defaultMethods(o) }])}
      <div class="map-note-actions"><button type="button" id="map-zone-add-btn"${addable.length ? "" : " disabled"}>Add</button></div>
      <p id="map-zone-status"></p>
    </div>`;
  }
  async function loadDevMap() {
    devMap = false; spawnNames = []; spawnMethods = {};
    if (!window.GrabberApi) return;
    try {
      const data = await GrabberApi.call("map_spawn_editor", {});
      devMap = !!data.enabled;
      spawnNames = data.names || [];
      spawnMethods = data.methods || {};
    } catch (err) {
      devMap = false;
    }
    const traceBtn = $("map-trace");
    if (traceBtn) traceBtn.hidden = !devMap;
    if (!devMap && tracing) setTracing(false);
  }
  async function editZoneSpawn(action) {
    if (!devMap || !sel || sel.k !== "zone" || sel.trace || !window.GrabberApi) return;
    const setStatus = (text) => { for (const node of document.querySelectorAll("#map-zone-status, .map-zone-status")) node.textContent = text; };
    const species = action === "add" ? ($("map-zone-add") && $("map-zone-add").value) : editMon;
    const rules = action === "add" ? rulesFrom("map-zone-add-rules") : rulesFrom("map-zone-rules");
    if (!species) { setStatus("Choose a Pokémon."); return; }
    if (action !== "delete" && (!rules.length || rules.some((rule) => !rule.m.length))) { setStatus("Choose a method."); return; }
    try {
      const call = action === "delete" ? "delete_map_spawn" : action === "update" ? "update_map_spawn" : "add_map_spawn";
      const saved = await GrabberApi.call(call, { place: spawnPlace(sel), terrain: sel.type, species, group: sel.g, rules: rules.map((rule) => ({ methods: rule.m, times: rule.t })) });
      if (!DATA.groups) DATA.groups = {};
      DATA.groups[saved.group] = saved.spawns || {};
      if (action === "delete") editMon = "";
      if (action === "add") editMon = species;
      const message = action === "delete" ? species + " was removed from this patch." : action === "update" ? species + " was saved." : species + " was added to this patch.";
      refresh();
      side();
      setStatus(message);
    } catch (err) {
      setStatus(err.message || "That patch could not be updated.");
    }
  }
  function loadStock(o) {
    const store = shopStore(o), boxId = "map-stock";
    const paint = (html) => { const box = $(boxId); if (box && sel === o) box.innerHTML = html; };
    const data = (window.FL_SHOPS || {})[store];
    if (!data) { paint("<p>No inventory saved for this shop yet.</p>"); return; }
    const byPrice = (a, b) => ((a.cost == null || a.cost === "") ? Infinity : Number(a.cost)) - ((b.cost == null || b.cost === "") ? Infinity : Number(b.cost)) || String(a.item || a.offer || "").localeCompare(String(b.item || b.offer || ""));
    const items = (data.items || []).slice().sort(byPrice), services = (data.services || []).slice().sort(byPrice);
    if (!items.length && !services.length) { paint(`<h3>${esc(store)}</h3><p>No inventory saved for this shop yet.</p>`); return; }
    let h = `<h3>${esc(data.store || store)}</h3><div class="map-stock">`;
    for (const row of services) h += `<div class="map-stock-row"><span>${esc(row.offer)}</span><span>${esc(yen(row.cost))}</span></div>${row.note ? `<p class="map-stock-note">${esc(row.note)}</p>` : ""}`;
    for (const row of items) h += `<div class="map-stock-row"><span>${esc(row.item)}</span><span>${esc(yen(row.cost))}</span></div>`;
    paint(h + "</div>");
  }
  function pick(o, move) {
    if (o) setSeeingObjects(false);
    if (!o || o !== sel) { editMon = ""; addAllMons = false; }
    routePlace = "";
    sel = o;
    if (o) { on[o.k] = true; if (o.pin && !shownPin(o)) { $("map-lvl").value = "99"; } else if (o.k !== "zone" && o.k !== "note" && !o.pin && !shown(o)) { $("map-time").value = ""; $("map-lvl").value = "99"; } refresh(); }
    if (move) { s = Math.max(s, mid === "0" ? 6 : s); center(o.x, o.y); } else draw();
    side();
  }
  function zoneAnchor(z) {
    if (inside(z, z.x, z.y)) return [z.x, z.y];
    const pts = partsOf(z).flatMap((part) => part.poly || []);
    if (!pts.length) return [z.x, z.y];
    const ax = pts.reduce((sum, p) => sum + p[0], 0) / pts.length;
    const ay = pts.reduce((sum, p) => sum + p[1], 0) / pts.length;
    if (inside(z, ax, ay)) return [ax, ay];
    const hit = pts.find((p) => inside(z, p[0], p[1])) || pts[0];
    return [hit[0], hit[1]];
  }
  function insideRing(p, x, y) {
    let c = false;
    for (let i = 0, j = p.length - 1; i < p.length; j = i++) if ((p[i][1] > y) !== (p[j][1] > y) && x < (p[j][0] - p[i][0]) * (y - p[i][1]) / (p[j][1] - p[i][1]) + p[i][0]) c = !c;
    return c;
  }
  function inside(z, x, y) {
    if (x < z.b[0] || y < z.b[1] || x > z.b[2] || y > z.b[3]) return false;
    return partsOf(z).some((part) => insideRing(part.poly || [], x, y) && !(part.holes || []).some((hole) => insideRing(hole, x, y)));
  }
  function hit(x, y) {
    const mx = (x - ox) / s, my = (y - oy) / s; if (!inPlay(mx, my)) return null;
    let best = null, bd = rad() + 4;
    for (const o of M.objs) if (shown(o)) {
      if (nodeKind(o)) {
        const box = pinBox(o);
        if (x >= box.x - 2 && x <= box.x + box.w + 2 && y >= box.y - 2 && y <= box.y + box.h + 2) {
          const d = Math.hypot(X(o.x) - x, Y(o.y) - y);
          if (!best || d < bd) { bd = d; best = o; }
        }
      } else {
        const d = Math.hypot(X(o.x) - x, Y(o.y) - y); if (d < bd) { bd = d; best = o; }
      }
    }
    for (const o of notesHere()) if (shownNote(o)) { const d = Math.hypot(X(o.x) - x, Y(o.y) - y); if (d < bd) { bd = d; best = o; } }
    for (const o of pinsHere()) if (shownPin(o)) {
      const box = pinBox(o);
      if (x >= box.x - 2 && x <= box.x + box.w + 2 && y >= box.y - 2 && y <= box.y + box.h + 2) {
        const d = Math.hypot(X(o.x) - x, Y(o.y) - y);
        if (!best || !best.pin || d < bd) { bd = d; best = o; }
      }
    }
    return best || (on.zone && zonesHere().find((z) => inside(z, mx, my))) || null;
  }
  function labelBox(name, sx, sy, area) {
    const w = g.measureText(name).width, h = 13;
    if (area) return { l: sx - w / 2, t: sy - h / 2, r: sx + w / 2, b: sy + h / 2 };
    return { l: sx, t: sy - h, r: sx + w, b: sy + 2 };
  }
  function boxesOverlap(a, b, pad = 3) {
    return !(a.r + pad < b.l || b.r + pad < a.l || a.b + pad < b.t || b.b + pad < a.t);
  }
  function layoutMapLabels(clipped) {
    g.font = "600 13px Segoe UI";
    const items = [];
    for (const [n, [x, y]] of Object.entries(DATA.labels)) {
      if (clipped && !inPlay(x, y)) continue;
      const name = labelOf(n); if (!name) continue;
      const town = n === "New Bark Town" || n === "Power Relay Station";
      items.push({ n, name, x, y, sx: X(x), sy: Y(y), area: town || AREA_LABELS.has(n), movable: AREA_LABELS.has(n) });
    }
    const placed = [];
    const fixed = items.filter((item) => !item.movable);
    const movable = items.filter((item) => item.movable).sort((a, b) => b.name.length - a.name.length);
    for (const item of fixed) {
      item.box = labelBox(item.name, item.sx, item.sy, item.area);
      placed.push(item);
    }
    const shifts = [[0, 0], [0, 16], [0, -16], [0, 32], [0, -32], [22, 16], [-22, 16], [22, -16], [-22, -16], [0, 48], [0, -48], [36, 0], [-36, 0], [36, 24], [-36, 24], [36, -24], [-36, -24], [0, 64], [48, 16], [-48, 16], [0, 80], [0, -80], [56, 0], [-56, 0], [56, 32], [-56, 32], [56, -32], [-56, -32], [0, 96], [72, 24], [-72, 24]];
    for (const item of movable) {
      let chosen = null;
      for (const [dx, dy] of shifts) {
        const sx = item.sx + dx, sy = item.sy + dy;
        const box = labelBox(item.name, sx, sy, true);
        if (placed.some((other) => boxesOverlap(box, other.box))) continue;
        chosen = { sx, sy, box };
        break;
      }
      if (!chosen) chosen = { sx: item.sx, sy: item.sy, box: labelBox(item.name, item.sx, item.sy, true) };
      item.sx = chosen.sx; item.sy = chosen.sy; item.box = chosen.box;
      placed.push(item);
    }
    return placed;
  }
  function hitLabel(x, y) {
    if (mid !== "0" || s >= 5) return null;
    for (const item of labelLayout) {
      if (x >= item.box.l - 2 && x <= item.box.r + 2 && y >= item.box.t - 2 && y <= item.box.b + 2) return item.n;
    }
    let best = null, bd = 18;
    for (const [n, [lx, ly]] of Object.entries(DATA.labels)) {
      if (cut && !inPlay(lx, ly)) continue;
      const d = Math.hypot(X(lx) - x, Y(ly) - y); if (d < bd) { bd = d; best = n; }
    }
    return best;
  }
  function showRoute(p) {
    routePlace = p;
    sel = null;
    editMon = "";
    addAllMons = false;
    mon = "";
    side();
  }
  function jumpPlaces() {
    const names = new Set(Object.keys(DATA.labels));
    for (const z of DATA.maps["0"]?.zones || []) if (z.p) names.add(z.p);
    for (const z of traces) if (z.map === "0" && z.p) names.add(z.p);
    return [...names].sort();
  }
  function jumpPoint(p) {
    if (DATA.labels[p]) return DATA.labels[p];
    const zone = (DATA.maps["0"]?.zones || []).find((row) => row.p === p);
    if (zone && zone.x != null) return [zone.x, zone.y];
    const traced = traces.find((row) => row.p === p && row.map === "0");
    if (traced) return [traced.x, traced.y];
    return null;
  }
  function go(p) {
    const point = jumpPoint(p);
    if (point) { if (mid !== "0") openMap("0"); s = 5; center(point[0], point[1]); showRoute(p); return; }
    const traced = traces.find((z) => z.p === p);
    if (traced) { if (traced.map !== mid) openMap(traced.map); s = Math.max(s, 5); center(traced.x, traced.y); pick(traced, false); return; }
    const id = Object.keys(DATA.maps).find((i) => DATA.maps[i].zones.some((z) => z.p === p));
    if (id && id !== mid) openMap(id);
    showRoute(p);
  }
  function bind() {
    const at = (e) => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    cv.onpointerdown = (e) => { if (e.button) return; const [x, y] = at(e); drag = { p: [x, y], ox, oy, m: false }; cv.setPointerCapture(e.pointerId); };
    cv.onpointermove = (e) => {
      const [x, y] = at(e);
      if (drag) {
        const dx = x - drag.p[0], dy = y - drag.p[1];
        if (Math.hypot(dx, dy) > 4) drag.m = true;
        if (drag.m) { ox = drag.ox + dx; oy = drag.oy + dy; clampView(); cv.className = "drag"; $("map-tip").style.display = "none"; drawSoon(); }
        return;
      }
      const lab = hitLabel(x, y), o = hit(x, y), t = $("map-tip");
      cv.className = (o || lab) ? "hot" : "";
      t.style.display = (o || lab) ? "block" : "none";
      if (lab) { t.textContent = labelOf(lab); t.style.left = Math.min(x + 14, W - t.offsetWidth - 6) + "px"; t.style.top = (y + 14) + "px"; }
      else if (o) { t.textContent = nameOf(o) + (o.lvl ? ` · ${o.skill} ${o.lvl}` : ""); t.style.left = Math.min(x + 14, W - t.offsetWidth - 6) + "px"; t.style.top = (y + 14) + "px"; }
      else if (placing) { t.textContent = "Click to place a note"; t.style.display = "block"; t.style.left = Math.min(x + 14, W - t.offsetWidth - 6) + "px"; t.style.top = (y + 14) + "px"; cv.className = "place"; }
      else if (placingPin) { t.textContent = "Click to drop " + ((kindOf(pinKind) || {}).n || "a marker"); t.style.display = "block"; t.style.left = Math.min(x + 14, W - t.offsetWidth - 6) + "px"; t.style.top = (y + 14) + "px"; cv.className = "place"; }
      else if (tracing && tracePlace) { t.textContent = "Click to add a point"; t.style.display = "block"; t.style.left = Math.min(x + 14, W - t.offsetWidth - 6) + "px"; t.style.top = (y + 14) + "px"; cv.className = "place"; }
    };
    cv.onpointerup = (e) => {
      if (drag && !drag.m) {
        if (placing) placeNote(...at(e));
        else if (placingPin) placePin(...at(e));
        else if (tracing && tracePlace) addTracePoint(...at(e));
        else {
          const lab = hitLabel(...at(e));
          if (lab) go(lab);
          else pick(hit(...at(e)));
        }
      }
      drag = null; cv.className = placing || placingPin || (tracing && tracePlace) ? "place" : "";
    };
    cv.oncontextmenu = (e) => e.preventDefault();
    cv.onpointerleave = () => { $("map-tip").style.display = "none"; };
    cv.ondblclick = () => { if (!placing && !placingPin && !tracing && sel?.to) openMap(sel.to, sel.at); };
    cv.addEventListener("wheel", (e) => { e.preventDefault(); const n = Math.max(fitScale(), Math.min(48, s * (e.deltaY < 0 ? 1.2 : 1 / 1.2))); const [x, y] = at(e); ox = x - (x - ox) * n / s; oy = y - (y - oy) * n / s; s = n; clampView(); drawSoon(); }, { passive: false });
    $("map-zin").onclick = () => zoom(1.4);
    $("map-zout").onclick = () => zoom(1 / 1.4);
    $("map-fit").onclick = fit;
    $("map-layers").onclick = (e) => {
      const b = e.target.closest("button"); if (!b) return;
      on[b.dataset.l] = !on[b.dataset.l]; if (sel && (sel.pin ? !shownPin(sel) : sel.k === "note" ? !shownNote(sel) && sel.id : !on[sel.k])) { sel = null; side(); } refresh();
    };
    $("map-time").onchange = $("map-lvl").onchange = () => { if (sel && sel.pin && !shownPin(sel)) { sel = null; side(); } else if (sel && sel.k !== "zone" && sel.k !== "note" && !sel.pin && !shown(sel)) { sel = null; side(); } refresh(); if ((sel && sel.k === "zone") || (!sel && routePlace)) side(); };
    ($("map-add-note") || {}).onclick = () => { setSeeingObjects(false); setTracing(false); setPlacing(!placing); };
    ($("map-trace") || {}).onclick = () => {
      if (!devMap) return;
      setPlacing(false); setSeeingObjects(false);
      if (tracing) { setTracing(false); sel = null; side(); }
      else { sel = null; routePlace = ""; setTracing(true); side(); }
    };
    $("map-see-objects").onclick = () => { setPlacing(false); setTracing(false); sel = null; routePlace = ""; seenObject = ""; setSeeingObjects(!seeingObjects); side(); };
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && placing) setPlacing(false); if (e.key === "Escape" && seeingObjects) { seenObject = ""; setSeeingObjects(false); side(); } if (e.key === "Escape" && tracing) { setTracing(false); side(); } });
    $("map-back").onclick = () => { const h = hist.pop(); openMap(h.mid, null, false); ({ s, ox, oy } = h); clampView(); draw(); };
    $("map-side").onchange = (e) => {
      if (e.target && e.target.id === "map-zone-add-all") {
        addAllMons = !!e.target.checked;
        if (sel && sel.k === "zone") fillAddSelect(sel);
      }
    };
    $("map-side").onclick = (e) => {
      const editRow = e.target.closest("[data-edit-mon]");
      if (editRow) { editMon = editMon === editRow.dataset.editMon ? "" : editRow.dataset.editMon; side(); return; }
      const monRow = e.target.closest("[data-mon]");
      if (monRow) { mon = monRow.dataset.mon; sel = null; routePlace = ""; on.zone = true; if (mid !== "0") openMap("0"); refresh(); fit(); side(); return; }
      const b = e.target.closest("button"); if (!b) return;
      if (b.dataset.addRule) {
        const prefix = b.dataset.addRule, rules = rulesFrom(prefix);
        rules.push({ t: [], m: defaultMethods(sel) });
        paintRules(prefix, sel, rules);
        return;
      }
      if (b.dataset.removeRule != null) {
        const box = b.closest(".map-zone-rules"), prefix = box && box.id;
        const rules = rulesFrom(prefix);
        rules.splice(+b.dataset.removeRule, 1);
        paintRules(prefix, sel, rules.length ? rules : [{ t: [], m: defaultMethods(sel) }]);
        return;
      }
      if (b.id === "map-clear") { mon = ""; draw(); side(); }
      else if (b.id === "map-route-back") { routePlace = ""; side(); }
      else if (b.id === "map-note-save") saveNote();
      else if (b.id === "map-note-delete") deleteNote();
      else if (b.id === "map-pin-delete") deletePin();
      else if (b.id === "map-zone-delete") editZoneSpawn("delete");
      else if (b.id === "map-zone-save") editZoneSpawn("update");
      else if (b.id === "map-zone-add-btn") editZoneSpawn("add");
      else if (b.id === "map-objects-back") { seenObject = ""; side(); }
      else if (b.dataset.seeObject) { seenObject = b.dataset.seeObject; side(); }
      else if (b.dataset.trace) chooseTrace(b.dataset.trace);
      else if (b.id === "map-trace-finish") finishTrace();
      else if (b.id === "map-trace-undo") { tracePts.pop(); draw(); side(); }
      else if (b.id === "map-trace-cancel") { setTracing(false); side(); }
      else if (b.id === "map-trace-delete") deleteTrace();
      else if (b.dataset.door) { const o = M.objs[b.dataset.door]; openMap(o.to, o.at); }
      else if (b.dataset.go) go(b.dataset.go);
    };
    fillMaps();
    $("map-sel").onchange = (e) => openMap(e.target.value);
    const IDX = [...jumpPlaces().map((p) => ({ n: p, sub: "Place", f: () => go(p) }))];
    const seen = new Set();
    for (const [i, m] of Object.entries(DATA.maps)) {
      if (i !== "0") IDX.push({ n: m.name, sub: "Map", f: () => openMap(i) });
      for (const o of m.objs) if (!o.to && !o.lvl && !seen.has(i + o.n)) {
        seen.add(i + o.n);
        IDX.push({ n: o.n, sub: `${ONE[o.k]} · ${m.name}`, f: () => { if (i !== mid) openMap(i); if ((E.objs[i + ":" + m.objs.indexOf(o)] || {}).hide) return; pick(o, true); } });
      }
    }
    for (const n of new Set([...Object.values(DATA.spawns).flatMap(Object.keys), ...Object.values(DATA.groups || {}).flatMap(Object.keys)])) IDX.push({ n, sub: "Pokémon", f: () => { mon = n; sel = null; routePlace = ""; on.zone = true; if (mid !== "0") openMap("0"); refresh(); fit(); side(); } });
    $("map-q").oninput = (e) => {
      const q = e.target.value.trim().toLowerCase();
      const found = q ? IDX.filter((r) => r.n.toLowerCase().includes(q) || labelOf(r.n).toLowerCase().includes(q)) : [];
      const noteHits = q ? notes.filter((n) => DATA.maps[n.map] && n.note.toLowerCase().includes(q)).map((n) => ({ n: noteTitle(n.note), sub: `Note · ${mapName(n.map)}`, f: () => { if (n.map !== mid) openMap(n.map); pick(n, true); } })) : [];
      const pinHits = q ? pins.filter((n) => DATA.maps[n.map] && n.n.toLowerCase().includes(q)).map((n) => ({ n: n.n, sub: `${ONE[n.k] || "Marker"} · ${mapName(n.map)}`, f: () => { if (n.map !== mid) openMap(n.map); pick(n, true); } })) : [];
      const traceHits = q ? traces.filter((z) => DATA.maps[z.map] && z.p.toLowerCase().includes(q)).map((z) => ({ n: z.p, sub: `Place · ${mapName(z.map)}`, f: () => go(z.p) })) : [];
      res = q ? found.concat(noteHits, pinHits, traceHits).slice(0, 30) : [];
      $("map-results").innerHTML = q ? (res.map((r, i) => `<button type="button" data-i="${i}">${esc(r.sub === "Place" ? labelOf(r.n) : r.n)}<small>${esc(r.sub)}</small></button>`).join("") || "<button type=\"button\" disabled>No matches</button>") : "";
    };
    const choose = (i) => { if (!res[i]) return; res[i].f(); $("map-q").value = ""; $("map-results").innerHTML = ""; };
    $("map-results").onclick = (e) => { const b = e.target.closest("button"); if (b) choose(b.dataset.i); };
    $("map-q").onkeydown = (e) => { if (e.key === "Enter") choose(0); if (e.key === "Escape") { $("map-q").value = ""; $("map-results").innerHTML = ""; } };
    document.addEventListener("click", (e) => { if (!e.target.closest(".map-search") && $("map-results")) $("map-results").innerHTML = ""; });
    window.addEventListener("resize", () => { if (!root.classList.contains("active") || !started) return; size(); draw(); });
  }

  function open() {
    if (!DATA) { root.innerHTML = `<p class="muted">Map data is missing.</p>`; return; }
    shell();
    if (!started) {
      cv = $("map-canvas"); g = cv.getContext("2d");
      const azalea = DATA.maps["0"].objs.find((o) => o.n === "Azalea Pokémon Center");
      if (azalea) DATA.labels["Azalea Town"] = [azalea.x, azalea.y];
      applyZones();
      buildFogTex();
      bind();
      started = true;
      openMap("0");
      loadDevMap().then(() => { if ((sel && sel.k === "zone") || tracing) side(); });
      loadNotes();
      loadPins();
      loadTraces();
      return;
    }
    loadNotes();
    loadPins();
    loadTraces();
    requestAnimationFrame(() => { if (!root.classList.contains("active")) return; size(); draw(); });
  }

  function setPlacing(onPlace) {
    placing = !!onPlace;
    const btn = $("map-add-note");
    if (btn) { btn.classList.toggle("on", placing); btn.textContent = placing ? "Click the map" : "Add note"; }
    if (cv) cv.className = placing || placingPin ? "place" : "";
  }
  function setSeeingObjects(onSee) {
    seeingObjects = !!onSee;
    if (!seeingObjects) seenObject = "";
    const btn = $("map-see-objects");
    if (btn) btn.classList.toggle("on", seeingObjects);
  }
  function setPickingPin(onPick) {
    pickingPin = !!onPick;
  }
  function setPlacingPin(onPlace) {
    placingPin = !!onPlace && !!pinKind;
    if (cv) cv.className = placing || placingPin ? "place" : "";
  }
  function setTracing(onTrace) {
    tracing = !!onTrace && devMap;
    if (!tracing) { tracePlace = ""; tracePts = []; }
    const btn = $("map-trace");
    if (btn) { btn.classList.toggle("on", tracing); btn.textContent = tracing && tracePlace ? "Click the map" : "Trace area"; }
    if (cv) cv.className = placing || placingPin || (tracing && tracePlace) ? "place" : "";
  }
  function chooseTrace(place) {
    if (!devMap) return;
    if (!unzonedPlaces().includes(place) && place !== tracePlace) return;
    if (mid !== "0") openMap("0");
    tracePlace = place;
    tracePts = [];
    sel = null;
    setTracing(true);
    side();
    draw();
  }
  function addTracePoint(x, y) {
    const mx = (x - ox) / s, my = (y - oy) / s;
    if (!inPlay(mx, my) || !tracePlace) return;
    tracePts.push([Math.round(mx * 100) / 100, Math.round(my * 100) / 100]);
    draw();
    side();
  }
  async function finishTrace() {
    const status = $("map-trace-status");
    if (!tracePlace || tracePts.length < 3 || !window.GrabberApi) {
      if (status) status.textContent = "Click at least three points, then Finish.";
      return;
    }
    try {
      const saved = traceObj(await GrabberApi.call("save_map_trace", { map: mid, place: tracePlace, poly: tracePts }));
      traces = traces.filter((z) => z.id !== saved.id && z.p !== saved.p).concat(saved);
      setTracing(false);
      on.zone = true;
      sel = saved;
      refresh();
      side();
    } catch (err) {
      if (status) status.textContent = err.message || "The area could not be saved.";
    }
  }
  async function loadTraces() {
    if (!window.GrabberApi) return;
    try {
      const data = await GrabberApi.call("list_map_traces", {});
      traces = (data.traces || []).map(traceObj).filter((z) => z.poly.length > 2);
      if (sel?.trace && sel.id) sel = traces.find((z) => z.id === sel.id) || null;
    } catch (err) {
      traces = [];
    }
    if (started && M) { refresh(); if (!sel || sel.trace || tracing) side(); }
  }
  async function deleteTrace() {
    if (!sel || !sel.trace || !sel.id || !window.GrabberApi) return;
    const status = $("map-trace-status");
    try {
      await GrabberApi.call("delete_map_trace", { id: sel.id });
      traces = traces.filter((z) => z.id !== sel.id);
      sel = null;
      refresh();
      side();
    } catch (err) {
      if (status) status.textContent = err.message || "The area could not be deleted.";
    }
  }
  function choosePin(id) {
    if (!kindOf(id)) return;
    pinKind = id;
    sel = null;
    setPickingPin(true);
    setPlacingPin(true);
    side();
  }
  async function placePin(x, y) {
    const mx = (x - ox) / s, my = (y - oy) / s;
    if (!inPlay(mx, my) || !pinKind || !window.GrabberApi) return;
    const px = Math.floor(mx) + 0.5, py = Math.floor(my) + 0.5;
    try {
      const saved = pinObj(await GrabberApi.call("save_map_pin", { map: mid, x: px, y: py, kind: pinKind }));
      pins = pins.filter((n) => n.id !== saved.id).concat(saved);
      on[saved.k] = true;
      refresh();
      side();
    } catch (err) {
      const status = $("map-pin-status");
      if (status) status.textContent = err.message || "The marker could not be saved.";
    }
  }
  async function loadPins() {
    if (window.GrabberApi) {
      try {
        const data = await GrabberApi.call("list_map_pins", {});
        kinds = data.kinds || [];
        pins = (data.pins || []).map(pinObj);
        if (sel?.pin && sel.id) sel = pins.find((n) => n.id === sel.id) || null;
      } catch (err) {
        pins = [];
      }
    } else {
      kinds = window.FL_PIN_KINDS || [];
      pins = [];
    }
    if (started && M) { refresh(); if (!sel || sel.pin || seeingObjects) side(); }
  }
  async function deletePin() {
    if (!sel || !sel.pin || !sel.id || !window.GrabberApi) return;
    const status = $("map-pin-status");
    try {
      await GrabberApi.call("delete_map_pin", { id: sel.id });
      pins = pins.filter((n) => n.id !== sel.id);
      sel = null;
      refresh();
      side();
    } catch (err) {
      if (status) status.textContent = err.message || "The marker could not be deleted.";
    }
  }
  function placeNote(x, y) {
    const mx = (x - ox) / s, my = (y - oy) / s;
    if (!inPlay(mx, my)) return;
    setPlacing(false);
    sel = { k: "note", id: null, map: mid, x: Math.round(mx * 100) / 100, y: Math.round(my * 100) / 100, note: "", n: "Note" };
    on.note = true;
    refresh();
    side();
  }
  async function loadNotes() {
    if (!window.GrabberApi) return;
    try {
      const data = await GrabberApi.call("list_map_notes", {});
      notes = (data.notes || []).map(noteObj);
      if (sel?.k === "note" && sel.id) sel = notes.find((n) => n.id === sel.id) || null;
    } catch (err) {
      notes = [];
    }
    if (started && M) { refresh(); if (!sel || sel.k === "note") side(); }
  }
  async function saveNote() {
    if (!sel || sel.k !== "note" || !window.GrabberApi) return;
    const field = $("map-note"), status = $("map-note-status");
    const note = field ? field.value : sel.note;
    try {
      const saved = noteObj(await GrabberApi.call("save_map_note", { id: sel.id, map: sel.map, x: sel.x, y: sel.y, note }));
      notes = notes.filter((n) => n.id !== saved.id).concat(saved);
      sel = saved;
      refresh();
      side();
    } catch (err) {
      if (status) status.textContent = err.message || "The note could not be saved.";
    }
  }
  async function deleteNote() {
    if (!sel || sel.k !== "note") return;
    if (!sel.id) { sel = null; side(); draw(); return; }
    if (!window.GrabberApi) return;
    const status = $("map-note-status");
    try {
      await GrabberApi.call("delete_map_note", { id: sel.id });
      notes = notes.filter((n) => n.id !== sel.id);
      sel = null;
      refresh();
      side();
    } catch (err) {
      if (status) status.textContent = err.message || "The note could not be deleted.";
    }
  }

  window.FieldLedgerMap = { open };
})();
