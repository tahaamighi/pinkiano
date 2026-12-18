"""FluidSynth-backed real-time synthesizer engine for Pinkiano."""
from __future__ import annotations

import ctypes
import sys
import threading
from pathlib import Path

from app.core.i18n import tr
from app.core.paths import resolve_default_soundfont, scan_soundfonts
from app.core.settings import LAYER, LEFT, MAIN

from .devices import (
    AUDIO_DRIVER_LABELS,
    fluid_setting_options,
    load_fluidsynth,
    midi_devices,
    read_presets,
    winmm_output_devices,
)


class Sound:
    def __init__(
        self,
        settings: dict,
        async_init: bool = False,
        on_ready=None,
        on_error=None,
    ) -> None:
        self.settings = settings
        self.on_midi = None  # called as on_midi(note, is_down) from the MIDI thread
        self.on_sustain = None  # called as on_sustain(is_down) from the MIDI thread
        self._lock = threading.RLock()
        self._active: dict[tuple, list[tuple[int, int]]] = {}  # (source, note) -> sounding
        self._count: dict[tuple[int, int], int] = {}  # (channel, note) -> holders
        fallback_sf = resolve_default_soundfont()
        raw_sf = str(settings.get("soundfont") or "").strip()
        path = Path(raw_sf) if raw_sf else fallback_sf
        if not path.is_file():
            path = fallback_sf
        if not path.is_file():
            raise FileNotFoundError(
                f"No .sf2 or .sf3 SoundFont file found.\nPlace any .sf2/.sf3 file in the soundfonts/ folder."
            )
        self._fs = None
        self.synth = None
        self.sfid = -1
        self._soundfont_ids: dict[Path, int] = {}
        self._preset_soundfont_ids: dict[tuple[int, int], int] = {}
        self.ready = False
        self.active_audio_driver: str | None = None
        self.active_audio_device: str | None = None
        self.current_soundfont = path
        self.presets: list[tuple[int, int, str]] = read_presets(path)
        self._init_thread: threading.Thread | None = None
        if async_init:
            self._init_thread = threading.Thread(
                target=self._init_backend_worker,
                args=(path, on_ready, on_error),
                daemon=True,
            )
            self._init_thread.start()
        else:
            self._init_backend(path)

    def _init_backend_worker(self, path: Path, on_ready, on_error) -> None:
        try:
            self._init_backend(path)
            if on_ready:
                on_ready()
        except Exception as exc:
            if on_error:
                on_error(str(exc))

    def _driver_candidates(self, pref: str) -> list[str | None]:
        if pref and pref != "default":
            return [pref]
        if sys.platform == "win32":
            return ["wasapi", "dsound", "waveout", None]
        return [None]

    def _start_synth_audio(
        self,
        fluidsynth,
        synth,
        driver_pref: str,
        device_pref: str,
        allow_fallback: bool = True,
    ) -> str | None:
        attempts: list[tuple[str | None, str]] = [
            (drv, device_pref) for drv in self._driver_candidates(driver_pref)
        ]
        if allow_fallback:
            for drv in self._driver_candidates("default"):
                if (drv, "default") not in attempts:
                    attempts.append((drv, "default"))

        new_audio = getattr(fluidsynth, "new_fluid_audio_driver", None)
        last_error: Exception | None = None
        for drv, dev in attempts:
            try:
                self._apply_audio_engine_mode(synth)
                if drv:
                    synth.setting("audio.driver", drv)
                    if dev and dev != "default":
                        try:
                            synth.setting(f"audio.{drv}.device", dev)
                        except Exception:
                            pass
                if new_audio is not None:
                    drv_obj = new_audio(synth.settings, synth.synth)
                    if drv_obj:
                        synth.audio_driver = drv_obj
                        self.active_audio_driver = drv
                        self.active_audio_device = dev or "default"
                        return drv
                else:
                    synth.start(driver=drv)
                    self.active_audio_driver = drv
                    self.active_audio_device = dev or "default"
                    return drv
            except Exception as exc:
                last_error = exc
        raise RuntimeError(f"Could not open the audio device: {last_error}")

    def _ensure_midi_callback(self, fluidsynth, synth) -> tuple:
        cb = getattr(self, "_midi_cb_ref", None)
        if cb is None:
            cb_type = ctypes.CFUNCTYPE(
                ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p
            )
            cb = cb_type(self._midi_event)
            self._midi_cb_ref = cb
        synth.custom_router_callback = cb
        return cb, getattr(synth, "router", None)

    def _apply_audio_engine_mode(self, synth) -> None:
        mode = str(self.settings.get("audio_engine_mode", "balanced"))
        presets = {
            "low_latency": (128, 2, 1),
            "balanced": (256, 3, 3),
            "high_quality": (512, 4, 7),
        }
        period_size, periods, interpolation = presets.get(mode, presets["balanced"])
        for key, value in (
            ("audio.period-size", period_size),
            ("audio.periods", periods),
        ):
            try:
                synth.setting(key, value)
            except Exception:
                pass

    def _init_backend(self, path: Path) -> None:
        fluidsynth = load_fluidsynth()
        synth = fluidsynth.Synth(gain=self.settings["volume"] / 100, samplerate=44100.0)
        # Preload SoundFont samples reliably across SF2 and SF3 files
        try:
            synth.setting("synth.dynamic-sample-loading", 0)
        except Exception:
            pass
        active_drv = self._start_synth_audio(
            fluidsynth,
            synth,
            self.settings.get("audio_driver", "default"),
            self.settings.get("audio_device", "default"),
            allow_fallback=True,
        )
        load_paths = scan_soundfonts(tuple(str(p) for p in self.settings.get("saved_soundfonts", [])))
        if path not in load_paths:
            load_paths.insert(0, path)
        fallback_sf = resolve_default_soundfont()
        if fallback_sf not in load_paths:
            load_paths.insert(0, fallback_sf)

        soundfont_ids: dict[Path, int] = {}
        preset_soundfont_ids: dict[tuple[int, int], int] = {}
        aggregate_presets: list[tuple[int, int, str]] = []
        preset_keys: set[tuple[int, int]] = set()
        primary_sfid = -1
        load_path = path

        for sf_path in load_paths:
            try:
                sfid = synth.sfload(str(sf_path))
                sf_presets = read_presets(sf_path)
            except Exception:
                continue
            if sfid < 0 or not sf_presets:
                continue
            soundfont_ids[sf_path.resolve()] = sfid
            if sf_path.resolve() == load_path.resolve():
                primary_sfid = sfid
                load_path = sf_path
            for bank, preset, name in sf_presets:
                key = (bank, preset)
                preset_soundfont_ids.setdefault(key, sfid)
                if key not in preset_keys:
                    preset_keys.add(key)
                    aggregate_presets.append((bank, preset, name))

        if primary_sfid < 0:
            primary_sfid = next(iter(soundfont_ids.values()), -1)
        if primary_sfid < 0 or not aggregate_presets:
            synth.delete()
            raise RuntimeError("Could not load any SoundFont file.")

        with self._lock:
            self._fs = fluidsynth
            self.synth = synth
            self.sfid = primary_sfid
            self._soundfont_ids = soundfont_ids
            self._preset_soundfont_ids = preset_soundfont_ids
            self.presets = sorted(aggregate_presets, key=lambda p: (p[2].casefold(), p[0], p[1]))
            self.current_soundfont = load_path
            self.active_audio_driver = active_drv
            self.set_instrument(self.settings["bank"], self.settings["preset"])
            self.apply_extra_instruments()
            self.set_volume(self.settings["volume"])
            self.apply_mix()
            self._ensure_midi_callback(fluidsynth, synth)
            self.open_midi(self.settings.get("midi_device", "default"))
            self.ready = True

    def audio_drivers(self) -> list[tuple[str, str]]:
        items = [(tr(self.settings, "drv_auto"), "default")]
        found: list[str] = []
        if self._fs and self.synth:
            found = fluid_setting_options(self._fs, self.synth.settings, "audio.driver")
        if not found and sys.platform == "win32":
            found = ["wasapi", "dsound", "waveout"]
        for drv in found:
            items.append((AUDIO_DRIVER_LABELS.get(drv, drv.upper()), drv))
        return items

    def audio_devices(self, driver: str | None = None) -> list[str]:
        drv = self.active_audio_driver if (not driver or driver == "default") else driver
        devices: list[str] = []
        if drv and self._fs and self.synth:
            for opt in fluid_setting_options(
                self._fs, self.synth.settings, f"audio.{drv}.device"
            ):
                if opt.lower() != "default" and opt not in devices:
                    devices.append(opt)
        if sys.platform == "win32" and (drv in ("waveout", None) or not devices):
            for name in winmm_output_devices():
                if name not in devices:
                    devices.append(name)
        return devices

    # --- instruments
    def load_soundfont(self, path: Path) -> None:
        """Load an additional SoundFont and keep every previously loaded SoundFont active."""
        if self.synth is None:
            raise RuntimeError("The audio engine is not ready.")
        path = Path(path)
        if not path.is_file():
            raise RuntimeError("The selected SoundFont file does not exist.")
        presets = read_presets(path)
        if not presets:
            raise RuntimeError("The selected SoundFont has no instruments.")

        with self._lock:
            try:
                resolved = path.resolve()
                sfid = self._soundfont_ids.get(resolved)
                if sfid is None:
                    sfid = self.synth.sfload(str(path))
                    if sfid < 0:
                        raise RuntimeError("Could not load the sound file.")
                    self._soundfont_ids[resolved] = sfid

                aggregate_keys = {(b, p) for b, p, _ in self.presets}
                for bank, preset, name in presets:
                    key = (bank, preset)
                    self._preset_soundfont_ids.setdefault(key, sfid)
                    if key not in aggregate_keys:
                        aggregate_keys.add(key)
                        self.presets.append((bank, preset, name))
                self.presets.sort(key=lambda p: (p[2].casefold(), p[0], p[1]))

                self.all_off()
                self.sfid = sfid
                self.current_soundfont = path
                self.set_instrument(self.settings["bank"], self.settings["preset"])
                self.apply_extra_instruments()
                self.apply_mix()
            except Exception:
                raise

    def _select(self, channel: int, bank: int, preset: int) -> None:
        if self.synth is None:
            return
        key = (bank, preset)
        sfid = self._preset_soundfont_ids.get(key)
        if sfid is None:
            if not self.presets:
                return
            bank, preset, _ = self.presets[0]
            key = (bank, preset)
            sfid = self._preset_soundfont_ids.get(key, self.sfid)
        if sfid is not None and sfid >= 0:
            self.synth.program_select(channel, sfid, bank, preset)

    def set_instrument(self, bank: int, preset: int) -> None:
        self._select(MAIN, bank, preset)

    def apply_extra_instruments(self) -> None:
        if self.synth is None:
            return
        s = self.settings
        if s["layer"]:
            self._select(LAYER, s["layer_bank"], s["layer_preset"])
        if s["split"]:
            self._select(LEFT, s["left_bank"], s["left_preset"])

    def _safe_setting(self, key: str, value) -> None:
        if self.synth is None:
            return
        try:
            self.synth.setting(key, value)
        except Exception:
            pass

    def apply_mix(self) -> None:
        if self.synth is None:
            return
        s = self.settings
        reverb_on = bool(s.get("reverb_on", False))
        chorus_on = bool(s.get("chorus_on", False))

        self._safe_setting("synth.reverb.active", int(reverb_on))
        self._safe_setting(
            "synth.reverb.room-size", max(0.0, min(1.0, s.get("reverb_room", 65) / 100.0))
        )
        self._safe_setting(
            "synth.reverb.damp", max(0.0, min(1.0, s.get("reverb_damp", 40) / 100.0))
        )
        self._safe_setting("synth.reverb.level", 0.9 if reverb_on else 0.0)

        self._safe_setting("synth.chorus.active", int(chorus_on))
        self._safe_setting(
            "synth.chorus.depth", max(0.0, min(21.0, s.get("chorus_depth", 45) / 10.0))
        )
        self._safe_setting(
            "synth.chorus.speed", max(0.1, min(5.0, s.get("chorus_speed", 120) / 100.0))
        )

        brightness = int(s.get("brightness", 85)) if s.get("brightness_on", False) else 64
        resonance = int(s.get("resonance", 75)) if s.get("resonance_on", False) else 64
        vibrato = int(s.get("vibrato", 40)) if s.get("vibrato_on", False) else 0
        detune = int(s.get("detune", 30)) if s.get("detune_on", False) else 0
        env_on = bool(s.get("envelope_on", False))
        attack = int(s.get("attack", 64)) if env_on else 64
        release = int(s.get("release", 82)) if env_on else 64
        pan = int(s.get("pan", 64)) if s.get("pan_on", False) else 64

        for channel in (MAIN, LAYER, LEFT):
            self.synth.cc(channel, 91, int(s.get("reverb", 45)) if reverb_on else 0)
            self.synth.cc(channel, 93, int(s.get("chorus", 35)) if chorus_on else 0)
            self.synth.cc(channel, 74, brightness)
            self.synth.cc(channel, 71, resonance)
            self.synth.cc(channel, 1, vibrato)
            self.synth.cc(channel, 94, detune)
            self.synth.cc(channel, 73, attack)
            self.synth.cc(channel, 72, release)
            self.synth.cc(channel, 10, pan)

        self.synth.cc(MAIN, 7, 127)
        self.synth.cc(LAYER, 7, 127)
        self.synth.cc(LEFT, 7, 127)

    # --- notes (used by the GUI and by the MIDI thread)
    def note_on(
        self, note: int, velocity: int | None = None, source: str = "pc"
    ) -> None:
        if self.synth is None:
            return
        s = self.settings
        velocity = s["velocity"] if velocity is None else velocity
        with self._lock:
            if self.synth is None:
                return
            self.note_off(note, source)
            if s["split"] and note < s["split_note"]:
                channels = [LEFT]
            else:
                channels = [MAIN, LAYER] if s["layer"] else [MAIN]
            for channel in channels:
                self._count[channel, note] = self._count.get((channel, note), 0) + 1
                self.synth.noteon(channel, note, velocity)
            self._active[source, note] = [(c, note) for c in channels]

    def note_off(self, note: int, source: str = "pc") -> None:
        with self._lock:
            for key in self._active.pop((source, note), ()):
                self._count[key] -= 1
                if not self._count[key]:
                    del self._count[key]
                    if self.synth is not None:
                        self.synth.noteoff(*key)

    def all_off(self) -> None:
        with self._lock:
            for source, note in list(self._active):
                self.note_off(note, source)
            self.stop_metronome_tick()
            self.sustain(False)

    def play_metronome_tick(
        self,
        note: int,
        velocity: int = 96,
        program: tuple[int, int] = (0, 115),
        prefer_drum: bool = False,
    ) -> None:
        """Non-blocking isolated metronome click on channel 9 (drums) or channel 3."""
        if self.synth is None or self.sfid < 0:
            return
        with self._lock:
            if self.synth is None or self.sfid < 0:
                return
            self.stop_metronome_tick()
            has_drums = any(p[0] == 128 for p in self.presets)
            if prefer_drum and has_drums:
                ch = 9
                drum_preset = next((p for p in self.presets if p[0] == 128), None)
                if drum_preset is not None:
                    drum_key = (128, drum_preset[1])
                    drum_sfid = self._preset_soundfont_ids.get(drum_key, self.sfid)
                    self.synth.program_select(ch, drum_sfid, 128, drum_preset[1])
            else:
                ch = 3
                bank, preset = program
                if not any(p[:2] == (bank, preset) for p in self.presets):
                    bank, preset, _ = self.presets[0]
                sfid = self._preset_soundfont_ids.get((bank, preset), self.sfid)
                self.synth.program_select(ch, sfid, bank, preset)
            vel = max(1, min(127, int(velocity)))
            self.synth.noteon(ch, int(note), vel)
            self._metro_click = (ch, int(note))

    def stop_metronome_tick(self) -> None:
        with self._lock:
            last = getattr(self, "_metro_click", None)
            if last is not None and self.synth is not None:
                self.synth.noteoff(*last)
            self._metro_click = None

    def set_volume(self, percent: int) -> None:
        if self.synth is not None:
            self.synth.setting("synth.gain", percent / 100)

    def audio_preference_active(self) -> bool:
        """Return whether the live FluidSynth output matches the saved preference."""
        driver = str(self.settings.get("audio_driver", "default"))
        device = str(self.settings.get("audio_device", "default"))
        return (
            (driver == "default" or self.active_audio_driver == driver)
            and (device == "default" or self.active_audio_device == device)
        )

    def audio_output_running(self) -> bool:
        """Return whether FluidSynth currently owns an output driver."""
        return bool(
            self.synth is not None
            and getattr(self.synth, "audio_driver", None) is not None
        )

    def sustain(self, down: bool) -> None:
        if self.synth is None:
            return
        for channel in (MAIN, LAYER, LEFT):
            self.synth.cc(channel, 64, 127 if down else 0)

    # --- MIDI input
    def _midi_event(self, _data, event) -> int:
        if self.synth is None or self._fs is None:
            return 0
        fs = self._fs
        kind = fs.fluid_midi_event_get_type(event)
        if kind in (0x80, 0x90):
            note = fs.fluid_midi_event_get_key(event)
            velocity = fs.fluid_midi_event_get_velocity(event)
            down = kind == 0x90 and velocity > 0
            if down:
                self.note_on(note, velocity, "midi")
            else:
                self.note_off(note, "midi")
            if self.on_midi:
                self.on_midi(note, down)
        elif kind == 0xB0:
            control = fs.fluid_midi_event_get_control(event)
            value = fs.fluid_midi_event_get_value(event)
            for channel in (
                (MAIN,) if control in (0, 7, 32, 91, 93) else (MAIN, LAYER, LEFT)
            ):
                self.synth.cc(channel, control, value)
            if control == 64 and self.on_sustain:
                self.on_sustain(value >= 64)
        elif kind == 0xE0:  # pitch bend: FluidSynth stores it in the "key" field
            bend = fs.fluid_midi_event_get_key(event) - 8192
            for channel in (MAIN, LAYER, LEFT):
                self.synth.pitch_bend(channel, bend)
        return 0

    def _close_midi(self) -> None:
        if self.synth and getattr(self.synth, "midi_driver", None) and self._fs:
            try:
                delete = getattr(self._fs, "delete_fluid_midi_driver", None)
                if delete is None:
                    delete = self._fs.cfunc(
                        "delete_fluid_midi_driver", None, ("driver", ctypes.c_void_p, 1)
                    )
                delete(self.synth.midi_driver)
            except Exception:
                pass
            self.synth.midi_driver = None

    def open_midi(self, device: str) -> bool:
        """(Re)open the MIDI input; also picks up a keyboard plugged in later."""
        if self.synth is None or self._fs is None:
            return True
        self._close_midi()
        self.all_off()
        cb, router = self._ensure_midi_callback(self._fs, self.synth)
        if sys.platform == "win32":
            try:
                self.synth.setting("midi.driver", "winmidi")
            except Exception:
                pass
            if device and device != "default":
                try:
                    self.synth.setting("midi.winmidi.device", device)
                except Exception:
                    pass
            else:
                try:
                    self.synth.setting("midi.winmidi.device", "default")
                except Exception:
                    pass
        try:
            self.synth.midi_driver = self._fs.new_fluid_midi_driver(
                self.synth.settings, cb, router
            )
        except Exception:
            self.synth.midi_driver = None
        if (
            not self.synth.midi_driver
            and sys.platform == "win32"
            and (not device or device == "default")
        ):
            for candidate in midi_devices():
                try:
                    self.synth.setting("midi.winmidi.device", candidate)
                    drv_ptr = self._fs.new_fluid_midi_driver(
                        self.synth.settings, cb, router
                    )
                    if drv_ptr:
                        self.synth.midi_driver = drv_ptr
                        break
                except Exception:
                    pass
        return bool(self.synth.midi_driver)

    def restart_audio(self, strict: bool = False) -> bool:
        """Recreate the FluidSynth audio driver after display sleep or output selection change."""
        with self._lock:
            if self.synth is None or self._fs is None:
                return False
            self.all_off()
            try:
                drv = getattr(self.synth, "audio_driver", None)
                if drv:
                    delete_audio = getattr(self._fs, "delete_fluid_audio_driver", None)
                    if delete_audio is None:
                        delete_audio = self._fs.cfunc(
                            "delete_fluid_audio_driver", None, ("driver", ctypes.c_void_p, 1)
                        )
                    delete_audio(drv)
                    self.synth.audio_driver = None
            except Exception:
                pass
            new_audio = getattr(self._fs, "new_fluid_audio_driver", None)
            if new_audio is None:
                return False

            driver_pref = self.settings.get("audio_driver", "default")
            device_pref = self.settings.get("audio_device", "default")
            attempts: list[tuple[str | None, str]] = [
                (drv, device_pref) for drv in self._driver_candidates(driver_pref)
            ]
            if not strict:
                for drv in self._driver_candidates("default"):
                    if (drv, "default") not in attempts:
                        attempts.append((drv, "default"))

            for driver, dev in attempts:
                try:
                    self._apply_audio_engine_mode(self.synth)
                    if driver:
                        self.synth.setting("audio.driver", driver)
                        try:
                            self.synth.setting(f"audio.{driver}.device", dev or "default")
                        except Exception:
                            pass
                    drv_obj = new_audio(self.synth.settings, self.synth.synth)
                    if drv_obj:
                        self.synth.audio_driver = drv_obj
                        self.active_audio_driver = driver
                        self.active_audio_device = dev or "default"
                        self.set_volume(self.settings["volume"])
                        self.apply_mix()
                        return True
                except Exception:
                    pass

            if strict:
                # Recover previous working audio output so sound isn't lost
                for driver in self._driver_candidates("default"):
                    try:
                        if driver:
                            self.synth.setting("audio.driver", driver)
                            try:
                                self.synth.setting(f"audio.{driver}.device", "default")
                            except Exception:
                                pass
                        drv_obj = new_audio(self.synth.settings, self.synth.synth)
                        if drv_obj:
                            self.synth.audio_driver = drv_obj
                            self.active_audio_driver = driver
                            self.active_audio_device = "default"
                            self.set_volume(self.settings["volume"])
                            self.apply_mix()
                            break
                    except Exception:
                        pass
            return False

    def close(self) -> None:
        self.on_midi = None
        self.on_sustain = None
        if self._init_thread and self._init_thread.is_alive():
            self._init_thread.join(timeout=2.0)
        try:
            self._close_midi()
            if self.synth is not None:
                self.synth.delete()
                self.synth = None
        except Exception:
            pass
