/**
 * Munich Christmas Snow Globe — WebAR Controller
 * Handles cross-platform AR launch (iOS/iPadOS/visionOS Quick Look + Android Scene Viewer with spatial sound),
 * Web Audio API spatialized Christmas music playback, animation replay, QR sharing modal, and snowfall backdrop.
 */
(function () {
  'use strict';

  const ASSETS = {
    glb: 'assets/munich-snowglobe.glb',
    usdz: 'assets/munich-snowglobe.usdz',
    audio: 'assets/christmas_loop.mp3',
  };

  const AR_TITLE = 'Munich Christmas Snow Globe';

  // DOM references
  const viewer = document.getElementById('globe-viewer');
  const quickLookAnchor = document.getElementById('quicklook-anchor');
  const progressWrap = document.getElementById('progress-wrap');
  const progressFill = document.getElementById('progress-fill');
  const progressLabel = document.getElementById('progress-label');
  const statusToast = document.getElementById('status-toast');
  const platformLabel = document.getElementById('platform-label');
  const compatNote = document.getElementById('compat-note');

  const btnAR = document.getElementById('btn-ar');
  const btnARLabel = document.getElementById('btn-ar-label');
  const btnReplay = document.getElementById('btn-replay');
  const btnMusic = document.getElementById('btn-music');
  const btnMusicLabel = document.getElementById('btn-music-label');
  const btnShare = document.getElementById('btn-share');

  const qrDialog = document.getElementById('qr-dialog');
  const qrDialogDesc = document.getElementById('qr-dialog-desc');
  const qrContainer = document.getElementById('qr-container');
  const qrUrlDisplay = document.getElementById('qr-url-display');
  const btnCloseQR = document.getElementById('btn-close-qr');
  const btnCopyLink = document.getElementById('btn-copy-link');
  const btnNativeShare = document.getElementById('btn-native-share');

  let toastTimer = null;

  function showToast(message, durationMs = 3400) {
    if (!statusToast) return;
    statusToast.textContent = message;
    statusToast.classList.add('visible');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      statusToast.classList.remove('visible');
    }, durationMs);
  }

  /* ------------------------------------------------------------------------
     1. Platform Detection (iPhone, iPad, Apple Vision Pro, Android, Desktop)
     ------------------------------------------------------------------------ */
  function detectPlatform() {
    const ua = navigator.userAgent || '';
    const isAndroid = /Android/i.test(ua);
    const isIOSClassic = /iPhone|iPad|iPod/i.test(ua);
    const isTouchMac = navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1;

    // visionOS Safari reports Macintosh UA; check for AppleVision, rel="ar" support, or WebXR spatial cues
    const testLink = document.createElement('a');
    const supportsQuickLook = Boolean(testLink.relList && testLink.relList.supports && testLink.relList.supports('ar'));
    const isVisionOS =
      /VisionOS|AppleVision/i.test(ua) ||
      (/Macintosh/i.test(ua) && !isTouchMac && supportsQuickLook && /Safari/i.test(ua) && !/Chrome|Edg/i.test(ua));

    const isAppleAR = isIOSClassic || isTouchMac || isVisionOS || supportsQuickLook;

    return {
      isAndroid,
      isVisionOS,
      isIOS: isIOSClassic || isTouchMac,
      isAppleAR,
      supportsQuickLook,
      isMobileAR: isAndroid || isAppleAR,
    };
  }

  const platform = detectPlatform();

  function updatePlatformBadges() {
    if (platform.isVisionOS) {
      platformLabel.textContent = 'Apple Vision Pro · AR Quick Look Ready';
      compatNote.textContent = 'Tap "Place Present in AR" to open in Spatial AR Quick Look with embedded music';
    } else if (platform.isIOS) {
      platformLabel.textContent = 'iPhone / iPad · AR Quick Look Ready';
      compatNote.textContent = 'Tap "Place Present in AR" to unwrap on your table or floor with spatial audio';
    } else if (platform.isAndroid) {
      platformLabel.textContent = 'Android · Google Scene Viewer Ready';
      compatNote.textContent = 'Tap "Place Present in AR" to launch Google Scene Viewer with Christmas music';
    } else {
      platformLabel.textContent = 'Desktop Preview · Scan QR for AR';
      compatNote.textContent = 'Works on iPhone, iPad, Apple Vision Pro & Android — scan QR to view in AR';
    }
  }

  /* ------------------------------------------------------------------------
     2. Cross-Platform AR Launcher
     ------------------------------------------------------------------------ */
  function buildAndroidSceneViewerIntent() {
    const glbUrl = new URL(ASSETS.glb, window.location.href).href;
    const soundUrl = new URL(ASSETS.audio, window.location.href).href;
    const fallbackUrl = window.location.href;

    const params = [
      `file=${encodeURIComponent(glbUrl)}`,
      `mode=ar_preferred`,
      `title=${encodeURIComponent(AR_TITLE)}`,
      `sound=${encodeURIComponent(soundUrl)}`,
      `resizable=true`,
    ].join('&');

    return (
      `intent://arvr.google.com/scene-viewer/1.0?${params}` +
      `#Intent;scheme=https;package=com.google.android.googlequicksearchbox;` +
      `action=android.intent.action.VIEW;` +
      `S.browser_fallback_url=${encodeURIComponent(fallbackUrl)};end;`
    );
  }

  function launchAR() {
    // Pause web audio so it never overlaps with Scene Viewer sound= or USDZ SpatialAudio
    if (musicPlayer.isPlaying) {
      musicPlayer.stop();
    }

    if (platform.isAndroid) {
      const intentUrl = buildAndroidSceneViewerIntent();
      window.location.href = intentUrl;
      return;
    }

    if (platform.isAppleAR) {
      // On visionOS and iOS Safari, <a rel="ar"> launches AR Quick Look directly and reliably.
      // Prefer model-viewer.activateAR() if available, falling back to the rel="ar" anchor.
      if (viewer && viewer.canActivateAR && !platform.isVisionOS) {
        viewer.activateAR();
      } else if (quickLookAnchor) {
        quickLookAnchor.click();
      } else if (viewer && typeof viewer.activateAR === 'function') {
        viewer.activateAR();
      }
      return;
    }

    // Desktop fallback: open QR modal with tailored prompt
    openQRModal(
      'Scan this QR code with your iPhone, iPad, Apple Vision Pro, or Android phone to place the snow globe in your room in AR.'
    );
  }

  /* ------------------------------------------------------------------------
     3. Web Audio API Spatialized Christmas Music Player
     ------------------------------------------------------------------------ */
  class SpatialMusicPlayer {
    constructor(audioUrl) {
      this.audioUrl = audioUrl;
      this.ctx = null;
      this.buffer = null;
      this.source = null;
      this.masterGain = null;
      this.lfo = null;
      this.fallbackAudio = null;
      this.isPlaying = false;
      this.isLoading = false;
    }

    createHallImpulse(ctx, duration = 1.6, decay = 2.4) {
      const sampleRate = ctx.sampleRate;
      const length = Math.floor(sampleRate * duration);
      const impulse = ctx.createBuffer(2, length, sampleRate);
      for (let ch = 0; ch < 2; ch++) {
        const data = impulse.getChannelData(ch);
        for (let i = 0; i < length; i++) {
          const t = i / length;
          const env = Math.pow(1 - t, decay);
          // Soft warm noise with gentle high-frequency rolloff
          const n = (Math.random() * 2 - 1) * env;
          data[i] = i > 0 ? data[i - 1] * 0.35 + n * 0.65 : n;
        }
      }
      return impulse;
    }

    async ensureContext() {
      if (!this.ctx) {
        const AudioCtx = window.AudioContext || window.webkitAudioContext;
        if (!AudioCtx) return null;
        this.ctx = new AudioCtx();
      }
      if (this.ctx.state === 'suspended') {
        await this.ctx.resume();
      }
      return this.ctx;
    }

    async loadBuffer() {
      if (this.buffer) return this.buffer;
      const ctx = await this.ensureContext();
      if (!ctx) return null;
      const response = await fetch(this.audioUrl);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const arrayBuf = await response.arrayBuffer();
      this.buffer = await ctx.decodeAudioData(arrayBuf);
      return this.buffer;
    }

    async start() {
      if (this.isPlaying || this.isLoading) return;
      this.isLoading = true;
      btnMusicLabel.textContent = 'Loading…';

      try {
        const ctx = await this.ensureContext();
        const buffer = await this.loadBuffer();
        if (!ctx || !buffer) {
          throw new Error('Web Audio unavailable');
        }

        const src = ctx.createBufferSource();
        src.buffer = buffer;
        src.loop = true;

        // Warm low-shelf + gentle stereo movement
        const warmth = ctx.createBiquadFilter();
        warmth.type = 'lowshelf';
        warmth.frequency.value = 220;
        warmth.gain.value = 2.2;

        const dryGain = ctx.createGain();
        dryGain.gain.value = 0.82;

        const wetGain = ctx.createGain();
        wetGain.gain.value = 0.24;

        const convolver = ctx.createConvolver();
        convolver.buffer = this.createHallImpulse(ctx);

        const masterGain = ctx.createGain();
        const now = ctx.currentTime;
        masterGain.gain.setValueAtTime(0.0001, now);
        masterGain.gain.exponentialRampToValueAtTime(0.85, now + 0.45);

        // Subtle stereo spatialization LFO
        let outputNode = warmth;
        if (typeof ctx.createStereoPanner === 'function') {
          const panner = ctx.createStereoPanner();
          const lfo = ctx.createOscillator();
          const lfoDepth = ctx.createGain();
          lfo.type = 'sine';
          lfo.frequency.value = 0.08; // Gentle 12.5s orbit
          lfoDepth.gain.value = 0.16;
          lfo.connect(lfoDepth);
          lfoDepth.connect(panner.pan);
          lfo.start(now);
          warmth.connect(panner);
          outputNode = panner;
          this.lfo = lfo;
        }

        src.connect(warmth);
        outputNode.connect(dryGain);
        outputNode.connect(convolver);
        convolver.connect(wetGain);
        dryGain.connect(masterGain);
        wetGain.connect(masterGain);
        masterGain.connect(ctx.destination);

        src.start(now);

        this.source = src;
        this.masterGain = masterGain;
        this.isPlaying = true;
        this.updateUI();
      } catch (err) {
        // Fallback to HTMLAudioElement if Web Audio fetch/decode fails
        try {
          if (!this.fallbackAudio) {
            this.fallbackAudio = new Audio(this.audioUrl);
            this.fallbackAudio.loop = true;
          }
          await this.fallbackAudio.play();
          this.isPlaying = true;
          this.updateUI();
        } catch (fallbackErr) {
          showToast('Christmas music track is still being prepared.');
          this.isPlaying = false;
          this.updateUI();
        }
      } finally {
        this.isLoading = false;
      }
    }

    stop() {
      if (!this.isPlaying) return;
      if (this.ctx && this.masterGain && this.source) {
        const now = this.ctx.currentTime;
        const srcRef = this.source;
        const lfoRef = this.lfo;
        this.masterGain.gain.cancelScheduledValues(now);
        this.masterGain.gain.setValueAtTime(Math.max(this.masterGain.gain.value, 0.001), now);
        this.masterGain.gain.exponentialRampToValueAtTime(0.0001, now + 0.25);
        setTimeout(() => {
          try { srcRef.stop(); } catch (_) {}
          try { if (lfoRef) lfoRef.stop(); } catch (_) {}
        }, 280);
        this.source = null;
        this.lfo = null;
      }
      if (this.fallbackAudio) {
        this.fallbackAudio.pause();
      }
      this.isPlaying = false;
      this.updateUI();
    }

    toggle() {
      if (this.isPlaying) {
        this.stop();
      } else {
        this.start();
      }
    }

    updateUI() {
      btnMusic.setAttribute('aria-pressed', String(this.isPlaying));
      btnMusicLabel.textContent = this.isPlaying ? 'Music On' : 'Music Off';
    }
  }

  const musicPlayer = new SpatialMusicPlayer(ASSETS.audio);

  /* ------------------------------------------------------------------------
     4. Model-Viewer Events & Replay Unwrap
     ------------------------------------------------------------------------ */
  if (viewer) {
    viewer.addEventListener('progress', (event) => {
      const pct = Math.round((event.detail.totalProgress || 0) * 100);
      if (progressFill) progressFill.style.width = `${pct}%`;
      if (progressLabel) {
        progressLabel.textContent = pct >= 100
          ? 'Unwrapping your snow globe…'
          : `Preparing your Christmas present… ${pct}%`;
      }
      if (pct >= 100 && progressWrap) {
        setTimeout(() => progressWrap.classList.add('hide'), 350);
      }
    });

    viewer.addEventListener('load', () => {
      if (progressWrap) progressWrap.classList.add('hide');
      if (viewer.availableAnimations && viewer.availableAnimations.length > 0) {
        viewer.animationName = viewer.availableAnimations[0];
        viewer.play();
      }
    });

    viewer.addEventListener('error', () => {
      if (progressWrap) progressWrap.classList.add('hide');
      showToast('3D snow globe asset could not be loaded yet. Check web/assets/.', 5000);
    });
  }

  function replayUnwrap() {
    if (!viewer) return;
    if (viewer.availableAnimations && viewer.availableAnimations.length > 0) {
      viewer.animationName = viewer.availableAnimations[0];
    }
    viewer.currentTime = 0;
    if (typeof viewer.play === 'function') {
      viewer.play();
    }
    showToast('Replaying gift unwrap animation', 1800);
  }

  /* ------------------------------------------------------------------------
     5. Share / QR Code Modal (<dialog>)
     ------------------------------------------------------------------------ */
  function openQRModal(customDescription) {
    const shareUrl = window.location.href;
    if (customDescription && qrDialogDesc) {
      qrDialogDesc.textContent = customDescription;
    }
    if (qrUrlDisplay) {
      qrUrlDisplay.textContent = shareUrl;
    }
    if (qrContainer && window.QRCode) {
      try {
        qrContainer.innerHTML = window.QRCode.toSVG(shareUrl, {
          margin: 3,
          fg: '#0b1428',
          bg: '#ffffff',
        });
      } catch (err) {
        qrContainer.textContent = 'URL too long for QR code.';
      }
    }
    if (btnNativeShare) {
      btnNativeShare.hidden = typeof navigator.share !== 'function';
    }
    if (qrDialog && typeof qrDialog.showModal === 'function') {
      qrDialog.showModal();
    }
  }

  function closeQRModal() {
    if (qrDialog && qrDialog.open) {
      qrDialog.close();
    }
  }

  if (qrDialog) {
    // Light-dismiss when clicking the backdrop outside the dialog card
    qrDialog.addEventListener('click', (event) => {
      const rect = qrDialog.getBoundingClientRect();
      const inside =
        event.clientX >= rect.left &&
        event.clientX <= rect.right &&
        event.clientY >= rect.top &&
        event.clientY <= rect.bottom;
      if (!inside) closeQRModal();
    });
  }

  if (btnCloseQR) btnCloseQR.addEventListener('click', closeQRModal);

  if (btnCopyLink) {
    btnCopyLink.addEventListener('click', async () => {
      const url = window.location.href;
      try {
        await navigator.clipboard.writeText(url);
        btnCopyLink.textContent = 'Copied!';
        setTimeout(() => { btnCopyLink.textContent = 'Copy Link'; }, 1800);
      } catch (_) {
        showToast('Copy this link from the box above.');
      }
    });
  }

  if (btnNativeShare) {
    btnNativeShare.addEventListener('click', async () => {
      try {
        await navigator.share({
          title: AR_TITLE,
          text: 'Unwrap this interactive Munich Christmas Snow Globe in AR!',
          url: window.location.href,
        });
      } catch (_) {
        // User dismissed share sheet
      }
    });
  }

  /* ------------------------------------------------------------------------
     6. Subtle Falling Snow Canvas Backdrop
     ------------------------------------------------------------------------ */
  function initSnowCanvas() {
    const canvas = document.getElementById('snow-canvas');
    if (!canvas) return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let width = 0;
    let height = 0;
    const flakes = [];
    const FLAKE_COUNT = 58;

    function resize() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function createFlake(randomY) {
      return {
        x: Math.random() * width,
        y: randomY ? Math.random() * height : -10,
        r: 0.9 + Math.random() * 2.2,
        vy: 0.35 + Math.random() * 0.75,
        vx: (Math.random() - 0.5) * 0.35,
        phase: Math.random() * Math.PI * 2,
        alpha: 0.2 + Math.random() * 0.55,
      };
    }

    resize();
    for (let i = 0; i < FLAKE_COUNT; i++) flakes.push(createFlake(true));
    window.addEventListener('resize', resize, { passive: true });

    let rafId = null;
    function frame() {
      ctx.clearRect(0, 0, width, height);
      for (const f of flakes) {
        f.phase += 0.012;
        f.x += f.vx + Math.sin(f.phase) * 0.28;
        f.y += f.vy;

        if (f.y > height + 8) {
          f.y = -8;
          f.x = Math.random() * width;
        }
        if (f.x < -8) f.x = width + 8;
        if (f.x > width + 8) f.x = -8;

        ctx.beginPath();
        ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(244, 248, 255, ${f.alpha.toFixed(2)})`;
        ctx.fill();
      }
      rafId = requestAnimationFrame(frame);
    }

    document.addEventListener('visibilitychange', () => {
      if (document.hidden && rafId) {
        cancelAnimationFrame(rafId);
        rafId = null;
      } else if (!document.hidden && !rafId) {
        rafId = requestAnimationFrame(frame);
      }
    });

    rafId = requestAnimationFrame(frame);
  }

  /* ------------------------------------------------------------------------
     7. Wire Up Events & Initialize
     ------------------------------------------------------------------------ */
  if (btnAR) btnAR.addEventListener('click', launchAR);
  if (btnReplay) btnReplay.addEventListener('click', replayUnwrap);
  if (btnMusic) btnMusic.addEventListener('click', () => musicPlayer.toggle());
  if (btnShare) {
    btnShare.addEventListener('click', () =>
      openQRModal(
        'Scan this QR code with your iPhone, iPad, Apple Vision Pro, or Android camera to place the Christmas present in your room.'
      )
    );
  }

  // Pause web audio when page backgrounds (e.g., switching into AR Quick Look / Scene Viewer)
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && musicPlayer.isPlaying) {
      musicPlayer.stop();
    }
  });

  updatePlatformBadges();
  initSnowCanvas();
})();
