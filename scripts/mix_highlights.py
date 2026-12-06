"""Render curated replay highlights on mini, preserving game audio and MK tails.

Run from the production directory: uv run --with numpy --with soundfile python
mix_highlights.py highlights/manifest.json. Source tapes remain untouched.
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np
import soundfile as sf

from mix_production import SR, FONT, audio, duration, edges, fit, mux, normalize, probe, run, voice


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('manifest', type=Path)
    args = ap.parse_args()
    manifest = json.loads(args.manifest.read_text())
    root = args.manifest.parent
    outputs = []
    for item in manifest['clips']:
        work = root / item['id']
        work.mkdir(exist_ok=True)
        source = Path(item['source'])
        start = item['start']
        source_duration = duration(source)
        stop = item.get('end', source_duration)
        if not 0 <= start < stop <= source_duration:
            raise ValueError('Highlight range is outside its verified source')
        spoken = [(line['at'], voice(root / 'voice' / line['file'])) for line in item['lines']]
        speech_end = max(at + len(samples) / SR for at, samples in spoken)
        length = math.ceil(max(stop - start + 3, speech_end + 1.8) * 50) / 50
        live = stop - start
        title = work / 'title.txt'
        title.write_text(item['heading'])
        labels = work / 'labels.txt'
        labels.write_text(item.get('labels', 'CLAUDE = RYU     CHATGPT = KEN'))
        caption_filters = []
        for n, line in enumerate(item['lines']):
            text = work / f'caption-{n}.txt'
            text.write_text(line['caption'])
            end = item['lines'][n+1]['at'] if n+1 < len(item['lines']) else length
            caption_filters.append(
                f"drawtext=fontfile='{FONT}':textfile='{text}':fontsize=52:fontcolor=white:"
                f"line_spacing=18:x=(w-text_w)/2:y=1470:enable='between(t,{line['at']},{end})'")
        result = work / 'result.txt'
        result.write_text(item['result'])
        vf = (
            f'[0:v]trim=duration={live},setpts=PTS-STARTPTS,split=2[bg][game];'
            '[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,'
            'gblur=sigma=32,eq=brightness=-0.28[back];'
            '[game]crop=992:822:464:88,scale=1080:896:flags=neighbor[front];'
            '[back][front]overlay=0:480,'
            'drawbox=x=0:y=0:w=iw:h=480:color=black@0.55:t=fill,'
            'drawbox=x=0:y=1376:w=iw:h=544:color=black@0.65:t=fill,'
            f"drawtext=fontfile='{FONT}':textfile='{title}':fontsize=76:fontcolor=0xFFD23F:"
            'line_spacing=18:x=(w-text_w)/2:y=135,'
            f"drawtext=fontfile='{FONT}':textfile='{labels}':fontsize=40:fontcolor=white:"
            'x=(w-text_w)/2:y=365,' + ','.join(caption_filters) + ','
            f"drawtext=fontfile='{FONT}':text='STREET FIGHTER II TURBO':fontsize=35:"
            'fontcolor=white:x=(w-text_w)/2:y=1760,'
            f"drawtext=fontfile='{FONT}':textfile='{result}':fontsize=42:fontcolor=0xFFD23F:"
            f"line_spacing=12:x=(w-text_w)/2:y=1120:box=1:boxcolor=black@0.85:boxborderw=20:enable='gte(t,{live})',"
            f'tpad=stop_mode=clone:stop_duration={length-live},fps=50[v]')
        # Apply the result overlay after tpad so its clock also advances on the held final frame.
        pad = f'tpad=stop_mode=clone:stop_duration={length-live},'
        vf = vf.replace('setpts=PTS-STARTPTS,split', 'setpts=PTS-STARTPTS,' + pad + 'split')
        vf = vf.replace(',' + pad + 'fps=50[v]', ',fps=50[v]')
        silent = work / 'silent.mp4'
        run(['ffmpeg', '-v', 'error', '-y', '-ss', str(start), '-i', str(source), '-t', str(length),
             '-filter_complex', vf, '-map', '[v]', '-an', '-c:v', 'libx264', '-preset', 'fast',
             '-crf', '20', '-pix_fmt', 'yuv420p', '-video_track_timescale', '60000', str(silent)])
        length = duration(silent)
        # Keep the recorded SF music/effects; smooth fixed duck envelopes under each spoken clip.
        bed = fit(edges(audio(source)[round(start*SR):round(stop*SR)]), length) * .55
        duck = np.ones(len(bed), dtype=np.float32)
        for at, samples in spoken:
            a, b = round(at*SR), min(len(bed), round(at*SR)+len(samples))
            lo, hi = max(0, a-SR//8), min(len(bed), b+SR//3)
            duck[lo:a] = np.minimum(duck[lo:a], np.linspace(1, .24, a-lo))
            duck[a:b] = np.minimum(duck[a:b], .24)
            duck[b:hi] = np.minimum(duck[b:hi], np.linspace(.24, 1, hi-b))
        bed *= duck[:, None]
        for at, samples in spoken:
            a = round(at*SR)
            assert a + len(samples) <= len(bed), 'Narration tail would be clipped'
            bed[a:a+len(samples)] += samples
        fade = min(len(bed), round(1.5*SR))
        bed[-fade:] *= (.5 + .5*np.cos(np.linspace(0, np.pi, fade)))[:, None]
        bed[-480:] = 0
        premix, master = work / 'premix.wav', work / 'master.wav'
        sf.write(premix, bed, SR, subtype='FLOAT')
        gain = normalize(premix, master)
        target = root / (item['id'] + '.mp4')
        mux(silent, master, target)
        v = next(s for s in probe(target)['streams'] if s['codec_type']=='video')
        assert (v['width'], v['height']) == (1080, 1920)
        run(['ffmpeg', '-v', 'error', '-i', str(target), '-f', 'null', '-'])
        outputs.append({'file':str(target), 'premix':str(premix), 'duration':length,
                        'frames':int(v['nb_frames']), 'fixed_gain_db':gain})
        print(json.dumps(outputs[-1]), flush=True)
    (root / 'results.json').write_text(json.dumps(outputs, indent=2)+'\n')


if __name__ == '__main__':
    main()
