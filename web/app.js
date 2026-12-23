/**
 * Munich Christmas Snow Globe — WebAR Controller
 * Handles:
 * - Cross-platform AR launch (iOS/iPadOS/visionOS Quick Look + Android Scene Viewer with spatial sound)
 * - No-spoiler initial state + one-shot Unwrap -> one-shot Snowfall (never loops back to gift box)
 * - Rock-solid HTML5 <audio> playback unlocked synchronously on tap (music + shake SFX)
 * - "Shake Globe" button + physical phone shake (DeviceMotionEvent with iOS 13+ permission)
 * - QR sharing modal & warm snowfall canvas backdrop
 */
(function () {
  'use strict';

  const ASSETS = {
    glb: 'assets/munich-snowglobe.glb',
    usdz: 'assets/munich-snowglobe.usdz',
    audio: 'assets/christmas_loop.mp3',
    shakeSfx: 'assets/shake_sfx.mp3',
  };

  const AR_TITLE = 'Munich Christmas Snow Globe';

  // DOM references
  const viewerStage = document.getElementById('viewer-stage');
  const viewer = document.getElementById('globe-viewer');
  const quickLookAnchor = document.getElementById('quicklook-anchor');
  const progressWrap = document.getElementById('progress-wrap');
  const progressFill = document.getElementById('progress-fill');
  const progressLabel = document.getElementById('progress-label');
  const statusToast = document.getElementById('status-toast');
  const platformLabel = document.getElementById('platform-label');
  const compatNote = document.getElementById('compat-note');
  const audioTip = document.getElementById('audio-tip');

  const unwrapOverlay = document.getElementById('unwrap-overlay');
  const btnUnwrap = document.getElementById('btn-unwrap');
  const btnUnwrapLabel = document.getElementById('btn-unwrap-label');

  const btnAR = document.getElementById('btn-ar');
  const btnShake = document.getElementById('btn-shake');
  const btnReplay = document.getElementById('btn-replay');
  const btnMusic = document.getElementById('btn-music');
  const btnMusicLabel = document.getElementById('btn-music-label');
  const btnShare = document.getElementById('btn-share');

  const christmasAudio = document.getElementById('christmas-audio');
  const shakeAudio = document.getElementById('shake-audio');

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

    const testLink = document.createElement('a');
    const supportsQuickLook = Boolean(
      testLink.relList && testLink.relList.supports && testLink.relList.supports('ar')
    );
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

    if (audioTip) {
      audioTip.textContent = 'Tip: turn off Silent Mode on iPhone to hear spatial Christmas music in AR';
    }
  }

  /* ------------------------------------------------------------------------
     2. Rock-Solid HTML5 Audio Controller (Synchronous Tap Unlock)
     ------------------------------------------------------------------------ */
  const musicController = {
    isPlaying: false,

    updateUI() {
      if (!btnMusic || !btnMusicLabel) return;
      btnMusic.setAttribute('aria-pressed', String(this.isPlaying));
      btnMusicLabel.textContent = this.isPlaying ? 'Music On' : 'Music Off';
    },

    /**
     * MUST be invoked synchronously inside a click/tap handler so iOS Safari
     * and desktop browsers unlock audio immediately.
     */
    playSync() {
      if (!christmasAudio) return;
      christmasAudio.volume = 0.9;
      let playPromise;
      try {
        playPromise = christmasAudio.play();
      } catch (_) {
        this.isPlaying = false;
        this.updateUI();
        return;
      }

      this.isPlaying = true;
      this.updateUI();

      if (playPromise && typeof playPromise.then === 'function') {
        playPromise
          .then(() => {
            this.isPlaying = true;
            this.updateUI();
          })
          .catch(() => {
            this.isPlaying = false;
            this.updateUI();
            showToast('Tap "Music Off" to enable Christmas music.');
          });
      }
    },

    pause() {
      if (!christmasAudio) return;
      christmasAudio.pause();
      this.isPlaying = false;
      this.updateUI();
    },

    toggleSync() {
      if (this.isPlaying && christmasAudio && !christmasAudio.paused) {
        this.pause();
      } else {
        this.playSync();
      }
    },
  };

  if (christmasAudio) {
    christmasAudio.addEventListener('play', () => {
      musicController.isPlaying = true;
      musicController.updateUI();
    });
    christmasAudio.addEventListener('pause', () => {
      musicController.isPlaying = false;
      musicController.updateUI();
    });
  }

  function playShakeSfxSync() {
    if (!shakeAudio) return;
    try {
      shakeAudio.currentTime = 0;
      shakeAudio.volume = 0.95;
      const p = shakeAudio.play();
      if (p && typeof p.catch === 'function') {
        p.catch(() => {});
      }
    } catch (_) {
      // Ignore if audio not yet unlocked
    }
  }

  /* ------------------------------------------------------------------------
     3. Cross-Platform AR Launcher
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
    if (musicController.isPlaying) {
      musicController.pause();
    }

    if (platform.isAndroid) {
      window.location.href = buildAndroidSceneViewerIntent();
      return;
    }

    if (platform.isAppleAR) {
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
     4. Animation State Machine: Wrapped -> Unwrap (1x) -> Snowfall (1x)
        Never loops back to the gift box!
     ------------------------------------------------------------------------ */
  const animState = {
    modelLoaded: false,
    pendingUnwrap: false,
    phase: 'wrapped', // 'wrapped' | 'unwrapping' | 'snowing' | 'settled'
    unwrapName: null,
    snowfallName: null,
  };

  function resolveAnimationNames() {
    if (!viewer || !Array.isArray(viewer.availableAnimations)) return;
    const names = viewer.availableAnimations;
    if (names.length === 0) return;

    const exactUnwrap = names.find((n) => n.toLowerCase() === 'unwrap');
    const partialUnwrap = names.find((n) => n.toLowerCase().includes('unwrap'));
    animState.unwrapName = exactUnwrap || partialUnwrap || names[0];

    const exactSnow = names.find((n) => n.toLowerCase() === 'snowfall');
    const partialSnow = names.find((n) => n.toLowerCase().includes('snow'));
    if (exactSnow || partialSnow) {
      animState.snowfallName = exactSnow || partialSnow;
    } else if (names.length > 1) {
      animState.snowfallName = names.find((n) => n !== animState.unwrapName) || null;
    } else {
      animState.snowfallName = null;
    }
  }

  function setShakeEnabled(enabled) {
    if (btnShake) {
      btnShake.disabled = !enabled;
    }
  }

  function hideUnwrapOverlay() {
    if (unwrapOverlay) {
      unwrapOverlay.classList.add('is-hidden');
    }
  }

  function startUnwrapAnimation() {
    if (!viewer) return;
    resolveAnimationNames();

    animState.phase = 'unwrapping';
    setShakeEnabled(false);
    hideUnwrapOverlay();

    if (animState.unwrapName) {
      viewer.animationName = animState.unwrapName;
    }
    viewer.currentTime = 0;
    if (typeof viewer.play === 'function') {
      viewer.play({ repetitions: 1 });
    }
  }

  function startSnowfallOnce() {
    if (!viewer) return;
    resolveAnimationNames();

    if (!animState.snowfallName) {
      // Single-animation fallback: stay on the revealed end frame
      animState.phase = 'settled';
      setShakeEnabled(true);
      return;
    }

    animState.phase = 'snowing';
    setShakeEnabled(true);
    viewer.animationName = animState.snowfallName;
    viewer.currentTime = 0;
    if (typeof viewer.play === 'function') {
      viewer.play({ repetitions: 1 });
    }
  }

  function handleUnwrapTap() {
    // 1. Synchronously unlock & start Christmas music inside the tap handler
    musicController.playSync();

    // 2. Gracefully request iOS 13+ DeviceMotion permission inside user gesture
    requestMotionPermissionIfNeeded();

    // 3. Hide overlay immediately for crisp responsiveness
    hideUnwrapOverlay();

    if (animState.modelLoaded) {
      startUnwrapAnimation();
    } else {
      animState.pendingUnwrap = true;
      if (btnUnwrapLabel) btnUnwrapLabel.textContent = 'Unwrapping…';
      showToast('Unwrapping your present as soon as it finishes loading…', 2600);
    }
  }

  function replayUnwrap() {
    requestMotionPermissionIfNeeded();
    if (!animState.modelLoaded) {
      animState.pendingUnwrap = true;
      hideUnwrapOverlay();
      return;
    }
    startUnwrapAnimation();
    showToast('Replaying gift unwrap animation', 1800);
  }

  if (viewer) {
    viewer.addEventListener('progress', (event) => {
      const pct = Math.round((event.detail.totalProgress || 0) * 100);
      if (progressFill) progressFill.style.width = `${pct}%`;
      if (progressLabel) {
        progressLabel.textContent =
          pct >= 100 ? 'Your Christmas present is ready!' : `Preparing your Christmas present… ${pct}%`;
      }
      if (pct >= 100 && progressWrap) {
        setTimeout(() => progressWrap.classList.add('hide'), 350);
      }
    });

    viewer.addEventListener('load', () => {
      animState.modelLoaded = true;
      if (progressWrap) progressWrap.classList.add('hide');
      resolveAnimationNames();

      if (animState.pendingUnwrap) {
        animState.pendingUnwrap = false;
        startUnwrapAnimation();
      } else {
        // Stay cleanly paused on frame 0 of Unwrap (wrapped present — zero spoiler!)
        if (animState.unwrapName) {
          viewer.animationName = animState.unwrapName;
        }
        viewer.currentTime = 0;
        if (typeof viewer.pause === 'function') {
          viewer.pause();
        }
      }
    });

    viewer.addEventListener('finished', () => {
      if (animState.phase === 'unwrapping') {
        // Unwrap finished -> transition smoothly into one-shot Snowfall (never loops back to box!)
        startSnowfallOnce();
      } else if (animState.phase === 'snowing') {
        // Snowfall finished & settled onto the ground -> stay settled until shaken
        animState.phase = 'settled';
        setShakeEnabled(true);
      }
    });

    viewer.addEventListener('error', () => {
      if (progressWrap) progressWrap.classList.add('hide');
      showToast('3D snow globe asset could not be loaded yet. Check web/assets/.', 5000);
    });
  }

  /* ------------------------------------------------------------------------
     5. Shake Globe Action (Button + Physical Phone Shake via DeviceMotionEvent)
     ------------------------------------------------------------------------ */
  let lastShakeAt = 0;
  let motionListening = false;
  let motionPermissionAttempted = false;
  let shakeVisualTimer = null;

  function triggerShakeGlobe(source) {
    // Only allow shaking once unwrapped
    if (animState.phase === 'wrapped' || animState.phase === 'unwrapping') {
      return;
    }

    const now = Date.now();
    if (now - lastShakeAt < 900) return;
    lastShakeAt = now;

    // 1. Crisp visual wobble animation on the viewer stage
    if (viewerStage) {
      viewerStage.classList.remove('is-shaking');
      // Force reflow so consecutive shakes restart the CSS animation cleanly
      void viewerStage.offsetWidth;
      viewerStage.classList.add('is-shaking');
      clearTimeout(shakeVisualTimer);
      shakeVisualTimer = setTimeout(() => {
        viewerStage.classList.remove('is-shaking');
      }, 720);
    }

    // 2. Play shake sleigh-bell / shimmer SFX
    playShakeSfxSync();

    // 3. Restart Snowfall from t = 0 so snow swirls up and settles softly again
    if (viewer && animState.modelLoaded) {
      resolveAnimationNames();
      if (animState.snowfallName) {
        animState.phase = 'snowing';
        viewer.animationName = animState.snowfallName;
        viewer.currentTime = 0;
        if (typeof viewer.play === 'function') {
          viewer.play({ repetitions: 1 });
        }
      } else if (animState.unwrapName) {
        // Safe single-animation fallback
        viewer.currentTime = 0;
        if (typeof viewer.play === 'function') {
          viewer.play({ repetitions: 1 });
        }
      }
    }

    if (source === 'motion') {
      showToast('Snow globe shaken! Swirling fresh snow…', 2000);
    }
  }

  function handleDeviceMotion(event) {
    if (animState.phase !== 'snowing' && animState.phase !== 'settled') return;

    const acc = event.acceleration;
    const accG = event.accelerationIncludingGravity;
    let magnitude = 0;

    if (acc && (acc.x !== null || acc.y !== null || acc.z !== null)) {
      const x = acc.x || 0;
      const y = acc.y || 0;
      const z = acc.z || 0;
      magnitude = Math.sqrt(x * x + y * y + z * z);
      if (magnitude > 14.5) {
        triggerShakeGlobe('motion');
      }
    } else if (accG && (accG.x !== null || accG.y !== null || accG.z !== null)) {
      const x = accG.x || 0;
      const y = accG.y || 0;
      const z = accG.z || 0;
      magnitude = Math.abs(Math.sqrt(x * x + y * y + z * z) - 9.81);
      if (magnitude > 15.5) {
        triggerShakeGlobe('motion');
      }
    }
  }

  function attachMotionListener() {
    if (motionListening || typeof window.DeviceMotionEvent === 'undefined') return;
    window.addEventListener('devicemotion', handleDeviceMotion, { passive: true });
    motionListening = true;
  }

  function requestMotionPermissionIfNeeded() {
    if (motionListening || typeof window.DeviceMotionEvent === 'undefined') return;

    if (typeof window.DeviceMotionEvent.requestPermission === 'function') {
      if (motionPermissionAttempted) return;
      motionPermissionAttempted = true;
      try {
        window.DeviceMotionEvent.requestPermission()
          .then((state) => {
            if (state === 'granted') {
              attachMotionListener();
            }
          })
          .catch(() => {
            // Permission declined or unavailable; button shake still works great
          });
      } catch (_) {
        // Ignore
      }
    } else {
      attachMotionListener();
    }
  }

  // On non-iOS browsers that do not require permission, attach immediately
  if (
    typeof window.DeviceMotionEvent !== 'undefined' &&
    typeof window.DeviceMotionEvent.requestPermission !== 'function'
  ) {
    attachMotionListener();
  }

  /* ------------------------------------------------------------------------
     6. Share / QR Code Modal (<dialog>)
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
          fg: '#261114',
          bg: '#ffffff',
        });
      } catch (_) {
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
        setTimeout(() => {
          btnCopyLink.textContent = 'Copy Link';
        }, 1800);
      } catch (_) {
        showToast('Copy this link from the box above.');
      }
    });
  }

  if (btnNativeShare) {
    btnNativeShare.addEventListener('click', async () => {
      try {
        await navigator.share({
          title: 'Frohe Weihnachten from Munich',
          text: 'Unwrap this interactive Munich Christmas Snow Globe in AR — from Family Rogers!',
          url: window.location.href,
        });
      } catch (_) {
        // User dismissed share sheet
      }
    });
  }

  /* ------------------------------------------------------------------------
     7. Warm Falling Snow Canvas Backdrop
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
    const FLAKE_COUNT = 54;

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
        r: 0.9 + Math.random() * 2.1,
        vy: 0.34 + Math.random() * 0.7,
        vx: (Math.random() - 0.5) * 0.32,
        phase: Math.random() * Math.PI * 2,
        alpha: 0.18 + Math.random() * 0.5,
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
        f.x += f.vx + Math.sin(f.phase) * 0.26;
        f.y += f.vy;

        if (f.y > height + 8) {
          f.y = -8;
          f.x = Math.random() * width;
        }
        if (f.x < -8) f.x = width + 8;
        if (f.x > width + 8) f.x = -8;

        ctx.beginPath();
        ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
        // Warm candlelight-tinted snow
        ctx.fillStyle = `rgba(255, 245, 228, ${f.alpha.toFixed(2)})`;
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
     8. Wire Up Events & Initialize
     ------------------------------------------------------------------------ */
  if (btnUnwrap) btnUnwrap.addEventListener('click', handleUnwrapTap);
  if (btnAR) btnAR.addEventListener('click', launchAR);
  if (btnShake) {
    btnShake.addEventListener('click', () => {
      requestMotionPermissionIfNeeded();
      triggerShakeGlobe('button');
    });
  }
  if (btnReplay) btnReplay.addEventListener('click', replayUnwrap);
  if (btnMusic) btnMusic.addEventListener('click', () => musicController.toggleSync());
  if (btnShare) {
    btnShare.addEventListener('click', () =>
      openQRModal(
        'Scan this QR code with your iPhone, iPad, Apple Vision Pro, or Android camera to place the Christmas present in your room.'
      )
    );
  }

  // Pause web audio when page backgrounds (e.g., switching into AR Quick Look / Scene Viewer)
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && musicController.isPlaying) {
      musicController.pause();
    }
  });

  updatePlatformBadges();
  initSnowCanvas();
})();
