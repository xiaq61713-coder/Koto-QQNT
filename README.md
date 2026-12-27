# Koto｜Windows 版 QQ 中译日聊天插件实验

Koto 是一个非官方 QQ 聊天翻译插件原型，目标是在日常使用的 QQ 主号上自动将中文消息显示为日语，供用户练习日语阅读。译文仅在本机显示，QQ 中的原消息和用户发送的内容保持不变。

## 1.18 的实际使用问题与停更原因

**Koto 能把消息翻译成日语，但无法让用户像使用原版 QQ 一样连续地阅读和操作。** QQ 负责原始消息和原生控件，Koto 用独立窗口覆盖消息区。两者分别排版、滚动和刷新，用户看到的内容、点击的对象和 QQ 当前的状态可能不一致。

| 操作 | 实际表现 |
| --- | --- |
| 打开表情面板、截图菜单或输入 `@` | Koto 需要先识别面板，再让出一块区域。打开和收起时有明显延迟，露出的 QQ 界面与日语气泡排版衔接不自然。未识别的面板仍可能被挡住。 |
| 阅读 QQ 表情、动画表情和特殊符号 | 部分内容不能按原样显示。识别出“表情”这个类型，也不代表能还原图案、动画和它在文字中的位置。 |
| 右键、引用、多选和合并转发 | 菜单出现后仍可能卡顿。Koto 需要在 QQ 中重新找到原消息、调用原生控件并核对结果。多选要逐条确认，定位失败会中止。 |
| 查看图片、播放语音或打开文件 | 未缓存的图片滚入视野后仍需等待，可能只显示局部预览或需要重试。语音需定位后由 QQ 播放，部分视频和文件仍需回到原界面。 |
| 快速拖动或缩放 QQ | 日语窗口不能始终贴合 QQ。移动中可能短暂露出原聊天区，缩放时分栏边缘错位，松手后才重新对齐。 |
| 切换聊天或恢复窗口 | 有时日语层会暂时消失、停在加载状态或不响应，过一段时间才恢复。部分情况与会话核对或窗口位置失效有关，仍有触发条件未查明。 |
| 加载历史、接收新消息 | 两份列表的滚动位置可能不同。翻历史或定位旧图时，新消息可能延后出现。最小化或退到托盘后暂停读取。 |
| 判断发言人、阅读译文 | 自己的消息可能被排到左侧。群名片、同名成员、连续提及和口语缩写仍可能造成归属或翻译错误。 |

**局部避让只能缓解遮挡。** 它不能让两个窗口同步绘制，也不能消除调用 QQ 原生控件的等待，或补全 QQ 没有提供的消息内容。1.18 保留为个人阅读工具，项目停止开发。

[详细问题分析及实验数据](POSTMORTEM.md)

## 下载 Koto 1.18

从 [GitHub Releases](https://github.com/xiaq61713-coder/Koto-QQNT/releases/latest) 下载 `Koto-1.18-Windows-x64.zip`，完整解压到可写目录，双击 `Koto.cmd`。内置 Python 运行环境。首次启动需从 PyPI 和 Hugging Face 下载并校验约 535 MB 的依赖和 OPUS 模型，建议预留 2 GB 磁盘空间。准备完成后可在本机离线翻译。QQ 仍需正常登录联网。

发布包只提供终版阅读器入口。GitHub 自动生成的 Source code 压缩包是源码存档。构建脚本和首次启动流程见 [packaging](packaging)，从 Git 仓库根目录执行 `py -3.13 packaging/build.py` 可生成 ZIP 和 SHA-256 校验文件。

## 实现方式

为尽量降低主号被封的风险，项目保留官方 QQ 客户端和正常登录方式，不修改客户端文件，也不向 QQ 进程加载插件代码。项目未测量实际封号概率，无法保证账号零风险。

Koto 通过 Windows 无障碍接口（UI Automation，简称 UIA）读取当前会话已加载的文字，在本机完成翻译。**最终版使用一个独立窗口覆盖 QQ 的消息列表，在该窗口内重新绘制头像、气泡和日语译文。** 会话列表、输入框和发送按钮仍由 QQ 处理。

[完整技术复盘](POSTMORTEM.md) · [GitHub Gist 与修订记录](https://gist.github.com/xiaq61713-coder/6654c7f389548dbebc53bb2c536a4118) · [终版操作说明](outputs/日语阅读使用说明.txt)

## 各阶段源码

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
