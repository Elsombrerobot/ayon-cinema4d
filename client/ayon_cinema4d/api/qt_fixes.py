"""Qt compatibility fixes required inside Cinema 4D.

Cinema 4D can run the AYON tools against a newer Qt than the one the tools
were designed for. Qt 6.12 has a QStyleSheetStyle regression that collapses
the internal line edit of a ``QAbstractSpinBox`` to one pixel when the spin
box uses ``NoButtons`` and has a stylesheet border or padding. AYON's
stylesheet defines both, which makes numeric publisher fields such as
"Frames Per Task", "Concurrent Tasks" or "Priority" impossible to edit.

The fix keeps the line edit at the full usable width of the spin box. It is
applied only to spin boxes that ask for no buttons and only when the line
edit is actually collapsed, so it is a no-op on older Qt versions and when
Qt fixes the regression upstream.
"""

from qtpy import QtCore, QtWidgets


_LAYOUT_EVENTS = frozenset((
    QtCore.QEvent.Show,
    QtCore.QEvent.Resize,
    QtCore.QEvent.LayoutRequest,
    QtCore.QEvent.Polish,
))

_FIX = None


class SpinBoxLineEditFix(QtCore.QObject):
    """Keep no-button spin box line edits editable."""

    def eventFilter(self, obj, event):
        if (
            event.type() in _LAYOUT_EVENTS
            and isinstance(obj, QtWidgets.QAbstractSpinBox)
            and obj.buttonSymbols()
            == QtWidgets.QAbstractSpinBox.NoButtons
        ):
            # The spin box updates the line edit geometry in its own resize
            # handler, which runs after event filters. Defer the correction
            # until the widget has finished handling the event.
            QtCore.QTimer.singleShot(
                0, lambda spin_box=obj: self._fix_line_edit(spin_box)
            )
        return False

    @staticmethod
    def _fix_line_edit(spin_box):
        try:
            line_edit = spin_box.lineEdit()
        except RuntimeError:
            # The widget was deleted before the deferred call ran.
            return
        if line_edit is None:
            return

        # A healthy line edit occupies nearly the full spin box. Only act
        # when the stylesheet collapsed it to a tiny unusable width.
        if line_edit.width() >= spin_box.width() - 8:
            return

        line_edit.setGeometry(
            spin_box.contentsRect().adjusted(2, 2, -2, -2)
        )


def install_qt_fixes():
    """Install Cinema 4D Qt compatibility fixes for the current session."""

    global _FIX
    if _FIX is not None:
        return

    app = QtWidgets.QApplication.instance()
    if app is None:
        return

    _FIX = SpinBoxLineEditFix(app)
    app.installEventFilter(_FIX)
