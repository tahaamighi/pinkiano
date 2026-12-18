import test from 'node:test';
import assert from 'node:assert/strict';
import {
  buildPastePayload,
  clampBpm,
  createStarterNotes,
  formatBarBeatTick,
  isBlackKey,
  MidiNote,
  midiToNoteName,
  moveSelectedNotes,
  NOTE_LENGTH_BEATS,
  quantizeNotesList,
  resizeSelectedNotes,
  snapBeat,
} from './pianoRollModel';
import { encodeMidiFile, parseMidiFile } from './midiCodec';

test('note naming and black key detection work across octaves', () => {
  assert.equal(midiToNoteName(60), 'C4');
  assert.equal(midiToNoteName(61), 'C#4');
  assert.equal(midiToNoteName(24), 'C1');
  assert.equal(isBlackKey(60), false);
  assert.equal(isBlackKey(61), true);
  assert.equal(isBlackKey(66), true);
});

test('BPM and snap duration constants match musical divisions', () => {
  assert.equal(clampBpm(10), 40);
  assert.equal(clampBpm(500), 300);
  assert.equal(clampBpm(128), 128);
  assert.equal(NOTE_LENGTH_BEATS['1/1'], 4);
  assert.equal(NOTE_LENGTH_BEATS['1/4'], 1);
  assert.equal(NOTE_LENGTH_BEATS['1/16'], 0.25);
  assert.equal(NOTE_LENGTH_BEATS['1/32'], 0.125);
  assert.equal(snapBeat(1.37, 0.25, true), 1.25);
  assert.equal(snapBeat(1.37, 0.25, false), 1.37);
  assert.equal(formatBarBeatTick(4.5, 4), '02:1:3');
  assert.equal(formatBarBeatTick(3.0, 3), '02:1:1');
});

test('moving and resizing multiple selected notes preserves relative spacing and bounds', () => {
  const notes: MidiNote[] = [
    { id: 'a', pitch: 60, startBeat: 1, durationBeats: 1, velocity: 90 },
    { id: 'b', pitch: 64, startBeat: 1.5, durationBeats: 0.5, velocity: 85 },
    { id: 'c', pitch: 67, startBeat: 2, durationBeats: 1, velocity: 95 },
  ];
  const sel = new Set(['a', 'b']);

  const moved = moveSelectedNotes(notes, sel, 1.1, 3, 0.5, true, 1, 60);
  assert.equal(moved[0].startBeat, 2);
  assert.equal(moved[0].pitch, 63);
  assert.equal(moved[1].startBeat, 2.5);
  assert.equal(moved[1].pitch, 67);
  // Unselected note remains untouched
  assert.equal(moved[2].startBeat, 2);
  assert.equal(moved[2].pitch, 67);

  const resized = resizeSelectedNotes(moved, sel, 0.6, 0.5, true, 1);
  assert.equal(resized[0].durationBeats, 1.5);
  assert.equal(resized[1].durationBeats, 1);
});

test('quantize and paste operations produce valid structured notes', () => {
  const messy: MidiNote[] = [
    { id: '1', pitch: 60, startBeat: 0.31, durationBeats: 0.42, velocity: 100 },
    { id: '2', pitch: 67, startBeat: 1.88, durationBeats: 0.61, velocity: 92 },
  ];
  const quantized = quantizeNotesList(messy, new Set(), 0.25);
  assert.equal(quantized[0].startBeat, 0.25);
  assert.equal(quantized[0].durationBeats, 0.5);
  assert.equal(quantized[1].startBeat, 2);
  assert.equal(quantized[1].durationBeats, 0.5);

  const { pasted, newIds } = buildPastePayload(quantized, 4);
  assert.equal(pasted.length, 2);
  assert.equal(newIds.size, 2);
  assert.equal(pasted[0].startBeat, 4);
  assert.equal(pasted[1].startBeat, 5.75);
});

test('standard MIDI export and import round-trips notes, BPM, and time signature', () => {
  const starter = createStarterNotes();
  const bytes = encodeMidiFile(starter, 134, '3/4');
  const parsed = parseMidiFile(bytes.slice().buffer);

  assert.equal(parsed.bpm, 134);
  assert.equal(parsed.timeSignature, '3/4');
  assert.equal(parsed.notes.length, starter.length);
  for (let i = 0; i < starter.length; i++) {
    assert.equal(parsed.notes[i].pitch, starter[i].pitch);
    assert.ok(Math.abs(parsed.notes[i].startBeat - starter[i].startBeat) < 0.01);
    assert.ok(Math.abs(parsed.notes[i].durationBeats - starter[i].durationBeats) < 0.01);
    assert.equal(parsed.notes[i].velocity, starter[i].velocity);
  }
});
