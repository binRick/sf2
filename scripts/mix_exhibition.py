"""Narrated full exhibition with continuous gameplay, rendered only on mini."""
import json
import math
from pathlib import Path
import sys

import numpy as np
import soundfile as sf

from mix_production import SR, FONT, audio, duration, fit, edges, mux, normalize, probe, run, voice


def verify_video_clock(path, fps):
    """Validate the encoded clock without a 50 fps null-muxer rounding artifact."""
    import subprocess

    streams=probe(path)['streams']
    v=next(s for s in streams if s['codec_type']=='video')
    a=next(s for s in streams if s['codec_type']=='audio')
    assert v['time_base']=='1/60000'
    assert abs(float(v['duration'])-float(a['duration']))<.001
    expected={math.floor(60000/fps),math.ceil(60000/fps)}
    report={'frames':int(v['nb_frames']),'av_delta_seconds':abs(float(v['duration'])-float(a['duration']))}
    for mode,entry,key in [('packets','packet=dts','dts'),
                           ('frames','frame=best_effort_timestamp','best_effort_timestamp')]:
        rows=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
            '-show_'+mode,'-show_entries',entry,'-of','json',str(path)],stdin=subprocess.DEVNULL))[mode]
        values=[int(r[key]) for r in rows]
        steps=[b-a for a,b in zip(values,values[1:])]
        assert len(values)==report['frames'] and set(steps)<=expected
        report[mode+'_step_ticks']=[min(steps),max(steps)]
    # The null output otherwise inherits rounded r_frame_rate=50 and can report
    # duplicate DTS even though the source's 1/60000 clock is strictly monotonic.
    run(['ffmpeg','-v','error','-xerror','-i',str(path),'-fps_mode','passthrough',
         '-enc_time_base:v','1/60000','-f','null','-'])
    return report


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
    result_text=work/'result.txt'
    result_text.write_text(manifest['result_label'])
    heading=work/'result-heading.txt'
    heading.write_text('PIPELINE CHECK - DO NOT PUBLISH' if manifest.get('pilot') else 'EXHIBITION COMPLETE')
    # Keep the actual final game image bright and visible. Put the result in the
    # old side panel rather than dimming the fight into a full-screen text card.
    vf=('drawbox=x=0:y=88:w=464:h=992:color=0x0b1015:t=fill,'
        'drawbox=x=464:y=0:w=992:h=88:color=0x0b1015:t=fill,'
        f"drawtext=fontfile='{FONT}':textfile='{heading}':fontsize=38:fontcolor=white:"
        'x=464+(992-text_w)/2:y=25,'
        f"drawtext=fontfile='{FONT}':text='RESULT':fontsize=52:fontcolor=white:x=26:y=150,"
        f"drawtext=fontfile='{FONT}':textfile='{result_text}':fontsize=36:fontcolor=0xFFD23F:"
        'line_spacing=30:x=26:y=280')
    run(['ffmpeg','-v','error','-y','-loop','1','-i',str(image),'-t',str(len(spoken[2])/SR+2),
         '-vf',vf,'-r',str(fps),'-c:v','libx264','-crf','19','-pix_fmt','yuv420p',
         '-video_track_timescale','60000','-an',str(tail)])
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
    clock=verify_video_clock(target,fps)
    counts=[int(next(s for s in probe(v)['streams'] if s['codec_type']=='video')['nb_frames']) for v in videos]
    actual=int(next(s for s in probe(target)['streams'] if s['codec_type']=='video')['nb_frames'])
    assert actual==sum(counts)
    Path('output/exhibition-results.json').write_text(json.dumps({'file':str(target),'frames':actual,
        'premix':str(premix),'fixed_gain_db':gain,'marks':starts,'clock':clock},indent=2)+'\n')


if __name__=='__main__':
    main()
