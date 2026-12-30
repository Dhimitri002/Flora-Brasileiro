"""Instalador da Flora (v2): visual novo, modo atualizar, verificação de espaço, log copiável e botão de tentar de novo."""
from __future__ import annotations

import os
import queue
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core  # noqa: E402

HERE = Path(__file__).resolve().parent
SRC = Path(getattr(sys, "_MEIPASS", HERE.parent))
IS_WIN, NOWIN = core.IS_WIN, core.NOWIN
VERSION = "1.6.7"

W, H, SB = 900, 600, 250
BG, PANEL, CARD, LINE = "#0f0e17", "#16151f", "#1e1c2b", "#2b2940"
FG, DIM, AC, AC2, OK, WARN, BAD = "#f1effa", "#9a97b3", "#ff9ac8", "#b28cff", "#8fe3b0", "#ffd37a", "#ff8a8a"
FONT = "Segoe UI" if IS_WIN else "DejaVu Sans"

KEYS = [
    ("GEMINI_API_KEY", "Google Gemini", "LLM + visão + escuta (grátis) · aistudio.google.com"),
    ("GROQ_API_KEY", "Groq", "LLM muito rápido (grátis) · console.groq.com"),
    ("OPENROUTER_API_KEY", "OpenRouter", "modelos :free"),
    ("MISTRAL_API_KEY", "Mistral", "LLM + escuta Voxtral"),
    ("CEREBRAS_API_KEY", "Cerebras", "LLM rápido"),
    ("DEEPGRAM_API_KEY", "Deepgram", "escuta (reserva)"),
    ("HF_TOKEN", "Hugging Face", "imagens e escuta (opcional)"),
    ("DISCORD_BOT_TOKEN", "Discord · token do bot", "opcional"),
]
SIZES = {"base": "~250 MB", "ui": "~60 MB", "voice": "~40 MB", "vision": "~120 MB", "windows": "~20 MB", "discord": "~50 MB",
         "google": "~30 MB", "browser": "~180 MB", "extras": "~100 MB", "voice_local": "~600 MB"}
PRESETS = {
    "Recomendado": {c[0] for c in core.COMPONENTS if c[4]},
    "Completo": {c[0] for c in core.COMPONENTS if c[0] != "voice_local"},
    "Mínimo": {"base", "ui", "voice"},
}


class Pill(tk.Canvas):
    """Botão arredondado."""

    def __init__(self, parent, text, cmd, primary=False, width=130, **kw):
        super().__init__(parent, width=width, height=40, bg=kw.pop("bg", PANEL), highlightthickness=0, cursor="hand2")
        self.text, self.cmd, self.primary, self.w, self.on, self.hover = text, cmd, primary, width, True, False
        self.bind("<Enter>", lambda e: self._set(True))
        self.bind("<Leave>", lambda e: self._set(False))
        self.bind("<Button-1>", lambda e: self.on and self.cmd())
        self._paint()

    def _set(self, h):
        self.hover = h
        self._paint()

    def set_text(self, t):
        self.text = t
        self._paint()

    def enable(self, v):
        self.on = v
        self._paint()

    def _paint(self):
        self.delete("all")
        if self.primary:
            fill = "#ffb3d6" if self.hover and self.on else AC
            fg = "#2a1030"
        else:
            fill = "#2b2940" if self.hover and self.on else CARD
            fg = FG
        if not self.on:
            fill, fg = "#25233a", "#5d5a77"
        r, h = 20, 40
        self.create_oval(0, 0, h, h, fill=fill, outline=fill)
        self.create_oval(self.w - h, 0, self.w, h, fill=fill, outline=fill)
        self.create_rectangle(r, 0, self.w - r, h, fill=fill, outline=fill)
        self.create_text(self.w / 2, h / 2, text=self.text, fill=fg, font=(FONT, 10, "bold"))


class Check(tk.Frame):
    def __init__(self, parent, text, var, desc="", bg=PANEL, **kw):
        super().__init__(parent, bg=bg)
        self.var = var
        self.box = tk.Canvas(self, width=22, height=22, bg=bg, highlightthickness=0, cursor="hand2")
        self.box.pack(side="left", padx=(0, 10))
        col = tk.Frame(self, bg=bg)
        col.pack(side="left", fill="x", expand=True)
        self.t = tk.Label(col, text=text, bg=bg, fg=FG, font=(FONT, 10, "bold"), anchor="w", cursor="hand2")
        self.t.pack(anchor="w")
        if desc:
            tk.Label(col, text=desc, bg=bg, fg=DIM, font=(FONT, 9), anchor="w", justify="left", wraplength=470).pack(anchor="w")
        for w in (self.box, self.t):
            w.bind("<Button-1>", lambda e: self.toggle())
        var.trace_add("write", lambda *a: self._paint())
        self._paint()

    def toggle(self):
        self.var.set(not self.var.get())

    def _paint(self):
        self.box.delete("all")
        on = self.var.get()
        self.box.create_rectangle(2, 2, 20, 20, outline=AC if on else "#5d5a77", fill=AC if on else "", width=2)
        if on:
            self.box.create_line(6, 11, 10, 15, 16, 6, fill="#2a1030", width=3)


class Installer(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"Instalador da Flora {VERSION}")
        self.geometry(f"{W}x{H}")
        self.resizable(False, False)
        self.configure(bg=BG)
        self._set_icon()
        self.q: queue.Queue = queue.Queue()
        self.dir_var = tk.StringVar(value=str(Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Flora"))
        self.comp_vars = {c[0]: tk.BooleanVar(value=c[4]) for c in core.COMPONENTS}
        self.key_vars = {k: tk.StringVar() for k, _, _ in KEYS}
        self.shortcut_var = tk.BooleanVar(value=True)
        self.autostart_var = tk.BooleanVar(value=False)
        self.launch_var = tk.BooleanVar(value=True)
        self.auto_python = tk.BooleanVar(value=True)
        self.update_mode = False
        self.pick = None
        self.py_done = False
        self.failed: list[str] = []
        self.log_lines: list[str] = []
        self.launcher: Path | None = None
        self.installing = False
        self.ok = False

        self._sidebar()
        self.main = tk.Frame(self, bg=PANEL)
        self.main.place(x=SB, y=0, width=W - SB, height=H)
        self.body = tk.Frame(self.main, bg=PANEL)
        self.body.place(x=0, y=0, width=W - SB, height=H - 80)
        bar = tk.Frame(self.main, bg=PANEL)
        bar.place(x=0, y=H - 76, width=W - SB, height=76)
        self.btn_back = Pill(bar, "Voltar", self.back, width=110)
        self.btn_next = Pill(bar, "Avançar", self.next, primary=True, width=150)
        self.btn_next.pack(side="right", padx=(8, 34), pady=18)
        self.btn_back.pack(side="right", pady=18)

        self.pages = [("Boas-vindas", self.p_welcome), ("Pasta e atalhos", self.p_folder), ("Componentes", self.p_components),
                      ("Chaves (opcional)", self.p_keys), ("Instalando", self.p_install), ("Pronto", self.p_done)]
        self.idx = -1
        self._go(0)
        self.after(80, self._pump)
        threading.Thread(target=self._detect_python, daemon=True).start()
        self._detect_existing()

    # ------------------------------------------------------------------ visual base
    def _set_icon(self):
        try:
            if IS_WIN:
                import ctypes
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("LoborgyStudios.Flora.Installer")
                ico = SRC / "installer" / "icon.ico"
                self.iconbitmap(str(ico if ico.exists() else HERE / "icon.ico"))
        except Exception:  # noqa: BLE001
            pass

    def _sidebar(self):
        cv = tk.Canvas(self, width=SB, height=H, highlightthickness=0, bg=BG)
        cv.place(x=0, y=0)
        for y in range(H):
            t = y / H
            c = "#%02x%02x%02x" % (int(34 + 60 * t), int(20 + 8 * t), int(58 + 40 * t))
            cv.create_line(0, y, SB, y, fill=c)
        self.side_cv = cv
        self.logo = None
        for p in (HERE / "icon.png", SRC / "installer" / "icon.png"):
            if p.exists():
                try:
                    im = tk.PhotoImage(file=str(p))
                    f = max(1, im.width() // 110)
                    self.logo = im.subsample(f, f)
                    break
                except Exception:  # noqa: BLE001
                    pass
        if self.logo:
            cv.create_image(SB // 2, 92, image=self.logo)
        cv.create_text(SB // 2, 170, text="Flora", fill=FG, font=(FONT, 22, "bold"))
        cv.create_text(SB // 2, 196, text=f"versão {VERSION} · Loborgy Studios", fill="#cdbfe8", font=(FONT, 9))
        self.step_ids = []
        for i in range(6):
            y = 250 + i * 40
            dot = cv.create_oval(28, y - 7, 42, y + 7, outline="#8a78b8", width=2)
            txt = cv.create_text(56, y, anchor="w", text="", fill="#bdb0dc", font=(FONT, 10))
            self.step_ids.append((dot, txt))

    def _side_state(self):
        for i, (dot, txt) in enumerate(self.step_ids):
            name = self.pages[i][0]
            cur, done = i == self.idx, i < self.idx
            self.side_cv.itemconfig(dot, fill=AC if cur else (OK if done else ""), outline=AC if cur else (OK if done else "#8a78b8"))
            self.side_cv.itemconfig(txt, text=name, fill=FG if cur else ("#e1d9f5" if done else "#a99bd0"),
                                    font=(FONT, 10, "bold" if cur else "normal"))

    def h(self, f, title, sub=""):
        tk.Label(f, text=title, bg=PANEL, fg=FG, font=(FONT, 20, "bold")).pack(anchor="w", padx=34, pady=(34, 0))
        if sub:
            tk.Label(f, text=sub, bg=PANEL, fg=DIM, font=(FONT, 10), justify="left", wraplength=W - SB - 80).pack(anchor="w", padx=34, pady=(4, 14))

    def entry(self, parent, var, width=44, show=None):
        e = tk.Entry(parent, textvariable=var, width=width, show=show, bg=CARD, fg=FG, insertbackground=AC, relief="flat",
                     font=(FONT, 10), highlightthickness=1, highlightbackground=LINE, highlightcolor=AC)
        return e

    def _go(self, idx):
        if self.installing:
            return
        self.idx = idx
        for w in self.body.winfo_children():
            w.destroy()
        self.pages[idx][1](self.body)
        self._side_state()
        self.btn_back.pack_forget() if idx in (0, 4, 5) else self.btn_back.pack(side="right", pady=18)
        self.btn_back.pack_configure(padx=0) if idx not in (0, 4, 5) else None
        labels = {0: "Começar", 3: "Instalar", 4: "Instalando…", 5: "Concluir"}
        self.btn_next.set_text(labels.get(idx, "Avançar"))
        self.btn_next.enable(idx != 4)

    def next(self):
        if self.idx == 1 and not self._check_folder():
            return
        if self.idx == 5:
            return self.finish()
        nxt = self.idx + 1
        if nxt == 3 and self.update_mode and (Path(self.dir_var.get()) / ".env").exists():
            nxt = 4                                   # atualização: mantém as chaves que já existem
        self._go(nxt)
        if self.idx == 4:
            self.installing = True
            self._snap(); threading.Thread(target=self.run_install, daemon=True).start()

    def _snap(self):
        """Copia os valores da interface (a thread de instalação não mexe em variáveis do Tk)."""
        self.S = {"dir": self.dir_var.get(), "comps": {k: v.get() for k, v in self.comp_vars.items()},
                  "keys": {k: v.get().strip() for k, v in self.key_vars.items()}, "shortcut": self.shortcut_var.get(),
                  "autostart": self.autostart_var.get(), "auto_python": self.auto_python.get(), "update": self.update_mode}

    def back(self):
        prv = self.idx - 1
        if prv == 3 and self.update_mode and (Path(self.dir_var.get()) / ".env").exists():
            prv = 2
        self._go(max(0, prv))

    # ------------------------------------------------------------------ páginas
    def p_welcome(self, f):
        self.h(f, "Bem-vinda a sua nova casa 💜" if False else "Vamos instalar a Flora",
               "Sua assistente de voz com corpo de VTuber. Leva poucos minutos: o instalador cuida do Python, dos pacotes e dos atalhos.")
        self.status = tk.Label(f, text="", bg=PANEL, fg=DIM, font=(FONT, 10), justify="left", wraplength=W - SB - 90)
        self.status.pack(anchor="w", padx=34, pady=(0, 6))
        self.py_lbl = tk.Label(f, text="Procurando o Python…", bg=PANEL, fg=DIM, font=(FONT, 10), justify="left", wraplength=W - SB - 90)
        self.py_lbl.pack(anchor="w", padx=34)
        Check(f, "Instalar o Python 3.12 sozinho se faltar", self.auto_python, "Usa o winget, só para o seu usuário (sem pedir administrador).").pack(anchor="w", padx=34, pady=(16, 0))
        tk.Label(f, text="Suas chaves, memória e configurações ficam na pasta data e no arquivo .env: atualizar nunca apaga isso.",
                 bg=PANEL, fg=DIM, font=(FONT, 9), wraplength=W - SB - 90, justify="left").pack(anchor="w", padx=34, pady=(26, 0))
        self._refresh_welcome()

    def _refresh_welcome(self):
        try:
            if self.update_mode:
                self.status.config(text="Encontrei uma instalação da Flora. Vou ATUALIZAR os arquivos e manter seus dados.", fg=OK)
            else:
                self.status.config(text="Nenhuma instalação anterior encontrada: será uma instalação nova.", fg=DIM)
            self._refresh_py_label()
        except tk.TclError:
            pass

    def _detect_existing(self):
        t = Path(self.dir_var.get())
        self.update_mode = (t / "data").exists() and (t / "flora").exists()
        self._refresh_welcome()

    def _detect_python(self):
        self.pick = core.pick_python()
        self.py_done = True

    def _refresh_py_label(self):
        try:
            if self.pick:
                self.py_lbl.config(text=f"✓ Python {self.pick[0][0]}.{self.pick[0][1]} encontrado.", fg=OK)
            elif self.py_done:
                self.py_lbl.config(text="Python 3.10–3.13 não encontrado (será instalado se a opção abaixo estiver marcada).", fg=WARN)
            else:
                self.py_lbl.config(text="Procurando o Python…", fg=DIM)
        except (tk.TclError, AttributeError):
            pass

    def p_folder(self, f):
        self.h(f, "Onde instalar", "Escolha a pasta e como quer abrir a Flora.")
        row = tk.Frame(f, bg=PANEL)
        row.pack(anchor="w", padx=34, fill="x")
        self.entry(row, self.dir_var, 42).pack(side="left", ipady=7)
        Pill(row, "Procurar…", self._browse, width=110).pack(side="left", padx=10)
        self.space_lbl = tk.Label(f, text="", bg=PANEL, fg=DIM, font=(FONT, 9))
        self.space_lbl.pack(anchor="w", padx=34, pady=(6, 14))
        self.dir_var.trace_add("write", lambda *a: self._space())
        self._space()
        for text, var, d in (("Atalho na área de trabalho", self.shortcut_var, "Ícone da Flora ao lado dos seus programas."),
                             ("Abrir junto com o Windows", self.autostart_var, "Ela já acorda quando você liga o PC."),
                             ("Abrir a Flora ao terminar", self.launch_var, "")):
            Check(f, text, var, d).pack(anchor="w", padx=34, pady=7)

    def _browse(self):
        d = filedialog.askdirectory(title="Pasta de instalação")
        if d:
            self.dir_var.set(str(Path(d) / "Flora") if Path(d).name.lower() != "flora" else d)

    def _space(self):
        try:
            p = Path(self.dir_var.get())
            while not p.exists() and p.parent != p:
                p = p.parent
            free = shutil.disk_usage(p).free / 1e9
            self.space_lbl.config(text=f"Espaço livre: {free:.1f} GB (a instalação usa de 1 a 3 GB).", fg=OK if free > 3 else (WARN if free > 1.5 else BAD))
        except Exception:  # noqa: BLE001
            pass
        self._detect_existing_quiet()

    def _detect_existing_quiet(self):
        t = Path(self.dir_var.get())
        self.update_mode = (t / "data").exists() and (t / "flora").exists()

    def _check_folder(self) -> bool:
        p = Path(self.dir_var.get().strip())
        if not str(p).strip() or str(p) in ("/", "\\") or len(p.parts) < 2:
            messagebox.showerror("Flora", "Escolha uma pasta válida.")
            return False
        if " " in str(p) and False:
            return False
        try:
            p.mkdir(parents=True, exist_ok=True)
            t = p / ".w"
            t.write_text("x")
            t.unlink()
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Flora", f"Não consigo gravar nessa pasta:\n{e}")
            return False
        try:
            if shutil.disk_usage(p).free < 1.2e9:
                return messagebox.askyesno("Flora", "Há pouco espaço livre. Continuar mesmo assim?")
        except Exception:  # noqa: BLE001
            pass
        return True

    def p_components(self, f):
        self.h(f, "O que instalar", "Dá para mudar depois. Cada item só baixa o que precisa.")
        pr = tk.Frame(f, bg=PANEL)
        pr.pack(anchor="w", padx=34, pady=(0, 8))
        for name, ids in PRESETS.items():
            Pill(pr, name, lambda ids=ids: [v.set(k in ids or k == "base") for k, v in self.comp_vars.items()], width=120, bg=PANEL).pack(side="left", padx=(0, 8))
        box = tk.Frame(f, bg=PANEL)
        box.pack(anchor="w", padx=34, fill="x")
        for i, (cid, label, desc, _, _) in enumerate(core.COMPONENTS):
            c = Check(box, f"{label}  ·  {SIZES.get(cid, '')}", self.comp_vars[cid], desc, bg=PANEL)
            c.grid(row=i % 5, column=i // 5, sticky="nw", padx=(0, 22), pady=5)
            if cid == "base":
                self.comp_vars[cid].set(True)
                c.t.unbind("<Button-1>")
                c.box.unbind("<Button-1>")

    def p_keys(self, f):
        self.h(f, "Chaves de IA", "Opcional: cole só as que tiver agora. Tudo isso também pode ser feito depois, dentro da própria Flora (aba Chaves). Ficam somente no seu PC.")
        g = tk.Frame(f, bg=PANEL)
        g.pack(anchor="w", padx=34)
        for i, (k, name, hint) in enumerate(KEYS):
            tk.Label(g, text=name, bg=PANEL, fg=FG, font=(FONT, 9, "bold"), anchor="w", width=22).grid(row=i, column=0, sticky="w", pady=3)
            self.entry(g, self.key_vars[k], 26, show="•").grid(row=i, column=1, pady=3, ipady=4, sticky="w")
            tk.Label(g, text=hint, bg=PANEL, fg=DIM, font=(FONT, 8)).grid(row=i, column=2, sticky="w", padx=8)

    def p_install(self, f):
        self.h(f, "Instalando…" if not self.update_mode else "Atualizando…", "Pode deixar rodando. Se algum pacote opcional falhar, o resto continua.")
        self.steps_f = tk.Frame(f, bg=PANEL)
        self.steps_f.pack(anchor="w", padx=34, fill="x")
        self.step_lbls: dict[str, tk.Label] = {}
        self.bar = tk.Canvas(f, width=W - SB - 70, height=12, bg=CARD, highlightthickness=0)
        self.bar.pack(anchor="w", padx=34, pady=(14, 6))
        self.pg = 0.0
        self.log_lbl = tk.Label(f, text="", bg=PANEL, fg=DIM, font=("Consolas" if IS_WIN else "DejaVu Sans Mono", 8), anchor="w")
        self.log_lbl.pack(anchor="w", padx=34, fill="x")
        self._paint_bar()

    def _paint_bar(self):
        try:
            self.bar.delete("all")
            w = int((W - SB - 70) * self.pg)
            self.bar.create_rectangle(0, 0, w, 12, fill=AC, outline=AC)
            if self.installing:
                self.bar.create_rectangle(max(0, w - 40), 0, w, 12, fill="#ffd0e6", outline="#ffd0e6")
        except tk.TclError:
            return
        if self.installing:
            self.after(120, self._paint_bar)

    def p_done(self, f):
        bad = [x for x in self.failed]
        self.h(f, "Tudo pronto! 🎉" if self.ok else "Quase lá", "A Flora foi instalada. Abra pelo atalho ou marque a opção abaixo." if self.ok
               else "A instalação não terminou. Veja o motivo abaixo; você pode tentar de novo.")
        if bad:
            tk.Label(f, text=("Não instalou (opcional, dá para tentar depois):\n" if self.ok else "Problemas:\n") + "\n".join("• " + b for b in bad[:8]),
                     bg=PANEL, fg=WARN if self.ok else BAD, font=(FONT, 9), justify="left", wraplength=W - SB - 90).pack(anchor="w", padx=34, pady=6)
        if self.ok:
            Check(f, "Abrir a Flora agora", self.launch_var).pack(anchor="w", padx=34, pady=10)
            tk.Label(f, text="Na primeira abertura: aceite os termos, crie a senha (se quiser) e cole as chaves na aba Chaves.",
                     bg=PANEL, fg=DIM, font=(FONT, 9), wraplength=W - SB - 90, justify="left").pack(anchor="w", padx=34)
        row = tk.Frame(f, bg=PANEL)
        row.pack(anchor="w", padx=34, pady=16)
        Pill(row, "Copiar log", self._copy_log, width=120).pack(side="left", padx=(0, 8))
        if not self.ok:
            Pill(row, "Tentar de novo", self._retry, primary=True, width=140).pack(side="left")
        self.btn_next.set_text("Concluir" if self.ok else "Fechar")

    def _copy_log(self):
        self.clipboard_clear()
        self.clipboard_append("\n".join(self.log_lines[-400:]))
        messagebox.showinfo("Flora", "Log copiado. Pode colar para pedir ajuda.")

    def _retry(self):
        self.failed.clear()
        self.installing = False
        self._go(4)
        self.installing = True
        self._snap(); threading.Thread(target=self.run_install, daemon=True).start()

    # ------------------------------------------------------------------ comunicação thread -> UI
    def _pump(self):
        if self.idx == 0:
            self._refresh_welcome()
        try:
            while True:
                kind, a, b = self.q.get_nowait()
                if kind == "step":
                    self._step(a, b)
                elif kind == "pg":
                    self.pg = a
                elif kind == "log":
                    self.log_lbl.config(text=a[:110])
                elif kind == "done":
                    self.installing = False
                    self.ok = a
                    self._go(5)
        except queue.Empty:
            pass
        except tk.TclError:
            pass
        self.after(80, self._pump)

    def _step(self, name, state):
        mark = {"run": ("…", AC), "ok": ("✓", OK), "warn": ("!", WARN), "err": ("✗", BAD)}[state]
        lab = self.step_lbls.get(name)
        if not lab:
            lab = tk.Label(self.steps_f, bg=PANEL, font=(FONT, 10), anchor="w")
            lab.pack(anchor="w", pady=1)
            self.step_lbls[name] = lab
        lab.config(text=f" {mark[0]}  {name}", fg=mark[1] if state != "ok" else FG)

    def step(self, n, s):
        self.q.put(("step", n, s))

    def progress(self, v):
        self.q.put(("pg", v, None))

    def say(self, text):
        self.log_lines.append(text)
        try:
            self.logf.write(text + "\n")
            self.logf.flush()
        except Exception:  # noqa: BLE001
            pass
        self.q.put(("log", text, None))

    # ------------------------------------------------------------------ instalação
    def run_install(self):
        S = self.S
        target = Path(S["dir"])
        comps = [c for c in core.COMPONENTS if S["comps"][c[0]] or c[0] == "base"]
        total = 5 + len(comps)
        done = [0]

        def adv():
            done[0] += 1
            self.progress(min(.97, done[0] / total))

        ok = False
        try:
            target.mkdir(parents=True, exist_ok=True)
            self.logf = open(target / "install.log", "a", encoding="utf-8")
            self.say(f"--- Flora {VERSION} · {'atualização' if S['update'] else 'instalação nova'} em {target}")

            self.step("Copiando arquivos", "run")
            for name in ("flora", "requirements", "docs", "desktop", "scripts"):
                if (SRC / name).exists():
                    shutil.copytree(SRC / name, target / name, dirs_exist_ok=True,
                                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "target", "node_modules", "dist"))
            for fn in ("README.md", ".env.example", "CHANGELOG.md", "default_invite.txt"):
                if (SRC / fn).exists():
                    shutil.copy2(SRC / fn, target / fn)
            (target / "data").mkdir(exist_ok=True)
            self.step("Copiando arquivos", "ok"); adv()

            self.step("Procurando o Python", "run")
            pick = core.pick_python()
            if not pick and S["auto_python"]:
                self.step("Instalando o Python 3.12", "run")
                if core.install_python_winget(self.say):
                    pick = core.pick_python()
                self.step("Instalando o Python 3.12", "ok" if pick else "err")
            if not pick:
                raise RuntimeError("Sem Python 3.10–3.13. Instale o Python 3.12 em python.org (marque 'Add to PATH') e rode o instalador de novo.")
            self.step(f"Python {pick[0][0]}.{pick[0][1]}", "ok"); adv()

            self.step("Preparando ambiente isolado", "run")
            py = core.make_venv(pick[1], target / "venv", self.say)
            core.run([str(py), "-m", "pip", "install", "--disable-pip-version-check", "-q", "--upgrade", "pip", "setuptools", "wheel"], self.say)
            self.step("Preparando ambiente isolado", "ok"); adv()

            for cid, label, _, req, _ in comps:
                self.step(label, "run")
                bad = core.pip_tolerant(str(py), target / "requirements" / req, self.say)
                self.failed += [f"{label}: {b}" for b in bad]
                if cid == "browser" and not bad:
                    core.run([str(py), "-m", "playwright", "install", "chromium"], self.say)
                self.step(label, "warn" if bad else "ok"); adv()

            self.step("Ícone, atalhos e configurações", "run")
            env = target / ".env"
            lines = [f"{k}={v}" for k, v in S["keys"].items() if v]
            if env.exists() and lines:                      # mantém o que já existe, acrescenta o novo
                old = env.read_text(encoding="utf-8").splitlines()
                have = {l.split("=", 1)[0] for l in old if "=" in l}
                env.write_text("\n".join(old + [l for l in lines if l.split("=", 1)[0] not in have]) + "\n", encoding="utf-8")
            elif not env.exists():
                env.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
            self.make_launchers(target, py)
            self.step("Ícone, atalhos e configurações", "ok"); adv()
            self.progress(1.0)
            self.say("Concluído.")
            ok = True
        except Exception as e:  # noqa: BLE001
            self.failed.append(str(e))
            self.say(f"ERRO: {e}")
            self.step("Erro: " + str(e)[:80], "err")
        finally:
            try:
                self.logf.write("FALHAS: " + ", ".join(self.failed) + "\n")
                self.logf.close()
            except Exception:  # noqa: BLE001
                pass
            self.q.put(("done", ok, None))

    def make_launchers(self, target: Path, py: Path):
        if not IS_WIN:
            sh = target / "flora.sh"
            sh.write_text(f'#!/bin/sh\ncd "{target}"\nexec "{py}" -m flora "$@"\n', encoding="utf-8")
            sh.chmod(0o755)
            self.launcher = sh
            return
        pyw = py.with_name("pythonw.exe")
        ico_src = SRC / "flora" / "assets" / "icon.ico"
        ico = target / "Flora.ico"
        for cand in (ico_src, HERE / "icon.ico", SRC / "installer" / "icon.ico"):
            if cand.exists():
                shutil.copy2(cand, ico)
                break
        (target / "Flora.bat").write_text(f'@echo off\ncd /d "{target}"\nstart "" "{pyw}" -m flora\n', encoding="utf-8")
        (target / "Flora.vbs").write_text(
            f'Set s = CreateObject("WScript.Shell")\ns.CurrentDirectory = "{target}"\ns.Run """{pyw}"" -m flora", 0, False\n', encoding="utf-8")
        (target / "Flora_debug.bat").write_text(f'@echo off\ncd /d "{target}"\n"{py}" -m flora\npause\n', encoding="utf-8")
        self.launcher = target / "Flora.vbs"
        up, ap = Path(os.environ.get("USERPROFILE", Path.home())), Path(os.environ.get("APPDATA", Path.home()))
        start = ap / "Microsoft/Windows/Start Menu/Programs"
        dirs = [start]
        if self.S["shortcut"]:
            dirs.append(up / "Desktop")
        startup = start / "Startup"
        if self.S["autostart"]:
            dirs.append(startup)
        elif (startup / "Flora.lnk").exists():
            try:
                (startup / "Flora.lnk").unlink()
            except OSError:
                pass
        for d in dirs:
            ps = (f'$s=(New-Object -COM WScript.Shell).CreateShortcut("{d}\\Flora.lnk");$s.TargetPath="{self.launcher}";'
                  f'$s.WorkingDirectory="{target}";$s.IconLocation="{ico}";$s.Description="Flora";$s.Save()')
            try:
                subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=NOWIN, check=False, timeout=40)
            except Exception as e:  # noqa: BLE001
                self.say(f"atalho em {d}: {e}")
        (target / "Desinstalar_Flora.bat").write_text(
            '@echo off\nchcp 65001 >nul\necho Isto remove a Flora e os atalhos.\n'
            'set /p K=Manter seus dados (pasta data e .env)? [S/n]: \n'
            f'del "{up}\\Desktop\\Flora.lnk" 2>nul\ndel "{start}\\Flora.lnk" 2>nul\ndel "{startup}\\Flora.lnk" 2>nul\n'
            f'cd /d "{target}\\.."\nif /i "%K%"=="n" (rmdir /s /q "{target}") else (for %%d in (flora venv requirements docs desktop scripts) do rmdir /s /q "{target}\\%%d")\n'
            'echo Pronto.\npause\n', encoding="utf-8")

    def finish(self):
        if self.ok and self.launch_var.get() and self.launcher:
            try:
                os.startfile(str(self.launcher)) if IS_WIN else subprocess.Popen([str(self.launcher)])  # type: ignore[attr-defined]
            except Exception as e:  # noqa: BLE001
                messagebox.showerror("Flora", str(e))
        self.destroy()


def main() -> None:
    Installer().mainloop()


if __name__ == "__main__":
    main()
