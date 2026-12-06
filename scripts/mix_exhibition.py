"""Narrated full exhibition with continuous gameplay, rendered only on mini."""
import json
from pathlib import Path
import sys

import numpy as np
import soundfile as sf

from mix_production import SR, FONT, audio, card, duration, fit, edges, mux, normalize, probe, run, voice


def main():
    manifest = json.loads(Path(sys.argv[1]).read_text())
    work=Path('output/exhibition-mix');work.mkdir(parents=True,exist_ok=True)
    out=Path('output/final');out.mkdir(exist_ok=True)
    videos=[]
    fps=manifest['fps']
    for i, game in enumerate(manifest['games'],1):
        label=work/f'game{i}.txt';label.write_text(f"SOL vs ASTRA | EXHIBITION {i} OF 2")
        vf=(f'setpts=N/({fps}*TB),drawbox=x=464:y=0:w=992:h=88:color=0x0b1015:t=fill,'
            f"drawtext=fontfile='{FONT}':textfile='{label}':fontsize=38:fontcolor=white:"
            'x=464+(992-text_w)/2:y=25')
        v=work/f'game{i}-silent.mp4'
        run(['ffmpeg','-v','error','-y','-i',game['video'],'-vf',vf,'-an','-c:v','libx264',
             '-preset','fast','-crf','19','-pix_fmt','yuv420p','-fps_mode','passthrough',
             '-enc_time_base','1/60000','-video_track_timescale','60000',str(v)])
        counts=[int(next(s for s in probe(p)['streams'] if s['codec_type']=='video')['nb_frames'])
                for p in (game['video'],v)]
        assert counts[0]==counts[1], 'An exhibition game frame was dropped or duplicated'
        videos.append(v)
    spoken=[voice(p) for p in manifest['voice']]
    image=work/'last.png'
    run(['ffmpeg','-v','error','-y','-sseof','-0.1','-i',str(videos[-1]),'-frames:v','1',str(image)])
    tail=work/'result.mp4'
    card(image,'TWO-GAME EXHIBITION\n'+manifest['result_label'],len(spoken[2])/SR+2,fps,tail)
    videos.append(tail)
    listing=work/'concat.txt'
    listing.write_text(''.join("file '"+str(v.resolve())+"'\n" for v in videos))
    silent=work/'full-silent.mp4'
    # Reset the complete sequence onto one frame clock. Copying segment timestamps
    # can repeat DTS at a PAL-rate boundary even when all frame counts agree.
    run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',str(listing),'-map','0:v:0',
         '-vf',f'setpts=N/({fps}*TB)','-fps_mode','passthrough','-enc_time_base','1/60000',
         '-c:v','libx264','-preset','fast','-crf','19','-pix_fmt','yuv420p',
         '-video_track_timescale','60000','-an',str(silent)])
    # Use exactly each encoded segment's duration so every join keeps A/V alignment.
    parts=[fit(edges(audio(g['video'])),duration(v))*.55 for g,v in zip(manifest['games'],videos)]
    starts=[0.,duration(videos[0]),duration(videos[0])+duration(videos[1])]
    parts.append(np.zeros((round(duration(tail)*SR),2),np.float32))
    bed=np.concatenate(parts)
    for at,clip in zip(starts,spoken):
        a,b=round(at*SR),round(at*SR)+len(clip)
        assert b<=len(bed)
        bed[a:b]*=.24
        end=min(len(bed),b+SR//3)
        bed[b:end]*=np.linspace(.24,1,end-b)[:,None]
        bed[a:b]+=clip
    fade=min(len(bed),SR*3//2)
    bed[-fade:]*=(.5+.5*np.cos(np.linspace(0,np.pi,fade)))[:,None]
    bed[-480:]=0
    premix,master=work/'premix.wav',work/'master.wav'
    sf.write(premix,bed,SR,subtype='FLOAT')
    gain=normalize(premix,master)
    target=out/'sol-versus-astra-sf2.mp4'
    mux(silent,master,target)
    run(['ffmpeg','-v','error','-xerror','-i',str(target),'-f','null','-'])
    counts=[int(next(s for s in probe(v)['streams'] if s['codec_type']=='video')['nb_frames']) for v in videos]
    actual=int(next(s for s in probe(target)['streams'] if s['codec_type']=='video')['nb_frames'])
    assert actual==sum(counts)
    Path('output/exhibition-results.json').write_text(json.dumps({'file':str(target),'frames':actual,
        'premix':str(premix),'fixed_gain_db':gain,'marks':starts},indent=2)+'\n')


if __name__=='__main__':
    main()
