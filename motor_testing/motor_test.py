import customtkinter as ctk
from tkinter import messagebox
import serial
import serial.tools.list_ports
import threading
import time

# ============================================================
# Appearance
# ============================================================

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# ============================================================
# Window
# ============================================================

root = ctk.CTk()

root.title("AM32 Control Lab")

root.geometry("1200x850")

root.minsize(1200,850)

# ============================================================
# Globals
# ============================================================

ser = None

connected = False

continuous = False

# ============================================================
# Main Layout
# ============================================================

title = ctk.CTkLabel(
    root,
    text="🚀 AM32 CONTROL LAB",
    font=("Segoe UI",32,"bold")
)

title.pack(pady=(15,5))

subtitle = ctk.CTkLabel(
    root,
    text="BLDC Test Bench",
    font=("Segoe UI",15)
)

subtitle.pack()

content = ctk.CTkFrame(root)

content.pack(
    fill="both",
    expand=True,
    padx=20,
    pady=15
)

leftPanel = ctk.CTkFrame(
    content,
    width=260
)

leftPanel.pack(
    side="left",
    fill="y",
    padx=15,
    pady=15
)

leftPanel.pack_propagate(False)

rightPanel = ctk.CTkFrame(content)

rightPanel.pack(
    side="left",
    fill="both",
    expand=True,
    padx=15,
    pady=15
)

# ============================================================
# Connection
# ============================================================

connectionTitle = ctk.CTkLabel(
    leftPanel,
    text="Connection",
    font=("Segoe UI",22,"bold")
)

connectionTitle.pack(pady=(20,10))

portVar = ctk.StringVar()

portBox = ctk.CTkComboBox(
    leftPanel,
    variable=portVar,
    width=180
)

portBox.pack(pady=8)

statusLabel = ctk.CTkLabel(
    leftPanel,
    text="● Disconnected",
    text_color="red",
    font=("Segoe UI",16)
)

statusLabel.pack(pady=(5,20))

# ============================================================
# Logging
# ============================================================

def log(message):

    now = time.strftime("%H:%M:%S")

    terminal.configure(state="normal")

    terminal.insert(
        "end",
        f"[{now}] {message}\n"
    )

    terminal.see("end")

    terminal.configure(state="disabled")

# ============================================================
# Refresh Ports
# ============================================================

def refresh_ports():

    ports = serial.tools.list_ports.comports()

    names = [p.device for p in ports]

    if not names:

        names = ["No Ports"]

    portBox.configure(values=names)

    portBox.set(names[0])

    log("Ports refreshed.")

# ============================================================
# Connect
# ============================================================

def connect():

    global ser
    global connected

    if connected:

        return

    try:

        ser = serial.Serial(
            portBox.get(),
            115200,
            timeout=0.1
        )

        time.sleep(2)

        connected = True

        statusLabel.configure(
            text="● Connected",
            text_color="lime"
        )

        log("Connected.")

    except Exception as e:

        messagebox.showerror(
            "Connection Error",
            str(e)
        )

# ============================================================
# Disconnect
# ============================================================

def disconnect():

    global connected

    connected = False

    try:

        ser.close()

    except:
        pass

    statusLabel.configure(
        text="● Disconnected",
        text_color="red"
    )

    log("Disconnected.")

# ============================================================
# Send Command
# ============================================================

def send(cmd):

    if not connected:

        log("Not Connected")

        return

    try:

        ser.write(
            (cmd+"\n").encode()
        )

        log("> "+cmd)

    except Exception as e:

        log(str(e))

# ============================================================
# Serial Reader
# ============================================================

def serial_reader():

    while True:

        if connected:

            try:

                if ser.in_waiting:

                    msg = ser.readline().decode().strip()

                    if msg:

                        log(msg)

            except:
                pass

        time.sleep(0.02)

threading.Thread(
    target=serial_reader,
    daemon=True
).start()

# ============================================================
# Buttons
# ============================================================

refreshButton = ctk.CTkButton(
    leftPanel,
    text="Refresh",
    command=refresh_ports
)

refreshButton.pack(
    pady=4
)

connectButton = ctk.CTkButton(
    leftPanel,
    text="Connect",
    command=connect
)

connectButton.pack(
    pady=4
)

disconnectButton = ctk.CTkButton(
    leftPanel,
    text="Disconnect",
    command=disconnect
)

disconnectButton.pack(
    pady=4
)

# ============================================================
# Direction
# ============================================================

directionTitle = ctk.CTkLabel(
    leftPanel,
    text="Direction",
    font=("Segoe UI",20,"bold")
)

directionTitle.pack(
    pady=(25,10)
)

directionVar = ctk.StringVar(
    value="Forward"
)

forward = ctk.CTkRadioButton(
    leftPanel,
    text="Forward",
    variable=directionVar,
    value="Forward"
)

forward.pack(anchor="w", padx=40)

reverse = ctk.CTkRadioButton(
    leftPanel,
    text="Reverse",
    variable=directionVar,
    value="Reverse"
)

reverse.pack(anchor="w", padx=40)

# ============================================================
# Serial Monitor
# ============================================================

terminalTitle = ctk.CTkLabel(
    root,
    text="Serial Monitor",
    font=("Segoe UI",20,"bold")
)

terminalTitle.pack()

terminal = ctk.CTkTextbox(
    root,
    height=220,
    font=("Consolas",13)
)

terminal.pack(
    fill="x",
    padx=20,
    pady=(5,20)
)

terminal.configure(state="disabled")

refresh_ports()

# ============================================================
# Motor Control
# ============================================================

motorTitle = ctk.CTkLabel(
    rightPanel,
    text="Motor Control",
    font=("Segoe UI",24,"bold")
)

motorTitle.pack(pady=(20,10))

# ------------------------------------------------------------
# Live PWM Display
# ------------------------------------------------------------

pwmVar = ctk.StringVar(value="1500 μs")

pwmLabel = ctk.CTkLabel(
    rightPanel,
    textvariable=pwmVar,
    font=("Segoe UI",26,"bold"),
    text_color="#4FC3F7"
)

pwmLabel.pack()

# ------------------------------------------------------------
# Throttle
# ------------------------------------------------------------

ctk.CTkLabel(
    rightPanel,
    text="Throttle (%)",
    font=("Segoe UI",18)
).pack()

def updateThrottle(value):

    value = float(value)

    if directionVar.get() == "Forward":
        pwm = int(1500 + value * 3.5)
    else:
        pwm = int(1500 - value * 3.5)

    pwmVar.set(f"{pwm} μs")

throttleSlider = ctk.CTkSlider(
    rightPanel,
    from_=0,
    to=100,
    number_of_steps=100,
    width=650,
    command=updateThrottle
)

throttleSlider.set(50)

throttleSlider.pack(pady=(5,20))

# ------------------------------------------------------------
# Duration
# ------------------------------------------------------------

durationValue = ctk.StringVar(value="2.0 s")

ctk.CTkLabel(
    rightPanel,
    text="Spin Duration",
    font=("Segoe UI",18)
).pack()

durationSlider = ctk.CTkSlider(
    rightPanel,
    from_=0.5,
    to=10,
    number_of_steps=95,
    width=650
)

durationSlider.set(2)

durationSlider.pack()

durationLabel = ctk.CTkLabel(
    rightPanel,
    textvariable=durationValue
)

durationLabel.pack()

durationSlider.configure(
    command=lambda v: durationValue.set(f"{float(v):.1f} s")
)

# ------------------------------------------------------------
# Acceleration
# ------------------------------------------------------------

accelValue = ctk.StringVar(value="1.0 s")

ctk.CTkLabel(
    rightPanel,
    text="Acceleration Time",
    font=("Segoe UI",18)
).pack(pady=(15,0))

accelSlider = ctk.CTkSlider(
    rightPanel,
    from_=0.2,
    to=5,
    number_of_steps=48,
    width=650
)

accelSlider.set(1)

accelSlider.pack()

accelLabel = ctk.CTkLabel(
    rightPanel,
    textvariable=accelValue
)

accelLabel.pack()

accelSlider.configure(
    command=lambda v: accelValue.set(f"{float(v):.1f} s")
)

# ------------------------------------------------------------
# Deceleration
# ------------------------------------------------------------

decelValue = ctk.StringVar(value="1.5 s")

ctk.CTkLabel(
    rightPanel,
    text="Deceleration Time",
    font=("Segoe UI",18)
).pack(pady=(15,0))

decelSlider = ctk.CTkSlider(
    rightPanel,
    from_=0.2,
    to=5,
    number_of_steps=48,
    width=650
)

decelSlider.set(1.5)

decelSlider.pack()

decelLabel = ctk.CTkLabel(
    rightPanel,
    textvariable=decelValue
)

decelLabel.pack()

decelSlider.configure(
    command=lambda v: decelValue.set(f"{float(v):.1f} s")
)

# ------------------------------------------------------------
# Neutral Pause
# ------------------------------------------------------------

pauseValue = ctk.StringVar(value="250 ms")

ctk.CTkLabel(
    rightPanel,
    text="Neutral Pause",
    font=("Segoe UI",18)
).pack(pady=(15,0))

pauseSlider = ctk.CTkSlider(
    rightPanel,
    from_=0,
    to=1000,
    number_of_steps=100,
    width=650
)

pauseSlider.set(250)

pauseSlider.pack()

pauseLabel = ctk.CTkLabel(
    rightPanel,
    textvariable=pauseValue
)

pauseLabel.pack()

pauseSlider.configure(
    command=lambda v: pauseValue.set(f"{int(float(v))} ms")
)

# ============================================================
# Commands
# ============================================================

def go():

    throttle = throttleSlider.get()

    if directionVar.get() == "Forward":
        pwm = int(1500 + throttle * 3.5)
    else:
        pwm = int(1500 - throttle * 3.5)

    duration = int(durationSlider.get() * 1000)

    accel = int(accelSlider.get() * 1000)

    decel = int(decelSlider.get() * 1000)

    pause = int(pauseSlider.get())

    send(f"{pwm},{duration},{accel},{decel},{pause}")

def stop():

    send("STOP")

def continuousLoop():

    global continuous

    while continuous:

        go()

        total = (
            accelSlider.get()
            + durationSlider.get()
            + decelSlider.get()
            + pauseSlider.get()/1000
            + 0.25
        )

        time.sleep(total)

def toggleContinuous():

    global continuous

    if continuous:

        continuous = False

        continuousButton.configure(
            text="Continuous"
        )

        return

    continuous = True

    continuousButton.configure(
        text="Stop Continuous"
    )

    threading.Thread(
        target=continuousLoop,
        daemon=True
    ).start()

# ============================================================
# Control Buttons
# ============================================================

buttonFrame = ctk.CTkFrame(rightPanel)

buttonFrame.pack(
    pady=30
)

goButton = ctk.CTkButton(
    buttonFrame,
    text="🚀 GO",
    width=180,
    height=55,
    fg_color="#16A34A",
    hover_color="#22C55E",
    font=("Segoe UI",18,"bold"),
    command=go
)

goButton.grid(
    row=0,
    column=0,
    padx=12
)

continuousButton = ctk.CTkButton(
    buttonFrame,
    text="🔁 Continuous",
    width=180,
    height=55,
    fg_color="#2563EB",
    hover_color="#3B82F6",
    font=("Segoe UI",18,"bold"),
    command=toggleContinuous
)

continuousButton.grid(
    row=0,
    column=1,
    padx=12
)

stopButton = ctk.CTkButton(
    buttonFrame,
    text="🟥 STOP",
    width=180,
    height=55,
    fg_color="#DC2626",
    hover_color="#EF4444",
    font=("Segoe UI",18,"bold"),
    command=stop
)

stopButton.grid(
    row=0,
    column=2,
    padx=12
)

# ------------------------------------------------------------
# Initialize display
# ------------------------------------------------------------

updateThrottle(throttleSlider.get())

log("AM32 Control Lab Ready.")
log("Connect your Arduino and press GO.")

root.mainloop()