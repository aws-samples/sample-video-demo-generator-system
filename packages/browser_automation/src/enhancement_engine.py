"""Cursor highlight, click animation, smooth scrolling enhancements."""

from aws_lambda_powertools import Logger

logger = Logger()


class EnhancementEngine:
    """Applies visual enhancements to browser recordings."""

    def __init__(self, config: dict | None = None) -> None:
        self._config = config or {}
        self.cursor_highlight = self._config.get("cursorHighlight", True)
        self.click_animation = self._config.get("clickAnimation", True)
        self.smooth_scrolling = self._config.get("smoothScrolling", True)

    def get_cursor_highlight_css(self) -> str:
        """Return CSS for cursor highlight overlay."""
        if not self.cursor_highlight:
            return ""
        return """
        .demo-cursor-highlight {
            position: fixed;
            width: 40px;
            height: 40px;
            border-radius: 50%;
            background: rgba(255, 255, 0, 0.3);
            border: 2px solid rgba(255, 255, 0, 0.6);
            pointer-events: none;
            z-index: 99999;
            transform: translate(-50%, -50%);
        }
        """

    def get_click_animation_css(self) -> str:
        """Return CSS for click ripple animation."""
        if not self.click_animation:
            return ""
        return """
        @keyframes demo-click-ripple {
            0% { transform: scale(0); opacity: 0.6; }
            100% { transform: scale(2); opacity: 0; }
        }
        .demo-click-ripple {
            position: fixed;
            width: 30px;
            height: 30px;
            border-radius: 50%;
            background: rgba(66, 133, 244, 0.4);
            animation: demo-click-ripple 300ms ease-out;
            pointer-events: none;
            z-index: 99999;
        }
        """
