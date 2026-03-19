"""
Kiwi TCMS JSON-RPC API client.

Способы инициализации::

    # 1. Из переменных окружения (значения по умолчанию)
    rpc = KiwiTCMSApi()

    # 2. Явные параметры в конструкторе
    rpc = KiwiTCMSApi(url='https://tcms.example.com', username='admin', password='secret')

    # 3. Через конфигуратор (без немедленного подключения)
    rpc = KiwiTCMSApi.configure(url='https://tcms.example.com', username='admin', password='secret')
    rpc.connect()

    # 4. Через словарь конфигурации
    cfg = {'url': 'https://tcms.example.com', 'username': 'admin', 'password': 'secret'}
    rpc = KiwiTCMSApi.from_config(cfg)

Переменные окружения:

    KIWI_TCMS_API_URL         — URL сервера (по умолчанию: http://localhost:8000)
    KIWI_TCMS_API_USERNAME    — имя пользователя
    KIWI_TCMS_API_PASSWORD    — пароль
    KIWI_TCMS_API_VERIFY_SSL  — проверка SSL-сертификата: true/false (по умолчанию: true)
"""

import requests
import urllib3
import os
from bs4 import BeautifulSoup

__version__ = '0.0.1'
__all__ = ['KiwiTCMSApi']

# === КОНФИГУРАЦИЯ ПОДКЛЮЧЕНИЯ (переменные окружения) ===
KIWI_TCMS_API_URL = os.environ.get('KIWI_TCMS_API_URL', 'http://localhost:8000')
KIWI_TCMS_API_USERNAME = os.environ.get('KIWI_TCMS_API_USERNAME', '')
KIWI_TCMS_API_PASSWORD = os.environ.get('KIWI_TCMS_API_PASSWORD', '')
KIWI_TCMS_API_VERIFY_SSL = os.environ.get('KIWI_TCMS_API_VERIFY_SSL', 'true').lower() not in ('false', '0', 'no')

if not KIWI_TCMS_API_VERIFY_SSL:
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

class KiwiTCMSApi:
    def __init__(self, url=None, username=None, password=None, verify_ssl=None, _autoconnect=True):
        """Инициализация клиента.

        Args:
            url (str, optional): URL сервера. По умолчанию из KIWI_TCMS_API_URL.
            username (str, optional): Имя пользователя. По умолчанию из KIWI_TCMS_API_USERNAME.
            password (str, optional): Пароль. По умолчанию из KIWI_TCMS_API_PASSWORD.
            verify_ssl (bool, optional): Проверять SSL. По умолчанию из KIWI_TCMS_API_VERIFY_SSL.
            _autoconnect (bool): Выполнить вход при создании объекта (внутренний флаг).
        """
        self.url = (url or KIWI_TCMS_API_URL).rstrip('/')
        self.username = username or KIWI_TCMS_API_USERNAME
        self.password = password or KIWI_TCMS_API_PASSWORD
        self.verify_ssl = verify_ssl if verify_ssl is not None else KIWI_TCMS_API_VERIFY_SSL
        self.session = requests.Session()
        self.rpc_id = 1
        if _autoconnect:
            self._login()

    @classmethod
    def configure(cls, url=None, username=None, password=None, verify_ssl=None):
        """Создать экземпляр без немедленного подключения.

        Позволяет настроить параметры заранее и вызвать connect() позже.

        Args:
            url (str, optional): URL сервера.
            username (str, optional): Имя пользователя.
            password (str, optional): Пароль.
            verify_ssl (bool, optional): Проверять SSL.

        Returns:
            KiwiTCMSApi: ненастроенный (не подключённый) экземпляр.

        Example:
            rpc = KiwiTCMSApi.configure(url='https://tcms.example.com', username='admin', password='secret')
            rpc.connect()
        """
        return cls(url=url, username=username, password=password, verify_ssl=verify_ssl, _autoconnect=False)

    @classmethod
    def from_config(cls, config):
        """Создать экземпляр из словаря конфигурации.

        Args:
            config (dict): Словарь с ключами url, username, password, verify_ssl (все необязательные).

        Returns:
            KiwiTCMSApi: подключённый экземпляр.

        Example:
            cfg = {
                'url': 'https://tcms.example.com',
                'username': 'admin',
                'password': 'secret',
                'verify_ssl': False,
            }
            rpc = KiwiTCMSApi.from_config(cfg)
        """
        return cls(
            url=config.get('url'),
            username=config.get('username'),
            password=config.get('password'),
            verify_ssl=config.get('verify_ssl'),
        )

    def connect(self):
        """Выполнить вход в систему (используется после configure()).

        Returns:
            KiwiTCMSApi: self (для цепочки вызовов).

        Example:
            rpc = KiwiTCMSApi.configure(url='https://tcms.example.com', username='admin', password='secret')
            rpc.connect()
        """
        self._login()
        return self

    def _login(self):
        """Вход и получение CSRF токена + Cookies"""
        login_url = f"{self.url}/accounts/login/"

        resp = self.session.get(login_url, verify=self.verify_ssl)
        soup = BeautifulSoup(resp.text, 'html.parser')
        csrf = soup.find('input', {'name': 'csrfmiddlewaretoken'})
        if not csrf:
            raise Exception("Не удалось получить CSRF токен")

        data = {
            'username': self.username,
            'password': self.password,
            'csrfmiddlewaretoken': csrf['value'],
            'next': '/'
        }
        headers = {'Referer': login_url, 'Origin': self.url}
        resp = self.session.post(login_url, data=data, headers=headers, verify=self.verify_ssl)

        if "accounts/login" in resp.url:
            raise Exception("Неверный логин или пароль")

        print(f"✅ Вход выполнен ({self.username})")

    def exec(self, method, params=None):
        """Вызов метода JSON-RPC API.

        Args:
            method (str): Имя метода, например 'Product.filter'
            params (list): Список позиционных параметров

        Returns:
            Результат вызова метода
        """
        if params is None:
            params = []

        payload = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params,
            "id": self.rpc_id
        }
        self.rpc_id += 1

        resp = self.session.post(
            f"{self.url}/json-rpc/",
            json=payload,
            headers={"Content-Type": "application/json"},
            verify=self.verify_ssl
        )
        result = resp.json()

        if "error" in result:
            raise Exception(f"API Error: {result['error']}")

        return result.get("result")

    def discover_methods(self, verbose=True):
        """Проверка доступности известных методов.

        Args:
            verbose (bool): Выводить подробную информацию

        Returns:
            dict: {'available': [...], 'unavailable': [...], 'requires_params': [...]}
        """
        available = []
        unavailable = []
        requires_params = []

        if verbose:
            print("🔍 Проверка доступных методов...")

        for method in self.KNOWN_METHODS:
            try:
                result = self.exec(method, [{}])
                available.append(method)
                if verbose: print(f"  ✅ {method}")
            except Exception as e:
                if "Method not found" not in str(e):
                    available.append(method)
                    requires_params.append(method)
                    if verbose: print(f"  ✅ {method} (требует параметров)")
                else:
                    unavailable.append(method)
                    if verbose: print(f"  ❌ {method}")

        if verbose:
            print(f"\n✅ Доступно: {len(available)} | ❌ Недоступно: {len(unavailable)}")

        return {'available': available, 'unavailable': unavailable, 'requires_params': requires_params}

    def __getattr__(self, name):
        """Позволяет вызывать методы как rpc.Product.filter()"""
        class APIMethod:
            def __init__(self, api, module):
                self.api = api
                self.module = module
            def __getattr__(self, method):
                def caller(*args):
                    full_method = f"{self.module}.{method}"
                    return self.api.exec(full_method, list(args) if args else [{}])
                return caller
        return APIMethod(self, name)

    # =========================================================================
    # СТАТИЧЕСКИЕ МЕТОДЫ С ЯВНЫМИ ПАРАМЕТРАМИ
    # Источник: https://kiwitcms.readthedocs.io/en/latest/modules/tcms.rpc.api.html
    # =========================================================================

    # === Attachment ===

    def Attachment_remove_attachment(self, attachment_id):
        """Удалить вложение по его ID.

        Args:
            attachment_id (int): PK вложения

        Returns:
            None

        Raises:
            Exception: если вложение не найдено или удаление не удалось

        Example:
            rpc.Attachment_remove_attachment(42)
        """
        return self.exec('Attachment.remove_attachment', [attachment_id])

    # === Auth ===

    def Auth_login(self, username, password):
        """Войти в систему и получить ID сессии.

        Args:
            username (str): Имя пользователя
            password (str): Пароль

        Returns:
            str: ID сессии

        Raises:
            PermissionDenied: если учётные данные неверны

        Example:
            session_id = rpc.Auth_login('admin', 'secret')
        """
        return self.exec('Auth.login', [username, password])

    def Auth_logout(self):
        """Завершить текущую сессию.

        Returns:
            None

        Example:
            rpc.Auth_logout()
        """
        return self.exec('Auth.logout', [])

    # === Bug ===

    def Bug_details(self, url):
        """Получить детали бага по URL в баг-трекере.

        Args:
            url (str): URL бага во внешнем трекере

        Returns:
            dict: Детали бага (структура зависит от трекера)

        Example:
            details = rpc.Bug_details('https://bugzilla.example.com/show_bug.cgi?id=123')
        """
        return self.exec('Bug.details', [url])

    def Bug_report(self, execution_id, tracker_id):
        """Создать отчёт о баге в трекере на основе результата выполнения.

        Args:
            execution_id (int): PK TestExecution
            tracker_id (int): PK BugSystem (трекера багов)

        Returns:
            dict: {'success': True, 'url': '...'} или {'success': False, 'message': '...'}

        Example:
            result = rpc.Bug_report(execution_id=101, tracker_id=1)
            print(result['url'])
        """
        return self.exec('Bug.report', [execution_id, tracker_id])

    # === BugTracker ===

    def BugTracker_create(self, values):
        """Создать новый трекер багов (BugSystem).

        Args:
            values (dict): Поля модели BugSystem, например:
                {
                    'name': 'Jira',
                    'tracker_type': 'tcms_github_integration.issues.API',
                    'base_url': 'https://jira.example.com'
                }

        Returns:
            dict: Сериализованный объект BugSystem

        Raises:
            ValueError: некорректные входные данные
            PermissionDenied: нет прав testcases.add_bugsystem

        Example:
            bt = rpc.BugTracker_create({'name': 'GitHub', 'base_url': 'https://github.com/org/repo'})
        """
        return self.exec('BugTracker.create', [values])

    def BugTracker_filter(self, query=None):
        """Найти трекеры багов по фильтру.

        Args:
            query (dict, optional): Условия фильтрации полей BugSystem.
                Пустой dict или None — вернуть все.

        Returns:
            list[dict]: Список объектов BugSystem

        Raises:
            PermissionDenied: нет прав testcases.view_bugsystem

        Example:
            trackers = rpc.BugTracker_filter({'name__icontains': 'jira'})
        """
        return self.exec('BugTracker.filter', [query or {}])

    # === Build ===

    def Build_create(self, values):
        """Создать новую сборку (Build).

        Args:
            values (dict): Поля модели Build, например:
                {'name': '1.0-beta', 'version': 10, 'is_active': True}

        Returns:
            dict: Сериализованный объект Build

        Raises:
            ValueError: некорректные входные данные
            PermissionDenied: нет прав management.add_build

        Example:
            build = rpc.Build_create({'name': '2.0.0', 'version': 5})
        """
        return self.exec('Build.create', [values])

    def Build_filter(self, query=None):
        """Найти сборки по фильтру.

        Args:
            query (dict, optional): Условия фильтрации полей Build.

        Returns:
            list[dict]: Список объектов Build

        Example:
            builds = rpc.Build_filter({'version': 10, 'is_active': True})
            all_builds = rpc.Build_filter()
        """
        return self.exec('Build.filter', [query or {}])

    def Build_update(self, build_id, values):
        """Обновить поля сборки.

        Args:
            build_id (int): PK сборки
            values (dict): Новые значения полей, например {'is_active': False}

        Returns:
            dict: Сериализованный обновлённый объект Build

        Raises:
            Build.DoesNotExist: сборка не найдена
            PermissionDenied: нет прав management.change_build
            ValueError: некорректные данные

        Example:
            rpc.Build_update(12, {'name': '2.0.1-rc1', 'is_active': True})
        """
        return self.exec('Build.update', [build_id, values])

    # === Category ===

    def Category_create(self, values):
        """Создать новую категорию тест-кейсов.

        Args:
            values (dict): Поля модели Category, например:
                {'name': 'Regression', 'product': 1}

        Returns:
            dict: Сериализованный объект Category

        Raises:
            ValueError: некорректные входные данные
            PermissionDenied: нет прав testcases.add_category

        Example:
            cat = rpc.Category_create({'name': 'Smoke', 'product': 1})
        """
        return self.exec('Category.create', [values])

    def Category_filter(self, query=None):
        """Найти категории по фильтру.

        Args:
            query (dict, optional): Условия фильтрации.

        Returns:
            list[dict]: Список объектов Category

        Example:
            cats = rpc.Category_filter({'product': 1})
        """
        return self.exec('Category.filter', [query or {}])

    # === Classification ===

    def Classification_create(self, values):
        """Создать новую классификацию продуктов.

        Args:
            values (dict): Поля модели Classification, например:
                {'name': 'Enterprise'}

        Returns:
            dict: Сериализованный объект Classification

        Raises:
            ValueError: некорректные входные данные
            PermissionDenied: нет прав management.add_classification

        Example:
            cls = rpc.Classification_create({'name': 'Cloud'})
        """
        return self.exec('Classification.create', [values])

    def Classification_filter(self, query=None):
        """Найти классификации по фильтру.

        Args:
            query (dict, optional): Условия фильтрации.

        Returns:
            list[dict]: Список объектов Classification

        Example:
            classifications = rpc.Classification_filter({'name__icontains': 'cloud'})
        """
        return self.exec('Classification.filter', [query or {}])

    # === Component ===

    def Component_create(self, values):
        """Создать новый компонент продукта.

        Args:
            values (dict): Поля модели Component, например:
                {'name': 'Backend', 'product': 1, 'initial_owner': 'admin'}
                Если initial_owner_id/initial_qa_owner_id не указаны,
                используется текущий пользователь.

        Returns:
            dict: Сериализованный объект Component

        Raises:
            ValueError: некорректные входные данные
            PermissionDenied: нет прав management.add_component

        Example:
            comp = rpc.Component_create({'name': 'API', 'product': 1})
        """
        return self.exec('Component.create', [values])

    def Component_filter(self, query=None):
        """Найти компоненты по фильтру.

        Args:
            query (dict, optional): Условия фильтрации.

        Returns:
            list[dict]: Список объектов Component

        Example:
            comps = rpc.Component_filter({'product': 1, 'name__icontains': 'api'})
        """
        return self.exec('Component.filter', [query or {}])

    def Component_update(self, component_id, values):
        """Обновить поля компонента.

        Args:
            component_id (int): PK компонента
            values (dict): Новые значения полей

        Returns:
            dict: Сериализованный обновлённый объект Component

        Raises:
            ValueError: некорректные данные
            PermissionDenied: нет прав management.change_component

        Example:
            rpc.Component_update(5, {'name': 'REST API', 'initial_owner': 'dev_user'})
        """
        return self.exec('Component.update', [component_id, values])

    # === Environment ===

    def Environment_add_property(self, environment_id, name, value):
        """Добавить свойство к среде окружения.

        Дубликаты игнорируются без ошибок.

        Args:
            environment_id (int): PK среды
            name (str): Название свойства
            value (str): Значение свойства

        Returns:
            dict: Сериализованный объект EnvironmentProperty

        Raises:
            PermissionDenied: нет прав testruns.add_environmentproperty

        Example:
            rpc.Environment_add_property(3, 'os', 'Ubuntu 22.04')
        """
        return self.exec('Environment.add_property', [environment_id, name, value])

    def Environment_create(self, values):
        """Создать новую среду окружения.

        Args:
            values (dict): Поля модели Environment, например:
                {'name': 'Production'}

        Returns:
            dict: Сериализованный объект Environment

        Raises:
            ValueError: некорректные входные данные
            PermissionDenied: нет прав testruns.add_environment

        Example:
            env = rpc.Environment_create({'name': 'Staging', 'description': 'Pre-prod env'})
        """
        return self.exec('Environment.create', [values])

    def Environment_filter(self, query=None):
        """Найти среды окружения по фильтру.

        Args:
            query (dict, optional): Условия фильтрации.

        Returns:
            list[dict]: Список объектов Environment

        Raises:
            PermissionDenied: нет прав testruns.view_environment

        Example:
            envs = rpc.Environment_filter({'name__icontains': 'prod'})
        """
        return self.exec('Environment.filter', [query or {}])

    def Environment_properties(self, query=None):
        """Получить свойства сред окружения.

        Args:
            query (dict, optional): Условия фильтрации полей EnvironmentProperty,
                например {'environment': 3} или {'name': 'os'}

        Returns:
            list[dict]: Список объектов EnvironmentProperty

        Raises:
            PermissionDenied: нет прав testruns.view_environmentproperty

        Example:
            props = rpc.Environment_properties({'environment': 3})
        """
        return self.exec('Environment.properties', [query or {}])

    def Environment_remove_property(self, query):
        """Удалить свойства среды по фильтру.

        Args:
            query (dict): Условия фильтрации полей EnvironmentProperty,
                например {'environment': 3, 'name': 'os'}

        Returns:
            None

        Raises:
            PermissionDenied: нет прав testruns.delete_environmentproperty

        Example:
            rpc.Environment_remove_property({'environment': 3, 'name': 'browser'})
        """
        return self.exec('Environment.remove_property', [query])

    # === Group ===

    def Group_filter(self, query=None):
        """Найти группы пользователей по фильтру.

        Добавлено в v15.3.

        Args:
            query (dict, optional): Условия фильтрации полей Group.

        Returns:
            list[dict]: Список объектов Group

        Raises:
            PermissionDenied: нет прав auth.view_group

        Example:
            groups = rpc.Group_filter({'name': 'Testers'})
        """
        return self.exec('Group.filter', [query or {}])

    def Group_permissions(self, group_id):
        """Получить список прав группы.

        Args:
            group_id (int): PK группы

        Returns:
            list[str]: Список меток разрешений, например ['auth.view_user', ...]

        Raises:
            PermissionDenied: нет прав auth.view_group
            DoesNotExist: группа не найдена

        Example:
            perms = rpc.Group_permissions(2)
        """
        return self.exec('Group.permissions', [group_id])

    def Group_users(self, group_id):
        """Получить пользователей группы.

        Args:
            group_id (int): PK группы

        Returns:
            list[dict]: Список объектов User (без поля password)

        Raises:
            PermissionDenied: нет прав auth.view_group или auth.view_user
            DoesNotExist: группа не найдена

        Example:
            users = rpc.Group_users(2)
        """
        return self.exec('Group.users', [group_id])

    # === Kiwitcms ===

    def Kiwitcms_version(self):
        """Получить текущую версию сервера Kiwi TCMS.

        Returns:
            str: Строка версии, например '15.3'

        Example:
            ver = rpc.Kiwitcms_version()
            print(f'Версия: {ver}')
        """
        return self.exec('Kiwitcms.version', [])

    # === Markdown ===

    def Markdown_render(self, text):
        """Конвертировать Markdown в HTML.

        Args:
            text (str): Текст в формате Markdown

        Returns:
            str: HTML-разметка

        Example:
            html = rpc.Markdown_render('# Hello\\n\\nWorld **bold**')
        """
        return self.exec('Markdown.render', [text])

    # === PlanType ===

    def PlanType_create(self, values):
        """Создать новый тип плана тестирования.

        Args:
            values (dict): Поля модели PlanType, например:
                {'name': 'Regression', 'description': 'Регрессионное тестирование'}

        Returns:
            dict: Сериализованный объект PlanType

        Raises:
            ValueError: некорректные входные данные
            PermissionDenied: нет прав testplans.add_plantype

        Example:
            pt = rpc.PlanType_create({'name': 'Smoke'})
        """
        return self.exec('PlanType.create', [values])

    def PlanType_filter(self, query=None):
        """Найти типы планов тестирования по фильтру.

        Args:
            query (dict, optional): Условия фильтрации.

        Returns:
            list[dict]: Список объектов PlanType

        Example:
            pts = rpc.PlanType_filter({'name__icontains': 'smoke'})
        """
        return self.exec('PlanType.filter', [query or {}])

    # === Priority ===

    def Priority_create(self, values):
        """Создать новый приоритет тест-кейса.

        Добавлено в v15.2.

        Args:
            values (dict): Поля модели Priority, например:
                {'value': 'P1', 'is_active': True}

        Returns:
            dict: Сериализованный объект Priority

        Raises:
            ValueError: некорректные входные данные
            PermissionDenied: нет прав management.add_priority

        Example:
            p = rpc.Priority_create({'value': 'Critical', 'is_active': True})
        """
        return self.exec('Priority.create', [values])

    def Priority_filter(self, query=None):
        """Найти приоритеты по фильтру.

        Args:
            query (dict, optional): Условия фильтрации.

        Returns:
            list[dict]: Список объектов Priority

        Example:
            priorities = rpc.Priority_filter({'is_active': True})
        """
        return self.exec('Priority.filter', [query or {}])

    # === Product ===

    def Product_create(self, values):
        """Создать новый продукт.

        Args:
            values (dict): Поля модели Product, например:
                {'name': 'MyApp', 'classification': 1, 'description': '...'}

        Returns:
            dict: Сериализованный объект Product

        Raises:
            ValueError: некорректные входные данные
            PermissionDenied: нет прав management.add_product

        Example:
            prod = rpc.Product_create({'name': 'Backend Service', 'classification': 1})
        """
        return self.exec('Product.create', [values])

    def Product_filter(self, query=None):
        """Найти продукты по фильтру.

        Args:
            query (dict, optional): Условия фильтрации, например:
                {'name': 'Red Hat Enterprise Linux 5'}

        Returns:
            list[dict]: Список объектов Product

        Example:
            products = rpc.Product_filter({'name__icontains': 'backend'})
            all_products = rpc.Product_filter()
        """
        return self.exec('Product.filter', [query or {}])

    # === Tag ===

    def Tag_create(self, values):
        """Создать новый тег.

        Добавлено в v15.2.

        Args:
            values (dict): Поля модели Tag, например: {'name': 'regression'}

        Returns:
            dict: Сериализованный объект Tag

        Raises:
            ValueError: некорректные входные данные
            PermissionDenied: нет прав management.add_tag

        Example:
            tag = rpc.Tag_create({'name': 'smoke-test'})
        """
        return self.exec('Tag.create', [values])

    def Tag_filter(self, query=None):
        """Найти теги по фильтру.

        Args:
            query (dict, optional): Условия фильтрации.

        Returns:
            list[dict]: Список объектов Tag

        Example:
            tags = rpc.Tag_filter({'name__startswith': 'smoke'})
        """
        return self.exec('Tag.filter', [query or {}])

    # === Template ===

    def Template_create(self, values):
        """Создать новый шаблон тест-кейса.

        Args:
            values (dict): Поля модели Template, например:
                {'name': 'Login Template', 'template': '## Steps\n1. Open...'}

        Returns:
            dict: Сериализованный объект Template

        Raises:
            ValueError: некорректные входные данные
            PermissionDenied: нет прав testcases.add_template

        Example:
            tmpl = rpc.Template_create({'name': 'API Test', 'template': '## Setup\n## Steps'})
        """
        return self.exec('Template.create', [values])

    def Template_filter(self, query=None):
        """Найти шаблоны по фильтру.

        Args:
            query (dict, optional): Условия фильтрации.

        Returns:
            list[dict]: Список объектов Template

        Raises:
            PermissionDenied: нет прав testcases.view_template

        Example:
            templates = rpc.Template_filter({'name__icontains': 'api'})
        """
        return self.exec('Template.filter', [query or {}])

    # === TestCase ===

    def TestCase_add_attachment(self, case_id, filename, b64content):
        """Добавить вложение к тест-кейсу.

        Args:
            case_id (int): PK тест-кейса
            filename (str): Имя файла, например 'screenshot.png'
            b64content (str): Содержимое файла в кодировке Base64

        Returns:
            None

        Example:
            import base64
            with open('screenshot.png', 'rb') as f:
                content = base64.b64encode(f.read()).decode()
            rpc.TestCase_add_attachment(101, 'screenshot.png', content)
        """
        return self.exec('TestCase.add_attachment', [case_id, filename, b64content])

    def TestCase_add_comment(self, case_id, comment, user_id=None, submit_date=None):
        """Добавить комментарий к тест-кейсу.

        Комментарии отображаются только при ревью тест-кейса в веб-интерфейсе.
        Суперпользователь может переопределить автора и дату.

        Args:
            case_id (int): PK тест-кейса
            comment (str): Текст комментария
            user_id (int, optional): PK пользователя (только для суперпользователей)
            submit_date (str, optional): Дата в формате ISO (только для суперпользователей)

        Returns:
            dict: Сериализованный объект Comment

        Raises:
            PermissionDenied: нет прав
            TestCase.DoesNotExist: тест-кейс не найден

        Example:
            rpc.TestCase_add_comment(101, 'Проверить на версии 2.0')
            rpc.TestCase_add_comment(101, 'Исторический комментарий', user_id=5, submit_date='2024-01-01T10:00:00')
        """
        params = [case_id, comment]
        if user_id is not None:
            params.append(user_id)
        if submit_date is not None:
            params.append(submit_date)
        return self.exec('TestCase.add_comment', params)

    def TestCase_add_component(self, case_id, component):
        """Привязать компонент к тест-кейсу по имени.

        Args:
            case_id (int): PK тест-кейса
            component (str): Название компонента

        Returns:
            dict: Сериализованный объект Component

        Raises:
            PermissionDenied: нет прав
            DoesNotExist: тест-кейс или компонент не найден

        Example:
            rpc.TestCase_add_component(101, 'Backend API')
        """
        return self.exec('TestCase.add_component', [case_id, component])

    def TestCase_add_notification_cc(self, case_id, cc_list):
        """Добавить email-адреса в список уведомлений тест-кейса.

        Args:
            case_id (int): PK тест-кейса
            cc_list (list[str]): Список email-адресов

        Returns:
            None

        Raises:
            TypeError: неверный тип аргументов
            ValidationError: некорректный email
            PermissionDenied: нет прав
            TestCase.DoesNotExist: тест-кейс не найден

        Example:
            rpc.TestCase_add_notification_cc(101, ['qa@example.com', 'lead@example.com'])
        """
        return self.exec('TestCase.add_notification_cc', [case_id, cc_list])

    def TestCase_add_property(self, case_id, name, value):
        """Добавить произвольное свойство к тест-кейсу.

        Дубликаты игнорируются без ошибок.

        Args:
            case_id (int): PK тест-кейса
            name (str): Название свойства
            value (str): Значение свойства

        Returns:
            dict: Сериализованный объект Property

        Raises:
            PermissionDenied: нет прав

        Example:
            rpc.TestCase_add_property(101, 'jira_ticket', 'PROJ-123')
        """
        return self.exec('TestCase.add_property', [case_id, name, value])

    def TestCase_add_tag(self, case_id, tag):
        """Добавить тег к тест-кейсу.

        Args:
            case_id (int): PK тест-кейса
            tag (str): Название тега

        Returns:
            None

        Raises:
            PermissionDenied: нет прав
            TestCase.DoesNotExist: тест-кейс не найден
            Tag.DoesNotExist: тег не найден

        Example:
            rpc.TestCase_add_tag(101, 'regression')
        """
        return self.exec('TestCase.add_tag', [case_id, tag])

    def TestCase_comments(self, case_id):
        """Получить все комментарии тест-кейса.

        Args:
            case_id (int): PK тест-кейса

        Returns:
            list[dict]: Список объектов Comment

        Raises:
            PermissionDenied: нет прав
            TestCase.DoesNotExist: тест-кейс не найден

        Example:
            comments = rpc.TestCase_comments(101)
            for c in comments:
                print(c['comment'])
        """
        return self.exec('TestCase.comments', [case_id])

    def TestCase_create(self, values):
        """Создать новый тест-кейс.

        Args:
            values (dict): Поля тест-кейса. Обязательные поля:
                - category (int): PK категории
                - product (int): PK продукта
                - summary (str): Краткое описание
                - priority (int): PK приоритета
                Необязательные: is_automated, text, notes, status, etc.

        Returns:
            dict: Сериализованный объект TestCase

        Raises:
            ValueError: некорректные данные
            PermissionDenied: нет прав

        Example:
            tc = rpc.TestCase_create({
                'product': 1,
                'category': 2,
                'priority': 1,
                'summary': 'Проверить авторизацию',
                'text': '## Шаги\\n1. Открыть страницу входа...',
                'is_automated': False
            })
        """
        return self.exec('TestCase.create', [values])

    def TestCase_filter(self, query=None):
        """Найти тест-кейсы по фильтру.

        Args:
            query (dict, optional): Условия фильтрации. Примеры:
                {'product': 1} — тест-кейсы продукта
                {'summary__icontains': 'login'} — поиск по заголовку
                {'plan': 5} — тест-кейсы плана

        Returns:
            list[dict]: Список объектов TestCase с последним текстом

        Example:
            cases = rpc.TestCase_filter({'product': 1, 'is_automated': False})
        """
        return self.exec('TestCase.filter', [query or {}])

    def TestCase_get_notification_cc(self, case_id):
        """Получить список email-адресов для уведомлений тест-кейса.

        Args:
            case_id (int): PK тест-кейса

        Returns:
            list[str]: Список email-адресов

        Raises:
            TestCase.DoesNotExist: тест-кейс не найден

        Example:
            cc = rpc.TestCase_get_notification_cc(101)
        """
        return self.exec('TestCase.get_notification_cc', [case_id])

    def TestCase_history(self, case_id, query=None):
        """Получить историю изменений тест-кейса.

        Args:
            case_id (int): PK тест-кейса
            query (dict, optional): Дополнительный фильтр по полям истории

        Returns:
            list[dict]: Список объектов HistoricalTestCase

        Example:
            history = rpc.TestCase_history(101)
            history = rpc.TestCase_history(101, {'history_date__date': '2024-01-15'})
        """
        params = [case_id]
        if query is not None:
            params.append(query)
        return self.exec('TestCase.history', params)

    def TestCase_list_attachments(self, case_id):
        """Получить список вложений тест-кейса.

        Args:
            case_id (int): PK тест-кейса

        Returns:
            list: Метаданные вложений с URL для скачивания

        Raises:
            TestCase.DoesNotExist: тест-кейс не найден

        Example:
            attachments = rpc.TestCase_list_attachments(101)
            for a in attachments:
                print(a['url'], a['filename'])
        """
        return self.exec('TestCase.list_attachments', [case_id])

    def TestCase_properties(self, query=None):
        """Получить свойства тест-кейсов по фильтру.

        Args:
            query (dict, optional): Условия фильтрации свойств,
                например {'case': 101} или {'name': 'jira_ticket'}

        Returns:
            list[dict]: Список объектов Property

        Raises:
            PermissionDenied: нет прав

        Example:
            props = rpc.TestCase_properties({'case': 101})
        """
        return self.exec('TestCase.properties', [query or {}])

    def TestCase_remove(self, query):
        """Удалить тест-кейсы по фильтру.

        Args:
            query (dict): Условия фильтрации. Осторожно: удаляет все совпадения!

        Returns:
            tuple: (количество удалённых, словарь разбивки по типам)

        Raises:
            PermissionDenied: нет прав

        Example:
            count, details = rpc.TestCase_remove({'id': 101})
            count, details = rpc.TestCase_remove({'summary__icontains': 'obsolete'})
        """
        return self.exec('TestCase.remove', [query])

    def TestCase_remove_comment(self, case_id, comment_id=None):
        """Удалить комментарий (или все комментарии) тест-кейса.

        Args:
            case_id (int): PK тест-кейса
            comment_id (int, optional): PK комментария.
                Если не указан — удаляются все комментарии кейса.

        Returns:
            None

        Raises:
            PermissionDenied: нет прав
            TestCase.DoesNotExist: тест-кейс не найден

        Example:
            rpc.TestCase_remove_comment(101, 55)   # удалить конкретный
            rpc.TestCase_remove_comment(101)        # удалить все
        """
        params = [case_id]
        if comment_id is not None:
            params.append(comment_id)
        return self.exec('TestCase.remove_comment', params)

    def TestCase_remove_component(self, case_id, component_id):
        """Отвязать компонент от тест-кейса.

        Args:
            case_id (int): PK тест-кейса
            component_id (int): PK компонента

        Returns:
            None

        Raises:
            PermissionDenied: нет прав
            DoesNotExist: тест-кейс или компонент не найден

        Example:
            rpc.TestCase_remove_component(101, 3)
        """
        return self.exec('TestCase.remove_component', [case_id, component_id])

    def TestCase_remove_notification_cc(self, case_id, cc_list):
        """Удалить email-адреса из списка уведомлений тест-кейса.

        Args:
            case_id (int): PK тест-кейса
            cc_list (list[str]): Список email-адресов для удаления

        Returns:
            None

        Raises:
            TypeError: неверный тип аргументов
            ValidationError: некорректный email
            PermissionDenied: нет прав
            TestCase.DoesNotExist: тест-кейс не найден

        Example:
            rpc.TestCase_remove_notification_cc(101, ['old@example.com'])
        """
        return self.exec('TestCase.remove_notification_cc', [case_id, cc_list])

    def TestCase_remove_property(self, query):
        """Удалить свойства тест-кейсов по фильтру.

        Args:
            query (dict): Условия фильтрации свойств,
                например {'case': 101, 'name': 'jira_ticket'}

        Returns:
            None

        Raises:
            PermissionDenied: нет прав

        Example:
            rpc.TestCase_remove_property({'case': 101, 'name': 'jira_ticket'})
        """
        return self.exec('TestCase.remove_property', [query])

    def TestCase_remove_tag(self, case_id, tag):
        """Удалить тег с тест-кейса.

        Args:
            case_id (int): PK тест-кейса
            tag (str): Название тега

        Returns:
            None

        Raises:
            PermissionDenied: нет прав
            DoesNotExist: тест-кейс или тег не найден

        Example:
            rpc.TestCase_remove_tag(101, 'regression')
        """
        return self.exec('TestCase.remove_tag', [case_id, tag])

    def TestCase_sortkeys(self, query=None):
        """Получить ключи сортировки тест-кейсов в планах.

        Args:
            query (dict, optional): Условия фильтрации

        Returns:
            dict: Словарь {case_id: sortkey}

        Example:
            keys = rpc.TestCase_sortkeys({'plan': 10})
        """
        return self.exec('TestCase.sortkeys', [query or {}])

    def TestCase_update(self, case_id, values):
        """Обновить поля тест-кейса.

        Args:
            case_id (int): PK тест-кейса
            values (dict): Новые значения полей, например:
                {'summary': 'Новое описание', 'is_automated': True}

        Returns:
            dict: Сериализованный обновлённый объект TestCase

        Raises:
            ValueError: некорректные данные
            TestCase.DoesNotExist: тест-кейс не найден
            PermissionDenied: нет прав

        Example:
            rpc.TestCase_update(101, {'summary': 'Обновлённый заголовок', 'priority': 2})
        """
        return self.exec('TestCase.update', [case_id, values])

    # === TestCaseStatus ===

    def TestCaseStatus_create(self, values):
        """Создать новый статус тест-кейса.

        Добавлено в v15.2.

        Args:
            values (dict): Поля модели TestCaseStatus, например:
                {'name': 'DRAFT', 'is_confirmed': False}

        Returns:
            dict: Сериализованный объект TestCaseStatus

        Raises:
            ValueError: некорректные данные
            PermissionDenied: нет прав testcases.add_testcasestatus

        Example:
            status = rpc.TestCaseStatus_create({'name': 'REVIEW', 'is_confirmed': False})
        """
        return self.exec('TestCaseStatus.create', [values])

    def TestCaseStatus_filter(self, query=None):
        """Найти статусы тест-кейсов по фильтру.

        Args:
            query (dict, optional): Условия фильтрации.

        Returns:
            list[dict]: Список объектов TestCaseStatus

        Example:
            statuses = rpc.TestCaseStatus_filter({'is_confirmed': True})
        """
        return self.exec('TestCaseStatus.filter', [query or {}])

    # === TestExecution ===

    def TestExecution_add_attachment(self, execution_id, filename, b64content):
        """Добавить вложение к результату выполнения теста.

        Args:
            execution_id (int): PK TestExecution
            filename (str): Имя файла
            b64content (str): Содержимое в Base64

        Returns:
            dict: Объект вложения

        Example:
            import base64
            with open('result.log', 'rb') as f:
                content = base64.b64encode(f.read()).decode()
            rpc.TestExecution_add_attachment(200, 'result.log', content)
        """
        return self.exec('TestExecution.add_attachment', [execution_id, filename, b64content])

    def TestExecution_add_comment(self, execution_id, comment, user_id=None, submit_date=None):
        """Добавить комментарий к результату выполнения теста.

        Суперпользователь может переопределить автора и дату.

        Args:
            execution_id (int): PK TestExecution
            comment (str): Текст комментария
            user_id (int, optional): PK пользователя (только суперпользователь)
            submit_date (str, optional): Дата ISO (только суперпользователь)

        Returns:
            dict: Сериализованный объект Comment

        Raises:
            PermissionDenied: нет прав django_comments.add_comment

        Example:
            rpc.TestExecution_add_comment(200, 'Тест упал на шаге 3')
        """
        params = [execution_id, comment]
        if user_id is not None:
            params.append(user_id)
        if submit_date is not None:
            params.append(submit_date)
        return self.exec('TestExecution.add_comment', params)

    def TestExecution_add_link(self, values, update_tracker=False):
        """Привязать ссылку (баг) к результату выполнения.

        Args:
            values (dict): Поля LinkReference, например:
                {'execution': 200, 'url': 'https://jira.example.com/browse/BUG-1', 'is_defect': True}
            update_tracker (bool): Если True — добавить обратную ссылку во внешний трекер

        Returns:
            dict: Сериализованный объект LinkReference

        Raises:
            RuntimeError: операция не удалась
            ValueError: ошибка валидации

        Example:
            link = rpc.TestExecution_add_link(
                {'execution': 200, 'url': 'https://github.com/org/repo/issues/42', 'is_defect': True},
                update_tracker=True
            )
        """
        return self.exec('TestExecution.add_link', [values, update_tracker])

    def TestExecution_add_property(self, execution_id, name, value):
        """Добавить свойство к результату выполнения теста.

        Дубликаты игнорируются без ошибок.

        Args:
            execution_id (int): PK TestExecution
            name (str): Название свойства
            value (str): Значение свойства

        Returns:
            dict: Сериализованный объект TestExecutionProperty

        Raises:
            PermissionDenied: нет прав testruns.add_testexecutionproperty

        Example:
            rpc.TestExecution_add_property(200, 'build_number', '20240115.1')
        """
        return self.exec('TestExecution.add_property', [execution_id, name, value])

    def TestExecution_create(self, values):
        """Создать новый результат выполнения теста.

        Args:
            values (dict): Поля TestExecution, например:
                {'run': 50, 'case': 101, 'status': 1}

        Returns:
            dict: Сериализованный объект TestExecution

        Raises:
            PermissionDenied: нет прав testruns.add_testexecution
            ValueError: некорректные данные

        Example:
            te = rpc.TestExecution_create({'run': 50, 'case': 101})
        """
        return self.exec('TestExecution.create', [values])

    def TestExecution_filter(self, query=None):
        """Найти результаты выполнения тестов по фильтру.

        Args:
            query (dict, optional): Условия фильтрации, например:
                {'run': 50} — все выполнения прогона
                {'status__name': 'FAILED'} — только упавшие

        Returns:
            list[dict]: Список объектов TestExecution

        Example:
            executions = rpc.TestExecution_filter({'run': 50})
            failed = rpc.TestExecution_filter({'run': 50, 'status__name': 'FAILED'})
        """
        return self.exec('TestExecution.filter', [query or {}])

    def TestExecution_get_comments(self, execution_id):
        """Получить все комментарии результата выполнения.

        Args:
            execution_id (int): PK TestExecution

        Returns:
            list[dict]: Список объектов Comment

        Raises:
            PermissionDenied: нет прав django_comments.view_comment

        Example:
            comments = rpc.TestExecution_get_comments(200)
        """
        return self.exec('TestExecution.get_comments', [execution_id])

    def TestExecution_get_links(self, query):
        """Получить ссылки (баги), привязанные к выполнениям.

        Args:
            query (dict): Условия фильтрации, например:
                {'execution': 200} или {'is_defect': True}

        Returns:
            list[dict]: Список объектов LinkReference

        Example:
            links = rpc.TestExecution_get_links({'execution': 200})
        """
        return self.exec('TestExecution.get_links', [query])

    def TestExecution_history(self, execution_id):
        """Получить историю изменений результата выполнения.

        Args:
            execution_id (int): PK TestExecution

        Returns:
            list[dict]: Список объектов KiwiHistoricalRecords

        Raises:
            PermissionDenied: нет прав testruns.view_testexecution

        Example:
            history = rpc.TestExecution_history(200)
        """
        return self.exec('TestExecution.history', [execution_id])

    def TestExecution_list_attachments(self, execution_id):
        """Получить список вложений результата выполнения.

        Args:
            execution_id (int): PK TestExecution

        Returns:
            list: Метаданные вложений с URL для скачивания

        Raises:
            TestExecution.DoesNotExist: выполнение не найдено

        Example:
            attachments = rpc.TestExecution_list_attachments(200)
        """
        return self.exec('TestExecution.list_attachments', [execution_id])

    def TestExecution_properties(self, query=None):
        """Получить свойства результатов выполнения по фильтру.

        Args:
            query (dict, optional): Условия фильтрации,
                например {'execution': 200} или {'name': 'build_number'}

        Returns:
            list[dict]: Список объектов TestExecutionProperty

        Example:
            props = rpc.TestExecution_properties({'execution': 200})
        """
        return self.exec('TestExecution.properties', [query or {}])

    def TestExecution_remove(self, query):
        """Удалить результаты выполнения тестов по фильтру.

        Args:
            query (dict): Условия фильтрации. Осторожно: удаляет все совпадения!

        Returns:
            None

        Raises:
            PermissionDenied: нет прав testruns.delete_testexecution

        Example:
            rpc.TestExecution_remove({'id': 200})
        """
        return self.exec('TestExecution.remove', [query])

    def TestExecution_remove_comment(self, execution_id, comment_id=None):
        """Удалить комментарий (или все) результата выполнения.

        Args:
            execution_id (int): PK TestExecution
            comment_id (int, optional): PK комментария.
                Если не указан — удаляются все комментарии.

        Returns:
            None

        Raises:
            PermissionDenied: нет прав django_comments.delete_comment

        Example:
            rpc.TestExecution_remove_comment(200, 77)  # конкретный
            rpc.TestExecution_remove_comment(200)       # все
        """
        params = [execution_id]
        if comment_id is not None:
            params.append(comment_id)
        return self.exec('TestExecution.remove_comment', params)

    def TestExecution_remove_link(self, query):
        """Удалить ссылки (баги) у результатов выполнения по фильтру.

        Args:
            query (dict): Условия фильтрации LinkReference,
                например {'execution': 200, 'url__icontains': 'github'}

        Returns:
            None

        Example:
            rpc.TestExecution_remove_link({'execution': 200, 'is_defect': True})
        """
        return self.exec('TestExecution.remove_link', [query])

    def TestExecution_update(self, execution_id, values):
        """Обновить поля результата выполнения теста.

        Args:
            execution_id (int): PK TestExecution
            values (dict): Новые значения, например:
                {'status': 4} — изменить статус (ID статуса)
                {'tested_by': 2, 'close_date': '2024-01-15T12:00:00'}

        Returns:
            dict: Сериализованный обновлённый объект TestExecution

        Raises:
            ValueError: некорректные данные
            PermissionDenied: нет прав testruns.change_testexecution

        Example:
            # Установить статус PASSED (ID зависит от конфигурации)
            passed_status = rpc.TestExecutionStatus_filter({'name': 'PASSED'})[0]
            rpc.TestExecution_update(200, {'status': passed_status['id']})
        """
        return self.exec('TestExecution.update', [execution_id, values])

    # === TestExecutionStatus ===

    def TestExecutionStatus_create(self, values):
        """Создать новый статус выполнения теста.

        Добавлено в v15.2.

        Args:
            values (dict): Поля модели TestExecutionStatus, например:
                {'name': 'SKIPPED', 'weight': 30, 'icon': 'fas fa-forward', 'color': '#aaaaaa'}

        Returns:
            dict: Сериализованный объект TestExecutionStatus

        Raises:
            ValueError: некорректные данные
            PermissionDenied: нет прав testruns.add_testexecutionstatus

        Example:
            status = rpc.TestExecutionStatus_create({
                'name': 'BLOCKED',
                'weight': 25,
                'icon': 'fas fa-ban',
                'color': '#ff6600'
            })
        """
        return self.exec('TestExecutionStatus.create', [values])

    def TestExecutionStatus_filter(self, query=None):
        """Найти статусы выполнения тестов по фильтру.

        Args:
            query (dict, optional): Условия фильтрации.

        Returns:
            list[dict]: Список объектов TestExecutionStatus

        Example:
            statuses = rpc.TestExecutionStatus_filter()
            passed = rpc.TestExecutionStatus_filter({'name': 'PASSED'})
        """
        return self.exec('TestExecutionStatus.filter', [query or {}])

    # === TestPlan ===

    def TestPlan_add_attachment(self, plan_id, filename, b64content):
        """Добавить вложение к плану тестирования.

        Args:
            plan_id (int): PK плана
            filename (str): Имя файла
            b64content (str): Содержимое в Base64

        Returns:
            None

        Example:
            import base64
            with open('plan.pdf', 'rb') as f:
                content = base64.b64encode(f.read()).decode()
            rpc.TestPlan_add_attachment(10, 'plan.pdf', content)
        """
        return self.exec('TestPlan.add_attachment', [plan_id, filename, b64content])

    def TestPlan_add_case(self, plan_id, case_id):
        """Добавить тест-кейс в план тестирования.

        Args:
            plan_id (int): PK плана
            case_id (int): PK тест-кейса

        Returns:
            dict: Сериализованный объект TestCase с полем sortkey

        Raises:
            TestPlan.DoesNotExist: план не найден
            TestCase.DoesNotExist: тест-кейс не найден
            PermissionDenied: нет прав testcases.add_testcaseplan

        Example:
            rpc.TestPlan_add_case(10, 101)
        """
        return self.exec('TestPlan.add_case', [plan_id, case_id])

    def TestPlan_add_tag(self, plan_id, tag_name):
        """Добавить тег к плану тестирования.

        Args:
            plan_id (int): PK плана
            tag_name (str): Название тега

        Returns:
            None

        Raises:
            PermissionDenied: нет прав testplans.add_testplantag
            TestPlan.DoesNotExist: план не найден
            Tag.DoesNotExist: тег не найден

        Example:
            rpc.TestPlan_add_tag(10, 'sprint-42')
        """
        return self.exec('TestPlan.add_tag', [plan_id, tag_name])

    def TestPlan_create(self, values):
        """Создать новый план тестирования.

        Args:
            values (dict): Поля плана. Обязательные поля:
                - product (int): PK продукта
                - product_version (int): PK версии продукта
                - name (str): Название плана
                - type (int): PK типа плана
                Необязательные: parent (int), text (str), is_active (bool)

        Returns:
            dict: Сериализованный объект TestPlan

        Raises:
            ValueError: некорректные данные
            PermissionDenied: нет прав testplans.add_testplan

        Example:
            plan = rpc.TestPlan_create({
                'product': 1,
                'product_version': 5,
                'name': 'Релизный план v2.0',
                'type': 1,
                'text': '## Цель\\nПроверить основной функционал...'
            })
        """
        return self.exec('TestPlan.create', [values])

    def TestPlan_filter(self, query=None):
        """Найти планы тестирования по фильтру.

        Args:
            query (dict, optional): Условия фильтрации, например:
                {'product': 1} — планы продукта
                {'is_active': True} — активные планы
                {'name__icontains': 'release'} — поиск по названию

        Returns:
            list[dict]: Список объектов TestPlan

        Example:
            plans = rpc.TestPlan_filter({'product': 1, 'is_active': True})
        """
        return self.exec('TestPlan.filter', [query or {}])

    def TestPlan_list_attachments(self, plan_id):
        """Получить список вложений плана тестирования.

        Args:
            plan_id (int): PK плана

        Returns:
            list: Метаданные вложений с URL для скачивания

        Raises:
            TestPlan.DoesNotExist: план не найден

        Example:
            attachments = rpc.TestPlan_list_attachments(10)
        """
        return self.exec('TestPlan.list_attachments', [plan_id])

    def TestPlan_remove_case(self, plan_id, case_id):
        """Удалить тест-кейс из плана тестирования.

        Args:
            plan_id (int): PK плана
            case_id (int): PK тест-кейса

        Returns:
            None

        Raises:
            PermissionDenied: нет прав testcases.delete_testcaseplan

        Example:
            rpc.TestPlan_remove_case(10, 101)
        """
        return self.exec('TestPlan.remove_case', [plan_id, case_id])

    def TestPlan_remove_tag(self, plan_id, tag_name):
        """Удалить тег из плана тестирования.

        Args:
            plan_id (int): PK плана
            tag_name (str): Название тега

        Returns:
            None

        Raises:
            PermissionDenied: нет прав testplans.delete_testplantag
            DoesNotExist: план или тег не найден

        Example:
            rpc.TestPlan_remove_tag(10, 'sprint-42')
        """
        return self.exec('TestPlan.remove_tag', [plan_id, tag_name])

    def TestPlan_tree(self, plan_id):
        """Получить дерево предков плана тестирования (обход в глубину).

        Args:
            plan_id (int): PK плана

        Returns:
            list: Список объектов TestPlan от корня к текущему плану

        Raises:
            TestPlan.DoesNotExist: план не найден

        Example:
            tree = rpc.TestPlan_tree(10)
            for node in tree:
                print(node['name'])
        """
        return self.exec('TestPlan.tree', [plan_id])

    def TestPlan_update(self, plan_id, values):
        """Обновить поля плана тестирования.

        Args:
            plan_id (int): PK плана
            values (dict): Новые значения полей, например:
                {'name': 'Новое название', 'is_active': False}

        Returns:
            dict: Сериализованный обновлённый объект TestPlan

        Raises:
            TestPlan.DoesNotExist: план не найден
            PermissionDenied: нет прав testplans.change_testplan
            ValueError: некорректные данные

        Example:
            rpc.TestPlan_update(10, {'name': 'Sprint 43 Plan', 'is_active': True})
        """
        return self.exec('TestPlan.update', [plan_id, values])

    def TestPlan_update_case_order(self, plan_id, case_id, sortkey):
        """Обновить порядок тест-кейса в плане.

        Args:
            plan_id (int): PK плана
            case_id (int): PK тест-кейса
            sortkey (int): Ключ сортировки (рекомендуется кратный 10, например: 10, 20, 30)

        Returns:
            None

        Raises:
            PermissionDenied: нет прав testcases.delete_testcaseplan

        Example:
            rpc.TestPlan_update_case_order(10, 101, 10)
            rpc.TestPlan_update_case_order(10, 102, 20)
            rpc.TestPlan_update_case_order(10, 103, 30)
        """
        return self.exec('TestPlan.update_case_order', [plan_id, case_id, sortkey])

    # === TestRun ===

    def TestRun_add_attachment(self, run_id, filename, b64content):
        """Добавить вложение к прогону тестирования.

        Args:
            run_id (int): PK прогона
            filename (str): Имя файла
            b64content (str): Содержимое в Base64

        Returns:
            None

        Example:
            import base64
            with open('report.html', 'rb') as f:
                content = base64.b64encode(f.read()).decode()
            rpc.TestRun_add_attachment(50, 'report.html', content)
        """
        return self.exec('TestRun.add_attachment', [run_id, filename, b64content])

    def TestRun_add_case(self, run_id, case_id):
        """Добавить тест-кейс в прогон тестирования.

        Тест-кейс должен иметь статус CONFIRMED.

        Args:
            run_id (int): PK прогона
            case_id (int): PK тест-кейса

        Returns:
            list[dict]: Список созданных объектов TestExecution

        Raises:
            DoesNotExist: прогон или кейс не найден
            PermissionDenied: нет прав
            RuntimeError: статус кейса не CONFIRMED

        Example:
            executions = rpc.TestRun_add_case(50, 101)
        """
        return self.exec('TestRun.add_case', [run_id, case_id])

    def TestRun_add_cc(self, run_id, username):
        """Добавить пользователя в CC прогона тестирования.

        Args:
            run_id (int): PK прогона
            username (str): PK, email или имя пользователя

        Returns:
            None

        Raises:
            DoesNotExist: прогон или пользователь не найден
            PermissionDenied: нет прав
            ValueError: некорректный идентификатор пользователя

        Example:
            rpc.TestRun_add_cc(50, 'qa_engineer')
        """
        return self.exec('TestRun.add_cc', [run_id, username])

    def TestRun_add_property(self, run_id, name, value):
        """Добавить свойство к прогону тестирования.

        Дубликаты игнорируются без ошибок.

        Args:
            run_id (int): PK прогона
            name (str): Название свойства
            value (str): Значение свойства

        Returns:
            dict: Сериализованный объект Property

        Raises:
            PermissionDenied: нет прав testruns.add_property

        Example:
            rpc.TestRun_add_property(50, 'environment', 'staging')
            rpc.TestRun_add_property(50, 'build', '20240115.1')
        """
        return self.exec('TestRun.add_property', [run_id, name, value])

    def TestRun_add_tag(self, run_id, tag_name):
        """Добавить тег к прогону тестирования.

        Args:
            run_id (int): PK прогона
            tag_name (str): Название тега

        Returns:
            list[dict]: Список объектов Tag

        Raises:
            PermissionDenied: нет прав
            DoesNotExist: прогон или тег не найден

        Example:
            rpc.TestRun_add_tag(50, 'nightly')
        """
        return self.exec('TestRun.add_tag', [run_id, tag_name])

    def TestRun_annotate_executions_with_properties(self, run_id, property_names):
        """Аннотировать результаты выполнения свойствами прогона.

        Args:
            run_id (int): PK прогона
            property_names (list[str]): Список имён свойств для аннотации

        Returns:
            list[dict]: Результаты выполнения с добавленными свойствами

        Example:
            results = rpc.TestRun_annotate_executions_with_properties(50, ['environment', 'build'])
        """
        return self.exec('TestRun.annotate_executions_with_properties', [run_id, property_names])

    def TestRun_create(self, values):
        """Создать новый прогон тестирования.

        Args:
            values (dict): Поля прогона. Обязательные поля:
                - build (int): PK сборки
                - manager (str/int): PK, email или имя менеджера
                - plan (int): PK плана тестирования
                - summary (str): Название прогона
                Необязательные: start_date, stop_date, notes, default_tester, etc.

        Returns:
            dict: Сериализованный объект TestRun

        Raises:
            PermissionDenied: нет прав testruns.add_testrun

        Example:
            run = rpc.TestRun_create({
                'plan': 10,
                'build': 3,
                'manager': 'admin',
                'summary': 'Регрессионный прогон v2.0'
            })
        """
        return self.exec('TestRun.create', [values])

    def TestRun_filter(self, query=None):
        """Найти прогоны тестирования по фильтру.

        Args:
            query (dict, optional): Условия фильтрации, например:
                {'plan': 10} — прогоны плана
                {'manager__username': 'admin'} — прогоны менеджера
                {'summary__icontains': 'regression'} — поиск по названию

        Returns:
            list[dict]: Список объектов TestRun

        Example:
            runs = rpc.TestRun_filter({'plan': 10})
            all_runs = rpc.TestRun_filter()
        """
        return self.exec('TestRun.filter', [query or {}])

    def TestRun_get_cases(self, run_id):
        """Получить тест-кейсы прогона с их статусом выполнения.

        Args:
            run_id (int): PK прогона

        Returns:
            list[dict]: Список объектов TestCase с полями execution_id и status

        Example:
            cases = rpc.TestRun_get_cases(50)
            for case in cases:
                print(case['summary'], '→', case['status'])
        """
        return self.exec('TestRun.get_cases', [run_id])

    def TestRun_get_cc(self, run_id):
        """Получить список CC прогона тестирования.

        Args:
            run_id (int): PK прогона

        Returns:
            list[str]: Список email-адресов

        Raises:
            TestRun.DoesNotExist: прогон не найден

        Example:
            cc = rpc.TestRun_get_cc(50)
        """
        return self.exec('TestRun.get_cc', [run_id])

    def TestRun_list_attachments(self, run_id):
        """Получить список вложений прогона тестирования.

        Args:
            run_id (int): PK прогона

        Returns:
            list: Метаданные вложений с URL для скачивания

        Raises:
            TestRun.DoesNotExist: прогон не найден

        Example:
            attachments = rpc.TestRun_list_attachments(50)
        """
        return self.exec('TestRun.list_attachments', [run_id])

    def TestRun_properties(self, query=None):
        """Получить свойства прогонов тестирования.

        Args:
            query (dict, optional): Условия фильтрации,
                например {'run': 50} или {'name': 'environment'}

        Returns:
            list[dict]: Список объектов Property

        Raises:
            PermissionDenied: нет прав testruns.view_property

        Example:
            props = rpc.TestRun_properties({'run': 50})
        """
        return self.exec('TestRun.properties', [query or {}])

    def TestRun_remove(self, query):
        """Удалить прогоны тестирования по фильтру.

        Args:
            query (dict): Условия фильтрации. Осторожно: удаляет все совпадения!

        Returns:
            tuple: (количество удалённых, словарь разбивки по типам)

        Raises:
            PermissionDenied: нет прав testruns.delete_testrun

        Example:
            rpc.TestRun_remove({'id': 50})
        """
        return self.exec('TestRun.remove', [query])

    def TestRun_remove_case(self, run_id, case_id):
        """Удалить тест-кейс из прогона (устаревший метод).

        .. deprecated::
            Используйте :meth:`TestExecution_remove` вместо этого метода.

        Args:
            run_id (int): PK прогона
            case_id (int): PK тест-кейса

        Returns:
            None

        Example:
            rpc.TestRun_remove_case(50, 101)
        """
        return self.exec('TestRun.remove_case', [run_id, case_id])

    def TestRun_remove_cc(self, run_id, username):
        """Удалить пользователя из CC прогона тестирования.

        Args:
            run_id (int): PK прогона
            username (str): PK, email или имя пользователя

        Returns:
            None

        Raises:
            DoesNotExist: прогон или пользователь не найден
            PermissionDenied: нет прав
            ValueError: некорректный идентификатор пользователя

        Example:
            rpc.TestRun_remove_cc(50, 'qa_engineer')
        """
        return self.exec('TestRun.remove_cc', [run_id, username])

    def TestRun_remove_tag(self, run_id, tag_name):
        """Удалить тег из прогона тестирования.

        Args:
            run_id (int): PK прогона
            tag_name (str): Название тега

        Returns:
            list[dict]: Список оставшихся объектов Tag

        Raises:
            PermissionDenied: нет прав testruns.delete_testruntag

        Example:
            rpc.TestRun_remove_tag(50, 'nightly')
        """
        return self.exec('TestRun.remove_tag', [run_id, tag_name])

    def TestRun_update(self, run_id, values):
        """Обновить поля прогона тестирования.

        Args:
            run_id (int): PK прогона
            values (dict): Новые значения полей, например:
                {'summary': 'Обновлённый прогон', 'stop_date': '2024-01-20T18:00:00'}

        Returns:
            dict: Сериализованный обновлённый объект TestRun

        Raises:
            PermissionDenied: нет прав testruns.change_testrun
            ValueError: некорректные данные

        Example:
            rpc.TestRun_update(50, {'summary': 'Sprint 43 regression', 'default_tester': 'qa_user'})
        """
        return self.exec('TestRun.update', [run_id, values])

    # === User ===

    def User_add_attachment(self, filename, b64content):
        """Прикрепить файл к текущему пользователю.

        Используется для SimpleMDE и последующей обработки (TestPlan, TestCase).
        Файл доступен только по прямой ссылке — в UI не отображается.

        Args:
            filename (str): Имя файла, например 'logs.txt'
            b64content (str): Содержимое в Base64

        Returns:
            dict: Информация о вложении с URL

        Example:
            import base64
            content = base64.b64encode(b'log data').decode()
            rpc.User_add_attachment('debug.log', content)
        """
        return self.exec('User.add_attachment', [filename, b64content])

    def User_deactivate(self, query):
        """Деактивировать пользователей по фильтру (запретить вход).

        Args:
            query (dict): Условия фильтрации, например:
                {'username': 'old_user'}
                {'email__icontains': '@contractor.com'}
                {'id__in': [5, 6, 7]}

        Returns:
            list[dict]: Список деактивированных пользователей

        Raises:
            PermissionDenied: нет прав auth.change_user или несовпадение паролей

        Example:
            rpc.User_deactivate({'username': 'dismissed_employee'})
        """
        return self.exec('User.deactivate', [query])

    def User_filter(self, query=None):
        """Найти пользователей по фильтру.

        Args:
            query (dict, optional): Условия фильтрации.
                Если не указан или пустой — возвращает текущего пользователя.

        Returns:
            list[dict]: Список пользователей (без поля password)

        Raises:
            PermissionDenied: нет прав auth.view_user

        Example:
            current = rpc.User_filter()                            # текущий пользователь
            admins = rpc.User_filter({'is_superuser': True})
            user = rpc.User_filter({'username': 'qa_engineer'})
        """
        return self.exec('User.filter', [query or {}])

    def User_join_group(self, username, groupname):
        """Добавить пользователя в группу.

        Группа должна существовать заранее.

        Args:
            username (str): Имя пользователя
            groupname (str): Название группы

        Returns:
            None

        Raises:
            PermissionDenied: нет прав auth.change_user

        Example:
            rpc.User_join_group('new_tester', 'Testers')
        """
        return self.exec('User.join_group', [username, groupname])

    def User_update(self, user_id, values):
        """Обновить данные пользователя.

        Нельзя изменить пароль другого пользователя через RPC.

        Args:
            user_id (int): PK пользователя. None — текущий пользователь.
            values (dict): Новые значения полей, например:
                {'email': 'new@example.com', 'first_name': 'Ivan'}
                {'password': 'new_password'} — только для себя

        Returns:
            dict: Обновлённый объект пользователя

        Raises:
            PermissionDenied: нет прав auth.change_user

        Example:
            rpc.User_update(None, {'email': 'my_new@example.com'})   # обновить себя
            rpc.User_update(5, {'is_active': True})                   # обновить другого
        """
        return self.exec('User.update', [user_id, values])

    # === Utils ===

    def Utils_tracker_from_url(self, url):
        """Найти объект трекера багов по URL дефекта.

        Args:
            url (str): URL существующего дефекта во внешнем трекере

        Returns:
            IssueTrackerType: объект трекера, чей base_url содержится в url

        Example:
            tracker = rpc.Utils_tracker_from_url('https://github.com/org/repo/issues/42')
        """
        return self.exec('Utils.tracker_from_url', [url])

    # === Version ===

    def Version_create(self, values):
        """Создать новую версию продукта.

        Args:
            values (dict): Поля модели Version, например:
                {'value': 'devel', 'product': 272}

        Returns:
            dict: Сериализованный объект Version, например:
                {'id': '1106', 'value': 'devel', 'product': 272}

        Raises:
            ValueError: некорректные данные
            PermissionDenied: нет прав management.add_version

        Example:
            ver = rpc.Version_create({'value': '2.0.0', 'product': 1})
            print(ver['id'])
        """
        return self.exec('Version.create', [values])

    def Version_filter(self, query=None):
        """Найти версии продуктов по фильтру.

        Args:
            query (dict, optional): Условия фильтрации, например:
                {'product': 1} — версии продукта
                {'value': 'devel'} — версии с именем 'devel'

        Returns:
            list[dict]: Список объектов Version

        Example:
            versions = rpc.Version_filter({'product': 1})
        """
        return self.exec('Version.filter', [query or {}])

    # =========================================================================
    # ПОЛНЫЙ СПИСОК МЕТОДОВ ПО ОФИЦИАЛЬНОЙ ДОКУМЕНТАЦИИ
    # Источник: https://kiwitcms.readthedocs.io/en/latest/modules/tcms.rpc.api.html
    # =========================================================================
    KNOWN_METHODS = [
        # === Attachment ===
        'Attachment.remove_attachment',

        # === Auth ===
        'Auth.login',
        'Auth.logout',

        # === Bug ===
        'Bug.details',
        'Bug.report',

        # === BugTracker ===
        'BugTracker.create',
        'BugTracker.filter',

        # === Build ===
        'Build.create',
        'Build.filter',
        'Build.update',

        # === Category ===
        'Category.create',
        'Category.filter',

        # === Classification ===
        'Classification.create',
        'Classification.filter',

        # === Component ===
        'Component.create',
        'Component.filter',
        'Component.update',

        # === Environment ===
        'Environment.add_property',
        'Environment.create',
        'Environment.filter',
        'Environment.properties',
        'Environment.remove_property',

        # === Group (добавлено в v15.3) ===
        'Group.filter',
        'Group.permissions',
        'Group.users',

        # === Kiwitcms ===
        'Kiwitcms.version',

        # === Markdown ===
        'Markdown.render',

        # === PlanType ===
        'PlanType.create',
        'PlanType.filter',

        # === Priority (добавлено в v15.2) ===
        'Priority.create',
        'Priority.filter',

        # === Product ===
        'Product.create',
        'Product.filter',

        # === Tag (добавлено в v15.2) ===
        'Tag.create',
        'Tag.filter',

        # === Template ===
        'Template.create',
        'Template.filter',

        # === TestCase ===
        'TestCase.add_attachment',
        'TestCase.add_comment',
        'TestCase.add_component',
        'TestCase.add_notification_cc',
        'TestCase.add_property',
        'TestCase.add_tag',
        'TestCase.comments',
        'TestCase.create',
        'TestCase.filter',
        'TestCase.get_notification_cc',
        'TestCase.history',
        'TestCase.list_attachments',
        'TestCase.properties',
        'TestCase.remove',
        'TestCase.remove_comment',
        'TestCase.remove_component',
        'TestCase.remove_notification_cc',
        'TestCase.remove_property',
        'TestCase.remove_tag',
        'TestCase.sortkeys',
        'TestCase.update',

        # === TestCaseStatus (добавлено в v15.2) ===
        'TestCaseStatus.create',
        'TestCaseStatus.filter',

        # === TestExecution ===
        'TestExecution.add_attachment',
        'TestExecution.add_comment',
        'TestExecution.add_link',
        'TestExecution.add_property',
        'TestExecution.create',
        'TestExecution.filter',
        'TestExecution.get_comments',
        'TestExecution.get_links',
        'TestExecution.history',
        'TestExecution.list_attachments',
        'TestExecution.properties',
        'TestExecution.remove',
        'TestExecution.remove_comment',
        'TestExecution.remove_link',
        'TestExecution.update',

        # === TestExecutionStatus (добавлено в v15.2) ===
        'TestExecutionStatus.create',
        'TestExecutionStatus.filter',

        # === TestPlan ===
        'TestPlan.add_attachment',
        'TestPlan.add_case',
        'TestPlan.add_tag',
        'TestPlan.create',
        'TestPlan.filter',
        'TestPlan.list_attachments',
        'TestPlan.remove_case',
        'TestPlan.remove_tag',
        'TestPlan.tree',
        'TestPlan.update',
        'TestPlan.update_case_order',

        # === TestRun ===
        'TestRun.add_attachment',
        'TestRun.add_case',
        'TestRun.add_cc',
        'TestRun.add_property',
        'TestRun.add_tag',
        'TestRun.annotate_executions_with_properties',
        'TestRun.create',
        'TestRun.filter',
        'TestRun.get_cases',
        'TestRun.get_cc',
        'TestRun.list_attachments',
        'TestRun.properties',
        'TestRun.remove',
        'TestRun.remove_case',
        'TestRun.remove_cc',
        'TestRun.remove_tag',
        'TestRun.update',

        # === User ===
        'User.add_attachment',
        'User.deactivate',
        'User.filter',
        'User.join_group',
        'User.update',

        # === Utils ===
        'Utils.tracker_from_url',

        # === Version ===
        'Version.create',
        'Version.filter',
    ]


# === ПРИМЕР ИСПОЛЬЗОВАНИЯ ===
if __name__ == "__main__":
    # Способ 1: из переменных окружения
    rpc = KiwiTCMSApi()

    # Способ 2: явные параметры в конструкторе
    # rpc = KiwiTCMSApi(url='https://tcms.example.com', username='admin', password='secret')

    # Способ 3: конфигуратор — настройка и отложенное подключение
    # rpc = KiwiTCMSApi.configure(url='https://tcms.example.com', username='admin', password='secret')
    # rpc.connect()

    # Способ 4: из словаря
    # cfg = {'url': 'https://tcms.example.com', 'username': 'admin', 'password': 'secret'}
    # rpc = KiwiTCMSApi.from_config(cfg)

    # Проверка версии сервера
    try:
        version = rpc.Kiwitcms_version()
        print(f"Версия сервера: {version}")
    except Exception as e:
        print(f"Не удалось получить версию: {e}")

    # Проверка доступности методов
    rpc.discover_methods(verbose=True)

    # Основные данные
    products = rpc.Product_filter()
    print(f"\nНайдено продуктов: {len(products)}")

    plans = rpc.TestPlan_filter()
    print(f"Найдено планов: {len(plans)}")

    runs = rpc.TestRun_filter()
    print(f"Найдено запусков: {len(runs)}")

    # 5. Обновление статуса выполнения
    # statuses = rpc.TestExecutionStatus_filter({'name': 'PASSED'})
    # rpc.TestExecution_update(200, {'status': statuses[0]['id']})
