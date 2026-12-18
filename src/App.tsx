import React from 'react';
import {
  buildPastePayload,
  clampBpm,
  createStarterNotes,
  EditorTool,
  formatBarBeatTick,
  InstrumentId,
  MidiNote,
  normalizeNotes,
  NOTE_LENGTH_BEATS,
  NoteLengthOption,
  quantizeNotesList,
  TIME_SIGNATURES,
  TimeSignatureId,
} from './audio/pianoRollModel';
import { encodeMidiFile, parseMidiFile } from './audio/midiCodec';
import { WebAudioEngine } from './audio/webAudioEngine';
import { TopTransportBar } from './components/TopTransportBar';
import { PianoRollWorkspace } from './components/PianoRollWorkspace';

// Computer keyboard layout -> MIDI pitches (FL Studio style two-row typing piano)
const QWERTY_KEY_TO_MIDI: Record<string, number> = {
  KeyZ: 48, // C3
  KeyS: 49,
  KeyX: 50,
  KeyD: 51,
  KeyC: 52,
  KeyV: 53,
  KeyG: 54,
  KeyB: 55,
  KeyH: 56,
  KeyN: 57,
  KeyJ: 58,
  KeyM: 59,
  Comma: 60, // C4
  KeyQ: 60, // C4
  Digit2: 61,
  KeyW: 62,
  Digit3: 63,
  KeyE: 64,
  KeyR: 65,
  Digit5: 66,
  KeyT: 67,
  Digit6: 68,
  KeyY: 69,
  Digit7: 70,
  KeyU: 71,
  KeyI: 72, // C5
  Digit9: 73,
  KeyO: 74,
  Digit0: 75,
  KeyP: 76,
};

const STORAGE_KEY = 'fl_roll_studio_state_v1';

export default function App() {
  const audioRef = React.useRef<WebAudioEngine | null>(null);
  if (!audioRef.current) {
    audioRef.current = new WebAudioEngine();
  }
  const audioEngine = audioRef.current;

  const [notes, setNotes] = React.useState<MidiNote[]>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved) {
        const parsed = JSON.parse(saved);
        if (Array.isArray(parsed.notes) && parsed.notes.length > 0) {
          return normalizeNotes(parsed.notes);
        }
      }
    } catch {
      // Fallback to starter pattern
    }
    return createStarterNotes();
  });

  const [undoStack, setUndoStack] = React.useState<MidiNote[][]>([]);
  const [redoStack, setRedoStack] = React.useState<MidiNote[][]>([]);
  const [selectedIds, setSelectedIds] = React.useState<Set<string>>(() => new Set());
  const [clipboard, setClipboard] = React.useState<MidiNote[]>([]);

  const [bpm, setBpm] = React.useState<number>(124);
  const [timeSignature, setTimeSignature] = React.useState<TimeSignatureId>('4/4');
  const [noteLength, setNoteLength] = React.useState<NoteLengthOption>('1/4');
  const [snapEnabled, setSnapEnabled] = React.useState<boolean>(true);
  const [instrument, setInstrument] = React.useState<InstrumentId>('piano');
  const [volume, setVolume] = React.useState<number>(0.8);
  const [tool, setTool] = React.useState<EditorTool>('draw');

  const [totalBars, setTotalBars] = React.useState<number>(8);
  const [loopEnabled, setLoopEnabled] = React.useState<boolean>(true);
  const [loopStartBar, setLoopStartBar] = React.useState<number>(1);
  const [loopEndBar, setLoopEndBar] = React.useState<number>(4);

  const [zoomX, setZoomX] = React.useState<number>(96);
  const [zoomY, setZoomY] = React.useState<number>(18);

  const [isPlaying, setIsPlaying] = React.useState<boolean>(false);
  const [playheadBeat, setPlayheadBeat] = React.useState<number>(0);
  const [displayReadout, setDisplayReadout] = React.useState<string>('01:1:1');
  const [liveQwertyPitches, setLiveQwertyPitches] = React.useState<Set<number>>(() => new Set());
  const [statusBanner, setStatusBanner] = React.useState<string | null>(null);

  const beatsPerBar = TIME_SIGNATURES[timeSignature].beatsPerBar;
  const stepBeats = NOTE_LENGTH_BEATS[noteLength];

  // Persist notes cleanly
  React.useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({ notes }));
    } catch {
      // ignore storage quota
    }
  }, [notes]);

  // Sync audio engine state
  React.useEffect(() => {
    audioEngine.updateConfig({
      notes,
      bpm,
      instrument,
      loopEnabled,
      loopStartBeat: (loopStartBar - 1) * beatsPerBar,
      loopEndBeat: loopEndBar * beatsPerBar,
      totalBeats: totalBars * beatsPerBar,
    });
  }, [
    audioEngine,
    notes,
    bpm,
    instrument,
    loopEnabled,
    loopStartBar,
    loopEndBar,
    beatsPerBar,
    totalBars,
  ]);

  React.useEffect(() => {
    audioEngine.setMasterVolume(volume);
  }, [audioEngine, volume]);

  // Update header playhead readout smoothly while playing
  React.useEffect(() => {
    if (!isPlaying) {
      setDisplayReadout(formatBarBeatTick(playheadBeat, beatsPerBar));
      return;
    }
    const timer = window.setInterval(() => {
      setDisplayReadout(formatBarBeatTick(audioEngine.getCurrentBeat(), beatsPerBar));
    }, 50);
    return () => window.clearInterval(timer);
  }, [isPlaying, playheadBeat, beatsPerBar, audioEngine]);

  const commitNotes = React.useCallback((prevNotes: MidiNote[], nextNotes: MidiNote[]) => {
    const normalized = normalizeNotes(nextNotes);
    setUndoStack((st) => [...st.slice(-49), prevNotes]);
    setRedoStack([]);
    setNotes(normalized);
  }, []);

  const handleUndo = React.useCallback(() => {
    setUndoStack((st) => {
      if (st.length === 0) return st;
      const previous = st[st.length - 1];
      setRedoStack((r) => [...r, notes]);
      setNotes(previous);
      setSelectedIds(new Set());
      return st.slice(0, -1);
    });
  }, [notes]);

  const handleRedo = React.useCallback(() => {
    setRedoStack((st) => {
      if (st.length === 0) return st;
      const restored = st[st.length - 1];
      setUndoStack((u) => [...u, notes]);
      setNotes(restored);
      setSelectedIds(new Set());
      return st.slice(0, -1);
    });
  }, [notes]);

  const handleCopy = React.useCallback(() => {
    const picked = notes.filter((n) => selectedIds.has(n.id));
    if (picked.length > 0) {
      setClipboard(picked.map((n) => ({ ...n })));
      setStatusBanner(`Copied ${picked.length} note${picked.length > 1 ? 's' : ''}`);
    }
  }, [notes, selectedIds]);

  const handlePaste = React.useCallback(() => {
    if (clipboard.length === 0) return;
    const pasteBeat = isPlaying ? audioEngine.getCurrentBeat() : playheadBeat;
    const { pasted, newIds } = buildPastePayload(clipboard, pasteBeat);
    commitNotes(notes, [...notes, ...pasted]);
    setSelectedIds(newIds);
    setStatusBanner(`Pasted ${pasted.length} note${pasted.length > 1 ? 's' : ''}`);
  }, [clipboard, isPlaying, audioEngine, playheadBeat, commitNotes, notes]);

  const handleDeleteSelected = React.useCallback(() => {
    if (selectedIds.size === 0) return;
    const next = notes.filter((n) => !selectedIds.has(n.id));
    commitNotes(notes, next);
    setSelectedIds(new Set());
  }, [selectedIds, notes, commitNotes]);

  const handleQuantize = React.useCallback(() => {
    if (notes.length === 0) return;
    const next = quantizeNotesList(notes, selectedIds, stepBeats);
    commitNotes(notes, next);
    setStatusBanner(`Quantized to ${noteLength}`);
  }, [notes, selectedIds, stepBeats, commitNotes, noteLength]);

  const handleClearAll = React.useCallback(() => {
    if (notes.length === 0) return;
    commitNotes(notes, []);
    setSelectedIds(new Set());
  }, [notes, commitNotes]);

  const handleLoadDemo = React.useCallback(() => {
    const demo = createStarterNotes();
    commitNotes(notes, demo);
    setSelectedIds(new Set());
    setLoopStartBar(1);
    setLoopEndBar(4);
    setBpm(124);
    setTimeSignature('4/4');
  }, [notes, commitNotes]);

  const handleTogglePlay = React.useCallback(() => {
    if (isPlaying) {
      const pausedAt = audioEngine.pausePlayback();
      setIsPlaying(false);
      setPlayheadBeat(pausedAt);
    } else {
      const startAt =
        loopEnabled &&
        (playheadBeat < (loopStartBar - 1) * beatsPerBar || playheadBeat >= loopEndBar * beatsPerBar)
          ? (loopStartBar - 1) * beatsPerBar
          : playheadBeat;
      setPlayheadBeat(startAt);
      setIsPlaying(true);
      audioEngine.startPlayback(startAt, () => {
        setIsPlaying(false);
        setPlayheadBeat(0);
      });
    }
  }, [isPlaying, audioEngine, loopEnabled, playheadBeat, loopStartBar, loopEndBar, beatsPerBar]);

  const handleStop = React.useCallback(() => {
    audioEngine.stopPlayback();
    setIsPlaying(false);
    setPlayheadBeat(0);
    setDisplayReadout('01:1:1');
  }, [audioEngine]);

  const handleSeekPlayhead = React.useCallback(
    (beat: number) => {
      const clamped = Math.max(0, Math.min(totalBars * beatsPerBar, beat));
      setPlayheadBeat(clamped);
      setDisplayReadout(formatBarBeatTick(clamped, beatsPerBar));
      if (isPlaying) {
        audioEngine.startPlayback(clamped, () => {
          setIsPlaying(false);
          setPlayheadBeat(0);
        });
      } else {
        audioEngine.setPlayheadBeat(clamped);
      }
    },
    [totalBars, beatsPerBar, isPlaying, audioEngine],
  );

  const handleExportMidi = React.useCallback(() => {
    const bytes = encodeMidiFile(notes, bpm, timeSignature);
    const blob = new Blob([bytes.buffer as ArrayBuffer], { type: 'audio/midi' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `fl_roll_pattern_${bpm}bpm.mid`;
    a.click();
    URL.revokeObjectURL(url);
    setStatusBanner('Exported MIDI file');
  }, [notes, bpm, timeSignature]);

  const handleImportMidi = React.useCallback(
    async (file: File) => {
      try {
        const buffer = await file.arrayBuffer();
        const parsed = parseMidiFile(buffer);
        if (parsed.notes.length === 0) {
          setStatusBanner('MIDI file contains no notes');
          return;
        }
        commitNotes(notes, parsed.notes);
        setBpm(parsed.bpm);
        setTimeSignature(parsed.timeSignature);
        const maxBeat = Math.max(...parsed.notes.map((n) => n.startBeat + n.durationBeats));
        const neededBars = Math.max(4, Math.min(16, Math.ceil(maxBeat / TIME_SIGNATURES[parsed.timeSignature].beatsPerBar)));
        setTotalBars(neededBars);
        setLoopStartBar(1);
        setLoopEndBar(Math.min(neededBars, 4));
        setSelectedIds(new Set());
        setStatusBanner(`Imported ${parsed.notes.length} notes from ${file.name}`);
      } catch (err) {
        setStatusBanner(err instanceof Error ? err.message : 'Failed to parse MIDI file');
      }
    },
    [notes, commitNotes],
  );

  // Auto-dismiss status toast
  React.useEffect(() => {
    if (!statusBanner) return;
    const t = window.setTimeout(() => setStatusBanner(null), 2600);
    return () => window.clearTimeout(t);
  }, [statusBanner]);

  // Global keyboard shortcuts + typing piano
  React.useEffect(() => {
    const isTypingElement = (target: EventTarget | null) =>
      target instanceof HTMLInputElement ||
      target instanceof HTMLSelectElement ||
      target instanceof HTMLTextAreaElement;

    const onKeyDown = (e: KeyboardEvent) => {
      if (isTypingElement(e.target)) return;

      if (e.code === 'Space') {
        e.preventDefault();
        handleTogglePlay();
        return;
      }

      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
        e.preventDefault();
        if (e.shiftKey) handleRedo();
        else handleUndo();
        return;
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'y') {
        e.preventDefault();
        handleRedo();
        return;
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'c') {
        e.preventDefault();
        handleCopy();
        return;
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'v') {
        e.preventDefault();
        handlePaste();
        return;
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'a') {
        e.preventDefault();
        setSelectedIds(new Set(notes.map((n) => n.id)));
        return;
      }
      if (e.key === 'Delete' || e.key === 'Backspace') {
        e.preventDefault();
        handleDeleteSelected();
        return;
      }

      if (!e.ctrlKey && !e.metaKey && !e.altKey) {
        const lower = e.key.toLowerCase();
        if (lower === 'l') {
          setLoopEnabled((v) => !v);
          return;
        }
        // Typing piano audition (ignore repeat)
        const pitch = QWERTY_KEY_TO_MIDI[e.code];
        if (pitch !== undefined && !e.repeat) {
          audioEngine.startManualNote(pitch, 100);
          setLiveQwertyPitches((prev) => new Set(prev).add(pitch));
        }
      }
    };

    const onKeyUp = (e: KeyboardEvent) => {
      const pitch = QWERTY_KEY_TO_MIDI[e.code];
      if (pitch !== undefined) {
        audioEngine.stopManualNote(pitch);
        setLiveQwertyPitches((prev) => {
          if (!prev.has(pitch)) return prev;
          const next = new Set(prev);
          next.delete(pitch);
          return next;
        });
      }
    };

    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('keyup', onKeyUp);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('keyup', onKeyUp);
    };
  }, [
    handleTogglePlay,
    handleUndo,
    handleRedo,
    handleCopy,
    handlePaste,
    handleDeleteSelected,
    notes,
    audioEngine,
  ]);

  return (
    <div
      data-playing={isPlaying ? 'true' : 'false'}
      data-note-count={notes.length}
      data-selected-count={selectedIds.size}
      className="h-screen w-screen flex flex-col bg-[#171A1F] text-[#E6E9EE] overflow-hidden"
    >
      <TopTransportBar
        isPlaying={isPlaying}
        onTogglePlay={handleTogglePlay}
        onStop={handleStop}
        bpm={bpm}
        onChangeBpm={(val) => setBpm(clampBpm(val))}
        timeSignature={timeSignature}
        onChangeTimeSignature={(sig) => setTimeSignature(sig)}
        noteLength={noteLength}
        onChangeNoteLength={(len) => setNoteLength(len)}
        snapEnabled={snapEnabled}
        onToggleSnap={() => setSnapEnabled((s) => !s)}
        loopEnabled={loopEnabled}
        onToggleLoop={() => setLoopEnabled((l) => !l)}
        loopStartBar={loopStartBar}
        loopEndBar={loopEndBar}
        totalBars={totalBars}
        onChangeLoopRange={(s, e) => {
          setLoopStartBar(Math.max(1, Math.min(totalBars, s)));
          setLoopEndBar(Math.max(1, Math.min(totalBars, e)));
        }}
        onChangeTotalBars={(bars) => {
          setTotalBars(bars);
          setLoopEndBar((end) => Math.min(end, bars));
          setLoopStartBar((start) => Math.min(start, bars));
        }}
        instrument={instrument}
        onChangeInstrument={(inst) => setInstrument(inst)}
        volume={volume}
        onChangeVolume={(vol) => setVolume(vol)}
        playheadDisplay={displayReadout}
        tool={tool}
        onChangeTool={(t) => setTool(t)}
        canUndo={undoStack.length > 0}
        canRedo={redoStack.length > 0}
        onUndo={handleUndo}
        onRedo={handleRedo}
        selectedCount={selectedIds.size}
        totalNoteCount={notes.length}
        hasClipboard={clipboard.length > 0}
        onCopy={handleCopy}
        onPaste={handlePaste}
        onDeleteSelected={handleDeleteSelected}
        onQuantize={handleQuantize}
        onClearAll={handleClearAll}
        onLoadDemo={handleLoadDemo}
        onExportMidi={handleExportMidi}
        onImportMidi={handleImportMidi}
        zoomX={zoomX}
        zoomY={zoomY}
        onZoomX={(d) => setZoomX((z) => Math.max(40, Math.min(220, z + d)))}
        onZoomY={(d) => setZoomY((z) => Math.max(10, Math.min(34, z + d)))}
      />

      <main className="flex-1 min-h-0 flex flex-col relative">
        <PianoRollWorkspace
          notes={notes}
          selectedIds={selectedIds}
          onSelectIds={setSelectedIds}
          onPreviewNotes={(next) => setNotes(next)}
          onCommitNotes={commitNotes}
          onSeekPlayhead={handleSeekPlayhead}
          tool={tool}
          snapEnabled={snapEnabled}
          stepBeats={stepBeats}
          defaultDurationBeats={stepBeats}
          beatsPerBar={beatsPerBar}
          totalBars={totalBars}
          loopEnabled={loopEnabled}
          loopStartBar={loopStartBar}
          loopEndBar={loopEndBar}
          onChangeLoopRange={(s, e) => {
            setLoopStartBar(s);
            setLoopEndBar(e);
          }}
          isPlaying={isPlaying}
          playheadBeat={playheadBeat}
          zoomX={zoomX}
          zoomY={zoomY}
          onZoomXChange={(d) => setZoomX((z) => Math.max(40, Math.min(220, z + d)))}
          onZoomYChange={(d) => setZoomY((z) => Math.max(10, Math.min(34, z + d)))}
          audioEngine={audioEngine}
          liveQwertyPitches={liveQwertyPitches}
        />

        {statusBanner && (
          <div
            role="status"
            className="pointer-events-none absolute top-3 right-6 bg-[#23272E] border border-white/[0.14] text-white text-xs font-medium px-3 py-1.5 rounded shadow-lg"
          >
            {statusBanner}
          </div>
        )}
      </main>
    </div>
  );
}
