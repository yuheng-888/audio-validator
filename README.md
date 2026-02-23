# Audio Validator - 桌面音频信息校验工具

跨平台桌面应用程序，用于批量校验音频文件的元信息。

## 功能

- 导入音频文件，自动读取元信息（文件名、采样率、位深度、格式、声道、时长）
- 导入 Excel/CSV 文档作为期望参数基准
- 自动对比音频实际参数与期望参数，不一致项标红显示
- 校验结果导出为 Excel 文件

## 使用教程

1. 点击“导入音频文件”或“导入音频文件夹”导入音频。
2. 点击“导入参数文档”，选择 Excel（.xlsx）或 CSV（.csv）。
3. 点击“开始校验”，等待完成后查看结果。
4. 如需保存，点击“导出结果”。

参数文档说明：
- 第一行是表头。
- 支持列名示例：
  - 文件名：文件名 / filename / file_name / 名称 / 音频名
  - 采样率：采样率 / sample_rate / samplerate / 采样频率
  - 位深度：位深度 / bit_depth / bitdepth / 位深 / bits
  - 音频格式：音频格式 / audio_format / format / 格式
  - 声道数：声道 / channels / 声道数 / channel
  - 时长：时长 / duration / 长度 / 时间

CSV 示例：
```csv
文件名,采样率,位深度,音频格式,声道数,时长
song01.wav,44100,16,WAV,2,180.5
song02.mp3,48000,,MP3,2,200
```

## 赞赏

如果对你有帮助，欢迎赞赏支持：

![赞赏码](assets/donate.png)

## 安装

```bash
pip install -r requirements.txt
```

## 运行

```bash
python -m src.main
```

## 测试

```bash
pytest --cov=src tests/
```
