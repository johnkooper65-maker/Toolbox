import os,sys,time
sys.path.insert(0,"/home/claude/stage/toolbox")
import numpy as np
from toolbox_app import voice_engine as VE
R=VE.RATE
bad=[]
def check(n,c,x=""):
    print(("ok   " if c else "FAIL ")+n+(" "+str(x) if x and not c else ""))
    if not c: bad.append(n)
def sine(f,sec=1.0,a=0.3): t=np.arange(int(R*sec))/R; return (a*np.sin(2*np.pi*f*t)).astype(np.float32)
def peakfreq(y,skip=0.3):
    y=y[int(R*skip):]; sp=np.abs(np.fft.rfft(y*np.hanning(len(y)))); return np.fft.rfftfreq(len(y),1/R)[sp.argmax()]
def rms(y): return float(np.sqrt(np.mean(np.square(y))))
def run(spec,x): ch=VE.VoiceChain(spec); return ch.process_all(x)
x=sine(440)
# passthrough
ch=VE.VoiceChain([]); y=ch.process_all(x); check("empty chain passes the sound through", np.allclose(y,x))
check("blocks keep their length", all(len(VE.VoiceChain([{"fx":f}]).process(np.zeros(480,dtype=np.float32)))==480 for f in VE.ORDER))
# pitch
y=run([{"fx":"pitch","p":{"semitones":12,"keep":False}}],x); check("pitch +12 semitones doubles the frequency", abs(peakfreq(y)-880)<25, peakfreq(y))
y=run([{"fx":"pitch","p":{"semitones":-12,"keep":False}}],x); check("pitch -12 halves it", abs(peakfreq(y)-220)<25, peakfreq(y))
y=run([{"fx":"pitch","p":{"semitones":5,"keep":True}}],x); check("pitch +5 with formants kept", abs(peakfreq(y)-440*2**(5/12))<30, peakfreq(y))
y=run([{"fx":"pitch","p":{"semitones":7,"keep":False}}],x); check("pitched sound is still loud enough", rms(y[R//2:])>0.15, rms(y[R//2:]))
y=run([{"fx":"pitch","p":{"semitones":0}}],x); check("pitch 0 is unchanged", np.allclose(y,x,atol=1e-5))
# formant keeps the pitch but moves the envelope: harmonic signal with a resonance
t=np.arange(R)/R; f0=150; harm=sum(np.sin(2*np.pi*f0*k*t)/k for k in range(1,40)).astype(np.float32)*0.15
y=run([{"fx":"formant","p":{"semitones":6}}],harm); check("formant shift keeps the pitch", abs(peakfreq(y,.4)-peakfreq(harm,.4))<=f0*1.01 or abs(peakfreq(y,.4)%f0)<10 or abs(peakfreq(y,.4)%f0-f0)<10, peakfreq(y))
def centroid(v): v=v[int(R*.4):]; sp=np.abs(np.fft.rfft(v*np.hanning(len(v)))); f=np.fft.rfftfreq(len(v),1/R); return float((sp*f).sum()/sp.sum())
yu=run([{"fx":"formant","p":{"semitones":8}}],harm); yd=run([{"fx":"formant","p":{"semitones":-8}}],harm)
check("formant up brightens, down darkens", centroid(yu)>centroid(yd)*1.15, (centroid(yu),centroid(yd)))
# gate
quiet=sine(300,1.0,0.003); loud=sine(300,1.0,0.3); sig=np.concatenate([quiet,loud,quiet])
y=run([{"fx":"gate","p":{"threshold":-40,"hold":50,"release":60}}],sig)
check("gate silences quiet parts", rms(y[int(R*.5):int(R*.9)])<0.0005, rms(y[int(R*.5):int(R*.9)]))
check("gate passes loud parts", rms(y[int(R*1.3):int(R*1.9)])>0.2, rms(y[int(R*1.3):int(R*1.9)]))
check("gate closes again after", rms(y[int(R*2.5):int(R*2.9)])<0.0005)
# denoise
rng=np.random.default_rng(1); noise=(rng.standard_normal(R*3)*0.02).astype(np.float32); voice=sine(500,3.0,0.2); voice[:R]=0; voice[2*R:]=0
mix=noise+voice; y=run([{"fx":"denoise","p":{"amount":80}}],mix)
check("noise reduction lowers the background", rms(y[int(R*2.3):int(R*2.9)])<rms(noise)*0.45, (rms(y[int(R*2.3):int(R*2.9)]),rms(noise)))
check("noise reduction keeps the voice", rms(y[int(R*1.3):int(R*1.9)])>0.5*rms(voice[int(R*1.3):int(R*1.9)]), rms(y[int(R*1.3):int(R*1.9)]))
# eq
def level_at(f,spec): y=run(spec,sine(f,1.0,0.2)); return 20*np.log10(rms(y[int(R*.4):])/rms(sine(f,1.0,0.2)[int(R*.4):]))
g=[0]*10; g[5]=12; spec=[{"fx":"eq","p":{"b%d"%i:v for i,v in enumerate(g)}}]
check("eq: +12 dB slider boosts 1 kHz", 10<level_at(1000,spec)<13.5, level_at(1000,spec))
check("eq: far-away frequency barely moves", abs(level_at(100,spec))<3, level_at(100,spec))
check("eq: flat does nothing", abs(level_at(1000,[{"fx":"eq"}]))<0.5)
for name,gs in VE.EQ_PRESETS.items(): assert len(gs)==10 and all(-15<=v<=15 for v in gs), name
check("plenty of EQ presets", len(VE.EQ_PRESETS)>=20, len(VE.EQ_PRESETS))
e=VE.Equalizer(); e.set_gains(VE.EQ_PRESETS["Bass boost"]); check("eq gains roundtrip", e.gains()==VE.EQ_PRESETS["Bass boost"])
# robot, radio
y=run([{"fx":"robot"}],sine(300)); check("robot adds a buzz (new frequencies)", rms(y)>0.05 and not np.allclose(y,sine(300),atol=0.05))
y=run([{"fx":"radio","p":{"hiss":0,"drive":0}}],sine(100,1,.3)); check("radio cuts bass", rms(y[R//2:])<0.3*rms(sine(100,1,.3)), rms(y[R//2:]))
y=run([{"fx":"radio","p":{"hiss":0,"drive":0}}],sine(1500,1,.3)); check("radio keeps the middle", rms(y[R//2:])>0.6*rms(sine(1500,1,.3)))
y=run([{"fx":"radio","p":{"hiss":0,"drive":0}}],sine(9000,1,.3)); check("radio cuts treble", rms(y[R//2:])<0.15*rms(sine(9000,1,.3)))
# echo
imp=np.zeros(R*2,dtype=np.float32); imp[1000]=0.5
y=run([{"fx":"echo","p":{"delay":250,"feedback":50,"mix":100}}],imp)
d=int(0.25*R); check("echo comes back after the delay", abs(y[1000+d]-0.5)<0.01 and abs(y[1000+2*d]-0.25)<0.01 and abs(y[1000+d//2])<0.01, (y[1000+d],y[1000+2*d]))
check("echo dry sound stays", abs(y[1000]-0.5)<1e-5)
y=run([{"fx":"echo","p":{"delay":40,"feedback":0,"mix":100}}],imp); check("short echo (shorter than a block) is right", abs(y[1000+int(.04*R)]-0.5)<0.01, y[1000+int(.04*R)])
# reverb
y=run([{"fx":"reverb","p":{"size":80,"mix":60}}],imp); tail=rms(y[R//2:R]); check("reverb has a tail", tail>1e-4 and rms(y[1100:3000])>0.001, tail)
y2=run([{"fx":"reverb","p":{"size":10,"mix":60}}],imp); check("bigger room rings longer", rms(y[R//2:R])>rms(y2[R//2:R])*1.5, (rms(y[R//2:R]),rms(y2[R//2:R])))
# distortion
y=run([{"fx":"distortion","p":{"drive":30,"kind":"hard","mix":100}}],sine(200)); sp=np.abs(np.fft.rfft(y[R//2:R//2+R//2])); f=np.fft.rfftfreq(R//2,1/R)
check("distortion makes harmonics", sp[(f>550)&(f<650)].max()>0.02*sp.max(), 0)
for k in ("soft","hard","fuzz"):
    y=run([{"fx":"distortion","p":{"kind":k}}],sine(200,.5)); check("distortion %s is finite and loud enough"%k, np.isfinite(y).all() and rms(y)>0.05 and np.abs(y).max()<=1.0)
# deep/high
y=run([{"fx":"deep","p":{"amount":100}}],sine(300)); check("deep voice lowers the pitch", peakfreq(y)<300*0.75, peakfreq(y))
y=run([{"fx":"high","p":{"amount":100}}],sine(300)); check("high voice raises the pitch", peakfreq(y)>300*1.3, peakfreq(y))
# chains
spec=[{"fx":"gate"},{"fx":"denoise"},{"fx":"eq","p":{"b3":3}},{"fx":"pitch","p":{"semitones":-3}},{"fx":"robot"},{"fx":"distortion"},{"fx":"echo"},{"fx":"reverb"}]
ch=VE.VoiceChain(spec); y=ch.process_all(np.concatenate([sine(200,.5),noise[:R]]))
check("long chain stays finite and within range", np.isfinite(y).all() and np.abs(y).max()<=1.0, np.abs(y).max())
t0=time.time(); ch.process_all(np.tile(sine(220,1.0),3)); el=time.time()-t0
check("long chain runs faster than real time (3 s of sound)", el<1.5, el)
check("latency is reported", 20<ch.latency_ms()<250, ch.latency_ms())
sp=ch.to_spec(); ch2=VE.VoiceChain(sp); check("chain roundtrips through its settings", ch2.to_spec()==sp)
ch.nodes[0].on=False; check("a switched-off effect is skipped", ch.latency_ms()>0 and len(ch.active())==len(spec)-1)
ch.move(1,1); check("move changes order", ch.nodes[2].ID=="denoise"); ch.remove(0); check("remove", len(ch.nodes)==len(spec)-1)
ch.add("echo"); check("add", ch.nodes[-1].ID=="echo")
n=VE.make_node("pitch",semitones=99); check("values are clamped to the allowed range", n.p["semitones"]==12.0)
n=VE.make_node("distortion",kind="bogus"); check("a bad choice falls back to the default", n.p["kind"]=="soft")
check("bad effect names in a saved chain are skipped", len(VE.VoiceChain([{"fx":"nope"},{"fx":"echo"}]).nodes)==1)
check("all built-in presets load and run", all(len(VE.VoiceChain(VE.preset_spec(n)).process_all(sine(250,.3)))==int(R*.3) for n in VE.preset_names()))
check("plenty of voice presets", len(VE.VOICE_PRESETS)>=18, len(VE.VOICE_PRESETS))
# mic processor
ch=VE.VoiceChain([{"fx":"pitch","p":{"semitones":5}}]); f=ch.mic_processor()
fr=np.repeat((sine(300,.01,.3)*32768)[:,None],2,axis=1); o=f(fr); check("mic processor keeps shape and scale", o.shape==fr.shape and np.abs(o).max()<=32768 and o.dtype==np.float32)
check("meters move", ch.in_peak>0.2)
# no NaNs on silence / extremes
ch=VE.VoiceChain(spec); y=ch.process_all(np.zeros(R,dtype=np.float32)); check("silence stays silent", np.isfinite(y).all() and rms(y)<1e-3)
y=ch.process_all((np.random.default_rng(3).standard_normal(R)*5).astype(np.float32)); check("huge input stays finite and limited", np.isfinite(y).all() and np.abs(y).max()<=1.0)
print("FAILS:",bad); sys.exit(1 if bad else 0)
