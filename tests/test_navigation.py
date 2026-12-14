import io
from vault_relay import tui
from vault_relay import menu as menu


def test_action_explanations():
    for width in (72,120):
        out = io.StringIO()
        term = tui.Term(keys=["down","esc"],out=out,size=(width,28))
        menu.menu(term,"Главная",menu.HOME_MENU)
        text = tui.strip_ansi(out.getvalue())
        assert "Пробный запуск" in text
        assert ("│" in text) == (width==120)
        assert term.frames == 2 and len(set(out.getvalue().split("\x1b[H")[1:])) == 2

def test_choices_have_descriptions():
    for key,label,note in menu.HOME_MENU+menu.SETTINGS:
        assert label and (key.startswith("#") or note)
