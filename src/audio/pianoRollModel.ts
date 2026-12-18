export type NoteLengthOption = '1/1' | '1/2' | '1/4' | '1/8' | '1/16' | '1/32';

export type TimeSignatureId = '4/4' | '3/4' | '6/8' | '5/4';

export type InstrumentId = 'piano' | 'synth' | 'bass' | 'epiano';

export type EditorTool = 'draw' | 'select' | 'erase';

export interface TimeSignature {
  id: TimeSignatureId;
  numerator: number;
  denominator: number;
  beatsPerBar: number; // expressed in quarter-note beats
}

export interface MidiNote {
  id: string;
  pitch: number; // MIDI note 24 (C1) .. 96 (C7)
  startBeat: number; // Quarter-note beats from bar 1 beat 1 (>= 0)
  durationBeats: number; // Duration in quarter-note beats (> 0)
  velocity: number; // 1..127
}

export const MIN_MIDI_PITCH = 24; // C1
export const MAX_MIDI_PITCH = 96; // C7 (73 keys = 6 full octaves)
export const MIN_BPM = 40;
export const MAX_BPM = 300;
export const MIN_NOTE_DURATION = 0.125; // 1/32 note in quarter beats

const NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'] as const;
const BLACK_PITCH_CLASSES = new Set([1, 3, 6, 8, 10]);

export const NOTE_LENGTH_BEATS: Record<NoteLengthOption, number> = {
  '1/1': 4,
  '1/2': 2,
  '1/4': 1,
  '1/8': 0.5,
  '1/16': 0.25,
  '1/32': 0.125,
};

export const NOTE_LENGTH_OPTIONS: NoteLengthOption[] = ['1/1', '1/2', '1/4', '1/8', '1/16', '1/32'];

export const TIME_SIGNATURES: Record<TimeSignatureId, TimeSignature> = {
  '4/4': { id: '4/4', numerator: 4, denominator: 4, beatsPerBar: 4 },
  '3/4': { id: '3/4', numerator: 3, denominator: 4, beatsPerBar: 3 },
  '6/8': { id: '6/8', numerator: 6, denominator: 8, beatsPerBar: 3 },
  '5/4': { id: '5/4', numerator: 5, denominator: 4, beatsPerBar: 5 },
};

export const INSTRUMENTS: { id: InstrumentId; label: string }[] = [
  { id: 'piano', label: 'FL Grand Piano' },
  { id: 'synth', label: 'Analog Lead Synth' },
  { id: 'bass', label: 'Deep Sub Bass' },
  { id: 'epiano', label: 'Warm Electric Keys' },
];

export function isBlackKey(pitch: number): boolean {
  return BLACK_PITCH_CLASSES.has(((pitch % 12) + 12) % 12);
}

export function midiToNoteName(pitch: number): string {
  const clamped = Math.max(0, Math.min(127, Math.round(pitch)));
  const name = NOTE_NAMES[clamped % 12];
  const octave = Math.floor(clamped / 12) - 1;
  return `${name}${octave}`;
}

export function clampPitch(pitch: number): number {
  return Math.max(MIN_MIDI_PITCH, Math.min(MAX_MIDI_PITCH, Math.round(pitch)));
}

export function clampVelocity(velocity: number): number {
  return Math.max(1, Math.min(127, Math.round(velocity)));
}

export function clampBpm(bpm: number): number {
  if (!Number.isFinite(bpm)) return 120;
  return Math.max(MIN_BPM, Math.min(MAX_BPM, Math.round(bpm)));
}

export function snapBeat(beat: number, stepBeats: number, snapEnabled: boolean): number {
  if (!snapEnabled || stepBeats <= 0) {
    return Math.max(0, Math.round(beat * 1000) / 1000);
  }
  const snapped = Math.floor(beat / stepBeats + 1e-9) * stepBeats;
  return Math.max(0, Math.round(snapped * 10000) / 10000);
}

export function snapRoundBeat(beat: number, stepBeats: number, snapEnabled: boolean): number {
  if (!snapEnabled || stepBeats <= 0) {
    return Math.max(0, Math.round(beat * 1000) / 1000);
  }
  const snapped = Math.round(beat / stepBeats) * stepBeats;
  return Math.max(0, Math.round(snapped * 10000) / 10000);
}

export function formatBarBeatTick(beat: number, beatsPerBar: number): string {
  const safeBeat = Math.max(0, beat);
  const bar = Math.floor(safeBeat / beatsPerBar) + 1;
  const beatInBar = Math.floor(safeBeat % beatsPerBar) + 1;
  const sub = Math.floor((safeBeat - Math.floor(safeBeat)) * 4) + 1;
  return `${String(bar).padStart(2, '0')}:${beatInBar}:${sub}`;
}

export function createNoteId(prefix = 'n'): string {
  return `${prefix}_${Math.random().toString(36).slice(2, 9)}_${Date.now().toString(36)}`;
}

export function normalizeNotes(notes: MidiNote[]): MidiNote[] {
  return notes
    .map((n) => ({
      id: n.id,
      pitch: clampPitch(n.pitch),
      startBeat: Math.max(0, Math.round(n.startBeat * 10000) / 10000),
      durationBeats: Math.max(MIN_NOTE_DURATION, Math.round(n.durationBeats * 10000) / 10000),
      velocity: clampVelocity(n.velocity),
    }))
    .sort((a, b) => a.startBeat - b.startBeat || a.pitch - b.pitch);
}

export function moveSelectedNotes(
  notes: MidiNote[],
  selectedIds: Set<string>,
  deltaBeat: number,
  deltaPitch: number,
  snapStep: number,
  snapEnabled: boolean,
  anchorStartBeat: number,
  anchorPitch: number,
): MidiNote[] {
  if (selectedIds.size === 0) return notes;

  const targetAnchorBeat = snapRoundBeat(Math.max(0, anchorStartBeat + deltaBeat), snapStep, snapEnabled);
  let effectiveDeltaBeat = targetAnchorBeat - anchorStartBeat;

  let minBeat = Infinity;
  let minPitch = Infinity;
  let maxPitch = -Infinity;
  for (const n of notes) {
    if (!selectedIds.has(n.id)) continue;
    if (n.startBeat < minBeat) minBeat = n.startBeat;
    if (n.pitch < minPitch) minPitch = n.pitch;
    if (n.pitch > maxPitch) maxPitch = n.pitch;
  }

  if (minBeat + effectiveDeltaBeat < 0) {
    effectiveDeltaBeat = -minBeat;
  }

  const targetAnchorPitch = clampPitch(anchorPitch + deltaPitch);
  let effectiveDeltaPitch = targetAnchorPitch - anchorPitch;
  if (minPitch + effectiveDeltaPitch < MIN_MIDI_PITCH) {
    effectiveDeltaPitch = MIN_MIDI_PITCH - minPitch;
  }
  if (maxPitch + effectiveDeltaPitch > MAX_MIDI_PITCH) {
    effectiveDeltaPitch = MAX_MIDI_PITCH - maxPitch;
  }

  return notes.map((n) => {
    if (!selectedIds.has(n.id)) return n;
    return {
      ...n,
      startBeat: Math.max(0, Math.round((n.startBeat + effectiveDeltaBeat) * 10000) / 10000),
      pitch: clampPitch(n.pitch + effectiveDeltaPitch),
    };
  });
}

export function resizeSelectedNotes(
  notes: MidiNote[],
  selectedIds: Set<string>,
  deltaDuration: number,
  snapStep: number,
  snapEnabled: boolean,
  anchorOriginalDuration: number,
): MidiNote[] {
  if (selectedIds.size === 0) return notes;
  const minDur = snapEnabled ? Math.max(MIN_NOTE_DURATION, snapStep) : MIN_NOTE_DURATION;
  const targetAnchorDur = snapEnabled
    ? Math.max(minDur, Math.round((anchorOriginalDuration + deltaDuration) / snapStep) * snapStep)
    : Math.max(MIN_NOTE_DURATION, anchorOriginalDuration + deltaDuration);
  const effectiveDelta = targetAnchorDur - anchorOriginalDuration;

  return notes.map((n) => {
    if (!selectedIds.has(n.id)) return n;
    const nextDur = Math.max(minDur, Math.round((n.durationBeats + effectiveDelta) * 10000) / 10000);
    return { ...n, durationBeats: nextDur };
  });
}

export function quantizeNotesList(
  notes: MidiNote[],
  selectedIds: Set<string>,
  stepBeats: number,
): MidiNote[] {
  const targetAll = selectedIds.size === 0;
  return normalizeNotes(
    notes.map((n) => {
      if (!targetAll && !selectedIds.has(n.id)) return n;
      const qStart = snapRoundBeat(n.startBeat, stepBeats, true);
      const qDur = Math.max(stepBeats, snapRoundBeat(n.durationBeats, stepBeats, true));
      return {
        ...n,
        startBeat: qStart,
        durationBeats: qDur,
      };
    }),
  );
}

export function buildPastePayload(
  clipboard: MidiNote[],
  pasteAtBeat: number,
): { pasted: MidiNote[]; newIds: Set<string> } {
  if (clipboard.length === 0) {
    return { pasted: [], newIds: new Set() };
  }
  const minStart = Math.min(...clipboard.map((n) => n.startBeat));
  const offset = Math.max(0, pasteAtBeat) - minStart;
  const newIds = new Set<string>();
  const pasted = clipboard.map((n) => {
    const id = createNoteId('paste');
    newIds.add(id);
    return {
      ...n,
      id,
      startBeat: Math.max(0, Math.round((n.startBeat + offset) * 10000) / 10000),
    };
  });
  return { pasted, newIds };
}

export function createStarterNotes(): MidiNote[] {
  // Musical 4-bar minor groove in C Minor / Eb Major with bass, chords, and melody
  const raw: Omit<MidiNote, 'id'>[] = [
    // Bar 1 - Cm7
    { pitch: 48, startBeat: 0, durationBeats: 2, velocity: 98 },
    { pitch: 60, startBeat: 0, durationBeats: 1.5, velocity: 88 },
    { pitch: 63, startBeat: 0, durationBeats: 1.5, velocity: 84 },
    { pitch: 67, startBeat: 0, durationBeats: 1.5, velocity: 86 },
    { pitch: 72, startBeat: 0.5, durationBeats: 0.5, velocity: 102 },
    { pitch: 75, startBeat: 1.5, durationBeats: 0.5, velocity: 96 },
    { pitch: 48, startBeat: 2, durationBeats: 1, velocity: 90 },
    { pitch: 74, startBeat: 2.5, durationBeats: 0.5, velocity: 92 },
    { pitch: 72, startBeat: 3, durationBeats: 1, velocity: 105 },

    // Bar 2 - Abmaj7
    { pitch: 44, startBeat: 4, durationBeats: 2, velocity: 96 },
    { pitch: 56, startBeat: 4, durationBeats: 1.5, velocity: 84 },
    { pitch: 60, startBeat: 4, durationBeats: 1.5, velocity: 82 },
    { pitch: 63, startBeat: 4, durationBeats: 1.5, velocity: 85 },
    { pitch: 79, startBeat: 4.5, durationBeats: 0.5, velocity: 108 },
    { pitch: 75, startBeat: 5.5, durationBeats: 0.5, velocity: 98 },
    { pitch: 44, startBeat: 6, durationBeats: 2, velocity: 90 },
    { pitch: 72, startBeat: 6.5, durationBeats: 1, velocity: 94 },

    // Bar 3 - Fm7
    { pitch: 41, startBeat: 8, durationBeats: 2, velocity: 98 },
    { pitch: 53, startBeat: 8, durationBeats: 1.5, velocity: 84 },
    { pitch: 56, startBeat: 8, durationBeats: 1.5, velocity: 82 },
    { pitch: 60, startBeat: 8, durationBeats: 1.5, velocity: 86 },
    { pitch: 72, startBeat: 8.5, durationBeats: 0.5, velocity: 104 },
    { pitch: 74, startBeat: 9.5, durationBeats: 0.5, velocity: 99 },
    { pitch: 75, startBeat: 10, durationBeats: 1, velocity: 110 },
    { pitch: 77, startBeat: 11, durationBeats: 0.5, velocity: 106 },
    { pitch: 75, startBeat: 11.5, durationBeats: 0.5, velocity: 95 },

    // Bar 4 - G7sus4 -> G7
    { pitch: 43, startBeat: 12, durationBeats: 2, velocity: 100 },
    { pitch: 55, startBeat: 12, durationBeats: 2, velocity: 85 },
    { pitch: 59, startBeat: 14, durationBeats: 1.5, velocity: 90 },
    { pitch: 62, startBeat: 12, durationBeats: 3.5, velocity: 84 },
    { pitch: 67, startBeat: 12, durationBeats: 2, velocity: 86 },
    { pitch: 74, startBeat: 12, durationBeats: 1.5, velocity: 104 },
    { pitch: 71, startBeat: 14, durationBeats: 1.5, velocity: 100 },
    { pitch: 74, startBeat: 15.5, durationBeats: 0.5, velocity: 112 },
  ];

  return normalizeNotes(raw.map((item, idx) => ({ ...item, id: `seed_${idx}` })));
}
