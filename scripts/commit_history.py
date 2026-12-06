"""Import clearly labelled reconstructions without rewriting working files."""
from pathlib import Path
import json
import subprocess

ROOT=Path(__file__).resolve().parent.parent


def git(*args,tree=None):
    command=['git','--git-dir='+str(ROOT/'.git')]
    if tree is not None:command+=['--work-tree='+str(tree)]
    command+=list(args)
    return subprocess.check_output(command,cwd=ROOT,text=True,encoding='utf-8').strip()


if (ROOT/'.git').exists():raise SystemExit('Repository already exists; refusing to recreate history')
subprocess.run(['git','init','-b','main'],cwd=ROOT,check=True)
git('config','user.name','Sonh66')
git('config','user.email','225304509+Sonh66@users.noreply.github.com')
git('config','core.autocrlf','false')
git('config','core.quotepath','false')
history={}
specs=[
 ('1.0.0','.release-work/snapshots/v1.0.0','Reconstruct recorded manual-mode prototype (original build unavailable)'),
 ('1.1.0','.release-work/snapshots/v1.1.0','Reconstruct recorded automatic-routing version (original build unavailable)'),
 ('1.2.0','.release-work/snapshots/v1.2','Preserve actual nested-VNC snapshot before Chinese transport changes'),
]
for version,folder,message in specs:
    tree=ROOT/folder
    (tree/'CHANGELOG.md').write_text('# '+version+'\n\n'+message+'\n\nImported now with actual commit dates; historical reconstructions are not original lost builds.\n',encoding='utf-8')
    git('add','--all',tree=tree)
    git('commit','-m',message,tree=tree)
    sha=git('rev-parse','HEAD')
    git('tag','-a','v'+version,'-m',message)
    history[version]=sha
(ROOT/'.release-work/git-history.json').write_text(json.dumps(history,indent=2),encoding='utf-8')
print(json.dumps(history))
