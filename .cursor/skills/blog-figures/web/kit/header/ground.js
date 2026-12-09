/**
 * The `ground` slot: the brand's WebGL fluid gradient, mixed between one pair of
 * hues. The pair comes from the brand's `web.fluid_gradient.approved_pairs`.
 */

import { rng } from "./random.js";

// --------------------------------------------------------------------- ground

const VERT = `attribute vec2 a_pos;varying vec2 vUv;
void main(){vUv=a_pos*0.5+0.5;gl_Position=vec4(a_pos,0.0,1.0);}`;

// Transcribed from Vector Institute's published theme bundle. Kept byte-faithful
// so the header reads as the institute's own surface rather than a lookalike.
const FRAG = `precision mediump float;
uniform float u_time;uniform vec2 u_res;uniform vec3 u_colorA;uniform vec3 u_colorB;uniform vec2 u_offset;
varying vec2 vUv;
float hash(vec2 p){p=fract(p*vec2(234.34,435.345));p+=dot(p,p+34.23);return fract(p.x*p.y);}
float noise(vec2 p){vec2 i=floor(p);vec2 f=fract(p);vec2 u=f*f*(3.0-2.0*f);
  return mix(mix(hash(i),hash(i+vec2(1.0,0.0)),u.x),mix(hash(i+vec2(0.0,1.0)),hash(i+vec2(1.0,1.0)),u.x),u.y);}
float fbm(vec2 p){float v=0.0,a=0.5;for(int i=0;i<4;i++){v+=a*noise(p);p=p*2.0+vec2(3.1,1.7);a*=0.5;}return v;}
float domainWarp(vec2 p,vec2 ct){
  vec2 q=vec2(fbm(p+ct*0.8),fbm(p+ct.yx*0.6+vec2(5.2,1.3)));
  vec2 r=vec2(fbm(p+3.0*q+ct*0.5+vec2(1.7,9.2)),fbm(p+3.0*q+ct.yx*0.4+vec2(8.3,2.8)));
  return fbm(p+3.5*r+ct*0.3);}
void main(){
  float angle=mod(u_time,108.0)/108.0*6.28318;
  vec2 ct=vec2(cos(angle),sin(angle))*0.5;
  vec2 p=vUv*0.5+u_offset;
  float t=domainWarp(p,ct);
  vec3 color=mix(u_colorA,u_colorB,smoothstep(0.1,0.6,t));
  color*=1.12;
  float timeSeed=fract(floor(u_time*15.0)*0.7539);
  float g=hash(floor(vUv*u_res*0.24)+timeSeed);
  color+=(g-0.5)*0.0375;
  gl_FragColor=vec4(clamp(color,0.0,1.0),1.0);}`;

const hexToRgb = (h) => {
  const n = parseInt(h.replace("#", ""), 16);
  return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
};

export function makeGround(canvas, { a, b, seed }) {
  const gl = canvas.getContext("webgl", { antialias: false, alpha: false, preserveDrawingBuffer: true });
  if (!gl) {
    canvas.style.background = `linear-gradient(135deg, ${a}, ${b})`;
    return { draw() {}, ok: false };
  }
  // A context can be created and still be lost before the first draw, which is
  // how a blank banner gets through.
  if (gl.isContextLost && gl.isContextLost()) {
    canvas.style.background = `linear-gradient(135deg, ${a}, ${b})`;
    return { draw() {}, ok: false };
  }
  const compile = (type, src) => {
    const s = gl.createShader(type);
    gl.shaderSource(s, src);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    return s;
  };
  const prog = gl.createProgram();
  gl.attachShader(prog, compile(gl.VERTEX_SHADER, VERT));
  gl.attachShader(prog, compile(gl.FRAGMENT_SHADER, FRAG));
  gl.linkProgram(prog);
  gl.useProgram(prog);
  const buf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buf);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  const loc = gl.getAttribLocation(prog, "a_pos");
  gl.enableVertexAttribArray(loc);
  gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  const u = (n) => gl.getUniformLocation(prog, n);
  const uTime = u("u_time"), uRes = u("u_res"), uOff = u("u_offset");
  gl.uniform3fv(u("u_colorA"), hexToRgb(a));
  gl.uniform3fv(u("u_colorB"), hexToRgb(b));

  // The offset is seeded rather than random: two builds of the same article must
  // produce the same image, or the featured-image checksum means nothing.
  const r = rng(seed);
  let offset = [r() * 100, r() * 100];
  const base = [...offset];
  let lastDrawKey = null;

  // The warp is low-frequency, so the live ground renders at half display
  // resolution and stretches over the CSS-sized canvas. The fragment shader
  // costs ~80 hash calls per pixel, and at dpr-2 full resolution that is the
  // whole frame budget wherever WebGL rasterizes in software. Captures ask for
  // full quality first, so the shipped featured image is never the soft one.
  let full = false;
  let displayRes = [1, 1];
  function size() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    displayRes = [
      Math.max(1, canvas.offsetWidth * dpr),
      Math.max(1, canvas.offsetHeight * dpr),
    ];
    const scale = full ? dpr : Math.min(dpr, 1) * 0.5;
    canvas.width = Math.max(1, Math.round(canvas.offsetWidth * scale));
    canvas.height = Math.max(1, Math.round(canvas.offsetHeight * scale));
    gl.viewport(0, 0, canvas.width, canvas.height);
  }
  if (window.ResizeObserver) new ResizeObserver(size).observe(canvas);
  size();

  return {
    ok: true,
    /** Captures render the ground at full backing resolution; live does not. */
    setQuality(wantFull) {
      if (wantFull !== full) { full = wantFull; size(); }
    },
    /** `illuminate` nudges the warp centre off its base. Units are noise-domain
     *  units, and the caller has already smoothed them; see `pointer.js`. */
    setNudge(dx, dy) {
      offset = [base[0] + dx, base[1] + dy];
    },
    draw(t) {
      // The warp moves imperceptibly in 66ms and the grain reseeds at exactly
      // 15Hz, so drawing between grain ticks repaints an identical image.
      // Pointer nudges and resizes change the key and repaint immediately.
      const key =
        Math.floor(t * 15) + "|" + offset[0].toFixed(4) + "," + offset[1].toFixed(4) +
        "|" + canvas.width + "x" + canvas.height;
      if (key === lastDrawKey) return;
      lastDrawKey = key;
      gl.uniform1f(uTime, t);
      // Display resolution, not backing: u_res only sets the grain block size,
      // and the grain must not coarsen when the backing shrinks.
      gl.uniform2f(uRes, displayRes[0], displayRes[1]);
      gl.uniform2f(uOff, offset[0], offset[1]);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    },
  };
}
