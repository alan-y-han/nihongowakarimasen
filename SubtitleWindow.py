import queue
import tkinter as tk
from tkinter import ttk

from Furigana import annotate
from MessageBus import MessageBus, MessageType
from TranscribedPhrase import AsrStatus, isLabeledSpeaker

# colours
background = "#16181d"
toolbarBackground = "#1f2229"
buttonBackground = "#2a2e37"
buttonHover = "#363b46"
accent = "#4c8dff"
textColour = "#eceff4"
furiganaColour = "#8fa3bf"
englishColour = "#a3acb9"
liveColour = "#7b8494"
waitingColour = "#6f8fbf"
mutedColour = "#9aa3b2"

statusStyles = {
    "live": ("Live", "#3fb950"),
    "paused": ("Paused", "#d29922"),
    "reconnecting": ("Reconnecting...", "#58a6ff"),
    "replay": ("Replay", "#bc8cff"),
}

maxLines = 300 # older lines are dropped from the window (the transcript file keeps everything)


class FlatButton(tk.Label):
    """Label styled as a flat button, since tk.Button can't be themed nicely on Windows."""

    def __init__(self, parent, text, command):
        super().__init__(parent, text=text, bg=buttonBackground, fg=textColour, font=("Segoe UI", 10),
                         padx=12, pady=5, cursor="hand2")
        self.command = command
        self.active = False
        self.bind("<Button-1>", lambda e: self.command())
        self.bind("<Enter>", lambda e: self.config(bg=self.hoverColour()))
        self.bind("<Leave>", lambda e: self.config(bg=self.normalColour()))

    def normalColour(self):
        return accent if self.active else buttonBackground

    def hoverColour(self):
        return "#5e9bff" if self.active else buttonHover

    def setActive(self, active):
        self.active = active
        self.config(bg=self.normalColour())


class SubtitleWindow:
    """
    Subtitle window for --ui window. Runs on the main thread (tkinter requirement)
    while the asyncio pipeline runs in a background thread.
    Bus callbacks only push events into a queue, which the window polls every 50ms.

    Finished lines are appended to a Text widget once and never touched again; only the
    "live" area at the bottom (words still being spoken, or "Correcting...") is rewritten.
    Rebuilding everything on each update is what made the window flicker.
    """

    def __init__(self, messageBus: MessageBus, mode, showFurigana, eventLoop):
        self.bus = messageBus
        self.mode = mode
        self.showFurigana = showFurigana
        self.eventLoop = eventLoop
        self.events = queue.Queue()
        self.lines = [] # (jpText, enText or None), oldest first
        self.lineWidgets = [] # furigana widgets per line, so they can be destroyed when the line is dropped
        self.inProgressText = "" # transcribe mode: words of the line still being spoken
        self.pendingOpenAI = 0 # improve/translate mode: lines sent that haven't come back yet
        self.paused = False
        self.fontSize = 20
        self.alwaysOnTop = False
        self.followLatest = True # stays at the bottom until the user scrolls up

        self.root = tk.Tk()
        self.root.title("nihongo wakarimasen")
        self.root.geometry("960x540")
        self.root.configure(bg=background)
        self.buildToolbar()
        self.buildTextArea()
        self.applyFonts()
        self.root.bind("<space>", lambda e: self.togglePause())
        self.root.bind("<End>", lambda e: self.jumpToLatest())

        self.bus.subscribe(MessageType.ASR_FINAL)(self.queueEvent("word"))
        self.bus.subscribe(MessageType.SUBTITLE_CHUNK)(self.queueEvent("chunk"))
        self.bus.subscribe(MessageType.IMPROVED_PHRASE)(self.queueEvent("improved"))
        self.bus.subscribe(MessageType.TRANSLATED_PHRASE_FINAL)(self.queueEvent("translated"))
        self.bus.subscribe(MessageType.ASR_STATUS)(self.queueEvent("status"))
        self.bus.subscribe(MessageType.REPLAY_START)(self.queueEvent("replayStart"))
        self.bus.subscribe(MessageType.REPLAY_END)(self.queueEvent("replayEnd"))

    def queueEvent(self, kind):
        # called on the asyncio thread, so don't touch tkinter here
        async def callback(data):
            self.events.put((kind, data))
        return callback

    def buildToolbar(self):
        toolbar = tk.Frame(self.root, bg=toolbarBackground, padx=10, pady=8)
        toolbar.pack(side=tk.TOP, fill=tk.X)

        FlatButton(toolbar, "A−", lambda: self.changeFontSize(-2)).pack(side=tk.LEFT, padx=(0, 2))
        FlatButton(toolbar, "A+", lambda: self.changeFontSize(2)).pack(side=tk.LEFT, padx=(0, 10))
        self.furiganaButton = FlatButton(toolbar, "Furigana", self.toggleFurigana)
        self.furiganaButton.pack(side=tk.LEFT, padx=2)
        self.alwaysOnTopButton = FlatButton(toolbar, "Always on top", self.toggleAlwaysOnTop)
        self.alwaysOnTopButton.pack(side=tk.LEFT, padx=2)
        self.pauseButton = FlatButton(toolbar, "Pause", self.togglePause)
        self.pauseButton.pack(side=tk.LEFT, padx=(10, 2))

        self.statusLabel = tk.Label(toolbar, text="Starting", bg=toolbarBackground, fg=mutedColour,
                                    font=("Segoe UI", 10))
        self.statusLabel.pack(side=tk.RIGHT)
        self.statusDot = tk.Label(toolbar, text="●", bg=toolbarBackground, fg=mutedColour, font=("Segoe UI", 10))
        self.statusDot.pack(side=tk.RIGHT, padx=(0, 4))
        self.updateToggleButtons()

    def buildTextArea(self):
        area = tk.Frame(self.root, bg=background)
        area.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("Dark.Vertical.TScrollbar", background=buttonBackground, troughcolor=background,
                        bordercolor=background, lightcolor=buttonBackground, darkcolor=buttonBackground,
                        arrowcolor=mutedColour, gripcount=0)
        style.map("Dark.Vertical.TScrollbar", background=[("active", buttonHover)])

        self.scrollbar = ttk.Scrollbar(area, orient=tk.VERTICAL, style="Dark.Vertical.TScrollbar",
                                       command=self.onScrollbar)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Text widget handles wrapping (including the furigana pieces) and scrolling for us
        self.text = tk.Text(area, bg=background, fg=textColour, bd=0, highlightthickness=0,
                            wrap=tk.CHAR, padx=24, pady=16, cursor="arrow",
                            yscrollcommand=self.scrollbar.set, insertwidth=0)
        self.text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        # everything after the "live" mark is the live area; finished lines are inserted at the mark.
        # Use "end-1c" rather than "end": Text always keeps one trailing newline after "end-1c".
        self.text.mark_set("live", "end-1c")
        self.text.mark_gravity("live", tk.RIGHT)
        self.text.configure(state=tk.DISABLED)

        self.text.bind("<MouseWheel>", self.onMouseWheel) # overrides Text's own wheel scrolling
        self.root.bind_all("<MouseWheel>", self.onMouseWheel) # furigana labels inside the text

        # floating pill shown while scrolled up
        self.latestButton = FlatButton(area, "↓ Latest", self.jumpToLatest)
        self.latestButton.setActive(True)

    def applyFonts(self):
        self.jpFont = ("Yu Gothic UI", self.fontSize)
        self.furiganaFont = ("Yu Gothic UI", max(8, self.fontSize // 2))
        lineGap = max(8, self.fontSize // 2)
        self.text.tag_configure("jp", font=self.jpFont, foreground=textColour, spacing3=2)
        self.text.tag_configure("en", font=("Segoe UI", max(10, self.fontSize - 5)), foreground=englishColour,
                                spacing3=2)
        self.text.tag_configure("gap", font=("Segoe UI", 2), spacing3=lineGap)
        self.text.tag_configure("live", font=(*self.jpFont, "italic"), foreground=liveColour)
        self.text.tag_configure("waiting", font=("Segoe UI", max(10, self.fontSize - 6), "italic"),
                                foreground=waitingColour)

    def run(self):
        self.pollEvents()
        self.root.mainloop()

    def pollEvents(self):
        liveChanged = False
        while not self.events.empty():
            kind, data = self.events.get()
            liveChanged = self.handleEvent(kind, data) or liveChanged
        if liveChanged:
            self.renderLiveArea()
        self.root.after(50, self.pollEvents)

    def handleEvent(self, kind, data):
        """Returns True if the live area at the bottom needs to be redrawn."""
        if kind == "word" and self.mode == "transcribe":
            self.inProgressText += data.text
            return True

        if kind == "chunk":
            self.inProgressText = ""
            if self.mode == "transcribe":
                self.addLine(data.text, speaker=data.speaker)
            else:
                # improve/translate: don't show the raw line, wait for the processed one
                self.pendingOpenAI += 1
            return True

        if kind == "improved":
            self.pendingOpenAI = max(0, self.pendingOpenAI - 1)
            self.addLine(data.text, speaker=data.speaker)
            return True

        if kind == "translated":
            self.pendingOpenAI = max(0, self.pendingOpenAI - 1)
            self.addLine(data.jpText or "", data.text, speaker=data.speaker)
            return True

        if kind == "status":
            self.setStatus(data)
        elif kind == "replayStart":
            self.setStatus(AsrStatus("replay"))
        elif kind == "replayEnd":
            self.setStatus(AsrStatus("live"))
        return False

    def setStatus(self, status: AsrStatus):
        if status.state == "paused":
            self.paused = True
        elif status.state == "live":
            self.paused = False
        self.pauseButton.config(text="Resume" if self.paused else "Pause")
        label, colour = statusStyles.get(status.state, (status.state, mutedColour))
        self.statusLabel.config(text=label)
        self.statusDot.config(fg=colour)

    # --- drawing ---

    def addLine(self, jpText, enText=None, speaker=None):
        self.lines.append((jpText, enText, speaker))
        self.text.configure(state=tk.NORMAL)
        self.lineWidgets.append(self.insertLine(jpText, enText, speaker))
        if len(self.lines) > maxLines:
            self.dropOldestLine()
        self.text.configure(state=tk.DISABLED)
        self.scrollIfFollowing()

    def insertLine(self, jpText, enText, speaker=None):
        """Inserts one finished line just above the live area. Returns the widgets it created."""
        widgets = []
        if isLabeledSpeaker(speaker):
            self.text.insert("live", f"{speaker}: ", "jp")
        if self.showFurigana:
            for piece, reading in annotate(jpText):
                column = tk.Frame(self.text, bg=background, bd=0)
                tk.Label(column, text=reading or " ", font=self.furiganaFont, fg=furiganaColour, bg=background,
                         bd=0, padx=0, pady=0).pack()
                tk.Label(column, text=piece, font=self.jpFont, fg=textColour, bg=background,
                         bd=0, padx=0, pady=0).pack()
                self.text.window_create("live", window=column, align=tk.BOTTOM)
                widgets.append(column)
            self.text.insert("live", "\n", "jp")
        else:
            self.text.insert("live", jpText + "\n", "jp")
        if enText:
            self.text.insert("live", enText + "\n", "en")
        self.text.insert("live", "\n", "gap")
        return widgets

    def dropOldestLine(self):
        _, enText, _speaker = self.lines.pop(0)
        for widget in self.lineWidgets.pop(0):
            widget.destroy()
        textLines = 3 if enText else 2 # jp + optional en + gap
        self.text.delete("1.0", f"{textLines + 1}.0")

    def renderLiveArea(self):
        """Rewrites only the bottom area; finished lines above it are untouched."""
        self.text.configure(state=tk.NORMAL)
        self.text.delete("live", "end-1c")
        liveStart = self.text.index("live")
        if self.mode == "transcribe" and self.inProgressText:
            self.text.insert("live", self.inProgressText, "live")
        elif self.pendingOpenAI:
            self.text.insert("live", "Correcting..." if self.mode == "improve" else "Translating...", "waiting")
        self.text.mark_set("live", liveStart)
        self.text.configure(state=tk.DISABLED)
        self.scrollIfFollowing()

    def redrawAll(self):
        # only for font size / furigana changes
        for widgets in self.lineWidgets:
            for widget in widgets:
                widget.destroy()
        self.text.configure(state=tk.NORMAL)
        self.text.delete("1.0", "end")
        self.text.mark_set("live", "end-1c")
        self.lineWidgets = [self.insertLine(jp, en, speaker) for jp, en, speaker in self.lines]
        self.text.configure(state=tk.DISABLED)
        self.renderLiveArea()

    # --- scrolling ---

    def scrollIfFollowing(self):
        if not self.followLatest:
            return
        # furigana widgets are sized lazily, so scroll again once layout has settled
        self.text.yview_moveto(1.0)
        self.root.after_idle(lambda: self.followLatest and self.text.yview_moveto(1.0))

    def userScrolled(self):
        # only user actions change followLatest; content being added must not turn it off
        self.followLatest = self.text.yview()[1] >= 0.999
        if self.followLatest:
            self.latestButton.place_forget()
        else:
            self.latestButton.place(relx=1.0, rely=1.0, x=-28, y=-16, anchor="se")

    def onScrollbar(self, *args):
        self.text.yview(*args)
        self.userScrolled()

    def onMouseWheel(self, event):
        self.text.yview_scroll(int(-event.delta / 120) * 2, "units")
        self.userScrolled()
        return "break"

    def jumpToLatest(self):
        self.followLatest = True
        self.latestButton.place_forget()
        self.scrollIfFollowing()

    # --- toolbar actions ---

    def changeFontSize(self, delta):
        self.fontSize = min(48, max(12, self.fontSize + delta))
        self.applyFonts()
        self.redrawAll()

    def toggleFurigana(self):
        self.showFurigana = not self.showFurigana
        self.updateToggleButtons()
        self.redrawAll()

    def toggleAlwaysOnTop(self):
        self.alwaysOnTop = not self.alwaysOnTop
        self.root.attributes("-topmost", self.alwaysOnTop)
        self.updateToggleButtons()

    def updateToggleButtons(self):
        self.furiganaButton.setActive(self.showFurigana)
        self.alwaysOnTopButton.setActive(self.alwaysOnTop)

    def togglePause(self):
        # bus.publish has to run on the asyncio thread
        messageType = MessageType.ASR_RESUME if self.paused else MessageType.ASR_PAUSE
        self.eventLoop.call_soon_threadsafe(self.bus.publish, messageType)
