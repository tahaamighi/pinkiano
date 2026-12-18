import {
  clampBpm,
  clampPitch,
  clampVelocity,
  createNoteId,
  MidiNote,
  MIN_NOTE_DURATION,
  normalizeNotes,
  TimeSignatureId,
  TIME_SIGNATURES,
} from './pianoRollModel';

function writeUint32BE(out: number[], val: number): void {
  out.push((val >>> 24) & 0xff, (val >>> 16) & 0xff, (val >>> 8) & 0xff, val & 0xff);
}

function writeUint16BE(out: number[], val: number): void {
  out.push((val >>> 8) & 0xff, val & 0xff);
}

function writeVlq(out: number[], value: number): void {
  let v = Math.max(0, Math.floor(value));
  const bytes = [v & 0x7f];
  while ((v >>>= 7) > 0) {
    bytes.unshift((v & 0x7f) | 0x80);
  }
  out.push(...bytes);
}

export function encodeMidiFile(
  notes: MidiNote[],
  bpm: number,
  timeSig: TimeSignatureId = '4/4',
): Uint8Array {
  const ppqn = 480;
  const track: number[] = [];
  const sig = TIME_SIGNATURES[timeSig] ?? TIME_SIGNATURES['4/4'];

  // Tempo meta event: FF 51 03 tt tt tt (microseconds per quarter note)
  const usPerBeat = Math.round(60_000_000 / clampBpm(bpm));
  writeVlq(track, 0);
  track.push(0xff, 0x51, 0x03, (usPerBeat >>> 16) & 0xff, (usPerBeat >>> 8) & 0xff, usPerBeat & 0xff);

  // Time signature meta event: FF 58 04 nn dd cc bb
  const denomPow = Math.round(Math.log2(sig.denominator));
  writeVlq(track, 0);
  track.push(0xff, 0x58, 0x04, sig.numerator & 0xff, denomPow & 0xff, 24, 8);

  interface RawEvent {
    tick: number;
    order: number; // NoteOff before NoteOn at identical tick
    bytes: number[];
  }
  const events: RawEvent[] = [];

  for (const note of normalizeNotes(notes)) {
    const startTick = Math.max(0, Math.round(note.startBeat * ppqn));
    const endTick = Math.max(startTick + 1, Math.round((note.startBeat + note.durationBeats) * ppqn));
    const pitch = Math.max(0, Math.min(127, Math.round(note.pitch)));
    const vel = clampVelocity(note.velocity);
    events.push({ tick: startTick, order: 1, bytes: [0x90, pitch, vel] });
    events.push({ tick: endTick, order: 0, bytes: [0x80, pitch, 0] });
  }

  events.sort((a, b) => a.tick - b.tick || a.order - b.order);

  let lastTick = 0;
  for (const ev of events) {
    const delta = Math.max(0, ev.tick - lastTick);
    writeVlq(track, delta);
    track.push(...ev.bytes);
    lastTick = ev.tick;
  }

  // End of track: FF 2F 00
  writeVlq(track, 0);
  track.push(0xff, 0x2f, 0x00);

  const file: number[] = [];
  // Header chunk MThd
  file.push(0x4d, 0x54, 0x68, 0x64);
  writeUint32BE(file, 6);
  writeUint16BE(file, 0); // Format 0 single-track
  writeUint16BE(file, 1); // 1 track
  writeUint16BE(file, ppqn);

  // Track chunk MTrk
  file.push(0x4d, 0x54, 0x72, 0x6b);
  writeUint32BE(file, track.length);
  file.push(...track);

  return new Uint8Array(file);
}

export interface ParsedMidiResult {
  notes: MidiNote[];
  bpm: number;
  timeSignature: TimeSignatureId;
}

export function parseMidiFile(buffer: ArrayBuffer): ParsedMidiResult {
  const bytes = new Uint8Array(buffer);
  let pos = 0;

  const readUint32 = (): number => {
    const v =
      ((bytes[pos] << 24) >>> 0) |
      (bytes[pos + 1] << 16) |
      (bytes[pos + 2] << 8) |
      bytes[pos + 3];
    pos += 4;
    return v >>> 0;
  };
  const readUint16 = (): number => {
    const v = (bytes[pos] << 8) | bytes[pos + 1];
    pos += 2;
    return v;
  };
  const readVlq = (): number => {
    let v = 0;
    while (pos < bytes.length) {
      const b = bytes[pos++];
      v = (v << 7) | (b & 0x7f);
      if ((b & 0x80) === 0) break;
    }
    return v;
  };
  const readTag = (): string => {
    const tag = String.fromCharCode(bytes[pos], bytes[pos + 1], bytes[pos + 2], bytes[pos + 3]);
    pos += 4;
    return tag;
  };

  if (bytes.length < 14 || readTag() !== 'MThd') {
    throw new Error('Invalid MIDI file: missing MThd header.');
  }
  const headerLen = readUint32();
  const headerStart = pos;
  readUint16(); // format
  const numTracks = readUint16();
  const division = readUint16();
  if ((division & 0x8000) !== 0) {
    throw new Error('SMPTE MIDI timing is not supported.');
  }
  const ppqn = Math.max(1, division);
  pos = headerStart + headerLen;

  let bpm = 120;
  let timeSignature: TimeSignatureId = '4/4';
  const collected: MidiNote[] = [];

  for (let t = 0; t < numTracks && pos + 8 <= bytes.length; t++) {
    const tag = readTag();
    const len = readUint32();
    const trackEnd = Math.min(bytes.length, pos + len);
    if (tag !== 'MTrk') {
      pos = trackEnd;
      continue;
    }

    let absTick = 0;
    let runningStatus = 0;
    const activeByPitch = new Map<number, { startTick: number; velocity: number }[]>();

    while (pos < trackEnd) {
      absTick += readVlq();
      if (pos >= trackEnd) break;

      let status = bytes[pos];
      if (status < 0x80) {
        status = runningStatus;
      } else {
        pos++;
        if (status < 0xf0) runningStatus = status;
      }

      if (status === 0xff) {
        const metaType = bytes[pos++];
        const metaLen = readVlq();
        if (metaType === 0x51 && metaLen === 3 && pos + 3 <= trackEnd) {
          const us = (bytes[pos] << 16) | (bytes[pos + 1] << 8) | bytes[pos + 2];
          if (us > 0) bpm = clampBpm(Math.round(60_000_000 / us));
        } else if (metaType === 0x58 && metaLen >= 2 && pos + 2 <= trackEnd) {
          const num = bytes[pos];
          const den = 1 << bytes[pos + 1];
          const candidate = `${num}/${den}` as TimeSignatureId;
          if (candidate in TIME_SIGNATURES) {
            timeSignature = candidate;
          }
        }
        pos += metaLen;
      } else if (status === 0xf0 || status === 0xf7) {
        const syxLen = readVlq();
        pos += syxLen;
      } else {
        const msgType = status & 0xf0;
        const d1 = bytes[pos++] ?? 0;
        const hasTwoDataBytes = msgType !== 0xc0 && msgType !== 0xd0;
        const d2 = hasTwoDataBytes ? (bytes[pos++] ?? 0) : 0;

        if (msgType === 0x90 && d2 > 0) {
          const list = activeByPitch.get(d1) ?? [];
          list.push({ startTick: absTick, velocity: d2 });
          activeByPitch.set(d1, list);
        } else if (msgType === 0x80 || (msgType === 0x90 && d2 === 0)) {
          const list = activeByPitch.get(d1);
          const started = list?.shift();
          if (started) {
            const startBeat = started.startTick / ppqn;
            const durationBeats = Math.max(MIN_NOTE_DURATION, (absTick - started.startTick) / ppqn);
            collected.push({
              id: createNoteId('mid'),
              pitch: clampPitch(d1),
              startBeat,
              durationBeats,
              velocity: clampVelocity(started.velocity),
            });
          }
        }
      }
    }

    // Close any dangling notes at end of track
    for (const [pitch, list] of activeByPitch.entries()) {
      for (const started of list) {
        collected.push({
          id: createNoteId('mid'),
          pitch: clampPitch(pitch),
          startBeat: started.startTick / ppqn,
          durationBeats: 0.5,
          velocity: clampVelocity(started.velocity),
        });
      }
    }
    pos = trackEnd;
  }

  return {
    notes: normalizeNotes(collected),
    bpm,
    timeSignature,
  };
}
