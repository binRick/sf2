"""One genuine image-and-facts decision per native account, before recording."""
import asyncio
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from referee import protocol
from referee.config import load_config
from referee.emulator import Emulator
from referee.facts import read_facts, accepts_input
from referee.menus import start_state_path
from referee.player import PlayerProcess, player_command, run_as_cleanup


async def main():
    work = ROOT/'renders/exhibitions/sol-astra-20261206'
    cfg = load_config(work/'operator/sf2.toml')
    shared = cfg.shots_root/'sol-astra-20261206-preflight'
    shared.mkdir(exist_ok=True)
    shot = shared/'frame.png'
    emu = Emulator(cfg)
    try:
        emu.load_state(start_state_path(cfg,'ryu','ken').read_bytes())
        facts = read_facts(emu.ram())
        while not accepts_input(facts.phase):
            emu.step([],[])
            facts = read_facts(emu.ram())
        shot.write_bytes(emu.frame_png())
    finally:
        emu.close()
    results = []
    for key,side,char in [('claude','P1','ryu'),('chatgpt','P2','ken')]:
        info = cfg.players[key]
        cmd,cwd = player_command(str(info.dir), cfg)
        player = PlayerProcess(info.ai,side,cmd,cwd,work/(info.ai.lower()+'-preflight.log'),
                               cleanup=run_as_cleanup(info.run_as))
        try:
            await player.start(protocol.hello(info.ai,side,char,cfg))
            answer = await player.ask(protocol.decide(1,'preflight',1,1,1,side,char,shot,facts),20)
            result = {'model':info.model,'account':info.run_as,'status':answer.status,
                      'seconds':answer.seconds,'reason':answer.error}
            results.append(result)
            print(json.dumps(result),flush=True)
            if answer.status != 'ok':
                raise RuntimeError('Genuine player preflight failed: '+info.ai)
        finally:
            await player.stop()
    (work/'preflight.json').write_text(json.dumps(results,indent=2)+'\n')


if __name__ == '__main__':
    asyncio.run(main())
