import sys,json; sys.path.insert(0,'/tmp/claude-0/s/815064419472/scratchpad')
from publish import gh,FOOT,REPO
import re
def make(head,base,title,short,long,nr):
    t=f"## Кратко\n\n{short}\n\n> **{nr}** в цепочке. База: `{base}`. Сливать после предыдущего.\n\n## Подробно\n\n{long}{FOOT}"
    t=re.sub(r'(?<![\w/`\[#])#(\d+)\b',r'[#\1](https://github.com/Aalerti/grovelet/pull/\1)',t)
    ex=json.loads(__import__('subprocess').run(['gh','api',f'{REPO}/pulls?state=open&head=aalerti:{head}'],capture_output=True,text=True).stdout)
    r=gh('PATCH',f"{REPO}/pulls/{ex[0]['number']}",{'title':title,'body':t}) if ex else gh('POST',f'{REPO}/pulls',{'title':title,'head':head,'base':base,'body':t})
    print(r['number'],head,'->',r['base']['ref'],r['additions'],r['deletions'])
