from pathlib import Path

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from pixel_pet.pet.state import PetModel, PetState


class PetWindow(QWidget):
    """Transparent desktop-pet window driven by reference-derived pixel sprites."""

    SPRITE_SIZE = 128
    DISPLAY_SCALE = 2
    WINDOW_SIZE = SPRITE_SIZE * DISPLAY_SCALE

    def __init__(self) -> None:
        super().__init__()
        self.pet = PetModel()
        self._drag_offset: QPoint | None = None
        self._press_position: QPoint | None = None
        self._is_dragging = False
        self._sprites = self._load_sprites()
        self.setFixedSize(self.WINDOW_SIZE, self.WINDOW_SIZE)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setToolTip("小红马 — 左键互动或拖动，右键打开菜单")

        self._timer = QTimer(self)
        self._timer.setInterval(180)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    @staticmethod
    def _load_sprites() -> dict[str, QPixmap]:
        sprite_dir = Path(__file__).parents[1] / "assets" / "sprites"
        names = (*PetModel.IDLE_SPRITES, *PetModel.INTERACTION_SPRITES, "drag_angry", "sleep")
        sprites = {name: QPixmap(str(sprite_dir / f"{name}.png")) for name in names}
        missing = [name for name, sprite in sprites.items() if sprite.isNull()]
        if missing:
            raise RuntimeError(f"Missing desktop-pet sprites: {', '.join(missing)}")
        return sprites

    def _tick(self) -> None:
        self.pet.tick()
        self.update()

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        sprite = self._sprites[self.pet.sprite_name]
        bob = 0
        if self.pet.state == PetState.IDLE:
            bob = -4 if self.pet.frame == 1 else 0
        elif self.pet.state == PetState.SLEEPING:
            bob = 3 if self.pet.frame in (2, 3) else 0
        elif self.pet.state == PetState.INTERACTING:
            bob = -8 if self.pet.frame in (1, 2) else 0
        painter.drawPixmap(0, bob, self.WINDOW_SIZE, self.WINDOW_SIZE, sprite)
        if self.pet.state == PetState.INTERACTING and self.pet.sprite_name == "click_love":
            self._paint_hearts(painter)
        painter.end()

    def _paint_hearts(self, painter: QPainter) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ff385c"))
        pulse = 1 if self.pet.frame in (1, 2) else 0
        for x, y in ((32, 66), (197, 56), (210, 117)):
            unit = 4 + pulse
            painter.drawRect(x, y, unit * 2, unit)
            painter.drawRect(x + unit * 3, y, unit * 2, unit)
            painter.drawRect(x, y + unit, unit * 5, unit)
            painter.drawRect(x + unit, y + unit * 2, unit * 3, unit)
            painter.drawRect(x + unit * 2, y + unit * 3, unit, unit)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._press_position = event.globalPosition().toPoint()
            self._is_dragging = False

    def mouseMoveEvent(self, event) -> None:
        if (
            self._drag_offset is not None
            and self._press_position is not None
            and event.buttons() & Qt.MouseButton.LeftButton
        ):
            distance = (event.globalPosition().toPoint() - self._press_position).manhattanLength()
            if distance >= QApplication.startDragDistance():
                if not self._is_dragging:
                    self._is_dragging = True
                    self.pet.start_drag()
                    self.update()
                self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if self._is_dragging:
                self.pet.finish_drag()
            else:
                self.pet.interact()
            self._drag_offset = None
            self._press_position = None
            self._is_dragging = False
            self.update()

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)
        sleep_label = "唤醒" if self.pet.state == PetState.SLEEPING else "睡觉"
        sleep_action = menu.addAction(sleep_label)
        menu.addSeparator()
        quit_action = menu.addAction("退出")
        selected = menu.exec(event.globalPos())
        if selected == sleep_action:
            self.pet.toggle_sleep()
            self.update()
        elif selected == quit_action:
            self.close()
            app = QApplication.instance()
            if app is not None:
                app.quit()
        event.accept()
