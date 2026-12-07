from tkinter import *
from tkinter import messagebox, filedialog
from datetime import datetime
from email.message import EmailMessage
import smtplib
import threading
import cv2
import time
import os
import sys
import subprocess

PASSWORD = '122006'
LOG_FILE = 'failed_attempts.log'
CAPTURES_DIR = 'captures'
TARGET_CONFIG_FILE = 'target_path.txt'

# ===== Email Alert Configuration =====
EMAIL_ALERT_CONFIG = {
    'enabled': True,
    'smtp_server': 'smtp.gmail.com',
    'smtp_port': 587,
    'sender_email': '',        # مثال: 'your_email@gmail.com'
    'app_password': '',        # كلمة مرور التطبيق (App Password) وليس كلمة المرور العادية
    'recipient_email': ''      # البريد المستقبِل للتنبيه (يمكن أن يكون نفس البريد المرسل)
}

root = Tk()
root.geometry('290x500')
root.title('Screen lock [sara]')
root.resizable(False, False)

try:
    root.iconbitmap('icon.ico')
except Exception:
    pass


# ===== Target Path Helpers =====
def load_saved_target():
    if os.path.exists(TARGET_CONFIG_FILE):
        with open(TARGET_CONFIG_FILE, 'r', encoding='utf-8') as f:
            path = f.read().strip()
            if path:
                return path
    return ''


def save_target_path(path):
    with open(TARGET_CONFIG_FILE, 'w', encoding='utf-8') as f:
        f.write(path.strip())


def launch_target(path):
    if not path:
        messagebox.showwarning('تنبيه', 'لم يتم تحديد برنامج أو ملف بعد. اختر ملفًا أو برنامجًا أولًا.')
        return False

    if not os.path.exists(path):
        messagebox.showerror('خطأ في المسار', f'الملف أو البرنامج غير موجود:\n{path}')
        return False

    try:
        if sys.platform.startswith('win'):
            os.startfile(path)
        elif sys.platform == 'darwin':
            subprocess.Popen(['open', path])
        else:
            subprocess.Popen(['xdg-open', path])
        return True
    except Exception as e:
        messagebox.showerror('تعذر الفتح', f'حدث خطأ أثناء محاولة فتح العنصر:\n{e}')
        return False


# ===== Logging, Camera & Email Helpers =====
def log_failed_attempt(entered_pass, image_name):
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = f"[{timestamp}] | Attempt: {entered_pass if entered_pass else '<empty>'} | Image: {image_name}\n"
    with open(LOG_FILE, 'a', encoding='utf-8') as log_file:
        log_file.write(line)


def capture_intruder(timestamp_tag):
    os.makedirs(CAPTURES_DIR, exist_ok=True)
    image_filename = f"lock_{timestamp_tag}.png"
    image_path = os.path.join(CAPTURES_DIR, image_filename)

    cam = cv2.VideoCapture(0)
    if not cam.isOpened():
        return None

    time.sleep(0.2)
    ret, frame = cam.read()
    cam.release()

    if ret and frame is not None:
        cv2.imwrite(image_path, frame)
        return image_path
    return None


def _send_email_worker(entered_pass, image_path, timestamp_str):
    cfg = EMAIL_ALERT_CONFIG
    if not cfg.get('enabled'):
        return

    sender = cfg.get('sender_email', '').strip()
    password = cfg.get('app_password', '').strip()
    recipient = cfg.get('recipient_email', '').strip() or sender
    server = cfg.get('smtp_server', 'smtp.gmail.com').strip()
    port = int(cfg.get('smtp_port', 587))

    if not sender or not password or not recipient:
        return

    msg = EmailMessage()
    msg['Subject'] = f"تنبيه أمني: محاولة دخول خاطئة - {timestamp_str}"
    msg['From'] = sender
    msg['To'] = recipient
    msg.set_content(
        f"تم رصد محاولة دخول خاطئة على برنامج Screen lock [sara].\n\n"
        f"الوقت: {timestamp_str}\n"
        f"المحاولة المدخلة: {entered_pass if entered_pass else '<empty>'}\n"
        f"حالة الصورة: {'مرفقة' if (image_path and os.path.exists(image_path)) else 'غير متاحة'}\n"
    )

    if image_path and os.path.exists(image_path):
        with open(image_path, 'rb') as img_file:
            img_data = img_file.read()
        msg.add_attachment(
            img_data,
            maintype='image',
            subtype='png',
            filename=os.path.basename(image_path)
        )

    try:
        with smtplib.SMTP(server, port, timeout=15) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
            smtp.login(sender, password)
            smtp.send_message(msg)
    except Exception:
        pass


def send_alert_email_async(entered_pass, image_path, timestamp_str):
    threading.Thread(
        target=_send_email_worker,
        args=(entered_pass, image_path, timestamp_str),
        daemon=True
    ).start()


def load_photo_for_tkinter(image_path, max_w=320, max_h=220):
    photo = PhotoImage(file=image_path)
    w, h = photo.width(), photo.height()
    scale_x = max(1, (w + max_w - 1) // max_w)
    scale_y = max(1, (h + max_h - 1) // max_h)
    scale = max(scale_x, scale_y)
    if scale > 1:
        photo = photo.subsample(scale, scale)
    return photo


# ===== Windows =====
def open_security_logs_window():
    logs_win = Toplevel(root)
    logs_win.title('سجل المحاولات ومعاينة الصور - [sara]')
    logs_win.geometry('720x460')
    logs_win.configure(bg='#F8F9FA')

    current_photo_ref = {'img': None}

    left_frame = Frame(logs_win, bg='white', bd=1, relief=SOLID)
    left_frame.pack(side=LEFT, fill=BOTH, expand=True, padx=10, pady=10)

    Label(
        left_frame, text='سجل المحاولات الخاطئة',
        font=('Arial', 12, 'bold'), bg='#D82148', fg='white', pady=6
    ).pack(fill=X)

    log_text = Text(left_frame, wrap=WORD, font=('Consolas', 9), state=DISABLED, bg='#FFFDFD')
    log_text.pack(fill=BOTH, expand=True, padx=6, pady=6)

    def refresh_logs():
        log_text.config(state=NORMAL)
        log_text.delete('1.0', END)
        if os.path.exists(LOG_FILE):
            with open(LOG_FILE, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                log_text.insert(END, content if content else 'لا توجد محاولات مسجلة حاليًا.')
        else:
            log_text.insert(END, 'لا يوجد ملف سجل حتى الآن.')
        log_text.config(state=DISABLED)

    def clear_logs():
        if messagebox.askyesno('تأكيد المسح', 'هل تريد مسح سجل المحاولات الخاطئة؟'):
            with open(LOG_FILE, 'w', encoding='utf-8') as f:
                f.write('')
            refresh_logs()

    btns_log_frame = Frame(left_frame, bg='white')
    btns_log_frame.pack(fill=X, padx=6, pady=(0, 6))

    Button(btns_log_frame, text='تحديث السجل', command=refresh_logs, bg='#E9ECEF', relief=GROOVE).pack(side=LEFT, padx=3)
    Button(btns_log_frame, text='مسح السجل', command=clear_logs, bg='#FFE3E3', fg='#C92A2A', relief=GROOVE).pack(side=RIGHT, padx=3)

    right_frame = Frame(logs_win, bg='white', bd=1, relief=SOLID, width=340)
    right_frame.pack(side=RIGHT, fill=BOTH, padx=(0, 10), pady=10)
    right_frame.pack_propagate(False)

    Label(
        right_frame, text='الصور الملتقطة',
        font=('Arial', 12, 'bold'), bg='#212529', fg='white', pady=6
    ).pack(fill=X)

    images_listbox = Listbox(right_frame, height=7, font=('Arial', 9))
    images_listbox.pack(fill=X, padx=8, pady=6)

    preview_label = Label(
        right_frame, text='اختر صورة من القائمة لمعاينتها',
        bg='#E9ECEF', fg='#495057', font=('Arial', 10)
    )
    preview_label.pack(fill=BOTH, expand=True, padx=8, pady=(0, 8))

    def show_selected_image(event=None):
        selection = images_listbox.curselection()
        if not selection:
            return
        filename = images_listbox.get(selection[0])
        full_path = os.path.join(CAPTURES_DIR, filename)
        if not os.path.exists(full_path):
            preview_label.config(text='الصورة غير موجودة', image='')
            return
        try:
            photo = load_photo_for_tkinter(full_path)
            current_photo_ref['img'] = photo
            preview_label.config(image=photo, text='')
        except Exception as e:
            preview_label.config(text=f'تعذر عرض الصورة: {e}', image='')

    def refresh_images():
        images_listbox.delete(0, END)
        if os.path.exists(CAPTURES_DIR):
            files = sorted(
                [f for f in os.listdir(CAPTURES_DIR) if f.lower().endswith(('.png', '.gif', '.ppm', '.pgm'))],
                reverse=True
            )
            for fname in files:
                images_listbox.insert(END, fname)

    images_listbox.bind('<<ListboxSelect>>', show_selected_image)
    Button(right_frame, text='تحديث قائمة الصور', command=refresh_images, bg='#E9ECEF', relief=GROOVE).pack(pady=(0, 6))

    refresh_logs()
    refresh_images()


def open_dashboard_window():
    win = Toplevel(root)
    win.geometry('430x250')
    win.title('sara - لوحة التحكم')
    win.configure(bg='white')
    win.resizable(False, False)

    Label(
        win, text='✅ Welcome to program ✅',
        font=('Arial', 12, 'bold'), bg='white', fg='#198754'
    ).pack(pady=(12, 8))

    Label(
        win, text='البرنامج أو الملف المحدد للفتح:',
        font=('Arial', 10, 'bold'), bg='white', fg='#212529'
    ).pack()

    target_var = StringVar(value=load_saved_target())

    path_frame = Frame(win, bg='white')
    path_frame.pack(fill=X, padx=15, pady=6)

    path_entry = Entry(path_frame, textvariable=target_var, font=('Arial', 9), bd=1, relief=SOLID)
    path_entry.pack(side=LEFT, fill=X, expand=True, padx=(0, 6), ipady=3)

    def choose_target():
        selected = filedialog.askopenfilename(
            title='اختر برنامجًا أو ملفًا',
            filetypes=[
                ('البرامج والملفات التنفيذية', '*.exe *.bat *.cmd *.lnk *.py'),
                ('المستندات والملفات', '*.pdf *.docx *.xlsx *.txt *.mp4 *.png *.jpg'),
                ('جميع الملفات', '*.*')
            ]
        )
        if selected:
            target_var.set(selected)
            save_target_path(selected)

    Button(
        path_frame, text='اختيار...', font=('Arial', 9, 'bold'),
        bg='#E9ECEF', relief=GROOVE, cursor='hand2', command=choose_target
    ).pack(side=RIGHT)

    def launch_current_target():
        chosen_path = target_var.get().strip()
        if chosen_path:
            save_target_path(chosen_path)
        launch_target(chosen_path)

    actions_frame = Frame(win, bg='white')
    actions_frame.pack(pady=10)

    Button(
        actions_frame,
        text='🚀 فتح البرنامج / الملف المحدد',
        font=('Arial', 10, 'bold'),
        bg='#198754',
        fg='white',
        cursor='hand2',
        command=launch_current_target
    ).pack(side=LEFT, padx=6, ipadx=8, ipady=4)

    Button(
        actions_frame,
        text='📋 سجل المحاولات والصور',
        font=('Arial', 10, 'bold'),
        bg='#D82148',
        fg='white',
        cursor='hand2',
        command=open_security_logs_window
    ).pack(side=LEFT, padx=6, ipadx=8, ipady=4)


# ===== Keypad Define =====
def add_digit(digit):
    En1.insert(END, str(digit))


def reset(event=None):
    En1.delete(0, END)
    error1.place_forget()


def ok():
    entered_pass = En1.get()
    if entered_pass == PASSWORD:
        error1.place_forget()
        open_dashboard_window()
    else:
        error1.place(x=95, y=98)
        now_dt = datetime.now()
        now_str = now_dt.strftime('%Y%m%d_%H%M%S_%f')[:-3]
        readable_time = now_dt.strftime('%Y-%m-%d %H:%M:%S')
        saved_image = capture_intruder(now_str)
        log_record_name = saved_image if saved_image else 'NO_IMAGE (Camera unavailable)'
        log_failed_attempt(entered_pass, log_record_name)
        send_alert_email_async(entered_pass, saved_image, readable_time)
        En1.delete(0, END)


# ===== Title =====
title = Label(root, text='Screen Lock', fg='white', bg='#D82148', font=('Stencil', 21))
title.pack(fill=X)

# ===== Frame tools =====
F1 = Frame(root, bg='white')
F1.place(x=0, y=40, width=290, height=460)

title1 = Label(F1, text='Enter Password', fg='black', bg='white', font=('Stencil', 15))
title1.place(x=55, y=10)

En1 = Entry(F1, justify=CENTER, show='*', font=('Impact', 25), bd=2, relief=RIDGE, width=10, bg='white', fg='#D82148')
En1.place(x=50, y=50)

error1 = Label(F1, text='Error Password !!', fg='red', bg='white', font=('Arial', 10, 'bold'))

# ===== Buttons =====
digits_layout = [
    ('1', 20, 130), ('2', 110, 130), ('3', 200, 130),
    ('4', 20, 215), ('5', 110, 215), ('6', 200, 215),
    ('7', 20, 300), ('8', 110, 300), ('9', 200, 300),
    ('0', 110, 385)
]

for num, x_pos, y_pos in digits_layout:
    btn = Button(
        F1, text=num, font=('Stencil', 25), bg='white', bd=0,
        relief=GROOVE, width=3, cursor='hand2',
        command=lambda d=num: add_digit(d)
    )
    btn.place(x=x_pos, y=y_pos)

bR = Button(F1, text='X', fg='red', font=('Stencil', 25), bg='white', bd=0, relief=GROOVE, width=3, cursor='hand2', command=reset)
bR.place(x=20, y=385)

bOk = Button(F1, text='✓', fg='green', font=('Stencil', 25), bg='white', bd=0, relief=GROOVE, width=3, cursor='hand2', command=ok)
bOk.place(x=200, y=385)

root.mainloop()