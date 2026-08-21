from PySide6.QtWidgets import QApplication

from pixel_pet.ui.window import PetWindow


def run() -> int:
    app = QApplication.instance() or QApplication([])
    app.setApplicationName("Pixel Pet")
    window = PetWindow()
    window.show()
    return app.exec()
