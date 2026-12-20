# -*- coding: utf-8 -*-
"""3DFreeland Asset Browser — UI for the Unreal Engine 5.x editor plugin (MIT License).

Opened from the Unreal menu  Tools > 3DFreeland Asset Browser  (registered by
init_unreal.py) or from the Python console:

    import dfreeland_browser; dfreeland_browser.open_browser()

Three UI back-ends, picked automatically:
  1. Qt (PySide6 / PySide2 / QtPy / PyQt) window — native searchable browser
  2. Tkinter window — when Qt bindings are not present
  3. Local Web UI — a tiny 127.0.0.1 HTTP server (stdlib) opened in the default browser,
     token-protected, whose "Import" buttons enqueue imports processed by the editor's
     Slate post-tick callback on the game thread

The browser module imports without `unreal` / Qt installed (unit-testable), and doubles
as a CLI:

    py dfreeland_browser.py --search "소파" --limit 10
    py dfreeland_browser.py --import wine-cellar-cabinet-oak
"""

import argparse
import html
import json
import os
import sys
import threading
import time
import webbrowser

import dfreeland_api as api
import dfreeland_importer as importer
from dfreeland_importer import ImportFailure

try:  # Python 3
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import parse_qs, urlsplit
except ImportError:  # pragma: no cover
    raise

PLUGIN_VERSION = api.ADDON_VERSION
WEB_DEFAULT_PORT = 8765

_ACTIVE_MODEL = None
_IMPORT_QUEUE = None
_IMPORT_QUEUE_LOCK = threading.Lock()
_WEB_SERVER = None
_QT_STATE = None
_TK_STATE = None
_TICK_HANDLE = None
_UI_PUMPS = []


def _log(message):
    text = "[3DFreeland] " + str(message)
    try:
        import unreal
        unreal.log(text)
    except Exception:
        print(text)


# ---------------------------------------------------------------------------
#  Browser model (pure Python — shared by Qt / Tk / Web / CLI)
# ---------------------------------------------------------------------------
class BrowserModel(object):
    """Search state over the catalog: query / category / sort / selection."""

    def __init__(self, catalog=None, cache_dir=None):
        self.catalog = catalog or {"assets": []}
        self.cache_dir = cache_dir or api.default_cache_dir()
        self.query = ""
        self.category = ""
        self.sort = "relevance"
        self.selected_id = ""
        self.source = ""
        self.fetched_at = ""
        self.error = ""
        self.count = len(self.catalog.get("assets", []) or [])

    def load(self, offline_only=False, force_refresh=False, max_age_seconds=0.0, api_url=None):
        info = api.fetch_catalog(
            self.cache_dir, api_url=api_url, offline_only=offline_only,
            max_age_seconds=0.0 if force_refresh else max_age_seconds)
        self.catalog = info["catalog"]
        self.source = info["source"]
        self.fetched_at = info.get("fetched_at", "")
        self.error = info.get("error", "")
        self.count = info.get("count", len(self.catalog.get("assets", [])))
        return info

    def set_query(self, query):
        self.query = query or ""
        return self.results()

    def set_category(self, category):
        self.category = "" if category in (None, "all", "전체") else str(category)
        return self.results()

    def set_sort(self, sort):
        self.sort = sort if sort in api.SORT_MODES else "relevance"
        return self.results()

    def results(self, limit=0):
        return api.search_assets(self.catalog, self.query, self.category, self.sort, limit)

    def result_summaries(self, limit=0):
        return [api.asset_summary(asset) for asset in self.results(limit)]

    def categories(self):
        return api.list_categories(self.catalog)

    def select(self, asset_id):
        asset = api.find_asset(self.catalog, asset_id)
        self.selected_id = str(asset_id) if asset else ""
        return api.asset_summary(asset) if asset else {}

    def selected_asset(self):
        return api.find_asset(self.catalog, self.selected_id) if self.selected_id else None

    def selected_summary(self):
        asset = self.selected_asset()
        return api.asset_summary(asset) if asset else {}

    def detail_text(self, asset_id):
        """Plain-text detail block used by the Tk / CLI views."""
        summary = self.select(asset_id)
        if not summary:
            return ""
        lines = [
            summary["title"],
            summary["title_en"],
            "",
            "분류: %s (%s)" % (summary["category_ko"], summary["category_en"]),
            "삼각형: %s · 메시 %s · 재질 %s" % (
                format(summary["triangles"], ","), summary["meshes"], summary["materials"]),
            "크기: %s" % summary["dims_text"],
            "텍스처: %s · %d세트" % (summary["texture_resolution"], summary["texture_sets_count"]),
            "포맷: %s" % ", ".join(summary["formats"]),
            "품질 점수: %d" % summary["quality_score"],
            "",
            "라이선스: %s — %s" % (summary["license_id"], summary["license_url"]),
            "제작: %s" % summary["author"],
            "출처: %s" % summary["source_url"],
            "출처 문구: %s" % api.attribution_text(summary),
        ]
        return "\n".join(lines)


# ---------------------------------------------------------------------------
#  Import queue (web UI -> editor game thread)
# ---------------------------------------------------------------------------
class ImportQueue(object):
    def __init__(self):
        self._lock = threading.Lock()
        self._pending = []
        self._busy = False
        self._last = None

    def submit(self, asset_id, options=None):
        with self._lock:
            self._pending.append({
                "asset_id": str(asset_id),
                "options": dict(options or {}),
                "queued_at": api.now_iso(),
            })
        return True

    def pending_count(self):
        with self._lock:
            return len(self._pending)

    def pop(self):
        with self._lock:
            if self._busy or not self._pending:
                return None
            item = self._pending.pop(0)
            self._busy = True
            return item

    def finish(self, item, ok, text="", result=None):
        with self._lock:
            self._busy = False
            self._last = {
                "asset_id": item.get("asset_id", ""),
                "ok": bool(ok),
                "text": text,
                "result": result,
                "finished_at": api.now_iso(),
            }
        return self._last

    def status(self):
        with self._lock:
            return {"busy": self._busy, "pending": len(self._pending), "last": self._last}


def _get_import_queue():
    global _IMPORT_QUEUE
    with _IMPORT_QUEUE_LOCK:
        if _IMPORT_QUEUE is None:
            _IMPORT_QUEUE = ImportQueue()
        return _IMPORT_QUEUE


def process_next_import(model=None, queue=None):
    """Run one queued import on the calling (game) thread. Returns the status dict or None."""
    model = model or _ACTIVE_MODEL
    queue = queue or _get_import_queue()
    item = queue.pop()
    if item is None:
        return None
    options = item.get("options") or {}
    asset_id = item.get("asset_id", "")
    try:
        if model is None:
            model = BrowserModel(cache_dir=api.default_cache_dir())
            model.load()
        asset = api.find_asset(model.catalog, asset_id)
        if asset is None:
            raise ImportFailure("카탈로그에서 에셋을 찾을 수 없습니다: %s" % asset_id)
        result = importer.import_asset(
            asset,
            cache_dir=model.cache_dir,
            target_location=options.get("location"),
            align_to_floor=options.get("align_to_floor", True),
            prefer_format=options.get("prefer_format", "auto"),
            place_in_level=options.get("place_in_level", True),
            log=_log,
        )
        text = importer.describe_result(result)
        return queue.finish(item, True, text, result)
    except Exception as exc:
        text = "%s: %s" % (type(exc).__name__, exc)
        _log("import failed (%s): %s" % (asset_id, text))
        return queue.finish(item, False, text, None)


# ---------------------------------------------------------------------------
#  Editor tick pump (Slate post-tick callback)
# ---------------------------------------------------------------------------
def _editor_tick(delta_seconds=0.0):
    try:
        if _get_import_queue().pending_count() > 0:
            process_next_import()
    except Exception as exc:  # never break the editor tick
        _log("tick import error: %s" % exc)
    for pump in list(_UI_PUMPS):
        try:
            if pump() is False:
                if pump in _UI_PUMPS:
                    _UI_PUMPS.remove(pump)
        except Exception:
            if pump in _UI_PUMPS:
                _UI_PUMPS.remove(pump)


def ensure_editor_tick():
    """Register the Slate post-tick callback once (inside the editor)."""
    global _TICK_HANDLE
    if _TICK_HANDLE is not None:
        return _TICK_HANDLE
    try:
        import unreal
        _TICK_HANDLE = unreal.register_slate_post_tick_callback(_editor_tick)
    except Exception:
        _TICK_HANDLE = None
    return _TICK_HANDLE


def remove_editor_tick():
    global _TICK_HANDLE
    if _TICK_HANDLE is None:
        return
    try:
        import unreal
        unreal.unregister_slate_post_tick_callback(_TICK_HANDLE)
    except Exception:
        pass
    _TICK_HANDLE = None


# ---------------------------------------------------------------------------
#  Back-end 1: Qt window (PySide6 / PySide2 / QtPy / PyQt6 / PyQt5)
# ---------------------------------------------------------------------------
def qt_bindings():
    """Return the first importable Qt binding (PySide6/PySide2/PyQt6/PyQt5/qtpy) or None."""
    import importlib
    for name in ("PySide6", "PySide2", "PyQt6", "PyQt5", "qtpy"):
        try:
            core = importlib.import_module(name + ".QtCore")
            gui = importlib.import_module(name + ".QtGui")
            widgets = importlib.import_module(name + ".QtWidgets")
        except Exception:
            continue
        signal = getattr(core, "Signal", None) or getattr(core, "pyqtSignal", None)
        if signal is None:
            continue
        return {"name": name, "QtCore": core, "QtGui": gui, "QtWidgets": widgets, "Signal": signal}
    return None


def open_qt_browser(model):
    """Open the native Qt asset browser. Returns the window, or None if Qt is unavailable."""
    global _QT_STATE
    bindings = qt_bindings()
    if bindings is None:
        return None
    QtCore = bindings["QtCore"]
    QtGui = bindings["QtGui"]
    QtWidgets = bindings["QtWidgets"]
    Signal = bindings["Signal"]

    Qt = QtCore.Qt

    def _enum(owner, name):
        """Enum lookup that works for both unscoped (PySide2/PyQt5) and scoped (PyQt6/PySide6) APIs."""
        if hasattr(owner, name):
            return getattr(owner, name)
        for attr in dir(owner):
            sub = getattr(owner, attr, None)
            if sub is not None and hasattr(sub, name):
                return getattr(sub, name)
        raise AttributeError(name)

    ALIGN_CENTER = _enum(Qt, "AlignCenter")
    ALIGN_HCENTER = _enum(Qt, "AlignHCenter")
    ALIGN_TOP = _enum(Qt, "AlignTop")
    TEXT_SELECTABLE = _enum(Qt, "TextSelectableByMouse")
    USER_ROLE = _enum(Qt, "UserRole")
    ORIENT_HORIZONTAL = _enum(Qt, "Horizontal")
    KEEP_ASPECT = _enum(Qt, "KeepAspectRatio")
    SMOOTH = _enum(Qt, "SmoothTransformation")
    EVENT_CLOSE = _enum(QtCore.QEvent, "Close")
    LIST_ICON_MODE = _enum(QtWidgets.QListView, "IconMode")
    LIST_ADJUST = _enum(QtWidgets.QListView, "Adjust")
    LIST_STATIC = _enum(QtWidgets.QListView, "Static")

    app = QtWidgets.QApplication.instance()
    if app is None:
        try:
            app = QtWidgets.QApplication([])
        except Exception:
            return None

    if _QT_STATE is not None:
        window = _QT_STATE.get("window")
        try:
            if window is not None and window.isVisible():
                window.raise_()
                window.activateWindow()
                return window
        except Exception:
            pass

    class _Signals(QtCore.QObject):
        thumbReady = Signal(str, str)
        importProgress = Signal(int, int)
        importDone = Signal(dict)
        refreshDone = Signal(dict)

    class _CloseFilter(QtCore.QObject):
        def __init__(self, on_close):
            QtCore.QObject.__init__(self)
            self._on_close = on_close

        def eventFilter(self, obj, event):  # noqa: N802
            try:
                if event.type() == EVENT_CLOSE:
                    self._on_close()
            except Exception:
                pass
            return False

    signals = _Signals()
    state = {
        "window": None, "icons": {}, "items": {}, "pending": set(),
        "assets": {}, "summaries": {}, "import_thread": None,
        "shown": False, "closed": False,
    }

    window = QtWidgets.QMainWindow()
    window.setWindowTitle("3DFreeland Asset Browser — Unreal Engine")
    window.resize(1220, 780)
    state["window"] = window

    central = QtWidgets.QWidget()
    window.setCentralWidget(central)
    root = QtWidgets.QHBoxLayout(central)
    root.setContentsMargins(8, 8, 8, 8)
    root.setSpacing(8)

    # --- left: search + results -------------------------------------------
    left = QtWidgets.QWidget()
    left_layout = QtWidgets.QVBoxLayout(left)
    left_layout.setContentsMargins(0, 0, 0, 0)
    left_layout.setSpacing(6)

    filters = QtWidgets.QHBoxLayout()
    search_edit = QtWidgets.QLineEdit()
    search_edit.setPlaceholderText("검색: 소파, sofa, CNC … (한/영 · 여러 단어 AND)")
    search_edit.setClearButtonEnabled(True)
    category_combo = QtWidgets.QComboBox()
    sort_combo = QtWidgets.QComboBox()
    for mode in api.SORT_MODES:
        sort_combo.addItem(api.SORT_LABELS.get(mode, mode), mode)
    filters.addWidget(search_edit, 3)
    filters.addWidget(category_combo, 1)
    filters.addWidget(sort_combo, 1)
    left_layout.addLayout(filters)

    count_label = QtWidgets.QLabel("")
    left_layout.addWidget(count_label)

    result_list = QtWidgets.QListWidget()
    result_list.setViewMode(LIST_ICON_MODE)
    result_list.setIconSize(QtCore.QSize(150, 112))
    result_list.setGridSize(QtCore.QSize(184, 168))
    result_list.setResizeMode(LIST_ADJUST)
    result_list.setMovement(LIST_STATIC)
    result_list.setSpacing(6)
    result_list.setWordWrap(True)
    left_layout.addWidget(result_list, 1)

    # --- right: asset detail ---------------------------------------------
    right = QtWidgets.QWidget()
    right.setMinimumWidth(360)
    right_layout = QtWidgets.QVBoxLayout(right)
    right_layout.setContentsMargins(0, 0, 0, 0)
    right_layout.setSpacing(6)

    preview = QtWidgets.QLabel("에셋을 선택하세요")
    preview.setAlignment(ALIGN_CENTER)
    preview.setMinimumHeight(210)
    preview.setStyleSheet("background:#161b24;border:1px solid #2a3340;border-radius:6px;color:#8a96a8;")
    right_layout.addWidget(preview)

    title_label = QtWidgets.QLabel("")
    title_label.setWordWrap(True)
    title_label.setStyleSheet("font-size:15px;font-weight:600;color:#e8eef7;")
    right_layout.addWidget(title_label)

    meta_label = QtWidgets.QLabel("")
    meta_label.setWordWrap(True)
    meta_label.setTextInteractionFlags(TEXT_SELECTABLE)
    meta_label.setStyleSheet("color:#b8c4d4;")
    right_layout.addWidget(meta_label)

    license_label = QtWidgets.QLabel("")
    license_label.setWordWrap(True)
    license_label.setTextInteractionFlags(TEXT_SELECTABLE)
    license_label.setStyleSheet("color:#9fd39f;")
    right_layout.addWidget(license_label)

    description = QtWidgets.QTextEdit()
    description.setReadOnly(True)
    description.setMinimumHeight(80)
    description.setStyleSheet("background:#12161d;color:#9aa7b8;border:1px solid #2a3340;")
    right_layout.addWidget(description, 1)

    options_row = QtWidgets.QHBoxLayout()
    format_combo = QtWidgets.QComboBox()
    format_combo.addItem("자동 (GLB → FBX → OBJ)", "auto")
    format_combo.addItem("GLB (Interchange)", "glb")
    format_combo.addItem("FBX", "fbx")
    format_combo.addItem("OBJ + MTL", "obj")
    align_box = QtWidgets.QCheckBox("바닥 z=0 정렬")
    align_box.setChecked(True)
    place_box = QtWidgets.QCheckBox("현재 레벨에 배치")
    place_box.setChecked(True)
    options_row.addWidget(format_combo, 1)
    options_row.addWidget(align_box)
    options_row.addWidget(place_box)
    right_layout.addLayout(options_row)

    buttons = QtWidgets.QHBoxLayout()
    import_button = QtWidgets.QPushButton("⬇ 원클릭 임포트")
    import_button.setEnabled(False)
    page_button = QtWidgets.QPushButton("에셋 페이지")
    copy_button = QtWidgets.QPushButton("출처 문구 복사")
    refresh_button = QtWidgets.QPushButton("새로고침")
    buttons.addWidget(import_button, 2)
    buttons.addWidget(page_button)
    buttons.addWidget(copy_button)
    buttons.addWidget(refresh_button)
    right_layout.addLayout(buttons)

    splitter = QtWidgets.QSplitter(ORIENT_HORIZONTAL)
    splitter.addWidget(left)
    splitter.addWidget(right)
    splitter.setStretchFactor(0, 3)
    splitter.setStretchFactor(1, 2)
    root.addWidget(splitter)

    status_bar = window.statusBar()
    status_bar.showMessage("3DFreeland 준비 중…")

    # --- behaviour ---------------------------------------------------------
    search_timer = QtCore.QTimer()
    search_timer.setSingleShot(True)
    search_timer.setInterval(220)

    def current_summary():
        asset_id = model.selected_id
        return api.asset_summary(state["assets"].get(asset_id))

    def show_detail(asset_id):
        summary = model.select(asset_id)
        if not summary:
            return
        title_label.setText("%s\n%s" % (summary["title_ko"], summary["title_en"]) if summary["title_en"] else summary["title_ko"])
        meta_label.setText(
            "분류 %s · 삼각형 %s · 메시 %s · 재질 %s\n크기 %s · 텍스처 %s (%d세트) · 품질 %d\n포맷 %s" % (
                summary["category_ko"], format(summary["triangles"], ","), summary["meshes"],
                summary["materials"], summary["dims_text"], summary["texture_resolution"] or "-",
                summary["texture_sets_count"], summary["quality_score"], ", ".join(summary["formats"])))
        license_label.setText("라이선스 %s — %s\n제작 %s · 출처 3DFreeland\n%s" % (
            summary["license_id"], summary["license_url"], summary["author"],
            api.attribution_text(summary)))
        description.setPlainText(summary["description_ko"] or summary["description_en"])
        import_button.setEnabled(True)
        icon = state["icons"].get(asset_id)
        if icon is not None:
            preview.setPixmap(icon.pixmap(QtCore.QSize(320, 220)))
        else:
            preview.setText("썸네일 불러오는 중…")
            request_thumbs([asset_id])

    def apply_filters():
        model.query = search_edit.text() or ""
        model.category = category_combo.currentData() or ""
        model.sort = sort_combo.currentData() or "relevance"
        assets = model.results()[:120]
        state["assets"] = {str(a.get("id")): a for a in assets}
        result_list.clear()
        state["items"] = {}
        for asset in assets:
            summary = api.asset_summary(asset)
            item = QtWidgets.QListWidgetItem()
            item.setText("%s\n%s · %s tris" % (
                summary["title_ko"] or summary["title_en"], summary["category_ko"],
                format(summary["triangles"], ",")))
            item.setData(USER_ROLE, summary["id"])
            item.setToolTip("%s\n%s · %s · %s" % (
                summary["title_en"], summary["dims_text"], summary["license_id"], summary["id"]))
            icon = state["icons"].get(summary["id"])
            if icon is not None:
                item.setIcon(icon)
            item.setTextAlignment(ALIGN_HCENTER | ALIGN_TOP)
            result_list.addItem(item)
            state["items"][summary["id"]] = item
        count_label.setText("%d개 표시 (카탈로그 %d종 · %s·%s)" % (
            len(assets), model.count, model.source, model.fetched_at))
        if assets:
            result_list.setCurrentRow(0)
            show_detail(str(assets[0].get("id")))
        else:
            import_button.setEnabled(False)
            title_label.setText("검색 결과가 없습니다")
            meta_label.setText("")
            license_label.setText("")
            description.setPlainText("")
        request_thumbs([str(a.get("id")) for a in assets[:48]])

    def request_thumbs(ids):
        todo = [aid for aid in ids if aid and aid not in state["icons"] and aid not in state["pending"]]
        if not todo:
            return
        state["pending"].update(todo)

        def work(batch):
            for aid in batch:
                path = None
                try:
                    path = api.fetch_thumbnail(model.cache_dir, aid)
                except Exception:
                    path = None
                try:
                    signals.thumbReady.emit(aid, path or "")
                except Exception:
                    pass

        threading.Thread(target=work, args=(todo,), daemon=True).start()

    def on_thumb_ready(asset_id, path):
        state["pending"].discard(asset_id)
        if not path or not os.path.isfile(path):
            return
        pixmap = QtGui.QPixmap(path)
        if pixmap.isNull():
            return
        scaled = pixmap.scaled(150, 112, KEEP_ASPECT, SMOOTH)
        icon = QtGui.QIcon(scaled)
        state["icons"][asset_id] = icon
        item = state["items"].get(asset_id)
        if item is not None:
            item.setIcon(icon)
        if model.selected_id == asset_id:
            preview.setPixmap(QtGui.QPixmap(path).scaled(340, 230, KEEP_ASPECT, SMOOTH))

    def on_selection_changed():
        items = result_list.selectedItems()
        if items:
            asset_id = str(items[0].data(USER_ROLE))
            show_detail(asset_id)

    def start_import():
        summary = current_summary()
        if not summary:
            return
        import_button.setEnabled(False)
        status_bar.showMessage("3DFreeland: %s 다운로드·임포트 중…" % summary["title"])
        options = {
            "align": align_box.isChecked(),
            "format": format_combo.currentData() or "auto",
            "place": place_box.isChecked(),
        }

        def work():
            def progress(received, total):
                try:
                    signals.importProgress.emit(int(received), int(total))
                except Exception:
                    pass
            try:
                result = importer.import_asset(
                    state["assets"].get(summary["id"]) or summary,
                    cache_dir=model.cache_dir,
                    align_to_floor=options["align"],
                    prefer_format=options["format"],
                    place_in_level=options["place"],
                    progress=progress, log=_log)
                signals.importDone.emit({"ok": True, "text": importer.describe_result(result),
                                         "result": result})
            except Exception as exc:
                signals.importDone.emit({"ok": False, "text": "%s: %s" % (type(exc).__name__, exc)})

        state["import_thread"] = threading.Thread(target=work, daemon=True)
        state["import_thread"].start()

    def on_import_progress(received, total):
        if total:
            status_bar.showMessage("3DFreeland: 다운로드 %s / %s (%d%%)" % (
                api.format_bytes(received), api.format_bytes(total), int(received * 100 / total)))
        else:
            status_bar.showMessage("3DFreeland: 다운로드 %s" % api.format_bytes(received))

    def on_import_done(payload):
        import_button.setEnabled(True)
        if payload.get("ok"):
            status_bar.showMessage("3DFreeland: 임포트 완료 — %s" % payload.get("result", {}).get("title", ""))
            QtWidgets.QMessageBox.information(window, "3DFreeland 임포트 완료", payload.get("text", ""))
        else:
            status_bar.showMessage("3DFreeland: 임포트 실패")
            QtWidgets.QMessageBox.warning(window, "3DFreeland 임포트 실패", payload.get("text", ""))

    def refresh_catalog():
        status_bar.showMessage("3DFreeland: 카탈로그 새로고침 중…")

        def work():
            try:
                info = model.load(force_refresh=True)
                signals.refreshDone.emit({
                    "ok": True,
                    "text": "카탈로그 %d종 갱신 (%s)" % (info["count"], info["source"]),
                })
            except Exception as exc:
                signals.refreshDone.emit({"ok": False, "text": "%s: %s" % (type(exc).__name__, exc)})

        threading.Thread(target=work, daemon=True).start()

    def on_refresh_done(payload):
        rebuild_categories()
        apply_filters()
        status_bar.showMessage("3DFreeland: " + payload.get("text", ""))

    def copy_attribution():
        summary = current_summary()
        if not summary:
            return
        text = api.attribution_text(summary)
        try:
            QtWidgets.QApplication.clipboard().setText(text)
            status_bar.showMessage("출처 문구를 클립보드에 복사했습니다.")
        except Exception:
            pass

    def open_page():
        summary = current_summary()
        if not summary:
            return
        try:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl(summary["source_url"]))
        except Exception:
            try:
                webbrowser.open(summary["source_url"])
            except Exception:
                pass

    def rebuild_categories():
        current = category_combo.currentData()
        category_combo.blockSignals(True)
        category_combo.clear()
        category_combo.addItem("전체 분류 (%d)" % model.count, "")
        for cat in model.categories():
            category_combo.addItem("%s · %s (%d)" % (cat["ko"], cat["en"], cat["count"]), cat["id"])
        index = category_combo.findData(current or "")
        category_combo.setCurrentIndex(index if index >= 0 else 0)
        category_combo.blockSignals(False)

    search_edit.textChanged.connect(lambda _text: search_timer.start())
    search_timer.timeout.connect(apply_filters)
    category_combo.currentIndexChanged.connect(lambda _i: apply_filters())
    sort_combo.currentIndexChanged.connect(lambda _i: apply_filters())
    result_list.currentItemChanged.connect(lambda _cur, _prev: on_selection_changed())
    import_button.clicked.connect(start_import)
    page_button.clicked.connect(open_page)
    copy_button.clicked.connect(copy_attribution)
    refresh_button.clicked.connect(refresh_catalog)
    signals.thumbReady.connect(on_thumb_ready)
    signals.importProgress.connect(on_import_progress)
    signals.importDone.connect(on_import_done)
    signals.refreshDone.connect(on_refresh_done)

    def pump():
        try:
            if state.get("closed"):
                return False
            if not state.get("shown"):
                window.show()
                window.raise_()
                window.activateWindow()
                rebuild_categories()
                apply_filters()
                state["shown"] = True
                status_bar.showMessage("3DFreeland Asset Browser — Tools > 3DFreeland Asset Browser")
                return True
            QtWidgets.QApplication.processEvents()
            return True
        except Exception:
            return False

    close_filter = _CloseFilter(lambda: state.__setitem__("closed", True))
    window.installEventFilter(close_filter)
    _UI_PUMPS.append(pump)
    _QT_STATE = {"window": window, "state": state, "signals": signals, "pump": pump,
                 "close_filter": close_filter}
    try:
        window.show()
        state["shown"] = True
        rebuild_categories()
        apply_filters()
    except Exception:
        pass
    return window


# ---------------------------------------------------------------------------
#  Back-end 2: Tkinter window (no thumbnails — Qt/Web show images)
# ---------------------------------------------------------------------------
def open_tk_browser(model):
    try:
        import tkinter as tk
        from tkinter import ttk
    except Exception:
        return None
    global _TK_STATE
    if _TK_STATE is not None:
        try:
            if _TK_STATE["root"].winfo_exists():
                _TK_STATE["root"].lift()
                return _TK_STATE["root"]
        except Exception:
            pass
    try:
        root = tk.Tk()
    except Exception:
        return None
    root.title("3DFreeland Asset Browser — Unreal Engine")
    root.geometry("1040x680")

    frame = ttk.Frame(root, padding=6)
    frame.pack(fill="both", expand=True)

    top = ttk.Frame(frame)
    top.pack(fill="x")
    query_var = tk.StringVar()
    query_entry = ttk.Entry(top, textvariable=query_var, width=36)
    query_entry.pack(side="left", padx=(0, 6))
    category_box = ttk.Combobox(top, state="readonly", width=22)
    category_box.pack(side="left", padx=(0, 6))
    sort_box = ttk.Combobox(top, state="readonly", width=16,
                            values=[api.SORT_LABELS[m] for m in api.SORT_MODES])
    sort_box.current(0)
    sort_box.pack(side="left", padx=(0, 6))
    ttk.Button(top, text="새로고침", command=lambda: _tk_refresh()).pack(side="left")

    body = ttk.Frame(frame)
    body.pack(fill="both", expand=True, pady=(6, 0))
    result_box = tk.Listbox(body, width=46, exportselection=False)
    result_box.pack(side="left", fill="both", expand=False)
    side = ttk.Frame(body)
    side.pack(side="left", fill="both", expand=True, padx=(6, 0))
    detail = tk.Text(side, wrap="word", height=22)
    detail.pack(fill="both", expand=True)

    options = ttk.Frame(side)
    options.pack(fill="x", pady=(4, 0))
    align_var = tk.BooleanVar(value=True)
    place_var = tk.BooleanVar(value=True)
    ttk.Checkbutton(options, text="바닥 z=0 정렬", variable=align_var).pack(side="left")
    ttk.Checkbutton(options, text="레벨에 배치", variable=place_var).pack(side="left", padx=6)
    import_button = ttk.Button(options, text="⬇ 원클릭 임포트", command=lambda: _tk_import())
    import_button.pack(side="right")
    status_var = tk.StringVar(value="3DFreeland 준비 중…")
    ttk.Label(frame, textvariable=status_var).pack(fill="x", pady=(4, 0))

    state_tk = {"assets": [], "categories": [], "busy": False, "pending_import": None}

    def rebuild_categories():
        cats = model.categories()
        state_tk["categories"] = [""] + [c["id"] for c in cats]
        category_box["values"] = ["전체 분류 (%d)" % model.count] + [
            "%s (%d)" % (c["ko"], c["count"]) for c in cats]
        category_box.current(0)

    def apply_filters(*_args):
        sort_index = max(0, sort_box.current())
        model.set_sort(api.SORT_MODES[sort_index])
        category = ""
        idx = category_box.current()
        if idx > 0 and idx < len(state_tk["categories"]):
            category = state_tk["categories"][idx]
        assets = model.set_query(query_var.get())
        assets = model.set_category(category)
        assets = assets[:200]
        state_tk["assets"] = assets
        result_box.delete(0, "end")
        for asset in assets:
            summary = api.asset_summary(asset)
            result_box.insert("end", "%s · %s · %s tris" % (
                summary["title_ko"] or summary["title_en"], summary["category_ko"],
                format(summary["triangles"], ",")))
        if assets:
            result_box.selection_set(0)
            show_detail(0)
        status_var.set("%d개 표시 · 카탈로그 %d종 (%s)" % (len(assets), model.count, model.source))

    def show_detail(index=None):
        selection = result_box.curselection()
        if selection:
            index = selection[0]
        if index is None or index >= len(state_tk["assets"]):
            return
        asset = state_tk["assets"][index]
        detail.delete("1.0", "end")
        detail.insert("1.0", model.detail_text(str(asset.get("id"))))

    def _tk_refresh():
        status_var.set("카탈로그 새로고침 중…")
        try:
            model.load(force_refresh=True)
            rebuild_categories()
            apply_filters()
        except Exception as exc:
            status_var.set("새로고침 실패: %s" % exc)

    def _tk_import():
        selection = result_box.curselection()
        if not selection or selection[0] >= len(state_tk["assets"]):
            return
        asset = state_tk["assets"][selection[0]]
        state_tk["pending_import"] = {
            "asset": asset,
            "align": align_var.get(),
            "place": place_var.get(),
        }
        status_var.set("3DFreeland: %s 임포트 준비…" % api.asset_summary(asset)["title"])

    def pump_tk():
        try:
            if state_tk["pending_import"] is not None and not state_tk["busy"]:
                job = state_tk["pending_import"]
                state_tk["pending_import"] = None
                state_tk["busy"] = True
                status_var.set("3DFreeland: 다운로드·임포트 중… (에디터가 잠시 멈춥니다)")
                root.update()
                try:
                    result = importer.import_asset(
                        job["asset"], cache_dir=model.cache_dir,
                        align_to_floor=job["align"], place_in_level=job["place"], log=_log)
                    status_var.set("임포트 완료 — %s" % result.get("title", ""))
                    detail.insert("end", "\n\n[임포트 완료]\n" + importer.describe_result(result))
                except Exception as exc:
                    status_var.set("임포트 실패: %s: %s" % (type(exc).__name__, exc))
                state_tk["busy"] = False
            if not root.winfo_exists():
                return False
            root.update()
            return True
        except Exception:
            return False

    query_entry.bind("<Return>", apply_filters)
    category_box.bind("<<ComboboxSelected>>", apply_filters)
    sort_box.bind("<<ComboboxSelected>>", apply_filters)
    result_box.bind("<<ListboxSelect>>", lambda _e: show_detail())
    rebuild_categories()
    apply_filters()
    _UI_PUMPS.append(pump_tk)
    _TK_STATE = {"root": root, "pump": pump_tk}
    return root


# ---------------------------------------------------------------------------
#  Back-end 3: local Web UI (127.0.0.1 HTTP server, stdlib only)
# ---------------------------------------------------------------------------
WEB_UI_HTML = r"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>3DFreeland Asset Browser — Unreal Engine</title>
<style>
:root { --bg:#0e1218; --panel:#161c26; --panel2:#1d2532; --line:#2a3545; --text:#e8eef7;
        --muted:#93a1b5; --accent:#4da3ff; --good:#7fd39a; --warn:#f0b46a; }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--text);
       font-family: "Segoe UI", "Malgun Gothic", "Apple SD Gothic Neo", system-ui, sans-serif; font-size:14px; }
header { display:flex; align-items:center; gap:14px; padding:10px 16px; background:#101620;
         border-bottom:1px solid var(--line); position:sticky; top:0; z-index:5; }
.brand { font-weight:700; font-size:16px; letter-spacing:.2px; }
.brand span { color:var(--muted); font-weight:400; font-size:12px; margin-left:6px; }
.brand b { color:var(--accent); }
.catalog { margin-left:auto; color:var(--muted); font-size:12px; }
main { display:grid; grid-template-columns: 250px minmax(0,1fr) 360px; gap:12px; padding:12px;
       height: calc(100vh - 46px); }
aside, section { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:12px;
                 min-height:0; overflow:auto; }
label { display:block; color:var(--muted); font-size:12px; margin:10px 0 4px; }
input, select, button, textarea { font:inherit; }
input[type=search], select { width:100%; background:var(--panel2); color:var(--text);
       border:1px solid var(--line); border-radius:8px; padding:8px 10px; outline:none; }
input[type=search]:focus, select:focus { border-color:var(--accent); }
button { background:var(--panel2); color:var(--text); border:1px solid var(--line); border-radius:8px;
         padding:8px 12px; cursor:pointer; }
button:hover { border-color:var(--accent); }
button.primary { background:var(--accent); border-color:var(--accent); color:#06121f; font-weight:700; width:100%; padding:11px; }
button.primary:disabled { opacity:.5; cursor:default; }
button.small { padding:5px 9px; font-size:12px; }
.hint { color:var(--muted); font-size:12px; line-height:1.55; margin-top:12px; }
#count { color:var(--muted); font-size:12px; margin-bottom:8px; }
.grid { display:grid; grid-template-columns: repeat(auto-fill, minmax(168px, 1fr)); gap:10px; }
.card { background:var(--panel2); border:1px solid var(--line); border-radius:10px; overflow:hidden;
        cursor:pointer; display:flex; flex-direction:column; transition:border-color .1s, transform .1s; }
.card:hover { border-color:#3f5a7a; transform:translateY(-1px); }
.card.active { border-color:var(--accent); box-shadow:0 0 0 1px var(--accent) inset; }
.card .thumb { aspect-ratio: 4 / 3; background:#0b0f15; display:flex; align-items:center; justify-content:center; }
.card .thumb img { width:100%; height:100%; object-fit:contain; display:block; }
.card .meta { padding:7px 9px 9px; }
.card .t { font-size:12.5px; font-weight:600; line-height:1.3; min-height:32px; }
.card .s { color:var(--muted); font-size:11px; margin-top:4px; }
#detail { display:flex; flex-direction:column; gap:8px; }
#detail .big { background:#0b0f15; border-radius:8px; min-height:210px; display:flex; align-items:center; justify-content:center; }
#detail .big img { max-width:100%; max-height:250px; }
#detail h2 { margin:6px 0 0; font-size:16px; line-height:1.35; }
#detail .en { color:var(--muted); font-size:12.5px; }
.kv { display:grid; grid-template-columns: 84px 1fr; gap:4px 8px; font-size:12.5px; margin-top:6px; }
.kv .k { color:var(--muted); }
.lic { background:#12211a; border:1px solid #21402f; color:#b9e6c7; border-radius:8px; padding:8px 10px;
       font-size:12px; line-height:1.5; word-break:break-word; }
.desc { color:#a9b6c8; font-size:12.5px; line-height:1.6; white-space:pre-wrap; max-height:150px; overflow:auto; }
.row { display:flex; gap:8px; align-items:center; }
.row > * { flex:1; }
.row label { margin:0; display:flex; align-items:center; gap:5px; color:var(--muted); font-size:12px; }
.status { color:var(--muted); font-size:12px; min-height:16px; white-space:pre-wrap; }
.status.ok { color:var(--good); }
.status.err { color:#ff8d8d; }
.empty { color:var(--muted); text-align:center; padding:40px 10px; grid-column:1/-1; }
@media (max-width: 1050px) { main { grid-template-columns: 1fr; height:auto; } }
</style>
</head>
<body>
<header>
  <div class="brand"><b>◆ 3DFreeland</b> Asset Browser <span>Unreal Engine · v__VERSION__</span></div>
  <div class="catalog" id="catalogInfo">카탈로그 불러오는 중…</div>
</header>
<main>
  <aside>
    <label for="q">검색 (한/영 · 여러 단어 AND)</label>
    <input id="q" type="search" placeholder="소파, sofa, CNC, 와인…" autocomplete="off">
    <label for="category">분류</label>
    <select id="category"></select>
    <label for="sort">정렬</label>
    <select id="sort">
      <option value="relevance">관련도순</option>
      <option value="triangles_asc">삼각형 적은 순</option>
      <option value="triangles_desc">삼각형 많은 순</option>
      <option value="name">이름순</option>
      <option value="quality">품질 점수순</option>
      <option value="newest">최신순</option>
    </select>
    <div style="margin-top:12px"><button id="refresh" style="width:100%">↻ 카탈로그 새로고침</button></div>
    <div class="hint">
      에셋을 클릭하면 오른쪽에 썸네일·삼각형·크기(m)·CC BY 4.0 라이선스가 표시됩니다.<br><br>
      <b>원클릭 임포트</b>는 GLB를 내려받아 SHA-256 검증 후 <code>/Game/3DFreeland/&lt;id&gt;/</code>에
      임포트하고 현재 레벨에 바닥 z=0으로 배치합니다. GLB 임포트가 실패하면 FBX → OBJ 순으로 자동 폴백합니다.
    </div>
  </aside>
  <section>
    <div id="count"></div>
    <div id="grid" class="grid"></div>
  </section>
  <aside id="detail">
    <div class="empty">에셋을 선택하세요</div>
  </aside>
</main>
<script>
const TOKEN = "__TOKEN__";
const API = "/" + TOKEN;
const state = { items: [], selected: null, timer: null, poll: null, importingId: null };

function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function fmt(n) { return Number(n || 0).toLocaleString("ko-KR"); }
function bytes(n) {
  n = Number(n || 0);
  if (n >= 1048576) return (n / 1048576).toFixed(1) + " MB";
  if (n >= 1024) return (n / 1024).toFixed(1) + " KB";
  return n + " B";
}
async function apiGet(path) {
  const res = await fetch(API + path, { cache: "no-store" });
  if (!res.ok) throw new Error("HTTP " + res.status);
  return res.json();
}
async function apiPost(path, body) {
  const res = await fetch(API + path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-DFreeland-Token": TOKEN },
    body: JSON.stringify(body || {})
  });
  if (!res.ok) throw new Error("HTTP " + res.status);
  return res.json();
}

async function loadCategories() {
  const data = await apiGet("/api/categories");
  const sel = document.getElementById("category");
  sel.innerHTML = '<option value="">전체 분류 (' + fmt(data.total) + ')</option>' +
    data.categories.map(c => `<option value="${esc(c.id)}">${esc(c.ko)} · ${esc(c.en)} (${fmt(c.count)})</option>`).join("");
}

async function search() {
  const q = document.getElementById("q").value.trim();
  const category = document.getElementById("category").value;
  const sort = document.getElementById("sort").value;
  const params = new URLSearchParams({ q, category, sort, limit: "160" });
  try {
    const data = await apiGet("/api/search?" + params.toString());
    state.items = data.items;
    document.getElementById("count").textContent =
      `${fmt(data.count)}개 표시${data.total > data.count ? " (전체 " + fmt(data.total) + "건 중)" : ""} · 카탈로그 ${fmt(data.catalog.count)}종 (${data.catalog.source})`;
    document.getElementById("catalogInfo").textContent =
      `카탈로그 ${fmt(data.catalog.count)}종 · ${data.catalog.source} · ${data.catalog.fetched_at || ""}`;
    renderGrid();
  } catch (err) {
    document.getElementById("grid").innerHTML = `<div class="empty">검색 실패: ${esc(err.message)}</div>`;
  }
}

function renderGrid() {
  const grid = document.getElementById("grid");
  if (!state.items.length) {
    grid.innerHTML = '<div class="empty">검색 결과가 없습니다. 다른 키워드를 입력해 보세요.</div>';
    return;
  }
  grid.innerHTML = state.items.map(a => `
    <div class="card ${state.selected === a.id ? "active" : ""}" data-id="${esc(a.id)}">
      <div class="thumb"><img loading="lazy" src="${API}/api/thumb?id=${encodeURIComponent(a.id)}" alt=""></div>
      <div class="meta">
        <div class="t">${esc(a.title_ko || a.title_en || a.id)}</div>
        <div class="s">${esc(a.category_ko)} · ${fmt(a.triangles)} tris · ${esc(a.dims_text)}</div>
      </div>
    </div>`).join("");
  grid.querySelectorAll(".card").forEach(card => card.addEventListener("click", () => selectAsset(card.dataset.id)));
}

function selectAsset(id) {
  state.selected = id;
  document.querySelectorAll(".card").forEach(c => c.classList.toggle("active", c.dataset.id === id));
  const a = state.items.find(x => x.id === id);
  if (!a) return;
  const detail = document.getElementById("detail");
  detail.innerHTML = `
    <div class="big"><img src="${API}/api/thumb?id=${encodeURIComponent(a.id)}" alt=""></div>
    <h2>${esc(a.title_ko || a.id)}</h2>
    <div class="en">${esc(a.title_en || "")}</div>
    <div class="kv">
      <div class="k">분류</div><div>${esc(a.category_ko)} (${esc(a.category_en)})</div>
      <div class="k">삼각형</div><div>${fmt(a.triangles)} tris · 메시 ${fmt(a.meshes)} · 재질 ${fmt(a.materials)}</div>
      <div class="k">크기</div><div>${esc(a.dims_text)}</div>
      <div class="k">텍스처</div><div>${esc(a.texture_resolution || "-")} · ${fmt(a.texture_sets_count)}세트</div>
      <div class="k">포맷</div><div>${esc((a.formats || []).join(", "))}</div>
      <div class="k">품질 점수</div><div>${fmt(a.quality_score)} / 100</div>
      <div class="k">에셋 ID</div><div><code>${esc(a.id)}</code></div>
    </div>
    <div class="lic"><b>${esc(a.license_id)}</b> — 상업 이용·개작·재배포 가능, 출처 표시 필요<br>
      ${esc(a.attribution_text || "")}</div>
    <div class="desc">${esc(a.description_ko || a.description_en || "")}</div>
    <div class="row">
      <select id="fmt" title="임포트 형식">
        <option value="auto">자동 (GLB → FBX → OBJ)</option>
        <option value="glb">GLB (Interchange)</option>
        <option value="fbx">FBX</option>
        <option value="obj">OBJ + MTL</option>
      </select>
      <label><input type="checkbox" id="align" checked> 바닥 z=0 정렬</label>
      <label><input type="checkbox" id="place" checked> 레벨에 배치</label>
    </div>
    <button class="primary" id="importBtn">⬇ 원클릭 임포트 (레벨에 배치)</button>
    <div class="row">
      <button class="small" id="pageBtn">에셋 페이지</button>
      <button class="small" id="copyBtn">출처 문구 복사</button>
    </div>
    <div class="status" id="importStatus"></div>`;

  document.getElementById("importBtn").addEventListener("click", () => startImport(a));
  document.getElementById("pageBtn").addEventListener("click", () => window.open(a.page_url, "_blank", "noopener"));
  document.getElementById("copyBtn").addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(a.attribution_text || ""); setStatus("출처 문구를 복사했습니다.", "ok"); }
    catch (e) { setStatus("클립보드 복사 실패 — 아래 출처 문구를 직접 선택하세요.", "err"); }
  });
}

function setStatus(text, cls) {
  const el = document.getElementById("importStatus");
  if (!el) return;
  el.textContent = text;
  el.className = "status " + (cls || "");
}

async function startImport(asset) {
  const btn = document.getElementById("importBtn");
  btn.disabled = true;
  state.importingId = asset.id;
  setStatus("임포트 요청을 Unreal Editor에 전달했습니다…");
  try {
    const body = {
      id: asset.id,
      format: document.getElementById("fmt").value,
      align: document.getElementById("align").checked,
      place: document.getElementById("place").checked
    };
    await apiPost("/api/import", body);
    pollStatus();
  } catch (err) {
    btn.disabled = false;
    setStatus("요청 실패: " + err.message, "err");
  }
}

function pollStatus() {
  if (state.poll) clearInterval(state.poll);
  state.poll = setInterval(async () => {
    try {
      const st = await apiGet("/api/status");
      if (st.busy || st.pending) {
        setStatus("Unreal Editor가 다운로드·임포트 중입니다… (에디터가 잠시 멈출 수 있습니다)");
        return;
      }
      clearInterval(state.poll); state.poll = null;
      const btn = document.getElementById("importBtn");
      if (btn) btn.disabled = false;
      if (st.last && st.last.asset_id === state.importingId) {
        setStatus((st.last.ok ? "완료: " : "실패: ") + st.last.text, st.last.ok ? "ok" : "err");
      }
    } catch (e) { /* keep polling */ }
  }, 700);
}

document.getElementById("q").addEventListener("input", () => {
  if (state.timer) clearTimeout(state.timer);
  state.timer = setTimeout(search, 200);
});
document.getElementById("category").addEventListener("change", search);
document.getElementById("sort").addEventListener("change", search);
document.getElementById("refresh").addEventListener("click", async () => {
  const info = document.getElementById("catalogInfo");
  info.textContent = "카탈로그 새로고침 중…";
  try {
    const res = await apiPost("/api/refresh", {});
    info.textContent = `카탈로그 ${res.count}종 갱신 (${res.source})`;
    await loadCategories();
    await search();
  } catch (e) { info.textContent = "새로고침 실패: " + e.message; }
});

(async function init() {
  try { await loadCategories(); } catch (e) { /* noop */ }
  await search();
})();
</script>
</body>
</html>
"""


def render_web_ui(token):
    return WEB_UI_HTML.replace("__TOKEN__", str(token)).replace("__VERSION__", PLUGIN_VERSION)


def _make_handler(model, queue, token):
    prefix = "/" + str(token)

    class Handler(BaseHTTPRequestHandler):
        server_version = "DFreelandAssetBrowser/" + PLUGIN_VERSION
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):  # noqa: A003 - quiet server log
            return

        # -- small response helpers ----------------------------------------
        def _send(self, status, body, content_type):
            if isinstance(body, str):
                body = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            try:
                self.wfile.write(body)
            except Exception:
                pass

        def _json(self, payload, status=200):
            self._send(status, json.dumps(payload, ensure_ascii=False, default=str),
                       "application/json; charset=utf-8")

        def _route(self):
            parsed = urlsplit(self.path)
            path = parsed.path
            if not path.startswith(prefix):
                self._json({"ok": False, "error": "invalid token"}, 403)
                return None, {}
            rest = path[len(prefix):] or "/"
            return rest, parse_qs(parsed.query)

        def do_GET(self):  # noqa: N802
            rest, query = self._route()
            if rest is None:
                return
            try:
                if rest in ("/", "/index.html"):
                    self._send(200, render_web_ui(token), "text/html; charset=utf-8")
                elif rest == "/api/categories":
                    categories = model.categories()
                    total = sum(_int(c.get("count")) for c in categories) or model.count
                    self._json({"categories": categories, "total": model.count or total})
                elif rest == "/api/search":
                    q = (query.get("q") or [""])[0]
                    category = (query.get("category") or [""])[0]
                    sort = (query.get("sort") or ["relevance"])[0]
                    limit = _int((query.get("limit") or ["120"])[0], 120)
                    if limit <= 0 or limit > 500:
                        limit = 120
                    matched = api.search_assets(model.catalog, q, category, sort, 0)
                    items = [api.asset_summary(a) for a in matched[:limit]]
                    for item in items:
                        item["attribution_text"] = api.attribution_text(item)
                    self._json({
                        "count": len(items), "total": len(matched), "items": items,
                        "catalog": {"count": model.count, "source": model.source,
                                    "fetched_at": model.fetched_at},
                    })
                elif rest == "/api/asset":
                    asset_id = (query.get("id") or [""])[0]
                    summary = api.asset_summary(api.find_asset(model.catalog, asset_id))
                    if not summary:
                        self._json({"ok": False, "error": "asset not found"}, 404)
                        return
                    summary["attribution_text"] = api.attribution_text(summary)
                    self._json(summary)
                elif rest == "/api/thumb":
                    asset_id = (query.get("id") or [""])[0]
                    path = None
                    try:
                        path = api.fetch_thumbnail(model.cache_dir, asset_id)
                    except Exception:
                        path = None
                    if not path or not os.path.isfile(path):
                        self._send(404, b"", "image/jpeg")
                        return
                    with open(path, "rb") as handle:
                        data = handle.read()
                    self._send(200, data, "image/jpeg")
                elif rest == "/api/status":
                    status = queue.status()
                    self._json(status)
                else:
                    self._json({"ok": False, "error": "not found"}, 404)
            except Exception as exc:
                self._json({"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}, 500)

        def do_POST(self):  # noqa: N802
            rest, _query = self._route()
            if rest is None:
                return
            header_token = self.headers.get("X-DFreeland-Token", "")
            if header_token != token:
                self._json({"ok": False, "error": "invalid token header"}, 403)
                return
            length = _int(self.headers.get("Content-Length", "0"), 0)
            length = max(0, min(length, 1 << 20))
            raw = self.rfile.read(length) if length else b"{}"
            try:
                body = json.loads(raw.decode("utf-8") or "{}")
            except Exception:
                body = {}
            try:
                if rest == "/api/import":
                    asset_id = str(body.get("id", "")).strip()
                    if not asset_id or api.find_asset(model.catalog, asset_id) is None:
                        self._json({"ok": False, "error": "asset not found: %s" % asset_id}, 404)
                        return
                    fmt = str(body.get("format", "auto")).lower()
                    if fmt not in ("auto", "glb", "fbx", "obj"):
                        fmt = "auto"
                    options = {
                        "prefer_format": fmt,
                        "align_to_floor": bool(body.get("align", True)),
                        "place_in_level": bool(body.get("place", True)),
                    }
                    location = body.get("location")
                    if isinstance(location, (list, tuple)) and len(location) == 3:
                        try:
                            options["location"] = tuple(float(v) for v in location)
                        except Exception:
                            pass
                    queue.submit(asset_id, options)
                    self._json({"ok": True, "queued": True, "asset_id": asset_id,
                                "pending": queue.pending_count()}, 202)
                elif rest == "/api/refresh":
                    info = model.load(force_refresh=True)
                    self._json({"ok": True, "count": info["count"], "source": info["source"],
                                "fetched_at": info.get("fetched_at", "")})
                else:
                    self._json({"ok": False, "error": "not found"}, 404)
            except Exception as exc:
                self._json({"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}, 500)

    return Handler


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


class LocalAssetServer(object):
    """127.0.0.1-only HTTP server for the Web UI; token-protected path prefix."""

    def __init__(self, model, queue=None, host="127.0.0.1", port=WEB_DEFAULT_PORT, token=None):
        self.model = model
        self.queue = queue or _get_import_queue()
        self.host = host
        self.port = port
        self.token = token or os.urandom(8).hex()
        self.httpd = None
        self.thread = None
        self.url = ""

    def start(self):
        handler = _make_handler(self.model, self.queue, self.token)
        candidates = [self.port] if self.port else []
        if self.port:
            candidates += [self.port + offset for offset in range(1, 6)]
        candidates.append(0)
        last_error = None
        for port in candidates:
            try:
                httpd = ThreadingHTTPServer((self.host, int(port)), handler)
            except OSError as exc:
                last_error = exc
                continue
            httpd.daemon_threads = True
            self.httpd = httpd
            self.port = httpd.server_address[1]
            self.thread = threading.Thread(target=httpd.serve_forever,
                                           kwargs={"poll_interval": 0.25}, daemon=True)
            self.thread.start()
            self.url = "http://%s:%d/%s/" % (self.host, self.port, self.token)
            return self.url
        raise RuntimeError("로컬 웹 UI 서버를 열 수 없습니다: %s" % last_error)

    def stop(self):
        if self.httpd is not None:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:
                pass
        self.httpd = None
        return True

    @property
    def running(self):
        return self.httpd is not None


def _open_external_url(url):
    try:
        if webbrowser.open(url):
            return True
    except Exception:
        pass
    try:
        import unreal
        return bool(unreal.SystemLibrary.launch_url(url))
    except Exception:
        return False


def open_web_browser(model, port=WEB_DEFAULT_PORT, queue=None):
    """Start (or reuse) the local Web UI server and open it in the default browser."""
    global _WEB_SERVER, _ACTIVE_MODEL
    if _WEB_SERVER is not None and _WEB_SERVER.running:
        # reuse the running server (same token/port) with the freshly loaded catalog
        server_model = _WEB_SERVER.model
        server_model.catalog = model.catalog
        server_model.count = model.count
        server_model.source = model.source
        server_model.fetched_at = model.fetched_at
        if queue is not None:
            _WEB_SERVER.queue = queue
        _ACTIVE_MODEL = server_model
        url = _WEB_SERVER.url
    else:
        server = LocalAssetServer(model, queue=queue, port=port)
        url = server.start()
        _WEB_SERVER = server
        _ACTIVE_MODEL = model
    _open_external_url(url)
    return url


def stop_web_browser():
    global _WEB_SERVER
    if _WEB_SERVER is not None:
        _WEB_SERVER.stop()
        _WEB_SERVER = None
    return True


# ---------------------------------------------------------------------------
#  Entry point (menu: Tools > 3DFreeland Asset Browser)
# ---------------------------------------------------------------------------
def open_browser(cache_dir=None, offline_only=False, force_refresh=False, prefer=None,
                 web_port=WEB_DEFAULT_PORT, log=None):
    """Open the asset browser with the first available UI back-end.

    prefer: None (auto: qt -> tk -> web) | "qt" | "tk" | "web". Returns the back-end name.
    """
    global _ACTIVE_MODEL
    log = log or _log
    cache_dir = cache_dir or api.default_cache_dir()
    model = BrowserModel(cache_dir=cache_dir)
    try:
        info = model.load(offline_only=offline_only, force_refresh=force_refresh)
        log("catalog loaded: %d assets (%s · %s)" % (info["count"], info["source"], info["fetched_at"]))
        if info.get("error"):
            log("catalog network error, using cache: %s" % info["error"])
    except Exception as exc:
        log("catalog load failed: %s" % exc)
    _ACTIVE_MODEL = model

    backends = [prefer] if prefer else ["qt", "tk", "web"]
    for backend in backends:
        try:
            if backend == "qt":
                window = open_qt_browser(model)
                if window is not None:
                    status = ensure_editor_tick()
                    log("Qt Asset Browser opened (tick=%s)" % bool(status))
                    return "qt"
            elif backend == "tk":
                window = open_tk_browser(model)
                if window is not None:
                    ensure_editor_tick()
                    log("Tkinter Asset Browser opened")
                    return "tk"
            elif backend == "web":
                url = open_web_browser(model, port=web_port)
                if url:
                    ensure_editor_tick()
                    log("Web Asset Browser opened: %s" % url)
                    return "web"
        except Exception as exc:
            log("%s UI failed: %s: %s" % (backend, type(exc).__name__, exc))
    log("사용 가능한 UI 백엔드가 없습니다. CLI: py dfreeland_browser.py --search sofa")
    return ""


# ---------------------------------------------------------------------------
#  CLI
# ---------------------------------------------------------------------------
def _parse_location(text):
    if not text:
        return None
    parts = [p.strip() for p in str(text).replace(";", ",").split(",")]
    if len(parts) != 3:
        raise ValueError("--location 은 'x,y,z' 형식의 cm 좌표여야 합니다: %s" % text)
    return tuple(float(p) for p in parts)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="dfreeland_browser",
        description="3DFreeland Asset Browser for Unreal Engine 5.x — search & one-click import")
    parser.add_argument("--search", "-q", default="", help="keyword search (Korean/English)")
    parser.add_argument("--category", default="", help="category id/ko/en")
    parser.add_argument("--sort", default="relevance", choices=list(api.SORT_MODES))
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--json", action="store_true", help="print JSON summaries")
    parser.add_argument("--id", default="", help="show one asset")
    parser.add_argument("--categories", action="store_true", help="list categories")
    parser.add_argument("--import", dest="import_id", default="", help="import an asset id (editor only)")
    parser.add_argument("--format", dest="prefer_format", default="auto", choices=["auto", "glb", "fbx", "obj"])
    parser.add_argument("--location", default="", help="target x,y,z in cm")
    parser.add_argument("--no-align", action="store_true")
    parser.add_argument("--no-place", action="store_true")
    parser.add_argument("--open", action="store_true", help="open the editor UI (qt -> tk -> web)")
    parser.add_argument("--backend", default="", choices=["", "qt", "tk", "web"])
    parser.add_argument("--port", type=int, default=WEB_DEFAULT_PORT)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--cache-dir", default=None)
    parser.add_argument("--version", action="store_true")
    args = parser.parse_args(argv)

    if args.version:
        print("3DFreeland Asset Browser (Unreal Engine) v%s" % PLUGIN_VERSION)
        return 0
    cache_dir = args.cache_dir or api.default_cache_dir()

    if args.open and not args.import_id:
        backend = open_browser(cache_dir=cache_dir, offline_only=args.offline,
                               force_refresh=args.refresh, prefer=args.backend or None,
                               web_port=args.port, log=print)
        print("backend: %s" % (backend or "none"))
        if backend == "web" and not importer.unreal_available():
            print("웹 UI 서버 실행 중 — 종료하려면 Ctrl+C (임포트 버튼은 Unreal Editor 안에서만 동작합니다)")
            try:
                while True:
                    time.sleep(0.5)
            except KeyboardInterrupt:
                stop_web_browser()
        return 0 if backend else 1

    model = BrowserModel(cache_dir=cache_dir)
    try:
        info = model.load(offline_only=args.offline, force_refresh=args.refresh)
    except Exception as exc:
        print("catalog error: %s" % exc, file=sys.stderr)
        return 2
    if info.get("error"):
        print("catalog warning: %s (cache %s)" % (info["error"], info.get("fetched_at", "")), file=sys.stderr)

    if args.categories:
        for cat in model.categories():
            print("%-20s %-14s %d" % (cat["id"], cat["ko"], cat["count"]))
        return 0

    if args.import_id:
        try:
            location = _parse_location(args.location)
            result = importer.import_asset_by_id(
                args.import_id, cache_dir=cache_dir, catalog=model.catalog,
                target_location=location, align_to_floor=not args.no_align,
                prefer_format=args.prefer_format, place_in_level=not args.no_place,
                log=print)
        except Exception as exc:
            print("import failed: %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
            return 1
        print(importer.describe_result(result))
        return 0

    if args.id:
        summary = api.asset_summary(api.find_asset(model.catalog, args.id))
        assets = [api.find_asset(model.catalog, args.id)] if summary else []
    else:
        assets = api.search_assets(model.catalog, args.search, args.category, args.sort, args.limit)

    if args.json:
        payload = []
        for asset in assets:
            summary = api.asset_summary(asset)
            summary["attribution_text"] = api.attribution_text(summary)
            payload.append(summary)
        print(json.dumps(payload, ensure_ascii=False, indent=1))
        return 0

    print("catalog: %d assets (%s · %s)" % (model.count, model.source, model.fetched_at))
    for asset in assets:
        s = api.asset_summary(asset)
        print("- %s | %s | %s | %s tris | %s | %s" % (
            s["id"], s["title_ko"], s["category_ko"], format(s["triangles"], ","),
            s["dims_text"], s["license_id"]))
    print("%d / %d" % (len(assets), model.count))
    return 0


if __name__ == "__main__":
    sys.exit(main())
