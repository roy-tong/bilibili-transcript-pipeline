# Bilibili Transcript Pipeline

把公开 B 站视频整理成带时间戳、可检索、便于继续研究的文本。项目提供一个命令行工具和一个 Codex Skill，覆盖音频提取、格式转换、Whisper 转写或英译，以及 Markdown、SRT、JSON 输出。

这套流程从真实行业研究任务中抽象而来，但仓库不包含任何原始音频、视频、逐字稿、登录信息或个人研究数据。

## 适合做什么

- 把一个或一批公开视频转成带时间戳的 Markdown 逐字稿
- 同时生成 SRT 字幕和保留完整分段信息的 JSON
- 用 Whisper 的 `translate` 模式把非英文语音直接转成英文文本
- 中断后复用已经完成的下载、音频转换或 ASR 结果
- 在 Codex 中用自然语言触发同一条本地流水线

## 流程

```text
Bilibili URL / BV 号
        ↓
公开元数据与音频流
        ↓
16 kHz 单声道 WAV
        ↓
MLX Whisper（转写 / 英译）
        ↓
Markdown + SRT + JSON + manifest
```

临时音频默认在成功后删除；使用 `--keep-audio` 才会保留。写入磁盘的元数据会移除带签名、会过期的音频地址。

## 安装

当前版本针对 Apple Silicon Mac 和 MLX Whisper 做了验证，需要 Python 3.9+，并需要 `ffmpeg` 或 macOS 自带的 `afconvert`。

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install "bilibili-transcript-pipeline[mlx] @ git+https://github.com/roy-tong/bilibili-transcript-pipeline.git"
bili-transcript doctor
```

如果希望使用 `ffmpeg`：

```bash
brew install ffmpeg
```

## 使用

转写一个视频：

```bash
bili-transcript transcribe https://www.bilibili.com/video/BVxxxxxxxxxx
```

一次处理多个视频：

```bash
bili-transcript transcribe BVxxxxxxxxxx BVyyyyyyyyyy --out-dir research-transcripts
```

从文本文件读取视频列表（每行一个链接或 BV 号，`#` 开头的行会被忽略）：

```bash
bili-transcript batch examples/urls.txt
```

把中文语音直接译为英文：

```bash
bili-transcript transcribe BVxxxxxxxxxx --task translate --language zh
```

提高人名、公司名或产品名的识别率：

```bash
bili-transcript transcribe BVxxxxxxxxxx \
  --initial-prompt "Physical Intelligence, π0, VLA, 具身智能"
```

常用选项：

| 选项 | 作用 |
| --- | --- |
| `--out-dir DIR` | 指定输出目录，默认 `bili-transcripts` |
| `--language zh` | 指定源语言；传入 `auto` 自动识别 |
| `--task transcribe` | 原语言转写；`translate` 直接英译 |
| `--word-timestamps` | 启用词级时间戳和静音幻觉抑制 |
| `--keep-audio` | 成功后保留下载音频与 WAV 中间文件 |
| `--force` | 忽略可复用结果，重新执行流水线 |

## 输出

每个视频单独放在一个目录中：

```text
bili-transcripts/
├── manifest.json
└── BVxxxxxxxxxx_video-title/
    ├── metadata.json
    ├── transcript.asr.json
    ├── transcript.md
    ├── transcript.srt
    └── summary.transcribe.json
```

英译任务会生成 `translation.en.*` 文件。ASR JSON 记录模型、语言、任务和运行时间；参数不变时，后续运行会直接复用它。

## 安装 Codex Skill

仓库中的 Skill 是 CLI 的自然语言入口：

```bash
git clone https://github.com/roy-tong/bilibili-transcript-pipeline.git
cp -R bilibili-transcript-pipeline/skill/bilibili-transcript ~/.codex/skills/
```

之后可以说：

```text
用 bilibili-transcript 把这三个 B 站视频转成带时间戳的 Markdown 和 SRT，
专有名词包括 VLA、π0 和 Physical Intelligence。
```

## 边界

- 只处理无需绕过登录、付费墙、验证码或其他访问控制的公开内容。
- 请确认你有权下载、转写、翻译和使用目标内容，并遵守平台规则与适用法律。
- 输出是机器生成的研究材料，不等于经过人工校对的正式字幕。专有名词、数字和多人对话尤其需要复核。
- Whisper 的 `translate` 模式生成英文，不是人工翻译，也不会保留每一句的原文对照。

## License

[MIT](LICENSE) © 2026 Roy.Tong
