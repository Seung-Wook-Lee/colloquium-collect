"""스트림릿 대신 쓰는 '받아 적기' 모듈.

회의 화면 코드(app/streamlit_app.py)를 고치지 않고 그대로 돌리되, 화면에 그리는 대신
HTML과 plotly 그래프 자료로 받아 적는다. 홈페이지(site/index.html)가 이것을 그대로 그린다.
build.py가 sys.modules["streamlit"]을 이 모듈로 바꿔 끼운 뒤 회의 화면 코드를 실행한다.
"""
import html as H
import re

FIGS = []          # plotly 그래프 자료 (JSON 문자열)
RADIO = {}         # 화면 맨 위 '봉' 단추(일봉·주봉·월봉)
_pending = [None]  # 바로 다음 그래프의 기간 단추 처음 값


class StopApp(Exception):
    pass


class Node:
    def __init__(self, cls="", tag="div", attrs=None):
        self.cls, self.tag, self.attrs, self.kids = cls, tag, attrs or {}, []
        self.keep = False

    # --- 받아 적기 ---
    def _add(self, x):
        self.kids.append(x)
        return x

    def html(self, skip=None):
        a = "".join(f' {k}="{H.escape(str(v), quote=True)}"' for k, v in self.attrs.items())
        c = f' class="{self.cls}"' if self.cls else ""
        inner = "".join(k if isinstance(k, str) else ("" if skip and k in skip else k.html(skip)) for k in self.kids)
        return f"<{self.tag}{c}{a}>{inner}</{self.tag}>"

    def __enter__(self):
        STACK.append(self)
        return self

    def __exit__(self, *a):
        STACK.pop()
        return False

    # --- 스트림릿 함수 ---
    def markdown(self, s, unsafe_allow_html=False, **kw):
        s = str(s)
        if not s.lstrip().startswith("<"):
            s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", H.escape(s))
            s = f"<div class='md'>{s}</div>"
        return self._add(s)

    def title(self, s, **kw):
        return self._add(f"<h1>{H.escape(str(s))}</h1>")

    def subheader(self, s, **kw):
        return self._add(f"<h3>{H.escape(str(s))}</h3>")

    def caption(self, s, **kw):
        return self._add(f"<div class='note'>{H.escape(str(s))}</div>")

    def info(self, s, **kw):
        return self._add(f"<div class='note'>{H.escape(str(s))}</div>")

    def error(self, s, **kw):
        return self._add(f"<div class='warn'>{H.escape(str(s))}</div>")

    warning = error

    def container(self, border=False, key=None, **kw):
        cls = " ".join(x for x in (f"st-key-{key}" if key else "", "card" if border else "") if x)
        return self._add(Node(cls))

    def columns(self, spec, gap="small", **kw):
        w = [1] * spec if isinstance(spec, int) else list(spec)
        row = self._add(Node(f"cols gap-{gap}", attrs={"style": "grid-template-columns:" + " ".join(f"{x}fr" for x in w)}))
        return [row._add(Node("col", attrs={"data-testid": "stColumn"})) for _ in w]

    def empty(self):
        return self._add(Empty())

    def button(self, label, key=None, on_click=None, args=(), **kw):
        act = ""
        if on_click is not None and getattr(on_click, "__name__", "") == "_open" and args:
            act = f" data-open='{int(args[0])}'"
        elif key is None:   # '자료 다시 읽기' 등 서버용 단추는 뺌
            return False
        self._add(f"<div class='st-key-{key or ''}'><button{act}>{H.escape(str(label))}</button></div>")
        return False

    def radio(self, label, options, index=0, **kw):
        RADIO["options"] = list(options)
        return list(options)[index]

    def segmented_control(self, label, options, default=None, key=None, **kw):
        _pending[0] = default
        return "전체"   # 전체 자료를 넘기고, 기간 자르기는 홈페이지에서

    def plotly_chart(self, fig, **kw):
        FIGS.append(fig.to_json())
        per = _pending[0]
        _pending[0] = None
        self._add(f"<div class='pl' data-i='{len(FIGS) - 1}'" + (f" data-per='{per}'" if per else "") + "></div>")


class Empty(Node):
    """st.empty(): 새로 쓰면 앞 내용을 지움"""

    def _add(self, x):
        self.kids = [x]
        return x

    def empty(self):
        if not any(isinstance(k, Node) and "hidden_centers" in k.cls for k in self.kids):
            self.kids = []


ROOT = Node("root")
STACK = [ROOT]


def _cur():
    return STACK[-1]


for _n in ("markdown", "title", "subheader", "caption", "info", "error", "warning", "container", "columns", "empty",
           "button", "radio", "segmented_control", "plotly_chart"):
    globals()[_n] = (lambda n: lambda *a, **k: getattr(_cur(), n)(*a, **k))(_n)


def set_page_config(**kw):
    pass


def stop():
    raise StopApp()


def rerun():
    pass


class _Secrets:
    def __getitem__(self, k):
        raise KeyError(k)


secrets = _Secrets()
session_state = {}


def cache_data(*a, **kw):
    def deco(fn):
        memo = {}

        def wrap(*args, **kws):
            k = (args, tuple(sorted(kws.items())))
            if k not in memo:
                memo[k] = fn(*args, **kws)
            v = memo[k]
            return v.copy() if hasattr(v, "copy") else v
        wrap.clear = memo.clear
        return wrap
    if a and callable(a[0]):
        return deco(a[0])
    return deco
