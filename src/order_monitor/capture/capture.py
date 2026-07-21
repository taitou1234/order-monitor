"""Capture 模块 — 截图

职责:
    - 窗口截图
    - 滚动长截图拼接
    - Retina 显示适配

不负责:
    - OCR 识别、页面控制
"""

from __future__ import annotations

import subprocess
from io import BytesIO
from typing import TYPE_CHECKING, Callable

from order_monitor.core.event_bus import Event
from order_monitor.core.events import EventType
from order_monitor.utils.exceptions import CaptureError
from order_monitor.utils.logger import get_module_logger

if TYPE_CHECKING:
    from order_monitor.config.config import CaptureConfig
    from order_monitor.core.event_bus import EventBus
    from order_monitor.monitor.monitor import WindowInfo

logger = get_module_logger("capture")


class Capture:
    """截图器

    Usage:
        capture = Capture(event_bus, config)
        image_bytes = capture.capture_window(window)
        long_image = capture.capture_long_scroll(window, 5, scroll_fn)
    """

    def __init__(self, event_bus: EventBus, config: CaptureConfig) -> None:
        self._event_bus = event_bus
        self._config = config

    def capture_window(self, window: WindowInfo) -> bytes:
        """截取窗口

        Args:
            window: 窗口信息

        Returns:
            PNG 图片 bytes

        Raises:
            CaptureError: 截图失败
        """
        logger.info("Capturing window...")
        try:
            # macOS screencapture 命令
            script = f'''
            do shell script "screencapture -l$(osascript -e '
                tell application \\"System Events\\"
                    set appProcess to first process whose name is \\"微信\\"
                    set appWindow to first window of appProcess
                    return id of appWindow
                end tell
            ') -x /tmp/om_capture.png"
            '''
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True, text=True, timeout=10,
            )

            if result.returncode != 0:
                # 备用方案：使用 screencapture 区域截图
                return self._capture_region(window)

            with open("/tmp/om_capture.png", "rb") as f:
                image_bytes = f.read()

            self._event_bus.publish(Event(
                type=EventType.CAPTURE_DONE,
                data={"size": len(image_bytes)},
                source="capture",
            ))
            logger.info(f"Capture done: {len(image_bytes)} bytes")
            return image_bytes

        except Exception as e:
            raise CaptureError(f"Window capture failed: {e}")

    def _capture_region(self, window: WindowInfo) -> bytes:
        """区域截图备用方案"""
        x, y, w, h = window.x, window.y, window.width, window.height
        cmd = [
            "screencapture",
            "-x",
            "-R", f"{x},{y},{w},{h}",
            "/tmp/om_capture.png",
        ]
        try:
            subprocess.run(cmd, capture_output=True, timeout=10)
            with open("/tmp/om_capture.png", "rb") as f:
                return f.read()
        except Exception as e:
            raise CaptureError(f"Region capture failed: {e}")

    def capture_long_scroll(
        self,
        window: WindowInfo,
        scroll_times: int,
        scroll_callback: Callable[[], None],
    ) -> bytes:
        """滚动长截图

        Args:
            window: 窗口信息
            scroll_times: 滚动次数
            scroll_callback: 每次截图后调用的滚动函数

        Returns:
            拼接后的长图 PNG bytes
        """
        logger.info(f"Capturing long scroll ({scroll_times} segments)...")
        images: list[bytes] = []

        for i in range(scroll_times):
            # 截图
            img = self.capture_window(window)
            images.append(img)

            # 滚动
            if i < scroll_times - 1:
                scroll_callback()
                import time
                time.sleep(0.5)  # 等待滚动动画

        # 拼接
        result = self.stitch_images(images, overlap=self._config.scroll_overlap)

        self._event_bus.publish(Event(
            type=EventType.CAPTURE_LONG_DONE,
            data={"segments": scroll_times, "size": len(result)},
            source="capture",
        ))
        return result

    def stitch_images(self, images: list[bytes], overlap: int = 100) -> bytes:
        """拼接多张滚动截图

        Args:
            images: 图片 bytes 列表
            overlap: 重叠像素

        Returns:
            拼接后的 PNG bytes
        """
        try:
            from PIL import Image
        except ImportError:
            logger.warning("Pillow not installed, returning first image")
            return images[0] if images else b""

        pil_images = [Image.open(BytesIO(img)) for img in images]
        if not pil_images:
            return b""

        if len(pil_images) == 1:
            return images[0]

        # 计算总高度
        total_height = sum(img.height for img in pil_images) - overlap * (len(pil_images) - 1)
        result = Image.new("RGB", (pil_images[0].width, total_height))

        y_offset = 0
        for i, img in enumerate(pil_images):
            if i > 0:
                img = img.crop((0, overlap, img.width, img.height))
            result.paste(img, (0, y_offset))
            y_offset += img.height if i == 0 else img.height - overlap

        buffer = BytesIO()
        result.save(buffer, format="PNG")
        return buffer.getvalue()

    def handle_retina(self, image: bytes, scale_factor: float = 2.0) -> bytes:
        """处理 Retina 显示（缩小到标准 DPI）

        Args:
            image: 原始图片 bytes
            scale_factor: 缩放因子

        Returns:
            缩放后的 PNG bytes
        """
        try:
            from PIL import Image
            img = Image.open(BytesIO(image))
            new_size = (int(img.width / scale_factor), int(img.height / scale_factor))
            img = img.resize(new_size, Image.Resampling.LANCZOS)
            buffer = BytesIO()
            img.save(buffer, format="PNG")
            return buffer.getvalue()
        except ImportError:
            return image
