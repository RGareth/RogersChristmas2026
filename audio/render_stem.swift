import Foundation
import AVFoundation

/// Offline 48 kHz 32-bit float orchestral stem renderer powered by macOS CoreAudio
/// AVAudioEngine + AVAudioUnitSampler (Apple Logic Pro / GarageBand EXS24 & CoreAudio DLS).
///
/// Usage:
///   render_stem <spec.json> <output.wav>
///
/// JSON schema:
/// {
///   "instrument_type": "exs" | "dls",
///   "instrument_path": "/Library/Application Support/Logic/...",
///   "dls_program": 8,
///   "sample_rate": 48000,
///   "duration": 54.0,
///   "gain": 1.0,
///   "notes": [[start_sec, dur_sec, midi_note, velocity], ...],
///   "ccs": [[time_sec, controller, value], ...]
/// }

struct StemSpec: Decodable {
    let instrument_type: String
    let instrument_path: String
    let dls_program: Int?
    let sample_rate: Double
    let duration: Double
    let gain: Float?
    let notes: [[Double]]
    let ccs: [[Double]]?
}

enum ScheduledEventKind {
    case noteOn(note: UInt8, velocity: UInt8)
    case noteOff(note: UInt8)
    case cc(controller: UInt8, value: UInt8)
}

struct ScheduledEvent {
    let frame: Int64
    let priority: Int // 0 = cc, 1 = noteOff, 2 = noteOn
    let kind: ScheduledEventKind
}

func writeFloat32StereoWav(url: URL, sampleRate: Int, left: [Float], right: [Float]) throws {
    let numFrames = min(left.count, right.count)
    let numChannels: UInt16 = 2
    let bitsPerSample: UInt16 = 32
    let blockAlign: UInt16 = numChannels * (bitsPerSample / 8)
    let byteRate: UInt32 = UInt32(sampleRate) * UInt32(blockAlign)
    let dataSize: UInt32 = UInt32(numFrames) * UInt32(blockAlign)
    let riffSize: UInt32 = 36 + dataSize

    var data = Data(capacity: Int(44 + dataSize))
    func appendASCII(_ s: String) { data.append(contentsOf: s.utf8) }
    func appendU16(_ v: UInt16) { var le = v.littleEndian; withUnsafeBytes(of: &le) { data.append(contentsOf: $0) } }
    func appendU32(_ v: UInt32) { var le = v.littleEndian; withUnsafeBytes(of: &le) { data.append(contentsOf: $0) } }

    appendASCII("RIFF")
    appendU32(riffSize)
    appendASCII("WAVE")
    appendASCII("fmt ")
    appendU32(16)
    appendU16(3) // IEEE float
    appendU16(numChannels)
    appendU32(UInt32(sampleRate))
    appendU32(byteRate)
    appendU16(blockAlign)
    appendU16(bitsPerSample)
    appendASCII("data")
    appendU32(dataSize)

    var interleaved = [Float](repeating: 0.0, count: numFrames * 2)
    for i in 0..<numFrames {
        interleaved[i * 2] = left[i]
        interleaved[i * 2 + 1] = right[i]
    }
    interleaved.withUnsafeBufferPointer { ptr in
        data.append(UnsafeBufferPointer(start: UnsafeRawPointer(ptr.baseAddress!).assumingMemoryBound(to: UInt8.self),
                                        count: numFrames * 2 * MemoryLayout<Float>.size))
    }
    try data.write(to: url)
}

func run() throws {
    guard CommandLine.arguments.count >= 3 else {
        fputs("Usage: render_stem <spec.json> <output.wav>\n", stderr)
        exit(2)
    }
    let specURL = URL(fileURLWithPath: CommandLine.arguments[1])
    let outURL = URL(fileURLWithPath: CommandLine.arguments[2])

    let rawData = try Data(contentsOf: specURL)
    let spec = try JSONDecoder().decode(StemSpec.self, from: rawData)

    let sr = spec.sample_rate
    let totalFrames = Int64(round(spec.duration * sr))
    let gain = spec.gain ?? 1.0

    var events: [ScheduledEvent] = []
    events.reserveCapacity(spec.notes.count * 2 + (spec.ccs?.count ?? 0))

    if let ccs = spec.ccs {
        for c in ccs {
            guard c.count >= 3 else { continue }
            let f = max(Int64(0), Int64(round(c[0] * sr)))
            let ctrl = UInt8(max(0, min(127, Int(round(c[1])))))
            let val = UInt8(max(0, min(127, Int(round(c[2])))))
            events.append(ScheduledEvent(frame: f, priority: 0, kind: .cc(controller: ctrl, value: val)))
        }
    }

    for n in spec.notes {
        guard n.count >= 4 else { continue }
        let startF = max(Int64(0), Int64(round(n[0] * sr)))
        let durF = max(Int64(64), Int64(round(n[1] * sr)))
        let endF = min(totalFrames - 1, startF + durF)
        let midi = UInt8(max(0, min(127, Int(round(n[2])))))
        let vel = UInt8(max(1, min(127, Int(round(n[3])))))
        events.append(ScheduledEvent(frame: startF, priority: 2, kind: .noteOn(note: midi, velocity: vel)))
        events.append(ScheduledEvent(frame: endF, priority: 1, kind: .noteOff(note: midi)))
    }

    events.sort {
        if $0.frame != $1.frame { return $0.frame < $1.frame }
        return $0.priority < $1.priority
    }

    let format = AVAudioFormat(standardFormatWithSampleRate: sr, channels: 2)!
    let engine = AVAudioEngine()
    let sampler = AVAudioUnitSampler()
    engine.attach(sampler)
    engine.connect(sampler, to: engine.mainMixerNode, format: format)

    let instURL = URL(fileURLWithPath: spec.instrument_path)
    if spec.instrument_type == "dls" {
        let prog = UInt8(max(0, min(127, spec.dls_program ?? 0)))
        try sampler.loadSoundBankInstrument(
            at: instURL,
            program: prog,
            bankMSB: UInt8(kAUSampler_DefaultMelodicBankMSB),
            bankLSB: UInt8(kAUSampler_DefaultBankLSB)
        )
    } else {
        try sampler.loadInstrument(at: instURL)
    }

    let maxChunk: AVAudioFrameCount = 512
    try engine.enableManualRenderingMode(.offline, format: format, maximumFrameCount: maxChunk)
    try engine.start()

    // Initialize expression to full unless overridden at frame 0
    sampler.sendController(7, withValue: 120, onChannel: 0)
    sampler.sendController(11, withValue: 112, onChannel: 0)

    let buf = AVAudioPCMBuffer(pcmFormat: engine.manualRenderingFormat, frameCapacity: maxChunk)!
    var outL = [Float](repeating: 0.0, count: Int(totalFrames))
    var outR = [Float](repeating: 0.0, count: Int(totalFrames))

    var curFrame: Int64 = 0
    var evIdx = 0
    let evCount = events.count

    while curFrame < totalFrames {
        while evIdx < evCount && events[evIdx].frame <= curFrame {
            switch events[evIdx].kind {
            case .noteOn(let note, let vel):
                sampler.startNote(note, withVelocity: vel, onChannel: 0)
            case .noteOff(let note):
                sampler.stopNote(note, onChannel: 0)
            case .cc(let ctrl, let val):
                sampler.sendController(ctrl, withValue: val, onChannel: 0)
            }
            evIdx += 1
        }

        var nextBoundary = min(totalFrames, curFrame + Int64(maxChunk))
        if evIdx < evCount && events[evIdx].frame < nextBoundary {
            nextBoundary = events[evIdx].frame
        }
        let framesToRender = AVAudioFrameCount(max(1, nextBoundary - curFrame))
        let status = try engine.renderOffline(framesToRender, to: buf)
        if status == .success, let ch = buf.floatChannelData {
            let n = Int(buf.frameLength)
            let base = Int(curFrame)
            let lPtr = ch[0]
            let rPtr = ch[1]
            for i in 0..<n {
                outL[base + i] = lPtr[i] * gain
                outR[base + i] = rPtr[i] * gain
            }
        }
        curFrame += Int64(framesToRender)
    }

    engine.stop()
    try writeFloat32StereoWav(url: outURL, sampleRate: Int(round(sr)), left: outL, right: outR)
}

do {
    try run()
} catch {
    fputs("render_stem error: \(error)\n", stderr)
    exit(1)
}
