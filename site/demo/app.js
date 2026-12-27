// Nur für die Design-Demos, erzeugt aus ../app.js
(async () => {
  const $ = id => document.getElementById(id), T3 = THREE;
  const calm = matchMedia('(prefers-reduced-motion:reduce)').matches, small = Math.min(innerWidth, innerHeight) < 600;
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v)), mix = (a, b, k) => a + (b - a) * k, smooth = (a, b, v) => { v = clamp((v - a) / (b - a), 0, 1); return v * v * (3 - 2 * v); };
  const fmt = (v, d = 0) => (Math.abs(v) < 0.5 / 10 ** d ? 0 : v).toLocaleString('de-DE', { minimumFractionDigits: d, maximumFractionDigits: d });
  const cmText = v => v < 0.5 ? '0' : fmt(v, v < 3 ? 1 : 0);
  const say = s => $('load').textContent = s;
  const ask = new URLSearchParams(location.search), only = ask.has('karte'), ground0 = /^[0-9a-f]{6}$/i.test(ask.get('grund') || '') ? '#' + ask.get('grund') : null; // ?karte&grund=ffffff: nur die Karte, zum Einbetten
  if (only) document.body.classList.add('only');
  const DEMO = document.body.dataset.demo; let split = 0.5, till = 1e9;
  try {
    const json = u => fetch(u, { cache: 'no-cache' }).then(r => { if (!r.ok) throw Error(u + ' (' + r.status + ')'); return r.json(); });
    const bitmap = b => createImageBitmap(b, { colorSpaceConversion: 'none', premultiplyAlpha: 'none' });
    async function blob(u, label) { // meldet geladene Bytes
      const r = await fetch(u); if (!r.ok) throw Error(u + ' (' + r.status + ')'); if (!label) return r.blob();
      const rd = r.body.getReader(), p = []; let n = 0; for (;;) { const { done, value } = await rd.read(); if (done) break; p.push(value); n += value.length; say(label + ' ' + fmt(n / 1e6, 1) + ' MB'); }
      return new Blob(p, { type: 'image/png' });
    }
    async function heights(b) { const m = await bitmap(b), w = m.width, h = m.height, c = document.createElement('canvas'); c.width = w; c.height = h; const x = c.getContext('2d', { willReadFrequently: true }); x.drawImage(m, 0, 0); m.close();
      const p = x.getImageData(0, 0, w, h).data, H = new Float32Array(w * h); for (let i = 0; i < H.length; i++) H[i] = (p[i * 4] * 256 + p[i * 4 + 1]) / 8 - 100; return { H, w, h }; }

    const [meta, st0, over, oro] = await Promise.all([json('../terrain/meta.json'), json('../data/status.json'), blob('../terrain/over.png', 'Gelände wird geladen:').then(heights), blob('../terrain/oro.png').then(heights)]);
    say('Karte wird aufgebaut …');
    const { west: W, east: E, south: S, north: N } = meta, KX = 111.32 * Math.cos((N + S) / 2 * Math.PI / 180), KY = 111.2, WX = (E - W) * KX, WZ = (N - S) * KY;
    const toXZ = (la, lo) => [((lo - W) / (E - W) - 0.5) * WX, ((N - la) / (N - S) - 0.5) * WZ];
    const toLL = (x, z) => [N - (z / WZ + 0.5) * (N - S), W + (x / WX + 0.5) * (E - W)];

    /* ---------- Umriss: Alpenrand statt Rechteck ---------- */
    const RIM = meta.rim;
    const rim = (() => {
      let P = []; for (let i = 0; i < RIM.length; i += 2) P.push(toXZ(RIM[i + 1], RIM[i]));
      for (let k = 0; k < 2; k++) P = P.flatMap((a, i) => { const b = P[(i + 1) % P.length]; return [[a[0] * .75 + b[0] * .25, a[1] * .75 + b[1] * .25], [a[0] * .25 + b[0] * .75, a[1] * .25 + b[1] * .75]]; }); // Ecken runden
      const hx = WX / 2 * 0.998, hz = WZ / 2 * 0.998; for (const [k, s, m] of [[0, 1, hx], [0, -1, hx], [1, 1, hz], [1, -1, hz]]) { const Q = []; P.forEach((a, i) => { const b = P[(i + 1) % P.length], u = a[k] * s, v = b[k] * s; if (u <= m) Q.push(a); if ((u <= m) !== (v <= m)) { const t = (m - u) / (v - u); Q.push([mix(a[0], b[0], t), mix(a[1], b[1], t)]); } }); P = Q; } // auf den Kartenausschnitt schneiden
      return P; })();
    const inside = (x, z) => { // Abstand zum Rand in km, innen positiv
      let d = 1e9, c = false; for (let i = 0, j = rim.length - 1; i < rim.length; j = i++) { const [ax, az] = rim[j], [bx, bz] = rim[i], ex = bx - ax, ez = bz - az, t = clamp(((x - ax) * ex + (z - az) * ez) / (ex * ex + ez * ez || 1), 0, 1), qx = x - ax - ex * t, qz = z - az - ez * t; d = Math.min(d, qx * qx + qz * qz); if ((bz > z) !== (az > z) && x < (ax - bx) * (z - bz) / (az - bz) + bx) c = !c; } return (c ? 1 : -1) * Math.sqrt(d); };

    /* ---------- Prognose: Bilder je Stunde ---------- */
    let dir = '../data/', st = st0, resorts = await json('../data/resorts.json'), TT = st.hours, t0 = Date.parse(st.start);
    const frames = new Map(), KEEP = small ? 8 : 16; let gen = 0;
    const texOf = m => { const x = new T3.Texture(m); Object.assign(x, { flipY: false, generateMipmaps: false, minFilter: T3.LinearFilter, magFilter: T3.LinearFilter, premultiplyAlpha: false, unpackAlignment: 1, needsUpdate: true }); return x; };
    const drop = f => { for (const k of ['s', 'w']) { f[k + 'T']?.dispose(); f[k]?.close?.(); f[k] = f[k + 'T'] = null; } };
    const packs = {}, packed = d => packs[d] ||= json(d + 'frames.json');            // kleine Karten: alle Bilder in einer Datei
    function frame(k) { // Bilder holen; komprimiert bleibt alles, entpackt nur das Nötige
      let f = frames.get(k); if (!f) { const d = dir; f = { b: st.pack ? packed(d).then(p => p[k].map(x => new Blob([Uint8Array.from(atob(x), c => c.charCodeAt(0))], { type: 'image/png' }))) : Promise.all(['s', 'w'].map(c => blob(d + c + String(k).padStart(2, '0') + '.png?v=' + encodeURIComponent(st.made)))) }; f.b.catch(() => frames.delete(k)); frames.set(k, f); }
      f.use = performance.now(); if (!f.s && !f.busy) { const g = gen; f.busy = f.b.then(b => Promise.all(b.map(bitmap))).then(([s, w]) => { f.busy = null; if (g !== gen) { s.close(); w.close(); return; } f.s = s; f.w = w; f.sT = texOf(s); f.wT = texOf(w); apply(); trim(); }).catch(() => { f.busy = null; }); }
      return f;
    }
    function trim() { const l = [...frames.values()].filter(f => f.s && f !== shown[0] && f !== shown[1]).sort((a, b) => a.use - b.use); while (l.length > KEEP) drop(l.shift()); }
    let shown = [null, null], t = 0;

    /* ---------- Straßen: Abstand zur nächsten Straße als Textur, damit sie auf dem Hang liegen und in jedem Abstand scharf sind ---------- */
    let lanes = [], places = [];                      // [Klasse, x0, z0, x1, z1] in km
    function roadTex(x0, z0, sx, sz, w, reach, all) { // R: Autobahn, A: Bundesstraße; 255 = auf der Straße, 0 = weiter weg als reach km
      const h = Math.max(1, Math.round(w * sz / sx)), a = new Uint8Array(w * h * 4), px = w / sx, pz = h / sz;
      for (const [c, ax, az, bx, bz] of lanes) {
        if (c > 1 && !all || Math.max(ax, bx) < x0 - reach || Math.min(ax, bx) > x0 + sx + reach || Math.max(az, bz) < z0 - reach || Math.min(az, bz) > z0 + sz + reach) continue;
        const i0 = clamp(Math.floor((Math.min(ax, bx) - reach - x0) * px), 0, w - 1), i1 = clamp(Math.ceil((Math.max(ax, bx) + reach - x0) * px), 0, w - 1), j0 = clamp(Math.floor((Math.min(az, bz) - reach - z0) * pz), 0, h - 1), j1 = clamp(Math.ceil((Math.max(az, bz) + reach - z0) * pz), 0, h - 1), ex = bx - ax, ez = bz - az, L = ex * ex + ez * ez || 1e-9, k = c > 1 ? 3 : 0;
        for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) { const X = x0 + (i + .5) / px - ax, Z = z0 + (j + .5) / pz - az, q = clamp((X * ex + Z * ez) / L, 0, 1), d = Math.hypot(X - q * ex, Z - q * ez), v = 255 * (1 - d / reach), o = (j * w + i) * 4 + k; if (v > a[o]) a[o] = v; }
      }
      const x = new T3.DataTexture(a, w, h, T3.RGBAFormat); x.minFilter = x.magFilter = T3.LinearFilter; x.needsUpdate = true; return x;
    }

    /* ---------- Szene ---------- */
    const R = new T3.WebGLRenderer({ canvas: $('map'), antialias: true, powerPreference: 'high-performance' }); let sharp = Math.min(devicePixelRatio, small ? 1.6 : 2); R.setPixelRatio(sharp);
    const scene = new T3.Scene(), cam = new T3.PerspectiveCamera(38, 1, 0.05, 3000);
    // Blick: Punkt am Boden (x,y,z), Abstand d, Drehung a, Neigung p. "goal" ist das Ziel, "view" folgt weich.
    const goal = { x: 0, y: 0, z: 0, d: 100, a: 0, p: 0.8 }, view = { ...goal }, DMIN = 5, DMAX = WX * 3, PMIN = 0.05, STAGE = $('stage');
    const NEAR = 2.1, FAR = 7;                      // Überhöhung nah und fern
    const pmax = d => mix(1.42, 1.15, smooth(60, 600, d));
    const homeView = () => { const as = (STAGE.clientWidth || 1) / (STAGE.clientHeight || 1), d = Math.max(WX * 1.08 / (2 * Math.tan(19 * Math.PI / 180) * as), WZ * 1.2) + WZ * 0.12; const [x, z] = toXZ(as < 1 ? 46.42 : 46.45, as < 1 ? 10.95 : 10.75); return { x, y: 0, z, d: as < 1 ? 400 : Math.max(400, 620 / as), a: 0, p: 0.74 }; };
    const aim = v => { const s = Math.sin(v.p) * v.d; cam.position.set(v.x + s * Math.sin(v.a), v.y + Math.cos(v.p) * v.d, v.z + s * Math.cos(v.a)); cam.lookAt(v.x, v.y, v.z); cam.updateMatrixWorld(); };
    const limit = v => { v.d = clamp(v.d, DMIN, DMAX); v.p = clamp(v.p, PMIN, pmax(v.d)); v.x = clamp(v.x, -WX / 2, WX / 2); v.z = clamp(v.z, -WZ / 2, WZ / 2); };
    const half = T3.DataUtils.toHalfFloat, ONE = half(1);
    const halfTex = (H, w, h, k, nw, nh) => { const a = new Uint16Array(nw * nh * 4); for (let j = 0; j < nh; j++) for (let i = 0; i < nw; i++) { const o = (j * nw + i) * 4; a[o] = half(H[Math.floor((j + 0.5) * h / nh) * w + Math.floor((i + 0.5) * w / nw)] * k); a[o + 3] = ONE; } const x = new T3.DataTexture(a, nw, nh, T3.RGBAFormat, T3.HalfFloatType); x.minFilter = x.magFilter = T3.LinearFilter; x.needsUpdate = true; return x; };
    const mask = new Uint8Array(meta.cols * meta.rows * 4), mT = new T3.DataTexture(mask, meta.cols, meta.rows, T3.RGBAFormat); mT.needsUpdate = true;
    const gv = g => new T3.Vector4((E - W) / g[2] / g[4], (N - S) / g[3] / g[5], ((W - g[0]) / g[2] + 0.5) / g[4], ((g[1] - N) / g[3] + 0.5) / g[5]);
    const blank = texOf(document.createElement('canvas'));
    function soft() { // geglättete Höhe (rund 6 km): Täler werden dunkler, Grate heller
      const w = 256, h = Math.round(256 * WZ / WX), a = new Float32Array(w * h), n = Math.max(1, Math.round(3 / (WX / w))); let b = a.map((_, o) => over.H[Math.floor(((o / w | 0) + 0.5) * over.h / h) * over.w + Math.floor((o % w + 0.5) * over.w / w)]);
      for (const [dx, dy] of [[1, 0], [0, 1], [1, 0], [0, 1]]) b = b.map((_, o) => { let s = 0; const x = o % w, y = o / w | 0; for (let k = -n; k <= n; k++) s += b[clamp(y + k * dy, 0, h - 1) * w + clamp(x + k * dx, 0, w - 1)]; return s / (2 * n + 1); });
      return halfTex(b, w, h, 0.001, w, h); }
    const EW = 512, EH = Math.round(EW * WZ / WX), eA = new Float32Array(EW * EH); for (let j = 0; j < EH; j++) for (let i = 0; i < EW; i++) eA[j * EW + i] = inside(((i + 0.5) / EW - 0.5) * WX, ((j + 0.5) / EH - 0.5) * WZ);
    const U = { uE: { value: halfTex(eA, EW, EH, 1, EW, EH) }, uZ: { value: halfTex(oro.H, oro.w, oro.h, 0.001, oro.w, oro.h) }, uH: { value: halfTex(over.H, over.w, over.h, 0.001, 512, Math.round(512 * WZ / WX)) }, uMask: { value: mT }, uG: { value: gv(st.g) }, uK: { value: gv(st.h) },
      uSa: { value: blank }, uSb: { value: blank }, uWa: { value: blank }, uWb: { value: blank }, uMix: { value: 0 }, uHl: { value: st.h[5] }, uCm: { value: st.cm }, uMm: { value: st.mm },
      uEx: { value: 2 }, uB: { value: soft() }, uD: { value: blank }, uHasD: { value: 0 }, uMode: { value: 2 }, uTime: { value: 0 }, uPx: { value: 1 }, uL: { value: 75 }, uC: { value: new T3.Vector2() }, uSun: { value: new T3.Vector3(0, 1, 0) }, uSunC: { value: new T3.Color() }, uAmb: { value: new T3.Color() }, uSky: { value: new T3.Color() } };
    const WX_ = `vec2(${WX.toFixed(4)},${WZ.toFixed(4)})`;
    const FIELD = `uniform sampler2D uSa,uSb,uWa,uWb,uZ;uniform vec4 uG,uK;uniform float uMix,uHl,uCm,uMm;
      vec3 wx(sampler2D s,vec2 u){vec2 q=u*uK.xy+uK.zw;q.y=clamp(q.y,.5/uHl,1.-.5/uHl)*.5;return texture2D(s,q).rgb;}
      vec2 weather(vec2 u){vec3 a=wx(uWa,u),b=wx(uWb,u);return vec2(mix(a.r*a.r,b.r*b.r,uMix)*uMm,mix(a.g,b.g,uMix)*5.1);}`; // mm/h und Schneefallgrenze in km
    const terrainMat = nT => new T3.ShaderMaterial({ uniforms: { ...U, uN: { value: nT }, uOver: { value: nT ? 0 : 1 }, uR: { value: blank }, uRk: { value: 0 } }, side: T3.DoubleSide,
      vertexShader: `attribute vec2 mapUv;attribute float sk;uniform float uEx;varying float vS;varying vec2 vU,vT;varying float vE,vD;varying vec2 vP;void main(){vS=sk;vU=mapUv;vT=uv;vE=position.y*1000.;vP=position.xz;vec4 p=modelViewMatrix*vec4(position.x,position.y*uEx,position.z,1.);vD=-p.z;gl_Position=projectionMatrix*p;}`,
      fragmentShader: `precision highp float;varying vec2 vU,vT,vP;varying float vE,vD,vS;uniform sampler2D uN,uMask,uB,uD,uE;uniform sampler2D uR;uniform float uHasD,uRk,uPx;uniform float uOver,uEx,uMode;uniform vec3 uSun,uSunC,uAmb,uSky;${FIELD}
      float hash(vec2 p){p=fract(p*vec2(.1031,.1030));p+=dot(p,p.yx+33.33);return fract((p.x+p.y)*p.x);}
      float noise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+vec2(1,1)),f.x),f.y);}
      vec3 ramp(float c){vec3 a=vec3(.80,.91,.98);a=mix(a,vec3(.45,.72,.93),smoothstep(1.,5.,c));a=mix(a,vec3(.16,.47,.80),smoothstep(5.,15.,c));a=mix(a,vec3(.16,.25,.62),smoothstep(15.,40.,c));return mix(a,vec3(.42,.13,.52),smoothstep(40.,90.,c));}
      float depth(){vec2 q=vU*uG.xy+uG.zw;vec3 a=texture2D(uSa,q).rgb,b=texture2D(uSb,q).rgb,s=mix(a*a,b*b,uMix)*uCm;
        float k=clamp((vE-texture2D(uZ,q).r*1000.)/500.,-2.,2.);return max(k<0.?mix(s.g,s.r,-k):mix(s.g,s.b,k),0.);}
      vec3 rampD(float c){vec3 a=vec3(.80,.91,.98);a=mix(a,vec3(.45,.72,.93),smoothstep(10.,40.,c));a=mix(a,vec3(.16,.47,.80),smoothstep(40.,80.,c));a=mix(a,vec3(.16,.25,.62),smoothstep(80.,150.,c));return mix(a,vec3(.42,.13,.52),smoothstep(150.,250.,c));}
      vec2 lying(){vec2 q=vU*uK.xy+uK.zw;q.y=clamp(q.y,.5/uHl,1.-.5/uHl)*.5;vec3 s=texture2D(uD,q).rgb;s=s*s*uCm;float k=clamp((vE-texture2D(uZ,vU*uG.xy+uG.zw).r*1000.)/500.,-2.,2.);
        return vec2(max(k<0.?mix(s.g,s.r,-k):mix(s.g,s.b,k),0.),texture2D(uD,q+vec2(0.,.5)).r)*uHasD;} // Schneehöhe und Vertrauen
      void main(){if(vS<.9&&texture2D(uE,vU).r<0.)discard;if(uOver>.5&&vS<.002&&texture2D(uMask,vU).r>.5)discard;
        if(vS>.9&&uOver>.5){gl_FragColor=vec4(pow(mix(vec3(.20,.17,.15),vec3(.33,.29,.26),smoothstep(0.,2500.,vE))*(uAmb+uSunC*.35),vec3(.4545)),1.);return;}
        vec3 n=texture2D(uN,vT).xyz*2.-1.;n.y=texture2D(uN,vT).y;n=normalize(n);float st=1.-n.y,cm=depth();
        float far=smoothstep(60.,320.,vD),nz=mix(noise(vP*5.6),.5,far),e=vE+(nz-.5)*220.;
        vec3 sea=vec3(.30,.46,.58),meadow=vec3(.50,.50,.35),wood=vec3(.17,.25,.20),alp=vec3(.47,.43,.33),rock=vec3(.46,.45,.46);
        vec3 c=mix(meadow,wood,smoothstep(.015,.05,st*(1.+2.*far))*(.75+.25*nz));c=mix(c,alp,smoothstep(1650.,1950.,e));c=mix(c,rock,max(smoothstep(2250.,2600.,e),smoothstep(.24,.36,st)*.8));
        c=mix(sea,c,smoothstep(.2,2.,vE));c=pow(c,vec3(1.75));
        float hold=(1.-.75*smoothstep(.30,.48,st))*smoothstep(.2,2.,vE),tree=1.-.45*smoothstep(.015,.05,st)*(1.-smoothstep(1650.,1950.,e));
        vec2 ly=lying();vec3 gray=vec3(dot(c,vec3(.33)))*1.1+.07;
        if(uMode<.5)c=mix(c,vec3(.86,.90,.96),(1.-exp(-max(cm+ly.x*.35-.3*nz,0.)/4.))*hold*tree);
        else if(uMode>1.5){float t=ly.x+cm;c=mix(gray,pow(rampD(t),vec3(1.7)),smoothstep(3.,10.,t)*smoothstep(.2,2.,vE)*smoothstep(.35,.6,ly.y));
          float g=exp2(floor(log2(max(vD/uPx*9.,.02)))),q=abs(fract((vP.x+vP.y)/g*.5)-.5)*2.;c=mix(c,vec3(.62),.55*smoothstep(.62,.78,q)*(1.-smoothstep(.25,.45,ly.y))*uHasD);}
        else c=mix(vec3(dot(c,vec3(.33)))*1.1+.07,pow(ramp(cm),vec3(1.7)),smoothstep(.3,1.,cm)*smoothstep(.2,2.,vE));
        float glow=0.;if(uRk>0.){vec4 r=texture2D(uR,vT);float m=vD/uPx;
          vec2 d=(1.-vec2(r.r,r.a))*uRk,hw=vec2(max(.050,1.7*m),max(.034,1.15*m)),aa=max(vec2(fwidth(d.x),fwidth(d.y))*.8,vec2(.004));
          vec2 lim=step(d,vec2(uRk*.93)),in_=(1.-smoothstep(hw-aa,hw+aa,d))*lim,cw=max(hw*1.6,hw+m*1.3),ca=(1.-smoothstep(cw-aa,cw+aa,d))*lim;
          vec2 a=vec2(mix(.95,.6,smoothstep(150.,700.,vD)),.9*(1.-smoothstep(70.,190.,vD)));
          c=mix(c,vec3(.035,.045,.06),ca.y*a.y*.75);c=mix(c,vec3(.86,.70,.40),in_.y*a.y);
          c=mix(c,vec3(.035,.045,.06),ca.x*a.x*.8);c=mix(c,vec3(1.,.66,.18),in_.x*a.x);glow=in_.x*a.x*.16+in_.y*a.y*.08;}
        vec3 en=normalize(vec3(n.x*uEx,n.y,n.z*uEx));float l=max(dot(en,uSun),0.);float lift=vE*.001-texture2D(uB,vU).r,ao=clamp(.90+lift*.42,.56,1.16);vec3 col=c*ao*(uAmb*(.40+.60*en.y)+uSunC*l*l*1.28);
        col+=vec3(1.,.72,.34)*glow;
        vec2 f=weather(vU);float w=fwidth(vE)*.75+2.,on=smoothstep(.06,.2,f.r)*(1.-smoothstep(120.,260.,vD));
        col=mix(col,vec3(.93,.20,.16),on*.8*(1.-smoothstep(w*.6,w*1.4,abs(vE-f.g*1000.))));
        col=mix(col,uSky,smoothstep(1.6,6.,vD/${WX.toFixed(1)})*.6);gl_FragColor=vec4(pow(col,vec3(.4545)),1.);}` });
    // Normalen als Textur; b: Bildrand, der nur für nahtlose Kanten da ist
    function normals({ H, w, h }, cx, cz, b) {
      const nw = w - 2 * b, nh = h - 2 * b, a = new Uint8Array(nw * nh * 4);
      for (let y = 0; y < nh; y++) for (let x = 0; x < nw; x++) { const X = x + b, Y = y + b, x0 = Math.max(X - 1, 0), x1 = Math.min(X + 1, w - 1), y0 = Math.max(Y - 1, 0), y1 = Math.min(Y + 1, h - 1), dx = (H[Y * w + x1] - H[Y * w + x0]) / ((x1 - x0) * cx), dz = (H[y1 * w + X] - H[y0 * w + X]) / ((y1 - y0) * cz), l = Math.hypot(dx, 1, dz), o = (y * nw + x) * 4;
        a[o] = 127.5 - 127.5 * dx / l; a[o + 1] = 255 / l; a[o + 2] = 127.5 - 127.5 * dz / l; a[o + 3] = 255; }
      const x = new T3.DataTexture(a, nw, nh, T3.RGBAFormat); Object.assign(x, { magFilter: T3.LinearFilter, minFilter: T3.LinearMipmapLinearFilter, generateMipmaps: true, anisotropy: 4, needsUpdate: true }); return x;
    }
    // Netz mit Schürze; x0,z0,sx,sz in km
    function mesh(src, b, gx, gz, x0, z0, sx, sz, skirt, over_) {
      const { H, w, h } = src, nw = w - 2 * b, nh = h - 2 * b, G = new Float32Array(gx * gz), rim = 2 * (gx + gz) - 4, nv = gx * gz + rim, P = new Float32Array(nv * 3), Q = new Float32Array(nv * 2), M = new Float32Array(nv * 2), I = [];
      const at = (u, v) => { const x = clamp(u * nw - 0.5 + b, 0, w - 1.001), y = clamp(v * nh - 0.5 + b, 0, h - 1.001), i = x | 0, j = y | 0, p = x - i, q = y - j, o = j * w + i; return (H[o] * (1 - p) + H[o + 1] * p) * (1 - q) + (H[o + w] * (1 - p) + H[o + w + 1] * p) * q; };
      const put = (o, u, v, y) => { const X = x0 + u * sx, Z = z0 + v * sz; P.set([X, y, Z], o * 3); Q.set([u, v], o * 2); M.set([X / WX + 0.5, Z / WZ + 0.5], o * 2); };
      for (let j = 0, o = 0; j < gz; j++) for (let i = 0; i < gx; i++, o++) { const u = i / (gx - 1), v = j / (gz - 1); G[o] = at(u, v) / 1000; put(o, u, v, G[o]); }
      const far = over_ ? Uint8Array.from({ length: gx * gz }, (_, o) => eA[Math.min(EH - 1, Math.floor(M[o * 2 + 1] * EH)) * EW + Math.min(EW - 1, Math.floor(M[o * 2] * EW))] < -4) : null;
      for (let j = 0; j < gz - 1; j++) for (let i = 0; i < gx - 1; i++) { const a = j * gx + i; if (far && far[a] && far[a + 1] && far[a + gx] && far[a + gx + 1]) continue; I.push(a, a + gx, a + 1, a + 1, a + gx, a + gx + 1); }
      const ring = []; for (let i = 0; i < gx; i++) ring.push(i); for (let j = 1; j < gz; j++) ring.push(j * gx + gx - 1); for (let i = gx - 2; i >= 0; i--) ring.push((gz - 1) * gx + i); for (let j = gz - 2; j > 0; j--) ring.push(j * gx);
      ring.forEach((a, k) => put(gx * gz + k, Q[a * 2], Q[a * 2 + 1], skirt < 0 ? -0.5 : G[a] - skirt));
      if (!over_) ring.forEach((a, k) => { const n = (k + 1) % ring.length, c = gx * gz + k, d = gx * gz + n; I.push(a, ring[n], c, c, ring[n], d); });
      const g = new T3.BufferGeometry(); g.setAttribute('position', new T3.BufferAttribute(P, 3)); g.setAttribute('uv', new T3.BufferAttribute(Q, 2)); g.setAttribute('mapUv', new T3.BufferAttribute(M, 2)); g.setAttribute('sk', new T3.BufferAttribute(new Float32Array(nv).fill(1, gx * gz), 1)); g.setIndex(new T3.BufferAttribute(new Uint32Array(I), 1));
      const m = new T3.Mesh(g, terrainMat(normals(src, sx * 1000 / nw, sz * 1000 / nh, b))); m.material.uniforms.uOver.value = over_ ? 1 : 0;
      g.boundingSphere = new T3.Sphere(new T3.Vector3(x0 + sx / 2, 4, z0 + sz / 2), Math.hypot(sx, sz) / 2 + 20);
      return { m, G, gx, gz, x0, z0, sx, sz };
    }
    const gridH = (g, x, z) => { const X = clamp((x - g.x0) / g.sx * (g.gx - 1), 0, g.gx - 1.001), Z = clamp((z - g.z0) / g.sz * (g.gz - 1), 0, g.gz - 1.001), i = X | 0, j = Z | 0, a = X - i, b = Z - j, o = j * g.gx + i, G = g.G; return a + b < 1 ? G[o] + a * (G[o + 1] - G[o]) + b * (G[o + g.gx] - G[o]) : G[o + g.gx + 1] + (1 - a) * (G[o + g.gx] - G[o + g.gx + 1]) + (1 - b) * (G[o + 1] - G[o + g.gx + 1]); };
    const OX = small ? 420 : 760, base = mesh(over, 0, OX, Math.round(OX * WZ / WX), -WX / 2, -WZ / 2, WX, WZ, 0, true); scene.add(base.m);
    { // Sockelwand entlang des Umrisses
      const V = [], pts = rim.flatMap((a, i) => { const b = rim[(i + 1) % rim.length], n = Math.max(1, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / (WX / 900))); return Array.from({ length: n }, (_, k) => [mix(a[0], b[0], k / n), mix(a[1], b[1], k / n)]); }), at = (x, z) => over.H[clamp(Math.floor((z / WZ + 0.5) * over.h), 0, over.h - 1) * over.w + clamp(Math.floor((x / WX + 0.5) * over.w), 0, over.w - 1)] / 1000, I = [], n = pts.length;
      pts.forEach(([x, z], i) => { V.push(x, Math.min(at(x, z), gridH(base, x, z)), z, x, -0.7, z); const a = i * 2, b = (i + 1) % n * 2; I.push(a, a + 1, b, b, a + 1, b + 1); });
      const g = new T3.BufferGeometry(); g.setAttribute('position', new T3.Float32BufferAttribute(V, 3)); g.setAttribute('uv', new T3.Float32BufferAttribute(new Float32Array(n * 4), 2)); g.setAttribute('mapUv', new T3.Float32BufferAttribute(new Float32Array(n * 4), 2)); g.setAttribute('sk', new T3.Float32BufferAttribute(new Float32Array(n * 2).fill(1), 1)); g.setIndex(I);
      const m = new T3.Mesh(g, base.m.material); m.frustumCulled = false; scene.add(m); }

    /* ---------- Detailkacheln ---------- */
    const TX = WX / meta.cols, TZ = WZ / meta.rows, tiles = new Map(meta.tiles.filter(([r, c]) => inside(-WX / 2 + (c + .5) * TX, -WZ / 2 + (r + .5) * TZ) > -Math.hypot(TX, TZ) / 2).map(([r, c]) => [r * meta.cols + c, { r, c, id: r * meta.cols + c, x: -WX / 2 + c * TX, z: -WZ / 2 + r * TZ }])), MAXT = small ? 7 : 16;
    let loading = 0;
    const paint_ = (g, w, reach, all) => { const u = g.m.material.uniforms; if (!lanes.length || u.uRk.value) return; u.uR.value = roadTex(g.x0, g.z0, g.sx, g.sz, w, reach, all); u.uRk.value = reach; };
    const pave = q => paint_(q.g, 512, 0.4, true);
    async function loadTile(q) {
      if (q.g || q.p) return q.p; loading++;
      q.p = blob(`../terrain/t_${q.r}_${q.c}.png`).then(heights).then(h => { const d = small ? 4 : 3; q.g = mesh(h, 1, Math.round(meta.tw / d) + 1, Math.round(meta.th / d) + 1, q.x, q.z, TX, TZ, 1.2, false); scene.add(q.g.m); pave(q); mask[q.id * 4] = 255; mT.needsUpdate = true; }).catch(e => { q.bad = (q.bad || 0) + 1; console.warn(e); }).finally(() => { q.p = null; loading--; });
      return q.p;
    }
    function freeTile(q) { scene.remove(q.g.m); q.g.m.geometry.dispose(); q.g.m.material.uniforms.uN.value.dispose(); if (q.g.m.material.uniforms.uRk.value) q.g.m.material.uniforms.uR.value.dispose(); q.g.m.material.dispose(); q.g = null; mask[q.id * 4] = 0; mT.needsUpdate = true; }
    function lod() {
      const reach = small ? 75 : 120, p = cam.position, l = [];
      for (const q of tiles.values()) { const dx = Math.max(q.x - p.x, 0, p.x - q.x - TX), dz = Math.max(q.z - p.z, 0, p.z - q.z - TZ); q.d = Math.hypot(dx, dz, p.y); if (q.d < reach) { const cx = q.x + TX / 2 - view.x, cz = q.z + TZ / 2 - view.z; q.s = q.d + Math.hypot(cx, cz); l.push(q); } }
      l.sort((a, b) => a.s - b.s); const want = new Set(l.slice(0, MAXT));
      for (const q of tiles.values()) if (q.g && !want.has(q) && (q.d > reach * 1.2 || l.length > MAXT)) freeTile(q);
      for (const q of want) if (!q.g && !q.p && loading < (small ? 2 : 1 + (sharp >= 1.5)) && (q.bad || 0) < 3) loadTile(q);
    }
    const tileAt = (x, z) => tiles.get(clamp(Math.floor((z + WZ / 2) / TZ), 0, meta.rows - 1) * meta.cols + clamp(Math.floor((x + WX / 2) / TX), 0, meta.cols - 1));
    const groundKm = (x, z) => { const q = tileAt(x, z); return gridH(q?.g || base, x, z); }, ground = (x, z) => groundKm(x, z) * U.uEx.value;

    let flakes, flakeMesh;
    /* ---------- Niederschlag rund um den Blickpunkt ---------- */
    { const n = small ? 9000 : 22000, p = new Float32Array(n * 3), r = new Float32Array(n); for (let i = 0; i < n; i++) { p.set([Math.random(), Math.random(), Math.random()], i * 3); r[i] = Math.random(); }
      const g = new T3.BufferGeometry(); g.setAttribute('position', new T3.BufferAttribute(p, 3)); g.setAttribute('r', new T3.BufferAttribute(r, 1));
      const m = new T3.Points(g, new T3.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: U,
        vertexShader: `attribute float r;uniform sampler2D uH,uE;uniform float uTime,uPx,uL,uEx;uniform vec2 uC;varying float vR,vA;${FIELD}
        void main(){vec2 w2=uC+(fract(position.xy-uC/uL)-.5)*uL,u=w2/${WX_}+.5;vec2 f=weather(u);float gr=texture2D(uH,u).r,wet=step(gr,f.g);
          float k=fract(position.z+uTime*mix(.10,.32,wet)*(.8+.4*r)),y=mix(max(5.2,gr+1.),gr,k);vR=step(y,f.g);
          float in_=step(0.,u.x)*step(u.x,1.)*step(0.,u.y)*step(u.y,1.),on=in_*step(0.,texture2D(uE,u).r)*step(.03,f.r)*step(r,1.-exp(-f.r*mix(.8,1.8,smoothstep(75.,300.,uL)))),z=uL/75.;
          vec3 w=vec3(w2.x,y*uEx,w2.y);w.xz+=(1.-vR)*.35*z*vec2(sin(uTime*.9+r*40.),cos(uTime*.7+r*60.));
          vec4 p=modelViewMatrix*vec4(w,1.);vA=on*smoothstep(0.,.12,k)*smoothstep(1.,.96,k);float away=smoothstep(60.,500.,-p.z);
          gl_PointSize=vA<.01?0.:clamp(uPx*z*mix(.32+.24*r,.8,vR)*(1.+.9*away)/-p.z,mix(3.,6.,vR),mix(12.,34.,vR));gl_Position=projectionMatrix*p;}`,
        fragmentShader: `varying float vR,vA;void main(){if(vA<.01)discard;vec2 d=gl_PointCoord-.5;float s=smoothstep(.5,.15,length(d)),q=smoothstep(.09,.02,abs(d.x+d.y*.06))*smoothstep(.5,.3,abs(d.y));float core=smoothstep(.34,.2,length(d));gl_FragColor=vec4(mix(mix(vec3(.30,.42,.56),vec3(1.),core),vec3(.20,.50,.92),vR),vA*mix(max(core,s*.45),q*.95,vR));}` }));
      m.frustumCulled = false; m.renderOrder = 3; scene.add(m); flakes = [g, n]; flakeMesh = m; }

    /* ---------- Wolken: zeigen von weitem, wo es schneit oder regnet ---------- */
    const clouds = (() => {
      const p = [], q = []; for (let k = 0; p.length < (small ? 420 : 900) * 3 && k < 20000; k++) { const x = (Math.random() - 0.5) * WX, z = (Math.random() - 0.5) * WZ; if (inside(x, z) > 2) { p.push(x, 0, z); q.push(Math.random()); } }
      const g = new T3.BufferGeometry(); g.setAttribute('position', new T3.Float32BufferAttribute(p, 3)); g.setAttribute('r', new T3.Float32BufferAttribute(q, 1));
      const m = new T3.Points(g, new T3.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { ...U, uShow: { value: 0 } },
        vertexShader: `attribute float r;uniform sampler2D uH;uniform float uPx,uEx,uTime,uShow;varying float vA,vR,vW;${FIELD}
        void main(){vec2 u=position.xz/${WX_}+.5;vec2 f=weather(u);float gr=texture2D(uH,u).r;vW=smoothstep(-.15,.15,f.g-gr);vR=r;vA=uShow*smoothstep(.1,1.6,f.r)*(.5+.5*r);
          vec4 p=modelViewMatrix*vec4(position.x+3.*sin(uTime*.05+r*50.),(4.9+1.2*r)*uEx,position.z,1.);gl_PointSize=vA<.01?0.:min(uPx*(26.+22.*r)/-p.z,220.);gl_Position=projectionMatrix*p;}`,
        fragmentShader: `varying float vA,vR,vW;uniform vec3 uAmb,uSunC;void main(){if(vA<.01)discard;vec2 d=(gl_PointCoord-.5)*2.;float l=dot(d,d);if(l>1.)discard;float a=pow(1.-l,2.);float n=.8+.2*sin(d.x*5.+vR*40.)*sin(d.y*6.+vR*70.);
          vec3 c=mix(vec3(1.),vec3(.62,.72,.84),vW)*(.86+.14*(-d.y));gl_FragColor=vec4(c*(.45+.55*clamp(uSunC.g+.25,0.,1.)),a*n*vA*.42);}` }));
      m.frustumCulled = false; m.renderOrder = 4; scene.add(m); return m; })();

    /* ---------- Skifahrer: Deko, ab und zu auf den Hängen im Bild ---------- */
    const lamp = new T3.HemisphereLight(0xffffff, 0x8899aa, 1.1), key = new T3.DirectionalLight(0xffffff, 0.8); key.position.set(-3, 5, 4); scene.add(lamp, key);
    function figure(jacket, helmet) {
      const all = new T3.Group(), body = new T3.Group(); all.add(body); const mat = c => new T3.MeshStandardMaterial({ color: c, roughness: 0.6 }), red = mat(jacket), dark = mat(0x1d2733), skin = mat(0xe9b48f), yel = mat(helmet);
      const add = (g, m, x, y, z, rx = 0, rz = 0) => { const o = new T3.Mesh(g, m); o.position.set(x, y, z); o.rotation.set(rx, 0, rz); body.add(o); };
      for (const s of [-1, 1]) {
        add(new T3.BoxGeometry(0.11, 0.035, 1.75), yel, s * 0.16, 0.02, 0.1); add(new T3.BoxGeometry(0.11, 0.035, 0.22), yel, s * 0.16, 0.07, 1.05, -0.5);
        add(new T3.CylinderGeometry(0.085, 0.075, 0.5, 8), dark, s * 0.15, 0.28, 0.08, 0.45); add(new T3.CylinderGeometry(0.1, 0.09, 0.46, 8), dark, s * 0.14, 0.64, 0.02, -0.65);
        add(new T3.CylinderGeometry(0.06, 0.055, 0.5, 8), red, s * 0.33, 1.02, 0.28, -0.9, s * 0.25); add(new T3.SphereGeometry(0.07, 8, 8), dark, s * 0.38, 0.9, 0.5);
        add(new T3.CylinderGeometry(0.014, 0.014, 1.15, 6), dark, s * 0.42, 0.62, 0.12, 0.85);
      }
      add(new T3.CylinderGeometry(0.21, 0.17, 0.6, 12), red, 0, 1.05, 0.02, 0.55); add(new T3.SphereGeometry(0.13, 14, 12), skin, 0, 1.47, 0.25);
      add(new T3.SphereGeometry(0.155, 14, 12, 0, 6.3, 0, 1.75), yel, 0, 1.5, 0.23); add(new T3.BoxGeometry(0.2, 0.07, 0.06), dark, 0, 1.48, 0.37);
      all.visible = false; scene.add(all); return { all, body };
    }
    let depthMap = null;
    async function layer() { const g = gen; U.uHasD.value = 0; depthMap = null; if (!st.depth) return; try { const m = await bitmap(await blob(dir + 'depth.png?v=' + encodeURIComponent(st.made))); if (g !== gen) return; if (U.uD.value !== blank) U.uD.value.dispose(); depthMap = m; U.uD.value = texOf(m); U.uHasD.value = 1; } catch (e) { console.warn(e); } }
    async function streets() { // darf fehlen: dann bleibt die Karte ohne Straßen
      const j = await json('../terrain/roads.json').catch(() => null); if (!j) return;
      lanes = j.lines.flatMap(([c, la, lo, ...d]) => { let [x, z] = toXZ(la / 1e4, lo / 1e4); const r = []; for (let i = 0; i < d.length; i += 2) { la += d[i]; lo += d[i + 1]; const [X, Z] = toXZ(la / 1e4, lo / 1e4); r.push([c, x, z, X, Z]); x = X; z = Z; } return r; });
      paint_(base, small ? 1024 : 2048, WX / (small ? 1024 : 2048) * 4, false); for (const q of tiles.values()) if (q.g) pave(q);
      places = j.towns.map(([n, la, lo, pop]) => { const [x, z] = toXZ(la, lo); return { x, z, pop, n }; });
      $('towns').replaceChildren(...places.map(o => { const e = document.createElement('span'); e.textContent = o.n; if (o.pop >= 40000) e.className = 'big'; return o.e = e; })); if (DEMO === 'j') lamps();
    }
    let curves, tops, order;
    const wire = () => { const v = ([la, lo]) => { const [x, z] = toXZ(la, lo); return new T3.Vector3(x, 0, z); }; curves = resorts.map(r => r.path ? new T3.CatmullRomCurve3(r.path.map(v)) : null); tops = resorts.map(r => v(r.t)); }; wire();
    let sel = 0, flight = null, pick = null, playing = false;
    const TN = 160, crew = [[0xe3271f, 0xffc928], [0x1f7fd6, 0xffffff], [0xff7a1a, 0x222b36]].slice(0, small ? 2 : 3).map(([j, h], n) => {
      const g = new T3.BufferGeometry(), P = new Float32Array(TN * 6), q = []; for (let i = 0; i < TN - 1; i++) { const a = i * 2; q.push(a, a + 1, a + 2, a + 2, a + 1, a + 3); } g.setAttribute('position', new T3.BufferAttribute(P, 3)); g.setIndex(q); g.setDrawRange(0, 0);
      const t = new T3.Mesh(g, new T3.MeshBasicMaterial({ color: 0x35566f, transparent: true, opacity: 0, side: T3.DoubleSide, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -6, polygonOffsetUnits: -6 })); t.frustumCulled = false; t.renderOrder = 1; scene.add(t);
      return { ...figure(j, h), t, P, on: false, wait: 1.5 + n * 5 }; });
    const dirS = new T3.Vector3(), upS = new T3.Vector3(0, 1, 0);
    function skiers(dt) {
      const d = view.d, near = d < 95;
      for (const k of crew) {
        if (!k.on) {
          k.wait -= dt; k.t.material.opacity = Math.max(0, k.t.material.opacity - dt * 0.25); if (k.wait > 0 || !near || calm) continue;
          const l = tops.map((p, i) => i).filter(i => curves[i] && Math.hypot(tops[i].x - view.x, tops[i].z - view.z) < d * 0.6 && !crew.some(o => o.on && o.i === i)); if (!l.length) { k.wait = 2; continue; }
          k.i = l[Math.random() * l.length | 0]; k.c = curves[k.i]; k.L = k.c.getLength() * (0.75 + Math.random() * 0.25); k.F = k.c.getLength(); k.s = 0; k.n = 0; k.on = true; k.size = clamp(d * 0.014, 0.1, 0.85); k.t.geometry.setDrawRange(0, 0); k.t.material.opacity = 0.55;
        }
        k.s += k.size * 1.2 * Math.min(1, 0.35 + (k.L - k.s) / k.size * 0.4) * dt; const z = k.size, at = s => { const u = clamp(s / k.F, 0, 1), p = k.c.getPointAt(u), q = k.c.getTangentAt(u), o = Math.sin(s / z) * z * 0.36 * clamp(Math.min(s, k.L - s) / z, 0, 1); p.x -= q.z * o; p.z += q.x * o; p.y = ground(p.x, p.z); return p; };
        const end = k.s >= k.L || d > 130, show = smooth(0, z * 1.2, Math.min(k.s, k.L - k.s)); if (end) { k.on = false; k.all.visible = false; k.wait = 5 + Math.random() * 9; continue; }
        const p = at(k.s), b = at(k.s + z * 0.15), a = at(k.s - z * 0.15); dirS.subVectors(b, a).normalize(); k.all.visible = true; k.all.scale.setScalar(z * Math.max(show, 0.01)); k.all.position.copy(p); k.all.position.y += z * 0.03; k.all.up.copy(upS); k.all.lookAt(p.x + dirS.x, k.all.position.y + dirS.y, p.z + dirS.z); k.body.rotation.z = Math.sin(k.s / z) * 0.26;
        if (k.n < TN && k.s > k.n * k.L / TN) { const w = z * 0.07, x = -dirS.z * w, y = dirS.x * w, e = z * 0.03; k.P.set([p.x + x, ground(p.x + x, p.z + y) + e, p.z + y, p.x - x, ground(p.x - x, p.z - y) + e, p.z - y], k.n * 6); k.n++; k.t.geometry.attributes.position.needsUpdate = true; k.t.geometry.setDrawRange(0, Math.max(0, (k.n - 1) * 6)); }
      }
    }

    /* ---------- Zeit und Licht ---------- */
    const TZone = { timeZone: 'Europe/Vienna' }, day = d => new Intl.DateTimeFormat('de-DE', { ...TZone, weekday: 'short', day: 'numeric', month: 'numeric' }).format(d), clock = d => new Intl.DateTimeFormat('de-DE', { ...TZone, hour: '2-digit', minute: '2-digit' }).format(d), dateAt = v => new Date(t0 + v * 36e5);
    function apply() { const h = Math.min(TT - 1, t | 0), a = frame(h), b = frame(h + 1); if (a.sT && b.sT) { shown = [a, b]; U.uSa.value = a.sT; U.uSb.value = b.sT; U.uWa.value = a.wT; U.uWb.value = b.wT; U.uMix.value = t - h; if (pick) showPick(); } }
    let painted = 0; const dusk = { value: 0 };
    function setTime(v) {
      t = clamp(v, 0, TT); apply(); const d = dateAt(t), hr = +new Intl.DateTimeFormat('en-GB', { ...TZone, hour: '2-digit', hourCycle: 'h23' }).format(d) + d.getUTCMinutes() / 60;
      const doy = (d - Date.UTC(d.getUTCFullYear(), 0, 1)) / 864e5, dec = -0.409 * Math.cos((doy + 10) / 365.25 * 6.2832), la = (N + S) / 2 * Math.PI / 180, ha = ((d.getUTCHours() + d.getUTCMinutes() / 60) + (W + E) / 30 - 12) * Math.PI / 12, alt = Math.sin(la) * Math.sin(dec) + Math.cos(la) * Math.cos(dec) * Math.cos(ha), az = Math.atan2(Math.sin(ha), Math.cos(ha) * Math.sin(la) - Math.tan(dec) * Math.cos(la));
      const sun = clamp((alt + 0.05) * 5, 0, 1); if (sun > 0.02) U.uSun.value.set(-Math.sin(az), 0.55 + alt, Math.cos(az)).normalize(); else U.uSun.value.set(-0.6, 0.8, -0.5).normalize();
      if (sun > 0.02) U.uSunC.value.setRGB(0.9, 0.78 + 0.1 * sun, 0.62 + 0.24 * sun).multiplyScalar(0.35 + 0.6 * sun); else U.uSunC.value.setRGB(0.26, 0.34, 0.5);
      U.uAmb.value.setRGB(0.15 + 0.13 * sun, 0.20 + 0.14 * sun, 0.31 + 0.10 * sun); const sky = new T3.Color(0.10 + 0.55 * sun, 0.15 + 0.62 * sun, 0.24 + 0.62 * sun); R.setClearColor(ground0 || sky); U.uSky.value.setRGB(sky.r ** 2.2, sky.g ** 2.2, sky.b ** 2.2); lamp.intensity = 0.55 + 0.6 * sun; dusk.value = 1 - smooth(0.02, 0.5, sun); if (DEMO === 'j' && sun < 0.02) { U.uSunC.value.setRGB(0.30, 0.38, 0.54); U.uAmb.value.setRGB(0.13, 0.17, 0.27); } $('slider').value = t; const n = performance.now(); if (!playing || n - painted > 200) { painted = n; paint(); }
    }

    /* ---------- Anzeige ---------- */
    const lerp = (c, v) => { const h = Math.min(TT - 1, v | 0); return mix(c[h], c[h + 1], v - h); };
    const plus = v => { const s = cmText(v); return s === '0' ? '0' : '+' + s; }, lies = (r, e) => r.d?.[e] ?? null, about = v => v < 10 ? fmt(v) : fmt(Math.round(v / 5) * 5);
    const kind = (p, f) => p < 0.05 ? 'trocken' : f > 0.8 ? 'Schneefall' : f < 0.2 ? 'Regen' : 'Schneeregen';
    // Beim Öffnen: je Region das meistbesuchte Skigebiet (Skier Visits nach L. Vanat 2026 und Seilbahnen Schweiz 2025/26)
    const TOP = [[/^St\. Anton/, 'St. Anton'], [/^La Plagne/, 'La Plagne'], [/^Zermatt/, 'Zermatt'], [/^Skicircus Saalbach/, 'Saalbach'], [/^Campiglio/, 'Madonna di Campiglio'], [/^Val Gardena/, 'Gröden'], [/^Arosa Lenzerheide/, 'Arosa Lenzerheide'], [/^Grindelwald - Wengen/, 'Grindelwald-Wengen'], [/^Planai/, 'Schladming'], [/^Alpe d'Huez/, "Alpe d'Huez"]];
    let famous = [], prio = [], wide = 850;
    let rows, tags; const LAND = { AT: 'Österreich', DE: 'Deutschland', CH: 'Schweiz', IT: 'Italien', FR: 'Frankreich', SI: 'Slowenien', LI: 'Liechtenstein' };
    const plain = x => x.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/ß/g, 'ss').toLowerCase(), slug = r => plain(r.short || r.name).replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
    let slugs, words;
    function build() { // resorts sind nach Pistenkilometern sortiert
      famous = TOP.map(([q]) => resorts.findIndex(r => q.test(r.name))).filter(i => i >= 0); if (famous.length < 5) famous = resorts.slice(0, 10).map((_, i) => i); prio = [...new Set([...famous, ...resorts.keys()])]; const nice = i => TOP.find(([q]) => q.test(resorts[i].name))?.[1];
      $('list').innerHTML = resorts.map((_, i) => `<button data-i="${i}"><span><em></em><small></small></span><b></b><i></i></button>`).join(''); $('tags').innerHTML = resorts.map((_, i) => `<button data-i="${i}" tabindex="-1"><span></span> <b></b></button>`).join('');
      rows = [...$('list').children]; tags = [...$('tags').children]; const seen = {}; slugs = resorts.map(r => { const a = slug(r); seen[a] = (seen[a] || 0) + 1; return seen[a] > 1 ? a + '-' + seen[a] : a; }); words = resorts.map(r => plain([r.name, r.find || '', ...[].concat(r.land || []).map(x => LAND[x] || '')].join(' ')));
      resorts.forEach((r, i) => { const [n, k] = rows[i].children[0].children; n.textContent = r.name; k.textContent = `${fmt(r.km)} km Piste, ${[].concat(r.land || []).map(x => LAND[x] || x).join(', ')}`; tags[i].children[0].textContent = nice(i) || r.short || r.name; });
    }
    // Aus der Ferne die Schneehöhe, beim Näherkommen auch der Neuschnee
    let close = false; const shownVal = [];
    function tagText(i, total, fresh) { if (total !== undefined) shownVal[i] = [total, fresh]; if (DEMO === 'm') { tags[i]._side = null; return; } const [a, b] = shownVal[i], m = U.uMode.value === 1; tags[i].children[1].textContent = m ? plus(b) + ' cm' : a == null ? (close ? plus(b) + ' cm neu' : '') : about(a) + ' cm' + (close ? `, ${plus(b)} neu` : ''); tags[i]._w = 0; }
    function paint() {
      const h = Math.min(TT - 1, t | 0), d = dateAt(t); $('when').innerHTML = day(d) + '<br>' + clock(d) + ' Uhr'; const v = resorts.map(r => lerp(r.s[0].c, t)), total = resorts.map((r, i) => lies(r, 0) == null ? null : lies(r, 0) + v[i]), by = $('sort').value;
      const rank = by === 'hoehe' ? total.map(x => x ?? -1) : by === 'neu' ? v : null; order = by === 'km' ? v.map((_, i) => i) : [...prio]; if (rank) order.sort((a, b) => rank[b] - rank[a] || a - b); else if (by === 'name') order.sort((a, b) => resorts[a].name.localeCompare(resorts[b].name, 'de'));
      const f = plain($('find').value.trim()).split(/\s+/).filter(Boolean); let hits = 0; order.forEach((i, k) => { rows[i].style.order = k; const no = f.some(w => !words[i].includes(w)); rows[i].hidden = no; if (!no) hits++; }); $('none').hidden = !!hits;
      resorts.forEach((r, i) => { rows[i].children[1].textContent = total[i] == null ? '–' : about(total[i]); rows[i].children[2].textContent = plus(v[i]); tagText(i, total[i], v[i]); rows[i].setAttribute('aria-pressed', i === sel); tags[i].classList.toggle('on', i === sel); });
      const r = resorts[sel]; $('name').textContent = r.name;
      [['T', r.s[0], r.t[2]], ['B', r.s[1], r.b[2]]].forEach(([k, s, z]) => { const q = lies(r, k === 'T' ? 0 : 1); $('cm' + k).textContent = q == null ? '–' : about(q + lerp(s.c, t)); $('d' + k).textContent = plus(lerp(s.c, t)) + ' cm Neuschnee'; $('z' + k).textContent = fmt(z) + ' m'; $('w' + k).textContent = fmt(s.t[h]) + ' °C, ' + kind(s.p[h], s.f[h]); });
      const nr = r.near; $('near').textContent = nr ? `Gemessen: ${nr.name}, ${fmt(nr.alt)} m, ${nr.km} km entfernt: ${fmt(nr.hs)} cm` + (Date.now() - Date.parse(nr.time) > 864e5 ? ` am ${day(new Date(nr.time))}` : '') : 'Keine Messstation in der Nähe';
      $('sum').textContent = `Neuschnee bis ${day(dateAt(TT))}, ${clock(dateAt(TT))}: oben ${plus(r.s[0].c[TT])} cm, unten ${plus(r.s[1].c[TT])} cm`; window.onPaint?.();
    }
    function bars() {
      const s = resorts[sel].s[0], m = Math.max(1, ...s.p), nowT = (Date.now() - t0) / 36e5; $('bars').innerHTML = s.p.map((p, h) => `<i style="height:${p / m * 100}%"><u style="height:${s.f[h] * 100}%"></u></i>`).join('');
      const dl = []; let lastX = -9; for (let h = 0; h <= TT; h++) { const x = dateAt(h), at = h / TT * 100; if ((h === 0 || +clock(x).slice(0, 2) === 0) && at < 88) { if (at - lastX < 14) dl.pop(); dl.push(`<span style="left:${at}%">${day(x)}</span>`); lastX = at; } } $('days').innerHTML = dl.join('');
      $('now').style.left = nowT / TT * 100 + '%'; $('now').hidden = nowT > TT || nowT < 0; $('barcap').textContent = `Niederschlag am Berg, ${resorts[sel].name} (max. ${fmt(m, 1)} mm/h)`;
    }
    const start = () => { flight = null; Object.assign(goal, view); };
    function go(to, T) { limit(to); const f = { ...view }; to.a = f.a + Math.atan2(Math.sin(to.a - f.a), Math.cos(to.a - f.a)); const way = Math.hypot(to.x - f.x, to.z - f.z); flight = { f, to, k: 0, T: calm ? 0.01 : T || clamp(0.9 + way / 160 + Math.abs(Math.log(to.d / f.d)) * 0.35, 0.8, 2.8), hop: Math.max(0, way * 0.9 - Math.max(f.d, to.d)) }; }
    const home = () => { const v = homeView(); limit(v); wide = v.d; go(v); };
    function fly(i) { const p = tops[i].clone(), b = resorts[i].b, [bx, bz] = toXZ(b[0], b[1]), q = Math.min(0.3, 4 / (Math.hypot(bx - p.x, bz - p.z) || 1)); p.x = mix(p.x, bx, q); p.z = mix(p.z, bz, q); go({ x: p.x, y: groundKm(p.x, p.z) * NEAR, z: p.z, d: innerWidth < 861 ? 27 : 21, a: Math.abs(view.a) < 0.02 ? -0.35 : view.a, p: 1.12 }); }
    function choose(i, move) { sel = i; try { history.replaceState(null, '', '#' + slugs[i]); } catch (e) { /* Adresse bleibt */ } pick = null; $('tip').hidden = true; paint(); bars(); if (move) fly(i); }
    const setPlay = () => { $('play').setAttribute('aria-label', playing ? 'Anhalten' : 'Abspielen'); $('play').classList.toggle('on', playing); };
    $('list').onclick = e => { const b = e.target.closest('button'); if (b) choose(+b.dataset.i, true); }; $('find').oninput = $('sort').onchange = paint;
    $('slider').oninput = e => { playing = false; setPlay(); setTime(+e.target.value); }; $('play').onclick = () => { playing = !playing; if (playing && t >= TT - 0.05) setTime(0); setPlay(); };
    $('home').onclick = home; $('plus').onclick = () => zoom(0.5); $('minus').onclick = () => zoom(2); $('north').onclick = () => go({ ...view, a: 0, p: view.d > 200 ? 0.76 : 1.05 }, 0.7);
    const looks = () => { if (!st.depth && U.uMode.value === 2) { U.uMode.value = 1; $('look1').checked = true; } const m = U.uMode.value; $('look2').closest('label').hidden = !st.depth; $('scale').hidden = m < 0.5; $('gap').hidden = m < 1.5; $('scalet').textContent = m > 1.5 ? 'Schneehöhe in cm' : 'Neuschnee in cm'; $('ticks').innerHTML = (m > 1.5 ? [10, 40, 80, 150, 250] : [1, 5, 15, 40, 90]).map(x => `<span>${x}</span>`).join(''); };
    document.querySelectorAll('[name=look]').forEach(x => x.onchange = () => { U.uMode.value = +x.value; looks(); paint(); }); looks(); layer();
    async function source(demo, keep) { // Datensatz laden: Prognose, neuer Stand oder erfundene Demo
      const d = demo ? '../demo/' : '../data/', [a, b] = await Promise.all([json(d + 'status.json'), json(d + 'resorts.json')]), at = t0 + t * 36e5, name = resorts[sel].name; for (const k of crew) { k.on = k.all.visible = false; k.t.material.opacity = 0; } gen++; for (const f of frames.values()) drop(f); frames.clear(); shown = [null, null]; dir = d; st = a; resorts = b; TT = st.hours; t0 = Date.parse(st.start); U.uG.value = gv(st.g); U.uK.value = gv(st.h); U.uHl.value = st.h[5]; $('demo').hidden = !demo; $('slider').max = TT; sel = Math.max(0, resorts.findIndex(r => r.name === name)); wire(); build(); setTime(keep ? (at - t0) / 36e5 : t); bars(); fill(); looks(); layer(); }
    document.querySelectorAll('[name=src]').forEach(x => x.onchange = () => source(x.value === 'demo').catch(e => { $('demo').hidden = false; $('demo').textContent = 'Daten nicht geladen: ' + e.message; }));
    $('srcs').hidden = !meta.demo;
    $('how').onclick = () => $('info').showModal(); $('info').onclick = e => { if (e.target === $('info') || e.target.closest('.x')) $('info').close(); };
    addEventListener('keydown', e => { if (/INPUT|SELECT|BUTTON/.test(e.target.tagName)) return; if (e.code === 'Space') { e.preventDefault(); $('play').click(); } if (e.key === '+' || e.key === '=') zoom(0.6); if (e.key === '-') zoom(1.7); const w = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key]; if (w) { e.preventDefault(); if (flight) start(); const c = Math.cos(goal.a), n = Math.sin(goal.a), m = goal.d * 0.14; goal.x += (w[0] * c + w[1] * n) * m; goal.z += (-w[0] * n + w[1] * c) * m; limit(goal); used(); } });

    /* ---------- Antippen: Wert an jeder Stelle, aus denselben Bildern wie die Karte ---------- */
    const pc = document.createElement('canvas'); pc.width = pc.height = 2; const px = pc.getContext('2d', { willReadFrequently: true });
    function probe(m, x, y, y1) { x = clamp(x, 0, m.width - 1.001); y = clamp(y, y1 ? y1[0] : 0, (y1 ? y1[1] : m.height) - 1.001); const i = x | 0, j = y | 0, a = x - i, b = y - j; px.clearRect(0, 0, 2, 2); px.drawImage(m, -i, -j); const d = px.getImageData(0, 0, 2, 2).data; return f => [0, 1, 2].map(c => (f(d[c]) * (1 - a) + f(d[4 + c]) * a) * (1 - b) + (f(d[8 + c]) * (1 - a) + f(d[12 + c]) * a) * b); }
    const oh = { w: oro.w >> 1, h: oro.h >> 1 }; oh.H = Float32Array.from({ length: oh.w * oh.h }, (_, n) => { const o = 2 * ((n / oh.w | 0) * oro.w + n % oh.w); return (oro.H[o] + oro.H[o + 1] + oro.H[o + oro.w] + oro.H[o + oro.w + 1]) / 4; }); // Temperaturbilder haben halbe Auflösung
    const cell = (g, x, y) => { const i = clamp(x, 0, g.w - 1.001), j = clamp(y, 0, g.h - 1.001), I = i | 0, J = j | 0, o = J * g.w + I; return mix(mix(g.H[o], g.H[o + 1], i - I), mix(g.H[o + g.w], g.H[o + g.w + 1], i - I), j - J); };
    const steps = (v, k) => k < 0 ? mix(v[1], v[0], -k) : mix(v[1], v[2], k);
    function values(la, lo, z) {
      const [A, B] = shown, g = st.g, q = st.h, x = (lo - g[0]) / g[2], y = (g[1] - la) / g[3], X = (lo - q[0]) / q[2], Y = (q[1] - la) / q[3], a = U.uMix.value;
      const k = clamp((z - cell(oro, x, y)) / 500, -2, 2), kh = clamp((z - cell(oh, X, Y)) / 500, -2, 2);
      const two = f => mix(f(A), f(B), a), cm = two(F => Math.max(0, steps(probe(F.s, x, y)(v => (v / 255) ** 2 * st.cm), k))), hl = q[5];
      let deep = null; if (depthMap) { const H2 = q[5], g2 = f => probe(depthMap, X, Y + f * H2, [f * H2, (f + 1) * H2]); if (g2(1)(v => v / 255)[0] > 0.5) deep = Math.max(0, steps(g2(0)(v => (v / 255) ** 2 * st.cm), kh)) + cm; }
      return { deep, cm, mm: two(F => probe(F.w, X, Y, [0, hl])(v => (v / 255) ** 2 * st.mm)[0]), line: two(F => probe(F.w, X, Y, [0, hl])(v => v * 20)[1]), t: two(F => steps(probe(F.w, X, Y + hl, [hl, 2 * hl])(v => v / 3 - 45), kh)) };
    }
    function showPick() { if (!shown[0]) return; const q = values(pick.la, pick.lo, pick.z); $('tip').hidden = false; $('tip').textContent = `${fmt(pick.z)} m: ${q.deep == null ? '' : 'ca. ' + about(q.deep) + ' cm Schnee, '}${plus(q.cm)} cm neu, ${fmt(q.t)} °C, ${q.mm < 0.05 ? 'trocken' : pick.z > q.line + 150 ? 'Schneefall' : pick.z < q.line - 150 ? 'Regen' : 'Schneeregen'}`; }
    /* ---------- Bewegen wie bei einer Landkarte: der Punkt unter Finger oder Maus bleibt dort ---------- */
    const el = R.domElement, rc = new T3.Raycaster(), V3 = () => new T3.Vector3();
    const ray = (x, y) => { const b = el.getBoundingClientRect(); rc.setFromCamera({ x: (x - b.left) / b.width * 2 - 1, y: 1 - (y - b.top) / b.height * 2 }, cam); return rc.ray; };
    const onPlane = (x, y, h) => { const { origin: o, direction: d } = ray(x, y); if (d.y > -0.03) return null; const s = (h - o.y) / d.y; return s > 0 && s < WX * 8 ? V3().copy(o).addScaledVector(d, s) : null; };
    function hit(x, y) { // erster Treffer des Sehstrahls im Gelände
      const { origin: o, direction: d } = ray(x, y), p = V3(), top = 5 * U.uEx.value; let s = o.y > top ? (top - o.y) / Math.min(d.y, -1e-6) : 0; const ds = Math.max(0.05, s / 4000);
      for (let i = 0; i < 9000 && s < WX * 8; i++, s += ds) { p.copy(o).addScaledVector(d, s); if (p.y < -1) break; if (Math.abs(p.x) < WX / 2 && Math.abs(p.z) < WZ / 2 && p.y < ground(p.x, p.z) && inside(p.x, p.z) > 0) return p; } return null; }
    const grab = (x, y) => hit(x, y) || onPlane(x, y, view.y) || V3().set(view.x, view.y, view.z);
    const used = () => $('hint').classList.add('gone');
    function zoomAt(P, f, v = goal) { const d = clamp(v.d * f, DMIN, DMAX), q = d / v.d; v.x = P.x + (v.x - P.x) * q; v.y = P.y + (v.y - P.y) * q; v.z = P.z + (v.z - P.z) * q; v.d = d; limit(v); }
    function zoom(f) { const v = { ...(flight ? flight.to : goal) }; v.d *= f; go(v, 0.4); used(); }
    function turn(da, dp, P) { goal.a += da; goal.p += dp; if (P) { const c = Math.cos(da), n = Math.sin(da), x = goal.x - P.x, z = goal.z - P.z; goal.x = P.x + x * c + z * n; goal.z = P.z - x * n + z * c; } limit(goal); }
    const now_ = () => { Object.assign(view, goal); aim(view); };              // Ziehen folgt der Hand ohne Verzögerung
    const ptr = new Map(); let hold = null, drag = null, two = null, moved = 0, slide = null, lastTap = null;
    function slideTo(x, y) { const q = onPlane(x, y, drag.P.y); if (!q) return; const mx = clamp(drag.P.x - q.x, -goal.d * 0.4, goal.d * 0.4), mz = clamp(drag.P.z - q.z, -goal.d * 0.4, goal.d * 0.4); goal.x += mx; goal.z += mz; limit(goal); now_(); const t1 = performance.now(), dt = Math.max(t1 - drag.t, 8) / 1000; drag.t = t1; drag.vx = mix(drag.vx, mx / dt, 0.35); drag.vz = mix(drag.vz, mz / dt, 0.35); }
    const pair = () => { const [a, b] = [...ptr.values()]; return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, l: Math.hypot(a.x - b.x, a.y - b.y), w: Math.atan2(b.y - a.y, b.x - a.x), ya: a.y, yb: b.y }; };
    const begin = (x, y, spin) => { drag = { P: grab(x, y), spin, x, y, t: performance.now(), vx: 0, vz: 0 }; };
    el.addEventListener('contextmenu', e => e.preventDefault());
    el.addEventListener('pointerdown', e => { try { el.setPointerCapture(e.pointerId); } catch (_) { /* nur bei echten Zeigern nötig */ } start(); slide = hold = null; ptr.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (ptr.size === 1) { moved = 0; begin(e.clientX, e.clientY, e.button > 0 || e.ctrlKey || e.shiftKey || e.metaKey); el.classList.add('drag'); } else if (ptr.size === 2) { moved = 99; drag = null; two = { ...pair(), mode: null }; two.o = { ...two }; } });
    el.addEventListener('pointermove', e => { const q = ptr.get(e.pointerId); if (!q) return; moved += Math.hypot(e.clientX - q.x, e.clientY - q.y); const dx = e.clientX - q.x, dy = e.clientY - q.y; q.x = e.clientX; q.y = e.clientY;
      if (ptr.size === 1 && drag && moved > 4) { used(); if (drag.spin) { turn(-dx * 0.006, -dy * 0.005, drag.P); now_(); } else slideTo(q.x, q.y); }
      else if (ptr.size === 2 && two) { used(); const n = pair(), o = two.o;
        if (!two.mode) { const ya = n.ya - o.ya, yb = n.yb - o.yb; if (Math.min(Math.abs(ya), Math.abs(yb)) > 12 && ya * yb > 0 && Math.abs(n.l - o.l) < 14 && Math.abs(n.w - o.w) < 0.12) two.mode = 'tilt'; else if (Math.abs(n.l - o.l) > 14 || Math.abs(n.w - o.w) > 0.12 || Math.abs(n.x - o.x) > 18) two.mode = 'map'; }
        if (two.mode === 'tilt') { turn(0, -(n.y - two.y) * 0.006); now_(); } // zwei Finger gemeinsam hoch oder runter: neigen
        else if (two.mode === 'map') { const P = grab(two.x, two.y); let w = n.w - two.w; w = Math.atan2(Math.sin(w), Math.cos(w)); zoomAt(P, two.l / Math.max(n.l, 1)); turn(w, 0, P); now_(); const r = onPlane(n.x, n.y, P.y); if (r) { goal.x += clamp(P.x - r.x, -goal.d * 0.3, goal.d * 0.3); goal.z += clamp(P.z - r.z, -goal.d * 0.3, goal.d * 0.3); limit(goal); now_(); } }
        Object.assign(two, n); } });
    // Schilder lassen Ziehen und Zoomen durch; ein Tipp darauf wählt das Skigebiet
    const tagAt = (x, y) => tags.findIndex(b => { if (b._v !== 'visible') return false; const q = b.getBoundingClientRect(), m = 5; return x > q.left - m && x < q.right + m && y > q.top - m && y < q.bottom + m; });
    el.addEventListener('pointermove', e => { if (!ptr.size && e.pointerType === 'mouse') el.style.cursor = tagAt(e.clientX, e.clientY) >= 0 ? 'pointer' : ''; });
    const up = e => { if (!ptr.delete(e.pointerId)) return; if (ptr.size === 1) { const [q] = ptr.values(); two = null; begin(q.x, q.y, false); return; } if (ptr.size) return; el.classList.remove('drag'); two = null;
      const tg_ = moved <= 6 && e.type === 'pointerup' && !drag?.spin ? tagAt(e.clientX, e.clientY) : -1;
      if (tg_ >= 0) { lastTap = null; choose(tg_, true); }
      else if (moved <= 6 && e.type === 'pointerup' && !drag?.spin) { const t1 = performance.now(), dbl = lastTap && t1 - lastTap.t < 330 && Math.hypot(e.clientX - lastTap.x, e.clientY - lastTap.y) < 24; if (dbl) { lastTap = null; pick = null; $('tip').hidden = true; const v = { ...view }; zoomAt(grab(e.clientX, e.clientY), 0.4, v); go(v, 0.5); used(); } else { lastTap = { t: t1, x: e.clientX, y: e.clientY }; const p = hit(e.clientX, e.clientY); pick = null; $('tip').hidden = true; if (p) { const [la, lo] = toLL(p.x, p.z); pick = { x: p.x, z3: p.z, la, lo, z: groundKm(p.x, p.z) * 1000 }; showPick(); } } }
      else if (drag && !drag.spin && !calm && performance.now() - drag.t < 60) slide = { x: drag.vx, z: drag.vz }; drag = null; };
    el.addEventListener('pointerup', up); el.addEventListener('pointercancel', up);
    el.addEventListener('wheel', e => { e.preventDefault(); if (flight) start(); slide = null; used(); const px = e.deltaY * (e.deltaMode === 1 ? 18 : e.deltaMode === 2 ? 300 : 1); 
      if (!hold || performance.now() > hold.t || Math.hypot(hold.sx - e.clientX, hold.sy - e.clientY) > 3) { const P = grab(e.clientX, e.clientY); hold = { sx: e.clientX, sy: e.clientY, x: P.x, z: P.z, km: P.y / U.uEx.value }; }
      hold.t = performance.now() + 450; zoomAt(V3().set(hold.x, hold.km * U.uEx.value, hold.z), Math.exp(clamp(px * (e.ctrlKey ? 0.01 : 0.0016), -0.45, 0.45))); }, { passive: false });
    if (matchMedia('(pointer:coarse)').matches) $('hint').textContent = 'Ein Finger bewegt, zwei Finger zoomen und drehen';

    /* ---------- Messstationen, halbstündlich aus dem Zweig „live“ ---------- */
    let stat = [], dots = []; const LIVE = '../live/stations.json';
    async function live() { try { const j = await json(LIVE); stat = j.list.filter(s => s.hs != null).map(s => { const [x, z] = toXZ(s.lat, s.lon); return { ...s, x, z }; }); $('dots').replaceChildren(...stat.map(s => { const e = document.createElement('span'); e.textContent = s.hs + ' cm'; e.title = s.name; return e; })); dots = [...$('dots').children]; $('mess').hidden = !stat.length; $('messt').textContent = `Gemessene Schneehöhen, ${clock(new Date(j.made))} Uhr`;
      if (j.scores?.length) { const n = j.scores.length, m = j.scores.reduce((a, s) => a + s.mae, 0) / n; $('score').textContent = `Neuschnee: In den letzten ${n} geprüften Tagen lag die 24-Stunden-Vorhersage an den Messstationen im Mittel ${fmt(m, 1)} cm neben der Messung.`; } } catch (e) { $('mess').hidden = !stat.length; } }
    live();
    // Alle 5 Minuten nach einem neuen Stand sehen und ihn still übernehmen; wer „jetzt“ ansieht, bleibt bei „jetzt“
    let wantNew = null;
    setInterval(async () => { try { if (document.hidden || dir !== '../data/') return; const s = await json('../data/status.json'); if (s.made !== st.made) wantNew = s.made; if (wantNew && !playing && !ptr.size) { wantNew = null; const atNow = Math.abs(t - (Date.now() - t0) / 36e5) < 0.75; await source(false, true); if (atNow) setTime((Date.now() - t0) / 36e5); await live(); } } catch (e) { /* offline: alter Stand bleibt */ } }, 3e5);

    /* ---------- Schleife ---------- */
    let vw = 0, vh = 0, box = $('stage'); const q3 = new T3.Vector3();
    function size() { const w = box.clientWidth, h = box.clientHeight; if (w === vw && h === vh) return; vw = w; vh = h; R.setSize(w, h, false); cam.aspect = w / h; U.uPx.value = h * R.getPixelRatio() / (2 * Math.tan(cam.fov * Math.PI / 360)); }
    const project = (x, y, z) => { q3.set(x, y, z).project(cam); return q3.z < 1 && Math.abs(q3.x) < 1.03 && Math.abs(q3.y) < 1.03 ? [(q3.x + 1) / 2 * vw, (1 - q3.y) / 2 * vh] : null; };
    const put = (e, a) => { e._a = a; if (a) e.style.transform = `translate(${a[0]}px,${a[1]}px) translate(-50%,-100%)`; const v = a ? 'visible' : 'hidden'; if (e._v !== v) e.style.visibility = e._v = v; };
    function labels() {
      const used = [], free = (a, w, h) => a && a[0] > w && a[0] < vw - w && a[1] > h && !used.some(u => Math.abs(u[0] - a[0]) < u[2] + w + 12 && Math.abs(u[1] - a[1]) < h + 12) ? (used.push([...a, w]), a) : null, off = 0.3 * view.d / 60, mess = $('m0').checked;
      const one = i => { const p = tops[i]; tags[i]._w ||= tags[i].offsetWidth / 2 + 4; const q = only ? null : project(p.x, ground(p.x, p.z) + off, p.z), w = tags[i]._w; let a = free(q, w, 32); if (!a && q && famous.includes(i)) for (const [dx, dy] of [[0, 33], [w, 0], [-w, 0], [w, 33], [-w, 33], [0, -33]]) if (a = free([q[0] + dx, q[1] + dy], w, 32)) break; put(tags[i], a); };
      const near = view.d < wide * 0.72, many = near ? Math.min(resorts.length, Math.round(13 * Math.max(1, 850 / view.d) ** 1.35)) : famous.length; one(sel); if (mess) stat.forEach((s, k) => put(dots[k], free(project(s.x, ground(s.x, s.z) + off * 0.4, s.z), 28, 25))); else dots.forEach(d => put(d, null)); const least = view.d < 45 ? 5000 : view.d < 90 ? 12000 : view.d < 200 ? 40000 : 1e9; let room = 12;
      const some = big => { for (const o of places) if (o.pop >= 40000 === big) { const a = room && o.pop >= least && !only ? free(project(o.x, ground(o.x, o.z), o.z), (o._w ||= o.e.offsetWidth / 2 + 6), 24) : null; put(o.e, a); if (a) room--; } };
      const row = (from, to) => { for (let k = from; k < to; k++) { const i = prio[k]; if (i !== sel) { if (k < many) one(i); else put(tags[i], null); } } };
      row(0, famous.length); some(true); row(famous.length, prio.length); some(false);
      put($('tip'), pick ? project(pick.x, ground(pick.x, pick.z3), pick.z3) : null);
    }
    // Zu langsam? Dann erst weniger scharf, dann weniger Flocken. Ausreißer und Hintergrund zählen nicht.
    const pace = []; let thin = 1;
    function ease(ms) { if (document.hidden || ms > 250 || loading || playing) { pace.length = 0; return; } pace.push(ms); if (pace.length < 45) return; const mid = pace.sort((a, b) => a - b)[22]; pace.length = 0; if (mid < 27) return;
      if (sharp > Math.min(1, devicePixelRatio) + 0.01) { sharp = Math.max(Math.min(1, devicePixelRatio), sharp * 0.8); R.setPixelRatio(sharp); vw = 0; } else if (thin > 0.4) { thin *= 0.7; flakes[0].setDrawRange(0, Math.round(flakes[1] * thin)); } }
    /* ---------- Demo M: links liegt, rechts kommt ---------- */
    const DAY = { s: new T3.Vector3(-0.3, 0.9, 0.9).normalize(), c: new T3.Color(0.86, 0.83, 0.80), a: new T3.Color(0.28, 0.34, 0.41), k: new T3.Color('#dbe8f0') }, NIGHT = { s: new T3.Vector3(-0.6, 0.8, -0.5).normalize(), c: new T3.Color(0.40, 0.50, 0.70), a: new T3.Color(0.19, 0.25, 0.38), k: new T3.Color('#1b2637') };
    const light = q => { U.uSun.value.copy(q.s); U.uSunC.value.copy(q.c); U.uAmb.value.copy(q.a); U.uSky.value.setRGB(q.k.r ** 2.2, q.k.g ** 2.2, q.k.b ** 2.2); R.setClearColor(q.k); };
    function halves() {
      const x = Math.round(split * vw), u = {}; for (const k of ['uSa', 'uSb', 'uWa', 'uWb', 'uMix', 'uMode']) u[k] = U[k].value;
      R.setScissorTest(true); light(DAY); U.uMode.value = 2; if (x > 0) { R.setScissor(0, 0, x, vh); R.render(scene, cam); }
      const f = frame(Math.min(TT, till)), fl = flakeMesh.visible, cl = clouds.visible; if (x < vw) { light(NIGHT); if (f.sT) { U.uSa.value = U.uSb.value = f.sT; U.uMix.value = 0; } U.uWa.value = U.uWb.value = blank; U.uMode.value = 1; flakeMesh.visible = clouds.visible = false; R.setScissor(x, 0, vw - x, vh); R.render(scene, cam); flakeMesh.visible = fl; clouds.visible = cl; }
      for (const k in u) U[k].value = u[k]; R.setScissorTest(false);
    }
    function sides() { const x = split * vw; tags.forEach((e, i) => { if (!e._a) return; if (Math.abs(e._a[0] - x) < e._w + 2) { put(e, null); return; } const s = e._a[0] > x ? 1 : 0; if (e._side === s) return; e._side = s; const c = resorts[i].s[0].c, b = c[Math.min(c.length - 1, till)], v = shownVal[i][0]; e.children[1].textContent = s ? plus(b) : v == null ? '–' : about(v); e.classList.toggle('neu', !!s); e._w = 0; }); }
    /* ---------- Demo J: Städte leuchten in der Nacht ---------- */
    let glow = null;
    function lamps() {
      const p = [], q = []; for (const o of places) { p.push(o.x, groundKm(o.x, o.z) + 0.1, o.z); q.push(3 + Math.sqrt(o.pop / 1000) * 0.75); }
      const g = new T3.BufferGeometry(); g.setAttribute('position', new T3.Float32BufferAttribute(p, 3)); g.setAttribute('r', new T3.Float32BufferAttribute(q, 1));
      glow = new T3.Points(g, new T3.ShaderMaterial({ transparent: true, depthWrite: false, blending: T3.AdditiveBlending, uniforms: { uPx: U.uPx, uEx: U.uEx, uDusk: dusk },
        vertexShader: `attribute float r;uniform float uPx,uEx,uDusk;varying float vA;void main(){vec4 p=modelViewMatrix*vec4(position.x,position.y*uEx,position.z,1.);float d=-p.z;p.z+=min(d*.03,6.);vA=uDusk;gl_PointSize=clamp(uPx*r*2.*mix(.28,1.,smoothstep(15.,280.,d))/d,4.,150.);gl_Position=projectionMatrix*p;}`,
        fragmentShader: `varying float vA;void main(){vec2 d=(gl_PointCoord-.5)*2.;d.y*=1.7;float l=length(d);if(l>1.||vA<.01)discard;float a=pow(1.-l,2.6),c=smoothstep(.26,.0,l);gl_FragColor=vec4(mix(vec3(1.,.58,.20),vec3(1.,.90,.68),c),(a*.75+c*.6)*vA);}` }));
      glow.frustumCulled = false; glow.renderOrder = 2; scene.add(glow); }
    let last = performance.now(), lodAt = 0, needle = null;
    function tick(now, step) {
      if (!step) ease(now - last);
      const dt = step ?? clamp((now - last) / 1000, 0, 0.06); last = now; size(); if (!calm || playing) U.uTime.value += dt;
      if (playing) { const h = Math.min(TT - 1, t | 0), nx = frame(Math.min(TT, h + 2)); frame(Math.min(TT, h + 3)); if (frame(h).s && frame(h + 1).s && (nx.s || t - h < 0.8)) { const v = t + dt * 2; setTime(v); if (v >= TT) { playing = false; setPlay(); paint(); } } }
      if (flight) { const f = flight, m = f.to; f.k = Math.min(1, f.k + dt / f.T); const e = f.k * f.k * (3 - 2 * f.k); view.x = mix(f.f.x, m.x, e); view.y = mix(f.f.y, m.y, e); view.z = mix(f.f.z, m.z, e); view.a = mix(f.f.a, m.a, e); view.p = mix(f.f.p, m.p, e); view.d = Math.exp(mix(Math.log(f.f.d), Math.log(m.d), e)) + f.hop * Math.sin(Math.PI * e) ** 2; Object.assign(goal, f.k < 1 ? view : m); if (f.k >= 1) { Object.assign(view, m); flight = null; } }
      else { if (slide) { goal.x += slide.x * dt; goal.z += slide.z * dt; const q = Math.exp(-dt * 5); slide.x *= q; slide.z *= q; limit(goal); if (Math.hypot(slide.x, slide.z) < goal.d * 0.01) slide = null; }
        if (!ptr.size) goal.y += (ground(goal.x, goal.z) - goal.y) * (1 - Math.exp(-dt * 2.5)); const q = calm ? 1 : 1 - Math.exp(-dt * 14); for (const k in view) view[k] = mix(view[k], goal[k], q); }
      const cl = view.d < (close ? 170 : 150); if (cl !== close) { close = cl; tags.forEach((_, i) => tagText(i)); } U.uEx.value = mix(NEAR, FAR, smooth(60, 700, view.d)); aim(view); if (hold && !flight) { if (now > hold.t) hold = null; else { const q = onPlane(hold.sx, hold.sy, hold.km * U.uEx.value); if (q) { const x = clamp(hold.x - q.x, -view.d * 0.1, view.d * 0.1), z = clamp(hold.z - q.z, -view.d * 0.1, view.d * 0.1); view.x += x; view.z += z; goal.x += x; goal.z += z; limit(goal); limit(view); aim(view); } } } // Punkt unter dem Mauszeiger festhalten
      const g = ground(cam.position.x, cam.position.z) + 0.35; if (cam.position.y < g) { cam.position.y = g; cam.lookAt(view.x, view.y, view.z); } skiers(dt); clouds.material.uniforms.uShow.value = smooth(110, 330, view.d); clouds.visible = view.d > 110; const nd = Math.round(-view.a * 180 / Math.PI); if (needle !== nd) $('north').firstElementChild.style.transform = `rotate(${needle = nd}deg)`;
      const d = view.d, L = clamp(2 ** Math.ceil(Math.log2(d * 1.25 / 75)), 0.5, 32) * 75; U.uL.value = Math.min(L, WX * 1.05); U.uC.value.set(view.x, view.z);
      cam.near = clamp(d * 0.01, 0.05, 4); cam.far = Math.max(WX * 6, 400); cam.updateProjectionMatrix(); cam.updateMatrixWorld();
      if (now - lodAt > 250) { lodAt = now; lod(); } if (DEMO === 'm') halves(); else R.render(scene, cam); labels(); if (DEMO === 'm') sides(); window.onFrame?.();
    }
    const nowT = (Date.now() - t0) / 36e5, stale = nowT > TT; $('slider').max = TT; build(); const linked = () => { try { return slugs.indexOf(decodeURIComponent(location.hash.slice(1))); } catch (e) { return -1; } }; sel = linked(); if (sel < 0) sel = famous[0]; Object.assign(goal, homeView()); limit(goal); wide = goal.d; Object.assign(view, goal);
    function fill() { const run = new Date(st.run); $('stamp').textContent = `Modelllauf ${day(run)}, ${clock(run)}` + (Date.now() > t0 + TT * 36e5 ? ' (abgelaufen)' : '') + (st.now ? `, Kurzfrist ${clock(new Date(st.now))}` : ''); $('from').textContent = `Schneehöhe geschätzt aus Messungen, Neuschnee ab ${day(dateAt(0))}, ${clock(dateAt(0))}`; } fill();
    if (st.dcheck) $('dcheck').textContent = `In den Bergen liegt die geschätzte Schneehöhe an ${fmt(st.dcheck.n)} ausgelassenen Stationen im Mittel ${st.dcheck.mae} cm daneben.`;
    if (st.check) $('check').textContent = `Temperatur: ${st.check.n} Messstationen zum Start dieses Laufs, mittlere Abweichung ${fmt(st.check.mae, 1)} °C. ` + (st.check.used ? `Mit Messwerten korrigiert sind es an ausgelassenen Stationen noch ${fmt(st.check.cv, 1)} °C. Die Korrektur klingt über etwa einen Tag ab.` : 'Eine Korrektur mit Messwerten hätte nichts verbessert und wurde nicht angewendet.');
    setTime(stale ? 0 : clamp(nowT, 0, TT)); bars(); setPlay(); setTimeout(used, 12000); streets(); if (linked() >= 0) fly(sel); addEventListener('hashchange', () => { const i = linked(); if (i >= 0 && i !== sel) choose(i, true); });
    $('share').onclick = async () => { const u = location.href.split('#')[0].split('?')[0] + '#' + slugs[sel], tell = x => { $('share').textContent = x; setTimeout(() => { $('share').textContent = 'Link teilen'; }, 2500); }; try { if (navigator.share && matchMedia('(pointer:coarse)').matches) await navigator.share({ title: resorts[sel].name + ': Schneehöhe', url: u }); else { await navigator.clipboard.writeText(u); tell('Link kopiert'); } } catch (e) { if (e.name !== 'AbortError') tell('Kopieren nicht möglich'); } }; $('load').hidden = true;
    window.__t = { get sel() { return sel; }, get t() { return t; }, get TT() { return TT; }, get playing() { return playing; }, get names() { return tags.map(e => e.children[0].textContent); }, set split(v) { split = v; }, set till(v) { till = v; tags.forEach((e, i) => { e._side = null; }); }, dateAt, day, clock, about, plus, total: i => lies(resorts[i], 0) == null ? null : lies(resorts[i], 0) + lerp(resorts[i].s[0].c, t), now: () => clamp((Date.now() - t0) / 36e5, 0, TT), inside, toXZ, tick, setTime, choose, values, lod, home, fly, cam, view, goal, crew, hit, project, U, tiles, frames, shown: () => shown, resorts: () => resorts, stop: () => R.setAnimationLoop(null), busy: () => loading + [...frames.values()].filter(f => f.busy).length };
    window.onMap?.(); R.setAnimationLoop(n => tick(n));
  } catch (e) { console.error(e); $('load').hidden = false; say(/WebGL/i.test(e.message) ? 'Dieser Browser kann die 3D-Karte nicht zeigen. Bitte die Hardwarebeschleunigung in den Einstellungen einschalten oder einen anderen Browser nehmen.' : /Failed to fetch|NetworkError|Load failed/i.test(e.message) ? 'Keine Verbindung. Bitte die Seite neu laden.' : 'Die Karte konnte nicht geladen werden: ' + e.message); }
})();
