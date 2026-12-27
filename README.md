# Koto｜Windows 版 QQ 聊天翻译插件实验（中文 → 日语）

Koto 是我为练习日语做的一个非官方 QQ 插件原型。**朋友照常发中文，我在电脑 QQ 的聊天气泡里直接读日语。** 不用选中文字、复制到翻译软件，再切回 QQ。

比如朋友发来「明天几点出发？」，在我的屏幕上，这条消息会显示成「明日は何時に出発する？」。双击气泡可以核对中文原文。我用 QQ 回复「早上八点」，对方收到的还是「早上八点」。只有我这边的显示变了，群友不用装任何东西。

## 为什么选 Windows 无障碍接口？

我每天会读的私聊和群聊都在 QQ 主号上。换个小号可以测试翻译，却没有那些我本来就会打开、看完、再回复的对话。**只有能在主号上用，Koto 才能把每天聊天的时间变成日语练习。**

所以我首先考虑的是尽量降低主号被封的风险。我希望继续用官方 QQ 登录，不改客户端文件，也不往 QQ 进程里加载插件代码。Windows 无障碍接口（UI Automation，简称 UIA）让 Koto 能从外部读取聊天区的文字，符合这些条件。这个选择出于对主号的保护，项目没有测过封号概率，也无法保证零风险。

## 没改 QQ，译文是怎么出现在聊天框里的？

Koto 和官方 QQ 是两个同时运行的 Windows 程序。最终版这样工作。

1. **读消息。** 打开一个会话后，Koto 通过 UIA 读取 QQ 已经显示出来的消息，比较前后两次读取结果，找出新增的文字。
2. **在本机翻译。** 电脑上的中译日模型生成译文。QQ 中的原消息保持不变。
3. **重新画聊天区。** Koto 用一个跟随 QQ 移动的窗口盖住原来的消息列表，在同一位置画出日语气泡。左边的会话列表、下面的输入框和发送按钮仍由 QQ 处理。

## 为什么停更？

我的目标是，**除了文字变成日语，点哪里、怎么滚动、怎么转发，都和原版 QQ 一样。** 这条路线没能做到。

假如刚才问「明天几点出发？」的是群里的小林，我想回他一句「@小林 早上八点」。平时在 QQ 输入框里打一个 `@`，就会弹出群成员名单，点一下「小林」就行。用上 Koto 后，我却一度连名单都看不见。

QQ 其实已经弹出了名单。它从输入框往上展开，刚好被显示日语的 Koto 窗口挡住了。后来我们让 Koto 发现名单时自动让出那块位置。

**这件小事说明了整条路线的局限。** 只想换掉文字，却连 QQ 原本就有的选人、看图、转发都得逐个重新适配。Koto 1.18 留作个人阅读工具，项目已停止开发。

[从为什么选无障碍接口开始读完整复盘](POSTMORTEM.md) · [GitHub Gist 与修订记录](https://gist.github.com/xiaq61713-coder/6654c7f389548dbebc53bb2c536a4118) · [终版操作说明](outputs/日语阅读使用说明.txt)

## 从哪一版开始读

下表按探索顺序排列。不同分支的版本号各自独立。只想研究最后的做法，请从 [KotoStream.pyw](outputs/Koto/KotoStream.pyw) 开始。

| 阶段 | 程序入口 | 得到的结果和限制 |
| --- | --- | --- |
| 最初的监听与翻译 | [Koto.pyw](outputs/Koto/Koto.pyw) | 读取当前页面，比较前后快照，无法保证观察到每个到达事件 |
| 独立镜像 2.5 | [Koto2.pyw](outputs/Koto/Koto2.pyw) | 尝试同步左栏、未读、后台阅读和回复。缓存能快速展示旧列表，点开会话仍可能要翻页 |
| 原生模式 2.8 | [KotoNative.pyw](outputs/Koto/KotoNative.pyw) | 透明层逐条覆盖气泡，快速滚动时坐标滞后，长译文放不下 |
| 图形原型 | [prism.py](outputs/Koto/prism.py) | 捕获 QQ 窗口，使用 OpenCV 匹配字形并预译。部分露出的文字仍可能无法匹配 |
| 日语阅读 1.18 | [KotoStream.pyw](outputs/Koto/KotoStream.pyw) | 由 Koto 重排消息，QQ 负责会话列表、编辑和发送。历史、媒体和浮层需要跨窗口协调 |

### 终版的代码路径

- [qq_access.py](outputs/Koto/qq_access.py) 和 [stream_source.py](outputs/Koto/stream_source.py) 从 Windows UI Automation 读取聊天区，检查会话、消息标识和页间顺序。翻历史时可能暂时滚动下层 QQ。
- [stream_identity.py](outputs/Koto/stream_identity.py) 判断发言方向。[stream_text.py](outputs/Koto/stream_text.py) 处理提及和短句，[stream_translate.py](outputs/Koto/stream_translate.py) 管理本地模型队列。
- [stream_view.py](outputs/Koto/stream_view.py) 负责阅读、滚动和窗口跟随。图片预览经过 [stream_capture.py](outputs/Koto/stream_capture.py)，媒体和文件摘要见 [stream_cards.py](outputs/Koto/stream_cards.py)。
- [stream_popups.py](outputs/Koto/stream_popups.py) 识别表情、成员候选等面板并让出区域。[stream_merge.py](outputs/Koto/stream_merge.py) 在调用 QQ 合并转发前核对选择。

## 从源码运行

这是源码存档，未附带 QQ、第三方运行库、模型、私人头像、真实聊天数据、账号配置或编译好的安装包。使用机器为 Windows x64、CPython 3.13 和当时的桌面 QQ NT。其他 QQ 版本、缩放和显示器布局可能不兼容。

### 1. 安装依赖

在仓库根目录运行 PowerShell。依赖按原程序的相对路径安装，命令适用于干净的源码目录。

```powershell
py -3.13 -m pip install --target outputs/Koto/lib -r requirements.txt
py -3.13 -m pip install --target outputs/Koto/graphics --no-deps windows-capture==2.0.1 opencv-python-headless==5.1.0.95
```

图形模块复用第一步安装的 NumPy。图形原型使用无界面版 OpenCV，图片辅助程序直接读取 `graphics/windows_capture/windows_capture.pyd`。版本按当时的机器记录。启动脚本使用隔离模式，单独装到其他虚拟环境可能不会被读到。

### 2. 准备本地中译日模型

在空的 `outputs/Koto/model` 目录上操作。先查阅 [OPUS-MT 原模型](https://huggingface.co/Helsinki-NLP/opus-mt-tc-big-zh-ja) 和 [CTranslate2 转换版](https://huggingface.co/ooeoeo/opus-mt-tc-big-zh-ja-ct2-float16) 的说明和许可。仅在准备模型时需要联网。脚本按 [指定版本和文件校验值](work/model-files.json) 获取六个文件，再按原实验的方式在本机量化。

```powershell
py -3.13 work/download.py
if ($LASTEXITCODE -ne 0) { throw "Model download failed" }
py -3.13 work/small.py
if ($LASTEXITCODE -ne 0) { throw "Model conversion failed" }
Copy-Item -LiteralPath work/int8/model.bin -Destination outputs/Koto/model/model.bin -Force
```

最后一条命令仅将刚下载的浮点权重替换为上一步产生的 int8 权重。也可以直接将准备好的兼容模型放入该目录。保留 `config.json`、`shared_vocabulary.json`、`source.spm` 和 `target.spm`。

终版还可选用 [stream_hy.py](outputs/Koto/stream_hy.py) 的 HY-MT1.5-1.8B Q4_K_M 路径，依赖本机 llama.cpp、特定文件大小和 Vulkan 设备。运行器与模型对应 `%LOCALAPPDATA%\KotoQQMirror\hy-mt\runtime\llama-server.exe` 和其上一级目录中的 `HY-MT1.5-1.8B-Q4_K_M.gguf`。未安装时使用 OPUS。仓库不分发上述资源。

### 3. 使用与测试

先打开 QQ 并停在聊天页，再启动一个模式。推荐终版。

```powershell
py -3.13 -B -I outputs/Koto/KotoStream.pyw
```

也可双击 `outputs/启动日语阅读.cmd`。顶部返回箭头可切回 QQ，托盘 K 可恢复或退出。最小化、退到托盘或无法确定当前会话时，停止读取新内容。其他入口详见 [独立镜像](outputs/独立镜像说明.txt)、[原生模式](outputs/使用说明.txt)、[图形原型](outputs/图形原型说明.txt)。

在可交互的 Windows 桌面运行 `py -3.13 run_tests.py` 可执行终版的 25 组回归脚本。建议先退出 QQ 和 Koto，避免已有窗口影响测试。脚本使用临时用户数据目录，部分测试短暂显示窗口，在 `work/` 生成模拟界面图片。另有三份原型与窗口实验脚本，单独保留，不计入终版测试。测试通过不能证明其他 QQ 版本兼容或能接收每一条消息。

## 操作与隐私边界

- 阅读版依赖 QQ 已加载的界面，无法提供完整的消息备份。昵称、发言方向和译文可能出错，操作前核对原文。图片预览和多选核对会临时捕获 QQ 窗口图像。
- 终版输入和发送交给官方 QQ。**旧独立镜像有实际切换会话、移动 QQ 窗口和发送原文的能力**。定位原消息、播放语音和切换聊天可能改变阅读位置或已读状态。
- 设置和缓存可能保存在 `%LOCALAPPDATA%\KotoQQMirror` 和程序目录。加密缓存可能包含原文、译文和会话信息。不要将这些文件、真实截图或运行日志提交到公开仓库。
- 本项目与腾讯无隶属关系。保留官方客户端不代表已获官方支持或对账号风险有保证。这里公开的是源码和失败经验，未授予额外的软件许可，第三方资源适用各自的许可。
