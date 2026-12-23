# Munich Christmas Snow Globe — Zero-Install WebAR

An interactive, cross-platform Augmented Reality Christmas present that unwraps into a photorealistic Munich snow globe (featuring the Frauenkirche, Marienplatz, festive Christkindlmarkt details, and animated falling snow) accompanied by spatial Christmas music.

Works directly in the browser on **iPhone, iPad, Apple Vision Pro, and Android** — no app download required.

---

## Project Structure

```text
xmas27/
├── web/                              # Static WebAR site (published to GitHub Pages)
│   ├── index.html                    # <model-viewer> v4 page + Apple Quick Look / Android Scene Viewer
│   ├── styles.css                    # Bavarian winter night glassmorphism UI
│   ├── app.js                        # Cross-platform AR launcher, spatial Web Audio, controls
│   ├── qr.js                         # Zero-dependency ISO/IEC 18004 client-side QR generator
│   ├── .nojekyll                     # Ensures clean static asset serving on GitHub Pages
│   └── assets/
│       ├── munich-snowglobe.glb      # Desktop preview & Android Google Scene Viewer 3D asset
│       ├── munich-snowglobe.usdz     # iOS, iPadOS & Apple Vision Pro AR Quick Look asset (with embedded SpatialAudio)
│       ├── poster.webp               # High-resolution Cycles loading poster image
│       └── christmas_loop.mp3        # Spatial Christmas music loop (Web Audio & Android Scene Viewer sound=)
├── blender/                          # Procedural Blender 3D modeling, animation & export scripts
├── audio/                            # Python spatial Christmas music synthesizer
├── pipeline/                         # USDZ spatial audio embedding & validation scripts
└── .github/workflows/deploy.yml      # Automated GitHub Pages deployment workflow
```

---

## Local Preview

Serve the `web/` directory over HTTP (required for `<model-viewer>` and Web Audio):

```bash
python3 -m http.server 8080 --directory web
```

Then open [http://localhost:8080](http://localhost:8080) in your browser.

- **Desktop:** Drag to orbit the snow globe, toggle **Music On/Off**, click **Replay Unwrap**, or click **Share / QR** to scan with your phone or Apple Vision Pro.
- **Mobile / Apple Vision Pro (local testing):** Connect your device to the same Wi-Fi network and visit `http://<your-mac-ip>:8080`, or publish to GitHub Pages for HTTPS (required by Android Google Scene Viewer's `sound=` parameter).

---

## Rebuilding 3D & Audio Assets

### 1. Rebuild the 3D Snow Globe (`.glb`, raw `.usdz`, and poster)
Requires Blender 5.x:
```bash
./pipeline/build_3d.sh
```
This runs the modular Blender pipeline (`blender/build_scene.py`, `blender/materials.py`, `blender/animate_unwrap.py`, `blender/export_assets.py`) and outputs `web/assets/munich-snowglobe.glb`, `web/assets/munich-snowglobe-raw.usdz`, and the rendered poster.

### 2. Rebuild the Christmas Spatial Audio Track
Requires Python 3 and `ffmpeg` / `afconvert`:
```bash
python3 audio/synthesize_music.py
```
This outputs `web/assets/christmas_loop.mp3` and the AAC track used for USDZ embedding.

### 3. Package Final `.usdz` with Embedded Spatial Audio
Embeds `christmas_loop.m4a` into the raw USDZ as a USD `SpatialAudio` prim (`playbackMode = "loopFromStart"`, `auralMode = "spatial"`), aligned to 64-byte boundaries per the USDZ specification:
```bash
./pipeline/package_usdz.sh
```
This produces `web/assets/munich-snowglobe.usdz`.

---

## Publishing to GitHub Pages

This repository includes an official GitHub Actions deployment workflow at `.github/workflows/deploy.yml` that publishes the `web/` directory automatically on every push to `main`.

1. Push this repository to GitHub on the `main` branch.
2. In your GitHub repository, go to **Settings → Pages**.
3. Under **Build and deployment → Source**, select **GitHub Actions**.
4. Push any commit to `main` (or manually trigger **Actions → Deploy WebAR to GitHub Pages → Run workflow**).
5. Once deployed, open the GitHub Pages HTTPS URL on desktop and scan the **Share / QR** code with your iPhone, iPad, Apple Vision Pro, or Android device to place the Christmas present in your room!
