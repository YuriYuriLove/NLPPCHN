"""Optional original-voice conversation branches."""
import struct
from chat_codec import records, unpack

INTRO = '聊聊从前'
NORMAL = '随便聊聊'
START = '初遇'
ENTRY_ID = 2540
FREE = 2585
STORY = {'初遇': (296, [('当然还记得', 297, '初约'), ('好像忘了', 298, '喜欢')]),
 '初约': (300, [('当时好紧张', 301, '告白'), ('有点害羞', 303, '喜欢哪里')]),
 '告白': (304, [('那天我忘不了', 305, '以后'), ('这个要保密', 307, '喜欢哪里')]),
 '喜欢': (251, [('当然喜欢', 252, '初约'), ('最喜欢你了', 253, '喜欢哪里')]),
 '喜欢哪里': (257,
          [('喜欢你的笑容', 258, '以后'), ('你的发型', None, '发型'), ('全都喜欢', 446, '小动物')]),
 '发型': (449, [('特别适合你', 450, '地点'), ('下次告诉你', 452, '以后')]),
 '小动物': (240, [(['像只小兔子', '像只小猫咪', '像只小狸猫'], 241, '地点'), ('有点像小鹿', 242, '以后')]),
 '以后': (279, [('一起去约会吧', 280, '地点'), ('聊聊梦想吧', None, '梦想')]),
 '地点': (219, [('去公园散步', 220, '期待'), ('有你就好', 226, None)]),
 '期待': (94, [('我很期待', 95, None), ('先想想吃什么', 1181, None)]),
 '梦想': (288, [('想做一款游戏', 289, None), ('我还没想好', 290, None)])}
KANA = {'聊聊从前': 'リョリョソンチェン',
 '随便聊聊': 'スイビエンリョリョ',
 '当然还记得': 'タンランハイジダ',
 '好像忘了': 'ハオシャンワンナ',
 '当时好紧张': 'タンシハオジンジャン',
 '有点害羞': 'ヨデンハイショウ',
 '那天我忘不了': 'ナティエンオワンブリャオ',
 '这个要保密': 'ジャガヤオバオミ',
 '当然喜欢': 'タンランシファン',
 '最喜欢你了': 'ツイシファニラ',
 '喜欢你的笑容': 'シファニデシャオロン',
 '你的发型': 'ニダファシン',
 '全都喜欢': 'チェントシファン',
 '特别适合你': 'タビエシホニ',
 '下次告诉你': 'シャツカオスニ',
 '像只小兔子': 'シャンジシャオトズ',
 '像只小猫咪': 'シャンチシャオマオミ',
 '像只小狸猫': 'シャンジシャオリマオ',
 '有点像小鹿': 'ヨデンシャシャオル',
 '一起去约会吧': 'イチーチュイェホイバ',
 '聊聊梦想吧': 'リャオリャオモンシャンバ',
 '去公园散步': 'チゴンエンサンブ',
 '有你就好': 'ヨニジョハオ',
 '我很期待': 'オハンチダイ',
 '先想想吃什么': 'シェンシャンシャンチシェマ',
 '想做一款游戏': 'シャンゾイクワンヨシ',
 '我还没想好': 'オハイメシャンハオ'}
QUESTION = {k: FREE+i for i,k in enumerate(STORY)}
def choices(topic,who):
    return [(line[who] if isinstance(line,list) else line, reply, dest)
            for line,reply,dest in STORY[topic][1]]

def branches(who):
    # Match the game's silent topic launcher, followed by a speaking question.
    yield ENTRY_ID, INTRO, None, [QUESTION[START]]
    ix=FREE+len(STORY)
    for topic,(source,items) in STORY.items():
        yield QUESTION[topic], None, source, list(range(ix,ix+len(items)))
        for line,reply,dest in choices(topic,who):
            yield ix,line,reply,[QUESTION[dest]] if dest else []
            ix+=1

def link_ids(rec,table):
    return list(struct.unpack_from('<%dH'%rec[8],table,struct.unpack_from('<H',rec,4)[0]*2))

def compile_story(who,parts):
    get=lambda i:unpack(parts[i+who])
    data=get(6)
    src=records(data)
    links=bytearray(get(17))
    jp=bytearray(get(20))
    zh=bytearray(get(23))
    assert jp.count(0)==zh.count(0)
    touched=set()
    def connect(row,targets):
        struct.pack_into('<H',row,4,len(links)//2)
        row[8]=len(targets)
        links.extend(struct.pack('<%dH'%len(targets),*targets))
    # All 12 greetings share the same follow-ups. Offer a choice before handing off.
    entrances=[(i,link_ids(row,links)) for i,row in src.items()
               if 2534 in link_ids(row,links)]
    assert {i for i,_ in entrances}=={*range(12),34}
    incoming={k for row in src.values() for k in link_ids(row,links)}
    feedback={k for k,op,param in struct.iter_unpack('<hhh',get(14)) if op}
    usual = link_ids(src[0],links)
    for i,dests in entrances:
        if i<12:
            assert dests==usual
            connect(src[i],[ENTRY_ID,ENTRY_ID+1])
            src[i][9]=0xff
        else:
            connect(src[i],[ENTRY_ID]+dests)
    branch = list(branches(who)) + [(ENTRY_ID+1,NORMAL,None,usual)]
    for i,spoken,cue,dests in branch:
        row=src[i]
        assert i not in incoming and i not in feedback and i not in touched
        assert row[6:9]==b'\x12\0\0' and not any(row[16:24])
        touched.add(i)
        row[6]=0x52 if spoken else 0x32
        row[7]=int(bool(spoken))
        row[9]=0xff
        struct.pack_into('<H',row,10,1)
        # Copy only the original scene key, never a persistent feedback operation.
        if cue is not None:
            row[16:24]=src[cue][16:24]
            assert any(row[16:24])
        if spoken:
            slot=jp.count(0)
            struct.pack_into('<h',row,24,slot)
            jp.extend(KANA[spoken].encode('cp932')+b'\0')
            zh.extend(spoken.encode('utf-8')+b'\0')
        connect(row,dests)
    assert len(touched)==2+len(STORY)+sum(len(r[1]) for r in STORY.values())
    assert jp.count(0)==zh.count(0)
    return {6+who:data[:4]+b''.join(src.values()),17+who:bytes(links),
            20+who:bytes(jp),23+who:bytes(zh)}
