"""
音频导入器模块

负责读取音频文件并提取元信息（文件名、采样率、位深度、音频格式、声道数、时长）。
使用 mutagen 库解析音频文件，支持 WAV、MP3、FLAC、AAC、OGG 五种格式。
"""

from __future__ import annotations

import os
from pathlib import Path

from mutagen import MutagenError
from mutagen.flac import FLAC
from mutagen.mp3 import MP3
from mutagen.mp4 import MP4
from mutagen.oggvorbis import OggVorbis
from mutagen.wave import WAVE

from src.models import AudioMetadata


class AudioImporter:
    """音频文件导入器，读取音频文件并提取元信息"""

    # 支持的音频格式扩展名（小写，含点号）
    SUPPORTED_FORMATS: set[str] = {".wav", ".mp3", ".flac", ".aac", ".ogg"}

    def import_files(self, file_paths: list[str]) -> list[AudioMetadata]:
        """
        导入指定的音频文件列表，逐个读取元信息。

        对每个文件路径调用 _read_metadata 读取元信息，
        无论成功或失败都会返回对应的 AudioMetadata 对象。
        """
        results: list[AudioMetadata] = []
        for path in file_paths:
            metadata = self._read_metadata(path)
            results.append(metadata)
        return results

    def import_files_with_progress(
        self,
        file_paths: list[str],
        progress_cb=None,
        should_cancel=None,
    ) -> list[AudioMetadata]:
        """
        导入指定音频文件并报告进度，支持取消。

        progress_cb: 回调 (current, total, message)
        should_cancel: 返回 True 表示取消
        """
        results: list[AudioMetadata] = []
        total = len(file_paths)
        for idx, path in enumerate(file_paths, start=1):
            if should_cancel and should_cancel():
                raise InterruptedError("用户取消")
            metadata = self._read_metadata(path)
            results.append(metadata)
            if progress_cb is not None:
                progress_cb(idx, total, os.path.basename(path))
        return results

    def import_directory(self, dir_path: str) -> list[AudioMetadata]:
        """
        递归扫描目录下所有支持格式的音频文件，返回元信息列表。

        使用 os.walk 递归遍历目录树，过滤出支持格式的文件，
        然后逐个读取元信息。
        """
        results: list[AudioMetadata] = []
        # 使用 os.walk 递归遍历目录及其所有子目录
        for root, _dirs, files in os.walk(dir_path):
            for file_name in files:
                # 获取文件扩展名并转小写，判断是否为支持的格式
                ext = Path(file_name).suffix.lower()
                if ext in self.SUPPORTED_FORMATS:
                    file_path = os.path.join(root, file_name)
                    metadata = self._read_metadata(file_path)
                    results.append(metadata)
        return results

    def _read_metadata(self, file_path: str) -> AudioMetadata:
        """
        读取单个音频文件的元信息。

        根据文件扩展名选择对应的 mutagen 解析器，提取采样率、位深度、
        声道数、时长等信息。失败时返回带 error 字段的 AudioMetadata。
        """
        # 提取文件名和扩展名
        file_name = os.path.basename(file_path)
        ext = Path(file_path).suffix.lower()

        # 检查文件是否存在
        if not os.path.exists(file_path):
            return AudioMetadata(
                file_name=file_name,
                file_path=file_path,
                sample_rate=None,
                bit_depth=None,
                audio_format=None,
                channels=None,
                duration=None,
                error=f"文件不存在: {file_path}",
            )

        # 检查是否有读取权限
        if not os.access(file_path, os.R_OK):
            return AudioMetadata(
                file_name=file_name,
                file_path=file_path,
                sample_rate=None,
                bit_depth=None,
                audio_format=None,
                channels=None,
                duration=None,
                error=f"权限不足: {file_path}",
            )

        # 检查文件格式是否支持
        if ext not in self.SUPPORTED_FORMATS:
            return AudioMetadata(
                file_name=file_name,
                file_path=file_path,
                sample_rate=None,
                bit_depth=None,
                audio_format=None,
                channels=None,
                duration=None,
                error=f"不支持的格式: {ext}",
            )

        try:
            # 根据扩展名分发到对应的解析方法
            if ext == ".wav":
                return self._read_wav(file_path, file_name)
            elif ext == ".mp3":
                return self._read_mp3(file_path, file_name)
            elif ext == ".flac":
                return self._read_flac(file_path, file_name)
            elif ext == ".aac":
                return self._read_aac(file_path, file_name)
            elif ext == ".ogg":
                return self._read_ogg(file_path, file_name)
            else:
                # 理论上不会走到这里，因为前面已经检查了格式
                return AudioMetadata(
                    file_name=file_name,
                    file_path=file_path,
                    sample_rate=None,
                    bit_depth=None,
                    audio_format=None,
                    channels=None,
                    duration=None,
                    error=f"不支持的格式: {ext}",
                )
        except MutagenError as e:
            # mutagen 解析异常，通常是文件损坏
            return AudioMetadata(
                file_name=file_name,
                file_path=file_path,
                sample_rate=None,
                bit_depth=None,
                audio_format=None,
                channels=None,
                duration=None,
                error=f"文件解析失败: {e}",
            )
        except Exception as e:
            # 兜底捕获所有其他异常，防止程序崩溃
            return AudioMetadata(
                file_name=file_name,
                file_path=file_path,
                sample_rate=None,
                bit_depth=None,
                audio_format=None,
                channels=None,
                duration=None,
                error=f"读取失败: {e}",
            )

    def _read_wav(self, file_path: str, file_name: str) -> AudioMetadata:
        """读取 WAV 文件元信息，WAV 支持 bits_per_sample（位深度）"""
        audio = WAVE(file_path)
        return AudioMetadata(
            file_name=file_name,
            file_path=file_path,
            sample_rate=audio.info.sample_rate,
            # WAV 文件有 bits_per_sample 属性表示位深度
            bit_depth=audio.info.bits_per_sample,
            audio_format="WAV",
            channels=audio.info.channels,
            duration=audio.info.length,
        )

    def _read_mp3(self, file_path: str, file_name: str) -> AudioMetadata:
        """读取 MP3 文件元信息，MP3 没有传统位深度概念，设为 None"""
        audio = MP3(file_path)
        return AudioMetadata(
            file_name=file_name,
            file_path=file_path,
            sample_rate=audio.info.sample_rate,
            # MP3 是有损压缩格式，没有传统的位深度概念
            bit_depth=None,
            audio_format="MP3",
            channels=audio.info.channels,
            duration=audio.info.length,
        )

    def _read_flac(self, file_path: str, file_name: str) -> AudioMetadata:
        """读取 FLAC 文件元信息，FLAC 支持 bits_per_sample（位深度）"""
        audio = FLAC(file_path)
        return AudioMetadata(
            file_name=file_name,
            file_path=file_path,
            sample_rate=audio.info.sample_rate,
            # FLAC 是无损格式，有 bits_per_sample 属性
            bit_depth=audio.info.bits_per_sample,
            audio_format="FLAC",
            channels=audio.info.channels,
            duration=audio.info.length,
        )

    def _read_aac(self, file_path: str, file_name: str) -> AudioMetadata:
        """
        读取 AAC 文件元信息。

        AAC 文件通常封装在 MP4/M4A 容器中，使用 mutagen.mp4.MP4 解析。
        纯 AAC（ADTS）流也尝试用 MP4 解析，失败时记录错误。
        AAC 是有损压缩格式，没有传统位深度。
        """
        audio = MP4(file_path)
        return AudioMetadata(
            file_name=file_name,
            file_path=file_path,
            sample_rate=audio.info.sample_rate,
            # AAC 是有损压缩格式，没有传统的位深度概念
            bit_depth=None,
            audio_format="AAC",
            channels=audio.info.channels,
            duration=audio.info.length,
        )

    def _read_ogg(self, file_path: str, file_name: str) -> AudioMetadata:
        """读取 OGG Vorbis 文件元信息，OGG 是有损格式，没有传统位深度"""
        audio = OggVorbis(file_path)
        return AudioMetadata(
            file_name=file_name,
            file_path=file_path,
            sample_rate=audio.info.sample_rate,
            # OGG Vorbis 是有损压缩格式，没有传统的位深度概念
            bit_depth=None,
            audio_format="OGG",
            channels=audio.info.channels,
            duration=audio.info.length,
        )
