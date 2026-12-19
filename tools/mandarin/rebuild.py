"""Rebuild the distributable Mandarin deltas from the original Chinese releases.

Only maintainers need zopfli. The installed application needs standard Python.
"""
from dataclasses import replace
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import argparse
import json
import re
import struct
import zlib

import zopfli.zlib
import trb_codec as trb
import script_codec as db
from chat_codec import parse_package, records, unpack, append_events, talk_only
from branches import compile_story
from make_delta import delta
from voice import source_files

HERE = Path(__file__).resolve().parent
SCRIPT = 'romfs/script/bin/script/'
TRB = 'romfs/SystemData/TextResource/textresource_jpn.trb'
IM = 'romfs/img.bin'


def read(name):
    return json.loads((HERE/name).read_text('utf-8-sig'))


def resources(fp):
    fp.seek(20)
    table = 0x800 + int.from_bytes(fp.read(4),'little')
    fp.seek(table+4)
    n, = struct.unpack('<I',fp.read(4))
    fp.read(4)
    offsets = {i:(block+1)*2048 for i,block in struct.iter_unpack('<II',fp.read(8*n))}
    addr = offsets[4073]
    fp.seek(addr)
    prefix = fp.read(32)
    size, = struct.unpack_from('<I',prefix,24)
    raw = prefix+fp.read(size-32)
    coverage = []
    for i in (5370,5371):
        fp.seek(offsets[i])
        start,count = struct.unpack_from('<IH',fp.read(16))
        if start!=16+12*count:
            raise ValueError('字库结构不匹配')
        coverage.append({k for k,_,_,_ in struct.iter_unpack('<IHHI',fp.read(start-16))})
    return addr,raw,coverage[0]&coverage[1]


def help_text(data,chars):
    t = trb.parse(data)
    lines = {int(k):v for k,v in read('help.json').items()}
    chars.update(''.join(lines.values()))
    added = set(''.join(s for i,s in lines.items() if not t.rows[i].flag))
    alphabet = t.table+sorted(added-set(t.table))
    codes = trb.index_of_table(alphabet)
    edits = {i:trb.encode_flag1(s) if t.rows[i].flag else trb.encode_flag0(s,codes,i)
             for i,s in lines.items()}
    new = trb.serialize(t,edits,alphabet if alphabet!=t.table else None,
                        declared={i:len(s.encode()) for i,s in lines.items()})
    back = trb.parse(new)
    assert back.payloads[b'INDX']==t.payloads[b'INDX']
    assert all(trb.decode_row(back,i)==s for i,s in lines.items())
    return new


def prompts(raw,role,number,chars):
    data = db.parse_dbin2(raw)
    slots = (2,4) if number=='041' else (9,10,11,15,16,17,36,37,38,51,52,53)
    for i in slots:
        name = ('爱花','凛子','宁宁')[role]
        word = (name+'对不起' if number=='041' else '我不会再犯了，请原谅我' if i<36
                else '我最喜欢'+name if i<51 else '喜欢你')
        row = data['entries'][i]['sdl2']['dialogs']
        # Preserve the recipient's own dialogue around the displayed command.
        s,count = re.subn(r'(?<=[「“])[^」”]+(?=[」”])',word,row[1])
        if count!=1:
            raise ValueError(f'口令提示布局不同 {role}/{number}/{i}')
        row[1] = s
        chars.update(word)
    return db.build_dbin2(data)


def as_list(blob,codec):
    return blob[:-1].decode(codec).split('\0')


def joined(lines,codec):
    return ('\0'.join(lines)+'\0').encode(codec)


def vocabulary(pack,who,rules,chat,chars):
    updated = compile_story(who,pack.entries) if chat else {}
    def get(i):
        return updated.get(i+who,unpack(pack.entries[i+who]))
    binary = get(6)
    rows = records(binary)
    words = as_list(get(20),'cp932')
    labels = as_list(get(23),'utf8')
    if len(words)!=len(labels) or len(words)!=rules['size']+(25 if chat else 0):
        raise ValueError('关键词表与基础版本不一致')
    for key,(speech,caption) in rules['direct'].items():
        k = int(key)
        words[k] = speech
        if caption and labels[k] not in ('NULL',''):
            labels[k] = caption
            chars.update(caption)
    added = {}
    for row_key,extras in rules['extras'].items():
        row = rows[int(row_key)]
        for kana,bindings in extras:
            for slot,caption in bindings:
                assert slot in struct.unpack_from('<32h',row,24)[:row[7]]
                labels[slot] = caption
                chars.update(caption)
            if kana not in added:
                added[kana] = len(words)
                words.append(kana)
                labels.append('NULL')
            pos = 24+2*row[7]
            assert row[7]<32 and row[pos:pos+2]==b'\xff\xff'
            struct.pack_into('<H',row,pos,added[kana])
            row[7]+=1
    if chat:
        chars.update(''.join(labels[rules['size']:]))
    assert len(added)==20
    updated.update({6+who:binary[:4]+b''.join(rows.values()),
                    20+who:joined(words,'cp932'),23+who:joined(labels,'utf8')})
    return updated


def captions(role,pack,read_file,script,chars):
    g = 'tka'[role]
    rel = SCRIPT+g+'141.dbin2'
    raw = read_file(rel)
    current = db.parse_dbin2(raw)['entries']
    if len(current)!=788:
        raise ValueError('已有字幕或事件数量不匹配')
    matched = {}
    for entries in (current,db.parse_dbin2(read_file(SCRIPT+g+'080.dbin2'))['entries']):
        for entry in entries:
            row = entry['sdl2']
            ops = row['unknown']
            if len(ops)==1 and (ops[0]['value0'],ops[0]['value1'],len(ops[0]['values']))==(0x24000,0x10000,1):
                matched[ops[0]['values'][0]['value0']]=row['dialogs'][1]
    extra = read('additional.json')
    commands = talk_only(script)
    lines,actions = [],[]
    triggers = bytearray(unpack(pack.entries[role]))
    obj = current[0]['sdl2']
    n = 0
    for j,(_,_,clip,_,event) in enumerate(struct.iter_unpack('<IIIIQ',triggers[4:])):
        if event or clip==0xffffffff:
            continue
        key = script[16:19]+(0x500+j).to_bytes(2,'big')+bytes(3)
        if clip in matched:
            obj['dialogs'][1]=matched[clip]
        else:
            obj['dialogs'][1]=extra[str(clip)]
            chars.update(obj['dialogs'][1])
            n+=1
        obj['unknown'][0]['values'][0]['value0']=clip
        lines.append((key,db.build_sdl2(obj)))
        actions.append((key,commands))
        struct.pack_into('<I',triggers,4+24*j+8,0xffffffff)
        triggers[4+24*j+16:4+24*j+24]=key[::-1]
    assert (len(lines),n)==((163,52) if g=='k' else (164,51))
    return bytes(triggers),bytes(append_events(raw,lines)),bytes(append_events(script,actions))


def repack(pack,edits,cache):
    pos = dec = pack.header.dec_data_off
    entries = []
    for i,e in enumerate(pack.entries):
        if i in edits:
            value = edits[i]
            if value not in cache:
                cache[value] = zopfli.zlib.compress(value,numiterations=7)
            data = cache[value]
            assert zlib.decompress(data)==value
            length=len(value)
        else:
            data,length=e.payload,e.dec_len
        entries.append(replace(e,payload=data,cmp_off=pos,cmp_len=len(data),dec_len=length,dec_off=dec))
        pos = (pos+len(data)+15)&~15
        dec = (dec+length+15)&~15
    if pos>pack.header.cmp_len:
        raise ValueError(f'需要 {pos} 字节，实际仅有 {pack.header.cmp_len} 字节。')
    new = replace(pack,header=replace(pack.header,dec_len=dec),entries=entries).serialize()
    back = parse_package(new)
    assert all(unpack(e)==edits.get(i,unpack(pack.entries[i])) for i,e in enumerate(back.entries))
    return new


def microphone_edits():
    return [(off,word.encode(enc).ljust(length,b'\0')) for off,enc,word,length in read('mic.json')]


def build(patches,script_dir,path):
    if not __debug__:
        raise ValueError('请勿使用 Python -O 运行构建。')
    if script_dir is not None and (script_dir/'script/bin/script').is_dir():
        script_dir=script_dir/'script/bin/script'
    mic=microphone_edits()
    commands=b''.join(off.to_bytes(3,'big')+len(data).to_bytes(2,'big')+data for off,data in mic)
    rules=read('commands.json')
    events={g+'141.sbin2':(script_dir/(g+'141.sbin2')).read_bytes() for g in 'tka'} if script_dir else {}
    versions=[]
    parts={}
    compressed={}
    bank_by_raw={}
    for tag,archive in patches:
        print('Reading',tag,flush=True)
        with source_files(archive) as (files,checks):
            def src(rel):return files[rel].read_bytes()
            with files[IM].open('rb') as fp:
                offset,raw,font=resources(fp)
            pack=parse_package(raw)
            bank=bank_by_raw.setdefault(raw,tag)
            edits={}
            chars=set()
            if 'code.bin' in files:
                before=src('code.bin')
                after=bytearray(before)
                for off,payload in mic:
                    if off+len(payload)>=len(after) or before[off+len(payload)]!=0:
                        raise ValueError('无法匹配麦克风程序段。')
                    after[off:off+len(payload)] = payload
                edits['code.bin']=bytes(after)
            elif 'code.ips' in files:
                ips=src('code.ips')
                if ips[:10]!=b'PATCH\x06\x8b\xe8\x00\x37' or ips[65:]!=b'EOF':
                    raise ValueError('未知的原版程序补丁，需先确认写入范围。')
            edits[TRB]=help_text(src(TRB),chars)
            assert len(edits[TRB])<=struct.unpack_from('<I',src(TRB.replace('jpn','config')),8)[0]
            caption_tables={}
            for w,g in enumerate('tka'):
                for number in ('041','102'):
                    rel=SCRIPT+g+number+'.dbin2'
                    edits[rel]=prompts(src(rel),w,number,chars)
                if not events:
                    continue
                file=g+'141.sbin2'
                caption_tables[w],edits[SCRIPT+g+'141.dbin2'],script=captions(w,pack,src,events[file],chars)
                change=delta(events[file],script)
                assert change==parts.setdefault('jp/'+file,change)
            if bank==tag:
                for chat in (False,True):
                    updates={}
                    for w in range(3):
                        updates.update(vocabulary(pack,w,rules[w],chat,chars))
                    for sub in ((False,True) if events else (False,)):
                        kind=('sub' if chat else 'core-sub') if sub else ('talk' if chat else 'core')
                        payload=repack(pack,{**updates,**(caption_tables if sub else {})},compressed)
                        parts[tag+'/'+kind]=delta(raw,payload)
                        print(tag,kind,'ready',flush=True)
            missing=''.join(sorted(c for c in chars if not c.isspace()and int.from_bytes(c.encode(),'big')not in font))
            if missing:raise ValueError(f'{tag} 缺字 {missing}')
            table={}
            for rel,data in edits.items():
                change=delta(src(rel),data)
                key=tag+'/'+rel
                if tag!=bank and parts.get(bank+'/'+rel)==change:key=bank+'/'+rel
                parts[key]=change
                table[rel]=key
            inputs={n:checks[n] for n in [IM,*table,TRB.replace('jpn','config')]+(['code.ips']if 'code.ips' in files else [])}
            versions.append(dict(version=tag,bank=bank,count=len(files),offset=offset,size=len(raw),
                                 inputs=inputs,edits=table,events={n:zlib.crc32(s)for n,s in events.items()}))
    with ZipFile(path,'w',ZIP_DEFLATED,compresslevel=9) as out:
        out.writestr('commands.ips',commands)
        for key,val in parts.items():out.writestr(key,val)
        out.writestr('versions',json.dumps(versions,separators=(',',':')))
    print('Wrote',path,path.stat().st_size,flush=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--scripts',type=Path,help='选填，加入日版脚本后可生成独白字幕选项')
    for key in ('211','212','r4','r9'):
        cli.add_argument('--'+key,type=Path)
    cli.add_argument('--output',type=Path,default=HERE/'voice.dat')
    a=cli.parse_args()
    selected=[(k,getattr(a,k))for k in ('211','212','r4','r9')if getattr(a,k)]
    if not selected:cli.error('请指定至少一份原始中文补丁。')
    build(selected,a.scripts,a.output)
