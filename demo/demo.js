import { FaceLandmarker, FilesetResolver } from 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14';

const $ = (id) => document.getElementById(id);

// Theme toggle
$('theme-toggle').addEventListener('click', () => {
  const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  document.documentElement.dataset.theme = next;
});

// Demo slides controlled by Gaze Left / Right
const SLIDES = [
  {
    num: '01',
    title: 'Eye HCI · Iris Studio',
    body: 'Điều khiển máy tính hoàn toàn rảnh tay chỉ bằng webcam RGB tích hợp sẵn, không cần thiết bị hồng ngoại đắt tiền.',
  },
  {
    num: '02',
    title: '478 điểm mốc + 52 Blendshapes',
    body: 'MediaPipe FaceLandmarker chạy trực tiếp trên thiết bị của bạn, theo dõi chính xác 10 mốc mống mắt và độ mở từng mí mắt.',
  },
  {
    num: '03',
    title: 'Bù nghiêng đầu & Lọc mượt độc lập FPS',
    body: 'Chiếu tọa độ mống mắt lên trục nối hai đuôi mắt (33–263) và dùng bộ lọc mũ τ = 80 ms giúp tín hiệu mượt ở mọi tốc độ camera.',
  },
  {
    num: '04',
    title: 'Chống lệnh nhầm & Face ID 5 hướng',
    body: 'Bản Desktop tích hợp Face ID đa góc SFace 128-D giúp nhận đúng chủ hồ sơ, đồng thời lọc chớp mắt sinh lý bằng Hysteresis.',
  },
  {
    num: '05',
    title: 'Đôi mắt 3D WebGL & Kính mờ macOS',
    body: 'Phản hồi ánh nhìn trực quan 60 FPS bằng shader WebGL thuần, hỗ trợ cửa sổ nổi Liquid Glass và tùy biến phím tắt từng hồ sơ.',
  },
];

let slideIdx = 0;
let volume = 50;
let likes = 0;

function renderSlide(flash = false) {
  const s = SLIDES[slideIdx];
  $('slide-counter').textContent = `Slide ${slideIdx + 1} / ${SLIDES.length}`;
  const card = $('slide-content');
  card.innerHTML = `<div class="slide-num">${s.num}</div><h3>${s.title}</h3><p>${s.body}</p>`;
  if (flash) {
    card.classList.remove('flash');
    void card.offsetWidth;
    card.classList.add('flash');
    setTimeout(() => card.classList.remove('flash'), 260);
  }
  const dots = $('slide-dots');
  dots.replaceChildren(...SLIDES.map((_, i) => {
    const sp = document.createElement('span');
    sp.className = i === slideIdx ? 'active' : '';
    sp.onclick = () => { slideIdx = i; renderSlide(true); };
    return sp;
  }));
}
renderSlide(false);

function setVolume(delta) {
  volume = Math.max(0, Math.min(100, volume + delta));
  $('vol-value').textContent = `${volume}%`;
  $('vol-bar').style.width = `${volume}%`;
  beep(delta > 0 ? 640 : 420, 0.07);
}
$('vol-up-btn').onclick = () => setVolume(10);
$('vol-down-btn').onclick = () => setVolume(-10);

function triggerTargetClick() {
  likes += 1;
  $('like-count').textContent = `${likes} lượt`;
  const btn = $('demo-target-btn');
  btn.classList.add('triggered');
  $('target-btn-text').textContent = `Đã bấm chọn! (#${likes})`;
  beep(780, 0.09);
  setTimeout(() => btn.classList.remove('triggered'), 280);
}
$('demo-target-btn').onclick = triggerTargetClick;

function addLog(gesture, detail) {
  const ul = $('gesture-log');
  if (ul.firstElementChild?.classList.contains('empty')) ul.innerHTML = '';
  const li = document.createElement('li');
  const now = new Date().toLocaleTimeString('vi-VN', { hour12: false });
  li.innerHTML = `<span><strong>${gesture}</strong> · ${detail}</span><time>${now}</time>`;
  ul.prepend(li);
  while (ul.children.length > 12) ul.lastElementChild.remove();
}
$('clear-log').onclick = () => {
  $('gesture-log').innerHTML = '<li class="empty">Đã xóa lịch sử cử chỉ.</li>';
};

// Soft Web Audio feedback
let audioCtx = null;
function beep(freq = 540, dur = 0.08) {
  try {
    audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
    const osc = audioCtx.createOscillator();
    const gain = audioCtx.createGain();
    osc.type = 'sine';
    osc.frequency.value = freq;
    gain.gain.setValueAtTime(0.06, audioCtx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, audioCtx.currentTime + dur);
    osc.connect(gain);
    gain.connect(audioCtx.destination);
    osc.start();
    osc.stop(audioCtx.currentTime + dur);
  } catch (_) {}
}

// =========================================================================
// WebGL 3D Eyes Renderer (exact Iris Studio GLSL shader)
// =========================================================================
const eyeState = { live: false, x: 0, y: 0, left: 1, right: 1 };
(function initWebGLEyes() {
  const canvas = $('eyes');
  const gl = canvas.getContext('webgl', { alpha: true, antialias: true, premultipliedAlpha: false });
  if (!gl) return;
  const vs = `attribute vec2 pos;void main(){gl_Position=vec4(pos,0.,1.);}`;
  const fs = `precision highp float;
  uniform vec2 resolution;uniform vec2 gaze;uniform vec2 openness;
  vec3 shadeEye(vec3 n,vec3 local,float opening){
    float yaw=gaze.x*.50;float pitch=gaze.y*.38;
    vec3 r=vec3(cos(yaw)*n.x-sin(yaw)*n.z,n.y,sin(yaw)*n.x+cos(yaw)*n.z);
    r=vec3(r.x,cos(pitch)*r.y+sin(pitch)*r.z,-sin(pitch)*r.y+cos(pitch)*r.z);
    float rad=length(r.xy);float angle=atan(r.y,r.x);
    vec3 col=vec3(.91,.95,.93);
    float fiber=sin(angle*73.+rad*50.)*.5+sin(angle*131.-rad*30.)*.3;
    vec3 iris=mix(vec3(.10,.26,.24),vec3(.36,.61,.49),smoothstep(.07,.32,rad));
    iris+=fiber*.055;
    iris*=1.-.5*smoothstep(.29,.35,rad);
    if(r.z>0.){
      col=mix(col,iris,1.-smoothstep(.338,.353,rad));
      col=mix(col,vec3(.012,.033,.034),1.-smoothstep(.105,.12,rad));
    }
    float light=.56+.44*max(0.,dot(n,normalize(vec3(-.5,.8,1.4))));
    col*=light;
    col+=vec3(1.)*pow(max(0.,dot(n,normalize(vec3(-.3,.48,1.)))),95.)*.9;
    col+=vec3(.65,.85,.78)*pow(max(0.,dot(n,normalize(vec3(.5,-.3,1.)))),50.)*.15;
    float lid=abs(local.y+.015)-opening*.64;
    float skin=smoothstep(-.025,.025,lid);
    vec3 lidColor=vec3(.64,.76,.70)*(.67+.33*max(0.,dot(n,normalize(vec3(-.4,.9,1.)))));
    lidColor+=vec3(.08)*pow(max(0.,n.z),12.);
    col=mix(col,lidColor,skin);
    float seam=(1.-smoothstep(.006,.021,abs(local.y+.015)))*(1.-smoothstep(.01,.14,opening));
    col=mix(col,vec3(.30,.45,.39),seam*.6);
    return col;
  }
  void main(){
    vec2 uv=(gl_FragCoord.xy*2.-resolution)/resolution.y;
    uv*=1.9;
    vec3 ro=vec3(uv,4.);vec3 rd=vec3(0.,0.,-1.);
    vec3 color=vec3(0.);float alpha=0.;
    for(int i=0;i<2;i++){
      float cx=i==0?-.94:.94;
      vec3 center=vec3(cx,.16,0.);vec3 oc=ro-center;
      float radius=.77;float b=dot(oc,rd);float c=dot(oc,oc)-radius*radius;float disc=b*b-c;
      if(disc>0.){float t=-b-sqrt(disc);vec3 local=ro+t*rd-center;vec3 n=local/radius;
        color=shadeEye(n,local,i==0?openness.x:openness.y);alpha=smoothstep(0.,.015,disc);
      }else if(alpha==0.){
        vec2 shadow=(uv-vec2(cx,-.74))/vec2(.8,.13);
        float a=exp(-dot(shadow,shadow)*2.)*.10;
        if(a>alpha){color=vec3(.19,.35,.29);alpha=a;}
      }
    }
    gl_FragColor=vec4(color,alpha);
  }`;
  function compile(type, src) {
    const s = gl.createShader(type);
    gl.shaderSource(s, src);
    gl.compileShader(s);
    return s;
  }
  const prog = gl.createProgram();
  gl.attachShader(prog, compile(gl.VERTEX_SHADER, vs));
  gl.attachShader(prog, compile(gl.FRAGMENT_SHADER, fs));
  gl.linkProgram(prog);
  gl.useProgram(prog);
  const buf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buf);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1]), gl.STATIC_DRAW);
  const loc = gl.getAttribLocation(prog, 'pos');
  gl.enableVertexAttribArray(loc);
  gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  const resLoc = gl.getUniformLocation(prog, 'resolution');
  const gazeLoc = gl.getUniformLocation(prog, 'gaze');
  const openLoc = gl.getUniformLocation(prog, 'openness');
  let x = 0, y = 0, lo = 1, ro = 1, prev = performance.now();
  function draw(now) {
    const rect = canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(1, Math.round(rect.width * dpr));
    const h = Math.max(1, Math.round(rect.height * dpr));
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
      gl.viewport(0, 0, w, h);
    }
    const a = 1 - Math.exp(-(now - prev) / 45);
    prev = now;
    x += ((eyeState.live ? eyeState.x : 0) - x) * a;
    y += ((eyeState.live ? eyeState.y : 0) - y) * a;
    lo += ((eyeState.live ? eyeState.left : 1) - lo) * a;
    ro += ((eyeState.live ? eyeState.right : 1) - ro) * a;
    gl.uniform2f(resLoc, w, h);
    gl.uniform2f(gazeLoc, x, y);
    gl.uniform2f(openLoc, lo, ro);
    gl.drawArrays(gl.TRIANGLES, 0, 6);
    requestAnimationFrame(draw);
  }
  requestAnimationFrame(draw);
})();

// =========================================================================
// MediaPipe FaceLandmarker + Roll-Compensated Gaze & Gesture FSM
// =========================================================================
let landmarker = null;
let stream = null;
let running = false;
let rafId = 0;

let sensitivity = 1.05;
$('sensitivity').addEventListener('input', (e) => {
  sensitivity = parseFloat(e.target.value);
  $('sens-val').textContent = `${Math.round(sensitivity * 100)}%`;
});

// Center calibration baseline
let centerX = 0.5, centerY = 0.48;
let calibrating = false;
let calSamples = [];
let calEndAt = 0;

// Smoothed state & FSM
let sx = 0, sy = 0, sLeft = 1, sRight = 1;
let lastTs = 0, fpsCount = 0, fpsStart = 0;
let activeDir = 'THANG', dwellStart = 0, dirArmed = true, lastTriggerAt = 0;
let bothClosedAt = 0, leftClosedAt = 0, rightClosedAt = 0;

function dist(a, b) {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

function extractGazeAndEyes(lm, blendshapes) {
  // Mirror horizontally to match mirrored webcam view
  const p = (i) => ({ x: 1 - lm[i].x, y: lm[i].y });
  // Head roll axis across outer eye corners (33 and 263)
  const cL = p(263), cR = p(33);
  const dx = cR.x - cL.x, dy = cR.y - cL.y;
  const roll = Math.atan2(dy, dx);
  const cosR = Math.cos(-roll), sinR = Math.sin(-roll);
  const rot = (pt) => ({ x: pt.x * cosR - pt.y * sinR, y: pt.x * sinR + pt.y * cosR });

  // Viewer's left eye (anatomical right: corners 362..263, iris 473) & viewer's right eye (corners 33..133, iris 468)
  function eyeRatio(outerIdx, innerIdx, topIdx, botIdx, irisIdx) {
    const o = rot(p(outerIdx)), i = rot(p(innerIdx));
    const t = rot(p(topIdx)), b = rot(p(botIdx));
    const ir = rot(p(irisIdx));
    const minX = Math.min(o.x, i.x), maxX = Math.max(o.x, i.x);
    const w = Math.max(1e-4, maxX - minX);
    const rx = (ir.x - minX) / w;
    const midY = (t.y + b.y) * 0.5;
    const ry = (ir.y - midY) / w;
    return { rx, ry };
  }

  const leftEye = eyeRatio(263, 362, 386, 374, 473);
  const rightEye = eyeRatio(33, 133, 159, 145, 468);
  const gx = (leftEye.rx + rightEye.rx) * 0.5;
  const gy = (leftEye.ry + rightEye.ry) * 0.5;

  // Blendshape blink scores (0 open .. 1 closed)
  let blinkL = 0, blinkR = 0;
  if (blendshapes && blendshapes.length) {
    for (const c of blendshapes[0].categories) {
      if (c.categoryName === 'eyeBlinkRight') blinkL = c.score; // mirrored
      if (c.categoryName === 'eyeBlinkLeft') blinkR = c.score;
    }
  }
  const openL = Math.max(0, Math.min(1, 1 - blinkL * 1.15));
  const openR = Math.max(0, Math.min(1, 1 - blinkR * 1.15));
  return { gx, gy, openL, openR };
}

function drawTrackingBox(ctx, w, h, faces) {
  ctx.clearRect(0, 0, w, h);
  const multi = faces.length > 1;
  for (const lm of faces) {
    let minX = 1, maxX = 0, minY = 1, maxY = 0;
    for (const pt of lm) {
      const mx = 1 - pt.x;
      if (mx < minX) minX = mx;
      if (mx > maxX) maxX = mx;
      if (pt.y < minY) minY = pt.y;
      if (pt.y > maxY) maxY = pt.y;
    }
    const padX = (maxX - minX) * 0.12;
    const padY = (maxY - minY) * 0.12;
    const x1 = Math.max(8, (minX - padX) * w);
    const y1 = Math.max(8, (minY - padY) * h);
    const x2 = Math.min(w - 8, (maxX + padX) * w);
    const y2 = Math.min(h - 8, (maxY + padY) * h);
    const bw = x2 - x1, bh = y2 - y1;
    const corner = Math.max(14, Math.min(28, bw * 0.16));

    const color = multi ? '#ef4444' : calibrating ? '#f59e0b' : '#10b981';
    ctx.strokeStyle = color;
    ctx.lineWidth = 3;
    ctx.lineCap = 'round';
    ctx.beginPath();
    // TL
    ctx.moveTo(x1, y1 + corner); ctx.lineTo(x1, y1); ctx.lineTo(x1 + corner, y1);
    // TR
    ctx.moveTo(x2 - corner, y1); ctx.lineTo(x2, y1); ctx.lineTo(x2, y1 + corner);
    // BL
    ctx.moveTo(x1, y2 - corner); ctx.lineTo(x1, y2); ctx.lineTo(x1 + corner, y2);
    // BR
    ctx.moveTo(x2 - corner, y2); ctx.lineTo(x2, y2); ctx.lineTo(x2, y2 - corner);
    ctx.stroke();

    // Label pill
    const label = multi ? '2+ FACES' : calibrating ? 'CALIBRATING…' : 'TRACKING OK';
    ctx.font = '600 11px -apple-system, sans-serif';
    const tw = ctx.measureText(label).width + 14;
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.roundRect(x1, Math.max(6, y1 - 24), tw, 20, 6);
    ctx.fill();
    ctx.fillStyle = '#fff';
    ctx.fillText(label, x1 + 7, Math.max(20, y1 - 10));
  }
}

function handleGesture(code) {
  if (code === 'NEXT') {
    slideIdx = (slideIdx + 1) % SLIDES.length;
    renderSlide(true);
    beep(580, 0.06);
    addLog('Liếc phải', `Chuyển sang Slide ${slideIdx + 1}`);
  } else if (code === 'PREV') {
    slideIdx = (slideIdx - 1 + SLIDES.length) % SLIDES.length;
    renderSlide(true);
    beep(500, 0.06);
    addLog('Liếc trái', `Quay lại Slide ${slideIdx + 1}`);
  } else if (code === 'UP') {
    setVolume(10);
    addLog('Liếc lên', `Tăng âm lượng → ${volume}%`);
  } else if (code === 'DOWN') {
    setVolume(-10);
    addLog('Liếc xuống', `Giảm âm lượng → ${volume}%`);
  } else if (code === 'SELECT') {
    triggerTargetClick();
    addLog('Nháy hai mắt', `Bấm chọn (#${likes})`);
  } else if (code === 'WINK_RIGHT') {
    setVolume(10);
    addLog('Nháy mắt phải', `Tăng âm lượng → ${volume}%`);
  } else if (code === 'WINK_LEFT') {
    setVolume(-10);
    addLog('Nháy mắt trái', `Giảm âm lượng → ${volume}%`);
  }
}

function processFrame(now) {
  if (!running) return;
  const video = $('video');
  const overlay = $('overlay');
  if (video.readyState >= 2 && landmarker) {
    if (overlay.width !== video.videoWidth || overlay.height !== video.videoHeight) {
      overlay.width = video.videoWidth;
      overlay.height = video.videoHeight;
    }
    const res = landmarker.detectForVideo(video, now);
    const faces = res.faceLandmarks || [];
    const ctx = overlay.getContext('2d');
    drawTrackingBox(ctx, overlay.width, overlay.height, faces);

    // FPS counter
    fpsCount += 1;
    if (!fpsStart) fpsStart = now;
    if (now - fpsStart >= 600) {
      $('m-fps').textContent = Math.round((fpsCount * 1000) / (now - fpsStart));
      fpsCount = 0;
      fpsStart = now;
    }

    const dt = lastTs ? Math.min(0.15, (now - lastTs) / 1000) : 0.033;
    lastTs = now;
    const alpha = 1 - Math.exp(-dt / 0.08);

    if (faces.length === 1) {
      const { gx, gy, openL, openR } = extractGazeAndEyes(faces[0], res.faceBlendshapes);
      if (calibrating) {
        calSamples.push({ gx, gy });
        const leftMs = Math.max(0, Math.round(calEndAt - now));
        $('notice').textContent = `Đang hiệu chuẩn tâm — vui lòng nhìn thẳng (${(leftMs / 1000).toFixed(1)}s)…`;
        if (now >= calEndAt && calSamples.length > 0) {
          centerX = calSamples.reduce((a, b) => a + b.gx, 0) / calSamples.length;
          centerY = calSamples.reduce((a, b) => a + b.gy, 0) / calSamples.length;
          calibrating = false;
          calSamples = [];
          beep(720, 0.1);
          $('notice').textContent = 'Đã hiệu chuẩn tâm! Hãy thử liếc trái/phải để chuyển slide, liếc lên/xuống hoặc nháy mắt để điều khiển.';
        }
      }

      // Normalize relative to calibrated center
      const nx = Math.max(-1.2, Math.min(1.2, ((gx - centerX) / 0.075) * sensitivity));
      const ny = Math.max(-1.2, Math.min(1.2, ((gy - centerY) / 0.048) * sensitivity));
      sx += (nx - sx) * alpha;
      sy += (ny - sy) * alpha;
      sLeft += (openL - sLeft) * alpha;
      sRight += (openR - sRight) * alpha;

      eyeState.live = true;
      eyeState.x = sx;
      eyeState.y = -sy;
      eyeState.left = sLeft;
      eyeState.right = sRight;

      $('m-left').style.width = `${Math.round(sLeft * 100)}%`;
      $('m-right').style.width = `${Math.round(sRight * 100)}%`;
      $('status-pill').textContent = calibrating ? 'Đang hiệu chuẩn…' : 'Đang nhận lệnh';
      $('status-pill').className = calibrating ? 'pill warn' : 'pill ok';

      if (!calibrating) {
        // Eye blink / wink detection
        const lClosed = sLeft < 0.36;
        const rClosed = sRight < 0.36;
        const eyeLabel = lClosed && rClosed ? 'Nhắm cả hai mắt' : lClosed ? 'Nháy mắt trái' : rClosed ? 'Nháy mắt phải' : 'Mở hai mắt';
        $('eye-badge').textContent = eyeLabel;

        const cooldownOk = now - lastTriggerAt > 480;
        if (lClosed && rClosed) {
          if (!bothClosedAt) bothClosedAt = now;
          leftClosedAt = 0; rightClosedAt = 0;
        } else {
          if (bothClosedAt) {
            const dur = now - bothClosedAt;
            bothClosedAt = 0;
            if (dur >= 210 && dur <= 650 && cooldownOk) {
              lastTriggerAt = now;
              handleGesture('SELECT');
            }
          }
          if (lClosed && !rClosed) {
            if (!leftClosedAt) leftClosedAt = now;
          } else if (leftClosedAt) {
            const dur = now - leftClosedAt;
            leftClosedAt = 0;
            if (dur >= 140 && dur <= 700 && cooldownOk) {
              lastTriggerAt = now;
              handleGesture('WINK_LEFT');
            }
          }
          if (rClosed && !lClosed) {
            if (!rightClosedAt) rightClosedAt = now;
          } else if (rightClosedAt) {
            const dur = now - rightClosedAt;
            rightClosedAt = 0;
            if (dur >= 140 && dur <= 700 && cooldownOk) {
              lastTriggerAt = now;
              handleGesture('WINK_RIGHT');
            }
          }
        }

        // Direction FSM with dwell (380 ms) & re-arm
        let dir = 'THANG';
        if (!lClosed && !rClosed) {
          if (Math.abs(sx) >= Math.abs(sy)) {
            if (sx > 0.68) dir = 'PHAI';
            else if (sx < -0.68) dir = 'TRAI';
          } else {
            if (sy < -0.72) dir = 'LEN';
            else if (sy > 0.72) dir = 'XUONG';
          }
        }
        const dirNames = { THANG: 'Nhìn thẳng', TRAI: 'Liếc trái', PHAI: 'Liếc phải', LEN: 'Liếc lên', XUONG: 'Liếc xuống' };
        $('gaze-badge').textContent = dirNames[dir];

        if (dir === 'THANG') {
          activeDir = 'THANG';
          dwellStart = 0;
          dirArmed = true;
          $('dwell-bar').style.width = '0%';
        } else {
          if (dir !== activeDir) {
            activeDir = dir;
            dwellStart = now;
          }
          if (dirArmed && dwellStart) {
            const prog = Math.min(1, (now - dwellStart) / 380);
            $('dwell-bar').style.width = `${Math.round(prog * 100)}%`;
            if (prog >= 1 && now - lastTriggerAt > 450) {
              dirArmed = false;
              lastTriggerAt = now;
              $('dwell-bar').style.width = '0%';
              const map = { PHAI: 'NEXT', TRAI: 'PREV', LEN: 'UP', XUONG: 'DOWN' };
              handleGesture(map[dir]);
            }
          }
        }
      }
    } else if (faces.length > 1) {
      eyeState.live = false;
      $('status-pill').textContent = 'Phát hiện 2+ người — tạm khóa lệnh';
      $('status-pill').className = 'pill warn';
      $('dwell-bar').style.width = '0%';
    } else {
      eyeState.live = false;
      $('status-pill').textContent = 'Không thấy khuôn mặt';
      $('status-pill').className = 'pill idle';
      $('dwell-bar').style.width = '0%';
    }
  }
  rafId = requestAnimationFrame(processFrame);
}

async function ensureLandmarker() {
  if (landmarker) return landmarker;
  $('notice').textContent = 'Đang tải mô hình MediaPipe FaceLandmarker vào trình duyệt (lần đầu mất ~2–3 giây)…';
  const vision = await FilesetResolver.forVisionTasks(
    'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm'
  );
  landmarker = await FaceLandmarker.createFromOptions(vision, {
    baseOptions: {
      modelAssetPath:
        'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task',
      delegate: 'GPU',
    },
    outputFaceBlendshapes: true,
    runningMode: 'VIDEO',
    numFaces: 2,
  });
  return landmarker;
}

$('btn-start').onclick = async () => {
  $('btn-start').disabled = true;
  $('status-pill').textContent = 'Đang khởi động…';
  $('status-pill').className = 'pill warn';
  try {
    await ensureLandmarker();
    stream = await navigator.mediaDevices.getUserMedia({
      video: { width: { ideal: 640 }, height: { ideal: 360 }, facingMode: 'user' },
      audio: false,
    });
    const video = $('video');
    video.srcObject = stream;
    await video.play();
    $('cam-placeholder').hidden = true;
    running = true;
    $('btn-stop').disabled = false;
    $('btn-calibrate').disabled = false;
    // Auto center-calibrate for 1.0s on first start
    calibrating = true;
    calSamples = [];
    calEndAt = performance.now() + 1000;
    rafId = requestAnimationFrame(processFrame);
  } catch (err) {
    $('btn-start').disabled = false;
    $('status-pill').textContent = 'Lỗi camera';
    $('status-pill').className = 'pill warn';
    $('notice').textContent = `Không mở được camera hoặc mô hình: ${err.message}. Hãy cấp quyền Camera cho trình duyệt.`;
  }
};

$('btn-stop').onclick = () => {
  running = false;
  cancelAnimationFrame(rafId);
  if (stream) {
    stream.getTracks().forEach((t) => t.stop());
    stream = null;
  }
  $('video').srcObject = null;
  const ctx = $('overlay').getContext('2d');
  ctx.clearRect(0, 0, $('overlay').width, $('overlay').height);
  $('cam-placeholder').hidden = false;
  eyeState.live = false;
  $('btn-start').disabled = false;
  $('btn-stop').disabled = true;
  $('btn-calibrate').disabled = true;
  $('status-pill').textContent = 'Camera đã tắt';
  $('status-pill').className = 'pill idle';
  $('m-fps').textContent = '--';
  $('dwell-bar').style.width = '0%';
};

$('btn-calibrate').onclick = () => {
  if (!running) return;
  calibrating = true;
  calSamples = [];
  calEndAt = performance.now() + 1000;
};
