"""OCR 后处理模块

职责:
    - 清洗 OCR 原始文本
    - 修正代练通平台特有的 OCR 错误
    - 标准化格式

不负责:
    - 订单解析
"""

from __future__ import annotations

import re


class OCRCleaner:
    """OCR 文本清洗器

    针对代练通平台的 OCR 结果进行清洗和标准化。

    Usage:
        cleaner = OCRCleaner()
        cleaned = cleaner.clean(raw_ocr_text)
    """

    # 常见中文 OCR 错字映射
    CHAR_FIX: dict[str, str] = {
        "曰": "日",
        "己": "已",
        "末": "未",
        "太": "大",
        "千": "干",
        "人": "人",
        "元": "元",
        "角": "角",
        "分": "分",
        "㎎": "mg",
        "㎏": "kg",
    }

    # 代练通特有术语修正
    TERM_FIX: dict[str, str] = {
        "星砖": "星钻",
        "星钻1": "星钻1",
        "王牌局": "王牌",
        "黄全": "黄金",
        "铂全": "铂金",
        "钻右": "钻石",
        "段位分": "分",
        "己有": "已有",
    }

    # 金额符号标准化
    AMOUNT_SYMBOLS: dict[str, str] = {
        "￥": "¥",
        "Y ": "¥",
        "¥ ": "¥",
    }

    # 数字 OCR 修正
    NUMBER_FIX: dict[str, str] = {
        "O": "0",
        "o": "0",
        "l": "1",
        "I": "1",
        "S": "5",
        "B": "8",
    }

    def clean(self, text: str) -> str:
        """完整清洗流程

        Args:
            text: OCR 原始文本

        Returns:
            清洗后的文本
        """
        if not text:
            return ""

        # 1. 基础清理
        text = self._basic_clean(text)

        # 2. 字符修正
        text = self._fix_chars(text)

        # 3. 术语修正
        text = self._fix_terms(text)

        # 4. 金额标准化
        text = self._normalize_amounts(text)

        # 5. 数字修正（只在金额/保证金/时限上下文中）
        text = self._fix_numbers_in_context(text)

        # 6. 空白标准化
        text = self._normalize_whitespace(text)

        return text

    def _basic_clean(self, text: str) -> str:
        """基础清理：去除不可见字符、控制字符"""
        # 去除零宽字符
        text = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", text)
        # 去除控制字符（保留换行和空格）
        text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
        return text

    def _fix_chars(self, text: str) -> str:
        """修正常见 OCR 错字"""
        for wrong, correct in self.CHAR_FIX.items():
            text = text.replace(wrong, correct)
        return text

    def _fix_terms(self, text: str) -> str:
        """修正代练通术语"""
        for wrong, correct in self.TERM_FIX.items():
            text = text.replace(wrong, correct)
        return text

    def _normalize_amounts(self, text: str) -> str:
        """标准化金额符号"""
        for wrong, correct in self.AMOUNT_SYMBOLS.items():
            text = text.replace(wrong, correct)
        return text

    def _fix_numbers_in_context(self, text: str) -> str:
        """在金额/保证金/时限上下文中修正数字 OCR 错误"""
        # 金额：¥后面的字符
        def fix_amount(m: re.Match) -> str:
            prefix = m.group(1)
            num = m.group(2)
            for wrong, correct in self.NUMBER_FIX.items():
                num = num.replace(wrong, correct)
            return f"{prefix}{num}"

        text = re.sub(r"(¥)\s*([A-Za-z0-9OoSsIlBb.,]+)", fix_amount, text)

        # 保证金/时限：数字后面的单位
        def fix_number(m: re.Match) -> str:
            num = m.group(1)
            for wrong, correct in self.NUMBER_FIX.items():
                num = num.replace(wrong, correct)
            return num

        text = re.sub(r"(\d+)(?=\s*(?:小时|天|元|分))", fix_number, text)
        return text

    def _normalize_whitespace(self, text: str) -> str:
        """标准化空白字符"""
        # 将多种空白统一为单个空格或换行
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        # 多个空格合并为一个
        text = re.sub(r" {2,}", " ", text)
        # 多个换行合并为两个
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()
