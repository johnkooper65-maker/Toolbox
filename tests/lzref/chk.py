import json,sys
sys.path.insert(0,'/home/claude/stage/toolbox')
from toolbox_app import rpgm
bad=0
for e in json.load(open('samples.json')):
    s,c=e['s'],e['c']
    mine=rpgm.lz_compress_to_base64(s)
    back=rpgm.lz_decompress_from_base64(c) if s else ""
    back2=rpgm.lz_decompress_from_base64(mine) if s else ""
    ok=(mine==c) and (back==s or not s) and (back2==s or not s)
    if not ok:
        bad+=1; print("FAIL",repr(s[:30]),mine[:40],c[:40], back==s, back2==s)
print("bad",bad)
