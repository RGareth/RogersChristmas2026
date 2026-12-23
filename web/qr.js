/**
 * Zero-dependency ISO/IEC 18004 QR Code encoder (Byte mode, EC Level M, Versions 1–10).
 * Supports URLs up to 213 UTF-8 bytes and renders crisp inline SVG.
 */
(function (root) {
  'use strict';

  // GF(256) log/antilog tables with primitive polynomial x^8 + x^4 + x^3 + x^2 + 1 (0x11d)
  const EXP = new Uint8Array(512);
  const LOG = new Uint8Array(256);
  (function initGalois() {
    let x = 1;
    for (let i = 0; i < 255; i++) {
      EXP[i] = x;
      LOG[x] = i;
      x <<= 1;
      if (x & 0x100) x ^= 0x11d;
    }
    for (let i = 255; i < 512; i++) {
      EXP[i] = EXP[i - 255];
    }
  })();

  function gfMul(a, b) {
    return a === 0 || b === 0 ? 0 : EXP[LOG[a] + LOG[b]];
  }

  function rsGeneratorPoly(degree) {
    let poly = [1];
    for (let i = 0; i < degree; i++) {
      const next = new Array(poly.length + 1).fill(0);
      const factor = EXP[i];
      for (let j = 0; j < poly.length; j++) {
        next[j] ^= poly[j];
        next[j + 1] ^= gfMul(poly[j], factor);
      }
      poly = next;
    }
    return poly;
  }

  function rsEncode(data, ecCount) {
    const gen = rsGeneratorPoly(ecCount);
    const rem = new Uint8Array(ecCount);
    for (let i = 0; i < data.length; i++) {
      const factor = data[i] ^ rem[0];
      rem.copyWithin(0, 1);
      rem[ecCount - 1] = 0;
      if (factor !== 0) {
        for (let j = 0; j < ecCount; j++) {
          rem[j] ^= gfMul(gen[j + 1], factor);
        }
      }
    }
    return rem;
  }

  // Version table for Error Correction Level M (index = version 1..10)
  // [totalDataCodewords, ecPerBlock, g1Blocks, g1DataLen, g2Blocks, g2DataLen, alignCoords]
  const VERSIONS_M = [
    null,
    [16, 10, 1, 16, 0, 0, []],                  // V1  (21x21)  max 14 bytes
    [28, 16, 1, 28, 0, 0, [6, 18]],             // V2  (25x25)  max 26 bytes
    [44, 26, 1, 44, 0, 0, [6, 22]],             // V3  (29x29)  max 42 bytes
    [64, 18, 2, 32, 0, 0, [6, 26]],             // V4  (33x33)  max 62 bytes
    [86, 24, 2, 43, 0, 0, [6, 30]],             // V5  (37x37)  max 84 bytes
    [108, 16, 4, 27, 0, 0, [6, 34]],            // V6  (41x41)  max 106 bytes
    [124, 18, 4, 31, 0, 0, [6, 22, 38]],        // V7  (45x45)  max 122 bytes
    [154, 22, 2, 38, 2, 39, [6, 24, 42]],       // V8  (49x49)  max 152 bytes
    [182, 22, 3, 36, 2, 37, [6, 26, 46]],       // V9  (53x53)  max 180 bytes
    [216, 26, 4, 43, 1, 44, [6, 28, 50]],       // V10 (57x57)  max 213 bytes
  ];

  // 18-bit version info for V7..V10
  const VERSION_BITS = {
    7: 0x07c94,
    8: 0x085bc,
    9: 0x09a99,
    10: 0x0a4d3,
  };

  // 15-bit format info for EC Level M (00) and mask 0..7 (pre-XORed with 0x5412)
  const FORMAT_BITS_M = [
    0x5412, 0x5125, 0x5e7c, 0x5b4b,
    0x45f9, 0x40ce, 0x4f97, 0x4aa0,
  ];

  function toUtf8Bytes(str) {
    if (typeof TextEncoder !== 'undefined') {
      return Array.from(new TextEncoder().encode(str));
    }
    const bytes = [];
    for (let i = 0; i < str.length; i++) {
      let c = str.charCodeAt(i);
      if (c < 0x80) {
        bytes.push(c);
      } else if (c < 0x800) {
        bytes.push(0xc0 | (c >> 6), 0x80 | (c & 0x3f));
      } else {
        bytes.push(0xe0 | (c >> 12), 0x80 | ((c >> 6) & 0x3f), 0x80 | (c & 0x3f));
      }
    }
    return bytes;
  }

  function chooseVersion(byteLen) {
    for (let v = 1; v < VERSIONS_M.length; v++) {
      const totalDataBits = VERSIONS_M[v][0] * 8;
      const countBits = v <= 9 ? 8 : 16;
      const neededBits = 4 + countBits + byteLen * 8;
      if (neededBits <= totalDataBits) return v;
    }
    throw new Error('URL is too long for QR Version 10 (max 213 bytes).');
  }

  function buildCodewords(bytes, version) {
    const [totalData, ecPerBlock, g1Blocks, g1Len, g2Blocks, g2Len] = VERSIONS_M[version];
    const bits = [];
    const pushBits = (val, len) => {
      for (let i = len - 1; i >= 0; i--) {
        bits.push((val >>> i) & 1);
      }
    };

    // Byte mode indicator (0100)
    pushBits(0b0100, 4);
    // Character count indicator
    pushBits(bytes.length, version <= 9 ? 8 : 16);
    // Payload bytes
    for (const b of bytes) pushBits(b, 8);

    // Terminator (up to 4 zero bits)
    const maxBits = totalData * 8;
    const termLen = Math.min(4, maxBits - bits.length);
    pushBits(0, termLen);

    // Pad to byte boundary
    while (bits.length % 8 !== 0) bits.push(0);

    // Convert to bytes and add alternating pad bytes 0xEC, 0x11
    const data = [];
    for (let i = 0; i < bits.length; i += 8) {
      let byte = 0;
      for (let j = 0; j < 8; j++) byte = (byte << 1) | bits[i + j];
      data.push(byte);
    }
    const padBytes = [0xec, 0x11];
    let padIdx = 0;
    while (data.length < totalData) {
      data.push(padBytes[padIdx++ & 1]);
    }

    // Split into RS blocks and interleave
    const dataBlocks = [];
    const ecBlocks = [];
    let offset = 0;
    for (let i = 0; i < g1Blocks; i++) {
      const block = data.slice(offset, offset + g1Len);
      offset += g1Len;
      dataBlocks.push(block);
      ecBlocks.push(rsEncode(block, ecPerBlock));
    }
    for (let i = 0; i < g2Blocks; i++) {
      const block = data.slice(offset, offset + g2Len);
      offset += g2Len;
      dataBlocks.push(block);
      ecBlocks.push(rsEncode(block, ecPerBlock));
    }

    const result = [];
    const maxDataLen = Math.max(g1Len, g2Len);
    for (let i = 0; i < maxDataLen; i++) {
      for (const blk of dataBlocks) {
        if (i < blk.length) result.push(blk[i]);
      }
    }
    for (let i = 0; i < ecPerBlock; i++) {
      for (const ec of ecBlocks) {
        result.push(ec[i]);
      }
    }
    return result;
  }

  function createMatrix(size) {
    return Array.from({ length: size }, () => new Int8Array(size));
  }

  function setFinder(modules, isFunc, row, col) {
    const size = modules.length;
    for (let dr = -1; dr <= 7; dr++) {
      for (let dc = -1; dc <= 7; dc++) {
        const r = row + dr;
        const c = col + dc;
        if (r < 0 || r >= size || c < 0 || c >= size) continue;
        const inOuter = dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6;
        const isBorder = dr === 0 || dr === 6 || dc === 0 || dc === 6;
        const isCenter = dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4;
        modules[r][c] = inOuter && (isBorder || isCenter) ? 1 : 0;
        isFunc[r][c] = 1;
      }
    }
  }

  function setAlignment(modules, isFunc, centerR, centerC) {
    for (let dr = -2; dr <= 2; dr++) {
      for (let dc = -2; dc <= 2; dc++) {
        const dist = Math.max(Math.abs(dr), Math.abs(dc));
        modules[centerR + dr][centerC + dc] = dist !== 1 ? 1 : 0;
        isFunc[centerR + dr][centerC + dc] = 1;
      }
    }
  }

  function placeFunctionPatterns(modules, isFunc, version) {
    const size = modules.length;

    // Timing patterns
    for (let i = 0; i < size; i++) {
      modules[6][i] = i % 2 === 0 ? 1 : 0;
      modules[i][6] = i % 2 === 0 ? 1 : 0;
      isFunc[6][i] = 1;
      isFunc[i][6] = 1;
    }

    // Finder patterns (top-left, top-right, bottom-left)
    setFinder(modules, isFunc, 0, 0);
    setFinder(modules, isFunc, 0, size - 7);
    setFinder(modules, isFunc, size - 7, 0);

    // Alignment patterns
    const coords = VERSIONS_M[version][6];
    for (let i = 0; i < coords.length; i++) {
      for (let j = 0; j < coords.length; j++) {
        const r = coords[i];
        const c = coords[j];
        // Skip overlaps with the three finder patterns
        const isTopLeft = i === 0 && j === 0;
        const isTopRight = i === 0 && j === coords.length - 1;
        const isBottomLeft = i === coords.length - 1 && j === 0;
        if (isTopLeft || isTopRight || isBottomLeft) continue;
        setAlignment(modules, isFunc, r, c);
      }
    }

    // Reserve format info areas
    for (let i = 0; i <= 8; i++) {
      isFunc[8][i] = 1;
      isFunc[i][8] = 1;
    }
    for (let i = size - 8; i < size; i++) {
      isFunc[8][i] = 1;
      isFunc[i][8] = 1;
    }
    // Dark module
    modules[size - 8][8] = 1;
    isFunc[size - 8][8] = 1;

    // Version info for V7+
    if (version >= 7) {
      const vBits = VERSION_BITS[version];
      for (let i = 0; i < 18; i++) {
        const bit = (vBits >>> i) & 1;
        const r = Math.floor(i / 3);
        const c = size - 11 + (i % 3);
        modules[r][c] = bit;
        isFunc[r][c] = 1;
        modules[c][r] = bit;
        isFunc[c][r] = 1;
      }
    }
  }

  function placeDataBits(modules, isFunc, codewords) {
    const size = modules.length;
    let bitIdx = 0;
    const totalBits = codewords.length * 8;

    for (let right = size - 1; right >= 1; right -= 2) {
      if (right === 6) right = 5; // Skip vertical timing column
      const upward = ((right + 1) & 2) === 0;
      for (let step = 0; step < size; step++) {
        const r = upward ? size - 1 - step : step;
        for (let dx = 0; dx < 2; dx++) {
          const c = right - dx;
          if (isFunc[r][c]) continue;
          let bit = 0;
          if (bitIdx < totalBits) {
            bit = (codewords[bitIdx >>> 3] >>> (7 - (bitIdx & 7))) & 1;
            bitIdx++;
          }
          modules[r][c] = bit;
        }
      }
    }
  }

  function writeFormatBits(modules, mask) {
    const size = modules.length;
    const bits = FORMAT_BITS_M[mask];

    // Top-left around finder
    for (let i = 0; i <= 5; i++) modules[8][i] = (bits >>> (14 - i)) & 1;
    modules[8][7] = (bits >>> 8) & 1;
    modules[8][8] = (bits >>> 7) & 1;
    modules[7][8] = (bits >>> 6) & 1;
    for (let i = 9; i < 15; i++) modules[14 - i][8] = (bits >>> (14 - i)) & 1;

    // Bottom-left and top-right
    for (let i = 0; i < 7; i++) modules[size - 1 - i][8] = (bits >>> (14 - i)) & 1;
    for (let i = 7; i < 15; i++) modules[8][size - 15 + i] = (bits >>> (14 - i)) & 1;
    modules[size - 8][8] = 1;
  }

  function maskCondition(mask, r, c) {
    switch (mask) {
      case 0: return (r + c) % 2 === 0;
      case 1: return r % 2 === 0;
      case 2: return c % 3 === 0;
      case 3: return (r + c) % 3 === 0;
      case 4: return (Math.floor(r / 2) + Math.floor(c / 3)) % 2 === 0;
      case 5: return ((r * c) % 2) + ((r * c) % 3) === 0;
      case 6: return (((r * c) % 2) + ((r * c) % 3)) % 2 === 0;
      case 7: return (((r + c) % 2) + ((r * c) % 3)) % 2 === 0;
      default: return false;
    }
  }

  function applyMask(base, isFunc, mask) {
    const size = base.length;
    const out = createMatrix(size);
    for (let r = 0; r < size; r++) {
      for (let c = 0; c < size; c++) {
        out[r][c] = !isFunc[r][c] && maskCondition(mask, r, c) ? base[r][c] ^ 1 : base[r][c];
      }
    }
    writeFormatBits(out, mask);
    return out;
  }

  function evaluatePenalty(m) {
    const size = m.length;
    let penalty = 0;

    // Rule 1: 5+ consecutive same-color modules in row/col
    for (let r = 0; r < size; r++) {
      let runColor = m[r][0];
      let runLen = 1;
      for (let c = 1; c < size; c++) {
        if (m[r][c] === runColor) {
          runLen++;
        } else {
          if (runLen >= 5) penalty += 3 + (runLen - 5);
          runColor = m[r][c];
          runLen = 1;
        }
      }
      if (runLen >= 5) penalty += 3 + (runLen - 5);
    }
    for (let c = 0; c < size; c++) {
      let runColor = m[0][c];
      let runLen = 1;
      for (let r = 1; r < size; r++) {
        if (m[r][c] === runColor) {
          runLen++;
        } else {
          if (runLen >= 5) penalty += 3 + (runLen - 5);
          runColor = m[r][c];
          runLen = 1;
        }
      }
      if (runLen >= 5) penalty += 3 + (runLen - 5);
    }

    // Rule 2: 2x2 blocks of same color
    for (let r = 0; r < size - 1; r++) {
      for (let c = 0; c < size - 1; c++) {
        const v = m[r][c];
        if (v === m[r][c + 1] && v === m[r + 1][c] && v === m[r + 1][c + 1]) {
          penalty += 3;
        }
      }
    }

    // Rule 3: Finder-like 1:1:3:1:1 patterns
    const matchFinderLike = (arr) => {
      let count = 0;
      for (let i = 0; i <= arr.length - 11; i++) {
        const p1 =
          arr[i] === 1 && arr[i + 1] === 0 && arr[i + 2] === 1 && arr[i + 3] === 1 &&
          arr[i + 4] === 1 && arr[i + 5] === 0 && arr[i + 6] === 1 &&
          arr[i + 7] === 0 && arr[i + 8] === 0 && arr[i + 9] === 0 && arr[i + 10] === 0;
        const p2 =
          arr[i] === 0 && arr[i + 1] === 0 && arr[i + 2] === 0 && arr[i + 3] === 0 &&
          arr[i + 4] === 1 && arr[i + 5] === 0 && arr[i + 6] === 1 && arr[i + 7] === 1 &&
          arr[i + 8] === 1 && arr[i + 9] === 0 && arr[i + 10] === 1;
        if (p1 || p2) count++;
      }
      return count * 40;
    };
    for (let r = 0; r < size; r++) penalty += matchFinderLike(m[r]);
    for (let c = 0; c < size; c++) {
      const col = new Int8Array(size);
      for (let r = 0; r < size; r++) col[r] = m[r][c];
      penalty += matchFinderLike(col);
    }

    // Rule 4: Dark/light balance
    let dark = 0;
    for (let r = 0; r < size; r++) {
      for (let c = 0; c < size; c++) dark += m[r][c];
    }
    const percent = (dark * 100) / (size * size);
    const k = Math.floor(Math.abs(percent - 50) / 5);
    penalty += k * 10;

    return penalty;
  }

  function encode(text) {
    const bytes = toUtf8Bytes(String(text));
    const version = chooseVersion(bytes.length);
    const size = version * 4 + 17;
    const codewords = buildCodewords(bytes, version);

    const base = createMatrix(size);
    const isFunc = createMatrix(size);
    placeFunctionPatterns(base, isFunc, version);
    placeDataBits(base, isFunc, codewords);

    let bestMatrix = null;
    let bestPenalty = Infinity;
    for (let mask = 0; mask < 8; mask++) {
      const candidate = applyMask(base, isFunc, mask);
      const penalty = evaluatePenalty(candidate);
      if (penalty < bestPenalty) {
        bestPenalty = penalty;
        bestMatrix = candidate;
      }
    }

    return {
      version,
      size,
      modules: bestMatrix,
    };
  }

  function toSVG(text, options) {
    const opts = Object.assign({ margin: 4, fg: '#0c1528', bg: '#ffffff' }, options);
    const { size, modules } = encode(text);
    const total = size + opts.margin * 2;
    const parts = [];

    for (let r = 0; r < size; r++) {
      let c = 0;
      while (c < size) {
        if (modules[r][c]) {
          const start = c;
          while (c < size && modules[r][c]) c++;
          const len = c - start;
          parts.push(`M${start + opts.margin},${r + opts.margin}h${len}v1h-${len}z`);
        } else {
          c++;
        }
      }
    }

    return (
      `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${total} ${total}" ` +
      `shape-rendering="crispEdges" role="img" aria-label="QR code for this AR experience">` +
      `<rect width="${total}" height="${total}" fill="${opts.bg}"/>` +
      `<path d="${parts.join('')}" fill="${opts.fg}"/>` +
      `</svg>`
    );
  }

  const api = { encode, toSVG };
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  } else {
    root.QRCode = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
