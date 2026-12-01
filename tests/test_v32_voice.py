import sys, time
sys.path.insert(0, "/home/claude/stage/toolbox")
import numpy as np
from toolbox_app import soundboard_engine as se, audio_engine as ae
f = []
def check(n, c):
    print(("ok   " if c else "FAIL ") + n); (c or f.append(n))
class Conv:
    def convert(self, b): return b
m = se.Mixer(None, ae.Device(1, "o", 2, 48000), mic=ae.Device(2, "m", 2, 48000))
m._mic_conv = Conv(); m.running = True; m._mic_started = time.time() - 10
check("silence is noticed", m.mic_silent_seconds() > 9)
m._on_mic(np.full(960, 3000, dtype=np.int16).tobytes())
check("sound resets it", m.mic_silent_seconds() < 1)
m._mic_last_sound = 0; m._on_mic(np.zeros(960, dtype=np.int16).tobytes())
check("zeros do not count", m.mic_silent_seconds() > 9)
class P:
    paWASAPI = 1; paInt16 = 8
    def __init__(s): pass
    def get_host_api_info_by_type(s, t): return {"index": 0, "defaultOutputDevice": 1, "defaultInputDevice": 4}
    def get_device_count(s): return 5
    def get_device_info_by_index(s, i):
        names = ["CABLE Output (VB-Audio Virtual Cable)", "Speakers", "Stereo Mix", "x", "Microphone (USB)"]
        return {"index": i, "name": names[i], "hostApi": 0, "maxInputChannels": 2 if i in (0, 2, 4) else 0, "maxOutputChannels": 2 if i == 1 else 0, "defaultSampleRate": 48000.0}
class Mod:
    PyAudio = P; paWASAPI = 1; paInt16 = 8
b = ae.PawBackend(Mod)
names = [d.name for d in b.inputs()]
check("the cable is not offered as a microphone", not any("CABLE" in n for n in names))
check("the default microphone comes first", names[0] == "Microphone (USB)" and b.default_input().name == "Microphone (USB)")
sys.exit(1 if f else 0)
