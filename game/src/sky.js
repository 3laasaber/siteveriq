// Sun, moon, clouds, fog and the light they throw.
import * as THREE from "three";
import { U, M } from "./kit.js";
import { clamp, lerp, smooth } from "./world.js";
const C = h => new THREE.Color(h);
const KEY = [ // hour, zenith, horizon, sunlight, sun power, sky power
  [0, "#050a1c", "#15223f", "#8fb0ff", .7, .5], [4.6, "#0a1430", "#33405f", "#8fb0ff", .65, .48], [5.7, "#2b4377", "#f08a5a", "#ff9a5c", 1, .5], [6.7, "#4f86c6", "#ffd0a0", "#ffc184", 2.7, .78], [9, "#3f86d6", "#cfe2ee", "#fff0d8", 3.7, 1], [13, "#2f78d0", "#c5dcea", "#fff8ea", 4, 1], [16, "#3d80cc", "#ecdcb9", "#ffe6bd", 3.7, 1], [17.5, "#4a6fae", "#ffbe7c", "#ffb064", 3.1, .85], [18.4, "#41457f", "#f0a078", "#ff9a66", 1.7, .6], [19.3, "#1a2850", "#58586f", "#8f9fe8", .65, .55], [20.5, "#060c22", "#1a2747", "#8fb0ff", .7, .5], [24, "#050a1c", "#15223f", "#8fb0ff", .7, .5]].map(k => [k[0], C(k[1]), C(k[2]), C(k[3]), k[4], k[5]]);
export class Sky {
  constructor(scene, renderer, q) {
    Object.assign(this, { scene, renderer, q }); this.rain = 0; this.envAt = -99;
    this.u = { top: { value: C("#3f86d6") }, hor: { value: C("#cfe2ee") }, sun: { value: new THREE.Vector3(0, 1, 0) }, sunC: { value: C("#fff") }, t: U.time, night: U.night, cloud: { value: .42 }, env: { value: 0 } };
    const mat = new THREE.ShaderMaterial({ uniforms: this.u, side: THREE.BackSide, depthWrite: false, depthTest: false, fog: false, vertexShader: "varying vec3 d;void main(){d=position;vec4 p=projectionMatrix*mat4(mat3(modelViewMatrix))*vec4(position,1.);gl_Position=p.xyww;}", fragmentShader: `varying vec3 d;uniform vec3 top,hor,sun,sunC;uniform float t,night,cloud,env;
float h(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}float fb(vec2 p){float a=.5,s=0.;for(int i=0;i<5;i++){s+=a*n(p);p=p*2.07+11.;a*=.5;}return s;}
void main(){vec3 v=normalize(d);float y=max(v.y,0.),s=max(dot(v,sun),0.);vec3 c=mix(hor,top,pow(smoothstep(0.,.72,y),.62));float low=1.-smoothstep(0.,.5,abs(sun.y));c+=sunC*(pow(s,6.)*.28*low+pow(s,42.)*.3+pow(s,900.)*1.4)*(1.-night*.85);
if(env<.5){float disc=smoothstep(.99965,.9998,s);c+=sunC*disc*mix(14.,1.6,night);if(night>.05&&v.y>0.){vec2 q=v.xz/(v.y+.35)*150.;vec2 g=floor(q);float r=h(g);float st=step(.985,r)*smoothstep(.42,.05,length(fract(q)-.5))*(.55+.45*sin(t*2.+r*80.));c+=st*night*smoothstep(0.,.25,v.y)*.9;}}
if(v.y>.015){vec2 p=v.xz/(v.y+.12)*1.35+t*.0035;float k=fb(p*1.5),k2=fb(p*1.5+sun.xz*.16);float a=smoothstep(1.-cloud,1.28-cloud*.6,k+.22)*smoothstep(.015,.2,v.y);vec3 cc=mix(hor*1.03+sunC*.12,top*.55+hor*.3,smoothstep(.3,.85,k2));cc+=sunC*pow(s,5.)*.35;c=mix(c,cc,a*.88);}
if(v.y<0.)c=mix(hor,hor*.55,smoothstep(0.,-.35,v.y));gl_FragColor=vec4(c,1.);
#include <tonemapping_fragment>
#include <colorspace_fragment>
}` }); mat.toneMapped = true;
    this.dome = new THREE.Mesh(new THREE.SphereGeometry(10, 32, 20), mat); this.dome.frustumCulled = false; this.dome.renderOrder = -10; scene.add(this.dome);
    this.envScene = new THREE.Scene(); this.envScene.add(new THREE.Mesh(this.dome.geometry, mat)); this.pm = new THREE.PMREMGenerator(renderer);
    const L = this.light = new THREE.DirectionalLight(0xffffff, 3); L.castShadow = q > 0 || true; L.shadow.mapSize.setScalar([1024, 2048, 4096][q]); const R = [55, 85, 120][q], k = L.shadow.camera; k.left = k.bottom = -R; k.right = k.top = R; k.near = 10; k.far = 900; L.shadow.bias = -.0004; L.shadow.normalBias = .12; L.shadow.intensity = .92; scene.add(L, L.target); this.R = R;
    this.hemi = new THREE.HemisphereLight(0xffffff, 0xb08a5a, .5); scene.add(this.hemi); scene.fog = new THREE.Fog(0xffffff, 200, 3000);
    const n = [700, 1400, 2600][q], p = new Float32Array(n * 6); for (let i = 0; i < n; i++) { const x = (Math.random() - .5) * 50, y = Math.random() * 24, z = (Math.random() - .5) * 50; p.set([x, y, z, x + .05, y + .75, z], i * 6); } const rg = new THREE.BufferGeometry(); rg.setAttribute("position", new THREE.BufferAttribute(p, 3)); this.drops = new THREE.LineSegments(rg, new THREE.LineBasicMaterial({ color: "#cfe0ee", transparent: true, opacity: .36, fog: false })); this.drops.frustumCulled = false; this.drops.visible = false; scene.add(this.drops);
  }
  update(hour, cam, focus, dt, raining, view) {
    let i = 1; while (i < KEY.length - 1 && KEY[i][0] < hour) i++; const a = KEY[i - 1], b = KEY[i], t = clamp((hour - a[0]) / (b[0] - a[0]), 0, 1); this.rain = lerp(this.rain, raining ? 1 : 0, 1 - Math.exp(-dt * .5)); const r = this.rain, grey = C("#8b98a3");
    const day = hour > 5.55 && hour < 18.95, ang = day ? (hour - 5.55) / 13.4 * Math.PI : ((hour + 24 - 18.95) % 24) / 10.6 * Math.PI, S = this.u.sun.value.set(Math.cos(ang) * .92, Math.max(Math.sin(ang), .03), Math.sin(ang) * .46 + .16).normalize();
    const nt = U.night.value = Math.max(smooth(17.9, 19.3, hour), 1 - smooth(5, 6.3, hour)), dim = (1 - nt * .85); this.u.top.value.copy(a[1]).lerp(b[1], t).lerp(grey.clone().multiplyScalar(.55 * dim), r * .75); this.u.hor.value.copy(a[2]).lerp(b[2], t).lerp(grey.clone().multiplyScalar(dim), r * .75); this.u.sunC.value.copy(a[3]).lerp(b[3], t).multiplyScalar(1 - r * .7); this.u.cloud.value = lerp(.43, .9, r);
    const swap = Math.min(smooth(5.55, 5.9, hour) + 1 - smooth(5.1, 5.55, hour), 1) * Math.min(smooth(18.95, 19.4, hour) + 1 - smooth(18.5, 18.95, hour), 1); this.light.color.copy(a[3]).lerp(b[3], t); this.light.intensity = lerp(a[4], b[4], t) * (1 - r * .75) * lerp(.15, 1, swap); this.hemi.intensity = lerp(a[5], b[5], t) * .95; this.hemi.color.copy(this.u.top.value).lerp(C("#ffffff"), .45); this.hemi.groundColor.copy(this.u.hor.value).multiplyScalar(.55);
    const g = this.R * 2 / this.light.shadow.mapSize.x * 4, fx = Math.round(focus.x / g) * g, fz = Math.round(focus.z / g) * g; this.light.target.position.set(fx, focus.y, fz); this.light.position.copy(S).multiplyScalar(420).add(this.light.target.position);
    const f = this.scene.fog; f.color.copy(this.u.hor.value).lerp(this.u.top.value, .12); f.near = lerp(view * .1, 20, r); f.far = lerp(view * 1.12, view * .5, r); U.wet.value = clamp(r * 1.3 - .15, 0, 1);
    this.scene.environmentIntensity = lerp(a[5], b[5], t) * .95; const key = hour + r * 3; if (Math.abs(key - this.envAt) > .22) { this.envAt = key; this.u.env.value = 1; const old = this.rt; this.rt = this.pm.fromScene(this.envScene, 0, .1, 100); this.u.env.value = 0; this.scene.environment = this.rt.texture; old?.dispose(); }
    this.drops.visible = r > .1; if (this.drops.visible) { this.drops.position.set(cam.x, cam.y - 10 - (performance.now() * .022 % 12) + 6, cam.z); this.drops.material.opacity = r * .36; }
  }
}
