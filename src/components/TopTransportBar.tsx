import React from 'react';
import {
  Copy,
  ClipboardPaste,
  Download,
  Eraser,
  Magnet,
  MousePointer2,
  Pause,
  Pencil,
  Play,
  Redo2,
  Repeat,
  RotateCcw,
  Sparkles,
  Square,
  Trash2,
  Undo2,
  Upload,
  Volume2,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import {
  EditorTool,
  InstrumentId,
  INSTRUMENTS,
  MAX_BPM,
  MIN_BPM,
  NOTE_LENGTH_OPTIONS,
  NoteLengthOption,
  TimeSignatureId,
  TIME_SIGNATURES,
} from '../audio/pianoRollModel';

interface TopTransportBarProps {
  isPlaying: boolean;
  onTogglePlay: () => void;
  onStop: () => void;
  bpm: number;
  onChangeBpm: (bpm: number) => void;
  timeSignature: TimeSignatureId;
  onChangeTimeSignature: (sig: TimeSignatureId) => void;
  noteLength: NoteLengthOption;
  onChangeNoteLength: (len: NoteLengthOption) => void;
  snapEnabled: boolean;
  onToggleSnap: () => void;
  loopEnabled: boolean;
  onToggleLoop: () => void;
  loopStartBar: number;
  loopEndBar: number;
  totalBars: number;
  onChangeLoopRange: (startBar: number, endBar: number) => void;
  onChangeTotalBars: (bars: number) => void;
  instrument: InstrumentId;
  onChangeInstrument: (inst: InstrumentId) => void;
  volume: number;
  onChangeVolume: (vol: number) => void;
  playheadDisplay: string;
  tool: EditorTool;
  onChangeTool: (tool: EditorTool) => void;
  canUndo: boolean;
  canRedo: boolean;
  onUndo: () => void;
  onRedo: () => void;
  selectedCount: number;
  totalNoteCount: number;
  hasClipboard: boolean;
  onCopy: () => void;
  onPaste: () => void;
  onDeleteSelected: () => void;
  onQuantize: () => void;
  onClearAll: () => void;
  onLoadDemo: () => void;
  onExportMidi: () => void;
  onImportMidi: (file: File) => void;
  zoomX: number;
  zoomY: number;
  onZoomX: (delta: number) => void;
  onZoomY: (delta: number) => void;
}

export const TopTransportBar: React.FC<TopTransportBarProps> = ({
  isPlaying,
  onTogglePlay,
  onStop,
  bpm,
  onChangeBpm,
  timeSignature,
  onChangeTimeSignature,
  noteLength,
  onChangeNoteLength,
  snapEnabled,
  onToggleSnap,
  loopEnabled,
  onToggleLoop,
  loopStartBar,
  loopEndBar,
  totalBars,
  onChangeLoopRange,
  onChangeTotalBars,
  instrument,
  onChangeInstrument,
  volume,
  onChangeVolume,
  playheadDisplay,
  tool,
  onChangeTool,
  canUndo,
  canRedo,
  onUndo,
  onRedo,
  selectedCount,
  totalNoteCount,
  hasClipboard,
  onCopy,
  onPaste,
  onDeleteSelected,
  onQuantize,
  onClearAll,
  onLoadDemo,
  onExportMidi,
  onImportMidi,
  zoomX,
  zoomY,
  onZoomX,
  onZoomY,
}) => {
  const fileInputRef = React.useRef<HTMLInputElement>(null);

  return (
    <header className="bg-[#20242B] border-b border-white/[0.08] select-none shrink-0">
      {/* Row 1: Main DAW Transport, Tempo, Time Signature, Instrument & MIDI IO */}
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-2 border-b border-white/[0.06]">
        {/* Brand + Transport */}
        <div className="flex items-center gap-3 shrink-0">
          <div className="flex items-center gap-2 pr-2 border-r border-white/[0.08]">
            <div className="w-2.5 h-6 rounded-sm bg-[#6CD48B]" aria-hidden="true" />
            <span className="text-sm font-bold tracking-tight text-white whitespace-nowrap">
              FL Roll Studio
            </span>
          </div>

          <div className="flex items-center gap-1 bg-[#14171C] p-1 rounded-md border border-white/[0.06]">
            <button
              type="button"
              onClick={onTogglePlay}
              aria-label={isPlaying ? 'Pause' : 'Play'}
              title="Play / Pause (Space)"
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-semibold transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                isPlaying
                  ? 'bg-[#F59E0B] text-[#111418]'
                  : 'bg-[#6CD48B] text-[#0E1410] hover:bg-[#7EE09B]'
              }`}
            >
              {isPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
              <span>{isPlaying ? 'Pause' : 'Play'}</span>
            </button>

            <button
              type="button"
              onClick={onStop}
              aria-label="Stop"
              title="Stop & Rewind"
              className="flex items-center gap-1 px-2.5 py-1.5 rounded text-xs font-medium text-[#D2D7E0] hover:bg-white/[0.08] transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              <Square className="w-3.5 h-3.5" />
              <span>Stop</span>
            </button>

            <button
              type="button"
              onClick={onToggleLoop}
              aria-pressed={loopEnabled}
              title="Toggle Loop Region (L)"
              className={`flex items-center gap-1 px-2.5 py-1.5 rounded text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                loopEnabled
                  ? 'bg-[#F59E0B]/20 text-[#FBBF24] border border-[#F59E0B]/40'
                  : 'text-[#9BA3B0] hover:text-white hover:bg-white/[0.06]'
              }`}
            >
              <Repeat className="w-3.5 h-3.5" />
              <span>Loop</span>
            </button>
          </div>

          <div
            data-testid="playhead-readout"
            className="bg-[#111418] border border-white/[0.08] rounded px-3 py-1.5 text-sm font-mono-tabular font-semibold text-[#6CD48B] tracking-wide whitespace-nowrap shrink-0"
            title="Current Bar : Beat : 16th"
          >
            {playheadDisplay}
          </div>
        </div>

        {/* Musical Timing Controls */}
        <div className="flex flex-wrap items-center gap-2.5">
          <label className="flex items-center gap-1.5 bg-[#14171C] border border-white/[0.07] rounded px-2.5 py-1 text-xs text-[#A3ABB8]">
            <span className="font-medium whitespace-nowrap">BPM</span>
            <input
              type="number"
              aria-label="BPM"
              min={MIN_BPM}
              max={MAX_BPM}
              value={bpm}
              onChange={(e) => onChangeBpm(Number(e.target.value))}
              className="w-12 bg-transparent text-white font-mono-tabular font-semibold text-right focus:outline-none"
            />
          </label>

          <label className="flex items-center gap-1.5 bg-[#14171C] border border-white/[0.07] rounded px-2.5 py-1 text-xs text-[#A3ABB8]">
            <span className="font-medium whitespace-nowrap">Time</span>
            <select
              aria-label="Time Signature"
              value={timeSignature}
              onChange={(e) => onChangeTimeSignature(e.target.value as TimeSignatureId)}
              className="bg-[#14171C] text-white font-mono-tabular font-semibold focus:outline-none cursor-pointer"
            >
              {Object.keys(TIME_SIGNATURES).map((sig) => (
                <option key={sig} value={sig}>
                  {sig}
                </option>
              ))}
            </select>
          </label>

          <label className="flex items-center gap-1.5 bg-[#14171C] border border-white/[0.07] rounded px-2.5 py-1 text-xs text-[#A3ABB8]">
            <span className="font-medium whitespace-nowrap">Note</span>
            <select
              aria-label="Note Length"
              value={noteLength}
              onChange={(e) => onChangeNoteLength(e.target.value as NoteLengthOption)}
              className="bg-[#14171C] text-white font-mono-tabular font-semibold focus:outline-none cursor-pointer"
            >
              {NOTE_LENGTH_OPTIONS.map((opt) => (
                <option key={opt} value={opt}>
                  {opt}
                </option>
              ))}
            </select>
          </label>

          <button
            type="button"
            onClick={onToggleSnap}
            aria-pressed={snapEnabled}
            title="Snap notes to grid division (S)"
            className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded text-xs font-medium border transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
              snapEnabled
                ? 'bg-[#38BDF8]/15 text-[#7DD3FC] border-[#38BDF8]/40'
                : 'bg-[#14171C] text-[#9BA3B0] border-white/[0.07] hover:text-white'
            }`}
          >
            <Magnet className="w-3.5 h-3.5" />
            <span>Snap</span>
          </button>

          <div className="flex items-center gap-1 bg-[#14171C] border border-white/[0.07] rounded px-2 py-1 text-xs text-[#A3ABB8]">
            <span className="whitespace-nowrap">Loop Bars</span>
            <select
              aria-label="Loop Start Bar"
              value={loopStartBar}
              onChange={(e) => {
                const start = Number(e.target.value);
                onChangeLoopRange(start, Math.max(start, loopEndBar));
              }}
              className="bg-[#14171C] text-white font-mono-tabular focus:outline-none cursor-pointer"
            >
              {Array.from({ length: totalBars }, (_, i) => i + 1).map((b) => (
                <option key={b} value={b}>
                  {b}
                </option>
              ))}
            </select>
            <span>-</span>
            <select
              aria-label="Loop End Bar"
              value={loopEndBar}
              onChange={(e) => {
                const end = Number(e.target.value);
                onChangeLoopRange(Math.min(loopStartBar, end), end);
              }}
              className="bg-[#14171C] text-white font-mono-tabular focus:outline-none cursor-pointer"
            >
              {Array.from({ length: totalBars }, (_, i) => i + 1).map((b) => (
                <option key={b} value={b}>
                  {b}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* Instrument & Volume */}
        <div className="flex items-center gap-2.5 shrink-0">
          <select
            aria-label="Instrument Sound"
            value={instrument}
            onChange={(e) => onChangeInstrument(e.target.value as InstrumentId)}
            className="bg-[#14171C] border border-white/[0.08] rounded px-2.5 py-1.5 text-xs font-medium text-white focus:outline-none focus:border-[#6CD48B] cursor-pointer"
          >
            {INSTRUMENTS.map((inst) => (
              <option key={inst.id} value={inst.id}>
                {inst.label}
              </option>
            ))}
          </select>

          <label className="flex items-center gap-1.5 bg-[#14171C] border border-white/[0.07] rounded px-2.5 py-1.5 text-xs text-[#A3ABB8]">
            <Volume2 className="w-3.5 h-3.5 text-[#9BA3B0]" />
            <input
              type="range"
              aria-label="Master Volume"
              min={0}
              max={100}
              value={Math.round(volume * 100)}
              onChange={(e) => onChangeVolume(Number(e.target.value) / 100)}
              className="w-16 accent-[#6CD48B] cursor-pointer"
            />
          </label>
        </div>
      </div>

      {/* Row 2: Editor Tools, Undo/Redo, Copy/Paste, Quantize, Zoom & MIDI Import/Export */}
      <div className="flex items-center justify-between gap-2 px-4 py-1.5 bg-[#1B1F25] overflow-x-auto">
        <div className="flex items-center gap-1.5 shrink-0">
          {/* Tools */}
          <div
            role="group"
            aria-label="Piano Roll Tools"
            className="flex items-center gap-0.5 bg-[#14171C] p-0.5 rounded border border-white/[0.06]"
          >
            {(
              [
                { id: 'draw', label: 'Draw', icon: Pencil, hint: 'Draw & Move Notes (B)' },
                { id: 'select', label: 'Select', icon: MousePointer2, hint: 'Marquee Select Notes (E)' },
                { id: 'erase', label: 'Erase', icon: Eraser, hint: 'Erase Notes (D)' },
              ] as const
            ).map(({ id, label, icon: Icon, hint }) => (
              <button
                key={id}
                type="button"
                onClick={() => onChangeTool(id)}
                aria-pressed={tool === id}
                title={hint}
                className={`flex items-center gap-1 px-2 py-1 rounded text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                  tool === id
                    ? 'bg-[#2C333E] text-white border border-white/[0.12]'
                    : 'text-[#9BA3B0] hover:text-white'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{label}</span>
              </button>
            ))}
          </div>

          <div className="h-4 w-px bg-white/[0.08]" aria-hidden="true" />

          {/* History & Clipboard */}
          <div className="flex items-center gap-0.5">
            <button
              type="button"
              onClick={onUndo}
              disabled={!canUndo}
              title="Undo (Ctrl+Z)"
              className="flex items-center gap-1 px-2 py-1 rounded text-xs font-medium text-[#D2D7E0] hover:bg-white/[0.08] disabled:opacity-35 disabled:pointer-events-none whitespace-nowrap cursor-pointer"
            >
              <Undo2 className="w-3.5 h-3.5" />
              <span>Undo</span>
            </button>
            <button
              type="button"
              onClick={onRedo}
              disabled={!canRedo}
              title="Redo (Ctrl+Y / Ctrl+Shift+Z)"
              className="flex items-center gap-1 px-2 py-1 rounded text-xs font-medium text-[#D2D7E0] hover:bg-white/[0.08] disabled:opacity-35 disabled:pointer-events-none whitespace-nowrap cursor-pointer"
            >
              <Redo2 className="w-3.5 h-3.5" />
              <span>Redo</span>
            </button>
            <button
              type="button"
              onClick={onCopy}
              disabled={selectedCount === 0}
              title="Copy Selected (Ctrl+C)"
              className="flex items-center gap-1 px-2 py-1 rounded text-xs font-medium text-[#D2D7E0] hover:bg-white/[0.08] disabled:opacity-35 disabled:pointer-events-none whitespace-nowrap cursor-pointer"
            >
              <Copy className="w-3.5 h-3.5" />
              <span>Copy</span>
            </button>
            <button
              type="button"
              onClick={onPaste}
              disabled={!hasClipboard}
              title="Paste at Playhead (Ctrl+V)"
              className="flex items-center gap-1 px-2 py-1 rounded text-xs font-medium text-[#D2D7E0] hover:bg-white/[0.08] disabled:opacity-35 disabled:pointer-events-none whitespace-nowrap cursor-pointer"
            >
              <ClipboardPaste className="w-3.5 h-3.5" />
              <span>Paste</span>
            </button>
            <button
              type="button"
              onClick={onQuantize}
              disabled={totalNoteCount === 0}
              title="Quantize Selected or All Notes to Grid (Q)"
              className="flex items-center gap-1 px-2 py-1 rounded text-xs font-medium text-[#7DD3FC] hover:bg-[#38BDF8]/15 disabled:opacity-35 disabled:pointer-events-none whitespace-nowrap cursor-pointer"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>Quantize</span>
            </button>
            <button
              type="button"
              onClick={onDeleteSelected}
              disabled={selectedCount === 0}
              title="Delete Selected Notes (Del / Backspace)"
              className="flex items-center gap-1 px-2 py-1 rounded text-xs font-medium text-[#FDA4AF] hover:bg-[#FB7185]/15 disabled:opacity-35 disabled:pointer-events-none whitespace-nowrap cursor-pointer"
            >
              <Trash2 className="w-3.5 h-3.5" />
              <span>Delete</span>
            </button>
            <button
              type="button"
              onClick={onClearAll}
              disabled={totalNoteCount === 0}
              title="Clear All Notes"
              className="flex items-center gap-1 px-2 py-1 rounded text-xs font-medium text-[#9BA3B0] hover:text-white hover:bg-white/[0.08] disabled:opacity-35 disabled:pointer-events-none whitespace-nowrap cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Clear</span>
            </button>
          </div>
        </div>

        {/* Right: Pattern Bars, Zoom X/Y, Demo & MIDI Import/Export */}
        <div className="flex items-center gap-1.5 shrink-0">
          <label className="flex items-center gap-1 text-xs text-[#9BA3B0] bg-[#14171C] border border-white/[0.06] rounded px-2 py-1">
            <span>Bars</span>
            <select
              aria-label="Pattern Bars"
              value={totalBars}
              onChange={(e) => onChangeTotalBars(Number(e.target.value))}
              className="bg-[#14171C] text-white font-mono-tabular focus:outline-none cursor-pointer"
            >
              {[4, 8, 12, 16].map((b) => (
                <option key={b} value={b}>
                  {b}
                </option>
              ))}
            </select>
          </label>

          <div className="flex items-center gap-0.5 bg-[#14171C] border border-white/[0.06] rounded px-1.5 py-0.5 text-xs text-[#9BA3B0]">
            <span className="px-0.5">H</span>
            <button
              type="button"
              aria-label="Zoom Out Horizontal"
              onClick={() => onZoomX(-20)}
              className="p-0.5 hover:text-white rounded cursor-pointer"
            >
              <ZoomOut className="w-3.5 h-3.5" />
            </button>
            <span className="font-mono-tabular text-white w-7 text-center">{zoomX}</span>
            <button
              type="button"
              aria-label="Zoom In Horizontal"
              onClick={() => onZoomX(20)}
              className="p-0.5 hover:text-white rounded cursor-pointer"
            >
              <ZoomIn className="w-3.5 h-3.5" />
            </button>
          </div>

          <div className="flex items-center gap-0.5 bg-[#14171C] border border-white/[0.06] rounded px-1.5 py-0.5 text-xs text-[#9BA3B0]">
            <span className="px-0.5">V</span>
            <button
              type="button"
              aria-label="Zoom Out Vertical"
              onClick={() => onZoomY(-3)}
              className="p-0.5 hover:text-white rounded cursor-pointer"
            >
              <ZoomOut className="w-3.5 h-3.5" />
            </button>
            <span className="font-mono-tabular text-white w-5 text-center">{zoomY}</span>
            <button
              type="button"
              aria-label="Zoom In Vertical"
              onClick={() => onZoomY(3)}
              className="p-0.5 hover:text-white rounded cursor-pointer"
            >
              <ZoomIn className="w-3.5 h-3.5" />
            </button>
          </div>

          <div className="h-4 w-px bg-white/[0.08]" aria-hidden="true" />

          <button
            type="button"
            onClick={onLoadDemo}
            className="px-2 py-1 rounded text-xs font-medium bg-[#14171C] border border-white/[0.08] text-[#D2D7E0] hover:text-white hover:border-white/20 whitespace-nowrap cursor-pointer"
          >
            Demo
          </button>

          <input
            ref={fileInputRef}
            type="file"
            accept=".mid,.midi"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) onImportMidi(file);
              e.target.value = '';
            }}
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="flex items-center gap-1 px-2.5 py-1 rounded text-xs font-medium bg-[#14171C] border border-white/[0.08] text-[#D2D7E0] hover:text-white hover:border-white/20 whitespace-nowrap cursor-pointer"
          >
            <Upload className="w-3.5 h-3.5" />
            <span>Import MIDI</span>
          </button>
          <button
            type="button"
            onClick={onExportMidi}
            className="flex items-center gap-1 px-2.5 py-1 rounded text-xs font-medium bg-[#6CD48B]/15 border border-[#6CD48B]/35 text-[#86EFAC] hover:bg-[#6CD48B]/25 whitespace-nowrap cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Export MIDI</span>
          </button>
        </div>
      </div>
    </header>
  );
};
