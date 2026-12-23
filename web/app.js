/**
 * Munich Christmas Snow Globe — WebAR Controller
 * Handles:
 * - Crisp hero camera framing on load & smooth close-up framing on Snowfall reveal
 * - Cross-platform AR launch (iOS/iPadOS/visionOS Quick Look + Android Scene Viewer with spatial sound)
 * - No-spoiler initial state + one-shot Unwrap -> one-shot Snowfall (never loops back to gift box)
 * - Rock-solid HTML5 <audio> playback unlocked synchronously on tap, progressively enhanced
 *   with a real-time Web Audio HRTF PannerNode driven by <model-viewer> camera-change orbit
 * - "Shake Globe" button + physical phone shake (DeviceMotionEvent with iOS 13+ permission)
 * - QR sharing modal & subtle snowfall canvas backdrop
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

  const CAMERA_PRESETS = {
    // Matches poster.webp Cycles camera (0.28, -0.54, 0.28) -> (0, 0, 0.125) at 36deg FOV
    wrapped: {
      orbit: '27deg 76deg 0.63m',
      target: '0m 0.125m 0m',
    },
    // Reveals the ENTIRE snow globe + walnut base + embossed "MÜNCHEN" nameplate cleanly
    revealed: {
      orbit: '6deg 79deg 0.44m',
      target: '0m 0.092m 0m',
    },
  };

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
  const btnARCorner = document.getElementById('btn-ar-corner');
  const btnARTag = document.getElementById('btn-ar-tag');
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
      compatNote.textContent = 'Tap "Place Present in AR" for Spatial AR Quick Look with embedded music';
    } else if (platform.isIOS) {
      platformLabel.textContent = 'iPhone / iPad · AR Quick Look Ready';
      compatNote.textContent = 'Tap "Place Present in AR" to place on your table or floor with spatial audio';
    } else if (platform.isAndroid) {
      platformLabel.textContent = 'Android · Google Scene Viewer Ready';
      compatNote.textContent = 'Tap "Place Present in AR" to launch Google Scene Viewer with Christmas music';
    } else {
      platformLabel.textContent = 'Desktop Preview · Scan QR for Mobile AR';
      compatNote.textContent = 'iPhone, iPad, Apple Vision Pro & Android — scan QR to view in AR';
    }

    if (audioTip) {
      audioTip.textContent = 'Turn off Silent Mode on iPhone to hear spatial music in AR';
    }
  }

  /* ------------------------------------------------------------------------
     2. Hi-Fi Stereo-Preserving Spatial Audio (HTML5 <audio> + StereoPannerNode
        + smooth distance GainNode + zero-click Web Audio shake SFX buffer)
        NOTE: christmas_loop.mp3 is already a 48kHz 3D binaural stereo orchestra;
        using StereoPannerNode preserves full stereo width and clarity (avoiding
        mono-collapsing HRTF PannerNode comb-filtering / "AM radio" coloration).
     ------------------------------------------------------------------------ */
  const spatialAudio = {
    ctx: null,
    source: null,
    stereoPanner: null,
    gainNode: null,
    shakeBuffer: null,
    shakeLoading: false,
    connected: false,
    failed: false,

    attachIfPossible() {
      if (this.failed || !christmasAudio) return;
      // On iOS Safari, returning from AR Quick Look or backgrounding leaves AudioContext
      // suspended/interrupted even when already connected — always resume inside user gesture!
      if (this.connected) {
        if (this.ctx && this.ctx.state !== 'running' && typeof this.ctx.resume === 'function') {
          this.ctx.resume().catch(() => {});
        }
        return;
      }
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) {
        this.failed = true;
        return;
      }

      try {
        if (!this.ctx) {
          this.ctx = new AudioCtx();
        }

        const connectGraph = () => {
          if (this.connected || this.failed || !this.ctx) return;
          if (this.ctx.state !== 'running') return;
          try {
            this.source = this.ctx.createMediaElementSource(christmasAudio);
            this.gainNode = this.ctx.createGain();
            this.gainNode.gain.value = 1.0;

            if (typeof this.ctx.createStereoPanner === 'function') {
              this.stereoPanner = this.ctx.createStereoPanner();
              this.source.connect(this.stereoPanner);
              this.stereoPanner.connect(this.gainNode);
            } else {
              this.source.connect(this.gainNode);
            }

            this.gainNode.connect(this.ctx.destination);
            this.connected = true;
            this.updateFromCamera();
            this.preloadShakeBuffer();
          } catch (_) {
            // Fall back safely to raw HTML5 <audio> output
            this.failed = true;
          }
        };

        if (this.ctx.state === 'running') {
          connectGraph();
        } else if (typeof this.ctx.resume === 'function') {
          const p = this.ctx.resume();
          if (p && typeof p.then === 'function') {
            p.then(connectGraph).catch(() => {
              // Keep raw HTML5 <audio> playing untouched
            });
          }
        }
      } catch (_) {
        this.failed = true;
      }
    },

    preloadShakeBuffer() {
      if (!this.ctx || this.shakeBuffer || this.shakeLoading) return;
      this.shakeLoading = true;
      fetch(ASSETS.shakeSfx)
        .then((r) => (r.ok ? r.arrayBuffer() : Promise.reject()))
        .then((buf) => this.ctx.decodeAudioData(buf))
        .then((decoded) => {
          this.shakeBuffer = decoded;
        })
        .catch(() => {
          this.shakeLoading = false;
        });
    },

    playShakeBuffer() {
      if (!this.ctx || !this.shakeBuffer || this.ctx.state !== 'running') return false;
      try {
        const src = this.ctx.createBufferSource();
        src.buffer = this.shakeBuffer;
        const g = this.ctx.createGain();
        g.gain.value = 0.92;
        src.connect(g);
        g.connect(this.ctx.destination);
        src.start(0);
        return true;
      } catch (_) {
        return false;
      }
    },

    updateFromCamera() {
      if (!this.connected || !this.ctx || !viewer) return;
      if (typeof viewer.getCameraOrbit !== 'function') return;

      try {
        const orbit = viewer.getCameraOrbit();
        if (!orbit) return;

        const theta = Number.isFinite(orbit.theta) ? orbit.theta : 0;
        const rawRadius = Number.isFinite(orbit.radius) ? orbit.radius : 0.44;

        // Subtle, natural stereo perspective shift as user orbits around the snow globe
        const pan = Math.max(-0.35, Math.min(0.35, -Math.sin(theta) * 0.28));
        // Gentle proximity gain: closer zoom feels slightly more intimate
        const distGain = Math.max(0.78, Math.min(1.06, 0.98 - (rawRadius - 0.44) * 0.35));

        const now = this.ctx.currentTime;
        if (this.stereoPanner && this.stereoPanner.pan) {
          this.stereoPanner.pan.setTargetAtTime(pan, now, 0.06);
        }
        if (this.gainNode && this.gainNode.gain) {
          this.gainNode.gain.setTargetAtTime(distGain, now, 0.08);
        }
      } catch (_) {
        // Ignore transient orbit read errors
      }
    },
  };

  const musicController = {
    isPlaying: false,

    updateUI() {
      if (!btnMusic || !btnMusicLabel) return;
      btnMusic.setAttribute('aria-pressed', String(this.isPlaying));
      btnMusicLabel.textContent = this.isPlaying ? 'Spatial Audio On' : 'Spatial Audio Off';
    },

    /**
     * MUST be invoked synchronously inside a click/tap handler so iOS Safari
     * and desktop browsers unlock HTML5 audio immediately.
     */
    playSync() {
      if (!christmasAudio) return;
      christmasAudio.volume = 0.92;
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

      // Progressively enhance with HRTF 3D spatial PannerNode once playing
      if (playPromise && typeof playPromise.then === 'function') {
        playPromise
          .then(() => {
            this.isPlaying = true;
            this.updateUI();
            spatialAudio.attachIfPossible();
          })
          .catch(() => {
            this.isPlaying = false;
            this.updateUI();
            showToast('Tap "Spatial Audio Off" to enable Christmas music.');
          });
      } else {
        spatialAudio.attachIfPossible();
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
      spatialAudio.attachIfPossible();
    });
    christmasAudio.addEventListener('pause', () => {
      musicController.isPlaying = false;
      musicController.updateUI();
    });
  }

  function playShakeSfxSync() {
    // Prefer zero-click decoded Web Audio buffer when AudioContext is active
    if (spatialAudio.playShakeBuffer()) return;
    if (!shakeAudio) return;
    try {
      shakeAudio.pause();
      shakeAudio.currentTime = 0;
      shakeAudio.volume = 0.92;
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
     4. Camera Framing & Animation State Machine
        Wrapped -> Unwrap (1x) -> Snowfall (1x, smooth close-up hero framing)
     ------------------------------------------------------------------------ */
  const animState = {
    modelLoaded: false,
    pendingUnwrap: false,
    phase: 'wrapped', // 'wrapped' | 'unwrapping' | 'snowing' | 'settled'
    unwrapName: null,
    snowfallName: null,
    playToken: 0,
  };

  function applyCameraPreset(presetName, jump = false) {
    if (!viewer) return;
    const preset = CAMERA_PRESETS[presetName];
    if (!preset) return;

    viewer.cameraTarget = preset.target;
    viewer.cameraOrbit = preset.orbit;
    if (jump && typeof viewer.jumpCameraToGoal === 'function') {
      viewer.jumpCameraToGoal();
    }
  }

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

  /**
   * Reliably switch <model-viewer> to a named animation clip and play it EXACTLY ONCE.
   * Must await viewer.updateComplete after changing animationName so LitElement's async
   * updated() cycle does not replace the Three.js AnimationAction and reset repetitions to Infinity.
   */
  async function playClipOnce(clipName) {
    if (!viewer || !clipName) return;
    const token = ++animState.playToken;

    if (typeof viewer.pause === 'function') {
      viewer.pause();
    }

    if (viewer.animationName !== clipName) {
      viewer.animationName = clipName;
    }
    if (viewer.updateComplete && typeof viewer.updateComplete.then === 'function') {
      await viewer.updateComplete;
    }

    // Abort if a newer playback request superseded this one
    if (token !== animState.playToken) return;

    viewer.currentTime = 0;
    if (typeof viewer.play === 'function') {
      viewer.play({ repetitions: 1 });
    }
  }

  let unwrapZoomTimer = null;

  function startUnwrapAnimation() {
    if (!viewer) return;
    resolveAnimationNames();

    clearTimeout(unwrapZoomTimer);
    animState.phase = 'unwrapping';
    setShakeEnabled(false);
    hideUnwrapOverlay();
    applyCameraPreset('wrapped', false);

    if (animState.unwrapName) {
      playClipOnce(animState.unwrapName);
    }

    // Begin a slow, cinematic glide into the full snow globe + "MÜNCHEN" nameplate
    // right as the lid lifts and the walls start folding open (~1.6s into the 4.5s unwrap)
    const tokenAtStart = animState.playToken;
    unwrapZoomTimer = setTimeout(() => {
      if (animState.phase === 'unwrapping' && animState.playToken === tokenAtStart) {
        applyCameraPreset('revealed', false);
      }
    }, 1600);
  }

  function startSnowfallOnce() {
    if (!viewer) return;
    resolveAnimationNames();

    clearTimeout(unwrapZoomTimer);
    // Ensure camera settles cleanly on the full snow globe + walnut base + "MÜNCHEN" nameplate
    applyCameraPreset('revealed', false);

    if (!animState.snowfallName) {
      animState.phase = 'settled';
      setShakeEnabled(true);
      if (typeof viewer.pause === 'function') {
        viewer.pause();
      }
      return;
    }

    animState.phase = 'snowing';
    setShakeEnabled(true);
    playClipOnce(animState.snowfallName);
  }

  function handleAnimationClipComplete() {
    if (animState.phase === 'unwrapping') {
      // Unwrap finished -> transition smoothly into one-shot Snowfall + close-up hero framing
      startSnowfallOnce();
    } else if (animState.phase === 'snowing') {
      // Snowfall finished & settled onto the ground -> pause cleanly & stay settled until shaken
      animState.phase = 'settled';
      setShakeEnabled(true);
      if (viewer && typeof viewer.pause === 'function') {
        viewer.pause();
      }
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

    viewer.addEventListener('load', async () => {
      animState.modelLoaded = true;
      if (progressWrap) progressWrap.classList.add('hide');
      resolveAnimationNames();

      // Lock crisp initial hero framing immediately on load
      applyCameraPreset('wrapped', true);
      spatialAudio.updateFromCamera();

      if (animState.pendingUnwrap) {
        animState.pendingUnwrap = false;
        startUnwrapAnimation();
      } else {
        // Stay cleanly paused on frame 0 of Unwrap (wrapped present — zero spoiler!)
        if (animState.unwrapName) {
          viewer.animationName = animState.unwrapName;
          if (viewer.updateComplete && typeof viewer.updateComplete.then === 'function') {
            await viewer.updateComplete;
          }
        }
        if (animState.phase === 'wrapped') {
          viewer.currentTime = 0;
          if (typeof viewer.pause === 'function') {
            viewer.pause();
          }
        }
      }
    });

    viewer.addEventListener('camera-change', () => {
      spatialAudio.updateFromCamera();
    });

    viewer.addEventListener('finished', handleAnimationClipComplete);
    // Defensive guard: if <model-viewer> ever emits 'loop' instead of 'finished', advance & stop
    viewer.addEventListener('loop', handleAnimationClipComplete);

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
    if (animState.phase === 'wrapped' || animState.phase === 'unwrapping') {
      return;
    }

    const now = Date.now();
    if (now - lastShakeAt < 900) return;
    lastShakeAt = now;

    // 1. Crisp visual wobble animation on the viewer stage
    if (viewerStage) {
      viewerStage.classList.remove('is-shaking');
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
        playClipOnce(animState.snowfallName);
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
            // Permission declined or unavailable; button shake still works
          });
      } catch (_) {
        // Ignore
      }
    } else {
      attachMotionListener();
    }
  }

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
          fg: '#0b2119',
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
          title: 'Frohe Weihnachten aus München',
          text: 'Unwrap this interactive Munich Christmas Snow Globe in AR — from Family Rogers!',
          url: window.location.href,
        });
      } catch (_) {
        // User dismissed share sheet
      }
    });
  }

  /* ------------------------------------------------------------------------
     7. Subtle Falling Snow Canvas Backdrop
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
    const FLAKE_COUNT = 48;

    function resize() {
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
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
        r: 0.85 + Math.random() * 1.9,
        vy: 0.3 + Math.random() * 0.62,
        vx: (Math.random() - 0.5) * 0.28,
        phase: Math.random() * Math.PI * 2,
        alpha: 0.14 + Math.random() * 0.42,
      };
    }

    resize();
    for (let i = 0; i < FLAKE_COUNT; i++) flakes.push(createFlake(true));
    window.addEventListener('resize', resize, { passive: true });

    let rafId = null;
    let lastFrameAt = 0;
    function frame(now) {
      // Throttle background snow to ~30fps to save GPU/battery on ProMotion iPhones & Android
      if (now - lastFrameAt >= 32) {
        lastFrameAt = now;
        ctx.clearRect(0, 0, width, height);
        for (const f of flakes) {
          f.phase += 0.022;
          f.x += (f.vx + Math.sin(f.phase) * 0.24) * 1.8;
          f.y += f.vy * 1.8;

          if (f.y > height + 8) {
            f.y = -8;
            f.x = Math.random() * width;
          }
          if (f.x < -8) f.x = width + 8;
          if (f.x > width + 8) f.x = -8;

          ctx.beginPath();
          ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
          ctx.fillStyle = `rgba(246, 242, 232, ${f.alpha.toFixed(2)})`;
          ctx.fill();
        }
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
  if (btnARCorner) btnARCorner.addEventListener('click', launchAR);
  if (btnARTag) btnARTag.addEventListener('click', launchAR);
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
