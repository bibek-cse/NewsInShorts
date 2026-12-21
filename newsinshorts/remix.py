"""Retain each source frame sequence, mapping the progress strip to the new speech cuts."""
import json
import hashlib
import sys
import subprocess
from pathlib import Path
import numpy as np
import soundfile as sf
from .redub import IDS, SITE, OUT, sound


def timeline(old, new):
    if len(old) != len(new) or min(np.diff(old)) < 0.5 or min(np.diff(new)) < .5:
        raise ValueError("Invalid scene boundaries")
    expr = "0"
    for i in reversed(range(len(old)-1)):
        segment = f"{new[i]}+(T-{old[i]})*{(new[i+1]-new[i])/(old[i+1]-old[i])}"
        expr = segment if expr == "0" else f"if(lt(T,{old[i+1]}),{segment},{expr})"
    return expr


def inset(src,new,total):
    # Legacy slides have a 660x1174 inset surrounded by a blurred border.
    raw = subprocess.check_output(["ffmpeg","-v","error","-i",str(src),"-an","-vf",
        "fps=15,crop=520:4:60:220,format=rgb24","-f","rawvideo","-"])
    pix = np.frombuffer(raw,np.uint8).reshape(-1,4,520,3).astype(float).mean(axis=1)
    cuts = [0.]
    for j in range(1,len(new)-2):
        x = round(520*j/(len(new)-2))
        curve = np.median(np.ptp(pix[:,x+1:x+6],axis=2),axis=1)
        point = int(np.argmax(np.convolve((curve>45).astype(int),np.ones(4),mode="valid") >= 4))
        cuts.append(round(point/15-.13,3))
    cuts.extend([total-4,total])
    if min(np.diff(cuts)) > .8:
        print("Inset progress",cuts)
        return cuts
    # Match each predicted transition to the quietest speech-band interval nearby.
    raw = subprocess.check_output(["ffmpeg","-v","error","-i",str(src),"-vn","-af",
        "highpass=f=400,lowpass=f=4500","-ar","16000","-ac","1","-f","f32le","-"])
    y = np.frombuffer(raw,"<f4")
    energy = np.mean(y[:len(y)//800*800].reshape(-1,800)**2,axis=1)
    quiet = 10*np.log10(np.convolve(energy,np.ones(7)/7,"same")+1e-10)
    times = np.arange(len(energy))/20
    out = [0.]
    for t in new[1:-2]:
        guess = t*(total-4)/new[-2]
        penalty = 4*(times-guess)**2
        penalty[(abs(times-guess)>1.65)|(times<out[-1]+1.1)] = 1e5
        out.append(round(float(times[np.argmin(quiet+penalty)])+.31,3))
    print("Speech transitions",out)
    return out+[total-4,total]


def render(s):
    sid = s["id"]
    src = SITE/"media"/(sid+".mp4")
    data = json.loads((OUT/(sid+".json")).read_text())
    assert data["source"] == hashlib.sha256(src.read_bytes()).hexdigest()
    old,new = data["cuts"],data["new"]
    legacy = min(data["quality"]) < .8
    if legacy:
        old = inset(src,new,old[-1])
    print(sid, "old",old,"new",np.round(new,2),flush=True)
    dst = Path("finished")/(sid+".mp4")
    dst.parent.mkdir(exist_ok=True)
    music = sound.score(new[-1],new[1:-1],seed=int(data["source"][:8],16),mood=s["group"].lower())
    sf.write("music.wav", music, sound.SR)
    graph = (
        f"[0:v]settb=AVTB,setpts='({timeline(old,new)})/TB',fps=30,"
        f"drawbox=x=79:y=1009:w=265:h=37:color=0x101116:t=fill:enable='gte(t,{new[-2]+.03})',"
        f"drawtext=fontfile=assets/fonts/InterDisplay-Medium.otf:text='Voice by Diya':fontcolor=white:fontsize=25:x=83:y=1017:enable='gte(t,{new[-2]+.03})'[v];"
        "[1:a]aresample=48000,highpass=f=75,acompressor=threshold=-20dB:ratio=2:attack=18:release=150:makeup=2,"
        "equalizer=f=3200:t=q:w=1.2:g=0.8,aformat=channel_layouts=stereo,asplit[voice][key];"
        "[2:a]volume=0.28,highpass=f=65,lowpass=f=5500[bg];[bg][key]sidechaincompress=threshold=0.025:ratio=4:attack=12:release=520[duck];"
        "[voice][duck]amix=inputs=2:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=9,aresample=48000[a]")
    if legacy or sid.startswith("how-we-built-"):
        graph = graph.replace("x=79:y=1009:w=265:h=37","x=68:y=990:w=555:h=56").replace("x=83:y=1017","x=(w-tw)/2:y=1006")
    subprocess.run(["ffmpeg","-y","-v","error","-i",str(src),"-i",str(OUT/(sid+".wav")),"-i","music.wav",
        "-filter_complex",graph,"-map","[v]","-map","[a]","-c:v","libx264","-preset","veryfast",
        "-crf","22","-pix_fmt","yuv420p","-c:a","aac","-b:a","160k","-movflags","+faststart",str(dst)],check=True)
    streams = json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-of","json",str(dst)]))["streams"]
    assert [x["codec_type"] for x in streams] == ["video","audio"]
    assert all(abs(float(x["duration"])-new[-1]) < .18 for x in streams)
    assert streams[0]["width"] == 720 and streams[0]["height"] == 1280
    assert 5 < new[-1] < 179
    Path("checks").mkdir(exist_ok=True)
    subprocess.run(["ffmpeg","-v","error","-ss",str(new[-1]-2),"-i",str(dst),"-frames:v","1","-vf","scale=360:640",f"checks/{sid}.jpg"],check=True)
    print("Verified",sid,round(new[-1],2),flush=True)


if __name__ == "__main__":
    feed = json.loads((SITE/"feed.json").read_text())["shorts"]
    for sid in IDS[int(sys.argv[1])::5]:
        render(next(s for s in feed if s["id"]==sid))
