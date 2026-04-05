import threading
import json
import os
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.spinner import Spinner
from kivy.uix.scrollview import ScrollView
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.popup import Popup
from kivy.clock import mainthread
from kivy.utils import platform

# --- Настройки Bluetooth ---
UUID = "00001101-0000-0000-1101-0000805f9b34"

if platform == 'android':
    from jnius import autoclass
    BluetoothAdapter = autoclass('android.bluetooth.BluetoothAdapter')
    UUID_class = autoclass('java.util.UUID')
    from android.permissions import request_permissions, Permission

class BluetoothMessengerApp(App):
    def build(self):
        self.active_socket = None
        self.devices_dict = {}
        self.my_nickname = self.load_nickname() # Загружаем ник
        
        # Если ника нет — покажем окно регистрации
        if not self.my_nickname:
            self.show_registration_popup()

        main_layout = BoxLayout(orientation='vertical', padding=10, spacing=5)
        
        # Панель управления (Ник и выбор устройства)
        top_bar = BoxLayout(size_hint_y=0.2, orientation='vertical', spacing=5)
        self.info_label = Label(text=f"Вы зашли как: [b]{self.my_nickname}[/b]", markup=True, size_hint_y=0.4)
        
        controls = BoxLayout(spacing=10)
        self.device_spinner = Spinner(text="Выбрать друга...", values=[])
        btn_refresh = Button(text="Найти", size_hint_x=0.3)
        btn_refresh.bind(on_press=self.refresh_paired_devices)
        
        controls.add_widget(self.device_spinner)
        controls.add_widget(btn_refresh)
        
        self.btn_connect = Button(text="Подключиться к выбранному", background_color=(0.2, 0.8, 0.2, 1))
        self.btn_connect.bind(on_press=self.start_connection)
        
        top_bar.add_widget(self.info_label)
        top_bar.add_widget(controls)
        top_bar.add_widget(self.btn_connect)
        
        # Окно чата
        self.scroll = ScrollView(size_hint_y=0.65)
        self.chat_log = Label(text="", markup=True, size_hint_y=None, halign='left', valign='top')
        self.chat_log.bind(texture_size=self.chat_log.setter('size'))
        self.scroll.add_widget(self.chat_log)
        
        # Ввод
        bottom_bar = BoxLayout(size_hint_y=0.15, spacing=10)
        self.msg_input = TextInput(hint_text="Сообщение...", multiline=False)
        btn_send = Button(text="Отправить", size_hint_x=0.3)
        btn_send.bind(on_press=self.send_msg)
        
        bottom_bar.add_widget(self.msg_input)
        bottom_bar.add_widget(btn_send)
        
        main_layout.add_widget(top_bar)
        main_layout.add_widget(self.scroll)
        main_layout.add_widget(bottom_bar)
        
        return main_layout

    # --- РЕГИСТРАЦИЯ (ЛОКАЛЬНАЯ) ---
    def load_nickname(self):
        try:
            with open("user_data.json", "r") as f:
                return json.load(f).get("nickname", "")
        except: return ""

    def show_registration_popup(self):
        content = BoxLayout(orientation='vertical', padding=10, spacing=10)
        nick_input = TextInput(hint_text="Твой никнейм...", multiline=False)
        btn = Button(text="Сохранить")
        
        popup = Popup(title='Регистрация', content=content, size_hint=(0.8, 0.4), auto_dismiss=False)
        
        def save(instance):
            if nick_input.text:
                self.my_nickname = nick_input.text
                with open("user_data.json", "w") as f:
                    json.dump({"nickname": self.my_nickname}, f)
                self.info_label.text = f"Вы зашли как: [b]{self.my_nickname}[/b]"
                popup.dismiss()
        
        btn.bind(on_press=save)
        content.add_widget(nick_input)
        content.add_widget(btn)
        popup.open()

    # --- UTF-8 ОБМЕН СООБЩЕНИЯМИ ---
    def send_msg(self, instance):
        text = self.msg_input.text
        if text and self.active_socket:
            try:
                # Отправляем сообщение в формате: "Ник: Текст"
                full_msg = f"{self.my_nickname}: {text}"
                self.active_socket.getOutputStream().write(full_msg.encode('utf-8'))
                self.log_to_chat(f"[color=00ffff]Вы:[/color] {text}")
                self.msg_input.text = ""
            except Exception as e:
                self.log_to_chat(f"[!] Ошибка отправки: {e}", "ff0000")

    def receive_loop(self):
        try:
            stream = self.active_socket.getInputStream()
            while True:
                buffer = [0] * 2048
                length = stream.read(buffer)
                if length > 0:
                    # Декодируем UTF-8
                    raw_data = bytes([b % 256 for b in buffer[:length]])
                    msg = raw_data.decode('utf-8', errors='ignore')
                    self.log_to_chat(f"[color=00ff00]{msg}[/color]")
        except:
            self.log_to_chat("[-] Соединение разорвано.", "ff0000")
            self.active_socket = None

    @mainthread
    def log_to_chat(self, text, color="ffffff"):
        self.chat_log.text += f"{text}\n"
        self.scroll.scroll_y = 0

    # --- BLUETOOTH ЛОГИКА (ОСТАЕТСЯ ПРЕЖНЕЙ) ---
    def refresh_paired_devices(self, instance):
        if platform != 'android': return
        adapter = BluetoothAdapter.getDefaultAdapter()
        paired = adapter.getBondedDevices().iterator()
        self.devices_dict.clear()
        names = []
        while paired.hasNext():
            d = paired.next()
            self.devices_dict[str(d.getName())] = str(d.getAddress())
            names.append(str(d.getName()))
        self.device_spinner.values = names

    def start_connection(self, instance):
        name = self.device_spinner.text
        if name in self.devices_dict:
            mac = self.devices_dict[name]
            threading.Thread(target=self.connect_logic, args=(mac,), daemon=True).start()

    def connect_logic(self, mac):
        try:
            adapter = BluetoothAdapter.getDefaultAdapter()
            device = adapter.getRemoteDevice(mac)
            socket = device.createRfcommSocketToServiceRecord(UUID_class.fromString(UUID))
            socket.connect()
            self.active_socket = socket
            self.log_to_chat("[*] Подключено к другу!")
            self.receive_loop()
        except Exception as e:
            self.log_to_chat(f"[!] Ошибка: {e}", "ff0000")

if __name__ == '__main__':
    BluetoothMessengerApp().run()