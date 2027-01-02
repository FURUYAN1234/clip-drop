"""Layer ownership in output pixel coordinates. Rectangles are half-open."""
def validate_panels(rects, width, height):
    if not isinstance(rects, (list, tuple)) or not 1 <= len(rects) <= 8:
        raise ValueError("1～8コマを指定してください。")
    result = []
    for rect in rects:
        if not isinstance(rect, (list, tuple)) or len(rect) != 4 or any(type(n) is not int for n in rect):
            raise ValueError("コマの座標を確認してください。")
        x, y, r, b = rect
        if not (0 <= x < r <= width and 0 <= y < b <= height):
            raise ValueError("画像内をドラッグしてください。")
        if any(x < right and y < bottom and r > left and b > top for left, top, right, bottom in result):
            raise ValueError("コマが重なっています。重ならないように囲んでください。")
        result.append(tuple(rect))
    return tuple(result)


def choose_panels(parent, image):
    import tkinter as tk
    from PIL import Image, ImageTk
    win = tk.Toplevel(parent)
    win.title("CLIP Drop ｜ コマ別フォルダー")
    win.transient(parent)
    win.configure(bg="#f7f8fb")
    width, height = image.size
    factor = min((win.winfo_screenwidth()-100)/width, (win.winfo_screenheight()-230)/height, 1000/width, 740/height, 2)
    w, h = max(1, round(width*factor)), max(1, round(height*factor))
    preview = ImageTk.PhotoImage(image.resize((w, h), Image.Resampling.LANCZOS), master=win)
    tk.Label(win, text="1コマ目から順に、対角の角までドラッグ（1～8コマ）", bg="#f7f8fb",
             fg="#18324a", font=("Yu Gothic UI", 11, "bold")).pack(pady=(10, 0))
    tk.Label(win, text="枠外は「ページ共通」、枠にかかる吹き出しは「枠をまたぐ演出」に入ります。",
             bg="#f7f8fb", fg="#415568").pack(padx=14, pady=(2,8))
    canvas = tk.Canvas(win, width=w, height=h, highlightthickness=0, cursor="crosshair")
    canvas.pack(padx=12)
    canvas.create_image(0, 0, anchor="nw", image=preview)
    rects, answer, start = [], [], []
    line = tk.Label(win, bg="#f7f8fb", fg="#28516d")
    line.pack(pady=(6, 6))
    bar = tk.Frame(win, bg="#f7f8fb")
    bar.pack(fill="x", padx=12, pady=(0,12))

    def point(e):
        return max(0,min(w,e.x)), max(0,min(h,e.y))

    def begin(e):
        start[:] = point(e)

    def drag(e):
        if start:
            canvas.delete("draft")
            canvas.create_rectangle(*start, *point(e), outline="#e6681a", width=3, tags="draft")

    def redraw():
        canvas.delete("panel")
        for i,(x,y,r,b) in enumerate(rects,1):
            l,t = x*w/width, y*h/height
            canvas.create_rectangle(l,t,r*w/width,b*h/height,outline="#007196",width=3,tags="panel")
            canvas.create_rectangle(l,t,l+28,t+23,fill="#007196",outline="",tags="panel")
            canvas.create_text(l+14,t+11,text=f"{i:02d}",fill="white",tags="panel")
        count = len(rects)
        message = ("まず1コマ目を囲んでください。中止するとこのページは送信されません。" if not count
                   else f"{count}コマ指定済み。番号が読み順と合えば「この範囲で変換」。直すときは「1つ戻す」。")
        line.configure(text=message, fg="#28516d")
        undo.configure(state="normal" if rects else "disabled")
        ok.configure(state="normal" if rects else "disabled")

    def finish(e):
        canvas.delete("draft")
        if not start:
            return
        x,y = point(e)
        a,b = sorted((start[0],x))
        c,d = sorted((start[1],y))
        start.clear()
        box = (round(a*width/w),round(c*height/h),round(b*width/w),round(d*height/h))
        try:
            validate_panels([*rects, box], width, height)
        except ValueError as exc:
            line.configure(text=f"追加できません。{exc}（指定済み {len(rects)}コマ）", fg="#ad391c")
            return
        rects.append(box)
        redraw()

    def accept():
        answer.extend(rects)
        win.destroy()

    def revert():
        if rects:
            rects.pop()
        redraw()

    undo = tk.Button(bar,text="1つ戻す",command=revert)
    undo.pack(side="left")
    ok = tk.Button(bar,text="この範囲で変換",command=accept,bg="#155270",fg="white")
    ok.pack(side="right")
    tk.Button(bar,text="中止",command=win.destroy).pack(side="right",padx=10)
    canvas.bind("<ButtonPress-1>",begin)
    canvas.bind("<B1-Motion>",drag)
    canvas.bind("<ButtonRelease-1>",finish)
    win.bind("<Escape>",lambda e:win.destroy())
    redraw()
    win.wait_visibility()
    win.grab_set()
    parent.wait_window(win)
    return answer or None
