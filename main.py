import sys
import string
import csv
import hashlib
import os
from datetime import datetime
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QMessageBox, QTableWidgetItem,
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit,
    QTextEdit, QComboBox, QCheckBox, QPushButton,
    QDialogButtonBox, QFileDialog, QSpinBox, QLabel, QInputDialog, QMenu,
    QTextBrowser, QWidget
)
from PyQt6.QtCore import QTimer, Qt, QSettings
from PyQt6.QtGui import QAction, QFont
from PyQt6 import uic
import secrets
from database import DatabaseManager
from encryption import EncryptionManager, ExportEncryptionManager, RecoveryManager

CATEGORIES = ["💼 Работа", "🎮 Игры", "🛒 Покупки", "📱 Соцсети", "💳 Банки", "📧 Почта", "🎵 Медиа", "🔧 Другое"]


def format_date(date_str):
    if not date_str:
        return "Неизвестно"
    try:
        return datetime.fromisoformat(date_str).strftime("%d.%m.%Y %H:%M")
    except ValueError:
        return "Неверный формат"


def assess_password_strength(password):
    if len(password) < 8:
        return 0
    score = 0
    if len(password) >= 16:
        score += 3
    elif len(password) >= 12:
        score += 2
    elif len(password) >= 8:
        score += 1
    has_upper = any(c.isupper() for c in password)
    has_lower = any(c.islower() for c in password)
    has_digit = any(c.isdigit() for c in password)
    has_special = any(c in "!@#$%^&*()_+-=[]{}|;:,.<>?" for c in password)
    char_types = sum([has_upper, has_lower, has_digit, has_special])
    if char_types == 4:
        score += 3
    elif char_types == 3:
        score += 2
    elif char_types == 2:
        score += 1
    if len(set(password)) < len(password) * 0.7:
        score -= 1
    if len(password) >= 20 and has_special:
        score += 2
    return max(0, min(score, 5))


class ShowRecoveryPhraseDialog(QDialog):
    """Диалог для показа мнемонической фразы восстановления"""

    def __init__(self, parent=None, recovery_phrase=""):
        super().__init__(parent)
        self.recovery_phrase = recovery_phrase
        self.setWindowTitle("Мнемоническая фраза восстановления")
        self.setModal(True)
        self.setFixedSize(500, 300)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()

        # Предупреждение
        warning_label = QLabel(
            "⚠️ ВНИМАНИЕ: Сохраните эту фразу в безопасном месте!\n"
            "Она потребуется для восстановления доступа при утере мастер-пароля.\n"
            "Никому не сообщайте эту фразу!"
        )
        warning_label.setWordWrap(True)
        warning_label.setStyleSheet("color: red; font-weight: bold;")
        layout.addWidget(warning_label)

        # Фраза в отдельном виджете с рамкой
        phrase_frame = QWidget()
        phrase_frame.setStyleSheet(
            "border: 2px solid #4CAF50; border-radius: 5px; padding: 10px; background-color: #f0f8ff;")
        phrase_layout = QVBoxLayout(phrase_frame)

        phrase_label = QLabel("Ваша мнемоническая фраза (12 слов):")
        phrase_label.setStyleSheet("font-weight: bold;")
        phrase_layout.addWidget(phrase_label)

        # Показываем фразу с моноширинным шрифтом
        phrase_text = QTextBrowser()
        phrase_text.setPlainText(self.recovery_phrase)
        phrase_text.setFont(QFont("Courier New", 10))
        phrase_text.setReadOnly(True)
        phrase_text.setMaximumHeight(80)
        phrase_layout.addWidget(phrase_text)

        # Инструкции
        instructions = QLabel(
            "📝 Запишите эти слова в правильном порядке на бумаге и храните в безопасном месте.\n"
            "🔒 Не храните в цифровом виде и не делайте скриншоты.\n"
            "💾 Хэш этой фразы будет сохранен для восстановления пароля."
        )
        instructions.setWordWrap(True)
        phrase_layout.addWidget(instructions)

        layout.addWidget(phrase_frame)

        # Кнопки
        button_layout = QHBoxLayout()
        copy_btn = QPushButton("📋 Копировать фразу")
        copy_btn.clicked.connect(self.copy_phrase)
        ok_btn = QPushButton("✅ Я сохранил фразу")
        ok_btn.clicked.connect(self.accept)
        button_layout.addWidget(copy_btn)
        button_layout.addStretch()
        button_layout.addWidget(ok_btn)

        layout.addLayout(button_layout)
        self.setLayout(layout)

    def copy_phrase(self):
        QApplication.clipboard().setText(self.recovery_phrase)
        QMessageBox.information(self, "Скопировано", "Фраза скопирована в буфер обмена")


class RecoverPasswordDialog(QDialog):
    """Диалог для восстановления мастер-пароля с помощью мнемонической фразы"""

    def __init__(self, parent=None, db_manager=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.setWindowTitle("Восстановление мастер-пароля")
        self.setModal(True)
        self.setFixedSize(500, 350)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()

        info_label = QLabel(
            "🔐 Восстановление доступа с помощью мнемонической фразы\n\n"
            "Введите 12-словную мнемоническую фразу, которая была предоставлена вам при создании мастер-пароля."
        )
        info_label.setWordWrap(True)
        layout.addWidget(info_label)

        # Поле для ввода фразы
        phrase_label = QLabel("Мнемоническая фраза (12 слов через пробел):")
        self.phrase_input = QTextEdit()
        self.phrase_input.setMaximumHeight(80)
        self.phrase_input.setPlaceholderText("Введите все 12 слов через пробел в правильном порядке")
        layout.addWidget(phrase_label)
        layout.addWidget(self.phrase_input)

        # Новый пароль
        form_layout = QFormLayout()
        self.new_password1 = QLineEdit()
        self.new_password1.setEchoMode(QLineEdit.EchoMode.Password)
        self.new_password1.setPlaceholderText("Новый мастер-пароль")
        self.new_password2 = QLineEdit()
        self.new_password2.setEchoMode(QLineEdit.EchoMode.Password)
        self.new_password2.setPlaceholderText("Повторите новый мастер-пароль")

        form_layout.addRow("Новый мастер-пароль:", self.new_password1)
        form_layout.addRow("Повторите пароль:", self.new_password2)

        layout.addLayout(form_layout)

        # Кнопки
        button_layout = QHBoxLayout()
        recover_btn = QPushButton("🔄 Восстановить пароль")
        recover_btn.clicked.connect(self.recover_password)
        cancel_btn = QPushButton("Отмена")
        cancel_btn.clicked.connect(self.reject)

        button_layout.addStretch()
        button_layout.addWidget(recover_btn)
        button_layout.addWidget(cancel_btn)

        layout.addLayout(button_layout)
        self.setLayout(layout)

    def recover_password(self):
        phrase = self.phrase_input.toPlainText().strip()
        new_password1 = self.new_password1.text().strip()
        new_password2 = self.new_password2.text().strip()

        # Проверки
        if not phrase:
            QMessageBox.warning(self, "Ошибка", "Введите мнемоническую фразу")
            self.phrase_input.setFocus()
            return

        if len(phrase.split()) != 12:
            QMessageBox.warning(self, "Ошибка", "Фраза должна содержать ровно 12 слов")
            self.phrase_input.setFocus()
            return

        if not new_password1 or not new_password2:
            QMessageBox.warning(self, "Ошибка", "Введите новый мастер-пароль")
            self.new_password1.setFocus()
            return

        if new_password1 != new_password2:
            QMessageBox.warning(self, "Ошибка", "Пароли не совпадают")
            self.new_password1.setFocus()
            self.new_password1.selectAll()
            return

        if len(new_password1) < 8:
            QMessageBox.warning(self, "Ошибка", "Пароль должен быть не менее 8 символов")
            self.new_password1.setFocus()
            self.new_password1.selectAll()
            return

        # Получаем сохраненный хэш фразы
        stored_hash = self.db_manager.get_recovery_phrase()
        if not stored_hash:
            QMessageBox.critical(self, "Ошибка", "Мнемоническая фраза не найдена в базе данных")
            return

        try:
            # Проверяем фразу
            if not RecoveryManager.verify_recovery_phrase(phrase, stored_hash):
                QMessageBox.critical(self, "Ошибка", "Неверная мнемоническая фраза")
                return

            # Фраза верна, возвращаем новый пароль
            self.new_password = new_password1
            self.accept()

        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Ошибка при восстановлении: {str(e)}")


class DialogWithPassword(QDialog):
    def toggle_password_visibility(self, checked):
        self.password.setEchoMode(QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password)


class AccountDetailsDialog(DialogWithPassword):
    def __init__(self, parent=None, account_data=None):
        super().__init__(parent)
        self.account_data = account_data
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle(f"Детали аккаунта - {self.account_data.get('site_name', '')}")
        layout = QVBoxLayout()
        form_layout = QFormLayout()
        fields = {
            'site_name': QLineEdit(), 'login': QLineEdit(), 'password': QLineEdit(),
            'category': QLineEdit(), 'url': QLineEdit(), 'notes': QTextEdit(),
            'created_date': QLineEdit(), 'modified_date': QLineEdit()
        }
        for field in fields.values():
            if isinstance(field, QLineEdit):
                field.setReadOnly(True)
            else:
                field.setReadOnly(True)
                field.setMaximumHeight(100)

        self.password = fields['password']
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.show_password = QCheckBox("Показать пароль")
        self.show_password.toggled.connect(self.toggle_password_visibility)
        for name, field in fields.items():
            field.setText(self.account_data.get(name, ''))
        fields['created_date'].setText(format_date(self.account_data.get('created_date')))
        fields['modified_date'].setText(format_date(self.account_data.get('modified_date')))
        form_layout.addRow("Название сайта/сервиса:", fields['site_name'])
        form_layout.addRow("Логин/email:", fields['login'])
        form_layout.addRow("Пароль:", self.password)
        form_layout.addRow("", self.show_password)
        form_layout.addRow("Категория:", fields['category'])
        form_layout.addRow("URL сайта:", fields['url'])
        form_layout.addRow("Заметки:", fields['notes'])
        form_layout.addRow("Дата создания:", fields['created_date'])
        form_layout.addRow("Дата изменения:", fields['modified_date'])
        button_layout = QHBoxLayout()
        copy_login_btn = QPushButton("Копировать логин")
        copy_login_btn.clicked.connect(lambda: QApplication.clipboard().setText(fields['login'].text()))
        copy_password_btn = QPushButton("Копировать пароль")
        copy_password_btn.clicked.connect(lambda: QApplication.clipboard().setText(self.password.text()))
        edit_btn = QPushButton("Редактировать")
        edit_btn.clicked.connect(self.edit_account)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        button_layout.addWidget(copy_login_btn)
        button_layout.addWidget(copy_password_btn)
        button_layout.addWidget(edit_btn)
        button_layout.addStretch()
        button_layout.addWidget(buttons)
        layout.addLayout(form_layout)
        layout.addLayout(button_layout)
        self.setLayout(layout)

    def edit_account(self):
        self.close()
        self.parent().edit_account(self.parent().accountsTable.currentRow())


class AccountDialog(DialogWithPassword):
    def __init__(self, parent=None, account_data=None):
        super().__init__(parent)
        self.account_data = account_data
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("Добавить аккаунт" if not self.account_data else "Редактировать аккаунт")
        layout = QVBoxLayout()
        form_layout = QFormLayout()
        self.site_name = QLineEdit()
        self.login = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.show_password = QCheckBox("Показать пароль")
        self.show_password.toggled.connect(self.toggle_password_visibility)
        self.category = QComboBox()
        self.category.setEditable(True)
        self.category.addItems(CATEGORIES)
        self.url = QLineEdit()
        self.notes = QTextEdit()
        self.notes.setMaximumHeight(100)
        form_layout.addRow("Название сайта/сервиса *:", self.site_name)
        form_layout.addRow("Логин/email *:", self.login)
        form_layout.addRow("Пароль *:", self.password)
        form_layout.addRow("", self.show_password)
        form_layout.addRow("Категория *:", self.category)
        form_layout.addRow("URL сайта:", self.url)
        form_layout.addRow("Заметки:", self.notes)
        button_layout = QHBoxLayout()
        generate_btn = QPushButton("Сгенерировать пароль")
        generate_btn.clicked.connect(self.generate_password)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.validate_and_accept)
        buttons.rejected.connect(self.reject)
        button_layout.addWidget(generate_btn)
        button_layout.addWidget(buttons)
        layout.addLayout(form_layout)
        layout.addLayout(button_layout)
        self.setLayout(layout)
        if self.account_data:
            self.fill_form_data()

    def generate_password(self):
        generator = PasswordGeneratorDialog(self)
        if generator.exec() == QDialog.DialogCode.Accepted:
            generated = generator.get_generated_password()
            if generated:
                self.password.setText(generated)

    def fill_form_data(self):
        self.site_name.setText(self.account_data.get('site_name', ''))
        self.login.setText(self.account_data.get('login', ''))
        self.password.setText(self.account_data.get('password', ''))
        category = self.account_data.get('category', '🔧 Другое')
        index = self.category.findText(category)
        if index >= 0:
            self.category.setCurrentIndex(index)
        else:
            self.category.setCurrentText(category)
        self.url.setText(self.account_data.get('url', ''))
        self.notes.setText(self.account_data.get('notes', ''))

    def get_data(self):
        return {
            'site_name': self.site_name.text().strip(),
            'login': self.login.text().strip(),
            'password': self.password.text(),
            'category': self.category.currentText(),
            'url': self.url.text().strip(),
            'notes': self.notes.toPlainText().strip(),
            'favorite': self.account_data.get('favorite', False) if self.account_data else False,
            'created_date': self.account_data.get('created_date',
                                                  datetime.now().isoformat())
            if self.account_data else datetime.now().isoformat(),
            'modified_date': datetime.now().isoformat()
        }

    def validate_and_accept(self):
        data = self.get_data()
        if not all([data['site_name'], data['login'], data['password'], data['category']]):
            QMessageBox.warning(self, "Ошибка", "Заполните обязательные поля (отмечены *)")
            return
        strength = assess_password_strength(data['password'])
        if strength < 3:
            reply = QMessageBox.question(self, "Предупреждение", "Пароль слабый. Продолжить?",
                                         QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if reply != QMessageBox.StandardButton.Yes:
                return
        self.accept()


class PasswordGeneratorDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Генератор паролей")
        self.generated_password = ""
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()
        form_layout = QFormLayout()
        self.passwordLength = QSpinBox()
        self.passwordLength.setRange(8, 32)
        self.passwordLength.setValue(12)
        self.useUppercase = QCheckBox("Заглавные буквы")
        self.useUppercase.setChecked(True)
        self.useLowercase = QCheckBox("Строчные буквы")
        self.useLowercase.setChecked(True)
        self.useNumbers = QCheckBox("Цифры")
        self.useNumbers.setChecked(True)
        self.useSymbols = QCheckBox("Специальные символы")
        self.useSymbols.setChecked(True)
        self.generatedPassword = QLineEdit()
        self.generatedPassword.setReadOnly(True)
        self.strengthLabel = QLabel("Сила пароля: Не сгенерирован")
        form_layout.addRow("Длина пароля:", self.passwordLength)
        form_layout.addRow("", self.useUppercase)
        form_layout.addRow("", self.useLowercase)
        form_layout.addRow("", self.useNumbers)
        form_layout.addRow("", self.useSymbols)
        form_layout.addRow("Сгенерированный пароль:", self.generatedPassword)
        form_layout.addRow("", self.strengthLabel)
        button_layout = QHBoxLayout()
        generate_btn = QPushButton("Сгенерировать")
        generate_btn.clicked.connect(self.generate)
        copy_btn = QPushButton("Копировать")
        copy_btn.clicked.connect(self.copy)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept_ok)
        buttons.rejected.connect(self.reject)
        button_layout.addWidget(generate_btn)
        button_layout.addWidget(copy_btn)
        button_layout.addWidget(buttons)
        layout.addLayout(form_layout)
        layout.addLayout(button_layout)
        self.setLayout(layout)

    def generate(self):
        length = self.passwordLength.value()
        chars = ''
        if self.useUppercase.isChecked():
            chars += string.ascii_uppercase
        if self.useLowercase.isChecked():
            chars += string.ascii_lowercase
        if self.useNumbers.isChecked():
            chars += string.digits
        if self.useSymbols.isChecked():
            chars += "!@#$%^&*()_+-=[]{}|;:,.<>?"
        if not chars:
            QMessageBox.warning(self, "Ошибка", "Выберите хотя бы один тип символов")
            return
        password = ''.join(secrets.choice(chars) for _ in range(length))
        self.generatedPassword.setText(password)
        self.generated_password = password
        strength = assess_password_strength(password)
        levels = ["Очень слабый", "Слабый", "Средний", "Сильный", "Очень сильный"]
        self.strengthLabel.setText(f"Сила пароля: {levels[max(0, strength - 1)]}")

    def copy(self):
        password = self.generatedPassword.text()
        if password:
            QApplication.clipboard().setText(password)
            QTimer.singleShot(30000, lambda: self.clear_clipboard_if_unchanged(password))
            QMessageBox.information(self, "Успех", "Пароль скопирован в буфер обмена и будет очищен через 30 секунд")

    def clear_clipboard_if_unchanged(self, original_text):
        if QApplication.clipboard().text() == original_text:
            QApplication.clipboard().clear()

    def get_generated_password(self):
        return self.generated_password

    def accept_ok(self):
        self.generated_password = self.generatedPassword.text()
        self.accept()


class SecureVault(QMainWindow):
    def __init__(self):
        super().__init__()
        uic.loadUi("interface_code.ui", self)
        self.accounts = []
        self.settings = QSettings("SecureVault", "PasswordManager")
        self.db_manager = DatabaseManager()
        self.init_encryption()
        self.load_accounts()
        self.init_ui()

    def init_encryption(self):
        password_hash = self.settings.value("master_password_hash")
        if password_hash and self.db_manager.database_exists_and_has_data():
            self.master_password = self.get_master_password_with_recovery_option()
        elif password_hash and not self.db_manager.database_exists_and_has_data():
            self.master_password = self.get_master_password_with_recovery_option()
        else:
            self.master_password, self.recovery_phrase = self.setup_master_password()
            self.save_password_hash(self.master_password)
            # Сохраняем хэш мнемонической фразы
            phrase_hash = RecoveryManager.get_phrase_hash(self.recovery_phrase)
            self.db_manager.save_recovery_phrase(phrase_hash)
        self.encryption_manager = EncryptionManager(self.master_password)

    def get_master_password_with_recovery_option(self):
        max_attempts = 3
        attempts = 0

        while attempts < max_attempts:
            dialog = QDialog(self)
            dialog.setWindowTitle("Вход в SecureVault")
            dialog.setModal(True)
            dialog.setFixedSize(400, 150)
            layout = QVBoxLayout()
            if attempts > 0:
                attempts_label = QLabel(f"Неверный пароль. Попытка {attempts + 1} из {max_attempts}")
                layout.addWidget(attempts_label)
            password_label = QLabel("Введите мастер-пароль:")
            layout.addWidget(password_label)
            password_input = QLineEdit()
            password_input.setEchoMode(QLineEdit.EchoMode.Password)
            password_input.setPlaceholderText("Мастер-пароль")
            layout.addWidget(password_input)
            button_layout = QVBoxLayout()
            forgot_btn = QPushButton("🔄 Восстановить с помощью мнемонической фразы")
            forgot_btn.clicked.connect(lambda: self.handle_password_recovery(dialog))
            main_buttons_layout = QHBoxLayout()
            ok_btn = QPushButton("Войти")
            ok_btn.clicked.connect(dialog.accept)
            cancel_btn = QPushButton("Отмена")
            cancel_btn.clicked.connect(dialog.reject)
            main_buttons_layout.addWidget(ok_btn)
            main_buttons_layout.addWidget(cancel_btn)
            button_layout.addWidget(forgot_btn)
            button_layout.addLayout(main_buttons_layout)
            layout.addLayout(button_layout)
            dialog.setLayout(layout)
            password_input.setFocus()
            password_input.returnPressed.connect(dialog.accept)
            result = dialog.exec()
            if result == QDialog.DialogCode.Accepted:
                password = password_input.text().strip()
                if not password:
                    QMessageBox.warning(self, "Ошибка", "Введите мастер-пароль")
                    continue
                if self.verify_master_password(password):
                    return password
                else:
                    attempts += 1
                    remaining = max_attempts - attempts
                    if remaining > 0:
                        QMessageBox.warning(self, "Неверный пароль", f"Осталось попыток: {remaining}")
                    else:
                        QMessageBox.critical(self, "Доступ заблокирован", "Превышено количество попыток")
                        self.handle_password_recovery()
                        attempts = 0
            elif result == 2:
                self.handle_password_recovery()
                attempts = 0
            else:
                sys.exit(0)

        return self.get_master_password_with_recovery_option()

    def handle_password_recovery(self, dialog=None):
        """Обработка восстановления пароля через мнемоническую фразу"""
        if dialog:
            dialog.reject()

        recover_dialog = RecoverPasswordDialog(self, self.db_manager)
        result = recover_dialog.exec()

        if result == QDialog.DialogCode.Accepted:
            new_password = recover_dialog.new_password
            # Перешифровываем все данные с новым паролем
            success = self.reencrypt_all_data(new_password)
            if success:
                self.master_password = new_password
                self.encryption_manager = EncryptionManager(new_password)
                self.save_password_hash(new_password)
                QMessageBox.information(
                    self,
                    "Успех",
                    "Мастер-пароль успешно восстановлен!\n"
                    "Теперь вы можете войти с новым паролем."
                )
                # Перезагружаем аккаунты с новым шифрованием
                self.load_accounts()
                self.refresh_table()
                # Входим с новым паролем
                self.master_password = new_password
            else:
                QMessageBox.critical(self, "Ошибка", "Не удалось восстановить пароль")

    def save_password_hash(self, password):
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        self.settings.setValue("master_password_hash", password_hash)
        self.settings.sync()

    def setup_master_password(self):
        """Создание нового мастер-пароля с генерацией мнемонической фразы"""
        while True:
            # Запрос пароля
            password1, ok1 = QInputDialog.getText(self, "Создание мастер-пароля",
                                                  "Введите новый мастер-пароль (минимум 8 символов):",
                                                  QLineEdit.EchoMode.Password)
            if not ok1:
                sys.exit(0)

            password2, ok2 = QInputDialog.getText(self, "Подтверждение",
                                                  "Повторите мастер-пароль:",
                                                  QLineEdit.EchoMode.Password)
            if not ok2:
                sys.exit(0)

            if password1 != password2:
                QMessageBox.warning(self, "Ошибка", "Пароли не совпадают")
                continue

            if len(password1) < 8:
                QMessageBox.warning(self, "Ошибка", "Пароль должен быть не менее 8 символов")
                continue

            # Генерация мнемонической фразы
            recovery_phrase = RecoveryManager.generate_recovery_phrase()

            # Показываем фразу пользователю
            phrase_dialog = ShowRecoveryPhraseDialog(self, recovery_phrase)
            result = phrase_dialog.exec()

            if result == QDialog.DialogCode.Accepted:
                # Создаем encryption_manager для сохранения данных
                self.encryption_manager = EncryptionManager(password1)
                return password1, recovery_phrase
            else:
                # Пользователь не подтвердил сохранение фразы
                QMessageBox.warning(self, "Предупреждение",
                                    "Вы должны сохранить мнемоническую фразу для возможности восстановления пароля.")
                continue

    def verify_master_password(self, password):
        saved_hash = self.settings.value("master_password_hash")
        if not saved_hash:
            return True
        input_hash = hashlib.sha256(password.encode()).hexdigest()
        return input_hash == saved_hash

    def load_accounts(self):
        try:
            self.accounts = self.db_manager.load_accounts(self.encryption_manager)
        except Exception as e:
            QMessageBox.warning(self, "Ошибка", str(e))
            self.accounts = []

    def save_accounts(self):
        try:
            self.db_manager.save_accounts(self.accounts, self.encryption_manager)
        except Exception as e:
            QMessageBox.warning(self, "Ошибка", str(e))

    def init_ui(self):
        self.addAccountBtn.clicked.connect(self.add_account)
        self.searchInput.textChanged.connect(self.filter_accounts)
        self.categoryFilter.currentTextChanged.connect(self.filter_accounts)
        self.favoriteFilter.toggled.connect(self.filter_accounts)
        self.generateBtn.clicked.connect(self.generate_password)
        self.copyPasswordBtn.clicked.connect(self.copy_generated_password)
        self.usePasswordBtn.clicked.connect(self.use_generated_password)
        self.passwordLength.setRange(8, 32)
        self.passwordLength.setValue(12)
        self.accountsTable.cellDoubleClicked.connect(self.view_account_details)
        self.accountsTable.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.accountsTable.customContextMenuRequested.connect(self.show_context_menu)
        self.accountsTable.setSortingEnabled(True)
        self.accountsTable.verticalHeader().setDefaultSectionSize(40)
        self.accountsTable.horizontalHeader().setStretchLastSection(True)
        widths = [200, 180, 120, 150]
        for i, w in enumerate(widths, 1):
            self.accountsTable.setColumnWidth(i, w)
        self.setup_file_menu()
        self.load_categories()
        self.refresh_table()

    def setup_file_menu(self):
        menubar = self.menuBar()

        # Меню Файл
        file_menu = menubar.addMenu("Файл")
        export_action = QAction("Экспорт в CSV", self)
        export_action.triggered.connect(self.export_to_csv)
        file_menu.addAction(export_action)

        import_action = QAction("Импорт из CSV", self)
        import_action.triggered.connect(self.import_from_csv)
        file_menu.addAction(import_action)

        change_password_action = QAction("Сменить мастер-пароль", self)
        change_password_action.triggered.connect(self.change_master_password)
        file_menu.addAction(change_password_action)

        # Меню Восстановление
        recovery_menu = menubar.addMenu("Восстановление")

        recover_password_action = QAction("Восстановить мастер-пароль", self)
        recover_password_action.triggered.connect(self.start_password_recovery)
        recovery_menu.addAction(recover_password_action)

    def emergency_reset(self):
        """Аварийный сброс всех данных"""

        # Создаем диалог для подтверждения
        dialog = QDialog(self)
        dialog.setWindowTitle("Подтверждение сброса")
        layout = QVBoxLayout()

        warning_label = QLabel(
            "Для подтверждения введите 'СБРОСИТЬ ВСЕ':\n"
            "(без кавычек, все заглавными буквами)"
        )
        layout.addWidget(warning_label)

        confirm_input = QLineEdit()
        layout.addWidget(confirm_input)

        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                      QDialogButtonBox.StandardButton.Cancel)
        button_box.accepted.connect(dialog.accept)
        button_box.rejected.connect(dialog.reject)
        layout.addWidget(button_box)

        dialog.setLayout(layout)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            if confirm_input.text().strip() == "СБРОСИТЬ ВСЕ":
                # Удаляем файлы базы данных
                try:
                    files_to_delete = ["securevault.db", "salt.bin"]
                    for file_name in files_to_delete:
                        if os.path.exists(file_name):
                            os.remove(file_name)

                    # Очищаем настройки
                    self.settings.clear()
                    self.settings.sync()

                    QMessageBox.information(
                        self,
                        "Сброс завершен",
                        "Все данные успешно удалены.\n\n"
                        "Приложение будет закрыто. Запустите его снова для создания нового мастер-пароля."
                    )

                    # Закрываем приложение
                    self.close()

                except Exception as e:
                    QMessageBox.critical(
                        self,
                        "Ошибка",
                        f"Не удалось выполнить сброс: {str(e)}\n\n"
                        "Попробуйте удалить файлы вручную:\n"
                        "- securevault.db\n"
                        "- salt.bin"
                    )
            else:
                QMessageBox.warning(self, "Ошибка", "Неверная подтверждающая фраза")

    def show_recovery_phrase(self):
        """Показать сохраненную мнемоническую фразу (требует ввода текущего пароля)"""
        password, ok = QInputDialog.getText(self, "Подтверждение",
                                            "Введите текущий мастер-пароль:",
                                            QLineEdit.EchoMode.Password)

        if ok and password:
            if self.verify_master_password(password):
                try:
                    temp_manager = EncryptionManager(password)

                    QMessageBox.information(
                        self,
                        "Информация",
                        "Мнемоническая фраза хранится только как хэш для безопасности.\n\n"
                        "Чтобы увидеть фразу, вам нужно:\n"
                        "1. Запомнить ее при создании пароля\n"
                        "2. Использовать для восстановления при утере пароля\n\n"
                        "Вы можете восстановить пароль через меню 'Восстановление' -> 'Восстановить мастер-пароль'"
                    )
                except:
                    QMessageBox.warning(self, "Ошибка", "Неверный пароль или повреждены данные")
            else:
                QMessageBox.warning(self, "Ошибка", "Неверный пароль")
        else:
            QMessageBox.warning(self, "Отмена", "Операция отменена")

    def start_password_recovery(self):
        """Начать процесс восстановления пароля"""
        self.handle_password_recovery()

    def change_master_password(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Смена мастер-пароля")
        layout = QVBoxLayout()
        form_layout = QFormLayout()
        old_password = QLineEdit()
        old_password.setEchoMode(QLineEdit.EchoMode.Password)
        new_password1 = QLineEdit()
        new_password1.setEchoMode(QLineEdit.EchoMode.Password)
        new_password2 = QLineEdit()
        new_password2.setEchoMode(QLineEdit.EchoMode.Password)
        form_layout.addRow("Старый пароль *:", old_password)
        form_layout.addRow("Новый пароль *:", new_password1)
        form_layout.addRow("Повторите новый пароль *:", new_password2)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)

        def validate_and_accept():
            if not old_password.text().strip():
                QMessageBox.warning(dialog, "Ошибка", "Введите старый пароль")
                old_password.setFocus()
                return
            if not self.verify_master_password(old_password.text()):
                QMessageBox.critical(dialog, "Ошибка", "Неверный старый пароль!")
                old_password.setFocus()
                old_password.selectAll()
                return
            if not new_password1.text().strip():
                QMessageBox.warning(dialog, "Ошибка", "Введите новый пароль")
                new_password1.setFocus()
                return
            if new_password1.text() != new_password2.text():
                QMessageBox.warning(dialog, "Ошибка", "Новые пароли не совпадают")
                new_password1.setFocus()
                new_password1.selectAll()
                return
            if len(new_password1.text()) < 8:
                QMessageBox.warning(dialog, "Ошибка", "Новый пароль должен быть не менее 8 символов")
                new_password1.setFocus()
                new_password1.selectAll()
                return
            success = self.reencrypt_all_data(new_password1.text())
            if success:
                self.save_password_hash(new_password1.text())
                QMessageBox.information(self, "Успех", "Мастер-пароль успешно изменен")
                dialog.accept()
            else:
                QMessageBox.critical(self, "Ошибка", "Не удалось сменить пароль")

        buttons.accepted.connect(validate_and_accept)
        buttons.rejected.connect(dialog.reject)
        layout.addLayout(form_layout)
        layout.addWidget(buttons)
        dialog.setLayout(layout)
        dialog.exec()

    def reencrypt_all_data(self, new_password):
        try:
            new_manager = EncryptionManager(new_password)

            self.db_manager.save_accounts(self.accounts, new_manager)

            self.encryption_manager = new_manager
            self.master_password = new_password
            return True
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось сменить пароль: {str(e)}")
            return False

    def export_to_csv(self):
        try:
            filename, _ = QFileDialog.getSaveFileName(self, "Экспорт в зашифрованный CSV", "",
                                                      "Secure CSV Files (*.scsv)")
            if filename:
                export_manager = ExportEncryptionManager(self.master_password)
                import io
                output = io.StringIO()
                writer = csv.DictWriter(output,
                                        fieldnames=['site_name', 'login', 'password', 'category', 'url', 'notes',
                                                    'favorite', 'created_date', 'modified_date'])
                writer.writeheader()
                for account in self.accounts:
                    encrypted_account = account.copy()
                    encrypted_account['login'] = export_manager.encrypt_export_data(account['login'])
                    encrypted_account['password'] = export_manager.encrypt_export_data(account['password'])
                    writer.writerow(encrypted_account)
                encrypted_content = export_manager.encrypt_export_data(output.getvalue())
                with open(filename, 'w', encoding='utf-8') as f:
                    f.write(encrypted_content)
                QMessageBox.information(self, "Успех", f"Данные экспортированы в {filename}")
        except Exception as e:
            QMessageBox.warning(self, "Ошибка", f"Не удалось экспортировать данные: {str(e)}")

    def import_from_csv(self):
        try:
            filename, _ = QFileDialog.getOpenFileName(self, "Импорт из зашифрованного CSV", "",
                                                      "Secure CSV Files (*.scsv)")
            if filename:
                export_manager = ExportEncryptionManager(self.master_password)
                with open(filename, 'r', encoding='utf-8') as f:
                    encrypted_content = f.read()
                decrypted_content = export_manager.decrypt_import_data(encrypted_content)
                imported_count = 0
                existing = {(acc['site_name'], acc['login']) for acc in self.accounts}
                import io
                reader = csv.DictReader(io.StringIO(decrypted_content))
                for row in reader:
                    site, login = row.get('site_name'), row.get('login')
                    if site and login and row.get('password') and (site, login) not in existing:
                        row['login'] = export_manager.decrypt_import_data(row['login'])
                        row['password'] = export_manager.decrypt_import_data(row['password'])
                        row['favorite'] = row.get('favorite', '').lower() in ('true', '1', 'yes')
                        row['created_date'] = row.get('created_date') or datetime.now().isoformat()
                        row['modified_date'] = row.get('modified_date') or datetime.now().isoformat()
                        self.accounts.append(row)
                        existing.add((site, login))
                        imported_count += 1
                if imported_count > 0:
                    self.save_accounts()
                    self.load_categories()
                    self.refresh_table()
                    QMessageBox.information(self, "Успех", f"Импортировано {imported_count} записей")
                else:
                    QMessageBox.warning(self, "Предупреждение", "Не найдено новых записей")
        except ValueError as e:
            QMessageBox.warning(self, "Ошибка", f"Неверный формат файла: {str(e)}")
        except Exception as e:
            QMessageBox.warning(self, "Ошибка", f"Не удалось импортировать данные: {str(e)}")

    def load_categories(self):
        self.categoryFilter.clear()
        self.categoryFilter.addItem("Все категории")
        categories = sorted(set(acc.get('category', '🔧 Другое') for acc in self.accounts))
        for cat in categories:
            self.categoryFilter.addItem(cat)

    def refresh_table(self):
        self.accountsTable.setRowCount(0)
        for acc in self.accounts:
            row = self.accountsTable.rowCount()
            self.accountsTable.insertRow(row)
            self.accountsTable.setItem(row, 0, QTableWidgetItem("⭐" if acc.get('favorite', False) else ""))
            self.accountsTable.setItem(row, 1, QTableWidgetItem(acc.get('site_name', '')))
            login = acc.get('login', '')
            masked = login[:3] + '*' * (len(login) - 6) + login[-3:] if len(login) > 6 else '*' * len(login)
            self.accountsTable.setItem(row, 2, QTableWidgetItem(masked))
            self.accountsTable.setItem(row, 3, QTableWidgetItem(acc.get('category', '')))
            self.accountsTable.setItem(row, 4, QTableWidgetItem(format_date(acc.get('modified_date'))))
        self.accountsTable.resizeColumnsToContents()
        widths = [200, 180, 120, 150]
        for i, w in enumerate(widths, 1):
            self.accountsTable.setColumnWidth(i, max(w, self.accountsTable.columnWidth(i)))

    def filter_accounts(self):
        search = self.searchInput.text().lower()
        cat_filter = self.categoryFilter.currentText()
        fav_only = self.favoriteFilter.isChecked()
        for row, acc in enumerate(self.accounts):
            show = True
            if search and search not in acc.get('site_name', '').lower() and \
                    search not in acc.get('login', '').lower() and search not in acc.get('notes', '').lower():
                show = False
            if cat_filter != "Все категории" and acc.get('category', '') != cat_filter:
                show = False
            if fav_only and not acc.get('favorite', False):
                show = False
            self.accountsTable.setRowHidden(row, not show)

    def add_account(self):
        dialog = AccountDialog(self)
        if dialog.exec():
            data = dialog.get_data()
            if any(acc['site_name'] == data['site_name'] and acc['login'] == data['login'] for acc in self.accounts):
                QMessageBox.warning(self, "Ошибка", "Аккаунт уже существует")
                return
            self.accounts.append(data)
            self.save_accounts()
            self.load_categories()
            self.refresh_table()

    def edit_account(self, row):
        if row < 0 or row >= len(self.accounts):
            return
        dialog = AccountDialog(self, self.accounts[row])
        if dialog.exec():
            data = dialog.get_data()
            if any(acc['site_name'] == data['site_name'] and acc['login'] == data['login'] and i != row for i, acc in
                   enumerate(self.accounts)):
                QMessageBox.warning(self, "Ошибка", "Аккаунт уже существует")
                return
            self.accounts[row] = data
            self.save_accounts()
            self.load_categories()
            self.refresh_table()

    def show_context_menu(self, pos):
        item = self.accountsTable.itemAt(pos)
        if not item:
            return
        row = item.row()
        if row < 0 or row >= len(self.accounts):
            return
        menu = QMenu(self)
        actions = {
            "Просмотреть детали": lambda: self.view_account_details(row),
            "Копировать логин": lambda: self.copy_to_clipboard(self.accounts[row]['login']),
            "Копировать пароль": lambda: self.copy_to_clipboard(self.accounts[row]['password']),
            "Избранное": lambda: self.toggle_favorite(row),
            "Редактировать": lambda: self.edit_account(row),
            "Удалить": lambda: self.delete_account(row)
        }
        for text, func in actions.items():
            action = QAction(text, self)
            action.triggered.connect(func)
            menu.addAction(action)
        menu.exec(self.accountsTable.viewport().mapToGlobal(pos))

    def view_account_details(self, row):
        if row < 0 or row >= len(self.accounts):
            return
        AccountDetailsDialog(self, self.accounts[row]).exec()

    def copy_to_clipboard(self, text):
        clipboard = QApplication.clipboard()
        clipboard.setText(text)
        QTimer.singleShot(30000, lambda: clipboard.clear() if clipboard.text() == text else None)
        QMessageBox.information(self, "Успех", "Текст скопирован и будет очищен через 30 секунд")

    def toggle_favorite(self, row):
        self.accounts[row]['favorite'] = not self.accounts[row].get('favorite', False)
        self.accounts[row]['modified_date'] = datetime.now().isoformat()
        self.save_accounts()
        self.refresh_table()

    def delete_account(self, row):
        if QMessageBox.question(self, "Подтверждение", f"Удалить '{self.accounts[row]['site_name']}'?",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) == \
                QMessageBox.StandardButton.Yes:
            del self.accounts[row]
            self.save_accounts()
            self.load_categories()
            self.refresh_table()

    def generate_password(self):
        length = self.passwordLength.value()
        chars = ''
        if self.useUppercase.isChecked():
            chars += string.ascii_uppercase
        if self.useLowercase.isChecked():
            chars += string.ascii_lowercase
        if self.useNumbers.isChecked():
            chars += string.digits
        if self.useSymbols.isChecked():
            chars += "!@#$%^&*()_+-=[]{}|;:,.<>?"
        if not chars:
            QMessageBox.warning(self, "Ошибка", "Выберите тип символов")
            return
        self.generatedPassword.setText(''.join(secrets.choice(chars) for _ in range(length)))

    def copy_generated_password(self):
        password = self.generatedPassword.text()
        if password:
            self.copy_to_clipboard(password)
        else:
            QMessageBox.warning(self, "Ошибка", "Сгенерируйте пароль")

    def use_generated_password(self):
        password = self.generatedPassword.text()
        if password:
            self.tabWidget.setCurrentIndex(0)
            dialog = AccountDialog(self)
            dialog.password.setText(password)
            if dialog.exec():
                data = dialog.get_data()
                if not data['site_name'] or not data['login']:
                    QMessageBox.warning(self, "Ошибка", "Заполните поля")
                    return
                self.accounts.append(data)
                self.save_accounts()
                self.load_categories()
                self.refresh_table()
        else:
            QMessageBox.warning(self, "Ошибка", "Сгенерируйте пароль")

    def closeEvent(self, event):
        self.save_accounts()
        QApplication.quit()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("SecureVault")
    app.setApplicationDisplayName("SecureVault - Менеджер паролей")
    window = SecureVault()
    window.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
