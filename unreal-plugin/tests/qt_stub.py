# -*- coding: utf-8 -*-
"""Tiny pure-Python stand-in for PySide6 (QtCore/QtGui/QtWidgets) used to exercise
dfreeland_browser.open_qt_browser() without Qt installed (headless CI / sandbox).

Only the widget/method surface the browser touches is implemented.
"""

import sys
import time
import types

_TIMERS = []
_ALL_WIDGETS = []
_CURRENT_WINDOW = [None]
_OPENED_URLS = []
_CLIPBOARD = {"text": ""}

QtWidgets = None
QtCore = None
QtGui = None


def _qobject_init(self):
    self._filters = []


class _BoundSignal(object):
    def __init__(self, factory, owner):
        self.factory = factory
        self.owner = owner

    def _key(self):
        return id(self.owner) if self.owner is not None else 0

    def connect(self, handler):
        self.factory._slots.setdefault(self._key(), []).append(handler)
        return handler

    def disconnect(self, handler=None):
        key = self._key()
        if handler is None:
            self.factory._slots[key] = []
        else:
            self.factory._slots[key] = [h for h in self.factory._slots.get(key, []) if h is not handler]

    def emit(self, *args):
        for handler in list(self.factory._slots.get(self._key(), [])):
            handler(*args)


class SignalFactory(object):
    def __init__(self, *types_):
        self.types = types_
        self._slots = {}

    def __get__(self, obj, owner=None):
        if obj is None:
            return self
        return _BoundSignal(self, obj)


class QObject(object):
    def __init__(self):
        self._filters = []

    def installEventFilter(self, filter_obj):
        self._filters.append(filter_obj)


class QSize(object):
    def __init__(self, w=0, h=0):
        self._w = w
        self._h = h

    def width(self):
        return self._w

    def height(self):
        return self._h


class QUrl(object):
    def __init__(self, url=""):
        self.url = url


class QEvent(object):
    Close = 2
    def __init__(self, kind):
        self._kind = kind

    def type(self):
        return self._kind


class Qt(object):
    AlignCenter = 1
    AlignHCenter = 2
    AlignTop = 4
    TextSelectableByMouse = 8
    UserRole = 256
    Horizontal = 1
    KeepAspectRatio = 1
    SmoothTransformation = 2


class QTimer(QObject):
    timeout = SignalFactory()

    def __init__(self):
        QObject.__init__(self)
        self.single_shot = False
        self.interval = 0
        self._due = None
        _TIMERS.append(self)

    def setSingleShot(self, value):
        self.single_shot = bool(value)

    def setInterval(self, ms):
        self.interval = int(ms)

    def start(self, ms=None):
        if ms is not None:
            self.interval = int(ms)
        self._due = time.time() + self.interval / 1000.0

    def stop(self):
        self._due = None

    def _fire_if_due(self):
        if self._due is not None and time.time() >= self._due:
            self._due = None
            self.timeout.emit()


class QPixmap(object):
    def __init__(self, path=None):
        self.path = path
        self._null = not (isinstance(path, str) and len(path) > 0)

    def isNull(self):
        return self._null

    def scaled(self, w, h, *args):
        return self


class QIcon(object):
    def __init__(self, pixmap=None):
        self.pixmap_value = pixmap

    def pixmap(self, size, *args):
        return self.pixmap_value if self.pixmap_value is not None else QPixmap()


class QDesktopServices(object):
    @staticmethod
    def openUrl(url):
        _OPENED_URLS.append(getattr(url, "url", str(url)))
        return True


def _base_widget_type():
    return _BaseWidget


class _BaseWidget(QObject):
    def __init__(self):
        QObject.__init__(self)
        self._window = _CURRENT_WINDOW[0]
        _ALL_WIDGETS.append(self)

    # no-op styling/layout helpers
    def setStyleSheet(self, *args):
        return None

    def setContentsMargins(self, *args):
        return None

    def setSpacing(self, *args):
        return None

    def setMinimumWidth(self, *args):
        return None

    def setMinimumHeight(self, *args):
        return None

    def setWordWrap(self, *args):
        return None

    def setAlignment(self, *args):
        return None

    def setTextInteractionFlags(self, *args):
        return None

    def setViewMode(self, *args):
        return None

    def setIconSize(self, *args):
        return None

    def setGridSize(self, *args):
        return None

    def setResizeMode(self, *args):
        return None

    def setMovement(self, *args):
        return None


class _Layout(object):
    def __init__(self, *args):
        self.widgets = []
        self.layouts = []

    def setContentsMargins(self, *args):
        return None

    def setSpacing(self, *args):
        return None

    def addWidget(self, widget, *args):
        self.widgets.append(widget)

    def addLayout(self, layout, *args):
        self.layouts.append(layout)


class QHBoxLayout(_Layout):
    pass


class QVBoxLayout(_Layout):
    pass


class QWidget(_BaseWidget):
    pass


class QMainWindow(_BaseWidget):
    def __init__(self):
        self._visible = False
        _CURRENT_WINDOW[0] = self
        _BaseWidget.__init__(self)
        self._window = self
        self._title = ""
        self._size = (0, 0)
        self._status_messages = []

    def setWindowTitle(self, title):
        self._title = title

    def resize(self, w, h):
        self._size = (w, h)

    def setCentralWidget(self, widget):
        self._central = widget

    def statusBar(self):
        outer = self

        class _StatusBar(object):
            def showMessage(self, message, *args):
                outer._status_messages.append(message)

        return _StatusBar()

    def show(self):
        self._visible = True

    def raise_(self):
        return None

    def activateWindow(self):
        return None

    def isVisible(self):
        return self._visible

    def close(self):
        event = QEvent(QEvent.Close)
        for filter_obj in list(self._filters):
            filter_obj.eventFilter(self, event)
        self._visible = False
        _CURRENT_WINDOW[0] = None

    def findChildren(self, cls):
        return [w for w in _ALL_WIDGETS if isinstance(w, cls) and getattr(w, "_window", None) is self]

    def findChild(self, cls):
        for widget in self.findChildren(cls):
            return widget
        return None

    def source_code_probe(self):  # pragma: no cover - debugging helper
        return self._status_messages[-1] if self._status_messages else ""


class QLineEdit(_BaseWidget):
    textChanged = SignalFactory(str)

    def __init__(self):
        _BaseWidget.__init__(self)
        self._text = ""
        self._placeholder = ""

    def setPlaceholderText(self, text):
        self._placeholder = text

    def setClearButtonEnabled(self, value):
        return None

    def setText(self, text):
        self._text = text
        self.textChanged.emit(text)

    def text(self):
        return self._text


class QComboBox(_BaseWidget):
    currentIndexChanged = SignalFactory(int)

    def __init__(self):
        _BaseWidget.__init__(self)
        self._items = []
        self._index = -1
        self._blocked = False

    def addItem(self, text, data=None):
        self._items.append((text, data))
        if self._index < 0:
            self._index = 0

    def clear(self):
        self._items = []
        self._index = -1

    def count(self):
        return len(self._items)

    def blockSignals(self, flag):
        self._blocked = bool(flag)

    def findData(self, data):
        for i, (_text, value) in enumerate(self._items):
            if value == data:
                return i
        return -1

    def currentData(self):
        if 0 <= self._index < len(self._items):
            return self._items[self._index][1]
        return None

    def currentIndex(self):
        return self._index

    def currentText(self):
        if 0 <= self._index < len(self._items):
            return self._items[self._index][0]
        return ""

    def setCurrentIndex(self, index):
        self._index = index
        if not self._blocked:
            self.currentIndexChanged.emit(index)


class QLabel(_BaseWidget):
    def __init__(self, text=""):
        _BaseWidget.__init__(self)
        self._text = text
        self._pixmap = None

    def setText(self, text):
        self._text = text

    def text(self):
        return self._text

    def setPixmap(self, pixmap):
        self._pixmap = pixmap


class QListWidgetItem(object):
    def __init__(self):
        self._text = ""
        self._data = {}
        self._tooltip = ""
        self._icon = None
        self._align = None

    def setText(self, text):
        self._text = text

    def text(self):
        return self._text

    def setData(self, role, value):
        self._data[role] = value

    def data(self, role):
        return self._data.get(role)

    def setToolTip(self, tip):
        self._tooltip = tip

    def setIcon(self, icon):
        self._icon = icon

    def icon(self):
        return self._icon

    def setTextAlignment(self, align):
        self._align = align


class QListView(object):
    IconMode = 1
    Adjust = 2
    Static = 3


class QListWidget(_BaseWidget):
    currentItemChanged = SignalFactory(object, object)

    def __init__(self):
        _BaseWidget.__init__(self)
        self._items = []
        self._row = -1

    def clear(self):
        self._items = []
        self._row = -1

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def item(self, row):
        return self._items[row]

    def setCurrentRow(self, row):
        previous = self._items[self._row] if 0 <= self._row < len(self._items) else None
        self._row = row
        current = self._items[row] if 0 <= row < len(self._items) else None
        self.currentItemChanged.emit(current, previous)

    def selectedItems(self):
        if 0 <= self._row < len(self._items):
            return [self._items[self._row]]
        return []


class QTextEdit(_BaseWidget):
    def __init__(self):
        _BaseWidget.__init__(self)
        self._text = ""

    def setReadOnly(self, value):
        return None

    def setPlainText(self, text):
        self._text = text

    def toPlainText(self):
        return self._text


class QPushButton(_BaseWidget):
    clicked = SignalFactory()

    def __init__(self, text=""):
        _BaseWidget.__init__(self)
        self._text = text
        self._enabled = True

    def setText(self, text):
        self._text = text

    def text(self):
        return self._text

    def setEnabled(self, value):
        self._enabled = bool(value)

    def isEnabled(self):
        return self._enabled

    def click(self):
        if self._enabled:
            self.clicked.emit()


class QCheckBox(_BaseWidget):
    def __init__(self, text=""):
        _BaseWidget.__init__(self)
        self._text = text
        self._checked = False

    def setChecked(self, value):
        self._checked = bool(value)

    def isChecked(self):
        return self._checked


class QSplitter(_BaseWidget):
    def __init__(self, *args):
        _BaseWidget.__init__(self)
        self.widgets = []

    def addWidget(self, widget):
        self.widgets.append(widget)

    def setStretchFactor(self, *args):
        return None


class QMessageBox(object):
    information_calls = []
    warning_calls = []

    @staticmethod
    def information(parent, title, text):
        QMessageBox.information_calls.append((title, text))
        return 0

    @staticmethod
    def warning(parent, title, text):
        QMessageBox.warning_calls.append((title, text))
        return 0


class _Clipboard(object):
    def setText(self, text):
        _CLIPBOARD["text"] = text

    def text(self):
        return _CLIPBOARD["text"]


class QApplication(object):
    _instance = None

    def __init__(self, *args):
        QApplication._instance = self

    @staticmethod
    def instance():
        return QApplication._instance

    @staticmethod
    def processEvents():
        for timer in list(_TIMERS):
            timer._fire_if_due()
        return True

    @staticmethod
    def clipboard():
        return _Clipboard()


def install():
    """Inject fake PySide6 modules into sys.modules; returns (QtCore, QtGui, QtWidgets)."""
    global QtWidgets, QtCore, QtGui
    core = types.ModuleType("PySide6.QtCore")
    for name, value in (("QObject", QObject), ("QSize", QSize), ("QTimer", QTimer), ("QUrl", QUrl),
                        ("QEvent", QEvent), ("Qt", Qt), ("Signal", SignalFactory)):
        setattr(core, name, value)
    gui = types.ModuleType("PySide6.QtGui")
    for name, value in (("QPixmap", QPixmap), ("QIcon", QIcon), ("QDesktopServices", QDesktopServices)):
        setattr(gui, name, value)
    widgets = types.ModuleType("PySide6.QtWidgets")
    for name, value in (
        ("QApplication", QApplication), ("QMainWindow", QMainWindow), ("QWidget", QWidget),
        ("QHBoxLayout", QHBoxLayout), ("QVBoxLayout", QVBoxLayout), ("QSplitter", QSplitter),
        ("QLineEdit", QLineEdit), ("QComboBox", QComboBox), ("QLabel", QLabel),
        ("QListWidget", QListWidget), ("QListWidgetItem", QListWidgetItem), ("QListView", QListView),
        ("QTextEdit", QTextEdit), ("QPushButton", QPushButton), ("QCheckBox", QCheckBox),
        ("QMessageBox", QMessageBox),
    ):
        setattr(widgets, name, value)
    package = types.ModuleType("PySide6")
    package.QtCore = core
    package.QtGui = gui
    package.QtWidgets = widgets
    sys.modules["PySide6"] = package
    sys.modules["PySide6.QtCore"] = core
    sys.modules["PySide6.QtGui"] = gui
    sys.modules["PySide6.QtWidgets"] = widgets
    QtCore, QtGui, QtWidgets = core, gui, widgets
    _TIMERS[:] = []
    _ALL_WIDGETS[:] = []
    _OPENED_URLS[:] = []
    _CLIPBOARD["text"] = ""
    QMessageBox.information_calls[:] = []
    QMessageBox.warning_calls[:] = []
    QApplication._instance = None
    _CURRENT_WINDOW[0] = None
    return core, gui, widgets


def uninstall():
    for name in ("PySide6", "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets"):
        sys.modules.pop(name, None)
