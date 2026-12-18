import { clampBpm, InstrumentId, MidiNote } from './pianoRollModel';

export function midiToFrequency(pitch: number): number {
  return 440 * Math.pow(2, (pitch - 69) / 12);
}

interface SchedulerState {
  notes: MidiNote[];
  bpm: number;
  instrument: InstrumentId;
  loopEnabled: boolean;
  loopStartBeat: number;
  loopEndBeat: number;
  totalBeats: number;
}

export class WebAudioEngine {
  private ctx: AudioContext | null = null;
  private masterGain: GainNode | null = null;
  private compressor: DynamicsCompressorNode | null = null;
  private reverbNode: ConvolverNode | null = null;
  private reverbSend: GainNode | null = null;

  private masterVolume = 0.78;
  private isPlaying = false;
  private schedulerTimer: number | null = null;

  private currentBeatCursor = 0;
  private lastTickAudioTime = 0;
  private playheadAnchorTime = 0;
  private playheadAnchorBeat = 0;

  private activeManualVoices = new Map<number, { stop: () => void }>();
  private activeScheduledNotes: { pitch: number; endTime: number }[] = [];

  private state: SchedulerState = {
    notes: [],
    bpm: 120,
    instrument: 'piano',
    loopEnabled: true,
    loopStartBeat: 0,
    loopEndBeat: 16,
    totalBeats: 16,
  };

  private ensureContext(): AudioContext {
    if (!this.ctx) {
      const AudioCtx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const ctx = new AudioCtx();
      const compressor = ctx.createDynamicsCompressor();
      compressor.threshold.value = -14;
      compressor.knee.value = 18;
      compressor.ratio.value = 4;
      compressor.attack.value = 0.004;
      compressor.release.value = 0.18;

      const master = ctx.createGain();
      master.gain.value = this.masterVolume;

      const reverb = ctx.createConvolver();
      reverb.buffer = this.createImpulseResponse(ctx, 1.35, 2.8);
      const reverbSend = ctx.createGain();
      reverbSend.gain.value = 0.16;

      compressor.connect(master);
      reverbSend.connect(reverb);
      reverb.connect(master);
      master.connect(ctx.destination);

      this.ctx = ctx;
      this.compressor = compressor;
      this.masterGain = master;
      this.reverbNode = reverb;
      this.reverbSend = reverbSend;
    }
    if (this.ctx.state === 'suspended') {
      void this.ctx.resume();
    }
    return this.ctx;
  }

  private createImpulseResponse(ctx: AudioContext, seconds: number, decay: number): AudioBuffer {
    const rate = ctx.sampleRate;
    const length = Math.floor(rate * seconds);
    const buffer = ctx.createBuffer(2, length, rate);
    for (let ch = 0; ch < 2; ch++) {
      const data = buffer.getChannelData(ch);
      for (let i = 0; i < length; i++) {
        data[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / length, decay);
      }
    }
    return buffer;
  }

  public updateConfig(next: Partial<SchedulerState>): void {
    const prevBpm = this.state.bpm;
    this.state = { ...this.state, ...next };
    if (this.isPlaying && this.ctx && next.bpm !== undefined && next.bpm !== prevBpm) {
      const nowBeat = this.getCurrentBeat();
      this.playheadAnchorBeat = nowBeat;
      this.playheadAnchorTime = this.ctx.currentTime;
    }
  }

  public setMasterVolume(vol01: number): void {
    this.masterVolume = Math.max(0, Math.min(1, vol01));
    if (this.masterGain && this.ctx) {
      this.masterGain.gain.setTargetAtTime(this.masterVolume, this.ctx.currentTime, 0.015);
    }
  }

  public setPlayheadBeat(beat: number): void {
    const clamped = Math.max(0, beat);
    this.currentBeatCursor = clamped;
    this.playheadAnchorBeat = clamped;
    if (this.ctx) {
      this.playheadAnchorTime = this.ctx.currentTime;
      this.lastTickAudioTime = this.ctx.currentTime;
    }
  }

  public startPlayback(startBeat = this.currentBeatCursor, onEnded?: () => void): void {
    const ctx = this.ensureContext();
    this.stopSchedulerOnly();
    this.isPlaying = true;
    const now = ctx.currentTime + 0.03;
    this.currentBeatCursor = Math.max(0, startBeat);
    this.lastTickAudioTime = now;
    this.playheadAnchorTime = now;
    this.playheadAnchorBeat = this.currentBeatCursor;
    this.activeScheduledNotes = [];

    const LOOKAHEAD_SEC = 0.14;
    const INTERVAL_MS = 24;

    const tick = () => {
      if (!this.isPlaying || !this.ctx) return;
      const audioNow = this.ctx.currentTime;
      const windowEnd = audioNow + LOOKAHEAD_SEC;
      if (windowEnd <= this.lastTickAudioTime) return;

      const bpm = clampBpm(this.state.bpm);
      const secPerBeat = 60 / bpm;
      const elapsedBeats = (windowEnd - this.lastTickAudioTime) / secPerBeat;
      const spanStart = this.currentBeatCursor;
      const spanEnd = spanStart + elapsedBeats;

      const { loopEnabled, loopStartBeat, loopEndBeat, totalBeats } = this.state;
      const effectiveLoopEnd = Math.max(loopStartBeat + 0.25, loopEndBeat);
      const maxSongBeat = Math.max(
        totalBeats,
        this.state.notes.reduce((m, n) => Math.max(m, n.startBeat + n.durationBeats), 4),
      );

      if (loopEnabled) {
        if (spanStart < effectiveLoopEnd && spanEnd >= effectiveLoopEnd) {
          this.scheduleRange(spanStart, effectiveLoopEnd, this.lastTickAudioTime, secPerBeat);
          const preWrapBeats = effectiveLoopEnd - spanStart;
          const wrapAudioTime = this.lastTickAudioTime + preWrapBeats * secPerBeat;
          const postWrapBeats = spanEnd - effectiveLoopEnd;
          const loopLen = effectiveLoopEnd - loopStartBeat;
          const wrappedBeat = loopStartBeat + (postWrapBeats % loopLen);

          this.scheduleRange(loopStartBeat, wrappedBeat, wrapAudioTime, secPerBeat);
          this.currentBeatCursor = wrappedBeat;
          this.lastTickAudioTime = windowEnd;
          this.playheadAnchorTime = wrapAudioTime;
          this.playheadAnchorBeat = loopStartBeat;
        } else {
          this.scheduleRange(spanStart, spanEnd, this.lastTickAudioTime, secPerBeat);
          this.currentBeatCursor = spanEnd;
          this.lastTickAudioTime = windowEnd;
        }
      } else {
        this.scheduleRange(spanStart, spanEnd, this.lastTickAudioTime, secPerBeat);
        this.currentBeatCursor = spanEnd;
        this.lastTickAudioTime = windowEnd;
        if (spanStart >= maxSongBeat + 0.1) {
          this.stopPlayback();
          onEnded?.();
        }
      }

      // Prune finished visual voices
      this.activeScheduledNotes = this.activeScheduledNotes.filter((v) => v.endTime > audioNow);
    };

    tick();
    this.schedulerTimer = window.setInterval(tick, INTERVAL_MS);
  }

  private scheduleRange(
    beatStart: number,
    beatEnd: number,
    audioAtBeatStart: number,
    secPerBeat: number,
  ): void {
    if (beatEnd <= beatStart) return;
    for (const note of this.state.notes) {
      if (note.startBeat >= beatStart - 1e-6 && note.startBeat < beatEnd - 1e-6) {
        const offsetSec = Math.max(0, (note.startBeat - beatStart) * secPerBeat);
        const startTime = audioAtBeatStart + offsetSec;
        const durationSec = Math.max(0.05, note.durationBeats * secPerBeat);
        this.triggerVoice(note.pitch, note.velocity, startTime, durationSec, this.state.instrument);
        this.activeScheduledNotes.push({
          pitch: note.pitch,
          endTime: startTime + durationSec,
        });
      }
    }
  }

  public getCurrentBeat(): number {
    if (!this.isPlaying || !this.ctx) {
      return this.playheadAnchorBeat;
    }
    const secPerBeat = 60 / clampBpm(this.state.bpm);
    const delta = Math.max(0, this.ctx.currentTime - this.playheadAnchorTime) / secPerBeat;
    let beat = this.playheadAnchorBeat + delta;
    if (this.state.loopEnabled) {
      const start = this.state.loopStartBeat;
      const end = Math.max(start + 0.25, this.state.loopEndBeat);
      if (beat >= end) {
        beat = start + ((beat - start) % (end - start));
      }
    }
    return beat;
  }

  public getActivePlaybackPitches(): Set<number> {
    const out = new Set<number>(this.activeManualVoices.keys());
    if (!this.ctx || !this.isPlaying) return out;
    const now = this.ctx.currentTime;
    for (const item of this.activeScheduledNotes) {
      if (item.endTime > now) {
        out.add(item.pitch);
      }
    }
    return out;
  }

  public stopSchedulerOnly(): void {
    if (this.schedulerTimer !== null) {
      window.clearInterval(this.schedulerTimer);
      this.schedulerTimer = null;
    }
    this.isPlaying = false;
  }

  public stopPlayback(): void {
    this.stopSchedulerOnly();
    this.activeScheduledNotes = [];
    this.currentBeatCursor = 0;
    this.playheadAnchorBeat = 0;
    if (this.ctx) {
      this.playheadAnchorTime = this.ctx.currentTime;
    }
  }

  public pausePlayback(): number {
    const beat = this.getCurrentBeat();
    this.stopSchedulerOnly();
    this.activeScheduledNotes = [];
    this.currentBeatCursor = beat;
    this.playheadAnchorBeat = beat;
    if (this.ctx) {
      this.playheadAnchorTime = this.ctx.currentTime;
    }
    return beat;
  }

  public auditionNote(pitch: number, velocity = 96, durationSec = 0.26): void {
    const ctx = this.ensureContext();
    this.triggerVoice(pitch, velocity, ctx.currentTime + 0.004, durationSec, this.state.instrument);
  }

  public startManualNote(pitch: number, velocity = 100): void {
    if (this.activeManualVoices.has(pitch)) return;
    const ctx = this.ensureContext();
    const voice = this.triggerSustainedVoice(pitch, velocity, ctx.currentTime + 0.002, this.state.instrument);
    this.activeManualVoices.set(pitch, voice);
  }

  public stopManualNote(pitch: number): void {
    const voice = this.activeManualVoices.get(pitch);
    if (voice) {
      voice.stop();
      this.activeManualVoices.delete(pitch);
    }
  }

  public stopAllManualNotes(): void {
    for (const voice of this.activeManualVoices.values()) {
      voice.stop();
    }
    this.activeManualVoices.clear();
  }

  private triggerVoice(
    pitch: number,
    velocity: number,
    startTime: number,
    durationSec: number,
    instrument: InstrumentId,
  ): void {
    const ctx = this.ctx;
    const dest = this.compressor;
    if (!ctx || !dest) return;

    const velGain = Math.pow(Math.max(1, Math.min(127, velocity)) / 127, 1.35);
    const freq = midiToFrequency(pitch);
    const env = ctx.createGain();
    const filter = ctx.createBiquadFilter();
    filter.type = 'lowpass';

    const oscs: OscillatorNode[] = [];

    if (instrument === 'piano') {
      const peak = 0.28 * velGain;
      filter.frequency.setValueAtTime(Math.min(11000, freq * (3.5 + 4 * velGain)), startTime);
      filter.frequency.exponentialRampToValueAtTime(Math.max(300, freq * 1.4), startTime + durationSec + 0.3);
      filter.Q.value = 0.8;

      const osc1 = ctx.createOscillator();
      osc1.type = 'triangle';
      osc1.frequency.setValueAtTime(freq, startTime);

      const osc2 = ctx.createOscillator();
      osc2.type = 'sine';
      osc2.frequency.setValueAtTime(freq * 2, startTime);
      const o2Gain = ctx.createGain();
      o2Gain.gain.setValueAtTime(0.24, startTime);
      o2Gain.gain.exponentialRampToValueAtTime(0.02, startTime + Math.min(0.45, durationSec));

      osc1.connect(filter);
      osc2.connect(o2Gain);
      o2Gain.connect(filter);
      oscs.push(osc1, osc2);

      env.gain.setValueAtTime(0.0001, startTime);
      env.gain.linearRampToValueAtTime(peak, startTime + 0.008);
      env.gain.exponentialRampToValueAtTime(Math.max(0.001, peak * 0.48), startTime + 0.16);
      env.gain.exponentialRampToValueAtTime(0.0001, startTime + durationSec + 0.24);
    } else if (instrument === 'synth') {
      const peak = 0.22 * velGain;
      filter.frequency.setValueAtTime(Math.min(12000, freq * 6.5 * velGain + 600), startTime);
      filter.frequency.exponentialRampToValueAtTime(Math.max(450, freq * 1.8), startTime + durationSec);
      filter.Q.value = 3.2;

      const osc1 = ctx.createOscillator();
      osc1.type = 'sawtooth';
      osc1.frequency.setValueAtTime(freq, startTime);
      osc1.detune.value = -7;

      const osc2 = ctx.createOscillator();
      osc2.type = 'sawtooth';
      osc2.frequency.setValueAtTime(freq, startTime);
      osc2.detune.value = 7;

      osc1.connect(filter);
      osc2.connect(filter);
      oscs.push(osc1, osc2);

      env.gain.setValueAtTime(0.0001, startTime);
      env.gain.linearRampToValueAtTime(peak, startTime + 0.015);
      env.gain.setValueAtTime(peak * 0.78, startTime + Math.max(0.02, durationSec - 0.01));
      env.gain.exponentialRampToValueAtTime(0.0001, startTime + durationSec + 0.16);
    } else if (instrument === 'bass') {
      const bassFreq = freq > 260 ? freq / 2 : freq;
      const peak = 0.38 * velGain;
      filter.frequency.setValueAtTime(Math.min(2600, bassFreq * 5.2 * velGain + 140), startTime);
      filter.frequency.exponentialRampToValueAtTime(Math.max(110, bassFreq * 1.3), startTime + Math.min(0.28, durationSec));
      filter.Q.value = 2.6;

      const sub = ctx.createOscillator();
      sub.type = 'sine';
      sub.frequency.setValueAtTime(bassFreq, startTime);

      const grit = ctx.createOscillator();
      grit.type = 'sawtooth';
      grit.frequency.setValueAtTime(bassFreq, startTime);
      const gritGain = ctx.createGain();
      gritGain.gain.value = 0.32;

      sub.connect(filter);
      grit.connect(gritGain);
      gritGain.connect(filter);
      oscs.push(sub, grit);

      env.gain.setValueAtTime(0.0001, startTime);
      env.gain.linearRampToValueAtTime(peak, startTime + 0.007);
      env.gain.exponentialRampToValueAtTime(peak * 0.72, startTime + 0.09);
      env.gain.exponentialRampToValueAtTime(0.0001, startTime + durationSec + 0.12);
    } else {
      // epiano
      const peak = 0.26 * velGain;
      filter.frequency.setValueAtTime(Math.min(9000, freq * 5), startTime);
      filter.Q.value = 1.0;

      const carrier = ctx.createOscillator();
      carrier.type = 'sine';
      carrier.frequency.setValueAtTime(freq, startTime);

      const tine = ctx.createOscillator();
      tine.type = 'triangle';
      tine.frequency.setValueAtTime(freq * 4, startTime);
      const tineGain = ctx.createGain();
      tineGain.gain.setValueAtTime(0.18 * velGain, startTime);
      tineGain.gain.exponentialRampToValueAtTime(0.002, startTime + 0.14);

      carrier.connect(filter);
      tine.connect(tineGain);
      tineGain.connect(filter);
      oscs.push(carrier, tine);

      env.gain.setValueAtTime(0.0001, startTime);
      env.gain.linearRampToValueAtTime(peak, startTime + 0.008);
      env.gain.exponentialRampToValueAtTime(0.0001, startTime + durationSec + 0.35);
    }

    filter.connect(env);
    env.connect(dest);
    if (this.reverbSend && instrument !== 'bass') {
      env.connect(this.reverbSend);
    }

    const stopAt = startTime + durationSec + 0.4;
    for (const o of oscs) {
      o.start(startTime);
      o.stop(stopAt);
    }
  }

  private triggerSustainedVoice(
    pitch: number,
    velocity: number,
    startTime: number,
    instrument: InstrumentId,
  ): { stop: () => void } {
    const ctx = this.ctx;
    const dest = this.compressor;
    if (!ctx || !dest) return { stop: () => undefined };

    const velGain = Math.pow(Math.max(1, Math.min(127, velocity)) / 127, 1.3);
    const freq = midiToFrequency(pitch);
    const env = ctx.createGain();
    const filter = ctx.createBiquadFilter();
    filter.type = 'lowpass';
    filter.frequency.setValueAtTime(
      instrument === 'bass' ? Math.min(1800, freq * 3) : Math.min(9000, freq * 4.5),
      startTime,
    );
    filter.Q.value = instrument === 'synth' ? 2.5 : 0.9;

    const osc1 = ctx.createOscillator();
    osc1.type = instrument === 'synth' ? 'sawtooth' : instrument === 'piano' ? 'triangle' : 'sine';
    osc1.frequency.setValueAtTime(instrument === 'bass' && freq > 260 ? freq / 2 : freq, startTime);

    osc1.connect(filter);
    filter.connect(env);
    env.connect(dest);
    if (this.reverbSend && instrument !== 'bass') {
      env.connect(this.reverbSend);
    }

    const peak = 0.26 * velGain;
    env.gain.setValueAtTime(0.0001, startTime);
    env.gain.linearRampToValueAtTime(peak, startTime + 0.01);
    osc1.start(startTime);

    let stopped = false;
    return {
      stop: () => {
        if (stopped || !this.ctx) return;
        stopped = true;
        const t = this.ctx.currentTime;
        env.gain.cancelScheduledValues(t);
        env.gain.setValueAtTime(Math.max(0.0001, env.gain.value), t);
        env.gain.exponentialRampToValueAtTime(0.0001, t + 0.14);
        osc1.stop(t + 0.16);
      },
    };
  }
}
