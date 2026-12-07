#!/usr/bin/env python3
"""A distraction-free Markdown viewer: one window, the rendered text, nothing else.

Usage: md_view.py [FILE.md]

The page reloads whenever the file (or style.css) is saved.
Keys: Ctrl+O open, F5 reload, Ctrl+= / Ctrl+- / Ctrl+0 zoom, Ctrl+W or Ctrl+Q close.
"""

import html
import sys
from pathlib import Path

from markdown_it import MarkdownIt
from PySide6.QtCore import QFileSystemWatcher, QSettings, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QFileDialog

CSS_FILE = Path(__file__).resolve().with_name('style.css')
MARKDOWN = MarkdownIt('commonmark').enable(['table', 'strikethrough'])


def render(md_file: Path) -> str:
    try:
        body = MARKDOWN.render(md_file.read_text(encoding='utf-8'))
    except OSError as e:
        body = f'<p>Cannot read {html.escape(str(md_file))}: {html.escape(e.strerror or str(e))}</p>'
    css = CSS_FILE.read_text(encoding='utf-8') if CSS_FILE.exists() else ''
    return (f'<!DOCTYPE html><html><head><meta charset="utf-8">'
            f'<title>{html.escape(md_file.name)}</title><style>{css}</style></head>'
            f'<body><div class="article">{body}</div></body></html>')


class Page(QWebEnginePage):
    """Opens clicked links outside the viewer, except links to other Markdown files."""

    def __init__(self, viewer):
        super().__init__(viewer)
        self.viewer = viewer

    def acceptNavigationRequest(self, url, nav_type, is_main_frame):
        if nav_type != QWebEnginePage.NavigationType.NavigationTypeLinkClicked:
            return True
        if url.adjusted(QUrl.UrlFormattingOption.RemoveFragment) == self.viewer.file_url():
            return True  # an anchor in this document
        if url.isLocalFile() and url.toLocalFile().lower().endswith(('.md', '.markdown')):
            self.viewer.open(Path(url.toLocalFile()))
        else:
            QDesktopServices.openUrl(url)
        return False


class Viewer(QWebEngineView):
    def __init__(self):
        super().__init__()
        self.file: Path | None = None
        self.scroll_y = 0

        self.setPage(Page(self))
        self.page().setBackgroundColor(QColor('#212529'))  # no white flash
        self.loadFinished.connect(self.restore_scroll)

        self.watcher = QFileSystemWatcher(self)
        self.watcher.fileChanged.connect(lambda _: self.reload_timer.start())
        # Editors often save by deleting and recreating the file, which fires
        # several events and drops the watch; wait a moment, then reload once.
        self.reload_timer = QTimer(self, singleShot=True, interval=150)
        self.reload_timer.timeout.connect(self.reload_file)

        for keys, action in [
            (QKeySequence.StandardKey.Open, self.open_dialog),
            (QKeySequence.StandardKey.Refresh, self.reload_file),
            (QKeySequence.StandardKey.ZoomIn, lambda: self.zoom(0.1)),
            ('Ctrl+=', lambda: self.zoom(0.1)),
            (QKeySequence.StandardKey.ZoomOut, lambda: self.zoom(-0.1)),
            ('Ctrl+0', lambda: self.setZoomFactor(1.0)),
            (QKeySequence.StandardKey.Close, self.close),
            (QKeySequence.StandardKey.Quit, self.close),
        ]:
            QShortcut(QKeySequence(keys), self, action)

        self.settings = QSettings('md-view', 'md-view')
        geometry = self.settings.value('geometry')
        if geometry is None or not self.restoreGeometry(geometry):
            self.resize(900, 1000)
        self.setZoomFactor(float(self.settings.value('zoom', 1.0)))

    def file_url(self) -> QUrl:
        return QUrl.fromLocalFile(str(self.file)) if self.file else QUrl()

    def open(self, md_file: Path):
        self.file = md_file.resolve()
        self.scroll_y = 0
        self.setWindowTitle(self.file.name)
        self.show_file()

    def open_dialog(self):
        start = str(self.file.parent) if self.file else str(Path.cwd())
        name, _ = QFileDialog.getOpenFileName(
            self, 'Open Markdown file', start, 'Markdown (*.md *.markdown);;All files (*)')
        if name:
            self.open(Path(name))

    def reload_file(self):
        if self.file:
            self.page().runJavaScript('window.scrollY', 0, self.keep_scroll_and_show)

    def keep_scroll_and_show(self, scroll_y):
        self.scroll_y = scroll_y or 0
        self.show_file()

    def show_file(self):
        # The base URL is the file itself: relative images and links work, and
        # "#anchor" links stay in the document.
        self.setHtml(render(self.file), self.file_url())
        if self.watcher.files():
            self.watcher.removePaths(self.watcher.files())
        self.watcher.addPaths([p for p in (str(self.file), str(CSS_FILE)) if Path(p).exists()])

    def restore_scroll(self):
        if self.scroll_y:
            self.page().runJavaScript(f'window.scrollTo(0, {self.scroll_y})')

    def zoom(self, step):
        self.setZoomFactor(round(max(0.3, min(3.0, self.zoomFactor() + step)), 2))

    def closeEvent(self, event):
        self.settings.setValue('geometry', self.saveGeometry())
        self.settings.setValue('zoom', self.zoomFactor())
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName('md-view')
    app.setDesktopFileName('md-view')
    viewer = Viewer()
    viewer.show()
    if len(sys.argv) > 1:
        viewer.open(Path(sys.argv[1]))
    else:
        viewer.open_dialog()
        if not viewer.file:
            return 0
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
