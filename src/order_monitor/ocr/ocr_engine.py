"""OCR 模块 — 文字识别

职责:
    - 识别图片中的文字
    - 输出纯文本
    - 双引擎支持（Apple Vision + PaddleOCR）

不负责:
    - 文本解析、订单提取
"""

from __future__ import annotations

import platform
import subprocess
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from order_monitor.core.event_bus import Event
from order_monitor.core.events import EventType
from order_monitor.utils.exceptions import OCRError
from order_monitor.utils.logger import get_module_logger

if TYPE_CHECKING:
    from order_monitor.config.config import OCRConfig
    from order_monitor.core.event_bus import EventBus

logger = get_module_logger("ocr")


class OCREngine(ABC):
    """OCR 引擎抽象基类"""

    @abstractmethod
    def recognize(self, image: bytes) -> str:
        """识别图片文字

        Args:
            image: PNG 图片 bytes

        Returns:
            识别出的纯文本
        """
        ...

    @abstractmethod
    def is_available(self) -> bool:
        """检查引擎是否可用"""
        ...

    @property
    @abstractmethod
    def name(self) -> str:
        """引擎名称"""
        ...


class AppleVisionOCR(OCREngine):
    """Apple Vision OCR（macOS 原生）"""

    @property
    def name(self) -> str:
        return "apple_vision"

    def is_available(self) -> bool:
        """检查是否为 macOS 12+"""
        if platform.system() != "Darwin":
            return False
        try:
            version = platform.mac_ver()[0]
            major = int(version.split(".")[0])
            return major >= 12
        except Exception:
            return False

    def recognize(self, image: bytes) -> str:
        """使用 Apple Vision 框架识别

        通过 Swift 脚本调用 VNRecognizeTextRequest。
        """
        import tempfile
        from pathlib import Path

        # 保存图片到临时文件
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            f.write(image)
            temp_path = f.name

        try:
            # 使用 Swift 脚本调用 VisionKit
            swift_code = f'''
import Cocoa
import Vision

let imageURL = URL(fileURLWithPath: "{temp_path}")
guard let image = NSImage(contentsOf: imageURL),
      let cgImage = image.cgImage(forProposedRect: nil, context: nil, hints: nil) else {{
    print("ERROR: Cannot load image")
    exit(1)
}}

let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.recognitionLanguages = ["zh-Hans", "en"]
request.usesLanguageCorrection = true

let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
try handler.perform([request])

guard let observations = request.results else {{
    print("")
    exit(0)
}}

let text = observations
    .compactMap {{ $0.topCandidates(1).first?.string }}
    .joined(separator: "\\n")
print(text)
'''
            result = subprocess.run(
                ["swift", "-"],
                input=swift_code,
                capture_output=True,
                text=True,
                timeout=30,
            )

            if result.returncode == 0:
                text = result.stdout.strip()
                logger.info(f"Apple Vision OCR: {len(text)} chars recognized")
                return text
            else:
                raise OCRError(f"Apple Vision failed: {result.stderr}")

        except subprocess.TimeoutExpired:
            raise OCRError("Apple Vision OCR timeout")
        except Exception as e:
            if isinstance(e, OCRError):
                raise
            raise OCRError(f"Apple Vision error: {e}")
        finally:
            Path(temp_path).unlink(missing_ok=True)


class PaddleOCREngine(OCREngine):
    """PaddleOCR 备用引擎"""

    @property
    def name(self) -> str:
        return "paddleocr"

    def is_available(self) -> bool:
        """检查 PaddleOCR 是否安装"""
        try:
            import paddleocr  # noqa: F401
            return True
        except ImportError:
            return False

    def recognize(self, image: bytes) -> str:
        """使用 PaddleOCR 识别"""
        try:
            from paddleocr import PaddleOCR

            import tempfile
            from pathlib import Path

            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
                f.write(image)
                temp_path = f.name

            try:
                ocr = PaddleOCR(use_angle_cls=True, lang="ch", show_log=False)
                result = ocr.ocr(temp_path, cls=True)

                lines = []
                if result and result[0]:
                    for line in result[0]:
                        if line and len(line) >= 2:
                            text = line[1][0]
                            lines.append(text)

                text = "\n".join(lines)
                logger.info(f"PaddleOCR: {len(text)} chars recognized")
                return text
            finally:
                Path(temp_path).unlink(missing_ok=True)

        except Exception as e:
            raise OCRError(f"PaddleOCR error: {e}")


class OCRManager:
    """OCR 管理器

    自动选择可用引擎，失败时自动降级。

    Usage:
        manager = OCRManager(event_bus, config)
        text = manager.recognize(image_bytes)
    """

    def __init__(self, event_bus: EventBus, config: OCRConfig) -> None:
        self._event_bus = event_bus
        self._engines: dict[str, OCREngine] = {
            "apple_vision": AppleVisionOCR(),
            "paddleocr": PaddleOCREngine(),
        }
        self._primary = config.engine

    def recognize(self, image: bytes) -> str:
        """识别图片文字

        尝试主引擎，失败时自动降级到备用引擎。

        Args:
            image: PNG 图片 bytes

        Returns:
            识别出的纯文本

        Raises:
            OCRError: 所有引擎都失败
        """
        # 尝试主引擎
        engine = self._engines[self._primary]
        if engine.is_available():
            try:
                text = engine.recognize(image)
                self._event_bus.publish(Event(
                    type=EventType.OCR_DONE,
                    data={"engine": engine.name, "length": len(text)},
                    source="ocr",
                ))
                return text
            except OCRError as e:
                logger.warning(f"Primary OCR ({engine.name}) failed: {e}")

        # 降级到备用引擎
        for name, engine in self._engines.items():
            if name != self._primary and engine.is_available():
                try:
                    logger.info(f"Falling back to {engine.name}")
                    text = engine.recognize(image)
                    self._event_bus.publish(Event(
                        type=EventType.OCR_DONE,
                        data={"engine": engine.name, "length": len(text)},
                        source="ocr",
                    ))
                    return text
                except OCRError as e:
                    logger.warning(f"Fallback OCR ({engine.name}) failed: {e}")

        raise OCRError("All OCR engines failed")
