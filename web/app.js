/**
 * Christmas 2026 — A Gift From Munich (WebAR Controller)
 * Combines the Apple Spatial / visionOS frosted single-column UI with the real
 * 3D <model-viewer> AR preview, one-shot Unwrap -> Snowfall state machine,
 * stereo-preserving 3D orchestral + tiny Family Rogers audio, physical & button
 * Shake Globe action, golden sparkle burst, and cross-platform AR Quick Look /
 * Android Scene Viewer launch.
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
    // Step 1: Full snow globe reveal as gift box unfolds
    revealed: {
      orbit: '6deg 76deg 0.44m',
      target: '0m 0.095m 0m',
    },
    // Step 2: Tour left — Frauenkirche twin onion domes, Alter Peter & Christmas tree
    tourLeft: {
      orbit: '-34deg 71deg 0.34m',
      target: '-0.014m 0.098m 0.004m',
    },
    // Step 3: Tour right — Neues Rathaus clock tower & glowing Christkindlmarkt stalls
    tourRight: {
      orbit: '36deg 72deg 0.34m',
      target: '0.015m 0.092m 0.002m',
    },
    // Step 4: Close-up hero shot on the 4 waving Family Rogers mini figures + "MÜNCHEN" nameplate
    tourFamilyClose: {
      orbit: '3deg 81deg 0.28m',
      target: '0.002m 0.056m 0.025m',
    },
    // Step 5: Graceful pull-back framing the complete snow globe & "MÜNCHEN" nameplate
    tourFinale: {
      orbit: '5deg 79deg 0.43m',
      target: '0m 0.088m 0m',
    },
  };

  // DOM references
  const viewerStage = document.getElementById('viewer-stage');
  const viewer = document.getElementById('globe-viewer');
  const burstCanvas = document.getElementById('burst-canvas');
  const quickLookAnchor = document.getElementById('quicklook-anchor');
  const progressWrap = document.getElementById('progress-wrap');
  const progressFill = document.getElementById('progress-fill');
  const progressLabel = document.getElementById('progress-label');

  const statusToast = document.getElementById('status-toast');
  const statusToastText = document.getElementById('status-toast-text');
  const btnDismissToast = document.getElementById('btn-dismiss-toast');

  const viewportCaption = document.getElementById('viewport-caption');
  const platformLabel = document.getElementById('platform-label');
  const compatNote = document.getElementById('compat-note');
  const audioTip = document.getElementById('audio-tip');

  const btnPrimaryCta = document.getElementById('btn-primary-cta');
  const primaryCtaIcon = document.getElementById('primary-cta-icon');
  const primaryCtaLabel = document.getElementById('primary-cta-label');
  const btnARCorner = document.getElementById('btn-ar-corner');
  const btnShake = document.getElementById('btn-shake');
  const btnReplay = document.getElementById('btn-replay');
  const btnMusic = document.getElementById('btn-music');
  const audioIconWrap = document.getElementById('audio-icon-wrap');
  const btnMusicLabel = document.getElementById('btn-music-label');
  const btnShare = document.getElementById('btn-share');
  const btnShareSecondary = document.getElementById('btn-share-secondary');

  const christmasAudio = document.getElementById('christmas-audio');
  const shakeAudio = document.getElementById('shake-audio');

  const qrDialog = document.getElementById('qr-dialog');
  const qrDialogTitle = document.getElementById('qr-dialog-title');
  const qrDialogDesc = document.getElementById('qr-dialog-desc');
  const qrContainer = document.getElementById('qr-container');
  const qrUrlDisplay = document.getElementById('qr-url-display');
  const btnCloseQR = document.getElementById('btn-close-qr');
  const btnCopyLink = document.getElementById('btn-copy-link');
  const btnNativeShare = document.getElementById('btn-native-share');

  const ICON_GIFT =
    '<path d="M20 12v10H4V12" />' +
    '<path d="M2 7h20v5H2z" />' +
    '<path d="M12 22V7" />' +
    '<path d="M12 7H7.5a2.5 2.5 0 0 1 0-5C11 2 12 7 12 7z" />' +
    '<path d="M12 7h4.5a2.5 2.5 0 0 0 0-5C13 2 12 7 12 7z" />';

  const ICON_AR_CUBE =
    '<path d="M12 2L3 7v10l9 5 9-5V7l-9-5z" />' +
    '<path d="M3 7l9 5 9-5" />' +
    '<path d="M12 22V12" />';

  const ICON_AUDIO_MUTED =
    '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<path d="M11 5L6 9H2v6h4l5 4V5z" />' +
    '<path d="M23 9l-6 6M17 9l6 6" />' +
    '</svg>';

  const ICON_AUDIO_WAVE =
    '<span class="audio-wave" aria-hidden="true"><span></span><span></span><span></span><span></span></span>';

  let toastTimer = null;

  function showToast(messageHtml, durationMs = 4200, isHtml = false) {
    if (!statusToast || !statusToastText) return;
    if (isHtml) {
      statusToastText.innerHTML = messageHtml;
    } else {
      statusToastText.textContent = messageHtml;
    }
    statusToast.classList.add('visible');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(hideToast, durationMs);
  }

  function hideToast() {
    if (!statusToast) return;
    statusToast.classList.remove('visible');
    clearTimeout(toastTimer);
  }

  if (btnDismissToast) {
    btnDismissToast.addEventListener('click', hideToast);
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
    if (platformLabel) {
      if (platform.isVisionOS) {
        platformLabel.textContent = 'Apple Vision Pro · Spatial AR Quick Look Ready';
      } else if (platform.isIOS) {
        platformLabel.textContent = 'iPhone / iPad · Apple AR Quick Look Ready';
      } else if (platform.isAndroid) {
        platformLabel.textContent = 'Android · WebXR / Scene Viewer AR Ready';
      } else {
        platformLabel.textContent = 'iPhone · iPad · Apple Vision Pro · Android';
      }
    }

    if (compatNote && platform.isMobileAR) {
      compatNote.innerHTML =
        'Drag to look around, or tap <strong>Place in AR</strong> to set it right on your table.';
    }

    if (audioTip) {
      audioTip.textContent = 'Turn off Silent Mode on iPhone to hear spatial music in AR';
    }
  }

  /* ------------------------------------------------------------------------
     2. Hi-Fi Stereo-Preserving Spatial Audio (HTML5 <audio> + StereoPannerNode
        + smooth distance GainNode + zero-click Web Audio shake SFX buffer)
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
            this.failed = true;
          }
        };

        if (this.ctx.state === 'running') {
          connectGraph();
        } else if (typeof this.ctx.resume === 'function') {
          const p = this.ctx.resume();
          if (p && typeof p.then === 'function') {
            p.then(connectGraph).catch(() => {});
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

        const pan = Math.max(-0.35, Math.min(0.35, -Math.sin(theta) * 0.28));
        const distGain = Math.max(0.78, Math.min(1.06, 0.98 - (rawRadius - 0.44) * 0.35));

        const now = this.ctx.currentTime;
        if (this.stereoPanner && this.stereoPanner.pan) {
          this.stereoPanner.pan.setTargetAtTime(pan, now, 0.06);
        }
        if (this.gainNode && this.gainNode.gain) {
          this.gainNode.gain.setTargetAtTime(distGain, now, 0.08);
        }
      } catch (_) {}
    },
  };

  const musicController = {
    isPlaying: false,

    updateUI() {
      if (btnMusic) btnMusic.setAttribute('aria-pressed', String(this.isPlaying));
      if (audioIconWrap) {
        audioIconWrap.classList.toggle('is-active', this.isPlaying);
        audioIconWrap.innerHTML = this.isPlaying ? ICON_AUDIO_WAVE : ICON_AUDIO_MUTED;
      }
      if (btnMusicLabel) {
        btnMusicLabel.textContent = this.isPlaying ? 'Playing' : 'Audio';
      }
    },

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
            showToast('Tap Audio to enable Christmas music.');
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
        if (platform.isIOS) {
          showToast('Turn off <strong>Silent Mode</strong> on iPhone to hear spatial music.', 4600, true);
        }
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
    } catch (_) {}
  }

  /* ------------------------------------------------------------------------
     3. Golden Sparkle Burst Canvas on Unwrap
     ------------------------------------------------------------------------ */
  let burstParticles = [];

  function triggerSparkleBurst() {
    if (!burstCanvas) return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const ctx = burstCanvas.getContext('2d');
    if (!ctx) return;

    const rect = burstCanvas.getBoundingClientRect();
    burstCanvas.width = Math.max(200, Math.floor(rect.width));
    burstCanvas.height = Math.max(200, Math.floor(rect.height));
    const cx = burstCanvas.width / 2;
    const cy = burstCanvas.height / 2;

    burstParticles = Array.from({ length: 44 }, () => {
      const angle = Math.random() * Math.PI * 2;
      const speed = 2.2 + Math.random() * 6.4;
      return {
        x: cx,
        y: cy,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed,
        size: 1.6 + Math.random() * 3.4,
        life: 1,
        decay: 0.018 + Math.random() * 0.018,
        color: Math.random() > 0.3 ? '#F4E0B5' : '#FFFFFF',
      };
    });

    function animateBurst() {
      ctx.clearRect(0, 0, burstCanvas.width, burstCanvas.height);
      burstParticles = burstParticles.filter((p) => p.life > 0);
      for (const p of burstParticles) {
        p.x += p.vx;
        p.y += p.vy;
        p.vx *= 0.96;
        p.vy *= 0.96;
        p.life -= p.decay;
        ctx.globalAlpha = Math.max(0, p.life);
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
        ctx.fillStyle = p.color;
        ctx.fill();
      }
      ctx.globalAlpha = 1;
      if (burstParticles.length > 0) {
        requestAnimationFrame(animateBurst);
      }
    }

    requestAnimationFrame(animateBurst);
  }

  /* ------------------------------------------------------------------------
     4. Cross-Platform AR Launcher
     ------------------------------------------------------------------------ */
  function buildAndroidSceneViewerIntent() {
    const glbUrl = new URL(ASSETS.glb, window.location.href).href;
    const fallbackUrl = window.location.href;

    const params = [
      `file=${encodeURIComponent(glbUrl)}`,
      `mode=ar_preferred`,
      `title=${encodeURIComponent(AR_TITLE)}`,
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
    if (musicController.isPlaying) {
      musicController.pause();
    }

    if (platform.isAndroid) {
      const fallbackToSceneViewer = () => {
        try {
          window.location.href = buildAndroidSceneViewerIntent();
        } catch (_) {
          showToast(
            'AR could not start on this device. Try opening in Chrome or updating Google Play Services for AR.',
            5200
          );
        }
      };

      if (viewer && viewer.canActivateAR && typeof viewer.activateAR === 'function') {
        try {
          const activation = viewer.activateAR();
          if (activation && typeof activation.catch === 'function') {
            activation.catch(() => {
              showToast('WebXR unavailable — opening AR via Scene Viewer…', 3600);
              fallbackToSceneViewer();
            });
          }
        } catch (_) {
          fallbackToSceneViewer();
        }
        return;
      }

      showToast(
        'Opening AR in Scene Viewer. If it does not start, update Google Play Services for AR or try Chrome.',
        5200
      );
      fallbackToSceneViewer();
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

    openQRModal(
      'Place in AR',
      'Scan this QR code with your iPhone, iPad, Apple Vision Pro, or Android camera to place the snow globe on your table in AR.'
    );
  }

  /* ------------------------------------------------------------------------
     5. Camera Framing & Animation State Machine
        Wrapped -> Unwrap (1x) -> Snowfall (1x, full globe + "MÜNCHEN" plaque)
     ------------------------------------------------------------------------ */
  const animState = {
    modelLoaded: false,
    pendingUnwrap: false,
    phase: 'wrapped', // 'wrapped' | 'unwrapping' | 'snowing' | 'settled'
    unwrapName: null,
    snowfallName: null,
    playToken: 0,
  };

  let cameraTourTimers = [];
  let cameraTourToken = 0;

  function cancelCameraTour() {
    cameraTourToken += 1;
    for (const id of cameraTourTimers) {
      clearTimeout(id);
    }
    cameraTourTimers = [];
  }

  function scheduleCameraTour() {
    cancelCameraTour();
    const myTour = cameraTourToken;
    const stops = [
      { delayMs: 1600, preset: 'revealed' },         // Zoom into full snow globe as walls unfold
      { delayMs: 5400, preset: 'tourLeft' },         // Sweep left past Frauenkirche, Alter Peter & tree
      { delayMs: 8800, preset: 'tourRight' },        // Sweep right past Neues Rathaus & market stalls
      { delayMs: 12200, preset: 'tourFamilyClose' }, // Close-up on the 4 waving mini people & "MÜNCHEN" label
      { delayMs: 15200, preset: 'tourFinale' },      // Pull back smoothly to full snow globe after a moment
    ];
    for (const stop of stops) {
      const id = setTimeout(() => {
        if (cameraTourToken !== myTour) return;
        if (animState.phase === 'wrapped') return;
        applyCameraPreset(stop.preset, false);
      }, stop.delayMs);
      cameraTourTimers.push(id);
    }
  }

  function syncDockCTA() {
    const isWrapped = animState.phase === 'wrapped';
    if (viewportCaption) {
      viewportCaption.textContent = 'A special spatial gift waiting for you';
    }
    if (primaryCtaLabel) {
      primaryCtaLabel.textContent = isWrapped ? 'Tap to Unwrap' : 'Place in AR';
    }
    if (primaryCtaIcon) {
      primaryCtaIcon.innerHTML = isWrapped ? ICON_GIFT : ICON_AR_CUBE;
    }
  }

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

    if (token !== animState.playToken) return;

    viewer.currentTime = 0;
    if (typeof viewer.play === 'function') {
      viewer.play({ repetitions: 1 });
    }
  }

  function startUnwrapAnimation() {
    if (!viewer) return;
    resolveAnimationNames();

    cancelCameraTour();
    animState.phase = 'unwrapping';
    setShakeEnabled(false);
    syncDockCTA();
    applyCameraPreset('wrapped', false);
    triggerSparkleBurst();

    if (animState.unwrapName) {
      playClipOnce(animState.unwrapName);
    }

    // Choreographed web-only 3D camera tour: reveal zoom -> buildings tour -> 4 mini people & "MÜNCHEN"
    // Automatically cancels if the user drags/touches/scrolls to orbit manually.
    scheduleCameraTour();
  }

  function startSnowfallOnce() {
    if (!viewer) return;
    resolveAnimationNames();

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
      startSnowfallOnce();
    } else if (animState.phase === 'snowing') {
      animState.phase = 'settled';
      setShakeEnabled(true);
      if (viewer && typeof viewer.pause === 'function') {
        viewer.pause();
      }
    }
  }

  function handlePrimaryCtaClick() {
    if (animState.phase === 'wrapped') {
      musicController.playSync();
      requestMotionPermissionIfNeeded();

      if (platform.isIOS) {
        showToast('Turn off <strong>Silent Mode</strong> on iPhone to hear spatial music in AR.', 4800, true);
      }

      if (animState.modelLoaded) {
        startUnwrapAnimation();
      } else {
        animState.pendingUnwrap = true;
        if (primaryCtaLabel) primaryCtaLabel.textContent = 'Unwrapping…';
        showToast('Unwrapping your present as soon as it finishes loading…', 2600);
      }
    } else {
      launchAR();
    }
  }

  function replayUnwrap() {
    requestMotionPermissionIfNeeded();
    if (!animState.modelLoaded) {
      animState.pendingUnwrap = true;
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
          pct >= 100 ? 'Your gift is ready!' : `Loading your gift… ${pct}%`;
      }
      if (pct >= 100 && progressWrap) {
        setTimeout(() => progressWrap.classList.add('hide'), 350);
      }
    });

    viewer.addEventListener('load', async () => {
      animState.modelLoaded = true;
      if (progressWrap) progressWrap.classList.add('hide');
      resolveAnimationNames();

      applyCameraPreset('wrapped', true);
      spatialAudio.updateFromCamera();

      if (animState.pendingUnwrap) {
        animState.pendingUnwrap = false;
        startUnwrapAnimation();
      } else {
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

    // If the user grabs, touches, or scrolls the 3D globe manually, immediately yield camera control
    viewer.addEventListener('pointerdown', cancelCameraTour, { passive: true });
    viewer.addEventListener('wheel', cancelCameraTour, { passive: true });

    viewer.addEventListener('finished', handleAnimationClipComplete);
    viewer.addEventListener('loop', handleAnimationClipComplete);

    viewer.addEventListener('ar-status', (event) => {
      const status = event && event.detail ? event.detail.status : '';
      if (status === 'session-started') {
        hideToast();
      } else if (status === 'not-presenting') {
        return;
      } else if (status === 'failed') {
        showToast(
          'AR could not start on this device or browser. Try updating Google Play Services for AR or opening in Chrome.',
          5600
        );
      }
    });

    viewer.addEventListener('error', () => {
      if (progressWrap) progressWrap.classList.add('hide');
      showToast('3D snow globe asset could not be loaded yet. Check web/assets/.', 5000);
    });
  }

  /* ------------------------------------------------------------------------
     6. Shake Globe Action (Button + Physical Phone Shake via DeviceMotionEvent)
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
    cancelCameraTour();

    if (viewerStage) {
      viewerStage.classList.remove('is-shaking');
      void viewerStage.offsetWidth;
      viewerStage.classList.add('is-shaking');
      clearTimeout(shakeVisualTimer);
      shakeVisualTimer = setTimeout(() => {
        viewerStage.classList.remove('is-shaking');
      }, 720);
    }

    playShakeSfxSync();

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
          .catch(() => {});
      } catch (_) {}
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
     7. Share / QR Code Modal (<dialog>)
     ------------------------------------------------------------------------ */
  function openQRModal(title, customDescription) {
    const shareUrl = window.location.href;
    if (title && qrDialogTitle) {
      qrDialogTitle.textContent = title;
    }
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
          fg: '#0E1A16',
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
          title: 'Christmas 2026 · A Gift From Munich',
          text: 'Unwrap this interactive Munich Christmas Snow Globe in AR, from Family Rogers!',
          url: window.location.href,
        });
      } catch (_) {}
    });
  }

  /* ------------------------------------------------------------------------
     8. Subtle Falling Snow Background Canvas (throttled ~30fps for mobile GPU)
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
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function createFlake(randomY) {
      const depth = Math.random();
      return {
        x: Math.random() * width,
        y: randomY ? Math.random() * height : -10,
        r: 0.9 + depth * 2.1,
        vy: 0.35 + depth * 0.72,
        vx: (Math.random() - 0.5) * 0.3,
        phase: Math.random() * Math.PI * 2,
        alpha: 0.14 + depth * 0.38,
      };
    }

    resize();
    for (let i = 0; i < FLAKE_COUNT; i++) flakes.push(createFlake(true));
    window.addEventListener('resize', resize, { passive: true });

    let rafId = null;
    let lastFrameAt = 0;
    function frame(now) {
      if (now - lastFrameAt >= 32) {
        lastFrameAt = now;
        ctx.clearRect(0, 0, width, height);
        for (const f of flakes) {
          f.phase += 0.022;
          f.x += (f.vx + Math.sin(f.phase) * 0.26) * 1.8;
          f.y += f.vy * 1.8;

          if (f.y > height + 8) {
            f.y = -8;
            f.x = Math.random() * width;
          }
          if (f.x < -8) f.x = width + 8;
          if (f.x > width + 8) f.x = -8;

          ctx.beginPath();
          ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
          ctx.fillStyle = `rgba(244, 248, 250, ${f.alpha.toFixed(2)})`;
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
     9. Wire Up Events & Initialize
     ------------------------------------------------------------------------ */
  if (btnPrimaryCta) btnPrimaryCta.addEventListener('click', handlePrimaryCtaClick);
  if (btnARCorner) btnARCorner.addEventListener('click', launchAR);
  if (btnShake) {
    btnShake.addEventListener('click', () => {
      requestMotionPermissionIfNeeded();
      triggerShakeGlobe('button');
    });
  }
  if (btnReplay) btnReplay.addEventListener('click', replayUnwrap);
  if (btnMusic) btnMusic.addEventListener('click', () => musicController.toggleSync());

  function handleShareOpen() {
    openQRModal(
      'Scan QR / Share',
      'Scan or copy this link to share this Christmas 2026 AR gift from Family Rogers.'
    );
  }

  if (btnShare) btnShare.addEventListener('click', handleShareOpen);
  if (btnShareSecondary) btnShareSecondary.addEventListener('click', handleShareOpen);

  document.addEventListener('visibilitychange', () => {
    if (document.hidden && musicController.isPlaying) {
      musicController.pause();
    }
  });

  updatePlatformBadges();
  syncDockCTA();
  musicController.updateUI();
  initSnowCanvas();
})();
