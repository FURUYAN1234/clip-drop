"""Main-thread inspection dialogs. No network access."""
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk


def confirm_plan(parent, job, rows):
    win = tk.Toplevel(parent)
    win.title("変換前の診断")
    win.transient(parent)
    win.geometry("540x340")
    win.minsize(400, 260)
    choice = False
    def accept():
        nonlocal choice
        choice = True
        win.destroy()
    title = "SVG・PSD・PNG" if job.kind == "clip" else "・".join(job.formats).upper()
    ttk.Label(win, text=title, font=("Yu Gothic UI", 12, "bold")).pack(anchor="w", padx=16, pady=10)
    controls = ttk.Frame(win)
    controls.pack(side="bottom", fill="x", padx=16, pady=12)
    ttk.Button(controls, text="中止", command=win.destroy).pack(side="left")
    ttk.Button(controls, text="候補を確認" if job.use_ai else "変換する", command=accept).pack(side="right")
    note = ("次に送信候補を選びます。台詞認識と背景補完は有料です。" if job.use_ai
            else "この処理で原稿を外部に送信することはありません。")
    ttk.Label(win, text=note, wraplength=390).pack(side="bottom", anchor="w", padx=16)
    pane = ttk.Frame(win)
    pane.pack(fill="both", expand=True, padx=16, pady=8)
    scroll = ttk.Scrollbar(pane)
    scroll.pack(side="right",fill="y")
    content = tk.Text(pane, wrap="char", relief="flat", font=("Yu Gothic UI",10),
                      yscrollcommand=scroll.set, padx=8, pady=8)
    scroll.configure(command=content.yview)
    content.insert("end",job.path.name+"\n\n"+"\n".join(rows))
    content.configure(state="disabled")
    content.pack(fill="both",expand=True)
    win.bind("<Escape>", lambda _:win.destroy())
    win.grab_set()
    parent.wait_window(win)
    return choice


def show_differences(parent, directory):
    files = sorted(directory.glob("*.diff.png"))
    if not files:
        return
    win = tk.Toplevel(parent)
    win.title("原稿との差分")
    win.geometry(f"{min(980,win.winfo_screenwidth()-60)}x{min(820,win.winfo_screenheight()-100)}")
    bar = ttk.Frame(win, padding=8)
    bar.pack(fill="x")
    select = ttk.Combobox(bar,state="readonly",values=[f.name for f in files])
    select.current(0)
    select.pack(side="left",fill="x",expand=True)
    full = tk.BooleanVar(win,False)
    ttk.Label(win,text="赤  消えた黒線　　 青  増えた黒線　　 黄  その他の色差").pack(pady=4)
    canvas = tk.Canvas(win, background="#F6F3ED", highlightthickness=0)
    for direction, side, axis in (("horizontal","bottom","x"),("vertical","right","y")):
        scroll = ttk.Scrollbar(win, orient=direction, command=getattr(canvas, axis+"view"))
        scroll.pack(side=side,fill=axis)
        canvas.configure(**{axis+"scrollcommand":scroll.set})
    canvas.pack(fill="both",expand=True)
    def draw(*_):
        with Image.open(files[select.current()]) as image:
            if not full.get():
                image.thumbnail((max(1,canvas.winfo_width()),max(1,canvas.winfo_height())))
            canvas.picture = ImageTk.PhotoImage(image,master=canvas)
            canvas.delete("all")
            canvas.create_image(0,0,image=canvas.picture,anchor="nw")
            canvas.configure(scrollregion=canvas.bbox("all"))
    ttk.Checkbutton(bar,text="原寸",variable=full,command=draw).pack(side="left",padx=8)
    select.bind("<<ComboboxSelected>>",draw)
    win.bind("<Escape>",lambda _:win.destroy())
    canvas.bind("<ButtonPress-1>",lambda e:canvas.scan_mark(e.x,e.y))
    canvas.bind("<B1-Motion>",lambda e:canvas.scan_dragto(e.x,e.y,gain=1))
    def resized(_event):
        if hasattr(canvas, "pending_draw"):
            canvas.after_cancel(canvas.pending_draw)
        canvas.pending_draw = canvas.after(90, draw)
    canvas.bind("<Configure>", resized)
    win.after_idle(draw)
    return win
