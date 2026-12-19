"""对原中文补丁应用离线语音增补，默认仅启用固定口令。"""
import argparse
from contextlib import ExitStack, contextmanager
import json
from pathlib import Path
import re
import shutil
import struct
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile,BadZipFile,Path as ZipPath
from zlib import crc32

TITLE='00040000000F4E00'
SCRIPT='romfs/script/bin/script/'
DATA=Path(__file__).with_name('voice.dat')
PREFIXES=(TITLE+'/', 'luma/titles/'+TITLE+'/')
POINTER=2048+20*4073+8
BLOCK=1024*1024


def apply_delta(source, delta):
    """A literal follows a negative offset; a copy command has no inline data."""
    out=bytearray()
    pos=0
    while pos<len(delta):
        if pos+8>len(delta):
            raise ValueError('差分指令不完整。')
        offset,size=struct.unpack_from('<iI',delta,pos)
        pos+=8
        if offset==-1:
            if pos+size>len(delta):
                raise ValueError('新增数据不完整。')
            out+=delta[pos:pos+size]
            pos+=size
        elif offset>=0 and offset+size<=len(source):
            out+=source[offset:offset+size]
        else:
            raise ValueError('差分和原文件大小不匹配。')
    return out


def _relative(name):
    """把 ZIP 内的名称整理成安全的相对路径。"""
    name = name.replace('\\', '/')
    if name.startswith('/') or ':' in name:
        raise ValueError('压缩包路径异常：' + name)
    parts = [part for part in name.split('/') if part not in ('', '.')]
    if not parts or any(part == '..' for part in parts):
        raise ValueError('压缩包路径异常：' + name)
    return '/'.join(parts)


def _collect(original):
    """收集两套可能布局下的游戏文件。"""
    found = {prefix: {} for prefix in PREFIXES}
    for item in original.infolist():
        if item.is_dir():
            continue
        name = _relative(item.filename)
        for prefix in PREFIXES:
            if name.startswith(prefix):
                rel = name[len(prefix):]
                if not rel:
                    break
                if rel in found[prefix]:
                    raise ValueError('压缩包内有重复文件：' + rel)
                found[prefix][rel] = item
                break
    for files in found.values():
        seen = {}
        for rel in files:
            key = rel.casefold()
            if key in seen:
                raise ValueError('压缩包内文件名冲突：' + seen[key] + ' / ' + rel)
            seen[key] = rel
    return found


@contextmanager
def source_files(source):
    """Open a Luma archive or the three original V2.1.2 files in place."""
    source = Path(source)
    if source.is_dir():
        source = source/'img.bin'
    if source.name.lower() != 'img.bin':
        with ZipFile(source) as z:
            options = [m for m in _collect(z).values() if m]
            if len(options) != 1:
                raise ValueError('需要仅含一个目标游戏目录的原始中文 Luma ZIP。')
            items = options[0]
            yield ({k: ZipPath(z, v.filename) for k, v in items.items()},
                   {k: v.CRC for k, v in items.items()})
        return

    image = 'romfs/img.bin'
    files = {image: source}
    checks = {}
    with ExitStack() as stack:
        for name, dest, expected in (
            ('script.zip', 'romfs/script/bin/', r'script/[a-z][0-9]{3}\.dbin2'),
            ('TextResource.zip', 'romfs/SystemData/', r'TextResource/textresource_(?:jpn|config)\.trb'),
        ):
            path = source.parent/name
            if not path.is_file():
                raise ValueError('2.1.2 需要将 img.bin、script.zip 和 TextResource.zip 放在同一目录。')
            z = stack.enter_context(ZipFile(path))
            for entry in z.infolist():
                if entry.is_dir():
                    continue
                key = dest+entry.filename
                if not re.fullmatch(expected, entry.filename) or key in files:
                    raise ValueError(name+' 内容不符合 2.1.2 原始分包格式。')
                files[key] = ZipPath(z, entry.filename)
                checks[key] = entry.CRC
        crc = 0
        with source.open('rb') as fp:
            while block := fp.read(BLOCK):
                crc = crc32(block, crc)
        checks[image] = crc
        yield files, checks


def _choose(checks, versions):
    hits = [v for v in versions if len(checks)==v['count'] and v['inputs']
            and all(checks.get(k)==value for k,value in v['inputs'].items())]
    if not hits:
        raise ValueError('底包与此增补不匹配。请用原始 2.1.1、2.2.2 r4、2.2.2e r9 ZIP 或 2.1.2 三件套。')
    if len(hits) > 1:
        raise ValueError('无法确定要使用的游戏文件或版本，请使用未改动的原始 Luma ZIP。')
    return hits[0]


def _bank_path(info, story, events):
    kind = ('sub' if events else 'talk') if story else ('core-sub' if events else 'core')
    return info['bank'] + '/' + kind


def _event_file(root, name):
    for rel in (name, 'script/bin/script/' + name,
                'romfs/script/bin/script/' + name):
        path = root / rel
        if path.is_file():
            return path
    return None


def _variant(story, events):
    text = '普通话口令和帮助'
    if story:
        text += '＋聊聊从前'
    if events:
        text += '＋独白字幕'
    return text



def install(archive, events=None, *, story=False, output=None):
    archive=Path(archive)
    if not DATA.is_file():
        raise FileNotFoundError('请把 voice.py 和 voice.dat 放在一起。')
    with source_files(archive) as (files,checks), ZipFile(DATA) as patch:
        info=_choose(checks,json.loads(patch.read('versions')))
        extra={}
        if events:
            if not info['events']:
                raise ValueError('此增补包没有独白字幕。请取消字幕选项，或由维护者使用 --scripts 构建含字幕的版本。')
            for file in ('t141.sbin2','k141.sbin2','a141.sbin2'):
                path=_event_file(Path(events),file)
                if not path or crc32(raw:=path.read_bytes())!=info['events'][file]:
                    raise ValueError('请选择含有三份原版 141.sbin2 脚本的日版 RomFS。无法匹配 '+file)
                extra[SCRIPT+file]=apply_delta(raw,patch.read('jp/'+file))
            if files.keys() & extra.keys():
                raise ValueError('底包已有动作脚本，不能覆盖。')
        if 'code.bin' in files and 'code.ips' in files:
            raise ValueError('同时存在 code.bin 和 code.ips，请核对原始版本。')
        if 'code.bin' in files and 'code.bin' not in info['edits']:
            raise ValueError('缺少本版的程序差分。')
        if 'code.bin' not in files:
            base=files['code.ips'].read_bytes() if 'code.ips' in files else b'PATCHEOF'
            if base[:5]!=b'PATCH' or base[-3:]!=b'EOF':
                raise ValueError('原包 IPS 格式不正确。')
            extra['code.ips']=base[:-3]+patch.read('commands.ips')+b'EOF'
        variant=_variant(story,bool(events))
        label={'211':'2.1.1','212':'2.1.2','r4':'2.2.2 r4','r9':'2.2.2e r9'}[info['version']]
        output=Path(output) if output else archive.parent/('新爱相随＋ '+label+' '+variant)
        if output.exists():
            raise FileExistsError('同名目录已存在。请先改名或选择新位置。\n'+str(output))
        output.parent.mkdir(parents=True,exist_ok=True)
        with TemporaryDirectory(dir=output.parent) as tmp:
            title=Path(tmp)/'luma/titles'/TITLE
            for name,item in files.items():
                if name not in ('code.bin','code.ips') and not name.startswith('romfs/') and not (
                        '/' not in name and name.startswith('README') and name.endswith('.txt')):
                    raise ValueError('原补丁中有未知文件。请检查 '+name)
                path=title/name
                if not path.resolve().is_relative_to(title.resolve()):
                    raise ValueError('压缩包路径异常。')
                path.parent.mkdir(parents=True,exist_ok=True)
                if name=='romfs/img.bin':
                    with item.open('rb') as src, path.open('w+b') as out:
                        shutil.copyfileobj(src,out,BLOCK)
                        out.seek(info['offset'])
                        before=out.read(info['size'])
                        bank=_bank_path(info,story,bool(events))
                        after=apply_delta(before,patch.read(bank))
                        # Older Chinese archives have a different signature from the
                        # cartridge. Preserve their header and 33-member directory.
                        if len(after)!=len(before) or after[:20]!=before[:20]:
                            raise ValueError('语音资源长度或格式错误。')
                        out.seek(info['offset'])
                        out.write(after)
                        out.seek(POINTER)
                        out.write(after[20:24])
                elif name in info['edits'] and (events or not name.endswith('141.dbin2')):
                    path.write_bytes(apply_delta(item.read_bytes(),patch.read(info['edits'][name])))
                elif name not in extra:
                    path.write_bytes(item.read_bytes())
            for name,raw in extra.items():
                (title/name).write_bytes(raw)
            output.mkdir()
            (Path(tmp)/'luma').rename(output/'luma')
    return output


def _wizard():
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox
    except ImportError:
        print('当前 Python 未安装 Tk，请运行 python voice.py --help 查看命令行用法。', file=sys.stderr)
        return 1
    try:
        root = tk.Tk()
    except tk.TclError:
        print('无法打开图形窗口，请运行 python voice.py --help 查看命令行用法。', file=sys.stderr)
        return 1
    root.withdraw()
    messagebox.showinfo(
        '新爱相随＋ 语音增补',
        '请选择原始中文 Luma ZIP。2.1.2 分包版请把 img.bin、script.zip、TextResource.zip 放在同一目录，选择 img.bin。\n\n'
        '默认加入固定的普通话口令及相应的文字提示。\n'
        '可选加入“聊聊从前”。含字幕的数据包还能为独白增加字幕。\n\n'
        '语音识别只接受短句口令，不新增角色配音。')
    archive = filedialog.askopenfilename(
        title='选择中文补丁 ZIP，或 2.1.2 的 img.bin',
        filetypes=[('中文补丁', ('*.zip', 'img.bin'))])
    if not archive:
        return 0
    story = messagebox.askyesno(
        '分支对话（可选）',
        '要加入作者的分支对话“聊聊从前”吗？\n\n'
        '选“否”保留原有话题，只加入普通话口令及文字提示。')
    events = None
    try:
        with ZipFile(DATA) as patch:
            subtitles = any(item['events'] for item in json.loads(patch.read('versions')))
    except (OSError,BadZipFile,KeyError,ValueError):
        messagebox.showerror('找不到增补数据', '请使用配套的 voice.dat，维护者可按 README.md 用 rebuild.py 生成。')
        return 1
    if subtitles and messagebox.askyesno(
            '独白字幕（可选）',
            '要加入 491 条日常独白字幕吗？\n\n'
            '需要自己从日版游戏提取的 t141、k141、a141 三份 .sbin2 文件，\n'
            '也可以选择含 script/bin/script 的 RomFS 文件夹。\n'
            '选“否”不影响普通话口令和“聊聊从前”。'):
        events = filedialog.askdirectory(
            title='选择含有 t141、k141、a141 三份 .sbin2 的文件夹')
        if not events:
            return 0
    parts = ['普通话口令和帮助']
    if story:
        parts.append('聊聊从前')
    if events:
        parts.append('独白字幕')
    if not messagebox.askokcancel(
            '新爱相随＋ 语音增补',
            '将加入' + '、'.join(parts) + '\n\n'
            '将在输入文件旁新建独立目录，约需 1 GB 可用空间。\n'
            '原始文件会保留，不会改动。生成期间请稍候。'):
        return 0
    try:
        out = install(archive, events, story=story)
    except (OSError,ValueError,BadZipFile,KeyError) as exc:
        messagebox.showerror('未生成语音增补', str(exc))
        return 1
    messagebox.showinfo(
        '已生成',
        '生成位置\n' + str(out) + '\n\n有旧档请先备份，整目录替换补丁。')
    return 0



def main():
    if len(sys.argv)==1:
        return _wizard()
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path,help='原始中文 Luma 补丁 ZIP 或 2.1.2 的 img.bin')
    cli.add_argument('events',type=Path,nargs='?',help='选填，提供日版 RomFS 时加入 491 条独白字幕')
    cli.add_argument('--story',action='store_true',help='同时加入“聊聊从前”')
    cli.add_argument('--output',type=Path,help='新的输出目录')
    args=cli.parse_args()
    try:
        print(install(**vars(args)))
    except (OSError,ValueError,BadZipFile,KeyError) as exc:
        cli.error(str(exc))


if __name__=='__main__':
    sys.exit(main())
