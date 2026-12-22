"""キーイベントを受けて、握りつぶすかどうかを決める状態機械。"""

from collections.abc import Callable

from remapper import keys as k
from remapper import logger, send_input
from remapper.keymap import Rule


def _identity(vk: int) -> int:
    """押下と解放でコードが変わる半角/全角キーを同じキーとして扱う。"""
    return k.VK_HANKAKU_OFF if vk in k.HANKAKU_KEYS else vk


class KeyboardRemapper:
    def __init__(self, rules: list[Rule], close_calculator_on_escape: Callable[[], None]):
        self._rules = rules
        self._on_escape = close_calculator_on_escape
        self.held: set[int] = set()  # 実キーで押されている修飾キー
        self._swallowed: set[int] = set()  # 押下を握りつぶしたので解放も握りつぶすキー
        self._masked: set[int] = set()  # Copilot が押した扱いを取り消した Win/Shift
        self._copilot_down = False

    def reset(self) -> None:
        """解放を取り逃がした可能性があるときに、OS の状態から作り直す。"""
        self.held = {vk for vk in k.MODIFIER_KEYS if send_input.is_down(vk)}
        self._swallowed.clear()
        self._masked.clear()
        self._copilot_down = False

    def handle(self, vk: int, is_down: bool) -> bool:
        """True を返したイベントはアプリに渡さない。"""
        self._drop_stale_modifiers()
        if vk in k.MODIFIER_KEYS:
            return self._on_modifier(vk, is_down)
        if vk == k.VK_COPILOT:
            return self._on_copilot(is_down)
        return self._on_press(vk) if is_down else self._on_release(vk)

    def _drop_stale_modifiers(self) -> None:
        # ロック画面などで解放を取り逃がすと残るため、OS の状態と照合する
        self.held = {vk for vk in self.held if send_input.is_down(vk)}

    def _on_modifier(self, vk: int, is_down: bool) -> bool:
        if is_down:
            self.held.add(vk)
            self._masked.discard(vk)
            return False
        self.held.discard(vk)
        if vk in self._masked:
            self._masked.discard(vk)
            return True
        return False

    def _on_copilot(self, is_down: bool) -> bool:
        """Copilot キーを左 Alt として扱う。"""
        if not is_down:
            self._copilot_down = False
            self.held.discard(k.VK_LMENU)
            send_input.send([(k.VK_LMENU, True)])
        elif not self._copilot_down:
            # このキーは Win+Shift+0x86 の順で届くので、先の2つを打ち消す
            self._copilot_down = True
            self._masked = self.held & (k.WIN_KEYS | k.SHIFT_KEYS)
            self.held = (self.held - self._masked) | {k.VK_LMENU}
            send_input.send([(vk, True) for vk in sorted(self._masked)] + [(k.VK_LMENU, False)])
        return True

    def _on_press(self, vk: int) -> bool:
        if vk == k.VK_ESCAPE:
            self._on_escape()
        rule = self._find_rule(vk)
        if rule is None:
            # 握りつぶしたキーのリピートは、修飾キーを先に離しても渡さない
            return _identity(vk) in self._swallowed
        self._swallowed.add(_identity(vk))
        rule.action(frozenset(self.held))
        logger.info(rule.label)
        return True

    def _on_release(self, vk: int) -> bool:
        if _identity(vk) not in self._swallowed:
            return False
        self._swallowed.discard(_identity(vk))
        return True

    def _find_rule(self, vk: int) -> Rule | None:
        held = frozenset(self.held)
        return next((rule for rule in self._rules if rule.matches(vk, held)), None)
