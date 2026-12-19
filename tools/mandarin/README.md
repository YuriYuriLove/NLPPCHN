# 《新爱相随＋》普通话语音增补 03

该模块让玩家在日版 3DS《新爱相随＋》上用普通话短句回答。角色保留原来的日语配音。主线译文、标题画面与制作名单沿用所选中文补丁。

由 UILA 提供，使用 AI 辅助开发与校对。感谢洗衣机翻汉化组、2.1.1 全体参与者和各版本维护者。维护者可按需试用、修改或合入本增补的新增内容。请保留底包署名和增补来源。

## 选择适配的版本

| 原始中文底包 | 传给构建工具的参数 | 生成时怎样保留原有修改 |
| --- | --- | --- |
| 2.1.1 | `--211 "NLPP_CHN_2_1_1.zip"` | 在原有 code.bin 上替换所需口令 |
| [2.1.2 分包版](https://github.com/wq1247/NLPP_CHS) | `--212 "img.bin"` | 使用这个版本的分类、气泡、文本和脚本，新增 code.ips |
| [2.2.2 正式版 r4](https://github.com/YuriYuriLove/NLPPCHN/releases/tag/v2.2.2) | `--r4 "NLPP_CHN_2.2.2_r4_LayeredFS.zip"` | 新增 code.ips |
| [2.2.2e 实验版 r9](https://github.com/YuriYuriLove/NLPPCHN/releases/tag/v2.2.2e) | `--r9 "NLPP_CHN_2.2.2e_r9_Experimental_LayeredFS.zip"` | 保留原有的礼物提示修正并追加语音口令 |

2.1.2 使用该仓库根目录的 `TextResource.zip` 和 `script.zip`，以及 [V2.1.2 发布页](https://github.com/wq1247/NLPP_CHS/releases/tag/V2.1.2)的 `img.bin`。请保留两个 ZIP 的原始文件名和内容，把三份文件放在同一文件夹中。其他三个版本直接使用原始 Luma ZIP。

## 维护者构建

使用 Python 3.10 或更高版本，构建端另需 Python 的 `zopfli` 包。它用于让修改后的聊天资源在原有空间内放得下。请在本目录运行命令。

仅使用中文补丁即可生成普通话口令和可选的“聊聊从前”。例如，只构建 2.1.2 版时可以执行

```shell
python -m pip install zopfli
python rebuild.py --212 "img.bin" --output voice.dat
```

只构建 r4、r9 两版时可以执行

```shell
python rebuild.py --r4 "NLPP_CHN_2.2.2_r4_LayeredFS.zip" --r9 "NLPP_CHN_2.2.2e_r9_Experimental_LayeredFS.zip" --output voice.dat
```

如果需要 491 条独白字幕，构建时另加 `--scripts`，指向自备日版 RomFS 或含有三份 141.sbin2 的脚本文件夹。四个版本也可以合在一个文件中。

```shell
python rebuild.py --scripts "JP-RomFS" --211 "NLPP_CHN_2_1_1.zip" --212 "img.bin" --r4 "NLPP_CHN_2.2.2_r4_LayeredFS.zip" --r9 "NLPP_CHN_2.2.2e_r9_Experimental_LayeredFS.zip" --output voice.dat
```

每次构建会重写指定的 voice.dat。发给玩家只需将生成的 `voice.dat` 与 `voice.py`、[使用说明](使用说明.txt)放在一起。不要把原始游戏文件、中文底包、生成的 luma、存档或录音放进贡献补丁。

## 玩家使用

有了配套的 voice.dat 后，玩家端只需 Python 3.10+ 标准库。双击 `voice.py` 即可。安装器会新建输出目录，保留原文件，并拒绝覆盖已有输出。

| 选择 | 游戏内效果 | 玩家另需准备 |
| --- | --- | --- |
| 默认 | 普通话短句和对应帮助、气泡、拍照与道歉提示 | 无 |
| 选中“聊聊从前” | 加入连续问答，可从“随便聊聊”返回日常话题 | 无 |
| 选中独白字幕 | 为日常独白显示中文字幕 | 构建时启用字幕，安装时自备日版脚本 |
| 两项同时选中 | 同时启用上述两项功能 | 同上 |

识别沿用原作日语引擎，普通话采用近似读音。只接受已注册的短句，实际效果受口音和麦克风影响。触控仍可使用。模拟器中已试装四个版本的四种组合，实机麦克风和长期存档仍需验证。

## 修改入口

- `commands.json` 中的规则依次对应爱花、凛子和宁宁。direct 修改已有读音或气泡，extras 增加读音别名。NULL 隐藏别名应保留。
- `branches.py` 使用原声场景和空闲的对话位置。问答可以单独选择。
- `help.json`、`mic.json` 和 `rebuild.py` 处理界面帮助、拍照和道歉口令。只替换原道歉提示引号内的短句。
- `additional.json` 收录按原声听写整理的 154 条补充字幕。另 337 条在目标版本原有的 080 和 141 脚本里匹配。
- `trb_codec.py`、`chat_codec.py`、`script_codec.py` 和 `make_delta.py` 处理资源及差分。源码不含游戏程序或录音。

其他版本需核对 4073 号语音表的词序、原生场景键和空位，检查两套字库、程序口令位置、已有 IPS 修改和 141 文件的事件数。若新底包也带有 NLP_01、NLP_02，请单独验证这些库里的语音提示。改 ZIP 文件名不会改变兼容性。
