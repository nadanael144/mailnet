"""tkinter GUI: Compose / Inbox / Account pages; network work runs in a background thread."""
import queue, threading, tkinter as tk
from tkinter import messagebox

from .client import MailClient
from .config import Config
from .notify import desktop_popup
from .validators import is_valid_address

PAPER, FIELD = "#f4f1ea", "#fffdf8"
SIDE, SIDE_ON = "#2b2d31", "#3a3d43"
INK, MUTED, LINE = "#222", "#7a766c", "#d6d1c4"
ACCENT, ACCENT_ON = "#c4572e", "#a34522"
F, FB, FS, FH = ("Segoe UI", 10), ("Segoe UI", 10, "bold"), ("Segoe UI", 9), ("Segoe UI", 15, "bold")

def gui():
    root = tk.Tk()
    root.title("Mailer")
    root.geometry("760x540")
    root.minsize(640, 460)
    root.configure(bg=PAPER)
    root.columnconfigure(1, weight=1)
    root.rowconfigure(0, weight=1)
    tasks, busy = queue.Queue(), False
    client = MailClient(Config.from_env())
    status = tk.StringVar(value="Ready")

    class Btn(tk.Label):
        def __init__(self, parent, text, command, primary=False):
            self.cmd, self.enabled = command, True
            self.bg, self.hover = (ACCENT, ACCENT_ON) if primary else (LINE, "#c4bead")
            super().__init__(parent, text=text, font=FB, bg=self.bg, padx=18, pady=7,
                             fg="white" if primary else INK, cursor="hand2")
            self.bind("<Enter>", lambda e: self.config(bg=self.hover if self.enabled else "#e2ddd0"))
            self.bind("<Leave>", lambda e: self.config(bg=self.bg if self.enabled else "#e2ddd0"))
            self.bind("<Button-1>", lambda e: self.cmd() if self.enabled else None)
        def enable(self, value):
            self.enabled = value
            self.config(bg=self.bg if value else "#e2ddd0", cursor="hand2" if value else "arrow")

    def entry(parent, show=""):
        return tk.Entry(parent, font=F, bg=FIELD, fg=INK, insertbackground=INK, relief="flat",
                        show=show, highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT)
    def textbox(parent, **kw):
        return tk.Text(parent, font=F, bg=FIELD, fg=INK, relief="flat", wrap="word", padx=8, pady=8,
                       highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT, **kw)
    side = tk.Frame(root, bg=SIDE, width=170)
    side.grid(row=0, column=0, sticky="ns")
    side.grid_propagate(False)
    tk.Label(side, text="mailer", font=("Segoe UI", 16, "bold"), bg=SIDE, fg="white", anchor="w").pack(fill="x", padx=20, pady=(22, 0))
    who = tk.Label(side, text="No account", font=FS, bg=SIDE, fg="#9a9a9a", anchor="w", wraplength=140, justify="left")
    who.pack(fill="x", padx=20, pady=(2, 20))
    content = tk.Frame(root, bg=PAPER)
    content.grid(row=0, column=1, sticky="nsew")
    content.columnconfigure(0, weight=1)
    content.rowconfigure(0, weight=1)

    def page(title):
        f = tk.Frame(content, bg=PAPER, padx=28, pady=22)
        f.grid(row=0, column=0, sticky="nsew")
        f.columnconfigure(0, weight=1)
        tk.Label(f, text=title, font=FH, bg=PAPER, fg=INK).grid(row=0, column=0, sticky="w", pady=(0, 14))
        return f
    def field(parent, label, row, show=""):
        tk.Label(parent, text=label, font=FS, bg=PAPER, fg=MUTED).grid(row=row, column=0, sticky="w")
        e = entry(parent, show)
        e.grid(row=row+1, column=0, sticky="ew", ipady=5, pady=(2, 10))
        return e

    compose = page("New message")
    compose.rowconfigure(5, weight=1)
    to_e, subj_e = field(compose, "To", 1), field(compose, "Subject", 3)
    body = textbox(compose, height=8, undo=True)
    body.grid(row=5, column=0, sticky="nsew", pady=(2, 12))
    bar = tk.Frame(compose, bg=PAPER)
    bar.grid(row=6, column=0, sticky="e")

    inbox = page("Latest email")
    inbox.rowconfigure(3, weight=1)
    subject_var = tk.StringVar(value="Nothing loaded yet")
    tk.Label(inbox, textvariable=subject_var, font=("Segoe UI", 11, "bold"), bg=PAPER, fg=INK,
             anchor="w", wraplength=480, justify="left").grid(row=1, column=0, sticky="w")
    tk.Frame(inbox, bg=LINE, height=1).grid(row=2, column=0, sticky="ew", pady=10)
    output = textbox(inbox, state="disabled")
    output.configure(font=("Consolas", 10))
    output.grid(row=3, column=0, sticky="nsew")

    account = page("Account")
    user_e = field(account, "Gmail address", 1)
    password_e = field(account, "App password", 3, show="*")
    def toggle_password(event=None):
        hidden = password_e.cget("show") == "*"
        password_e.config(show="" if hidden else "*")
        pw_link.config(text="hide password" if hidden else "show password")
    pw_link = tk.Label(account, text="show password", font=FS, bg=PAPER, fg=ACCENT, cursor="hand2")
    pw_link.grid(row=5, column=0, sticky="w")
    pw_link.bind("<Button-1>", toggle_password)

    pages, nav = {"Compose": compose, "Inbox": inbox, "Account": account}, {}
    def show(name):
        pages[name].tkraise()
        for n, lbl in nav.items():
            lbl.config(bg=SIDE_ON if n == name else SIDE, fg="white" if n == name else "#b5b5b5")
    for name in pages:
        nav[name] = tk.Label(side, text=name, font=F, bg=SIDE, fg="#b5b5b5", anchor="w",
                             padx=20, pady=10, cursor="hand2")
        nav[name].pack(fill="x")
        nav[name].bind("<Button-1>", lambda e, n=name: show(n))
    tk.Label(root, textvariable=status, font=FS, bg=LINE, fg=INK, anchor="w", padx=12, pady=4).grid(
        row=1, column=0, columnspan=2, sticky="ew")

    def credentials():
        user, pw = user_e.get().strip(), password_e.get().strip()
        if not is_valid_address(user) or not pw:
            show("Account")
            messagebox.showwarning("Account", "Enter a valid Gmail address and your App Password.")
            return None
        who.config(text=user)
        return user, pw
    def run(label, fn):
        nonlocal busy
        if busy: return
        busy = True
        send_btn.enable(False)
        fetch_btn.enable(False)
        status.set(label + "...")
        def worker():
            try: tasks.put(("ok", label, fn()))
            except Exception as exc: tasks.put(("error", label, str(exc)))
        threading.Thread(target=worker, daemon=True).start()
    def clear():
        for e in (to_e, subj_e): e.delete(0, "end")
        body.delete("1.0", "end")
        to_e.focus_set()
    def send(event=None):
        creds = credentials()
        if not creds: return "break"
        recipient = to_e.get().strip()
        subject = subj_e.get().strip() or "(no subject)"
        text = body.get("1.0", "end-1c").strip()
        if not is_valid_address(recipient):
            show("Compose")
            to_e.focus_set()
            messagebox.showwarning("Compose", "The recipient address isn't valid.")
        elif text or messagebox.askyesno("Compose", "The message is empty. Send it anyway?"):
            run("Sending", lambda: client.send(recipient, subject, text, *creds))
        return "break"
    def fetch(event=None):
        creds = credentials()
        if creds:
            show("Inbox")
            run("Fetching", lambda: client.fetch(*creds))
        return "break"
    def notify(title, msg):
        desktop_popup(title, msg)
    def poll():
        nonlocal busy
        try:
            while True:
                kind, label, result = tasks.get_nowait()
                busy = False
                send_btn.enable(True)
                fetch_btn.enable(True)
                if kind == "error":
                    status.set(label + " failed")
                    messagebox.showerror("Mailer", result)
                elif label == "Sending" and result:
                    status.set("Email sent")
                    notify("Mailer", "Email sent")
                    clear()
                elif label == "Sending":
                    status.set("Sending failed")
                    messagebox.showerror("Mailer", "Couldn't send. Check credentials and connection.")
                else:
                    if result:
                        subject = result.subject
                        text = f"From: {result.sender}\nDate: {result.date}\n\n{result.body}"
                    else:
                        subject, text = "", ""
                    subject_var.set(subject or ("(no subject)" if text else "Inbox is empty"))
                    output.config(state="normal")
                    output.delete("1.0", "end")
                    output.insert("1.0", text or "")
                    output.config(state="disabled")
                    status.set("Latest email loaded" if (subject or text) else "No emails found")
                    if subject or text: notify("New email", subject or "You have a new email")
        except queue.Empty:
            pass
        root.after(100, poll)

    send_btn = Btn(bar, "Send", send, primary=True)
    send_btn.pack(side="right")
    Btn(bar, "Clear", clear).pack(side="right", padx=(0, 8))
    fetch_btn = Btn(inbox, "Fetch", fetch, primary=True)
    fetch_btn.place(relx=1.0, x=-28, y=22, anchor="ne")
    root.bind("<Control-Return>", send)
    root.bind("<F5>", fetch)
    show("Compose")
    to_e.focus_set()
    root.after(100, poll)
    root.mainloop()

if __name__ == "__main__":
    gui()
