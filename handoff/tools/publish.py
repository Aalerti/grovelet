import json, re, runpy, subprocess, sys
S='/tmp/claude-0/s/815064419472/scratchpad/'
P={**runpy.run_path(S+'bodies/part1.py')['P'],**runpy.run_path(S+'bodies/part2.py')['P']}
CH=list(P)
REPO='repos/aalerti/grovelet'
EXIST={"feat/api-token":8,"feat/sqlite-index":5,"feat/event-store":9,"feat/event-windows":12,"feat/ical-export":13,"feat/note-metadata":10,"feat/attachment-blobs":11}
FOOT="\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)\n\nhttps://claude.ai/code/session_0155oQAK35Stx2r7ETBUTrqC\n"
def gh(method,path,data):
    r=subprocess.run(['gh','api','-X',method,path,'--input','-'],input=json.dumps(data),text=True,capture_output=True)
    if r.returncode: print(method,path,r.stdout[:500],r.stderr[:300]); sys.exit(1)
    return json.loads(r.stdout)
def body(i,b):
    _,short,long=P[b]
    base='`main`' if i==0 else f'`{CH[i-1]}`'
    where=f"> **{i+1} из {len(CH)}** в цепочке. База: {base}." + ("" if i==0 else " Сливать после предыдущего.")
    t=f"## Кратко\n\n{short}\n\n{where}\n\n## Подробно\n\n{long}{FOOT}"
    return re.sub(r'(?<![\w/`\[#])#(\d+)\b',r'[#\1](https://github.com/Aalerti/grovelet/pull/\1)',t)
if __name__=='__main__':
    assert len(CH)==34, len(CH)
    nums={}
    if '--dry' in sys.argv: print(body(9,CH[9])); print([b for b in CH]); sys.exit()
    for i,b in enumerate(CH):
        base='main' if i==0 else CH[i-1]
        if b in EXIST:
            r=gh('PATCH',f'{REPO}/pulls/{EXIST[b]}',{'base':base,'body':body(i,b)})
        else:
            r=gh('POST',f'{REPO}/pulls',{'title':P[b][0],'head':b,'base':base,'body':body(i,b)})
        nums[b]=r['number']; print(r['number'],b,'->',r['base']['ref'],r['commits'],r['additions'],r['deletions'],flush=True)
    json.dump(nums,open(S+'nums.json','w'))
