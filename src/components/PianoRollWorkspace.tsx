import React from 'react';
import {
  clampPitch,
  clampVelocity,
  createNoteId,
  EditorTool,
  isBlackKey,
  MAX_MIDI_PITCH,
  MidiNote,
  midiToNoteName,
  MIN_MIDI_PITCH,
  MIN_NOTE_DURATION,
  moveSelectedNotes,
  resizeSelectedNotes,
  snapBeat,
} from '../audio/pianoRollModel';
import { WebAudioEngine } from '../audio/webAudioEngine';

const KEYBOARD_WIDTH = 86;
const RULER_HEIGHT = 38;
const VELOCITY_HEIGHT = 120;
const TOTAL_PITCHES = MAX_MIDI_PITCH - MIN_MIDI_PITCH + 1;

interface PianoRollWorkspaceProps {
  notes: MidiNote[];
  selectedIds: Set<string>;
  onSelectIds: (ids: Set<string>) => void;
  onPreviewNotes: (notes: MidiNote[]) => void;
  onCommitNotes: (prevNotes: MidiNote[], nextNotes: MidiNote[]) => void;
  onSeekPlayhead: (beat: number) => void;
  tool: EditorTool;
  snapEnabled: boolean;
  stepBeats: number;
  defaultDurationBeats: number;
  beatsPerBar: number;
  totalBars: number;
  loopEnabled: boolean;
  loopStartBar: number;
  loopEndBar: number;
  onChangeLoopRange: (startBar: number, endBar: number) => void;
  isPlaying: boolean;
  playheadBeat: number;
  zoomX: number; // pixels per beat
  zoomY: number; // pixels per semitone row
  onZoomXChange: (delta: number) => void;
  onZoomYChange: (delta: number) => void;
  audioEngine: WebAudioEngine;
  liveQwertyPitches: Set<number>;
}

type DragState =
  | {
      kind: 'move';
      originX: number;
      originY: number;
      anchorNote: MidiNote;
      initialNotes: MidiNote[];
      lastAuditionPitch: number;
    }
  | {
      kind: 'resize';
      originX: number;
      anchorNote: MidiNote;
      initialNotes: MidiNote[];
    }
  | {
      kind: 'marquee';
      startX: number;
      startY: number;
      currX: number;
      currY: number;
      additive: boolean;
      baseSelection: Set<string>;
    }
  | {
      kind: 'erase';
      initialNotes: MidiNote[];
      changed: boolean;
    }
  | {
      kind: 'scrub';
    }
  | {
      kind: 'loop';
      anchorBar: number;
    }
  | {
      kind: 'keyboard';
      lastPitch: number;
    }
  | {
      kind: 'velocity';
      initialNotes: MidiNote[];
    };

export const PianoRollWorkspace: React.FC<PianoRollWorkspaceProps> = ({
  notes,
  selectedIds,
  onSelectIds,
  onPreviewNotes,
  onCommitNotes,
  onSeekPlayhead,
  tool,
  snapEnabled,
  stepBeats,
  defaultDurationBeats,
  beatsPerBar,
  totalBars,
  loopEnabled,
  loopStartBar,
  loopEndBar,
  onChangeLoopRange,
  isPlaying,
  playheadBeat,
  zoomX,
  zoomY,
  onZoomXChange,
  audioEngine,
  liveQwertyPitches,
}) => {
  const containerRef = React.useRef<HTMLDivElement>(null);
  const rollCanvasRef = React.useRef<HTMLCanvasElement>(null);
  const velCanvasRef = React.useRef<HTMLCanvasElement>(null);

  const [viewport, setViewport] = React.useState({ width: 1200, height: 620 });
  const [scrollX, setScrollX] = React.useState(0);
  // Start centered around C4 (MIDI 60) -> row index = MAX_MIDI_PITCH - 60 = 36
  const [scrollY, setScrollY] = React.useState(Math.max(0, (MAX_MIDI_PITCH - 74) * zoomY));
  const [hoverInfo, setHoverInfo] = React.useState<{
    pitch: number;
    beat: number;
    hoveredNote: MidiNote | null;
    nearRightEdge: boolean;
  } | null>(null);
  const [cursorStyle, setCursorStyle] = React.useState<string>('crosshair');
  const [activeRollVelocityNote, setActiveRollVelocityNote] = React.useState<{
    pitch: number;
    velocity: number;
  } | null>(null);

  const dragRef = React.useRef<DragState | null>(null);
  const liveNotesRef = React.useRef<MidiNote[]>(notes);
  liveNotesRef.current = notes;

  const totalBeats = totalBars * beatsPerBar;
  const gridViewportWidth = Math.max(200, viewport.width - KEYBOARD_WIDTH);
  const gridViewportHeight = Math.max(160, viewport.height - RULER_HEIGHT);
  const totalGridWidth = totalBeats * zoomX;
  const totalGridHeight = TOTAL_PITCHES * zoomY;
  const maxScrollX = Math.max(0, totalGridWidth - gridViewportWidth + 40);
  const maxScrollY = Math.max(0, totalGridHeight - gridViewportHeight);

  React.useEffect(() => {
    setScrollX((sx) => Math.min(sx, maxScrollX));
  }, [maxScrollX]);

  React.useEffect(() => {
    setScrollY((sy) => Math.min(sy, maxScrollY));
  }, [maxScrollY]);

  React.useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const w = Math.floor(entry.contentRect.width);
        const h = Math.floor(entry.contentRect.height);
        setViewport({ width: Math.max(320, w), height: Math.max(240, h) });
      }
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const pitchToY = React.useCallback(
    (pitch: number) => RULER_HEIGHT + (MAX_MIDI_PITCH - pitch) * zoomY - scrollY,
    [zoomY, scrollY],
  );

  const yToPitch = React.useCallback(
    (y: number) => {
      const row = Math.floor((y - RULER_HEIGHT + scrollY) / zoomY);
      return clampPitch(MAX_MIDI_PITCH - row);
    },
    [zoomY, scrollY],
  );

  const beatToX = React.useCallback(
    (beat: number) => KEYBOARD_WIDTH + beat * zoomX - scrollX,
    [zoomX, scrollX],
  );

  const xToBeat = React.useCallback(
    (x: number) => Math.max(0, (x - KEYBOARD_WIDTH + scrollX) / zoomX),
    [zoomX, scrollX],
  );

  const findNoteAt = React.useCallback(
    (x: number, y: number): { note: MidiNote; nearRightEdge: boolean } | null => {
      if (x < KEYBOARD_WIDTH || y < RULER_HEIGHT) return null;
      const pitch = yToPitch(y);
      const beat = xToBeat(x);
      for (let i = liveNotesRef.current.length - 1; i >= 0; i--) {
        const n = liveNotesRef.current[i];
        if (n.pitch !== pitch) continue;
        if (beat >= n.startBeat && beat <= n.startBeat + n.durationBeats) {
          const rightPx = beatToX(n.startBeat + n.durationBeats);
          const nearRightEdge = rightPx - x <= 9;
          return { note: n, nearRightEdge };
        }
      }
      return null;
    },
    [yToPitch, xToBeat, beatToX],
  );

  // Selected note average velocity for header inspector slider
  const selectedNotesList = React.useMemo(
    () => notes.filter((n) => selectedIds.has(n.id)),
    [notes, selectedIds],
  );
  const selectedAvgVelocity = React.useMemo(() => {
    if (selectedNotesList.length === 0) return 96;
    const sum = selectedNotesList.reduce((acc, n) => acc + n.velocity, 0);
    return Math.round(sum / selectedNotesList.length);
  }, [selectedNotesList]);

  // Helper to update velocity via header slider
  const handleSelectedVelocitySlider = (val: number) => {
    const v = clampVelocity(val);
    const prev = notes;
    const targetAll = selectedIds.size === 0;
    const next = notes.map((n) => (targetAll || selectedIds.has(n.id) ? { ...n, velocity: v } : n));
    onCommitNotes(prev, next);
  };

  // Render Piano Roll & Ruler & Keyboard Canvas
  const drawRoll = React.useCallback(
    (liveBeat: number, activePlaybackPitches: Set<number>) => {
      const canvas = rollCanvasRef.current;
      if (!canvas) return;
      const dpr = window.devicePixelRatio || 1;
      const w = viewport.width;
      const h = viewport.height;
      if (canvas.width !== Math.floor(w * dpr) || canvas.height !== Math.floor(h * dpr)) {
        canvas.width = Math.floor(w * dpr);
        canvas.height = Math.floor(h * dpr);
      }
      const ctx = canvas.getContext('2d');
      if (!ctx) return;

      ctx.save();
      ctx.scale(dpr, dpr);
      ctx.clearRect(0, 0, w, h);

      // 1. Grid Pitch Lanes Background
      ctx.save();
      ctx.beginPath();
      ctx.rect(KEYBOARD_WIDTH, RULER_HEIGHT, w - KEYBOARD_WIDTH, h - RULER_HEIGHT);
      ctx.clip();

      const firstVisiblePitch = Math.min(
        MAX_MIDI_PITCH,
        MAX_MIDI_PITCH - Math.floor(scrollY / zoomY) + 1,
      );
      const lastVisiblePitch = Math.max(
        MIN_MIDI_PITCH,
        MAX_MIDI_PITCH - Math.ceil((scrollY + h - RULER_HEIGHT) / zoomY) - 1,
      );

      for (let p = firstVisiblePitch; p >= lastVisiblePitch; p--) {
        const y = pitchToY(p);
        const black = isBlackKey(p);
        ctx.fillStyle = black ? '#15181E' : '#1C2028';
        ctx.fillRect(KEYBOARD_WIDTH, y, w - KEYBOARD_WIDTH, zoomY);

        if (hoverInfo && hoverInfo.pitch === p) {
          ctx.fillStyle = 'rgba(108, 212, 139, 0.05)';
          ctx.fillRect(KEYBOARD_WIDTH, y, w - KEYBOARD_WIDTH, zoomY);
        }

        // Row bottom hairline
        ctx.strokeStyle = p % 12 === 0 ? 'rgba(255,255,255,0.14)' : 'rgba(255,255,255,0.045)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(KEYBOARD_WIDTH, y + zoomY);
        ctx.lineTo(w, y + zoomY);
        ctx.stroke();
      }

      // 2. Vertical Grid Lines (Bars, Beats, Snap Subdivisions)
      const subStep = Math.min(stepBeats, 1);
      const startBeat = Math.max(0, Math.floor(scrollX / zoomX / subStep) * subStep);
      const endBeat = Math.min(totalBeats, Math.ceil((scrollX + w - KEYBOARD_WIDTH) / zoomX) + 1);

      const minStepPx = 8;
      const drawStep = subStep * zoomX >= minStepPx ? subStep : 0.5 * zoomX >= minStepPx ? 0.5 : 1;

      for (let b = Math.floor(startBeat); b <= endBeat; b += drawStep) {
        const roundedB = Math.round(b * 10000) / 10000;
        const x = beatToX(roundedB);
        if (x < KEYBOARD_WIDTH - 2 || x > w + 2) continue;

        const isBar = Math.abs(roundedB % beatsPerBar) < 1e-4;
        const isBeat = Math.abs(roundedB % 1) < 1e-4;
        ctx.strokeStyle = isBar
          ? 'rgba(255,255,255,0.22)'
          : isBeat
            ? 'rgba(255,255,255,0.10)'
            : 'rgba(255,255,255,0.04)';
        ctx.lineWidth = isBar ? 1.2 : 1;
        ctx.beginPath();
        ctx.moveTo(Math.round(x) + 0.5, RULER_HEIGHT);
        ctx.lineTo(Math.round(x) + 0.5, h);
        ctx.stroke();
      }

      // Loop Region Shading inside grid
      if (loopEnabled) {
        const lx1 = beatToX((loopStartBar - 1) * beatsPerBar);
        const lx2 = beatToX(loopEndBar * beatsPerBar);
        ctx.fillStyle = 'rgba(245, 158, 11, 0.045)';
        ctx.fillRect(lx1, RULER_HEIGHT, Math.max(0, lx2 - lx1), h - RULER_HEIGHT);
      }

      // 3. Hover Ghost Note Preview (Draw mode)
      if (tool === 'draw' && hoverInfo && !hoverInfo.hoveredNote && !dragRef.current) {
        const snappedStart = snapBeat(hoverInfo.beat, stepBeats, snapEnabled);
        const gx = beatToX(snappedStart);
        const gy = pitchToY(hoverInfo.pitch) + 1;
        const gw = Math.max(6, defaultDurationBeats * zoomX - 1);
        const gh = Math.max(6, zoomY - 2);
        ctx.fillStyle = 'rgba(108, 212, 139, 0.22)';
        ctx.strokeStyle = 'rgba(108, 212, 139, 0.6)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.roundRect(gx, gy, gw, gh, 3);
        ctx.fill();
        ctx.stroke();
      }

      // 4. MIDI Note Blocks
      for (const note of notes) {
        if (note.pitch < lastVisiblePitch || note.pitch > firstVisiblePitch) continue;
        const nx = beatToX(note.startBeat);
        const nw = Math.max(6, note.durationBeats * zoomX - 1);
        if (nx + nw < KEYBOARD_WIDTH || nx > w) continue;
        const ny = pitchToY(note.pitch) + 1;
        const nh = Math.max(6, zoomY - 2);
        const isSel = selectedIds.has(note.id);
        const isSounding =
          isPlaying &&
          liveBeat >= note.startBeat &&
          liveBeat < note.startBeat + note.durationBeats;

        const velFactor = 0.52 + 0.48 * (note.velocity / 127);

        let fillCol: string;
        let borderCol: string;
        if (isSounding) {
          fillCol = '#9EF0B6';
          borderCol = '#FFFFFF';
        } else if (isSel) {
          fillCol = '#F59E0B';
          borderCol = '#FEF3C7';
        } else {
          const r = Math.round(78 * velFactor + 30);
          const g = Math.round(188 * velFactor + 35);
          const b = Math.round(118 * velFactor + 30);
          fillCol = `rgb(${r}, ${g}, ${b})`;
          borderCol = 'rgba(220, 252, 231, 0.45)';
        }

        ctx.fillStyle = fillCol;
        ctx.beginPath();
        ctx.roundRect(nx, ny, nw, nh, 3);
        ctx.fill();

        // Top gloss highlight
        ctx.fillStyle = 'rgba(255,255,255,0.16)';
        ctx.fillRect(nx + 1, ny + 1, Math.max(0, nw - 2), Math.min(3, nh * 0.25));

        // Velocity bar inside bottom of note
        const velBarW = Math.max(2, (nw - 4) * (note.velocity / 127));
        ctx.fillStyle = isSel ? 'rgba(17,20,24,0.45)' : 'rgba(12, 24, 16, 0.38)';
        ctx.fillRect(nx + 2, ny + nh - 4, velBarW, 2);

        // Outline
        ctx.strokeStyle = borderCol;
        ctx.lineWidth = isSel || isSounding ? 1.5 : 1;
        ctx.beginPath();
        ctx.roundRect(nx + 0.5, ny + 0.5, nw - 1, nh - 1, 3);
        ctx.stroke();

        // Right resize edge tick
        if (nw >= 14) {
          ctx.fillStyle = 'rgba(0,0,0,0.28)';
          ctx.fillRect(nx + nw - 4, ny + 3, 2, Math.max(2, nh - 6));
        }

        // Note pitch text
        if (nw >= 26 && nh >= 11) {
          ctx.fillStyle = '#0D1510';
          ctx.font = `600 ${Math.min(11, Math.max(8, Math.floor(nh * 0.62)))}px "JetBrains Mono", monospace`;
          ctx.textBaseline = 'middle';
          ctx.fillText(midiToNoteName(note.pitch), nx + 5, ny + nh / 2, nw - 10);
        }
      }

      // 5. Marquee Selection Box
      if (dragRef.current?.kind === 'marquee') {
        const m = dragRef.current;
        const rx = Math.min(m.startX, m.currX);
        const ry = Math.min(m.startY, m.currY);
        const rw = Math.abs(m.currX - m.startX);
        const rh = Math.abs(m.currY - m.startY);
        ctx.fillStyle = 'rgba(245, 158, 11, 0.14)';
        ctx.strokeStyle = '#F59E0B';
        ctx.lineWidth = 1.2;
        ctx.fillRect(rx, ry, rw, rh);
        ctx.strokeRect(rx, ry, rw, rh);
      }

      // 6. Vertical Playhead Line
      const px = beatToX(liveBeat);
      if (px >= KEYBOARD_WIDTH && px <= w) {
        ctx.strokeStyle = '#F59E0B';
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(px, RULER_HEIGHT);
        ctx.lineTo(px, h);
        ctx.stroke();
      }
      ctx.restore(); // end grid clip

      // 7. Left Piano Keyboard Gutter
      ctx.save();
      ctx.beginPath();
      ctx.rect(0, RULER_HEIGHT, KEYBOARD_WIDTH, h - RULER_HEIGHT);
      ctx.clip();
      ctx.fillStyle = '#14171C';
      ctx.fillRect(0, RULER_HEIGHT, KEYBOARD_WIDTH, h - RULER_HEIGHT);

      for (let p = firstVisiblePitch; p >= lastVisiblePitch; p--) {
        const y = pitchToY(p);
        const black = isBlackKey(p);
        const active =
          activePlaybackPitches.has(p) ||
          liveQwertyPitches.has(p) ||
          (hoverInfo?.pitch === p);

        if (black) {
          ctx.fillStyle = activePlaybackPitches.has(p) || liveQwertyPitches.has(p) ? '#6CD48B' : '#1A1D24';
          ctx.fillRect(0, y, KEYBOARD_WIDTH * 0.64, zoomY - 0.5);
          ctx.fillStyle = '#242933';
          ctx.fillRect(KEYBOARD_WIDTH * 0.64, y, KEYBOARD_WIDTH * 0.36, zoomY);
        } else {
          ctx.fillStyle =
            activePlaybackPitches.has(p) || liveQwertyPitches.has(p)
              ? '#6CD48B'
              : active
                ? '#E7ECF4'
                : '#D4DBE6';
          ctx.fillRect(0, y, KEYBOARD_WIDTH - 1, zoomY - 0.8);
        }

        ctx.strokeStyle = 'rgba(0,0,0,0.35)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(0, y + zoomY);
        ctx.lineTo(KEYBOARD_WIDTH, y + zoomY);
        ctx.stroke();

        // Octave & C label, plus active hovered/played note label
        if (p % 12 === 0 || active) {
          ctx.fillStyle =
            black && !(activePlaybackPitches.has(p) || liveQwertyPitches.has(p))
              ? '#E6E9EE'
              : '#111418';
          ctx.font = `700 ${Math.min(11, Math.max(8, Math.floor(zoomY * 0.65)))}px "JetBrains Mono", monospace`;
          ctx.textBaseline = 'middle';
          ctx.textAlign = 'right';
          ctx.fillText(midiToNoteName(p), KEYBOARD_WIDTH - 6, y + zoomY / 2);
          ctx.textAlign = 'left';
        }
      }
      ctx.restore();

      // 8. Top Ruler (Loop Bar + Bar Numbers + Playhead Head)
      ctx.save();
      ctx.fillStyle = '#1D2128';
      ctx.fillRect(KEYBOARD_WIDTH, 0, w - KEYBOARD_WIDTH, RULER_HEIGHT);

      ctx.beginPath();
      ctx.rect(KEYBOARD_WIDTH, 0, w - KEYBOARD_WIDTH, RULER_HEIGHT);
      ctx.clip();

      // Loop Region Bar (top 11px of ruler)
      if (loopEnabled) {
        const lx1 = beatToX((loopStartBar - 1) * beatsPerBar);
        const lx2 = beatToX(loopEndBar * beatsPerBar);
        ctx.fillStyle = 'rgba(245, 158, 11, 0.28)';
        ctx.fillRect(lx1, 0, Math.max(2, lx2 - lx1), 11);
        ctx.fillStyle = '#F59E0B';
        ctx.fillRect(lx1, 9, Math.max(2, lx2 - lx1), 2);
      } else {
        ctx.fillStyle = '#15181E';
        ctx.fillRect(KEYBOARD_WIDTH, 0, w - KEYBOARD_WIDTH, 11);
      }

      for (let bar = 0; bar < totalBars; bar++) {
        const bx = beatToX(bar * beatsPerBar);
        if (bx > w + 40) break;
        ctx.strokeStyle = 'rgba(255,255,255,0.24)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(Math.round(bx) + 0.5, 11);
        ctx.lineTo(Math.round(bx) + 0.5, RULER_HEIGHT);
        ctx.stroke();

        ctx.fillStyle = '#C9D0DC';
        ctx.font = '600 11px "JetBrains Mono", monospace';
        ctx.textBaseline = 'middle';
        ctx.fillText(`${bar + 1}`, bx + 6, 25);
      }

      // Playhead Marker on Ruler
      if (px >= KEYBOARD_WIDTH - 6 && px <= w + 6) {
        ctx.fillStyle = '#F59E0B';
        ctx.beginPath();
        ctx.moveTo(px - 6, 12);
        ctx.lineTo(px + 6, 12);
        ctx.lineTo(px, 24);
        ctx.closePath();
        ctx.fill();
      }
      ctx.restore();

      // Top-left Corner Box
      ctx.fillStyle = '#20242B';
      ctx.fillRect(0, 0, KEYBOARD_WIDTH, RULER_HEIGHT);
      ctx.strokeStyle = 'rgba(255,255,255,0.1)';
      ctx.lineWidth = 1;
      ctx.strokeRect(0.5, 0.5, KEYBOARD_WIDTH - 1, RULER_HEIGHT - 1);
      ctx.fillStyle = '#9BA3B0';
      ctx.font = '600 10px "JetBrains Mono", monospace';
      ctx.textBaseline = 'middle';
      ctx.fillText('KEYS', 26, RULER_HEIGHT / 2);

      ctx.restore();
    },
    [
      viewport,
      scrollX,
      scrollY,
      zoomX,
      zoomY,
      notes,
      selectedIds,
      hoverInfo,
      tool,
      snapEnabled,
      stepBeats,
      defaultDurationBeats,
      beatsPerBar,
      totalBars,
      loopEnabled,
      loopStartBar,
      loopEndBar,
      isPlaying,
      liveQwertyPitches,
      pitchToY,
      beatToX,
      totalBeats,
    ],
  );

  // Render Bottom Velocity Editor Canvas aligned with Grid
  const drawVelocity = React.useCallback(
    (liveBeat: number) => {
      const canvas = velCanvasRef.current;
      if (!canvas) return;
      const dpr = window.devicePixelRatio || 1;
      const w = viewport.width;
      const h = VELOCITY_HEIGHT;
      if (canvas.width !== Math.floor(w * dpr) || canvas.height !== Math.floor(h * dpr)) {
        canvas.width = Math.floor(w * dpr);
        canvas.height = Math.floor(h * dpr);
      }
      const ctx = canvas.getContext('2d');
      if (!ctx) return;

      ctx.save();
      ctx.scale(dpr, dpr);
      ctx.fillStyle = '#15181D';
      ctx.fillRect(0, 0, w, h);

      // Left Gutter Label
      ctx.fillStyle = '#1D2128';
      ctx.fillRect(0, 0, KEYBOARD_WIDTH, h);
      ctx.strokeStyle = 'rgba(255,255,255,0.08)';
      ctx.beginPath();
      ctx.moveTo(KEYBOARD_WIDTH + 0.5, 0);
      ctx.lineTo(KEYBOARD_WIDTH + 0.5, h);
      ctx.stroke();

      ctx.fillStyle = '#8A93A2';
      ctx.font = '600 10px "JetBrains Mono", monospace';
      ctx.fillText('127', KEYBOARD_WIDTH - 26, 14);
      ctx.fillText('64', KEYBOARD_WIDTH - 20, h * 0.52);
      ctx.fillText('0', KEYBOARD_WIDTH - 14, h - 8);

      // Grid area clip
      ctx.save();
      ctx.beginPath();
      ctx.rect(KEYBOARD_WIDTH, 0, w - KEYBOARD_WIDTH, h);
      ctx.clip();

      // Horizontal guide lines (50%, 75%)
      ctx.strokeStyle = 'rgba(255,255,255,0.05)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(KEYBOARD_WIDTH, h * 0.5);
      ctx.lineTo(w, h * 0.5);
      ctx.stroke();

      // Bar lines
      for (let b = 0; b <= totalBeats; b += beatsPerBar) {
        const x = beatToX(b);
        if (x < KEYBOARD_WIDTH - 2 || x > w + 2) continue;
        ctx.strokeStyle = 'rgba(255,255,255,0.12)';
        ctx.beginPath();
        ctx.moveTo(Math.round(x) + 0.5, 0);
        ctx.lineTo(Math.round(x) + 0.5, h);
        ctx.stroke();
      }

      // Velocity Stems
      const padTop = 10;
      const padBot = 6;
      const usableH = h - padTop - padBot;

      for (const note of notes) {
        const nx = beatToX(note.startBeat);
        if (nx < KEYBOARD_WIDTH - 10 || nx > w + 10) continue;
        const isSel = selectedIds.has(note.id);
        const ratio = note.velocity / 127;
        const topY = h - padBot - ratio * usableH;

        ctx.strokeStyle = isSel ? '#F59E0B' : '#6CD48B';
        ctx.lineWidth = isSel ? 3 : 2;
        ctx.beginPath();
        ctx.moveTo(nx + 4, h - padBot);
        ctx.lineTo(nx + 4, topY);
        ctx.stroke();

        ctx.fillStyle = isSel ? '#FCD34D' : '#A7F3D0';
        ctx.beginPath();
        ctx.arc(nx + 4, topY, isSel ? 4.5 : 3.5, 0, Math.PI * 2);
        ctx.fill();
      }

      // Playhead line
      const px = beatToX(liveBeat);
      if (px >= KEYBOARD_WIDTH && px <= w) {
        ctx.strokeStyle = '#F59E0B';
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.moveTo(px, 0);
        ctx.lineTo(px, h);
        ctx.stroke();
      }
      ctx.restore();
      ctx.restore();
    },
    [viewport.width, notes, selectedIds, totalBeats, beatsPerBar, beatToX],
  );

  // Sync static draw & frame-independent RAF playhead animation loop
  React.useEffect(() => {
    let rafId: number | null = null;
    if (isPlaying) {
      const frame = () => {
        const liveBeat = audioEngine.getCurrentBeat();
        const activePitches = audioEngine.getActivePlaybackPitches();
        drawRoll(liveBeat, activePitches);
        drawVelocity(liveBeat);
        rafId = requestAnimationFrame(frame);
      };
      rafId = requestAnimationFrame(frame);
    } else {
      drawRoll(playheadBeat, new Set());
      drawVelocity(playheadBeat);
    }
    return () => {
      if (rafId !== null) cancelAnimationFrame(rafId);
    };
  }, [isPlaying, playheadBeat, audioEngine, drawRoll, drawVelocity]);

  // Pointer helpers
  const getLocalCoords = (canvas: HTMLCanvasElement, e: React.MouseEvent | React.PointerEvent) => {
    const rect = canvas.getBoundingClientRect();
    return { x: e.clientX - rect.left, y: e.clientY - rect.top };
  };

  const handleRollPointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const canvas = rollCanvasRef.current;
    if (!canvas) return;
    canvas.setPointerCapture(e.pointerId);
    const { x, y } = getLocalCoords(canvas, e);

    // 1. Top Loop Bar (y < 12) -> Drag Loop Region across bars; Lower Ruler -> Seek playhead
    if (y < 12 && x >= KEYBOARD_WIDTH) {
      const bar = Math.max(1, Math.min(totalBars, Math.floor(xToBeat(x) / beatsPerBar) + 1));
      onChangeLoopRange(bar, bar);
      dragRef.current = { kind: 'loop', anchorBar: bar };
      return;
    }

    if (y < RULER_HEIGHT && x >= KEYBOARD_WIDTH) {
      const beat = snapBeat(xToBeat(x), stepBeats, snapEnabled);
      onSeekPlayhead(beat);
      dragRef.current = { kind: 'scrub' };
      return;
    }

    // 2. Left Keyboard Gutter click -> Play note live
    if (x < KEYBOARD_WIDTH && y >= RULER_HEIGHT) {
      const pitch = yToPitch(y);
      audioEngine.startManualNote(pitch, 100);
      dragRef.current = { kind: 'keyboard', lastPitch: pitch };
      return;
    }

    if (x < KEYBOARD_WIDTH || y < RULER_HEIGHT) return;

    const hit = findNoteAt(x, y);

    // 3. Right-click OR Erase tool -> Delete note(s)
    if (e.button === 2 || tool === 'erase') {
      const snapshot = notes;
      let next = notes;
      let changed = false;
      if (hit) {
        next = notes.filter((n) => n.id !== hit.note.id);
        changed = true;
        onPreviewNotes(next);
      }
      dragRef.current = { kind: 'erase', initialNotes: snapshot, changed };
      return;
    }

    // 4. Select tool or Shift-click on empty grid -> Marquee selection
    if (tool === 'select' && !hit) {
      const base = e.shiftKey ? new Set(selectedIds) : new Set<string>();
      if (!e.shiftKey) onSelectIds(new Set());
      dragRef.current = {
        kind: 'marquee',
        startX: x,
        startY: y,
        currX: x,
        currY: y,
        additive: e.shiftKey,
        baseSelection: base,
      };
      return;
    }

    // 5. Clicking on existing note -> Resize right edge OR Move OR Multi-select toggle
    if (hit) {
      const { note, nearRightEdge } = hit;
      let activeSel = new Set(selectedIds);
      if (e.shiftKey) {
        if (activeSel.has(note.id)) activeSel.delete(note.id);
        else activeSel.add(note.id);
        onSelectIds(activeSel);
      } else if (!activeSel.has(note.id)) {
        activeSel = new Set([note.id]);
        onSelectIds(activeSel);
      }

      if (nearRightEdge) {
        dragRef.current = {
          kind: 'resize',
          originX: x,
          anchorNote: { ...note },
          initialNotes: notes,
        };
      } else {
        audioEngine.auditionNote(note.pitch, note.velocity, 0.22);
        dragRef.current = {
          kind: 'move',
          originX: x,
          originY: y,
          anchorNote: { ...note },
          initialNotes: notes,
          lastAuditionPitch: note.pitch,
        };
      }
      return;
    }

    // 6. Empty Grid Left-click in Draw mode:
    // Shift+drag marquee OR create a new note & immediately allow dragging it
    if (e.shiftKey) {
      dragRef.current = {
        kind: 'marquee',
        startX: x,
        startY: y,
        currX: x,
        currY: y,
        additive: true,
        baseSelection: new Set(selectedIds),
      };
      return;
    }

    const pitch = yToPitch(y);
    const beat = snapBeat(xToBeat(x), stepBeats, snapEnabled);
    const newNote: MidiNote = {
      id: createNoteId('note'),
      pitch,
      startBeat: beat,
      durationBeats: Math.max(MIN_NOTE_DURATION, defaultDurationBeats),
      velocity: 96,
    };
    const nextNotes = [...notes, newNote];
    audioEngine.auditionNote(pitch, 96, 0.24);
    onSelectIds(new Set([newNote.id]));
    onCommitNotes(notes, nextNotes);
    dragRef.current = {
      kind: 'move',
      originX: x,
      originY: y,
      anchorNote: { ...newNote },
      initialNotes: nextNotes,
      lastAuditionPitch: pitch,
    };
  };

  const handleRollPointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const canvas = rollCanvasRef.current;
    if (!canvas) return;
    const { x, y } = getLocalCoords(canvas, e);

    const drag = dragRef.current;
    if (drag) {
      if (drag.kind === 'loop') {
        const bar = Math.max(1, Math.min(totalBars, Math.floor(xToBeat(x) / beatsPerBar) + 1));
        onChangeLoopRange(Math.min(drag.anchorBar, bar), Math.max(drag.anchorBar, bar));
        return;
      }
      if (drag.kind === 'scrub') {
        const beat = snapBeat(xToBeat(x), stepBeats, snapEnabled);
        onSeekPlayhead(beat);
        return;
      }
      if (drag.kind === 'keyboard') {
        const pitch = yToPitch(y);
        if (pitch !== drag.lastPitch) {
          audioEngine.stopManualNote(drag.lastPitch);
          audioEngine.startManualNote(pitch, 100);
          drag.lastPitch = pitch;
        }
        return;
      }
      if (drag.kind === 'erase') {
        const hit = findNoteAt(x, y);
        if (hit) {
          const next = liveNotesRef.current.filter((n) => n.id !== hit.note.id);
          drag.changed = true;
          onPreviewNotes(next);
        }
        return;
      }
      if (drag.kind === 'marquee') {
        drag.currX = x;
        drag.currY = y;
        const minX = Math.min(drag.startX, drag.currX);
        const maxX = Math.max(drag.startX, drag.currX);
        const minY = Math.min(drag.startY, drag.currY);
        const maxY = Math.max(drag.startY, drag.currY);
        const nextSel = new Set(drag.baseSelection);
        for (const n of liveNotesRef.current) {
          const nx1 = beatToX(n.startBeat);
          const nx2 = beatToX(n.startBeat + n.durationBeats);
          const ny1 = pitchToY(n.pitch);
          const ny2 = ny1 + zoomY;
          if (nx2 >= minX && nx1 <= maxX && ny2 >= minY && ny1 <= maxY) {
            nextSel.add(n.id);
          }
        }
        onSelectIds(nextSel);
        drawRoll(playheadBeat, audioEngine.getActivePlaybackPitches());
        return;
      }
      if (drag.kind === 'move') {
        const deltaBeat = (x - drag.originX) / zoomX;
        const deltaPitch = Math.round(-(y - drag.originY) / zoomY);
        const moved = moveSelectedNotes(
          drag.initialNotes,
          selectedIds,
          deltaBeat,
          deltaPitch,
          stepBeats,
          snapEnabled,
          drag.anchorNote.startBeat,
          drag.anchorNote.pitch,
        );
        const movedAnchor = moved.find((n) => n.id === drag.anchorNote.id);
        if (movedAnchor && movedAnchor.pitch !== drag.lastAuditionPitch) {
          audioEngine.auditionNote(movedAnchor.pitch, movedAnchor.velocity, 0.16);
          drag.lastAuditionPitch = movedAnchor.pitch;
        }
        onPreviewNotes(moved);
        return;
      }
      if (drag.kind === 'resize') {
        const deltaDur = (x - drag.originX) / zoomX;
        const resized = resizeSelectedNotes(
          drag.initialNotes,
          selectedIds,
          deltaDur,
          stepBeats,
          snapEnabled,
          drag.anchorNote.durationBeats,
        );
        onPreviewNotes(resized);
        return;
      }
    }

    // Hover feedback
    if (x >= KEYBOARD_WIDTH && y >= RULER_HEIGHT) {
      const pitch = yToPitch(y);
      const beat = xToBeat(x);
      const hit = findNoteAt(x, y);
      setHoverInfo({
        pitch,
        beat,
        hoveredNote: hit?.note ?? null,
        nearRightEdge: Boolean(hit?.nearRightEdge),
      });
      if (tool === 'erase') setCursorStyle('not-allowed');
      else if (hit?.nearRightEdge) setCursorStyle('ew-resize');
      else if (hit) setCursorStyle('grab');
      else if (tool === 'select') setCursorStyle('default');
      else setCursorStyle('crosshair');
    } else if (x >= KEYBOARD_WIDTH && y < RULER_HEIGHT) {
      setHoverInfo(null);
      setCursorStyle('ew-resize');
    } else if (x < KEYBOARD_WIDTH && y >= RULER_HEIGHT) {
      const pitch = yToPitch(y);
      setHoverInfo({ pitch, beat: 0, hoveredNote: null, nearRightEdge: false });
      setCursorStyle('pointer');
    } else {
      setHoverInfo(null);
      setCursorStyle('default');
    }
  };

  const handleRollPointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const canvas = rollCanvasRef.current;
    if (canvas && canvas.hasPointerCapture(e.pointerId)) {
      canvas.releasePointerCapture(e.pointerId);
    }
    const drag = dragRef.current;
    dragRef.current = null;
    if (!drag) return;

    if (drag.kind === 'keyboard') {
      audioEngine.stopManualNote(drag.lastPitch);
      return;
    }
    if (drag.kind === 'erase' && drag.changed) {
      onCommitNotes(drag.initialNotes, liveNotesRef.current);
      return;
    }
    if (drag.kind === 'move' || drag.kind === 'resize') {
      const changed = JSON.stringify(drag.initialNotes) !== JSON.stringify(liveNotesRef.current);
      if (changed) {
        onCommitNotes(drag.initialNotes, liveNotesRef.current);
      }
    }
  };

  const handleVelocityPointer = (e: React.PointerEvent<HTMLCanvasElement>, isStart: boolean) => {
    const canvas = velCanvasRef.current;
    if (!canvas) return;
    if (isStart) {
      canvas.setPointerCapture(e.pointerId);
      dragRef.current = { kind: 'velocity', initialNotes: notes };
    }
    if (!dragRef.current || dragRef.current.kind !== 'velocity') return;

    const { x, y } = getLocalCoords(canvas, e);
    if (x < KEYBOARD_WIDTH) return;
    const beat = xToBeat(x);
    const padTop = 10;
    const padBot = 6;
    const usableH = VELOCITY_HEIGHT - padTop - padBot;
    const norm = 1 - Math.max(0, Math.min(1, (y - padTop) / usableH));
    const newVel = clampVelocity(Math.round(norm * 127));

    const toleranceBeats = Math.max(0.2, 16 / zoomX);
    const nextNotes = liveNotesRef.current.map((n) => {
      const dist = Math.abs(n.startBeat - beat);
      const matchesSelection = selectedIds.size === 0 || selectedIds.has(n.id);
      if (dist <= toleranceBeats && matchesSelection) {
        setActiveRollVelocityNote({ pitch: n.pitch, velocity: newVel });
        return { ...n, velocity: newVel };
      }
      return n;
    });
    onPreviewNotes(nextNotes);
  };

  const handleVelocityPointerUp = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const canvas = velCanvasRef.current;
    if (canvas && canvas.hasPointerCapture(e.pointerId)) {
      canvas.releasePointerCapture(e.pointerId);
    }
    if (dragRef.current?.kind === 'velocity') {
      const prev = dragRef.current.initialNotes;
      dragRef.current = null;
      setActiveRollVelocityNote(null);
      if (JSON.stringify(prev) !== JSON.stringify(liveNotesRef.current)) {
        onCommitNotes(prev, liveNotesRef.current);
      }
    }
  };

  const handleWheel = (e: React.WheelEvent<HTMLDivElement>) => {
    if (e.ctrlKey || e.metaKey) {
      e.preventDefault();
      onZoomXChange(e.deltaY < 0 ? 15 : -15);
      return;
    }
    if (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
      const delta = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY;
      setScrollX((sx) => Math.max(0, Math.min(maxScrollX, sx + delta)));
    } else {
      setScrollY((sy) => Math.max(0, Math.min(maxScrollY, sy + e.deltaY)));
    }
  };

  return (
    <div className="flex flex-col flex-1 min-h-0 bg-[#14171C]">
      {/* Main Grid & Left Keyboard Area */}
      <div className="flex flex-1 min-h-0 relative">
        <div
          ref={containerRef}
          onWheel={handleWheel}
          className="flex-1 min-w-0 min-h-0 relative overflow-hidden"
        >
          <canvas
            ref={rollCanvasRef}
            data-testid="piano-roll-canvas"
            onContextMenu={(e) => e.preventDefault()}
            onPointerDown={handleRollPointerDown}
            onPointerMove={handleRollPointerMove}
            onPointerUp={handleRollPointerUp}
            onPointerLeave={() => {
              if (!dragRef.current) setHoverInfo(null);
            }}
            style={{ cursor: cursorStyle }}
            className="block w-full h-full touch-none"
          />
        </div>

        {/* Vertical Scrollbar Track */}
        <div className="w-4 bg-[#14171C] border-l border-white/[0.06] flex flex-col items-center py-2 shrink-0">
          <input
            type="range"
            aria-label="Vertical Scroll"
            min={0}
            max={Math.max(1, Math.round(maxScrollY))}
            value={Math.round(scrollY)}
            onChange={(e) => setScrollY(Number(e.target.value))}
            style={{ writingMode: 'vertical-lr' }}
            className="h-full w-2 accent-[#4B5565] cursor-pointer"
          />
        </div>
      </div>

      {/* Horizontal Scrollbar Row */}
      <div className="flex items-center bg-[#181B21] border-t border-white/[0.06] px-2 py-1 gap-2 shrink-0">
        <span className="text-[11px] font-mono-tabular text-[#8A93A2] w-[78px] text-right shrink-0">
          Scroll H
        </span>
        <input
          type="range"
          aria-label="Horizontal Scroll"
          min={0}
          max={Math.max(1, Math.round(maxScrollX))}
          value={Math.round(scrollX)}
          onChange={(e) => setScrollX(Number(e.target.value))}
          className="flex-1 h-1.5 accent-[#4B5565] cursor-pointer"
        />
      </div>

      {/* Velocity Editor Pane */}
      <section aria-label="Velocity Editor" className="border-t border-white/[0.08] bg-[#181B21] shrink-0">
        <div className="flex items-center justify-between px-4 py-1 border-b border-white/[0.06] bg-[#1D2128] text-xs">
          <div className="flex items-center gap-3">
            <span className="font-semibold text-[#D2D7E0]">Velocity Editor</span>
            <span className="text-[#8A93A2] font-mono-tabular">
              {selectedIds.size > 0
                ? `${selectedIds.size} selected · Avg Velocity ${selectedAvgVelocity}`
                : `${notes.length} notes · Drag bars below to edit velocity`}
            </span>
          </div>

          <div className="flex items-center gap-3">
            {activeRollVelocityNote && (
              <span className="font-mono-tabular text-[#FBBF24]">
                {midiToNoteName(activeRollVelocityNote.pitch)} · Vel {activeRollVelocityNote.velocity}
              </span>
            )}
            <label className="flex items-center gap-2 text-[#A3ABB8]">
              <span>Selected Vel</span>
              <input
                type="range"
                aria-label="Selected Note Velocity"
                min={1}
                max={127}
                value={selectedAvgVelocity}
                onChange={(e) => handleSelectedVelocitySlider(Number(e.target.value))}
                className="w-28 accent-[#F59E0B] cursor-pointer"
              />
              <span className="font-mono-tabular text-white w-7 text-right">
                {selectedAvgVelocity}
              </span>
            </label>
          </div>
        </div>

        <canvas
          ref={velCanvasRef}
          data-testid="velocity-editor-canvas"
          height={VELOCITY_HEIGHT}
          onPointerDown={(e) => handleVelocityPointer(e, true)}
          onPointerMove={(e) => handleVelocityPointer(e, false)}
          onPointerUp={handleVelocityPointerUp}
          className="block w-full h-[120px] cursor-ns-resize touch-none"
        />
      </section>

      {/* Quiet Functional Status Footer */}
      <footer className="flex items-center justify-between px-4 py-1 bg-[#14171C] border-t border-white/[0.06] text-[11px] text-[#8A93A2] shrink-0">
        <div className="flex items-center gap-3 font-mono-tabular">
          <span>
            {hoverInfo?.hoveredNote
              ? `${midiToNoteName(hoverInfo.hoveredNote.pitch)} · Start ${(hoverInfo.hoveredNote.startBeat + 1).toFixed(2)} · Len ${hoverInfo.hoveredNote.durationBeats.toFixed(2)}b · Vel ${hoverInfo.hoveredNote.velocity}`
              : hoverInfo
                ? `Cursor: ${midiToNoteName(hoverInfo.pitch)} · Beat ${(hoverInfo.beat + 1).toFixed(2)}`
                : 'Ready'}
          </span>
          <span aria-hidden="true">·</span>
          <span>Notes: {notes.length}</span>
          {selectedIds.size > 0 && (
            <>
              <span aria-hidden="true">·</span>
              <span className="text-[#FBBF24]">Selected: {selectedIds.size}</span>
            </>
          )}
        </div>
        <div className="hidden md:flex items-center gap-3">
          <span>Space: Play/Pause</span>
          <span aria-hidden="true">·</span>
          <span>Click: Add/Move</span>
          <span aria-hidden="true">·</span>
          <span>Drag Right Edge: Resize</span>
          <span aria-hidden="true">·</span>
          <span>Right-Click: Delete</span>
          <span aria-hidden="true">·</span>
          <span>Z-M / Q-P: Play Keyboard</span>
        </div>
      </footer>
    </div>
  );
};
